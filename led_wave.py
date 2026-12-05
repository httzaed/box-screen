"""
LED wave module — importable par launcher.py (box-screen)
Gère le serveur OpenRGB en singleton ; run() tourne dans un thread daemon.
"""
import subprocess
import threading
import time
import math

SPEED = 0.0345   # s entre frames (~29 fps, -15% vitesse)
BAND  = 18     # largeur d'une bande en LEDs

# ── Singleton OpenRGB ────────────────────────────────────────────────────────
_server = None
_device = None
_client = None          # connexion qui porte _device ; fermée quand on jette l'appareil
_lock   = threading.Lock()
_last_missing = None    # dernier message "appareil pas encore là" affiché (évite la répétition)
_missing_since = None   # depuis quand l'appareil principal manque (time.monotonic)
_missing_hint_shown = False


def _expected_device_name():
    """Nom de l'appareil principal enregistré dans led_map.json, ou None."""
    try:
        import json
        from pathlib import Path
        data = json.loads((Path(__file__).parent / "led_map.json").read_text(encoding="utf-8"))
        return data.get("device") or None
    except Exception:
        return None


def _pick_device(devices, expected):
    """Appareil principal (boîtier/ventilos) parmi ceux qu'OpenRGB a déjà détectés, ou None.

    OpenRGB trouve ses périphériques un par un au démarrage : le clavier arrive avant la
    carte mère. Tant que l'appareil attendu n'est pas là on ne prend rien, pour ne pas
    rester accroché au clavier.
    """
    if expected:
        return next((d for d in devices if d.name == expected), None)
    for d in devices:
        if "TUF" in d.name or "B550" in d.name or "Aura" in d.name:
            return d
    return devices[0] if devices else None


def _close_client():
    """Ferme la connexion OpenRGB gardée en mémoire (sans jamais lever)."""
    global _client
    client, _client = _client, None
    if client is not None:
        try:
            client.disconnect()
        except Exception:
            pass


def forget_device():
    """Jette l'appareil gardé en mémoire : le prochain essai rouvre une connexion."""
    global _device
    with _lock:
        _device = None
        _close_client()


def _is_openrgb_running() -> bool:
    """Vérifie si un serveur OpenRGB écoute déjà sur le port 6742."""
    import socket
    try:
        s = socket.create_connection(("127.0.0.1", 6742), timeout=0.5)
        s.close()
        return True
    except OSError:
        return False


def _find_openrgb() -> str | None:
    """Trouve l'exécutable OpenRGB sur Windows ou Linux."""
    import shutil, os
    # Cherche dans PATH d'abord
    found = shutil.which("openrgb") or shutil.which("OpenRGB")
    if found:
        return found
    # Chemins Windows courants
    candidates = [
        r"C:\Program Files\OpenRGB\OpenRGB.exe",
        r"C:\Program Files (x86)\OpenRGB\OpenRGB.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\OpenRGB\OpenRGB.exe"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def _ensure_server() -> bool:
    global _server, _device, _client, _last_missing, _missing_since, _missing_hint_shown
    with _lock:
        if _device is not None:
            return True
        # Une ancienne connexion peut traîner si l'appareil a été jeté ailleurs.
        _close_client()
        try:
            if _is_openrgb_running():
                print("[LED] OpenRGB déjà en cours — connexion directe")
            else:
                if _server is not None and _server.poll() is None:
                    # Déjà lancé par nous et toujours en vie : ne pas en empiler un second.
                    print("[LED] OpenRGB lancé mais pas encore prêt — nouvel essai")
                    return False
                openrgb_exe = _find_openrgb()
                if openrgb_exe is None:
                    print("[LED] OpenRGB introuvable — LEDs désactivées")
                    return False
                print("[LED] Démarrage OpenRGB...")
                _server = subprocess.Popen(
                    [openrgb_exe, "--server", "--noautoconnect"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                # Attendre plus longtemps pour qu'OpenRGB démarre correctement
                for wait_time in [1.0, 0.5, 0.5, 0.5]:  # Total 2.5 secondes
                    time.sleep(wait_time)
                    if _is_openrgb_running():
                        break
                print("[LED] OpenRGB démarré")

            print("[LED] Connexion au client OpenRGB...")
            from openrgb import OpenRGBClient
            client = OpenRGBClient()   # connexion dans le constructeur
            devices = client.devices
            names = "".join(f"\n[LED]   • {device.name}" for device in devices)
            print(f"[LED] {len(devices)} devices détectés{names}")

            expected = _expected_device_name()
            picked = _pick_device(devices, expected)
            if picked is None:
                seen = ", ".join(d.name for d in devices) or "aucun"
                message = (f"[LED] '{expected or 'appareil principal'}' pas encore détecté par OpenRGB "
                           f"(vus : {seen}) — nouvel essai")
                if message != _last_missing:
                    print(message)
                    _last_missing = message
                if _missing_since is None:
                    _missing_since = time.monotonic()
                elif not _missing_hint_shown and time.monotonic() - _missing_since > 30:
                    print("[LED] Toujours absent après 30 s — si le matériel a changé, refaire map_leds.py")
                    _missing_hint_shown = True
                try:
                    client.disconnect()
                except Exception:
                    pass
                return False
            _last_missing = None
            _missing_since = None
            _missing_hint_shown = False
            _device = picked
            _client = client
            # set_mode : essaie "direct" puis "Direct" (sensibilité à la casse selon version)
            try:
                _device.set_mode("direct")
                print("[LED] Mode 'direct' appliqué")
            except Exception:
                try:
                    _device.set_mode("Direct")
                    print("[LED] Mode 'Direct' appliqué")
                except Exception as e:
                    print(f"[LED] Impossible de définir le mode direct: {e}")

            print(f"[LED] {len(_device.leds)} LEDs sur '{_device.name}' — mode direct OK")
            return True
        except Exception as e:
            print(f"[LED] init error: {e}")
            return False


def run(stop_event: threading.Event, get_colors):
    """
    Anime les LEDs en vague jusqu'à ce que stop_event soit positionné.
    get_colors() doit retourner (c1, c2) — tuples RGB (r, g, b) 0-255.
    """
    if not _ensure_server():
        return
    from openrgb.utils import RGBColor
    num_leds = len(_device.leds)
    half     = BAND
    cycle    = BAND * 2
    offset   = 0
    while not stop_event.is_set():
        c1, c2 = get_colors()
        colors = []
        for i in range(num_leds):
            pos    = (i + offset) % cycle
            color  = c1 if pos < half else c2
            t      = (pos % half) / half
            bright = 0.5 + 0.5 * math.sin(t * math.pi)
            colors.append(RGBColor(
                int(color[0] * bright),
                int(color[1] * bright),
                int(color[2] * bright),
            ))
        _device.set_colors(colors)
        offset += 1
        time.sleep(SPEED)


def shutdown():
    global _server, _device
    _device = None
    _close_client()
    if _server:
        _server.terminate()
        _server = None
