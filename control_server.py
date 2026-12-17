"""
control_server.py
Port : 7420  -> http://localhost:7420

Real-time state updates via Server-Sent Events (SSE):
- /api/events - SSE endpoint for live state updates
  Pushes: audio_spectrum, lyrics_position, auto_mode_scores, led_colors, beat_events
  Recommended poll rates: audio (10-15fps), auto_mode (0.5fps), others as needed
"""
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
import json
import re, threading, urllib.parse, time, queue
from collections import deque

PORT = 7420
_switch = _switch_hud = _get_state = _set_led = _auto_override = _set_auto_enabled = None

# Lock partagé pour protéger les calculs delta + switch dans _do_mode/_do_hud
# ThreadingHTTPServer est concurrent, il faut protéger l'accès à _switch et _switch_hud
_api_switch_lock = threading.Lock()



# ── SSE State Management ────────────────────────────────────────────────────────
_sse_clients = []  # List of (client_queue, last_connect_time)
_sse_lock = threading.Lock()
_SSE_CLIENT_TIMEOUT = 300  # Disconnect clients after 5 minutes of inactivity

# Import unified mode system
from modes import (
    DISPLAY_MODES as _MODES,
    HUD_STYLES as _HUD_STYLES,
    LED_MODES as _LED_MODES,
    LED_COLORS,
    get_mode, get_led_config
)

from led_colors import COLORS, is_led_color

# Local constants
_COLORS      = list(COLORS)
_CASE_MODES  = _LED_MODES
_FAN_MODES   = _LED_MODES
_FLOAT_PARAMS= {"keyboard_min_brightness","rhythm_sensitivity","rhythm_intensity","rhythm_release","case_speed","fan_speed","keyboard_speed","case_length","brightness","case_decay"}
_VIZ_MODES   = ["ambience", "spectrum", "waveform"]
def _get_auto_state():
    """Get auto mode state with scoring info."""
    try:
        import auto_mode
        return auto_mode.get_state()
    except Exception as e:
        return {'error': str(e)}


# ── SSE Client Management ─────────────────────────────────────────────────────────
def _sse_register_client(client_queue):
    """Register a new SSE client."""
    with _sse_lock:
        _sse_clients.append([client_queue, time.monotonic()])
        print(f"[SSE] Client connected ({len(_sse_clients)} active)")


def _sse_unregister_client(client_queue):
    """Unregister an SSE client."""
    with _sse_lock:
        _sse_clients[:] = [[q, t] for q, t in _sse_clients if q != client_queue]
        print(f"[SSE] Client disconnected ({len(_sse_clients)} active)")


def _sse_broadcast(event_type, data):
    """Broadcast an event to all connected SSE clients."""
    if not _sse_clients:
        return

    message = json.dumps(data)
    message_bytes = f"event: {event_type}\ndata: {message}\n\n".encode('utf-8')

    with _sse_lock:
        # Send to all clients and track dead ones
        dead_queues = []
        for client_queue, _ in _sse_clients:
            try:
                # Non-blocking put with size limit
                client_queue.put_nowait(message_bytes)
            except queue.Full:
                # Page en retard (fenêtre figée un moment) : on jette le plus vieux message et on garde la page.
                # Avant, elle était retirée de la liste sans que la connexion se ferme : la page croyait être
                # connectée, ne recevait plus rien (ni beats ni paroles) et Phospho arrêtait de danser.
                try:
                    client_queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    client_queue.put_nowait(message_bytes)
                except queue.Full:
                    pass
            except Exception:
                dead_queues.append(client_queue)

        # Remove dead clients (disconnection detected via write errors)
        if dead_queues:
            for dq in dead_queues:
                _sse_clients[:] = [[q, t] for q, t in _sse_clients if q != dq]


def _sse_get_audio_data():
    """Get real-time audio visualization data."""
    try:
        import bpm_source
        import numpy as np

        spectrum = bpm_source.get_viz_spectrum()
        waveform = bpm_source.get_viz_waveform()
        bands_list = bpm_source.get_viz_bands()
        band_history = bpm_source.get_viz_band_history()
        beat_ts, beat_seq = bpm_source.get_beat_event()

        # Convert numpy arrays to lists for JSON serialization
        return {
            'spectrum': [float(v) for v in spectrum] if spectrum is not None else [],
            'waveform': [float(v) for v in waveform] if waveform is not None else [],
            'bands': {
                'bass': float(bands_list[0]) if bands_list else 0.0,
                'mid': float(bands_list[1]) if len(bands_list) > 1 else 0.0,
                'treble': float(bands_list[2]) if len(bands_list) > 2 else 0.0
            },
            'band_history': {k: [float(v) for v in vals] for k, vals in band_history.items()} if band_history else {},
            'bpm': bpm_source.get_bpm() or 0,
            'level': float(bpm_source.get_level()) if bpm_source.get_level() is not None else 0.0,
            'level_peak': float(bpm_source.take_level_peak()),
            'level_l': bpm_source.get_stereo_levels()[0],
            'level_r': bpm_source.get_stereo_levels()[1],
            'beat_ts': beat_ts,
            'beat_seq': beat_seq
        }
    except Exception as e:
        return {'error': str(e)}


def _calibration_status():
    try:
        import lyrics_calibrator
        return lyrics_calibrator.calibrator.status()
    except Exception:
        return None


def _lyrics_live_state():
    """Return a fresh, small lyrics snapshot for both SSE and HTTP clients."""
    import lyrics_source
    return _lyrics_snapshot(lyrics_source.get_state())


def _lyrics_snapshot(raw):
    import lyrics_source

    if not raw:
        return {"active": False, "artist": "", "title": "", "current_idx": -1,
                "total_lines": 0, "synced": False, "loading": False,
                "current_line": "", "previous_line": "", "next_line": "",
                "source": "auto", "position": None, "lines": []}
    lines = raw.get("lines") or []
    idx = raw.get("current_idx", -1)
    if not isinstance(idx, int):
        idx = -1

    def text_at(index):
        if not 0 <= index < len(lines):
            return ""
        line = lines[index]
        if isinstance(line, (list, tuple)) and len(line) >= 2:
            return str(line[1] or "")
        if isinstance(line, dict):
            return str(line.get("text") or "")
        return line if isinstance(line, str) else ""

    return {"active": True, "artist": raw.get("artist", ""),
            "title": raw.get("title", ""), "current_idx": idx,
            "total_lines": len(lines), "synced": bool(raw.get("has_sync")),
            "loading": bool(raw.get("loading")), "source": raw.get("source") or "auto",
            "chosen": bool(raw.get("chosen")),
            "position": raw.get("position"), "raw_position": raw.get("raw_position"),
            "offset": raw.get("offset", 0), "clock_source": raw.get("clock_source", "estimated"),
            "offset_source": raw.get("offset_source"), "calibration": _calibration_status(),
            "current_line": text_at(idx),
            "previous_line": text_at(idx - 1), "next_line": text_at(idx + 1),
            "before": [text_at(idx - 3), text_at(idx - 2), text_at(idx - 1)],
            "after": [text_at(idx + 1), text_at(idx + 2), text_at(idx + 3)],
            "duration": lyrics_source.get_duration(),
            # Karaoké : mots minutés de la ligne en cours (voir karaoke.py) ; le navigateur
            # fait avancer la position lui-même entre deux envois quand "playing" est vrai.
            "karaoke": raw.get("karaoke"), "playing": bool(raw.get("playing")),
            "align_state": raw.get("align_state"), "translation": raw.get("translation"),
            "position_age": (round(time.monotonic() - raw["position_t"], 3)
                             if raw.get("position_t") is not None else None),
            "lines": lines[:5]}


def _sse_get_led_color():
    """Get current LED fan color."""
    try:
        import led_fans
        color = led_fans._get_current_fan_color()
        return {
            'r': color[0],
            'g': color[1],
            'b': color[2],
            'hex': f'#{color[0]:02x}{color[1]:02x}{color[2]:02x}'
        }
    except Exception as e:
        return {'error': str(e)}


# ── SSE Background Thread ────────────────────────────────────────────────────────
_sse_running = False
_sse_thread = None


def _sse_broadcaster():
    """Background thread that broadcasts state updates to SSE clients."""
    global _sse_running
    import lyrics_source
    import phospho_memory

    # Event timing tracking
    last_audio_time = 0
    last_auto_time = 0
    last_led_time = 0
    last_beat_seq = None
    last_lyrics_time = 0
    last_prevu_n = None
    last_structure_time = 0
    try:
        import rythme_prevu                 # morceau analysé : temps et structure prévus (analyse_son.py)
        rythme_prevu.demarrer()
    except Exception as exc:
        rythme_prevu = None
        print(f"[SSE] rythme prévu indisponible : {exc}")

    AUDIO_INTERVAL = 0.033   # ~30 FPS pour le spectre (fluidité dashboard)
    AUTO_INTERVAL = 2.0    # 0.5 FPS for auto mode (2 seconds)
    LED_INTERVAL = 0.5     # 2 FPS for LED color
    BEAT_DEBOUNCE = 0.1    # Minimum time between beat events

    while _sse_running:
        try:
            now = time.monotonic()
            if now - last_lyrics_time >= 0.05:
                last_lyrics_time = now
                raw_lyrics = lyrics_source.get_state()
                try:
                    saved_lyric = phospho_memory.update_saved_lyric(raw_lyrics)
                except (OSError, ValueError):
                    saved_lyric = None
                try:
                    if _sse_clients:
                        snapshot = _lyrics_snapshot(raw_lyrics)
                        snapshot['saved_lyric'] = saved_lyric
                        _sse_broadcast('lyrics_position', snapshot)
                except Exception:
                    pass

            # Early-return si aucun client connecte - economise CPU
            if not _sse_clients:
                time.sleep(0.05)
                continue

            # Morceau analysé et calé : chaque temps part pile à son heure (n : n° du temps, n % 4 == 0 en début
            # de mesure ; drops : nombre de drops passés). Les temps détectés en direct ne partent plus.
            prevu = None
            if rythme_prevu is not None:
                try:
                    prevu = rythme_prevu.temps()
                    if prevu is not None and prevu[1] != last_prevu_n:
                        last_prevu_n = prevu[1]
                        page = rythme_prevu.pour_la_page()
                        _sse_broadcast('beat_event', {'seq': prevu[1], 'timestamp': prevu[0], 'n': prevu[1],
                                                      'drops': page.get('drops'), 'prevu': True})
                    elif prevu is None:
                        last_prevu_n = None
                    if now - last_structure_time >= 0.25:
                        last_structure_time = now
                        _sse_broadcast('structure', rythme_prevu.pour_la_page())
                except Exception as exc:
                    prevu = None
                    print(f"[SSE] rythme prévu : {exc}")

            # Audio spectrum data (high frequency)
            if now - last_audio_time >= AUDIO_INTERVAL:
                audio_data = _sse_get_audio_data()
                _sse_broadcast('audio_spectrum', audio_data)
                last_audio_time = now

                # Also check for beat events
                current_beat_seq = audio_data.get('beat_seq')
                if prevu is not None:
                    last_beat_seq = current_beat_seq
                elif current_beat_seq is not None and current_beat_seq != last_beat_seq:
                    _sse_broadcast('beat_event', {
                        'seq': current_beat_seq,
                        'timestamp': audio_data.get('beat_ts', 0),
                        'level': audio_data.get('level', 0)
                    })
                    last_beat_seq = current_beat_seq

            # Auto mode state (low frequency)
            if now - last_auto_time >= AUTO_INTERVAL:
                auto_data = _get_auto_state()
                _sse_broadcast('auto_mode_scores', auto_data)
                last_auto_time = now

            # LED color (medium frequency)
            if now - last_led_time >= LED_INTERVAL:
                led_data = _sse_get_led_color()
                _sse_broadcast('led_colors', led_data)
                last_led_time = now

            # Small sleep to prevent CPU spinning
            time.sleep(0.01)

        except Exception as e:
            print(f"[SSE] Broadcaster error: {e}")
            time.sleep(0.5)


def _sse_start():
    """Start the SSE broadcaster thread."""
    global _sse_running, _sse_thread
    if not _sse_running:
        _sse_running = True
        _sse_thread = threading.Thread(target=_sse_broadcaster, daemon=True, name='sse_broadcaster')
        _sse_thread.start()
        print("[SSE] Broadcaster started")


def _sse_stop():
    """Stop the SSE broadcaster thread."""
    global _sse_running
    _sse_running = False


# ── Load Phosphor UI from file ─────────────────────────────────────────────────
try:
    with open(Path(__file__).parent / "phosphor_ui.html", "r", encoding="utf-8") as f:
        _HTML = f.read()
except Exception:
    # Fallback UI simple
    _HTML = '''<!DOCTYPE html><html><head><meta charset="UTF-8"><title>Box Screen</title></head>
<body style="background:#020803;color:#2bff88;font-family:monospace;padding:20px;">
<h1>Box Screen Control</h1>
<p>UI file not found - using fallback interface</p>
<div style="margin:20px 0;">
    <h3>Mode</h3>
    <button onclick="fetch('/api/mode/ascii_vhs',{method:'POST'})">ASCII VHS</button><br><br>
    <button onclick="fetch('/api/mode/video',{method:'POST'})">Video</button><br><br>
    <button onclick="fetch('/api/mode/image',{method:'POST'})">Image</button><br><br>
    <button onclick="fetch('/api/mode/audio',{method:'POST'})">Audio</button><br><br>
    <button onclick="fetch('/api/mode/blank',{method:'POST'})">Blank</button>
</div>
<script>setInterval(()=>fetch('/api/status').then(r=>r.json()).then(d=>console.log(d)),1000);</script>
</body></html>'''


# ── Request Handler ───────────────────────────────────────────────────────────────

# ── Status Enrichment ───────────────────────────────────────────────────────────────
def _enrich_status_response(state):
    """Enrich the status response with audio, lyrics, and auto mode state."""
    try:
        import bpm_source
        state['audio'] = {
            'bpm': bpm_source.get_bpm(),
            'level': bpm_source.get_level()
        }
    except Exception:
        state['audio'] = {}

    try:
        import lyrics_source
        lyrics_state = lyrics_source.get_state()
        if lyrics_state:
            state['lyrics'] = {
                'artist': lyrics_state.get('artist', ''),
                'title': lyrics_state.get('title', ''),
                'position': lyrics_state.get('position', 0) or 0,
                'loading': lyrics_state.get('loading', False),
                'lines': lyrics_state.get('lines', []),
                'current_idx': lyrics_state.get('current_idx', 0),
                'synced': lyrics_state.get('has_sync', False)
            }
        else:
            state['lyrics'] = None
    except Exception:
        state['lyrics'] = None

    try:
        import auto_mode
        state['auto'] = auto_mode.get_state()
    except Exception:
        state['auto'] = {}

    return state


class _Handler(BaseHTTPRequestHandler):
    def log_message(self,fmt,*a): pass

    def _send(self,code,ct,body):
        try:
            if isinstance(body,str): body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type",ct)
            self.send_header("Content-Length",len(body))
            self.send_header("Access-Control-Allow-Origin","*")
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
            print(f"[HTTP] Error sending response: {e}")

    def do_GET(self):
        try:
            p=urllib.parse.urlparse(self.path).path
            if p in ("/","/index.html"):
                import couleurs
                import ui_assemble
                self._send(200,"text/html; charset=utf-8",couleurs.habiller(ui_assemble.page()))
            elif p in ("/phosphor-icon.png","/favicon.ico"):
                # Icône de la fenêtre Phosphor (tête de Phospho)
                name, ct = ("phosphor_icon.png","image/png") if p.endswith(".png") else ("phosphor_icon.ico","image/x-icon")
                f = Path(__file__).parent / name
                if f.is_file():
                    self._send(200, ct, f.read_bytes())
                else:
                    self._send(404, "text/plain", "Not found")
            elif p in ("/jeu","/jeu/"):
                # Le jeu de Phospho : une page à part du dashboard (phospho_jeu.html, voir phospho_jeu.py)
                import phospho_jeu
                html = phospho_jeu.page()
                if html is None:
                    self._send(404,"text/plain","Not found")
                else:
                    self._send(200,"text/html; charset=utf-8",html)
            elif p in ("/phospho","/phospho/"):
                # Phospho seul en plein écran, aussi sur le téléphone (phospho_page.html, voir phospho_page.py)
                import phospho_page
                html = phospho_page.page()
                if html is None:
                    self._send(404,"text/plain","Not found")
                else:
                    self._send(200,"text/html; charset=utf-8",html)
            elif p == "/phospho/certificat":
                # Le certificat public de Box Screen, à installer une fois sur l'iPhone pour la page en https (phospho_https.py)
                import phospho_https
                crt = phospho_https.certificat_autorite()
                if crt is None:
                    self._send(404,"text/plain; charset=utf-8","Pas encore de certificat : il faut le paquet cryptography, puis relancer Box Screen.")
                else:
                    self._send(200,"application/x-x509-ca-cert",crt)
            elif p.startswith("/phospho/kit/") and p.endswith(".svg"):
                # Le dessin entier de Phospho (tenue normale ou rouge), envoyé par le dashboard
                import phospho_page
                svg = phospho_page.kit_svg(p[len("/phospho/kit/"):-len(".svg")])
                if svg is None:
                    self._send(404,"text/plain","Not found")
                else:
                    self._send(200,"image/svg+xml",svg)
            elif p.startswith("/jeu/kit/") and p.endswith(".png"):
                # Images de Phospho pour le jeu, lues dans phospho_kit/ (tenue normale ou rouge, un visage par image)
                import phospho_jeu
                img = phospho_jeu.kit_image(p[len("/jeu/kit/"):-len(".png")])
                if img is None:
                    self._send(404,"text/plain","Not found")
                else:
                    self._send(200,"image/png",img)
            elif p=="/api/phospho/companion":
                import phospho_desktop
                import phospho_memory
                result = phospho_memory.state(_lyrics_live_state, allow_mirror=True)
                result["desktop"] = phospho_desktop.active()
                import phospho_voice
                voice_state = phospho_voice.status()
                result["voice_phase"] = voice_state["phase"]
                result["voice_hidden"] = voice_state["hidden"]
                result["voice_levels"] = phospho_voice.voice_levels()
                import phospho_humeur
                result["humeur"] = phospho_humeur.snapshot()
                result["in_game"] = phospho_humeur.in_game()
                try:
                    # Mode Valorant du dashboard (jeu ouvert, même dans les menus, ou simulation) : la page /phospho passe au rouge en même temps
                    import valorant_source
                    result["valo"] = valorant_source.dashboard_running()
                except Exception:
                    result["valo"] = result["in_game"]
                import couleurs
                result["couleur"] = couleurs.couleur()         # la page /phospho prend la couleur du dashboard
                import phospho_page
                try:
                    import cache_cache
                    result["cache"] = cache_cache.en_cours()  # il joue à cache-cache : la vitre et le téléphone sont vides
                except Exception:
                    result["cache"] = False
                result["page_v"] = phospho_page.version()      # et se recharge si elle a changé (hologramme du prompteur)
                import phospho_gouts
                result["gouts"] = phospho_gouts.snapshot() if result["in_game"] else phospho_gouts.update()
                try:
                    # Une nuit de Phospho pas encore vue dans la chambre (phospho_vie) : la page allume un repère
                    import phospho_vie
                    result["vie_nouveau"] = phospho_vie.is_new()
                except Exception:
                    result["vie_nouveau"] = False
                self._send(200, "application/json", json.dumps(result))
            elif p == "/api/phospho/humeur":
                import phospho_humeur
                self._send(200, "application/json", json.dumps(phospho_humeur.snapshot()))
            elif p == "/api/phospho/chambre":
                import phospho_chambre
                self._send(200, "application/json", json.dumps(phospho_chambre.snapshot(), ensure_ascii=False))
            elif p == "/api/phospho/theremine":
                # Le thérémine de Phospho : la leçon de la nuit à jouer (notes, niveau) et son cahier de leçons
                import phospho_theremine
                self._send(200, "application/json", json.dumps(phospho_theremine.view(), ensure_ascii=False))
            elif p == "/api/phospho/inventions":
                # Les inventions de Phospho : le chantier du labo (phospho_inventions). Jamais le nom avant la fin.
                import phospho_inventions
                self._send(200, "application/json", json.dumps(phospho_inventions.view(), ensure_ascii=False))
            elif p == "/api/phospho/dressing":
                # Le dressing de Phospho : sa tenue du jour, sa garde-robe, sa couture (phospho_dressing)
                import phospho_dressing
                self._send(200, "application/json", json.dumps(phospho_dressing.view(), ensure_ascii=False))
            elif p == "/api/ville":
                # La ville de Phospho (touche Y) : ce que les quartiers de l'écran de la ville lisent (ville.py, PLAN_VILLE.md)
                import ville
                self._send(200, "application/json", json.dumps(ville.etat(), ensure_ascii=False))
            elif p == "/api/habitants":
                # Les habitants de la ville : les 12 fondateurs, nés ou encore dans leur tube (habitants.py, touche N du labo)
                import habitants
                self._send(200, "application/json", json.dumps(habitants.view(), ensure_ascii=False))
            elif p == "/api/phospho/generique":
                # Générique de fin : la journée en cours en rubriques (« Phospho, bonne nuit », ou touche G)
                import phospho_journee
                self._send(200, "application/json", json.dumps(phospho_journee.generique(), ensure_ascii=False))
            elif p == "/api/valorant/conseil":
                # Sélection d'agent : une phrase tirée des dernières fiches de coaching sur cette map (ou rien)
                import coach_fiches
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                text = coach_fiches.conseil((q.get("map") or [""])[0][:40])
                self._send(200, "application/json", json.dumps({"text": text}, ensure_ascii=False))
            elif p == "/api/align/status":
                import karaoke_align
                self._send(200, "application/json", json.dumps(karaoke_align.status()))
            elif p == "/api/extraits/job":
                # Atelier IA seulement (align_worker) : le prochain extrait de 15 s à fabriquer
                if self.client_address[0] != "127.0.0.1" or self.headers.get("Origin"):
                    self._send(403, "application/json", "null")
                    return
                import extraits
                self._send(200, "application/json", json.dumps(extraits.job(), ensure_ascii=False))
            elif p in ("/salon", "/salon/"):
                # Le salon des potes : la page du téléphone, ouverte par le QR code du blind test (salon.py)
                import salon
                html = salon.page()
                if html is None:
                    self._send(404, "text/plain", "Not found")
                else:
                    self._send(200, "text/html; charset=utf-8", html)
            elif p == "/api/salon/moi":
                # Le téléphone d'un pote : son état (jamais un titre avant la fin de la manche)
                import salon, blindtest
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                jeton = (q.get("t") or [""])[0][:40]
                moi = salon.joueur(jeton)
                if moi is None:
                    self._send(200, "application/json", '{"ok": false}')
                    return
                jeu = blindtest.pour_pote(jeton)
                out = {"ok": True, "nom": moi["nom"], "presents": [nom for _, nom in salon.presents()], "jeu": jeu}
                if jeu.get("partie") != "en_cours":
                    out["tableau"] = salon.tableau()[:10]
                self._send(200, "application/json", json.dumps(out, ensure_ascii=False))
            elif p in ("/api/salon", "/api/salon/qr.svg"):
                # Le dashboard : le code, l'adresse, les joueurs, le tableau ; et le QR code (PC seulement)
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "null")
                    return
                import salon
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                try:
                    k = max(0, int((q.get("ip") or ["0"])[0]))
                except ValueError:
                    k = 0
                if p.endswith(".svg"):
                    self._send(200, "image/svg+xml", salon.qr_svg(k))
                else:
                    self._send(200, "application/json", json.dumps(salon.etat(k), ensure_ascii=False))
            elif p == "/api/blindtest/etat":
                # Blind test : les réponses jugées depuis le dernier passage (la voix arrive par là aussi)
                import blindtest
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                try:
                    apres = int((q.get("apres") or ["0"])[0])
                except ValueError:
                    apres = 0
                self._send(200, "application/json", json.dumps(blindtest.etat((q.get("id") or [""])[0][:40], apres), ensure_ascii=False))
            elif p == "/api/classement/emission":
                # Classement du dimanche : le top 10 de la semaine, du 10 au 1, avec les phrases de Phospho
                import phospho_classement
                self._send(200, "application/json", json.dumps(phospho_classement.emission(), ensure_ascii=False))
            elif p == "/api/blindtest/carnet":
                import blindtest
                self._send(200, "application/json", json.dumps(blindtest.carnet(), ensure_ascii=False))
            elif p == "/api/mixage/job":
                if self.client_address[0] != "127.0.0.1" or self.headers.get("Origin"):
                    self._send(403, "application/json", "null")
                    return
                import mixage
                self._send(200, "application/json", json.dumps(mixage.job()))
            elif p.startswith("/api/mixage/"):
                import mixage
                elements = p.strip("/").split("/")
                origin = self.headers.get("Origin", "")
                if (self.client_address[0] != "127.0.0.1" or len(elements) != 4
                        or (origin and not re.fullmatch(r"chrome-extension://[a-p]{32}", origin))):
                    self._send(404, "application/json", "null")
                elif elements[3] == "etat":
                    self._send(200, "application/json", json.dumps(mixage.etat(elements[2])))
                else:
                    piste = mixage.piste(elements[2], elements[3])
                    if piste:
                        self._send(200, "audio/ogg", piste.read_bytes())
                    else:
                        self._send(404, "text/plain", "")
            elif p == "/api/analyse/job":
                # Atelier IA seulement (align_worker) : le prochain morceau à analyser (structure sonore)
                if self.client_address[0] != "127.0.0.1" or self.headers.get("Origin"):
                    self._send(403, "application/json", "null")
                    return
                import analyse_son
                self._send(200, "application/json", json.dumps(analyse_son.job(), ensure_ascii=False))
            elif p in ("/api/rythme/catalogue", "/api/rythme/classement", "/api/rythme/jeu"):
                # Jeu de rythme (touche J, rythme.py) : le catalogue, les deux classements, et la partie en cours
                import rythme
                if p == "/api/rythme/catalogue":
                    result = rythme.catalogue()
                elif p == "/api/rythme/classement":
                    result = rythme.classements()
                else:
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    try:
                        apres = int((q.get("apres") or ["0"])[0])
                    except ValueError:
                        apres = 0
                    result = rythme.etat((q.get("id") or [""])[0][:40], apres)
                self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
            elif p == "/api/rythme":
                # Morceau analysé (rythme_prevu) : analyse trouvée ? calée sur les kicks entendus ? où en est le morceau
                import rythme_prevu
                self._send(200, "application/json", json.dumps(rythme_prevu.etat(), ensure_ascii=False))
            elif p == "/api/potes":
                # Les potes retenus par Phospho (prénoms, visites ; jamais d'empreinte)
                import phospho_potes
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                self._send(200, "application/json", json.dumps(phospho_potes.liste(), ensure_ascii=False))
            elif p == "/api/radio":
                # La radio de Phospho : allumée ? le prochain morceau et son texte
                import phospho_radio
                self._send(200, "application/json", json.dumps(phospho_radio.statut(), ensure_ascii=False))
            elif p == "/api/analyse/status":
                # Combien de morceaux sont analysés, et celui en cours
                import analyse_son
                self._send(200, "application/json", json.dumps(analyse_son.status(), ensure_ascii=False))
            elif p == "/api/extraits/status":
                # Combien d'extraits sont prêts (aucun titre : le blind test ne doit rien dévoiler)
                import extraits
                self._send(200, "application/json", json.dumps(extraits.status(), ensure_ascii=False))
            elif p.startswith("/extraits/") and p.endswith(".ogg"):
                # Un extrait de 15 s, par son numéro (le nom ne dit pas le titre). Joué par Web Audio dans la page.
                import extraits
                f = extraits.chemin(p[len("/extraits/"):-len(".ogg")])
                if f:
                    self._send(200, "audio/ogg", f.read_bytes())
                else:
                    self._send(404, "text/plain", "Not found")
            elif p == "/api/align/job":
                if self.client_address[0] != "127.0.0.1" or self.headers.get("Origin"):
                    self._send(403, "application/json", "null")
                    return
                import karaoke_align
                self._send(200, "application/json", json.dumps(karaoke_align.job()))
            elif p == "/api/phospho/llm":
                import phospho_llm
                phospho_llm.available()
                self._send(200, "application/json", json.dumps(phospho_llm.status()))
            elif p == "/api/voice/status":
                import phospho_voice
                self._send(200, "application/json", json.dumps(phospho_voice.status()))
            elif p == "/api/vue/consigne":
                # Atelier IA seulement (vue_worker) : caméra allumée ou non, photo acceptée par Hedi
                import phospho_vue
                if (self.client_address[0] != "127.0.0.1" or self.headers.get("Origin")
                        or not phospho_vue.secrets.compare_digest(self.headers.get("X-Phospho-Worker", ""),
                                                                  phospho_vue.SECRET)):
                    self._send(403, "application/json", "{}")
                    return
                self._send(200, "application/json", json.dumps(phospho_vue.consigne(), ensure_ascii=False))
            elif p == "/api/vue/tele":
                # La télé de la chambre (ui/chambre/tele.js) : Hedi en direct, en 48 x 36 cases, ou rien (neige)
                import phospho_vue
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                self._send(200, "application/json", json.dumps(phospho_vue.tele()))
            elif p == "/api/pouls":
                # Ton pouls (pouls.py) : en direct, ou pendant un match (?match=<id>, pour le récap)
                import pouls
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                match_id = (q.get("match") or [""])[0][:80]
                result = {"direct": pouls.direct()}
                if match_id:
                    result["match"] = pouls.resume_match(match_id)
                self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
            elif p == "/api/vue":
                # Les yeux de Phospho : regard allumé, Hedi devant l'écran, dernière photo décrite
                import phospho_vue
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                self._send(200, "application/json", json.dumps(phospho_vue.status(), ensure_ascii=False))
            elif p == "/api/reglages":
                # La page de réglages (touche U, reglages.py) : le PC seulement, jamais une autre page web
                origin = self.headers.get("Origin")
                if (self.client_address[0] != "127.0.0.1"
                        or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"))):
                    self._send(403, "application/json", "{}")
                    return
                import reglages
                self._send(200, "application/json", json.dumps(reglages.etat(), ensure_ascii=False))
            elif p == "/api/gpu":
                # Les LED de la carte graphique (gpu_led.py, panneau 03 Éclairage) : le PC seulement
                origin = self.headers.get("Origin")
                if (self.client_address[0] != "127.0.0.1"
                        or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"))):
                    self._send(403, "application/json", "{}")
                    return
                import gpu_led
                self._send(200, "application/json", json.dumps(gpu_led.etat(), ensure_ascii=False))
            elif p=="/api/ia/status":
                from ia_workers import workers
                self._send(200, "application/json", json.dumps(workers.status()))
            elif p=="/api/health":
                import os
                import led_fans
                healthy = time.monotonic() - led_fans.last_progress < 30
                self._send(200 if healthy else 503, "application/json",
                           json.dumps({"service": "phosphor", "pid": os.getpid(), "ok": healthy}).encode())
            elif p=="/api/phospho/live":
                # Le vrai Phospho en direct pour la page /phospho (phospho_page.py) : flux d'évènements
                import phospho_page
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.send_header("X-Accel-Buffering", "no")
                    self.end_headers()
                    phospho_page.live_stream(self.wfile)
                except (ConnectionError, BrokenPipeError, OSError):
                    pass
                return
            elif p=="/api/events":
                # SSE endpoint for real-time state updates
                self._handle_sse()
                return
            elif p=="/api/ambience":
                import music_ambience
                self._send(200, "application/json", json.dumps(music_ambience.snapshot()))
            elif p=="/api/status":
                state=_get_state() if _get_state else {}
                try:
                    import led_fans as lf; state["led"]=lf.get_cfg()
                except Exception: state["led"]={}
                # Add viz mode
                try:
                    import render_audio_viz
                    state["viz_mode"] = render_audio_viz.get_viz_mode()
                except Exception:
                    state["viz_mode"] = "spectrum"
                # Cascade courante (lyrics / audio / idle) pour l'UI
                try:
                    import render
                    state["cascade"] = render._get_lyrics_cascade_mode()
                    state["lyrics_only"] = render.get_lyrics_only()
                except Exception:
                    state["cascade"] = None
                # Une musique joue-t-elle ? True / False, None si on ne sait pas.
                # Sert à la veille du panneau Paroles (ui/autres/veille.html, « Veille en caractères »).
                try:
                    import music_playback
                    state["music_on"] = music_playback.music_on()
                except Exception:
                    state["music_on"] = None
                # Add audio data for Phosphor UI
                try:
                    import bpm_source
                    state["bpm"] = bpm_source.get_bpm() or 0
                    state["level"] = bpm_source.get_level()
                    _, state["beat_seq"] = bpm_source.get_beat_event()
                except Exception:
                    state["bpm"] = 0
                    state["level"] = 0
                    state["beat_seq"] = 0
                # Add media state (track, position, duration, playing)
                try:
                    import lyrics_source
                    lyrics_state = lyrics_source.get_state()
                    if lyrics_state:
                        state["track"] = f"{lyrics_state.get('artist', '')} - {lyrics_state.get('title', '')}"
                        state["position"] = lyrics_state.get('raw_position') or lyrics_state.get('position', 0) or 0
                        state["duration"] = lyrics_source.get_duration()
                        # Vrai seulement si la lecture avance (avant : vrai dès qu'un
                        # morceau était connu, même en pause ou terminé).
                        state["playing"] = (bool(lyrics_state.get('playing'))
                                            and not lyrics_state.get('loading', False))
                    else:
                        state["track"] = None
                        state["position"] = 0
                        state["duration"] = 0
                        state["playing"] = False
                except Exception:
                    state["track"] = None
                    state["position"] = 0
                    state["duration"] = 0
                    state["playing"] = False
                self._send(200,"application/json",json.dumps(state))
            elif p=="/api/audio/data":
                # Get real-time audio data for visualization
                try:
                    import bpm_source
                    audio_data = {
                        "spectrum": bpm_source.get_viz_spectrum(),
                        "waveform": bpm_source.get_viz_waveform(),
                        "bands": {
                            "bass": bpm_source.get_viz_bands()[0],
                            "mid": bpm_source.get_viz_bands()[1],
                            "treble": bpm_source.get_viz_bands()[2]
                        },
                        "band_history": bpm_source.get_viz_band_history(),
                        "bpm": bpm_source.get_bpm() or 0,
                        "level": bpm_source.get_level(),
                        "beat_ts": bpm_source.get_beat_event()[0],
                        "beat_seq": bpm_source.get_beat_event()[1]
                    }
                    self._send(200,"application/json",json.dumps(audio_data, default=float))
                except Exception as e:
                    print(f"[API] Error getting audio data: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            elif p=="/api/auto/state":
                # Get auto mode state with scoring info
                auto_data = _get_auto_state()
                self._send(200,"application/json",json.dumps(auto_data))
            elif p=="/api/wrapped":
                # Wrapped : ?period=week|month|year|all&offset=0 (-1 = période précédente)
                try:
                    import wrapped
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    period = (q.get("period") or ["week"])[0]
                    try:
                        offset = int((q.get("offset") or ["0"])[0])
                    except ValueError:
                        offset = 0
                    self._send(200,"application/json",json.dumps(wrapped.stats(period, offset), ensure_ascii=False))
                except Exception as e:
                    print(f"[API] Error getting Wrapped: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            elif p=="/api/wrapped/now":
                import wrapped
                self._send(200,"application/json",json.dumps({"current": wrapped.tracker.current()}, ensure_ascii=False))
            elif p=="/api/translation":
                try:
                    import lyrics_translate as lt
                    self._send(200,"application/json",json.dumps({"enabled": lt.enabled(), "status": lt.translator.status,
                                                                  "installed": [f"{a}-{b}" for a, b in lt._installed()]}, ensure_ascii=False))
                except Exception as e:
                    self._send(200,"application/json",json.dumps({"enabled": False, "status": f"indisponible : {e}"}, ensure_ascii=False))
            elif p=="/api/cascade/lyrics-only":
                import render
                self._send(200,"application/json",json.dumps({"lyrics_only": render.get_lyrics_only()}))
            elif p=="/api/lyrics/state":
                # Get current lyrics position and state
                try:
                    self._send(200,"application/json",json.dumps(_lyrics_live_state()))
                except Exception as e:
                    print(f"[API] Error getting lyrics state: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            elif p=="/api/valorant":
                # Stats Valorant (client local + HenrikDev) pour la carte du dashboard
                try:
                    import valorant_source
                    self._send(200,"application/json",json.dumps(valorant_source.snapshot()))
                except Exception as e:
                    print(f"[API] Error getting Valorant state: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            elif p=="/api/valorant/screen":
                # Lecture de l'écran en partie (valo_hud) : état léger, à interroger souvent
                try:
                    import valorant_source
                    self._send(200,"application/json",json.dumps(valorant_source.screen_snapshot()))
                except Exception as e:
                    print(f"[API] Error getting Valorant screen state: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            elif p=="/api/valorant/matches":
                # Toutes les games connues, pour choisir le récap à ouvrir
                try:
                    import valorant_source
                    self._send(200,"application/json",json.dumps(valorant_source.match_list()))
                except Exception as e:
                    print(f"[API] Error listing Valorant matches: {e}")
                    self._send(500,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
            elif p.startswith("/api/valorant/recap/"):
                # Récap complet d'une game au choix (lu chez Riot ou HenrikDev, puis gardé)
                try:
                    import valorant_source
                    self._send(200,"application/json",json.dumps(valorant_source.recap_for(p[len("/api/valorant/recap/"):])))
                except Exception as e:
                    print(f"[API] Error getting Valorant recap: {e}")
                    self._send(500,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
            elif p=="/api/valorant/deathmap":
                # Deathmap (touche D) : chaque mort placée sur le plan de sa map (valorant_maps.py)
                try:
                    import valorant_source
                    self._send(200,"application/json",json.dumps(valorant_source.deathmap(), ensure_ascii=False, separators=(",",":")))
                except Exception as e:
                    print(f"[API] Error building Valorant deathmap: {e}")
                    self._send(500,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
            elif p=="/api/zapping":
                # Zapping (touche Z) : les clips NVIDIA (Alt+F10) reliés au match et à la manche (zapping.py)
                try:
                    import zapping
                    force = "force" in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    self._send(200,"application/json",json.dumps(zapping.liste(force), ensure_ascii=False))
                except Exception as e:
                    print(f"[API] Error listing zapping clips: {e}")
                    self._send(500,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
            elif p.startswith("/zapping/") and p.endswith(".mp4"):
                # Un clip, envoyé en morceaux (Range) pour pouvoir avancer dans la vidéo
                import zapping
                n = p[len("/zapping/"):-len(".mp4")]
                if n.isdigit():
                    zapping.envoyer(self, int(n))
                else:
                    self._send(404,"text/plain","Not found")
            elif p.startswith("/maps/") and p.endswith(".png"):
                # Plan d'une map vu de dessus, téléchargé une fois dans maps_icons/<map>.png
                import valorant_maps
                slug = p[len("/maps/"):-len(".png")]
                f = valorant_maps.icon_path(slug) if re.fullmatch(r"[a-z0-9]{1,40}", slug) else None
                if f:
                    self._send(200,"image/png",f.read_bytes())
                else:
                    self._send(404,"text/plain","Not found")
            elif p=="/api/phospho/kit":
                try:
                    import phospho_solo
                    self._send(200,"application/json",json.dumps({"version":phospho_solo.version(),"ready":phospho_solo.ready()}))
                except Exception as e:
                    self._send(200,"application/json",json.dumps({"version":"","error":str(e)[:200]}))
            elif p=="/api/panel":
                # État de l'écran du boîtier : connecté ou non (bandeau « rebranche l'écran » du dashboard)
                try:
                    import os as _os, time as _t
                    import panel as _pm
                    st = dict(_pm.status)
                    st["for_s"] = round(_t.time() - st.get("since", _t.time()))
                    st["note"] = _os.environ.get("BOX_SCREEN_PANEL_NOTE")
                    self._send(200,"application/json",json.dumps(st))
                except Exception as e:
                    self._send(200,"application/json",json.dumps({"ok":None,"error":str(e)[:200]}))
            elif p=="/api/pc":
                # Santé du PC (CPU, RAM, GPU, disques, réseau, processus) pour le dashboard
                try:
                    import pc_health
                    self._send(200,"application/json",json.dumps(pc_health.snapshot()))
                except Exception as e:
                    self._send(200,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
            elif p.startswith("/agents/") and p.endswith(".img"):
                # Image d'agent déposée par l'utilisateur dans agents_icons/<agent>.png|.webp|.jpg
                slug = p[len("/agents/"):-len(".img")]
                types = {".png":"image/png",".webp":"image/webp",".jpg":"image/jpeg",".jpeg":"image/jpeg"}
                found = None
                if re.fullmatch(r"[a-z0-9-]{1,40}", slug):
                    for ext,ct in types.items():
                        f = Path(__file__).parent / "agents_icons" / (slug + ext)
                        if f.is_file():
                            found = (f,ct)
                            break
                if found:
                    self._send(200,found[1],found[0].read_bytes())
                else:
                    self._send(404,"text/plain","Not found")
            elif p.startswith("/agents/") and p.endswith(".txt"):
                # Artworks ASCII des agents, déposés dans agents_ascii/<agent>.txt (ex. reyna.txt)
                slug = p[len("/agents/"):-len(".txt")]
                f = Path(__file__).parent / "agents_ascii" / (slug + ".txt")
                if re.fullmatch(r"[a-z0-9-]{1,40}", slug) and f.is_file():
                    self._send(200,"text/plain; charset=utf-8",f.read_text(encoding="utf-8",errors="replace"))
                else:
                    self._send(404,"text/plain","Not found")
            elif p.startswith("/skip/") and p.endswith(".webp"):
                # Skip, le copain de Phospho (ui/chambre/skip.js) : ses deux planches d'images, dans le dossier skip/
                nom = p[len("/skip/"):-len(".webp")]
                f = Path(__file__).parent / "skip" / (nom + ".webp")
                if re.fullmatch(r"[a-z]{1,20}", nom) and f.is_file():
                    self._send(200,"image/webp",f.read_bytes())
                else:
                    self._send(404,"text/plain","Not found")
            elif p == "/api/skip/garde":
                # Skip monte la garde (skip_garde.py) : calme, analyse, menace ou garde
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                import skip_garde
                self._send(200, "application/json", json.dumps(skip_garde.etat()))
            elif p == "/api/skip/langue":
                # Le carnet des signes de Skip et Phospho (skip_langue.py). Jamais le sens d'un signe pas percé.
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                import skip_langue
                self._send(200, "application/json", json.dumps(skip_langue.vue(), ensure_ascii=False))
            elif p == "/api/cache":
                # Le cache-cache (cache_cache.py) : la partie en cours, pour la page qui se recharge
                if self.client_address[0] != "127.0.0.1":
                    self._send(403, "application/json", "{}")
                    return
                import cache_cache
                self._send(200, "application/json", json.dumps(cache_cache.etat(), ensure_ascii=False))
            elif p.startswith("/skip/voix/") and p.endswith(".ogg"):
                # Une phrase de Skip (skip_voix.py), jouée par Web Audio (ui/chambre/skip_voix.js). Le PC seulement.
                import skip_voix
                f = skip_voix.chemin(p[len("/skip/voix/"):-len(".ogg")]) if self.client_address[0] == "127.0.0.1" else None
                if f:
                    self._send(200, "audio/ogg", f.read_bytes())
                else:
                    self._send(404, "text/plain", "Not found")
            elif p == "/api/skip/job":
                # Atelier IA seulement (align_worker) : le prochain morceau où couper des phrases pour Skip
                if self.client_address[0] != "127.0.0.1" or self.headers.get("Origin"):
                    self._send(403, "application/json", "null")
                    return
                import skip_voix
                self._send(200, "application/json", json.dumps(skip_voix.job(), ensure_ascii=False))
            elif p == "/api/skip/status":
                # Où en est le vocabulaire de Skip
                import skip_voix
                self._send(200, "application/json", json.dumps(skip_voix.statut(), ensure_ascii=False))
            elif p=="/api/led/color":
                # Get current LED fan color
                try:
                    led_data = _sse_get_led_color()
                    self._send(200,"application/json",json.dumps(led_data))
                except Exception as e:
                    print(f"[API] Error getting LED color: {e}")
                    self._send(500,"application/json",json.dumps({"error": str(e)}))
            else:
                self._send(404,"text/plain","Not found")
        except Exception as e:
            print(f"[HTTP] GET error: {e}")
            self._send(500,"text/plain",f"Error: {e}")

    def _local_panel_post(self) -> bool:
        if self.client_address[0] != "127.0.0.1":
            return False
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        try:
            url = urllib.parse.urlsplit(origin)
        except ValueError:
            return False
        return (url.scheme in ("http", "https") and bool(url.netloc)
                and url.netloc == self.headers.get("Host")
                and not (url.path or url.query or url.fragment))

    def do_POST(self):
        try:
            parts=[urllib.parse.unquote(x) for x in urllib.parse.urlparse(self.path).path.split("/") if x]
            if len(parts)>=2 and parts[0]=="api":
                k=parts[1]
                if k == "voice" and len(parts) == 3:
                    import phospho_voice as voice
                    action = parts[2]
                    origin = self.headers.get("Origin")
                    size = int(self.headers.get("Content-Length", 0))
                    if (self.client_address[0] != "127.0.0.1" or not 0 < size <= 16384
                            or self.headers.get_content_type() != "application/json"
                            or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"))):
                        self._send(403, "application/json", "{}")
                        return
                    body = _read_json_body(self)
                    if action == "listen":
                        result = {"ok": voice.listen()}
                    elif action == "couper":            # un clic sur Phospho : il se tait
                        result = {"ok": voice.couper()}
                    elif action == "settings":
                        try:
                            voice.configure(body)
                        except ValueError:
                            self._send(400, "application/json", "{}")
                            return
                        result = voice.status()
                    elif (not origin and voice.secrets.compare_digest(
                            self.headers.get("X-Phospho-Worker", ""), voice.SECRET)):
                        if action == "levels":
                            ok = voice.update_levels(body, lambda levels: _sse_broadcast("phospho_voice", levels))
                            result = {"ok": ok}
                        else:
                            result = voice.command(action, body, _lyrics_live_state)
                    else:
                        self._send(403, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result))
                    return
                if parts == ["api", "etapes", "essai"]:
                    # Une étape pour de faux, tout de suite (python3 etapes.py --essai) : le PC seulement
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import etapes
                    self._send(200, "application/json", json.dumps(etapes.essai(), ensure_ascii=False))
                    return
                if parts == ["api", "skip", "maintenant"]:
                    # python3 skip_voix.py --maintenant : couper et trier ses phrases sans attendre le repos du PC
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import skip_voix
                    self._send(200, "application/json", json.dumps(skip_voix.maintenant(), ensure_ascii=False))
                    return
                if parts == ["api", "skip", "suivant"]:
                    # Clic sur Skip dans la chambre (ui/chambre/skip.js) : morceau suivant, comme « Phospho, suivant »
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import phospho_reponses
                    phospho_reponses._suivant({})
                    self._send(200, "application/json", '{"ok": true}')
                    return
                if parts[:3] == ["api", "skip", "langue"] and parts[3:] in (["vu"], ["deviner"], ["chambre"], ["essai"]):
                    # Leur langue (skip_langue.py) : échange vu, mot proposé, chambre ouverte, essai
                    if (not self._local_panel_post() or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 2048):
                        self._send(403, "application/json", "{}")
                        return
                    import skip_langue
                    self._send(200, "application/json", json.dumps(skip_langue.recevoir(parts[3], _read_json_body(self)), ensure_ascii=False))
                    return
                if parts[:2] == ["api", "cache"] and parts[2:] in (["pris"], ["fin"], ["essai"]):
                    # Le cache-cache (cache_cache.py) : il est caché, la partie est finie, ou essai
                    if (not self._local_panel_post() or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 2048):
                        self._send(403, "application/json", "{}")
                        return
                    import cache_cache
                    self._send(200, "application/json", json.dumps(cache_cache.recevoir(parts[2], _read_json_body(self)), ensure_ascii=False))
                    return
                if parts[:3] == ["api", "skip", "garde"] and parts[3:] in (["vu"], ["essai"]):
                    # Clic sur Skip pendant une alerte, ou la scène pour de faux (python3 skip_garde.py --essai)
                    if (not self._local_panel_post() or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 2048):
                        self._send(403, "application/json", "{}")
                        return
                    import skip_garde
                    corps = _read_json_body(self)
                    result = (skip_garde.vu() if parts[3] == "vu" else
                              skip_garde.essai(str(corps.get("scene") or "tout") if isinstance(corps, dict) else "tout"))
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if parts == ["api", "gpu"]:
                    # Un réglage des LED de la carte graphique (gpu_led.py) : posé par son fil, sans attendre
                    if (not self._local_panel_post() or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 2048):
                        self._send(403, "application/json", "{}")
                        return
                    import gpu_led
                    try:
                        result = gpu_led.regler(_read_json_body(self))
                    except ValueError as exc:
                        self._send(400, "application/json", json.dumps({"erreur": str(exc)}, ensure_ascii=False))
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if parts == ["api", "reglages"]:
                    # La page de réglages (touche U) : un réglage à la fois, dans son fichier (reglages.py)
                    if (not self._local_panel_post() or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 4096):
                        self._send(403, "application/json", "{}")
                        return
                    import reglages
                    body = _read_json_body(self)
                    try:
                        result = (reglages.essayer_voix() if body.get("essai") == "voix"
                                  else reglages.changer(body.get("cle"), body.get("valeur")))
                    except ValueError as exc:
                        self._send(400, "application/json", json.dumps({"erreur": str(exc)}, ensure_ascii=False))
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if len(parts) == 3 and parts[1] == "vue" and parts[2] in ("etat", "photo", "tele", "touche", "pote", "pouls"):
                    # Les yeux de Phospho. etat, photo et tele : le worker (clé secrète). touche : la page (touche O).
                    import phospho_vue
                    origin = self.headers.get("Origin")
                    if (self.client_address[0] != "127.0.0.1" or self.headers.get_content_type() != "application/json"
                            or not 0 <= int(self.headers.get("Content-Length", 0) or 0) <= 16384):
                        self._send(403, "application/json", "{}")
                        return
                    if parts[2] == "touche":
                        if origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"):
                            self._send(403, "application/json", "{}")
                            return
                        result = phospho_vue.touche()
                    elif origin or not phospho_vue.secrets.compare_digest(
                            self.headers.get("X-Phospho-Worker", ""), phospho_vue.SECRET):
                        self._send(403, "application/json", "{}")
                        return
                    else:
                        body = _read_json_body(self)
                        import pouls
                        recoit = {"etat": phospho_vue.etat, "photo": phospho_vue.photo, "tele": phospho_vue.tele_recue,
                                  "pote": phospho_vue.pote_recu, "pouls": pouls.recu}
                        result = {"ok": recoit[parts[2]](body)}
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if parts == ["api", "mixage", "ouvrir"]:
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import lyrics_source
                    import mixage
                    self._send(200, "application/json", json.dumps(mixage.demander(lyrics_source.youtube_now())))
                    return
                if k in ("analyse", "mixage", "skip") and len(parts) == 3 and parts[2] in ("result", "heartbeat"):
                    # Atelier IA : même contrôle que les extraits juste en dessous
                    if (self.client_address[0] != "127.0.0.1" or self.headers.get("Origin")
                            or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0)) <= 100_000):
                        self._send(403, "application/json", "false")
                        return
                    if k == "mixage":
                        import mixage as atelier
                    elif k == "skip":
                        import skip_voix as atelier
                    else:
                        import analyse_son as atelier
                    body = _read_json_body(self)
                    ok = (atelier.finish(body) if parts[2] == "result"
                          else atelier.heartbeat(body.get("id")))
                    self._send(200, "application/json", json.dumps(ok))
                    return
                if parts in (["api", "extraits", "result"], ["api", "extraits", "heartbeat"]):
                    # Atelier IA : même contrôle que le karaoké juste en dessous
                    if (self.client_address[0] != "127.0.0.1" or self.headers.get("Origin")
                            or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0)) <= 100_000):
                        self._send(403, "application/json", "false")
                        return
                    import extraits
                    body = _read_json_body(self)
                    ok = (extraits.finish(body) if parts[2] == "result"
                          else extraits.heartbeat(body.get("id")))
                    self._send(200, "application/json", json.dumps(ok))
                    return
                if len(parts) == 3 and parts[:2] == ["api", "classement"]:
                    # Classement du dimanche : Phospho dit une phrase, les LED flashent, l'émission est vue
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import phospho_classement
                    body = _read_json_body(self) or {}
                    if parts[2] == "dire":
                        result = phospho_classement.parler(body.get("i"))
                    elif parts[2] == "vu":
                        result = phospho_classement.vu()
                    elif parts[2] == "led":
                        try:
                            import led_fans
                            result = {"ok": led_fans.effet(str(body.get("kind") or ""))}
                        except Exception as e:
                            result = {"ok": False, "error": type(e).__name__}
                    else:
                        self._send(404, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if parts == ["api", "phospho", "inventions", "vu"]:
                    # Le labo a montré ce que Phospho avait à dire sur son chantier : il ne le redit pas
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import phospho_inventions
                    body = _read_json_body(self) or {}
                    ok = phospho_inventions.vu(str(body.get("cle") or "")[:40])
                    self._send(200, "application/json", json.dumps({"ok": ok}))
                    return
                if parts == ["api", "habitants", "nes"]:
                    # Un fondateur vient de sortir de son tube dans le labo (habitants.py)
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import habitants
                    body = _read_json_body(self) or {}
                    self._send(200, "application/json", json.dumps({"ok": habitants.naitre(str(body.get("id") or "")[:40])}))
                    return
                if len(parts) == 3 and parts[:2] == ["api", "rythme"]:
                    # Jeu de rythme (touche J) : la page envoie chaque frappe tout de suite, le serveur juge (rythme.py)
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import rythme
                    body = _read_json_body(self) or {}
                    pid, action = str(body.get("id") or "")[:40], parts[2]
                    if action == "frappe":
                        try:
                            age = float(body.get("age") or 0)
                        except (TypeError, ValueError):
                            age = 0.0
                        result = rythme.frappe(pid, str(body.get("piste") or ""), age)
                    elif action == "nouvelle":
                        result = rythme.nouvelle(cle=str(body.get("cle") or "")[:200] or None,
                                                 en_cours=bool(body.get("en_cours")), calibrer=bool(body.get("calibrer")))
                    elif action == "abandon":
                        result = rythme.abandon(pid)
                    else:
                        self._send(404, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if len(parts) == 3 and parts[:2] == ["api", "salon"]:
                    # Le salon des potes (salon.py) : rejoindre, répondre, quitter depuis un téléphone ; retirer depuis le PC
                    import salon
                    action = parts[2]
                    origin = self.headers.get("Origin")
                    if (not 0 < int(self.headers.get("Content-Length", 0) or 0) <= 2048
                            or self.headers.get_content_type() != "application/json"
                            or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"))):
                        self._send(403, "application/json", "{}")
                        return
                    body = _read_json_body(self) or {}
                    jeton = str(body.get("t") or "")[:40]
                    if action == "rejoindre":
                        result = salon.rejoindre(body.get("code"), body.get("nom"), jeton)
                    elif action == "reponse":
                        import blindtest
                        if salon.joueur(jeton) is None:
                            result = {"ok": False, "perdu": True}
                        elif not salon.peut_repondre(jeton):
                            result = {"ok": False, "vite": True}
                        else:
                            result = blindtest.reponse_pote(jeton, str(body.get("texte") or "")[:120])
                    elif action == "quitter":
                        result = {"ok": salon.quitter(jeton)}
                    elif action == "retirer":
                        if not self._local_panel_post():
                            self._send(403, "application/json", "{}")
                            return
                        result = {"ok": salon.retirer(body.get("id"))}
                    else:
                        self._send(404, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if len(parts) == 3 and parts[:2] == ["api", "blindtest"]:
                    # Blind test (touche Q) : la page mène la partie, le serveur juge (blindtest.py)
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import blindtest
                    body = _read_json_body(self) or {}
                    pid, i = str(body.get("id") or "")[:40], body.get("i")
                    action = parts[2]
                    if action == "nouvelle":
                        joueurs = None
                        if body.get("salon"):
                            import salon
                            joueurs = salon.presents()
                        if body.get("salon") and not joueurs:
                            result = {"ok": False, "message": "Personne n'a encore scanné le QR code."}
                        else:
                            result = blindtest.nouvelle(joueurs=joueurs)
                            if not joueurs and result.get("ok"):
                                import salon
                                result["potes"] = len(salon.presents())   # des téléphones attendent : la page ouvre le salon
                    elif action == "manche":
                        result = blindtest.manche(pid, i)
                    elif action == "reponse":
                        result = blindtest.reponse(pid, i, str(body.get("texte") or "")[:120])
                    elif action == "fin":
                        result = blindtest.fin(pid, i)
                    elif action == "terminer":
                        result = blindtest.terminer(pid)
                    elif action == "abandon":
                        result = blindtest.abandon(pid)
                    else:
                        self._send(404, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result, ensure_ascii=False))
                    return
                if parts == ["api", "extraits", "youtube"]:
                    # La page joue un extrait : YouTube en pause, puis reprise (seulement si c'est nous qui l'avons arrêté)
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    import extraits
                    action = (_read_json_body(self) or {}).get("action")
                    ok = (extraits.pause_youtube() if action == "pause"
                          else extraits.reprise_youtube() if action == "reprise" else False)
                    self._send(200, "application/json", json.dumps({"ok": ok}))
                    return
                if parts in (["api", "align", "result"], ["api", "align", "heartbeat"]):
                    if (self.client_address[0] != "127.0.0.1" or self.headers.get("Origin")
                            or self.headers.get_content_type() != "application/json"
                            or not 0 < int(self.headers.get("Content-Length", 0)) <= 2_000_000):
                        self._send(403, "application/json", "false")
                        return
                    import karaoke_align
                    body = _read_json_body(self)
                    ok = (karaoke_align.finish(body) if parts[2] == "result"
                          else karaoke_align.heartbeat(body.get("id")))
                    self._send(200, "application/json", json.dumps(ok))
                    return
                if parts == ["api", "phospho", "llm"]:
                    origin = self.headers.get("Origin")
                    if (self.client_address[0] != "127.0.0.1"
                            or origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host")
                            or self.headers.get_content_type() != "application/json"):
                        self._send(403, "application/json", "{}")
                        return
                    import phospho_llm
                    try:
                        result = phospho_llm.configure(_read_json_body(self))
                    except ValueError:
                        self._send(400, "application/json", "{}")
                        return
                    self._send(200, "application/json", json.dumps(result))
                    return
                if parts in (["api", "phospho", "gouts", "chouchou"], ["api", "phospho", "gouts", "tirage"]):
                    origin = self.headers.get("Origin")
                    size = int(self.headers.get("Content-Length", 0))
                    if (not 0 < size <= 4096 or self.headers.get_content_type() != "application/json"
                            or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host"))):
                        self._send(403, "application/json", "{}")
                        return
                    import phospho_gouts
                    import phospho_humeur
                    body = _read_json_body(self)
                    if phospho_humeur.in_game():
                        self._send(409, "application/json", json.dumps({"error": "Phospho est en partie."}))
                        return
                    try:
                        if parts[3] == "chouchou":
                            changed = phospho_gouts.import_favorite(body)
                            state = phospho_gouts.update()
                        else:
                            changed, state = phospho_gouts.reroll()
                    except ValueError as exc:
                        self._send(400, "application/json", json.dumps({"error": str(exc)}))
                        return
                    except OSError:
                        self._send(500, "application/json", json.dumps({"error": "Goûts non sauvegardés."}))
                        return
                    self._send(200, "application/json", json.dumps({"ok": True, "changed": changed, "gouts": state}))
                    return
                if parts in (["api", "phospho", "visit"], ["api", "phospho", "learn"],
                             ["api", "phospho", "humeur"], ["api", "phospho", "like"], ["api", "phospho", "vie"],
                             ["api", "phospho", "theremine"], ["api", "phospho", "dressing"]):
                    origin = self.headers.get("Origin")
                    if (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host")
                            or self.headers.get_content_type() != "application/json"):
                        self._send(403, "application/json", '{"error":"Origine refusée"}')
                        return
                    try:
                        body = _read_json_body(self)
                        if parts[2] == "humeur":
                            import phospho_humeur
                            event = body.get("event")
                            if event not in ("caresse", "danse"):
                                raise ValueError("Événement d'humeur inconnu.")
                            result = {"ok": (event != "danse" or not phospho_humeur.in_game())
                                      and phospho_humeur.record(event)}
                        elif parts[2] == "visit":
                            import phospho_desktop
                            if not isinstance(body.get("on"), bool):
                                raise ValueError("Destination inconnue.")
                            phospho_desktop.visit(body["on"], _lyrics_live_state)
                            result = {"desktop": phospho_desktop.active()}
                        elif parts[2] == "like":
                            import phospho_memory
                            result = {"ok": phospho_memory.like(body.get("id"))}
                        elif parts[2] == "vie":
                            # Hedi a ouvert la chambre : la dernière nuit de Phospho n'est plus « nouvelle »
                            import phospho_vie
                            if body.get("vu") is not True:
                                raise ValueError("Demande inconnue.")
                            result = {"ok": phospho_vie.seen()}
                        elif parts[2] == "theremine":
                            # La page a joué le spectacle de la leçon n : il n'attend plus d'être montré
                            import phospho_theremine
                            if not phospho_theremine.joue(body.get("joue")):
                                raise ValueError("Leçon inconnue.")
                            result = {"ok": True}
                        elif parts[2] == "dressing":
                            # Hedi choisit la tenue ou le bas (null : il rend le choix à Phospho), ou la page a annoncé une tenue neuve
                            import phospho_dressing
                            if "tenue" in body:
                                if not phospho_dressing.imposer(body["tenue"]):
                                    raise ValueError("Tenue inconnue.")
                            elif "bas" in body:
                                if not phospho_dressing.imposer_bas(body["bas"]):
                                    raise ValueError("Bas inconnu.")
                            elif "dit" in body:
                                phospho_dressing.dit(body["dit"])
                            else:
                                raise ValueError("Demande inconnue.")
                            result = phospho_dressing.view()
                        else:
                            import phospho_memory
                            result = phospho_memory.state(_lyrics_live_state, lesson=body)
                        self._send(200, "application/json", json.dumps(result))
                    except ValueError as exc:
                        self._send(400, "application/json", json.dumps({"error": str(exc)}))
                    return
                if k=="phospho" and len(parts)==4 and parts[2]=="kit":
                    # Visages de Phospho exportés par la page : il s'anime tout seul quand la page dort
                    try:
                        n=int(self.headers.get("Content-Length") or 0)
                        if n<=0 or n>4_000_000: raise ValueError("Image vide ou trop grosse.")
                        data=self.rfile.read(n)
                        if parts[3].endswith(".svg"):
                            # Le dessin entier pour la page /phospho : seulement depuis le dashboard du PC
                            if not self._local_panel_post():
                                self._send(403,"application/json","{}")
                                return
                            import phospho_page
                            phospho_page.save_svg(parts[3][:-len(".svg")], data)
                            self._send(200,"application/json",'{"ok":true}')
                            return
                        import phospho_solo
                        if parts[3]=="version": phospho_solo.set_version(data.decode("utf-8","replace"))
                        else: phospho_solo.save(parts[3], data)
                        self._send(200,"application/json",'{"ok":true}')
                    except Exception as e:
                        self._send(400,"application/json",json.dumps({'ok':False,'error':str(e)[:200]}))
                    return
                if k=="phospho" and len(parts)==3 and parts[2]=="live":
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    # La pose de Phospho envoyée par le dashboard, pour la page /phospho (phospho_page.py)
                    try:
                        n=int(self.headers.get("Content-Length") or 0)
                        import phospho_page
                        self._send(200,"application/json",json.dumps(phospho_page.live_post(self.rfile.read(n) if n>0 else b"")))
                    except Exception as e:
                        self._send(400,"application/json",json.dumps({"ok":False,"error":str(e)[:200]}))
                    return
                if k=="phospho" and len(parts)==3 and parts[2]=="frame":
                    if not self._local_panel_post():
                        self._send(403, "application/json", "{}")
                        return
                    # Image de Phospho envoyée par la page : recopiée sur l'écran du boîtier
                    try:
                        n=int(self.headers.get("Content-Length") or 0)
                        data=self.rfile.read(n) if n>0 else b""
                        import phospho_mirror
                        phospho_mirror.receive(data, self.headers.get("X-Phospho-Accent"))
                        self._send(200,"application/json",'{"ok":true}')
                    except Exception as e:
                        self._send(200,"application/json",json.dumps({'ok':False,'error':str(e)}))
                    return
                if k=="ambience" and len(parts)==3:
                    import music_ambience
                    result = music_ambience.action(parts[2])
                    self._send(200 if result['ok'] else 400, "application/json", json.dumps(result))
                    return
                if k=="mode" and len(parts)>=3 and _switch:
                    _do_mode(parts[2])
                    self._send(200,"application/json",'{"ok":true}')
                    return
                if k=="hud" and len(parts)>=3 and _switch_hud:
                    _do_hud(parts[2])
                    self._send(200,"application/json",'{"ok":true}')
                    return
                if k=="led" and len(parts)==4:
                    _do_led(parts[2],parts[3])
                    self._send(200,"application/json",'{"ok":true}')
                    return
                if k=="viz" and len(parts)>=3:
                    _do_viz(parts[2])
                    self._send(200,"application/json",'{"ok":true}')
                    return
                if k=="youtube-position":
                    video_mixage = _do_youtube_position(self)
                    import mixage
                    # Phospho DJ : une vidéo en attente part dans la réponse, l'extension l'ouvre dans cet onglet
                    reply = {"ok": True, "mixage": mixage.ouvrir(video_mixage)}
                    try:
                        import phospho_dj
                        address = phospho_dj.seen()
                        if address:
                            reply["navigate"] = address
                    except Exception as e:
                        print(f"[DJ] {type(e).__name__}: {e}")
                    try:
                        import extraits                     # un extrait joue : « pause »
                        reply.update(extraits.ordre_youtube("position"))
                    except Exception as e:
                        print(f"[Extraits] {type(e).__name__}: {e}")
                    try:
                        import phospho_radio                # la radio : baisse / remonte le son, pause en fin d'émission
                        reply.update(phospho_radio.ordre_youtube("position"))
                    except Exception as e:
                        print(f"[Radio] {type(e).__name__}: {e}")
                    self._send(200,"application/json",json.dumps(reply))
                    return
                if k=="youtube-alive":
                    # Onglet YouTube ouvert mais en pause : il se signale, et peut recevoir la vidéo que Phospho DJ veut lancer
                    reply = {"ok": True}
                    try:
                        import phospho_dj
                        address = phospho_dj.seen()
                        if address:
                            reply["navigate"] = address
                    except Exception as e:
                        print(f"[DJ] {type(e).__name__}: {e}")
                    try:
                        import extraits                     # l'extrait est fini : « reprise »
                        reply.update(extraits.ordre_youtube("vie"))
                    except Exception as e:
                        print(f"[Extraits] {type(e).__name__}: {e}")
                    try:
                        import phospho_radio
                        reply.update(phospho_radio.ordre_youtube("vie"))
                    except Exception as e:
                        print(f"[Radio] {type(e).__name__}: {e}")
                    self._send(200,"application/json",json.dumps(reply))
                    return
                if k=="phospho-dj":
                    # Capsule de la chambre : relance une vidéo déjà écoutée (identifiant YouTube seulement)
                    if not self._local_panel_post():
                        self._send(403,"application/json","{}")
                        return
                    try:
                        import phospho_dj
                        size = int(self.headers.get("Content-Length", 0))
                        body = json.loads(self.rfile.read(size).decode()) if 0 < size <= 1024 else {}
                        how = phospho_dj.play(body.get("vid") if isinstance(body, dict) else None)
                        self._send(200,"application/json",json.dumps({"ok": True, "how": how}))
                    except ValueError:
                        self._send(400,"application/json",'{"ok":false}')
                    return
                if k=="lyrics-search":
                    _do_lyrics_search(self)
                    return
                if k=="lyrics-manual-search":
                    _do_lyrics_manual_search(self)
                    return
                if k=="lyrics-candidates":
                    _do_lyrics_candidates(self)
                    return
                if k=="lyrics-choose":
                    _do_lyrics_choose(self)
                    return
                if k=="lyrics-choice-reset":
                    _do_lyrics_choice_reset(self)
                    return
                if k=="lyrics-flag-temp":
                    _do_lyrics_flag_temp(self)
                    return
                if k=="lyrics-flag-perm":
                    _do_lyrics_flag_perm(self)
                    return
                if k=="translation" and len(parts)>=3:
                    # Touche T du dashboard : afficher / masquer la traduction (boîtier et dashboard)
                    try:
                        import lyrics_translate as lt
                        v = lt.set_enabled(parts[2].lower() in ("on","true","1"))
                        self._send(200,"application/json",json.dumps({'ok':True,'enabled':v}))
                    except Exception as e:
                        self._send(200,"application/json",json.dumps({'ok':False,'error':str(e)}))
                    return
                if k=="cascade" and len(parts)>=4 and parts[2]=="lyrics-only":
                    v = parts[3].lower() in ("on","true","1")
                    try:
                        import render
                        render.set_lyrics_only(v)
                        self._send(200,"application/json",json.dumps({'ok':True,'lyrics_only':v}))
                    except Exception as e:
                        self._send(200,"application/json",json.dumps({'ok':False,'error':str(e)}))
                    return
                if k=="wrapped" and len(parts)>=3 and parts[2]=="panel":
                    # Lance tout de suite le défilé du Wrapped de la semaine sur l'écran du boîtier
                    import wrapped_panel
                    wrapped_panel.start(manual=True)
                    self._send(200,"application/json",json.dumps({'ok':True}))
                    return
                if k=="wrapped" and len(parts)>=3 and parts[2]=="exclude":
                    # {"artist": "...", "excluded": true|false} : ne plus compter (ou recompter) un artiste / une chaîne
                    try:
                        import wrapped
                        data = _read_json_body(self)
                        result = wrapped.set_excluded(data.get("artist", ""), data.get("excluded", True))
                        self._send(200 if result.get("ok") else 400,"application/json",json.dumps(result, ensure_ascii=False))
                    except Exception as e:
                        self._send(400,"application/json",json.dumps({'ok':False,'error':str(e)}))
                    return
                if k=="cascade" and len(parts)>=4 and parts[2]=="force-viz":
                    v = parts[3].lower() in ("on","true","1")
                    try:
                        import render
                        render.set_force_viz(v)
                        self._send(200,"application/json",json.dumps({'ok':True,'force_viz':v}))
                    except Exception as e:
                        self._send(200,"application/json",json.dumps({'ok':False,'error':str(e)}))
                    return
                if k=="valorant" and len(parts)>=3:
                    import valorant_source
                    if parts[2]=="refresh":
                        valorant_source.refresh_now()
                        self._send(200,"application/json",'{"ok":true}')
                    elif parts[2]=="alert":
                        if (not self._local_panel_post()
                                or self.headers.get_content_type() != "application/json"):
                            self._send(403, "application/json", "{}")
                            return
                        # Alerte « commentaire » du dashboard : affichée en grand sur l'écran du boîtier
                        n = int(self.headers.get("Content-Length") or 0)
                        try:
                            body = json.loads(self.rfile.read(min(n, 4096)).decode("utf-8") or "{}")
                        except Exception:
                            body = {}
                        import panel_alerts
                        event = body.get("round_event")
                        extra = {"round_event": event} if isinstance(event, dict) else {}
                        if isinstance(body.get("key"), str) and body["key"]:
                            extra["key"] = body["key"]        # même événement venu de plusieurs pages : un seul passe
                            if isinstance(body.get("cooldown_ms"), (int, float)):
                                extra["cooldown_ms"] = int(body["cooldown_ms"])
                        panel_alerts.push(body.get("text"), body.get("label") or "Commentaire",
                                          body.get("kind") or "", int(body.get("life_ms") or 6000), **extra)
                        self._send(200,"application/json",'{"ok":true}')
                    elif parts[2]=="panel" and len(parts)>=4:
                        ok = valorant_source.set_panel(parts[3])
                        self._send(200 if ok else 400,"application/json",json.dumps({'ok':ok,'panel':parts[3]}))
                    else:
                        self._send(400,"application/json",'{"ok":false}')
                    return
                if k=="auto-enable":
                    result = _do_auto_enable()
                    self._send(200,"application/json",json.dumps(result))
                    return
                if k=="auto-disable":
                    result = _do_auto_disable()
                    self._send(200,"application/json",json.dumps(result))
                    return
                if k=="lyrics-offset" and len(parts)>=3:
                    result = _do_lyrics_offset(parts[2])
                    self._send(200,"application/json",json.dumps(result))
                    return
            self._send(400,"application/json",'{"ok":false}')
        except Exception as e:
            print(f"[HTTP] POST error: {e}")
            self._send(500, "application/json", json.dumps({"error": str(e)}))

    def do_OPTIONS(self):
        try:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin","*")
            self.send_header("Access-Control-Allow-Methods","GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers","Content-Type")
            self.end_headers()
        except Exception as e:
            print(f"[HTTP] OPTIONS error: {e}")

    def _handle_sse(self):
        """Handle Server-Sent Events connection for real-time updates."""
        try:
            # Send SSE headers
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("X-Accel-Buffering", "no")  # Disable nginx buffering
            self.end_headers()

            # Create a queue for this client
            client_queue = queue.Queue(maxsize=50)  # Prevent memory bloat
            _sse_register_client(client_queue)

            # Send initial connection message
            try:
                connecte = json.dumps({"status": "ok", "page": _version_de_la_page()})
                self.wfile.write(f"event: connected\ndata: {connecte}\n\n".encode())
            except Exception:
                _sse_unregister_client(client_queue)
                return

            # Keep connection alive and push events
            last_keepalive = time.monotonic()
            while True:
                try:
                    # Wait for events with timeout (for keepalive)
                    message = client_queue.get(timeout=30.0)
                    try:
                        self.wfile.write(message)
                        self.wfile.flush()
                    except (ConnectionError, BrokenPipeError, OSError):
                        break
                except queue.Empty:
                    # Send keepalive every 30 seconds
                    now = time.monotonic()
                    if now - last_keepalive >= 25.0:
                        try:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                            last_keepalive = now
                        except (ConnectionError, BrokenPipeError, OSError):
                            break

        except Exception as e:
            print(f"[SSE] Connection error: {e}")
        finally:
            _sse_unregister_client(client_queue)


# ── API Functions ───────────────────────────────────────────────────────────────
def _do_mode(val):
    try:
        with _api_switch_lock:  # Protège le calcul delta + switch (ThreadingHTTPServer concurrent)
            state=_get_state() if _get_state else {}
            cur=state.get("mode",_MODES[0])
            if val=="next":
                _switch(+1)
                _notify_auto_override()
            elif val=="prev":
                _switch(-1)
                _notify_auto_override()
            elif val in _MODES:
                delta=_MODES.index(val)-(_MODES.index(cur) if cur in _MODES else 0)
                if delta:
                    _switch(delta)
                    _notify_auto_override()
    except Exception as e:
        print(f"[API] Mode error: {e}")


def _do_hud(val):
    try:
        with _api_switch_lock:  # Protège le calcul delta + switch (ThreadingHTTPServer concurrent)
            state=_get_state() if _get_state else {}
            cur=state.get("hud",_HUD_STYLES[0])
            if val=="next":
                _switch_hud(+1)
                _notify_auto_override()
            elif val=="prev":
                _switch_hud(-1)
                _notify_auto_override()
            elif val in _HUD_STYLES:
                delta=_HUD_STYLES.index(val)-(_HUD_STYLES.index(cur) if cur in _HUD_STYLES else 0)
                if delta:
                    # Run the HUD switch in a thread to avoid blocking HTTP response
                    # The _rates() calls in render_tiles/render_matrix can be slow
                    import threading
                    threading.Thread(
                        target=lambda: (_switch_hud(delta), _notify_auto_override()),
                        daemon=True
                    ).start()
    except Exception as e:
        print(f"[API] HUD error: {e}")


def _do_led(zone,val):
    try:
        if _set_led:
            _set_led(zone,val)
        else:
            try:
                import led_fans as lf
                _apply_led(lf,zone,val)
            except Exception as e:
                print(f"[LED API] {e}")
    except Exception as e:
        print(f"[API] LED error: {e}")


def _map_ui_slider_to_led_param(slider_id, value):
    """Map UI slider IDs to LED config parameters."""
    mapping = {
        'speed': 'case_speed',
        'bright': 'brightness',
        'sens': 'case_decay',
        'decay': 'case_decay',
        'smooth': 'case_decay',
        'gain': 'brightness'
    }
    param = mapping.get(slider_id, slider_id)
    _do_led(param, value)


def _do_led_fan_mode(mode):
    try:
        if mode in _FAN_MODES:
            _do_led('fan_mode', mode)
    except Exception as e:
        print(f"[API] LED fan mode error: {e}")


def _do_led_fan_color(color):
    try:
        if is_led_color(color):
            _do_led('fan_color', color)
    except Exception as e:
        print(f"[API] LED fan color error: {e}")


def _do_led_case_mode(mode):
    """Adapter for LED case mode switching."""
    try:
        if mode in _CASE_MODES:
            _do_led('case_mode', mode)
    except Exception as e:
        print(f"[API] LED case mode error: {e}")


def _do_led_case_color(color):
    """Adapter for LED case color setting."""
    if is_led_color(color):
        _do_led('case_color', color)


def _do_viz(mode):
    """Handle visualization mode API requests (spectrum/waveform)."""
    try:
        if mode in _VIZ_MODES:
            import render_audio_viz
            render_audio_viz.set_viz_mode(mode)
            print(f"[VIZ] Mode → {mode}")
        else:
            print(f"[VIZ] Unknown mode: {mode}")
    except Exception as e:
        print(f"[VIZ] Error: {e}")


def _do_youtube_position(self):
    """Receive YouTube timecode from browser extension."""
    try:
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode())
            try:
                import phospho_radio                 # la radio enchaîne ses morceaux sur la position et la durée
                phospho_radio.position(data)
            except Exception as e:
                print(f"[Radio] {type(e).__name__}: {e}")
            # Forward to lyrics module
            try:
                import lyrics_source
                video_id = data.get('videoId', '')
                artist = data.get('artist', '')
                title = data.get('title', '')
                position = data.get('position', 0)
                video_changed = lyrics_source.set_youtube_position(
                    video_id, artist, title, position, data.get('duration'),
                    music=bool(data.get('music'))
                )
                if video_changed:
                    print(f"[YT] {artist} — {title} @ {float(position):.1f}s")
                return video_id
            except ImportError:
                pass  # lyrics_source not available
    except Exception as e:
        print(f"[YT API] Error: {e}")


def _do_lyrics_offset(offset):
    """Adjust lyrics sync offset for current song."""
    try:
        import lyrics_source
        # Get current song info from lyrics_source
        lyrics_state = lyrics_source.get_state()
        if not lyrics_state:
            return {'ok': False, 'error': 'No active track'}
        artist = lyrics_state.get('artist')
        title = lyrics_state.get('title')
        if artist and title:
            if str(offset).lower() == "auto":
                # Rend la main au calibreur automatique pour ce morceau
                return {'ok': True, 'offset': lyrics_source.reset_offset_to_auto(artist, title)}
            lyrics_source.set_song_offset(artist, title, float(offset))
            return {'ok': True}
        return {'ok': False, 'error': 'No active track'}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def _do_lyrics_search(self):
    """Search for lyrics with given artist and title."""
    try:
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode())

            artist = data.get('artist', '').strip()
            title = data.get('title', '').strip()

            if not artist or not title:
                self._send(400, "application/json", '{"ok":false,"error":"Missing artist or title"}')
                return

            print(f"[LYRICS API] Search request: {artist} - {title}")

            # Forward to lyrics module
            try:
                import lyrics_source
                lyrics_source._fetch_lyrics(artist, title)
                self._send(200, "application/json", '{"ok":true}')
            except ImportError:
                self._send(500, "application/json", '{"ok":false,"error":"lyrics_source not available"}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))
        else:
            self._send(400, "application/json", '{"ok":false,"error":"Missing request body"}')
    except Exception as e:
        print(f"[LYRICS API] Error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _do_lyrics_manual_search(self):
    """Recherche manuelle de lyrics avec toutes les sources."""
    try:
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode())

            artist = data.get('artist', '').strip()
            title = data.get('title', '').strip()
            video_id = data.get('video_id', None)

            if not artist or not title:
                self._send(400, "application/json", '{"ok":false,"error":"Missing artist or title"}')
                return

            print(f"[LYRICS API] Manual search: {artist} - {title}")

            try:
                from lyrics_manager import get_manager
                manager = get_manager()
                result = manager.search_manual(artist, title, video_id)

                if "error" in result:
                    self._send(404, "application/json", json.dumps(result))
                else:
                    # Force le reload des lyrics dans lyrics_source
                    import lyrics_source
                    lyrics_source.resync()  # Reset pour forcer reload
                    self._send(200, "application/json", json.dumps(result))
            except ImportError:
                self._send(500, "application/json", '{"ok":false,"error":"lyrics_manager not available"}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))
        else:
            self._send(400, "application/json", '{"ok":false,"error":"Missing request body"}')
    except Exception as e:
        print(f"[LYRICS API] Manual search error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


_version_page = {"octets": None, "v": ""}


def _version_de_la_page():
    """Empreinte de la page du dashboard (ui/). Envoyée à chaque connexion SSE : une page ouverte avant un
    redémarrage du launcher se recharge toute seule si la page a changé (tableau/sse.js, 11 décembre)."""
    try:
        import hashlib
        import ui_assemble
        data = ui_assemble.octets()
        if data is not _version_page["octets"]:
            _version_page.update(octets=data, v=hashlib.sha1(data).hexdigest()[:12])
        return _version_page["v"]
    except Exception:
        return ""


def _read_json_body(self) -> dict:
    length = int(self.headers.get('Content-Length', 0) or 0)
    if length <= 0:
        return {}
    data = json.loads(self.rfile.read(length).decode() or "{}")
    return data if isinstance(data, dict) else {}


def _do_lyrics_candidates(self):
    """Menu de choix : liste toutes les versions de paroles trouvées."""
    try:
        data = _read_json_body(self)
        import lyrics_source
        result = lyrics_source.list_lyrics_candidates(data.get('artist'), data.get('title'))
        self._send(200 if result.get('ok') else 404, "application/json", json.dumps(result))
    except Exception as e:
        print(f"[LYRICS API] Candidates error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _do_lyrics_choose(self):
    """Menu de choix : applique et mémorise la version choisie."""
    try:
        data = _read_json_body(self)
        import lyrics_source
        result = lyrics_source.choose_lyrics(str(data.get('token', '')), str(data.get('id', '')))
        self._send(200 if result.get('ok') else 410, "application/json", json.dumps(result))
    except Exception as e:
        print(f"[LYRICS API] Choose error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _do_lyrics_choice_reset(self):
    """Menu de choix : oublie le choix manuel et revient à la recherche automatique."""
    try:
        import lyrics_source
        result = lyrics_source.reset_lyrics_choice()
        self._send(200 if result.get('ok') else 404, "application/json", json.dumps(result))
    except Exception as e:
        print(f"[LYRICS API] Choice reset error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _do_lyrics_flag_temp(self):
    """Marque temporairement (session) - évite cette source maintenant."""
    try:
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode())

            artist = data.get('artist', '').strip()
            title = data.get('title', '').strip()
            source = data.get('source', '').strip()

            if not artist or not title:
                self._send(400, "application/json", '{"ok":false,"error":"Missing artist or title"}')
                return

            try:
                from lyrics_manager import get_manager
                manager = get_manager()
                manager.flag_temp(artist, title, source)
                self._send(200, "application/json", '{"ok":true,"temp":true}')
            except ImportError:
                self._send(500, "application/json", '{"ok":false,"error":"lyrics_manager not available"}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))
        else:
            self._send(400, "application/json", '{"ok":false,"error":"Missing request body"}')
    except Exception as e:
        print(f"[LYRICS API] Flag temp error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _do_lyrics_flag_perm(self):
    """Marque de manière permanente - sauvegarde dans JSON."""
    try:
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            data = json.loads(body.decode())

            artist = data.get('artist', '').strip()
            title = data.get('title', '').strip()
            source = data.get('source', '').strip()
            reason = data.get('reason', 'user_blacklisted')

            if not artist or not title:
                self._send(400, "application/json", '{"ok":false,"error":"Missing artist or title"}')
                return

            try:
                from lyrics_manager import get_manager
                manager = get_manager()
                manager.flag_permanent(artist, title, source, reason)
                self._send(200, "application/json", '{"ok":true,"permanent":true}')
            except ImportError:
                self._send(500, "application/json", '{"ok":false,"error":"lyrics_manager not available"}')
            except Exception as e:
                self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))
        else:
            self._send(400, "application/json", '{"ok":false,"error":"Missing request body"}')
    except Exception as e:
        print(f"[LYRICS API] Flag perm error: {e}")
        self._send(500, "application/json", json.dumps({"ok": False, "error": str(e)}))


def _handle_track_info(artist, title, duration=None, video_id=None):
    """Process track info from browser extension."""
    try:
        import lyrics_source
        if video_id:
            lyrics_source.set_youtube_position(video_id, artist, title, 0)
        return {'ok': True}
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def _normalize_led_zone(zone):
    """Normalize UI zone names to backend zone names.

    Maps user-facing zone names to the internal configuration keys.
    For example, 'case' -> 'case_mode', 'fans' -> 'fan_mode'.
    """
    zone_map = {
        'case': 'case_mode',
        'fans': 'fan_mode',
        'case_color': 'case_color',
        'fans_color': 'fan_color',
        'case_color2': 'case_color2',
        'fans_color2': 'fan_color2',
    }
    return zone_map.get(zone, zone)


def _apply_led(lf,zone,val):
    try:
        # Normalize zone name first
        zone = _normalize_led_zone(zone)

        if zone == "rhythm_mode" and val in ("legacy", "impacts", "split"):
            lf.set_cfg(rhythm_mode=val)
        elif zone in ("fan_rhythm", "case_rhythm", "keyboard_rhythm") and val in ("kick", "snare", "high"):
            lf.set_cfg(**{zone: val})
        elif zone == "keyboard_mode" and val in ("off", "static", "wave", "beat_pulse", "sync_fans"):
            lf.set_cfg(keyboard_mode=val)
        elif zone in ("keyboard_color", "keyboard_color2") and is_led_color(val):
            lf.set_cfg(**{zone: val})
        elif zone=="case_mode" and val in _CASE_MODES:
            lf.set_cfg(case_mode=val)
        elif zone=="fan_mode" and val in _FAN_MODES:
            lf.set_cfg(fan_mode=val)
        elif zone=="case_color" and is_led_color(val):
            lf.set_cfg(case_color=val)
        elif zone=="case_color2" and is_led_color(val):
            lf.set_cfg(case_color2=val)
        elif zone=="fan_color" and is_led_color(val):
            lf.set_cfg(fan_color=val)
        elif zone=="fan_color2" and is_led_color(val):
            lf.set_cfg(fan_color2=val)
        elif zone in _FLOAT_PARAMS:
            try:
                lf.set_cfg(**{zone:float(val)})
            except ValueError:
                pass
    except Exception as e:
        print(f"[LED] Apply error: {e}")


def _status_json():
    s=_get_state() if _get_state else {}
    if _set_led:
        try:
            import led_fans as lf
            cfg=lf.get_cfg()
            s["led"]=cfg
        except Exception:
            pass
    return s


def _notify_auto_override():
    """Notifie auto_mode qu'un override manuel a eu lieu."""
    if _auto_override:
        try:
            state = _get_state() if _get_state else {}
            mode = state.get("mode")
            hud = state.get("hud")
            _auto_override(mode=mode, hud=hud)
        except Exception as e:
            print(f"[AUTO OVERRIDE] Erreur: {e}")


def _do_auto_enable():
    """Enable intelligent auto mode."""
    try:
        # Use callback to set auto mode flag to True
        if _set_auto_enabled:
            _set_auto_enabled(True)
        print("[AUTO] Mode auto activé")
        return {'ok': True}
    except Exception as e:
        print(f"[AUTO] Erreur activation auto mode: {e}")
        return {'ok': False, 'error': str(e)}


def _do_auto_disable():
    """Disable intelligent auto mode."""
    try:
        # Use callback to set auto mode flag to False
        if _set_auto_enabled:
            _set_auto_enabled(False)
        print("[AUTO] Mode auto désactivé")
        return {'ok': True}
    except Exception as e:
        print(f"[AUTO] Erreur désactivation auto mode: {e}")
        return {'ok': False, 'error': str(e)}


def start(switch_fn=None,switch_hud_fn=None,get_state_fn=None,set_led_fn=None,auto_override_fn=None,set_auto_enabled_fn=None,**_extra):
    global _switch,_switch_hud,_get_state,_set_led,_auto_override,_set_auto_enabled
    _switch=switch_fn
    _switch_hud=switch_hud_fn
    _get_state=get_state_fn
    _set_led=set_led_fn
    _auto_override=auto_override_fn
    _set_auto_enabled=set_auto_enabled_fn
    import phospho_vue                          # les yeux de Phospho : leurs évènements partent par le SSE
    phospho_vue.demarrer(_sse_broadcast)
    try:
        import etapes                           # les étapes de ton écoute : boîtier, dashboard (SSE « etape »), LED
        etapes.demarrer(_sse_broadcast)
    except Exception as e:
        print(f"[ETAPE] indisponible : {e}")
    try:
        import skip_garde                       # Skip monte la garde : le journal de Windows Defender (SSE « skip_garde »)
        skip_garde.demarrer(_sse_broadcast)
    except Exception as e:
        print(f"[SKIP] indisponible : {e}")
    try:
        import skip_voix                        # la voix de Skip : SSE « skip_dit », tri de ses phrases
        skip_voix.demarrer(_sse_broadcast, lambda: bool(_sse_clients))
    except Exception as e:
        print(f"[Skip] indisponible : {e}")
    try:
        import skip_langue                      # Skip et Phospho se parlent par signes : SSE « skip_langue »
        skip_langue.demarrer(_sse_broadcast, lambda: bool(_sse_clients))
    except Exception as e:
        print(f"[SKIP] signes indisponibles : {e}")
    try:
        import cache_cache                      # le cache-cache de Phospho et Skip : SSE « cache_cache »
        cache_cache.demarrer(_sse_broadcast, lambda: bool(_sse_clients))
    except Exception as e:
        print(f"[SKIP] cache-cache indisponible : {e}")
    try:
        import phospho_radio                    # la radio de Phospho : compétitive, reprise, premier morceau
        phospho_radio.demarrer()
    except Exception as e:
        print(f"[Radio] indisponible : {e}")

    try:
        # Start HTTPServer
        print(f"[Dashboard] Starting HTTPServer on port {PORT}...")
        http_server = ThreadingHTTPServer(("0.0.0.0", PORT), _Handler)
        threading.Thread(target=http_server.serve_forever, daemon=True, name='http_server').start()
        print(f"[Dashboard] http://localhost:{PORT} (HTTPServer mode)")

        # Le même serveur en https (port 7443) : la page /phospho peut alors garder l'écran de l'iPhone allumé
        try:
            import phospho_https
            phospho_https.start(_Handler)
        except Exception as e:
            print(f"[HTTPS] indisponible : {e}")

        # Santé du PC : mesure et journal dès le démarrage (pc_health_log.jsonl), même sans dashboard ouvert
        try:
            import pc_health
            pc_health.start()
        except Exception as e:
            print(f"[PC] santé du PC indisponible : {e}")

        # Le ménage : la caméra du salon toutes les 3 heures (menage.py). Phospho le dit, sa chambre suit.
        try:
            import menage
            menage.start()
        except Exception as e:
            print(f"[MENAGE] indisponible : {e}")

        # Le résultat du match à voix haute sur l'écran de récap (phospho_match.py)
        try:
            import phospho_match
            phospho_match.start()
        except Exception as e:
            print(f"[MATCH] indisponible : {e}")

        # Les ordres qui partent tout seuls : un pote arrive, une heure, la fin d'un match (phospho_ordres.py)
        try:
            import phospho_ordres
            phospho_ordres.start(_lyrics_live_state)
        except Exception as e:
            print(f"[ORDRES] indisponible : {e}")

        # Ses missions : un rapport pas encore dit, ou une mission coupée par le redémarrage (phospho_missions.py)
        try:
            import phospho_missions
            phospho_missions.start()
        except Exception as e:
            print(f"[MISSION] indisponible : {e}")

        # La musique baisse quand Phospho parle ou t'écoute (phospho_sourdine.py)
        try:
            import phospho_sourdine
            phospho_sourdine.start()
        except Exception as e:
            print(f"[SOURDINE] indisponible : {e}")

        # Start SSE broadcaster for real-time state updates
        _sse_start()
        import music_ambience
        music_ambience.start()
        try:
            import wrapped
            wrapped.start()
        except Exception as e:
            print(f"[WRAPPED] Démarrage impossible : {e}")
        try:
            import lyrics_calibrator
            lyrics_calibrator.start()
        except Exception as e:
            print(f"[CALIB] Démarrage impossible : {e}")
        try:
            import lyrics_translate
            lyrics_translate.start()
        except Exception as e:
            print(f"[TRAD] Démarrage impossible : {e}")
        try:
            import valorant_source
            valorant_source.start()
        except Exception as e:
            print(f"[VALORANT] Démarrage impossible : {e}")
        print(f"[SSE] Real-time events available at http://localhost:{PORT}/api/events")

    except Exception as e:
        print(f"[Dashboard] Error starting: {e}")
        import traceback
        traceback.print_exc()
