"""
lyrics_source.py - Paroles en temps réel via lrclib.net
  • Détecte la chanson via Windows Media Session (même méthode que bpm_source)
  • Fetch les paroles synchronisées (LRC) depuis lrclib.net (gratuit, sans clé)
  • Lit la position de lecture via WinRT pour suivre la ligne courante
  • Expose get_state() -> artist, title, lines, current_idx

Expose :
  start() / stop()
  get_state() -> dict | None
"""
import threading
import time
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import site

import titres

# Les deux lanceurs (launcher.py et phosphor.py) partagent ces dépendances.
# Préserver la priorité des paquets déjà installés dans le Python actif.
site.addsitedir(str(Path(__file__).resolve().parent / ".phosphor-deps"))

# ── État partagé ──────────────────────────────────────────────────────────────
_lock    = threading.Lock()
_state   = None          # dict: artist, title, lines, current_idx, synced
_running = False
_thread  = None

# ── Beat tracking pour sync audio ──────────────────────────────────────────────
_beat_counter     = 0       # nombre de beats depuis début chanson
_last_beat_ts     = None    # timestamp du dernier beat (time.monotonic)
_last_beat_seq    = None    # séquence BPM source
_song_start_beats = None    # beat_seq quand la chanson a commencé
_est_bpm          = None    # BPM estimé depuis les beats
_last_sync_pos    = None    # dernière position connue (secondes) resyncée sur beat

# ── Auto-calibration offset (Kalman filter) ────────────────────────────────────────
_calibration_active    = False  # en cours de calibration?
_calibration_samples   = []     # historique des samples (timestamp, offset)
_calibrated_offset    = None   # offset calibré pour cette chanson
_calibrated_speed     = 1.0    # vitesse (version accélérée / ralentie), trouvée par lyrics_calibrator
_calibration_done      = False  # calibration terminée pour cette chanson?
_first_listen_mode     = False  # True si c'est la première écoute jamais de cette chanson
_next_sample_pos       = 5.0    # prochaine position (secondes) où on prend un sample
_sample_interval       = 5.0    # intervalle entre samples (5s pour bonne précision)

# ── Kalman filter state ────────────────────────────────────────────────────────────
_kf_state      = None    # état estimé (offset)
_kf_covariance = None    # covariance de l'estimation
_kf_process_noise   = 0.05  # bruit du processus (stabilité de l'offset)
_kf_measurement_noise = 0.2   # bruit de mesure (imprécision des timestamps)

# ── Calibration statistiques ────────────────────────────────────────────────────────
_calibration_stats = {       # stats sur les samples
    "mean": None,
    "std": None,
    "outliers_removed": 0,
    "confidence": 0.0,
}

# ── Annulation de recherche ─────────────────────────────────────────────────────────
_current_search_key = None    # clé de la recherche en cours (pour annulation)

# ── YouTube extension sync ─────────────────────────────────────────────────────
_youtube_pos      = None    # position depuis extension (secondes)
_youtube_pos_t    = None    # timestamp monotonic quand reçu
_youtube_artist   = None
_youtube_title    = None
_youtube_video_id = None
_youtube_captions_tried = False  # se souvenir si on a déjà essayé les captions pour cette vidéo
_youtube_last_video_id = None  # dernier video_id confirmé comme actif
_youtube_video_ids_seen = {}  # timestamp de dernière vue de chaque video_id
_youtube_moved_t  = None    # dernière fois où la position YouTube a avancé
_youtube_music = False      # la vidéo joue sur music.youtube.com (version audio, pas toujours celle du clip)
_youtube_duration = None    # durée de la vidéo envoyée par l'extension (s)


_media_duration = (0.0, 0.0)   # (durée en secondes, horodatage monotonic)


def _note_duration(seconds):
    """Mémorise la durée du média annoncée par le lecteur (WinRT ou extension)."""
    global _media_duration
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return
    if 1.0 < seconds < 6 * 3600:
        _media_duration = (seconds, time.monotonic())


def get_duration() -> float:
    """Durée du morceau en cours en secondes, 0 si inconnue ou périmée."""
    seconds, ts = _media_duration
    return seconds if time.monotonic() - ts < 20.0 else 0.0


def youtube_playing() -> bool:
    """True si l'extension YouTube a signalé une position qui avance il y a moins de 4 s."""
    moved = _youtube_moved_t
    return moved is not None and time.monotonic() - moved < 4.0


def youtube_now() -> dict | None:
    """Vidéo YouTube en lecture (pour wrapped.py), ou None si rien ne joue."""
    if not youtube_playing():
        return None
    with _lock:
        if not _youtube_title:
            return None
        return {"video_id": _youtube_video_id, "artist": _youtube_artist or "",
                "title": _youtube_title or "", "position": _youtube_pos,
                "duration": _youtube_duration}


def set_youtube_position(video_id: str, artist: str, title: str, position: float, duration=None,
                         music=False) -> bool:
    """
    Appelé par le control_server quand l'extension Chrome envoie des données.
    Filtre les vidéos de playlist pour ne garder que la vraie vidéo active.
    Renvoie True au changement de vidéo active.
    """
    global _youtube_pos, _youtube_pos_t, _youtube_artist, _youtube_title, _youtube_video_id
    global _youtube_last_video_id, _youtube_video_ids_seen, _youtube_captions_tried

    title = titres.reparer(title)   # « Lenae ft.  ravyn » (extension d'avant la 1.5) → « ft. Ravyn Lenae »
    now = time.monotonic()
    _youtube_video_ids_seen[video_id] = now

    # Détection de la vraie vidéo active :
    # - Position > 1.0s (évite les buffer/reset)
    # - Même video_id que précédemment (stabilité)
    # - OU nouvelle vidéo avec position avancée

    current_pos = float(position) if position is not None else None

    # Si la position est trop basse ou None, ignorer (playlist buffer)
    if current_pos is None or current_pos < 1.0:
        return False  # Ignore les vidéos de playlist en buffer

    # Si on a déjà une vidéo active et que c'est différente, vérifier si c'est vraiment un changement
    if _youtube_last_video_id and _youtube_last_video_id != video_id:
        # Vérifier si l'ancienne vidéo est encore "vivante" (vue récemment)
        last_seen = _youtube_video_ids_seen.get(_youtube_last_video_id, 0)
        if now - last_seen < 2.0:  # L'ancienne est encore envoyée = playlist
            # Garder l'ancienne si elle continue d'être envoyée
            return False

    # Nouvelle vidéo active confirmée
    if duration:
        _note_duration(duration)
    global _youtube_moved_t, _youtube_duration, _youtube_music
    with _lock:
        video_changed = video_id != _youtube_video_id
        try:
            _youtube_duration = float(duration) if duration else (
                _youtube_duration if video_id == _youtube_video_id else None)
        except (TypeError, ValueError):
            _youtube_duration = None
        if _youtube_pos is None or video_changed or abs(current_pos - _youtube_pos) > 0.05:
            _youtube_moved_t = now
        _youtube_pos = current_pos
        _youtube_pos_t = now
        _youtube_artist = artist
        _youtube_title = title
        _youtube_video_id = video_id
        _youtube_music = bool(music)
        _youtube_last_video_id = video_id
        return video_changed

# ── Kalman filter pour calibration offset ────────────────────────────────────────
def _kalman_init():
    """Initialise le Kalman filter pour une nouvelle calibration."""
    global _kf_state, _kf_covariance, _calibration_stats
    _kf_state = 0.0  # offset initial estimé
    _kf_covariance = 1.0  # incertitude initiale élevée
    _calibration_stats = {
        "mean": None,
        "std": None,
        "outliers_removed": 0,
        "confidence": 0.0,
    }

def _kalman_update(measurement: float) -> float:
    """
    Met à jour le Kalman filter avec une nouvelle mesure d'offset.
    Retourne l'estimation mise à jour.
    """
    global _kf_state, _kf_covariance

    if _kf_state is None:
        _kalman_init()

    # 1) Prédiction (l'offset est stable)
    # x_predicted = x_previous (offset ne change pas)
    # P_predicted = P_previous + Q (incertitude augmente)
    _kf_covariance += _kf_process_noise

    # 2) Gain de Kalman
    # K = P / (P + R)
    kalman_gain = _kf_covariance / (_kf_covariance + _kf_measurement_noise)

    # 3) Mise à jour de l'état
    # x = x + K * (measurement - x)
    _kf_state = _kf_state + kalman_gain * (measurement - _kf_state)

    # 4) Mise à jour de la covariance
    # P = (1 - K) * P
    _kf_covariance = (1 - kalman_gain) * _kf_covariance

    return _kf_state

def _remove_outliers_iqr(samples: list) -> list:
    """
    Élimine les outliers en utilisant l'IQR (Interquartile Range).
    Retourne les samples filtrés.
    """
    if len(samples) < 5:
        return samples  # pas assez de données

    offsets = [s[1] for s in samples]  # (timestamp, offset)
    q1 = sorted(offsets)[len(offsets) // 4]
    q3 = sorted(offsets)[3 * len(offsets) // 4]
    iqr = q3 - q1

    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    filtered = [(ts, off) for ts, off in samples if lower_bound <= off <= upper_bound]
    removed = len(samples) - len(filtered)

    global _calibration_stats
    _calibration_stats["outliers_removed"] += removed

    if removed > 0:
        print(f"[LYRICS] 🧹 {removed} outlier(s) éliminé(s) (IQR: [{lower_bound:.2f}, {upper_bound:.2f}])")

    return filtered

def _update_calibration_stats(samples: list):
    """Met à jour les statistiques de calibration."""
    if not samples:
        return

    offsets = [s[1] for s in samples]

    # Moyenne et écart-type
    import statistics as _stats
    try:
        mean = _stats.mean(offsets)
        std = _stats.stdev(offsets) if len(offsets) > 1 else 0.0
    except Exception:
        mean = sum(offsets) / len(offsets)
        std = 0.0

    # Confiance : inverse de l'écart-type (normalisé 0-1)
    confidence = max(0.0, min(1.0, 1.0 - std / 2.0))

    _calibration_stats["mean"] = mean
    _calibration_stats["std"] = std
    _calibration_stats["confidence"] = confidence

def _get_weighted_average(samples: list) -> float:
    """
    Calcule une moyenne pondérée avec exponentielle décroissante.
    Samples récents = plus de poids.
    """
    if not samples:
        return 0.0

    # Poids exponentiel : w = exp(-lambda * age)
    # lambda ajusté pour que les vieux aient moins de poids
    import math
    now_ts = time.monotonic()

    total_weight = 0.0
    weighted_sum = 0.0

    for ts, offset in samples:
        age = now_ts - ts
        weight = math.exp(-0.1 * age)  # décroissance lente
        weighted_sum += offset * weight
        total_weight += weight

    return weighted_sum / total_weight if total_weight > 0 else 0.0

# ── WinRT helpers ─────────────────────────────────────────────────────────────

def _winrt_fetch() -> tuple | None:
    """
    Dernier morceau lu par smtc.py (un seul thread partagé, jamais bloquant).
    Retourne (artist, title, position_s) ou None.
    """
    try:
        import smtc
        snap = smtc.snapshot()
    except Exception as e:
        print(f"[LYRICS] WinRT error: {type(e).__name__}: {e}")
        return None
    if not snap["fresh"] or not snap["title"]:
        return None
    if snap["duration"]:
        _note_duration(snap["duration"])
    # La boucle des paroles extrapole cette position entre deux mesures.
    return snap["artist"], snap["title"], snap["position"]


def _get_now_playing():
    """Retourne (artist, title) ou None."""
    r = _winrt_fetch()
    if r is None:
        return None
    artist, title, _ = r
    if not title:
        return None
    # Nettoie les noms (retire " - Topic - " etc.)
    if artist:
        artist = _remove_topic_noise(artist)
    if " - " in title and not artist:
        parts = [p.strip() for p in title.split(" - ", 1)]
        return parts[0], parts[1]
    return (artist or ""), title


def _get_playback_position() -> float | None:
    """Retourne la position de lecture en secondes, ou None."""
    r = _winrt_fetch()
    return r[2] if r else None


# ── LRC parser ────────────────────────────────────────────────────────────────

_LRC_RE = re.compile(r"^\[(\d{1,3}):(\d{2})\.(\d{1,3})\](.*)")

def _parse_lrc(lrc_text: str) -> list[tuple[float, str]]:
    """Retourne [(seconds, line_text), ...] trié par temps."""
    lines = []
    for raw in lrc_text.splitlines():
        m = _LRC_RE.match(raw.strip())
        if not m:
            continue
        minutes   = int(m.group(1))
        seconds   = int(m.group(2))
        centis_s  = m.group(3)
        # normalise en fractions de seconde (centièmes ou millièmes)
        frac      = int(centis_s) / (10 ** len(centis_s))
        ts        = minutes * 60 + seconds + frac
        text      = m.group(4).strip()
        lines.append((ts, text))
    lines.sort(key=lambda x: x[0])
    return lines


# ── Nettoyage artiste / titre ─────────────────────────────────────────────────

# Suffixes YouTube Music / streaming à ignorer
# Match : "ArtistVEVO", "Artist - VEVO", "Artist - Topic", etc.
_ARTIST_NOISE = re.compile(
    r'[-–]?\s*(Topic|Official|VEVO|Music|Records?|Channel|Artist)\s*$',
    re.IGNORECASE
)

def _remove_topic_noise(text: str) -> str:
    """Retire ' - Topic - ' et autres bruits YouTube des noms."""
    if not text:
        return text
    import re as _re
    # Retire " - Topic - " (avec espaces autour)
    text = text.replace(" - Topic - ", " - ")
    # Retire aussi " - Topic" ou "Topic -" (en fin de chaîne)
    text = text.replace(" - Topic", "").replace("Topic - ", "")
    # Retire les parenthèses avec pseudos (playlist channels)
    text = _re.sub(r'\s*\([^)]*mimi[^)]*\)', '', text, flags=_re.IGNORECASE).strip()
    text = _re.sub(r'\s*\([^)]*dj[^)]*\)', '', text, flags=_re.IGNORECASE).strip()
    # Nettoie les espaces doubles
    return " ".join(text.split())

def _clean_artist(artist: str) -> str:
    """Retire les suffixes parasites type '- Topic', '- VEVO', '| Vevo', etc."""
    a = " ".join(artist.split())

    # ── Nettoyage des noms de chaînes YouTube (playlists, remixers, etc.) ─────────────
    # Retire les parenthèses avec pseudos/infos: "hedjient (mimijil)" -> "hedjient"
    a = re.sub(r'\s*\([^)]*mimijil[^)]*\)', '', a, flags=re.IGNORECASE).strip()
    a = re.sub(r'\s*\([^)]*\)', '', a).strip()  # Toutes les parenthèses

    # Retire les marques de playlist/channel: "| Channel", " - Channel", etc.
    a = re.sub(r'\s*\|\s*[\w\s]+$', '', a).strip()
    a = re.sub(r'\s*[-–]\s*Channel\s*$', '', a, flags=re.IGNORECASE).strip()

    # ── Exceptions spéciales ───────────────────────────────────────────────────────────
    # Tyler, The Creator : corrige les fausses détections YouTube/SMTC
    if "tyler" in a.lower() and "creator" in a.lower():
        a = "Tyler, The Creator"
    elif "the creator" in a.lower() and "boot syins" in a.lower():
        a = "Tyler, The Creator"  # Cas: "After The Storm , The Creator, Bootsy Collins ft. tyler"

    # Cas particulier: "georgemichaelVEVO" -> "georgemichael" -> "George Michael"
    # Détecte camelCase AVANT de retirer les suffixes
    if len(a) > 4 and not ' ' in a:
        has_mid_upper = any(c.isupper() for c in a[1:-1])
        if has_mid_upper:
            # Essaie de séparer sur les majuscules
            parts = []
            current = a[0]
            for c in a[1:]:
                if c.isupper() and current and current[-1].islower():
                    parts.append(current)
                    current = c
                else:
                    current += c
            if current:
                parts.append(current)
            if len(parts) >= 2:
                a = ' '.join(parts)

    # Supprimer les suffixes après | (pipe) - YouTube pattern "Artist | Vevo"
    a = re.sub(r'\s*\|.*$', '', a).strip()

    # Maintenant retire les suffixes (VEVO, Topic, etc.)
    a = _ARTIST_NOISE.sub('', a).strip()
    # Retire aussi un éventuel " - " en fin
    a = re.sub(r'\s*[-–]\s*$', '', a).strip()

    return a


def _normalize_featuring(title: str) -> str:
    """
    Corrige les featuring mélangés par l'ancienne extension (titres.py, reconnus à leurs deux espaces)
    et normalise « ft. ». Un titre juste ne bouge pas : « Game On ft. JT » reste « Game On ft. JT ».
      - "Multiply  J ft.  juicy" -> "Multiply ft. Juicy J"
    """
    import re as _re
    t = " ".join(titres.reparer(title).split())  # normalise espaces

    # Normaliser le format "ft." -> " ft. "
    t = _re.sub(r'\s*[Ff][Tt]\.\s*', ' ft. ', t)
    t = _re.sub(r'\s*[Ff][Ee][Aa][Tt]\.\s*', ' feat. ', t)
    t = _re.sub(r'\s+[Ff][Ee][Aa][Tt][Uu][Rr][Ii][Nn][Gg]\s+', ' featuring ', t, flags=_re.IGNORECASE)

    return " ".join(t.split())


def _clean_title(title: str) -> list[str]:
    """
    Retourne plusieurs variantes du titre à essayer :
    - tel quel (espaces normalisés)
    - sans l'année finale (ex: "Song Name 1980" -> "Song Name")
    - sans les tags entre parenthèses/crochets (ex: "Song (Remaster)" -> "Song")
    - sans les suffixes YouTube (ex: "Song | Vevo" -> "Song")
    - sans les suffixes de versions alternatives (slowed + reverb, etc.)
    """
    import re as _re
    candidates = []

    # D'abord, normaliser les featuring mal formés
    t = _normalize_featuring(title)

    # Normaliser les titres alternatifs (slowed + reverb, extended, etc.)
    try:
        import lyrics_special_cases as _lsc
        t = _lsc.normalize_alternative_title(t)
    except ImportError:
        pass

    candidates.append(t)

    # Supprimer l'année en fin (4 chiffres)
    no_year = _re.sub(r'\s+\d{4}\s*$', '', t).strip()
    if no_year and no_year != t:
        candidates.append(no_year)

    # Supprimer contenu entre parenthèses/crochets
    no_paren = _re.sub(r'\s*[\(\[][^\)\]]*[\)\]]\s*', ' ', no_year or t).strip()
    if no_paren and no_paren not in candidates:
        candidates.append(no_paren)

    # Supprimer les suffixes après | (pipe) - YouTube pattern "Song | Vevo"
    base = no_paren or no_year or t
    no_pipe = _re.sub(r'\s*\|.*$', '', base).strip()
    if no_pipe and no_pipe not in candidates:
        candidates.append(no_pipe)

    # Supprimer les suffixes après " - " (pattern "Song - Vevo")
    no_dash_suffix = _re.sub(r'\s*[-–]\s*(Topic|VEVO|Official|Music|Video|Audio|Lyrics)\s*$', '', base, flags=_re.IGNORECASE).strip()
    if no_dash_suffix and no_dash_suffix not in candidates:
        candidates.append(no_dash_suffix)

    # Les catalogues stockent souvent les invités dans l'artiste uniquement.
    for candidate in list(candidates):
        no_feat = _re.split(r'\s+(?:ft\.?|feat\.?|featuring)\s+', candidate,
                            maxsplit=1, flags=_re.IGNORECASE)[0].strip()
        if no_feat and no_feat not in candidates:
            candidates.append(no_feat)

    return candidates


# ── Cache lyrics persistant (SQLite) ───────────────────────────────────────────────────
# Une ligne par morceau dans lyrics_cache.db : une sauvegarde n'écrit que les morceaux
# qui ont changé, au lieu de réécrire tout le fichier (6 Mo en JSON).
# L'ancien lyrics_cache.json est importé une seule fois puis renommé en .migrated.
_CACHE_FILE = "lyrics_cache.json"   # ancien format, lu seulement pour la migration
_CACHE_DB = "lyrics_cache.db"
_cache_lock = threading.RLock()  # réentrant : certaines fonctions sauvegardent en le tenant déjà
_cache_dirty = False  # flag pour savoir si on doit sauvegarder
_saved_rows: dict = {}  # clé -> JSON tel qu'il est dans la base (sert à repérer ce qui a changé)


def _plain_from_synced(synced) -> str:
    """Texte brut reconstruit depuis les lignes synchronisées [(t, texte), ...]."""
    out = []
    for item in synced or []:
        try:
            out.append(str(item[1]))
        except (IndexError, TypeError):
            pass
    return "\n".join(out)


def _cache_db_path():
    return Path(__file__).parent / _CACHE_DB


def _db_connect():
    import sqlite3
    con = sqlite3.connect(str(_cache_db_path()), timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("CREATE TABLE IF NOT EXISTS songs (key TEXT PRIMARY KEY, data TEXT NOT NULL)")
    return con


def _entry_to_json(entry) -> str:
    """Version compacte pour le disque : sans le texte brut en double, sans espaces."""
    import json as _json
    if isinstance(entry, dict) and entry.get("synced") and "plain" in entry:
        entry = {k: v for k, v in entry.items() if k != "plain"}
    return _json.dumps(entry, ensure_ascii=False, separators=(",", ":"))


def _migrate_json(con) -> int:
    """Importe l'ancien lyrics_cache.json dans la base (une seule fois)."""
    import json as _json, os as _os
    path = _cache_db_path().with_name(_CACHE_FILE)
    if not path.exists():
        return 0
    data = _json.loads(path.read_text(encoding='utf-8'))
    rows = [(k, _entry_to_json(v)) for k, v in data.items()]
    with con:
        con.executemany("INSERT OR REPLACE INTO songs (key, data) VALUES (?, ?)", rows)
    _os.replace(path, path.with_name(_CACHE_FILE + ".migrated"))
    print(f"[LYRICS] cache migré vers SQLite : {len(rows)} chansons ({_CACHE_FILE} renommé en .migrated)")
    return len(rows)


def _load_cache() -> dict:
    """Charge le cache depuis lyrics_cache.db (migre l'ancien JSON au premier lancement)."""
    import json as _json
    global _saved_rows
    try:
        con = _db_connect()
        try:
            if con.execute("SELECT COUNT(*) FROM songs").fetchone()[0] == 0:
                _migrate_json(con)
            data, saved = {}, {}
            for key, raw in con.execute("SELECT key, data FROM songs"):
                try:
                    entry = _json.loads(raw)
                except ValueError:
                    print(f"[LYRICS] entrée illisible ignorée : {key}")
                    continue
                # Sur disque, « plain » n'est pas écrit quand « synced » existe (doublon) :
                # on le reconstruit en mémoire pour le reste du code.
                if isinstance(entry, dict) and entry.get("synced") and not entry.get("plain"):
                    entry["plain"] = _plain_from_synced(entry["synced"])
                data[key] = entry
                saved[key] = raw
        finally:
            con.close()
        _saved_rows = saved
        print(f"[LYRICS] cache chargé: {len(data)} chansons")
        _repair_auto_settings(data)
        return data
    except Exception as e:
        print(f"[LYRICS] erreur chargement cache: {e}")
    return {}


_SPEED_LAG_WINDOW = 6.0     # même règle que lyrics_calibrator.SPEED_LAG_WINDOW
_AUTO_OFFSET_LIMIT = 2.5    # au-delà, une mesure du calibreur n'est pas reprise telle quelle (réglage fin seulement)
_REPAIR_BACKUP = "lyrics_cache.before-recalage.db.bak"   # *.bak : hors git


def _repair_auto_settings(data: dict) -> int:
    """Retire les réglages automatiques que l'ancien calibreur a posés à tort.

    L'ancien calibreur cherchait sur ± 60 s et à toutes les vitesses : il a souvent trouvé
    de faux pics. Deux cas sont retirés, une seule fois (les réglages manuels ne bougent pas) :
      - une vitesse dont le décalage mesuré est à plus de 6 s du décalage en place
        (elle faisait dériver les paroles tout le long du morceau, même réglé à la main) ;
      - un décalage auto qui placerait la 1re ligne plus de 3 s avant le début du morceau.
    Les valeurs retirées restent dans l'entrée (speed_rejected, auto_offset_raw).
    """
    global _cache_dirty
    speeds = offsets = kept = 0
    for entry in data.values():
        if not isinstance(entry, dict):
            continue
        source = entry.get("offset_source")
        try:
            if "speed" in entry and not entry.get("speed_ok"):
                raw = entry.get("auto_offset_raw")
                ref = float(entry.get("offset") or 0.0) if source == "manual" else 0.0
                if raw is not None and abs(float(raw) - ref) <= _SPEED_LAG_WINDOW:
                    entry["speed_ok"] = 1
                    kept += 1
                else:
                    entry["speed_rejected"] = entry.pop("speed")
                    speeds += 1
                    if source == "auto":            # décalage trouvé avec cette vitesse : sans elle il ne vaut rien
                        entry["offset"] = 0.5
                        entry.pop("offset_source", None)
                        source = None
            if source == "auto":
                first = next((l[0] for l in entry.get("synced") or []
                              if l and l[0] is not None and any(c.isalnum() for c in str(l[1]))), None)
                if first is not None and float(first) + float(entry.get("offset") or 0.0) < -3.0:
                    entry["offset"] = 0.5
                    entry.pop("offset_source", None)
                    offsets += 1
        except (TypeError, ValueError, IndexError):
            continue
    if speeds or offsets:
        try:
            import sqlite3
            backup = _cache_db_path().with_name(_REPAIR_BACKUP)
            with _cache_lock:
                if _cache_db_path().exists() and not backup.exists():
                    src = _db_connect()
                    dst = sqlite3.connect(str(backup))
                    try:
                        src.backup(dst)
                    finally:
                        dst.close()
                        src.close()
        except Exception as e:
            print(f"[LYRICS] copie avant réparation impossible : {e}")
        print(f"[LYRICS] réglages auto retirés : {speeds} vitesse(s), {offsets} décalage(s) impossible(s) "
              f"(copie d'avant : {_REPAIR_BACKUP})")
    if speeds or offsets or kept:
        _cache_dirty = True
    return speeds + offsets


def _changed_rows(cache: dict):
    """(lignes à écrire, clés à supprimer) par rapport à ce qui est déjà dans la base."""
    for attempt in range(3):
        try:
            items = list(cache.items())
            upserts = []
            for key, entry in items:
                raw = _entry_to_json(entry)
                if _saved_rows.get(key) != raw:
                    upserts.append((key, raw))
            removed = [k for k in _saved_rows if k not in cache]
            return upserts, removed
        except RuntimeError:  # dict modifié par un autre thread pendant la copie
            time.sleep(0.05)
    raise RuntimeError("cache modifié en continu, sauvegarde reportée")


def _save_cache(cache: dict):
    """Écrit dans la base les seuls morceaux ajoutés ou modifiés (une transaction)."""
    try:
        upserts, removed = _changed_rows(cache)
        if not upserts and not removed:
            return True
        con = _db_connect()
        try:
            with con:
                con.executemany("INSERT OR REPLACE INTO songs (key, data) VALUES (?, ?)", upserts)
                con.executemany("DELETE FROM songs WHERE key = ?", [(k,) for k in removed])
        finally:
            con.close()
        for key, raw in upserts:
            _saved_rows[key] = raw
        for key in removed:
            _saved_rows.pop(key, None)
        return True
    except Exception as e:
        print(f"[LYRICS] erreur sauvegarde cache: {e}")
        return False


# Cache en mémoire + lazy load
_disk_cache: dict = None


def _get_disk_cache() -> dict:
    """Retourne le cache (le charge si nécessaire)."""
    global _disk_cache
    if _disk_cache is None:
        _disk_cache = _load_cache()
        if _cache_dirty:                # réparation faite au chargement : on l'écrit tout de suite
            _flush_cache_if_dirty()
    return _disk_cache


def _detect_version_suffix(title: str) -> str:
    """
    Détecte les suffixes de version dans le titre.
    Retourne le suffixe normalisé ou une chaîne vide pour la version studio standard.

    Exemples:
    - "Song Name (Live)" -> "live"
    - "Song Name - Live Version" -> "live"
    - "Song Name [Remix]" -> "remix"
    - "Song Name (Studio Version)" -> "studio"
    - "Song Name" -> "" (version standard)
    """
    if not title:
        return ""

    t = title.lower()

    # Suffixes communs à détecter (avec leurs variantes)
    version_patterns = {
        "live": ["live", "live version", "live at", "performed live", "concert", "tour"],
        "studio": ["studio", "studio version", "original", "album version"],
        "remix": ["remix", "remastered", "mix"],
        "acoustic": ["acoustic", "unplugged"],
        "radio": ["radio edit", "radio", "radio version"],
        "extended": ["extended", "extended version", "extended mix"],
        "instrumental": ["instrumental", "karaoke"],
        "demo": ["demo", "demo version"],
    }

    # Cherche d'abord les patterns entre parenthèses
    import re
    paren_match = re.search(r'\(([^)]+)\)', t)
    if paren_match:
        content = paren_match.group(1)
        for version, patterns in version_patterns.items():
            for pattern in patterns:
                if pattern in content:
                    return version

    # Cherche les patterns entre crochets
    bracket_match = re.search(r'\[([^\]]+)\]', t)
    if bracket_match:
        content = bracket_match.group(1)
        for version, patterns in version_patterns.items():
            for pattern in patterns:
                if pattern in content:
                    return version

    # Cherche les patterns après un tiret
    if " - " in t:
        parts = t.split(" - ")
        for part in parts:
            for version, patterns in version_patterns.items():
                for pattern in patterns:
                    if pattern in part:
                        return version

    # Cherche les patterns directement dans le titre
    for version, patterns in version_patterns.items():
        for pattern in patterns:
            if f" {pattern}" in t or f"{pattern} " in t:
                return version

    return ""  # Version standard (studio par défaut)


def _cache_key(artist: str, title: str) -> str:
    """Génère une clé de cache qui inclut la version de la chanson."""
    version = _detect_version_suffix(title)
    if version:
        return f"{artist.lower()}|{title.lower()}|{version}"
    return f"{artist.lower()}|{title.lower()}|studio"


def _get_cached_lyrics(artist: str, title: str) -> dict | None:
    """Retourne les lyrics depuis le cache, ou None."""
    key = _cache_key(artist, title)
    cache = _get_disk_cache()
    entry = cache.get(key)
    if entry and (entry.get("synced") or entry.get("plain")):
        # Met à jour les stats d'écoute
        import time
        entry["last_played"] = time.time()
        entry["play_count"] = entry.get("play_count", 0) + 1
        _mark_cache_dirty()
        version = _detect_version_suffix(title)
        version_str = f" [{version}]" if version else " [studio]"
        print(f"[LYRICS] cache HIT: {artist} - {title}{version_str} (joué {entry['play_count']} fois)")
        return {
            "synced": entry.get("synced", []),
            "plain": entry.get("plain", ""),
            "offset": entry.get("offset", 0.5)
        }
    return None


def _timed(synced) -> bool:
    """True si ces lignes ont des heures (au moins la 1re)."""
    try:
        return bool(synced) and synced[0][0] is not None
    except (IndexError, TypeError):
        return False


def _same_version(a, b) -> bool:
    """True si deux listes de lignes sont la même version des paroles (mêmes heures)."""
    try:
        return _timed(a) and _timed(b) and lyrics_sig(a) == lyrics_sig(b)
    except (TypeError, ValueError, IndexError):
        return False


def _set_cached_lyrics(artist: str, title: str, synced: list, plain: str, offset: float = 0.5,
                       source: str | None = None, force: bool = False) -> bool:
    """Sauvegarde les lyrics dans le cache. Renvoie False si les paroles déjà gardées restent en place.

    Le décalage d'un morceau est réglé sur une version précise des paroles : une fois réglé
    (à la main ou par le calibreur), une recherche automatique ne remplace plus ces paroles
    par une autre version. `force` : demande explicite (menu des paroles).
    """
    key = _cache_key(artist, title)
    cache = _get_disk_cache()
    import time
    existing = cache.get(key, {})
    if existing.get("chosen") and existing.get("synced"):
        # Paroles choisies dans le menu : la recherche automatique ne les remplace pas.
        existing["last_played"] = time.time()
        _mark_cache_dirty()
        return False
    tuned = existing.get("offset_source") in ("manual", "auto")   # réglé à la main ou par le calibreur
    if tuned:
        offset = existing["offset"]
        if not force and _timed(existing.get("synced")) and not _same_version(existing["synced"], synced):
            existing["last_played"] = time.time()
            _mark_cache_dirty()
            print(f"[LYRICS] cache : paroles gardées (décalage déjà réglé dessus) : {artist} - {title}")
            return False
    cache[key] = {
        **existing,
        "artist": artist,
        "title": title,
        "synced": synced,
        "plain": plain,
        "offset": offset,
        "last_played": time.time(),
        "play_count": 1
    }
    if source and source != "cache":
        cache[key]["source"] = str(source).replace("lrclib_fast", "lrclib")
    _mark_cache_dirty()
    print(f"[LYRICS] cache SAVE: {artist} - {title}")
    return True


def _cached_synced(artist: str, title: str) -> dict | None:
    """Paroles synchronisées déjà gardées pour ce morceau, ou None.

    Ce sont elles qu'on réaffiche à chaque écoute : le décalage du morceau a été réglé dessus.
    """
    entry = _get_disk_cache().get(_cache_key(artist, title)) or {}
    lines = [(l[0], l[1]) for l in entry.get("synced") or [] if isinstance(l, (list, tuple)) and len(l) >= 2]
    if not _timed(lines):
        return None
    return {"synced": lines, "plain": entry.get("plain", ""),
            "source": entry.get("source") or "cache", "_cached": True}


def _mark_cache_dirty():
    """Marque le cache comme sale (à sauvegarder)."""
    global _cache_dirty
    _cache_dirty = True


_CACHE_SAVE_EVERY = 20.0     # au plus une écriture du cache toutes les 20 s
_CACHE_BACKUP_EVERY = 3600.0 # copie de secours au plus une fois par heure
_cache_saved_at = float("-inf")
_cache_backup_at = float("-inf")
_cache_timer = None


def _flush_cache_if_dirty(force: bool = False):
    """Sauvegarde le cache si modifié.

    Les sauvegardes rapprochées sont regroupées (une toutes les 20 s) ; une
    sauvegarde différée est programmée pour ne rien perdre. `force` écrit tout
    de suite (réglage manuel, arrêt).
    """
    global _cache_dirty, _cache_saved_at, _cache_timer
    with _cache_lock:
        if not _cache_dirty:
            return
        now = time.monotonic()
        wait = _CACHE_SAVE_EVERY - (now - _cache_saved_at)
        if not force and wait > 0:
            if _cache_timer is None:
                _cache_timer = threading.Timer(wait, _flush_cache_later)
                _cache_timer.daemon = True
                _cache_timer.start()
            return
        _backup_cache()
        _cache_dirty = False
        if not _save_cache(_get_disk_cache()):
            _cache_dirty = True
        _cache_saved_at = time.monotonic()


def _flush_cache_later():
    global _cache_timer
    _cache_timer = None
    _flush_cache_if_dirty()


def _backup_cache():
    """Copie de secours de la base (lyrics_cache.db.bak), au plus une fois par heure."""
    global _cache_backup_at
    if time.monotonic() - _cache_backup_at < _CACHE_BACKUP_EVERY:
        return
    try:
        import sqlite3
        if not _cache_db_path().exists():
            return
        src = _db_connect()
        dst = sqlite3.connect(str(_cache_db_path().with_name(_CACHE_DB + ".bak")))
        try:
            src.backup(dst)   # copie cohérente même pendant une écriture
        finally:
            dst.close()
            src.close()
        _cache_backup_at = time.monotonic()
    except Exception:
        pass  # ne pas bloquer si la copie échoue


def set_auto_offset(artist: str, title: str, offset: float, raw: float, score: float,
                    speed: float = 1.0) -> bool:
    """Décalage (et vitesse) trouvés par lyrics_calibrator.

    La vitesse s'applique toujours (même avec un décalage réglé à la main, qui reste
    alors tel quel). Renvoie False si le décalage n'a pas été appliqué (réglage manuel).
    """
    global _calibrated_offset, _calibration_done, _calibrated_speed
    key = _cache_key(artist, title)
    cache = _get_disk_cache()
    entry = cache.setdefault(key, {"artist": artist, "title": title})
    entry["auto_offset_raw"] = round(float(raw), 2)
    entry["auto_score"] = round(float(score), 3)
    speed = float(speed or 1.0)
    if abs(speed - 1.0) > 0.01:
        entry["speed"] = round(speed, 4)
        entry["speed_ok"] = 1
    else:
        entry.pop("speed", None)
        speed = 1.0
    if aligned_setting(artist, title):
        _mark_cache_dirty()                      # mesure gardée, mais l'alignement fixe décalage et vitesse
        return False
    current = bool(_state and _cache_key(_state.get("artist", ""), _state.get("title", "")) == key)
    if current:
        _calibrated_speed = speed
    if entry.get("offset_source") == "manual":
        _mark_cache_dirty()
        return False
    entry["offset"] = round(float(offset), 2)
    entry["offset_source"] = "auto"
    with _lock:
        if (_state and _cache_key(_state.get("artist", ""), _state.get("title", "")) == key):
            _calibrated_offset = float(offset)
            _calibration_done = True
    _mark_cache_dirty()
    _flush_cache_if_dirty()
    return True


def aligned_setting(artist: str, title: str, ignore_manual: bool = False):
    """(décalage, vitesse) qui posent le karaoké aligné pile sur la voix, ou None.

    Les mots alignés sont rangés en heure LRC : lrc = a * audio + b (« recalage » de karaoke_align).
    Ils ne tombent sur la voix qu'avec vitesse = 1 / a et décalage = -b / a. Tout autre décalage
    (celui du calibreur, ou un ancien réglage à la main) les décale d'autant.
    Un réglage à la main fait après l'alignement passe devant, sauf avec ignore_manual (bouton Auto).
    """
    entry = _get_disk_cache().get(_cache_key(artist, title), {})
    data = entry.get("karaoke_aligned") or {}
    rec = data.get("recalage")
    if not rec or not entry.get("synced"):
        return None
    if (not ignore_manual and entry.get("offset_source") == "manual"
            and float(entry.get("offset_at") or 0) > float(data.get("at") or 0)):
        return None
    try:
        from karaoke_align import signature
        if data.get("sig") != signature(entry["synced"]):
            return None                          # paroles changées depuis : l'alignement ne vaut plus
        a, b = float(rec["a"]), float(rec["b"])
    except Exception:
        return None
    if not 0.9 < a < 1.1:
        return None                              # vitesse trop différente : alignement douteux, on n'y touche pas
    offset = round(-b / a, 2)
    return (offset, round(1.0 / a, 4)) if abs(offset) <= 60 else None


def _apply_aligned_now(artist: str, title: str):
    """Un alignement vient d'arriver pour ce morceau : son réglage s'applique tout de suite."""
    global _calibrated_offset, _calibration_done, _calibrated_speed
    setting = aligned_setting(artist, title)
    if not setting:
        return None
    with _lock:
        if _state and _cache_key(_state.get("artist", ""), _state.get("title", "")) == _cache_key(artist, title):
            _calibrated_offset, _calibrated_speed = setting
            _calibration_done = True
    try:
        import lyrics_calibrator
        lyrics_calibrator.calibrator.note_aligned(artist, title, setting[0])
    except Exception:
        pass
    return setting


def _offset_source(artist: str, title: str):
    """« aligned », « manual », « auto » ou None (aucun réglage) pour le morceau."""
    if aligned_setting(artist, title):
        return "aligned"
    return _get_disk_cache().get(_cache_key(artist, title), {}).get("offset_source")


def reset_offset_to_auto(artist: str, title: str):
    """Oublie le réglage manuel : reprend la dernière mesure du calibreur (corrigée de l'écart appris), sinon aucun décalage."""
    global _calibrated_offset, _calibration_done, _calibrated_speed
    key = _cache_key(artist, title)
    entry = _get_disk_cache().setdefault(key, {"artist": artist, "title": title})
    setting = aligned_setting(artist, title, ignore_manual=True)
    if setting:
        # Karaoké aligné : le bon réglage est connu exactement, pas besoin du calibreur.
        entry["offset"], entry["offset_source"] = setting[0], "auto"
        entry.pop("offset_at", None)
        _mark_cache_dirty()
        _flush_cache_if_dirty(force=True)
        _apply_aligned_now(artist, title)
        return setting[0]
    raw = entry.get("auto_offset_raw")
    if raw is not None and abs(raw) > _AUTO_OFFSET_LIMIT:
        raw = None                     # mesure loin de zéro : pas fiable, on repart sans décalage
    offset = None
    if raw is not None:
        try:
            import lyrics_calibrator
            offset = round(raw + lyrics_calibrator.bias_for(lyrics_calibrator._device()), 2)
        except Exception:
            offset = raw
        entry["offset"], entry["offset_source"] = offset, "auto"
    else:
        entry["offset"] = 0.5          # valeur « pas encore calibré »
        entry.pop("offset_source", None)
    with _lock:
        if _state and _cache_key(_state.get("artist", ""), _state.get("title", "")) == key:
            _calibrated_offset = offset
            _calibration_done = offset is not None
    try:
        import lyrics_calibrator
        lyrics_calibrator.calibrator.note_auto(artist, title, offset)
    except Exception:
        pass
    _mark_cache_dirty()
    _flush_cache_if_dirty(force=True)
    return offset


def note_auto_offset(artist: str, title: str, raw: float, score: float):
    """Mesure du calibreur gardée pour un morceau réglé à la main (sert à apprendre l'écart)."""
    entry = _get_disk_cache().setdefault(_cache_key(artist, title), {"artist": artist, "title": title})
    if entry.get("auto_offset_raw") != round(float(raw), 2):
        entry["auto_offset_raw"] = round(float(raw), 2)
        entry["auto_score"] = round(float(score), 3)
        _mark_cache_dirty()
        _flush_cache_if_dirty()


def set_song_offset(artist: str, title: str, offset: float):
    """Set a correction in seconds; positive values delay the lyrics."""
    global _calibrated_offset, _calibration_done
    import math
    if not math.isfinite(offset) or abs(offset) > 60:
        raise ValueError("Le décalage doit être compris entre -60 et 60 secondes")
    with _lock:
        if (_state and _cache_key(_state.get("artist", ""), _state.get("title", ""))
                == _cache_key(artist, title)):
            _calibrated_offset = offset
            _calibration_done = True
    key = _cache_key(artist, title)
    cache = _get_disk_cache()
    entry = cache.setdefault(key, {"artist": artist, "title": title})
    entry["offset"] = offset
    entry["offset_source"] = "manual"
    entry["offset_at"] = round(time.time(), 1)   # plus récent que l'alignement : il passe devant
    _mark_cache_dirty()
    _flush_cache_if_dirty(force=True)
    try:
        import lyrics_calibrator
        lyrics_calibrator.calibrator.note_manual(artist, title, offset)
    except Exception as e:
        print(f"[LYRICS] calibreur : {e}")



def get_song_offset(artist: str, title: str) -> float | None:
    """Retourne l'offset personnalisé pour une chanson, ou None."""
    key = _cache_key(artist, title)
    cache = _get_disk_cache()
    if key in cache:
        return cache[key].get("offset")
    return None


# Anciens noms pour compatibilité
def _get_cached(artist: str, title: str) -> dict | None:
    return _get_cached_lyrics(artist, title)


def _set_cached(artist: str, title: str, result: dict | None, force: bool = False):
    if result:
        # PRÉSERVER L'OFFSET si présent dans le résultat
        offset = result.get("offset", 0.5)
        # Si le résultat contient un offset, le garder
        # Sinon, essayer de charger l'offset existant du cache
        if offset == 0.5:  # Valeur par défaut
            cache = _get_disk_cache()
            key = _cache_key(artist, title)
            if key in cache and "offset" in cache[key]:
                offset = cache[key]["offset"]
        _set_cached_lyrics(artist, title, result.get("synced", []), result.get("plain", ""), offset,
                           source=result.get("source"), force=force)

# ── Fetch lyrics ──────────────────────────────────────────────────────────────

def _lrclib_get(artist: str, title: str, timeout: float = 12.0):  # Timeout augmenté (lrclib est lent)
    """lrclib.net API (gratuit, sync+plain).

    Stratégie pour MAXIMISER les paroles synchronisées :
      1) /api/get  -> correspondance exacte artiste/titre (renvoie le LRC sync
         le plus fiable quand il existe).
      2) /api/search -> en secours, mais on ne prend PAS bêtement le premier
         résultat : on privilégie une version qui a réellement `syncedLyrics`,
         puis à défaut une version plain.
    """
    import urllib.request, urllib.parse, urllib.error, json as _json
    headers = {"User-Agent": "BoxScreen (https://github.com/) lyrics-sync"}
    plain_fallback = None

    def _has_synced(entry):
        return bool(entry and entry.get("syncedLyrics"))

    def _request_json(req):
        # Une panne temporaire ne signifie pas que le morceau est absent.
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    return _json.loads(response.read().decode())
            except urllib.error.HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt:
                    raise
                print(f"[LYRICS]   lrclib HTTP {exc.code}: nouvelle tentative dans 1s")
                time.sleep(1.0)

    # 1) /api/get : correspondance exacte (meilleur taux de sync)
    try:
        params = urllib.parse.urlencode({
            "artist_name": artist,
            "track_name": title,
        })
        req = urllib.request.Request(f"https://lrclib.net/api/get?{params}", headers=headers)
        entry = _request_json(req)
        if entry:
            if _has_synced(entry):
                print("[LYRICS]   lrclib /get: version synchronisée trouvée")
                return entry
            # /get a répondu mais sans sync -> on garde en réserve, on tente search
            if entry and entry.get("plainLyrics"):
                plain_fallback = entry
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[LYRICS]   lrclib /get error: {e.code}")
    except Exception as e:
        print(f"[LYRICS]   lrclib /get error: {e}")

    # 2) /api/search : on privilégie la première version AVEC syncedLyrics
    for variant in _clean_title(title):
        q = f"{artist} {variant}".strip()
        params = urllib.parse.urlencode({"q": q})
        try:
            req = urllib.request.Request(f"https://lrclib.net/api/search?{params}", headers=headers)
            results = _request_json(req)
            if results:
                if not isinstance(results, list):
                    continue
                # Un titre simplifié ne doit pas ramener une autre chanson.
                matches = [x for x in results if isinstance(x, dict)
                           and _fuzzy_match(artist, x.get("artistName") or "") >= 0.6
                           and _fuzzy_match(title, x.get("trackName") or "") >= 0.8]
                synced = next((x for x in matches if _has_synced(x)), None)
                if synced:
                    print(f"[LYRICS]   lrclib /search: sync trouvé parmi {len(results)} résultats")
                    return synced
                if plain_fallback is None:
                    plain_fallback = next((x for x in matches if x.get("plainLyrics")), None)
        except Exception as e:
            print(f"[LYRICS]   lrclib /search error: {e}")

    # 3) Rien de mieux que le plain de /get s'il existait
    return plain_fallback


def _lyrics_ovh_get(artist: str, title: str, timeout: float = 1.5):  # 2s -> 1.5s
    """lyrics.ovh API (gratuit, plain only)."""
    import urllib.request, urllib.parse, json as _json
    try:
        a_enc = urllib.parse.quote(artist, safe="")
        t_enc = urllib.parse.quote(title, safe="")
        req = urllib.request.Request(f"https://api.lyrics.ovh/v1/{a_enc}/{t_enc}")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = _json.loads(r.read().decode())
            if data.get("lyrics"):
                return {"plainLyrics": data["lyrics"], "syncedLyrics": ""}
    except Exception:
        pass
    return None


def _genius_fetch(artist: str, title: str):
    """Genius.com via recherche HTML (fallback, plus complet mais plus lent)."""
    import urllib.request, urllib.parse, json as _json, re as _re
    try:
        # Recherche Genius API avec User-Agent valide
        q = f"{artist} {title}".strip()
        params = urllib.parse.urlencode({"q": q})
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        req = urllib.request.Request(
            f"https://genius.com/api/search/multi?{params}",
            headers=headers
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            data = _json.loads(r.read().decode())
            hits = data.get("response", {}).get("sections", [])
            for section in hits:
                for hit in section.get("hits", []):
                    if hit.get("type") == "song":
                        path = hit.get("result", {}).get("path")
                        if path:
                            # Récupère les lyrics depuis la page
                            url = f"https://genius.com{path}"
                            req2 = urllib.request.Request(url, headers=headers)
                            with urllib.request.urlopen(req2, timeout=5) as r2:
                                html = r2.read().decode()
                                # Genius met les lyrics dans <div data-lyrics="true">
                                match = _re.search(r'<div data-lyrics="true">([^<]+)</div>', html, _re.DOTALL)
                                if not match:
                                    # Fallback: cherche dans le JSON embedded
                                    match = _re.search(r'"content":"((?:[^"\\]|\\.)*)"', html)
                                if match:
                                    # Unescape JSON
                                    lyrics = match.group(1).replace('\\n', '\n').replace('\\"', '"').replace('\\/', '/')
                                    if len(lyrics) > 100:  # sanity check
                                        return {"plainLyrics": lyrics, "syncedLyrics": ""}
    except Exception as e:
        pass
    return None


def _chartlyrics_get(artist: str, title: str, timeout: float = 2.0):
    """ChartLyrics API (gratuit, nécessite parsing)."""
    import urllib.request, urllib.parse
    try:
        params = urllib.parse.urlencode({"artist": artist, "song": title})
        req = urllib.request.Request(f"http://api.chartlyrics.com/apiv1.asmx/SearchLyricDirect?{params}", timeout=timeout)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            # ChartLyrics retourne XML, on extrait le Lyric
            import xml.etree.ElementTree as ET
            content = r.read().decode()
            root = ET.fromstring(content)
            # Cherche <Lyric>...</Lyric>
            lyric_elem = root.find('.//Lyric')
            if lyric_elem is not None and lyric_elem.text:
                return {"plainLyrics": lyric_elem.text, "syncedLyrics": ""}
    except Exception:
        pass
    return None


# ── YouTube OAuth2 ─────────────────────────────────────────────────────────────
_YOUTUBE_OAUTH_FILE = "youtube_oauth.json"
_YOUTUBE_CLIENT_ID = "36717679904-4a4tq23ooo123dg348f6k3jens68mlq6.apps.googleusercontent.com"
_YOUTUBE_CLIENT_SECRET = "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"

# ── Quota backoff ───────────────────────────────────────────────────────────────
# La YouTube Data API a un quota journalier (10 000 unités par défaut) qui se
# réinitialise à minuit, heure du Pacifique (PT). Une fois un 403 "quota
# exceeded" rencontré, inutile de retenter avant le reset : on persiste un
# timestamp d'expiration sur disque pour désactiver tout appel OAuth d'ici là.
_QUOTA_BACKOFF_FILE = "youtube_quota_backoff.json"
_quota_blocked_until = 0.0  # epoch seconds (time.time) ; 0 = pas bloqué


def _pacific_midnight_epoch_after(now_epoch: float) -> float:
    """Renvoie l'epoch du prochain minuit Pacifique (reset du quota YouTube)."""
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime, timedelta
        pt = ZoneInfo("America/Los_Angeles")
        now_pt = datetime.fromtimestamp(now_epoch, pt)
        next_midnight = (now_pt + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return next_midnight.timestamp()
    except Exception:
        # Fallback grossier : +24h (PT ~ UTC-7/-8, l'imprécision est sans risque)
        return now_epoch + 24 * 3600


def _load_quota_backoff() -> float:
    """Charge le timestamp de blocage quota depuis le disque (0 si aucun/expiré)."""
    global _quota_blocked_until
    import json as _json, os as _os
    try:
        if _os.path.exists(_QUOTA_BACKOFF_FILE):
            with open(_QUOTA_BACKOFF_FILE) as f:
                _quota_blocked_until = float(_json.load(f).get("blocked_until", 0))
    except Exception:
        _quota_blocked_until = 0.0
    return _quota_blocked_until


def _quota_is_blocked() -> bool:
    """True si on est encore dans la fenêtre de backoff quota."""
    global _quota_blocked_until
    if _quota_blocked_until == 0.0:
        _load_quota_backoff()
    if _quota_blocked_until and time.time() < _quota_blocked_until:
        return True
    if _quota_blocked_until and time.time() >= _quota_blocked_until:
        _quota_blocked_until = 0.0  # fenêtre passée, on réactive
    return False


def _set_quota_blocked():
    """Marque le quota comme épuisé jusqu'au prochain reset PT, persiste sur disque."""
    global _quota_blocked_until
    import json as _json
    _quota_blocked_until = _pacific_midnight_epoch_after(time.time())
    try:
        with open(_QUOTA_BACKOFF_FILE, "w") as f:
            _json.dump({"blocked_until": _quota_blocked_until}, f)
    except Exception:
        pass
    try:
        from datetime import datetime
        when = datetime.fromtimestamp(_quota_blocked_until).strftime("%H:%M")
        print(f"[LYRICS]   ⏸ quota YouTube épuisé - OAuth désactivé jusqu'au reset (~{when})")
    except Exception:
        print("[LYRICS]   ⏸ quota YouTube épuisé - OAuth désactivé jusqu'au reset")


def _get_youtube_credentials():
    """Get OAuth2 credentials for YouTube Data API."""
    import json as _json
    import os as _os
    if not _os.path.exists(_YOUTUBE_OAUTH_FILE):
        return None
    try:
        from google.oauth2.credentials import Credentials
        import google.auth.transport.requests
    except ImportError:
        print("[LYRICS]   OAuth2 sauté (dépendances Google absentes)")
        return None

    # Load existing credentials if available
    if _os.path.exists(_YOUTUBE_OAUTH_FILE):
        try:
            with open(_YOUTUBE_OAUTH_FILE, 'r') as f:
                token_data = _json.load(f)
            creds = Credentials.from_authorized_user_info(token_data)
            # Refresh if expired
            if creds.expired and creds.refresh_token:
                creds.refresh(google.auth.transport.requests.Request())
                # Save refreshed token
                with open(_YOUTUBE_OAUTH_FILE, 'w') as f:
                    f.write(creds.to_json())
            return creds
        except Exception as e:
            print(f"[LYRICS] OAuth2 load error: {e}")

    # No credentials, need to authorize
    print(f"[LYRICS] YouTube OAuth2 authorization required...")
    print(f"[LYRICS] Please run: python -c \"from lyrics_source import _youtube_auth_setup; _youtube_auth_setup()\"")
    return None


def _youtube_auth_setup():
    """Setup YouTube OAuth2 credentials using local server flow."""
    import json as _json
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
    PORT = 8888  # Fixed port - must be registered in Google Cloud Console

    print(f"[LYRICS] Using port {PORT} for OAuth2...")

    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": _YOUTUBE_CLIENT_ID,
                "client_secret": _YOUTUBE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [f"http://127.0.0.1:{PORT}"]
            }
        },
        scopes=SCOPES
    )

    print("[LYRICS] Opening browser for OAuth2 authorization...")
    print(f"[LYRICS] Make sure http://127.0.0.1:{PORT} is added in Google Cloud Console!")
    creds = flow.run_local_server(host='127.0.0.1', port=PORT, open_browser=True)

    # Save credentials
    with open(_YOUTUBE_OAUTH_FILE, 'w') as f:
        f.write(creds.to_json())

    print(f"[LYRICS] OAuth2 credentials saved to {_YOUTUBE_OAUTH_FILE}")
    return creds


def _fetch_youtube_captions_oauth(video_id: str, creds) -> dict | None:
    """Fetch captions using YouTube Data API with OAuth2."""
    try:
        import urllib.request
        import urllib.error
        import json as _json
        import re as _re

        # Get access token
        if creds.expired and creds.refresh_token:
            creds.refresh(google.auth.transport.requests.Request())

        access_token = creds.token
        print(f"[LYRICS]   OAuth2 token valid: {not creds.expired}, scopes: {creds.scopes}")

        # Get available captions
        url = f"https://www.googleapis.com/youtube/v3/captions?part=snippet&videoId={video_id}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "BoxScreen/1.0",
            "Authorization": f"Bearer {access_token}"
        })

        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                data = _json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            error_body = e.read().decode()
            print(f"[LYRICS]   List captions error: {e.code} - {error_body[:300]}")
            # 403 + "quota" => quota journalier épuisé : on coupe l'OAuth jusqu'au reset
            if e.code == 403 and "quota" in error_body.lower():
                _set_quota_blocked()
            return None

        if not data.get("items"):
            print(f"[LYRICS]   No captions found")
            return None

        # Find English caption (prefer manual over auto)
        caption_id = None
        lang_code = None

        for track_lang in ['en', 'fr']:
            for item in data.get("items", []):
                snippet = item.get("snippet", {})
                if snippet.get("languageCode") == track_lang:
                    caption_id = item.get("id")
                    lang_code = track_lang
                    # Prefer non-auto
                    if snippet.get("trackKind") != "asr":
                        break
            if caption_id:
                break

        # Fallback to any available
        if not caption_id and data.get("items"):
            first = data["items"][0]
            caption_id = first.get("id")
            lang_code = first.get("snippet", {}).get("languageCode", "unknown")

        if not caption_id:
            print(f"[LYRICS]   No suitable caption track")
            return None

        print(f"[LYRICS]   Found caption: {lang_code}, downloading...")

        # Download caption content (SRT format)
        download_url = f"https://www.googleapis.com/youtube/v3/captions/{caption_id}?tfmt=srt"
        print(f"[LYRICS]   Download URL: {download_url[:50]}...")
        req2 = urllib.request.Request(download_url, headers={
            "User-Agent": "BoxScreen/1.0",
            "Authorization": f"Bearer {access_token}"
        })

        try:
            with urllib.request.urlopen(req2, timeout=10) as response:
                print(f"[LYRICS]   Response status: {response.status}")
                content = response.read().decode('utf-8-sig')
                print(f"[LYRICS]   Content length: {len(content)} chars")
        except urllib.error.HTTPError as e:
            # Read error response for more details
            error_body = e.read().decode()
            print(f"[LYRICS]   Caption download HTTP {e.code}: {error_body[:400]}")
            return None

        # Parse SRT format
        synced = _parse_srt_content(content)

        if synced:
            plain = '\n'.join(text for _, text in synced)
            print(f"[LYRICS] OK YouTube OAuth2: {len(synced)} lines")
            return {"synced": synced, "plain": plain}
        else:
            print(f"[LYRICS]   Could not parse SRT")
    except Exception as e:
        print(f"[LYRICS]   YouTube OAuth2 error: {e}")
    return None


def _parse_srt_content(content: str) -> list:
    """Parse SRT format content into (timestamp, text) tuples."""
    import re as _re
    synced = []

    # SRT format:
    # 1
    # 00:00:00,000 --> 00:00:03,000
    # Text here
    # <blank line>

    lines = content.strip().split('\n')
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        # Look for timestamp line: 00:00:00,000 --> 00:00:03,000
        ts_match = _re.match(r'(\d+):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d+):(\d{2}):(\d{2}),(\d{3})', line)
        if ts_match:
            # Use start time
            hours = int(ts_match.group(1))
            minutes = int(ts_match.group(2))
            seconds = int(ts_match.group(3))
            millis = int(ts_match.group(4))
            timestamp = hours * 3600 + minutes * 60 + seconds + millis / 1000.0

            # Next lines are the text until empty line or next number
            i += 1
            text_parts = []
            while i < len(lines):
                next_line = lines[i].strip()
                # Stop at empty line or next subtitle number
                if not next_line or next_line.isdigit():
                    break
                # Skip timestamps
                if _re.match(r'\d+:\d{2}:\d{2},\d{3}', next_line):
                    i += 1
                    continue
                text_parts.append(next_line)
                i += 1

            text = ' '.join(text_parts).strip()
            # Clean up artifacts
            text = _re.sub(r'\[.*?\]', '', text)
            text = _re.sub(r'♪', '', text)
            text = text.strip()

            if text:
                synced.append((timestamp, text))

        else:
            i += 1

    return synced


_CAPTION_NOISE_RE = re.compile(
    '|'.join([
        r'^\[[^\]]+\]$',  # [Anything in brackets]
        r'^♪+$',           # Musical notes only
        r'^\s+$',          # Whitespace only
    ]),
    re.IGNORECASE,
)


def _clean_caption_line(text: str) -> str:
    """Nettoie une ligne de sous-titre (crochets, notes de musique)."""
    text = re.sub(r'\[.*?\]', '', text)  # Remove bracketed content
    text = re.sub(r'♪', '', text)         # Remove musical notes
    return text.strip()


def _entries_to_lyrics(entries, source: str) -> dict | None:
    """Convertit [(start, text), ...] en dict {synced, plain}, filtre le bruit."""
    synced = []
    for ts, text in entries:
        text = (text or '').strip()
        if not text or _CAPTION_NOISE_RE.match(text):
            continue
        text = _clean_caption_line(text)
        if text:
            synced.append((ts, text))

    if synced:
        plain = '\n'.join(t for _, t in synced)
        print(f"[LYRICS] OK YouTube captions ({source}): {len(synced)} lines")
        return {"synced": synced, "plain": plain}
    print(f"[LYRICS]   All lines were filtered as noise ({source})")
    return None


def _get_cookies_file() -> str | None:
    """Retourne le chemin du cookies.txt du projet (priorité absolue)."""
    import pathlib
    cookies_path = pathlib.Path(__file__).parent / "cookies.txt"
    if cookies_path.exists():
        return str(cookies_path)
    return None


def _fetch_captions_transcript_api(video_id: str) -> dict | None:
    """Récupère les sous-titres via youtube-transcript-api (pas d'OAuth)."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        import os

        print(f"[LYRICS]   -> Trying youtube-transcript-api...")

        # PRIORITÉ ABSOLUE: cookies.txt du projet pour éviter le blocage IP
        cookies_file = _get_cookies_file() or os.environ.get("YTDLP_COOKIES_FILE")
        api = None
        if cookies_file and os.path.exists(cookies_file):
            try:
                import requests
                from http.cookiejar import MozillaCookieJar
                jar = MozillaCookieJar(cookies_file)
                jar.load(ignore_discard=True, ignore_expires=True)
                sess = requests.Session()
                sess.cookies = jar
                api = YouTubeTranscriptApi(http_client=sess)
                print(f"[LYRICS]   transcript-api: [OK] cookies file = {cookies_file}")
            except TypeError:
                # Ancienne signature: pas de http_client -> fallback cookie_path
                try:
                    api = YouTubeTranscriptApi(cookie_path=cookies_file)
                    print(f"[LYRICS]   transcript-api: [OK] cookie_path = {cookies_file}")
                except Exception:
                    api = None
            except Exception as ce:
                print(f"[LYRICS]   transcript-api cookies error: {str(ce)[:60]}")
                api = None
        if api is None:
            print(f"[LYRICS]   transcript-api: [WARN]  sans cookies (IP risk)")
            api = YouTubeTranscriptApi()

        transcripts = None
        for lang in ['en', 'fr', 'es', 'de', 'it', 'pt', 'ja', 'ko', 'zh']:
            try:
                transcripts = api.fetch(video_id, languages=[lang])
                print(f"[LYRICS]   Found captions in language: {lang}")
                break
            except Exception:
                continue

        if not transcripts:
            try:
                transcripts = api.fetch(video_id)
                print(f"[LYRICS]   Found captions (default language)")
            except Exception as e:
                error_str = str(e)
                if "RequestBlocked" in error_str or "IPBlocked" in error_str:
                    print(f"[LYRICS]   YouTube blocking requests (IP blocked)")
                else:
                    print(f"[LYRICS]   No captions: {error_str[:60]}")
                return None

        raw = transcripts.to_raw_data() if transcripts else None
        if not raw:
            print(f"[LYRICS]   Empty transcript")
            return None

        entries = [(e.get('start', 0), e.get('text', '')) for e in raw]
        return _entries_to_lyrics(entries, "transcript-api")
    except Exception as e:
        import warnings
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        print(f"[LYRICS]   youtube-transcript-api error: {e}")
    return None


def _parse_vtt(vtt_text: str) -> list:
    """Parse un fichier WebVTT en [(start_seconds, text), ...]."""
    entries = []
    ts_re = re.compile(
        r'(\d{2}):(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*'
        r'(\d{2}):(\d{2}):(\d{2})[.,](\d{3})'
    )
    blocks = re.split(r'\n\s*\n', vtt_text)
    seen = set()
    for block in blocks:
        lines = block.strip().splitlines()
        if not lines:
            continue
        start = None
        text_lines = []
        for line in lines:
            m = ts_re.search(line)
            if m:
                h, mn, s, ms = int(m[1]), int(m[2]), int(m[3]), int(m[4])
                start = h * 3600 + mn * 60 + s + ms / 1000.0
            elif line.strip() and not line.strip().isdigit() \
                    and not line.startswith('WEBVTT') \
                    and not line.startswith('Kind:') \
                    and not line.startswith('Language:'):
                # Remove inline VTT tags like <00:00:01.000><c> ... </c>
                clean = re.sub(r'<[^>]+>', '', line).strip()
                if clean:
                    text_lines.append(clean)
        if start is not None and text_lines:
            text = ' '.join(text_lines)
            # yt-dlp auto-subs repeat lines across cues; dedupe consecutive
            if text not in seen:
                entries.append((start, text))
                seen.add(text)
    return entries


def _fetch_captions_ytdlp(video_id: str) -> dict | None:
    """Dernier recours: extrait les sous-titres via yt-dlp (auto-subs inclus)."""
    import tempfile, os, glob, subprocess, sys

    try:
        import yt_dlp  # noqa: F401
    except Exception:
        print(f"[LYRICS]   yt-dlp not installed, skipping")
        return None

    print(f"[LYRICS]   -> Trying yt-dlp...")
    url = f"https://www.youtube.com/watch?v={video_id}"
    # Patterns regex: YouTube nomme parfois les pistes "en-<id-vidéo>"
    # (ex: en-nP7-2PuUl7o). 'en.*' matche toutes les variantes anglaises,
    # idem pour les autres langues. Un 'en' nu seul ne matcherait rien.
    langs = "en.*,fr.*,es.*,de.*,it.*,pt.*,ja.*,ko.*,zh.*"

    try:
        with tempfile.TemporaryDirectory() as tmp:
            out_tmpl = os.path.join(tmp, "%(id)s.%(ext)s")
            cmd = [
                sys.executable, "-m", "yt_dlp",
                "--skip-download",
                "--write-subs",
                "--write-auto-subs",
                "--sub-langs", langs,
                "--sub-format", "vtt",
                # yt-dlp essaie Deno puis Node si le premier solveur échoue.
                "--js-runtimes", "node",
                "--remote-components", "ejs:github",
                "-o", out_tmpl,
                url,
            ]
            # Auth via cookies du navigateur pour contourner le blocage IP.
            # PRIORITÉ ABSOLUE: cookies.txt du projet, puis env vars.
            cookies_file = _get_cookies_file() or os.environ.get("YTDLP_COOKIES_FILE")
            # Pas de lecture des cookies de Chrome par défaut : Chrome verrouille sa base
            # quand il est ouvert et chaque essai échouait. Mettre cookies.txt dans le dossier.
            cookies_browser = os.environ.get("YTDLP_COOKIES_BROWSER", "none")
            if cookies_file and os.path.exists(cookies_file):
                cmd[-1:-1] = ["--cookies", cookies_file]
                print(f"[LYRICS]   yt-dlp: [OK] cookies file = {cookies_file}")
            elif cookies_browser and cookies_browser.lower() != "none":
                cmd[-1:-1] = ["--cookies-from-browser", cookies_browser]
                print(f"[LYRICS]   yt-dlp: cookies-from-browser = {cookies_browser}")
            # Le processus enfant doit aussi voir les dépendances locales de Phosphor.
            env = os.environ.copy()
            env["PYTHONPATH"] = os.pathsep.join(str(p) for p in sys.path if p)
            env["PYTHONIOENCODING"] = "utf-8"
            proc = subprocess.run(
                cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=20, env=env
            )
            vtt_files = sorted(glob.glob(os.path.join(tmp, "*.vtt")))
            if proc.returncode or (not vtt_files and proc.stderr):
                err = (proc.stderr or "").strip()
                if len(err) > 1800:
                    err = f"{err[:900]}\n…\n{err[-900:]}"
                print(f"[LYRICS]   yt-dlp sous-titres ({video_id}, code {proc.returncode}) : {err}")
            if not vtt_files:
                print(f"[LYRICS]   yt-dlp found no subtitles")
                return None

            # Prefer non-auto subs (filename without 'auto') if present
            vtt_files.sort(key=lambda f: ('auto' in os.path.basename(f).lower(), f))
            with open(vtt_files[0], encoding='utf-8') as f:
                vtt_text = f.read()

            entries = _parse_vtt(vtt_text)
            if not entries:
                print(f"[LYRICS]   yt-dlp: empty after parse")
                return None
            return _entries_to_lyrics(entries, "yt-dlp")
    except subprocess.TimeoutExpired as exc:
        err = (exc.stderr or b"").decode("utf-8", errors="replace").strip()
        print(f"[LYRICS]   yt-dlp sous-titres ({video_id}) : délai dépassé après {exc.timeout} s")
        if err:
            print(err[-1800:])
    except Exception as e:
        print(f"[LYRICS]   yt-dlp error: {e}")
    return None


def _fetch_youtube_captions(video_id: str) -> dict | None:
    """Récupère les sous-titres YouTube.

    Ordre: transcript-api (fiable, vidéos tierces) -> yt-dlp (si IP bloquée
    ou auto-subs) -> OAuth2 (seulement utile pour tes propres vidéos).
    """
    print(f"[LYRICS]   Fetching captions for video_id: {video_id}")

    # 1) youtube-transcript-api en priorité (pas d'OAuth, marche sur vidéos tierces)
    result = _fetch_captions_transcript_api(video_id)
    if result:
        return result

    # 2) yt-dlp en secours (IP blocking, auto-subs)
    print(f"[LYRICS]   -> transcript-api failed, trying yt-dlp...")
    result = _fetch_captions_ytdlp(video_id)
    if result:
        return result

    # 3) OAuth2 en dernier (utile uniquement si la vidéo t'appartient).
    #    On saute si le quota est déjà épuisé : inutile de brûler un appel.
    if _quota_is_blocked():
        print(f"[LYRICS]   -> OAuth2 sauté (quota YouTube épuisé jusqu'au reset)")
        return None
    creds = _get_youtube_credentials()
    if creds:
        print(f"[LYRICS]   -> yt-dlp failed, trying YouTube OAuth2...")
        result = _fetch_youtube_captions_oauth(video_id, creds)
        if result:
            return result
        print(f"[LYRICS]   -> OAuth2 failed too")

    return None


def _result_to_lyrics(data: dict) -> dict | None:
    """Convertit un résultat lrclib en dict interne, ou None si vide."""
    synced = data.get("syncedLyrics") or ""
    plain  = data.get("plainLyrics")  or ""

    if synced:
        return {"synced": _parse_lrc(synced), "plain": plain}

    if plain:
        plain_lines = [(None, l) for l in plain.splitlines() if l.strip()]

        # Essaie de créer des timestamps estimés avec le BPM
        try:
            import bpm_source as _bs
            bpm = _bs.get_bpm()
            if bpm and bpm > 0:
                synced_with_bpm = _create_estimated_sync([l for _, l in plain_lines], bpm)
                print(f"[LYRICS] 🎵 plain lyrics + BPM {bpm:.0f} -> sync estimé")
                return {"synced": synced_with_bpm, "plain": plain}
        except Exception:
            pass

        return {"synced": plain_lines, "plain": plain}

    return None


# ── Scoring de qualité des lyrics ─────────────────────────────────────────────────────
# Le système de scoring évalue plusieurs critères pour choisir la meilleure source
# de paroles parmi lrclib, YouTube captions et autres APIs.

def _normalize_for_match(text: str) -> str:
    """
    Normalise un texte pour la comparaison floue (titre/artiste).
    - lowercase
    - sans feat./prod./remaster/parenthèses
    - sans espaces multiples
    """
    import re as _re
    if not text:
        return ""
    t = text.lower()

    # Retire tout entre parenthèses/crochets (d'abord!)
    t = _re.sub(r'[\(\[][^\)\]]*[\)\]]', '', t)

    # Retire featuring, prod., etc (tout ce qui suit)
    t = _re.sub(r'\s*[Ff][Tt]\.\s+.*$', '', t)
    t = _re.sub(r'\s*[Ff]eat(?:uring)?\.?\s+.*$', '', t)
    t = _re.sub(r'\s*[Pp]rod(?:uced)?\.?\s+(?:by\s+)?$', '', t)
    t = _re.sub(r'\s*[Pp]rod(?:uced)?\.?\s+(?:by\s+)?.*$', '', t)

    # Retire les suffixes courants après tiret (Radio Edit, Remastered, Topic, etc.)
    suffixes = ['radio edit', 'remastered', 'remaster', 'explicit', 'clean',
                'bonus track', 'album version', 'single version', 'topic',
                'official', 'vevo', 'music', 'video', 'hd', 'lyrics']
    for suffix in suffixes:
        t = _re.sub(r'\s*[-–]\s*' + _re.escape(suffix) + r'\b.*$', '', t)

    # Normalise les espaces
    t = ' '.join(t.split())
    return t


def _fuzzy_match(a: str, b: str) -> float:
    """
    Similarité floue entre deux chaînes (0.0 à 1.0).
    Utilise SequenceMatcher de difflib.
    """
    from difflib import SequenceMatcher as _SM
    if not a or not b:
        return 0.0
    na, nb = _normalize_for_match(a), _normalize_for_match(b)
    if not na or not nb:
        return 0.0
    return _SM(None, na, nb).ratio()


def _detect_caption_auto_generated(synced: list) -> tuple[bool, str]:
    """
    Détecte si les captions semblent auto-générées par YouTube.
    Retourne (is_auto, language_code).

    Signes d'auto-generation:
    - Pas de ponctuation ou très peu
    - Tout en minuscules
    - Mots collés (sans espaces)
    - [Music], [Applause], ♪ fréquent
    """
    if not synced or len(synced) < 3:
        return False, ""

    text_samples = [text for _, text in synced[-10:]]  # Dernières lignes
    all_text = ' '.join(text_samples)

    # Compte la ponctuation
    punct_count = sum(1 for c in all_text if c in '.,!?;:')
    punct_ratio = punct_count / len(all_text) if all_text else 0

    # Vérifie si tout est en minuscules
    has_upper = any(c.isupper() for c in all_text if c.isalpha())

    # Mots collés (signe de mauvaise transcription)
    # Un mot "collé" contient plus de 20 caractères sans espace
    has_collapsed = any(len(word) > 20 for word in all_text.split())

    # Signes de bruit (crochets, notes)
    noise_count = sum(1 for line in text_samples if '[' in line or '♪' in line)
    noise_ratio = noise_count / len(text_samples) if text_samples else 0

    # Détection langage (rudimentaire)
    lang = "unknown"
    # Anglais: mots courants
    en_words = ['the', 'and', 'is', 'in', 'to', 'of', 'you', 'that']
    fr_words = ['le', 'la', 'les', 'et', 'est', 'en', 'que', 'qui']
    words = all_text.lower().split()
    en_count = sum(1 for w in words if w in en_words)
    fr_count = sum(1 for w in words if w in fr_words)
    if en_count > 3:
        lang = "en"
    elif fr_count > 3:
        lang = "fr"

    # Heuristique d'auto-generation
    is_auto = (
        punct_ratio < 0.02 or  # Moins de 2% de ponctuation
        not has_upper or       # Pas de majuscules
        has_collapsed or       # Mots collés
        noise_ratio > 0.3      # Plus de 30% de lignes avec bruit
    )

    return is_auto, lang


def _check_temporal_coherence(synced: list, media_duration: float | None) -> tuple[bool, str]:
    """
    Vérifie la cohérence temporelle des timestamps.
    Retourne (is_coherent, reason).

    Critères:
    - Timestamps strictement croissants
    - Premier timestamp pas absurde (< 60s sauf intro longue)
    - Dernier timestamp ≤ durée du média
    - Densité raisonnable (ni 5 lignes pour 4 min, ni 400)
    """
    if not synced or len(synced) < 2:
        return True, ""

    # Vérifie croissance stricte
    timestamps = [ts for ts, _ in synced if ts is not None]
    if len(timestamps) != len(synced):
        return False, "certains timestamps manquent"

    for i in range(len(timestamps) - 1):
        if timestamps[i] >= timestamps[i + 1]:
            return False, f"timestamps non croissants: {timestamps[i]} >= {timestamps[i + 1]}"

    first_ts = timestamps[0]
    last_ts = timestamps[-1]

    # Premier timestamp pas absurde
    if first_ts > 60:
        return False, f"premier timestamp trop tard: {first_ts}s"

    # Dernier timestamp vs durée
    if media_duration and last_ts > media_duration + 5:
        return False, f"dernier timestamp > durée: {last_ts}s > {media_duration}s"

    # Densité raisonnable
    if media_duration:
        duration = last_ts - first_ts
        density = len(synced) / duration if duration > 0 else 0
        # Moins de 0.05 ligne/sec (1 ligne / 20s) ou plus de 2 lignes/sec
        if density < 0.05:
            return False, f"densité trop faible: {len(synced)} lignes en {duration:.0f}s"
        if density > 2.5:
            return False, f"densité trop élevée: {len(synced)} lignes en {duration:.0f}s"

    return True, ""


def score_lyrics_candidate(
    candidate: dict,
    artist: str,
    title: str,
    media_duration: float | None = None,
    video_id: str | None = None,
) -> tuple[float, dict]:
    """
    Score un candidat de lyrics selon plusieurs critères.

    Args:
        candidate: dict avec "synced", "plain", et optionnellement
                   "trackName", "artistName", "duration", "source"
        artist: artiste attendu
        title: titre attendu
        media_duration: durée du média en secondes (si connue)
        video_id: ID YouTube (si dispo)

    Returns:
        (score: float, details: dict)
        score: 0.0 à 100.0, plus élevé = meilleur
        details: dict avec les sous-scores et raison
    """
    details = {
        "sync_bonus": 0,
        "metadata_match": 0,
        "metadata_penalty": 0,
        "temporal_score": 0,
        "text_quality": 0,
        "source_bonus": 0,
        "total": 0,
        "reason": [],
    }

    if not candidate or not candidate.get("plain"):
        details["reason"].append("pas de texte")
        return 0.0, details

    total = 0.0

    # ── 1. SYNC : syncedLyrics > plain ─────────────────────────────────────
    synced = candidate.get("synced", [])
    has_sync = bool(synced) and len(synced) > 0 and synced[0][0] is not None

    if has_sync:
        details["sync_bonus"] = 30  # Gros bonus pour sync
        total += 30
        details["reason"].append(f"[V] sync ({len(synced)} lignes)")
    else:
        details["reason"].append("[X] plain only")

    # ── 2. MATCH MÉTADONNÉES ────────────────────────────────────────────────
    # lrclib renvoie trackName/artistName/duration
    cand_artist = candidate.get("artistName") or candidate.get("artist")
    cand_title = candidate.get("trackName") or candidate.get("title")
    cand_duration = candidate.get("duration")

    artist_match = 0.0
    title_match = 0.0

    if cand_artist:
        artist_match = _fuzzy_match(cand_artist, artist)
    if cand_title:
        title_match = _fuzzy_match(cand_title, title)

    # Score de match (0-15)
    metadata_score = (artist_match * 7 + title_match * 8)
    details["metadata_match"] = metadata_score
    total += metadata_score

    if artist_match > 0.8 and title_match > 0.8:
        details["reason"].append(f"[V] métadonnées match (artist:{artist_match:.0%}, title:{title_match:.0%})")
    elif artist_match > 0.5 or title_match > 0.5:
        details["reason"].append(f"~ match partiel (artist:{artist_match:.0%}, title:{title_match:.0%})")

    # Pénalité durée si écart > 7s
    if cand_duration and media_duration:
        duration_diff = abs(cand_duration - media_duration)
        if duration_diff > 7:
            penalty = min(20, int(duration_diff / 5))  # -4 points par 5s de diff
            details["metadata_penalty"] = -penalty
            total -= penalty
            details["reason"].append(f"[X] durée écart {duration_diff:.0f}s (pénalité -{penalty})")

    # ── 3. COHÉRENCE TEMPORELLE ────────────────────────────────────────────
    if has_sync:
        is_coherent, reason = _check_temporal_coherence(synced, media_duration)
        if is_coherent:
            details["temporal_score"] = 10
            total += 10
            details["reason"].append("[V] timestamps cohérents")
        else:
            details["temporal_score"] = 0
            details["reason"].append(f"[X] {reason}")

    # ── 4. QUALITÉ TEXTE ────────────────────────────────────────────────────
    text_quality_score = 0

    # Détecte auto-generation YouTube
    source = candidate.get("source", "")
    is_youtube = "youtube" in source.lower() or video_id and not candidate.get("artistName")

    if is_youtube and has_sync:
        is_auto, lang = _detect_caption_auto_generated(synced)
        if is_auto:
            text_quality_score = 0
            details["reason"].append("[X] captions auto-générés (pauvres)")
        else:
            text_quality_score = 15
            details["reason"].append("[V] captions uploadées (bonne qualité)")
    elif has_sync:
        text_quality_score = 10
        details["reason"].append("[V] sync LRC (bonne qualité)")

    details["text_quality"] = text_quality_score
    total += text_quality_score

    # ── 5. SOURCE BONUS ─────────────────────────────────────────────────────
    # lrclib a des métadonnées fiables
    if candidate.get("artistName") and candidate.get("trackName"):
        details["source_bonus"] = 5
        total += 5

    details["total"] = total
    return total, details


def _compare_candidates_cross(
    candidates: list[dict],
    artist: str,
    title: str,
) -> list[tuple[int, int, float]]:
    """
    Compare les candidats par similarité de texte.
    Retourne liste de (i, j, similarity) pour les paires avec similarité > 0.5.
    """
    from difflib import SequenceMatcher as _SM

    comparisons = []
    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            c1, c2 = candidates[i], candidates[j]
            p1, p2 = c1.get("plain", ""), c2.get("plain", "")
            if not p1 or not p2:
                continue

            # Similarité globale
            sim = _SM(None, p1, p2).ratio()

            # Similarité par lignes communes (si sync)
            s1, s2 = c1.get("synced", []), c2.get("synced", [])
            if s1 and s2 and s1[0][0] is not None and s2[0][0] is not None:
                # Prend les lignes aux timestamps similaires
                lines1 = [text for _, text in s1]
                lines2 = [text for _, text in s2]
                common_ratio = len(set(lines1) & set(lines2)) / max(len(set(lines1)), len(set(lines2))) if set(lines1) | set(lines2) else 0
                if common_ratio > 0.5:
                    comparisons.append((i, j, common_ratio))

            if sim > 0.5:
                comparisons.append((i, j, sim))

    return comparisons


def _fetch_lyrics(artist: str, title: str) -> dict | None:
    """Cherche lyrics - plusieurs stratégies, fallback APIs."""
    # Enregistre la clé de recherche pour détecter les changements
    global _current_search_key
    search_key = f"{artist.lower()}|{title.lower()}"
    _current_search_key = search_key

    # ── Cas particuliers : détection automatique ────────────────────────────────
    try:
        import lyrics_special_cases as _lsc
        case_analysis = _lsc.analyze_track(artist, title)

        # Skip instrumental/DJ mix
        if case_analysis.get("should_skip"):
            reason = case_analysis.get("skip_reason", "")
            print(f"[LYRICS] [SKIP]  Skip: {reason}")
            _set_cached(artist, title, None)  # Cache l'échec
            return None

        # Japonais : message informatif
        if case_analysis.get("is_japanese"):
            print(f"[LYRICS] [JP] Contenu japonais détecté - utilisation APIs standards")

        # Mashup auto-détecté : essayer de chercher les sources séparément
        if case_analysis.get("is_mashup"):
            sources = case_analysis.get("mashup_sources", [])
            if sources:
                print(f"[LYRICS] 🔀 Mashup détecté - {len(sources)} source(s) à chercher")
                # Pour l'instant, on normalise le titre pour chercher le morceau principal
                # TODO: implémenter la fusion de plusieurs sources de lyrics
    except ImportError:
        pass
    except Exception as e:
        print(f"[LYRICS] Erreur analyse cas particuliers: {e}")

    # ── Check mashup config (priorité pour les mashups manuels) ─────────────────
    try:
        import mashup_config
        mashup_result = mashup_config.lookup_mashup(artist, title)
        if mashup_result:
            synced, plain, offset = mashup_result
            if synced or plain:
                print(f"[LYRICS] [OK] mashup trouvé: {artist} - {title}")
                _set_cached(artist, title, {
                    "synced": synced or [],
                    "plain": plain,
                    "offset": offset,
                })
                return {
                    "synced": synced or [],
                    "plain": plain,
                    "offset": offset,
                }
    except ImportError:
        pass
    except Exception as e:
        print(f"[LYRICS] Erreur mashup config: {e}")

    # Check cache
    cached = _get_cached(artist, title)
    if cached is not None:
        return cached

    if cached is False:
        return None

    # Nettoie le titre - retire tout le junk à la fin
    import re as _re
    clean_title = title

    # PRIORITÉ: réparer les featuring mal formés (ex: "J ft. juicy" -> "ft. Juicy J")
    clean_title = _normalize_featuring(clean_title)

    # Retire [Official Video] [HD] (crochets)
    clean_title = _re.sub(r'\s*[\(\[][^\)\]]*[\)\]]\s*$', '', clean_title).strip()
    # Retire - Official - 1993, - Official Video, - HD etc (après un dash)
    clean_title = _re.sub(r'\s*[-–]\s*(Official|Video|HD|Remastered|Remaster|Explicit|Lyrics)\b.*$', '', clean_title, flags=_re.IGNORECASE).strip()
    # Retire l'année seule à la fin (ex: " - 1993")
    clean_title = _re.sub(r'\s*[-–]\s*\d{4}\s*$', '', clean_title).strip()
    # Retire les parenthèses contenant "Official", "Video", etc
    clean_title = _re.sub(r'\s*[\(\[][^()\]]*?(Official|Video|HD|Remaster|Version|Lyrics|Audio)[^)\]]*?[\)\]]', '', clean_title, flags=_re.IGNORECASE).strip()

    print(f"[LYRICS] recherche: {artist!r} / {clean_title!r}")

    # Stratégies de recherche (artist, title)
    searches = [
        (artist, clean_title),           # standard
        (artist, title),                 # original (au cas où)
    ]

    # Essaie aussi titre en minuscules pour certains APIs
    if clean_title != clean_title.lower():
        searches.append((artist, clean_title.lower()))

    for a, t in searches:
        print(f"[LYRICS]   -> essai: {a!r} / {t!r}")

        # Essai 1: Genius (plus fiable, bon pour rap/francais)
        try:
            data = _genius_fetch(a, t)
            if data:
                result = _result_to_lyrics(data)
                if result:
                    print(f"[LYRICS] OK Genius: {a!r} / {t!r}")
                    _set_cached(artist, title, result)
                    return result
        except Exception as e:
            print(f"[LYRICS]   Genius erreur: {e}")

        # Essai 2: lrclib.net (sync+plain) - timeout long pour synced lyrics
        try:
            data = _lrclib_get(a, t, timeout=15.0)  # 15s par requête
            if data:
                result = _result_to_lyrics(data)
                if result:
                    print(f"[LYRICS] OK lrclib: {a!r} / {t!r}")
                    _set_cached(artist, title, result)
                    return result
                else:
                    print(f"[LYRICS]   lrclib: data vide")
            else:
                print(f"[LYRICS]   lrclib: pas de réponse")
        except Exception as e:
            print(f"[LYRICS]   lrclib erreur: {e}")

        # Essai 3: lyrics.ovh (plain uniquement - dernier recours)
        try:
            data = _lyrics_ovh_get(a, t, timeout=2.0)  # 2s
            if data:
                result = _result_to_lyrics(data)
                if result:
                    print(f"[LYRICS] OK lyrics.ovh: {a!r} / {t!r}")
                    _set_cached(artist, title, result)
                    return result
        except Exception as e:
            print(f"[LYRICS]   lyrics.ovh erreur: {e}")

    # Cache l'échec
    _set_cached(artist, title, None)
    print(f"[LYRICS] [X] pas trouvé (essayé {len(searches)} variantes)")
    return None


def _current_idx(lines: list, pos: float) -> int:
    """Retourne l'index de la ligne active pour la position pos (secondes)."""
    if not lines:
        return 0
    idx = -1
    for i, (ts, _) in enumerate(lines):
        if ts is None:
            continue
        if ts <= pos:
            idx = i
        else:
            break
    return idx


def _has_sync(lyrics: dict | None) -> bool:
    """True si les paroles ont des timestamps (au moins la 1re ligne)."""
    return bool(lyrics and lyrics.get("synced") and lyrics["synced"][0][0] is not None)


def _load_offset(artist: str, title: str) -> tuple[float | None, bool]:
    """
    Retourne (offset, calibration_done) pour une chanson à partir du cache.

    Si la chanson a déjà un offset calibré (différent de la valeur par défaut),
    on l'applique immédiatement et on considère la calibration terminée.
    Sinon (None, False) -> l'auto-calibration démarrera.
    """
    setting = aligned_setting(artist, title)
    if setting:
        print(f"[LYRICS] [TARGET] karaoké aligné : décalage {setting[0]:+.2f}s")
        return setting[0], True
    cached = get_song_offset(artist, title)
    # 0.5 est la valeur par défaut posée à la création de l'entrée cache :
    # on ne la traite pas comme une vraie calibration.
    manual = _get_disk_cache().get(_cache_key(artist, title), {}).get("offset_source") == "manual"
    if cached is not None and (manual or abs(cached - 0.5) > 1e-6):
        # Validation : rejette les offsets absurdes (> 60s ou < -60s)
        if abs(cached) > 60:
            print(f"[LYRICS] [WARN] Offset absurde ignoré : {cached:+.2f}s (reset à 0)")
            set_song_offset(artist, title, 0.0)
            return None, False
        print(f"[LYRICS] [TARGET] offset chargé du cache : {cached:+.2f}s")
        return cached, True
    return None, False


def _load_speed(artist: str, title: str) -> float:
    """Vitesse mémorisée pour le morceau (1.0 = normale)."""
    setting = aligned_setting(artist, title)
    if setting:
        return setting[1]
    try:
        sp = float(_get_disk_cache().get(_cache_key(artist, title), {}).get("speed", 1.0))
        return sp if 0.5 < sp < 2.0 else 1.0
    except (TypeError, ValueError):
        return 1.0


def _create_estimated_sync(lines: list, bpm: float | None) -> list:
    """
    Crée des timestamps estimés pour des lyrics plain en utilisant le BPM.
    Estime ~4-5 beats par ligne de lyrics.
    """
    if not lines or bpm is None or bpm <= 0:
        return lines

    # Estime: ~4-5 beats par ligne en moyenne (dépend du tempo)
    beats_per_line = 4.5
    seconds_per_beat = 60.0 / bpm
    seconds_per_line = beats_per_line * seconds_per_beat

    synced_lines = []
    for i, (text) in enumerate(lines):
        timestamp = i * seconds_per_line
        synced_lines.append((timestamp, text))

    return synced_lines


def _apply_lyrics_refinement(lyrics: dict | None) -> dict | None:
    """Consume only the upgrade attached to this playback's initial result."""
    if lyrics is None:
        return None
    with _lock:
        pending = lyrics.get("_refinement", {})
        return pending.pop("result", None) or lyrics


def _load_lyrics_fast(artist: str, title: str, video_id: str | None) -> dict | None:
    """
    FAST MODE : Affiche des lyrics rapidement.
    1) Vérifie le cache d'abord
    2) Sinon, lrclib avec timeout court
    Retourne immédiatement un candidat utilisable ou None.
    """
    import re as _re

    # 1) Cache d'abord - instantané, et toujours la même version des paroles d'une écoute à l'autre
    cached = _cached_synced(artist, title)
    if cached:
        print(f"[LYRICS] FAST Cache hit: {len(cached['synced'])} lignes")
        return cached

    # 2) Sinon, lrclib avec timeout court
    clean_title = title
    clean_title = _normalize_featuring(clean_title)
    clean_title = _re.sub(r'\s*[\(\[][^\)\]]*[\)\]]\s*$', '', clean_title).strip()
    clean_title = _re.sub(r'\s*[-–]\s*(Official|Video|HD|Remastered|Remaster|Explicit|Lyrics)\b.*$', '', clean_title, flags=_re.IGNORECASE).strip()

    print(f"[LYRICS] FAST Cache miss - recherche lrclib (3s)")

    try:
        data = _lrclib_get(artist, clean_title, timeout=3.0)
        if data:
            result = _result_to_lyrics(data)
            if result and result.get("synced"):
                kind = "sync" if _has_sync(result) else "sans horodatage"
                print(f"[LYRICS] FAST lrclib trouvé: {len(result['synced'])} lignes {kind}")
                result["source"] = "lrclib_fast"
                return result
    except Exception as e:
        print(f"[LYRICS] FAST lrclib error: {e}")

    return None


def _load_lyrics_for(artist: str, title: str, video_id: str | None, fast_first: bool = False,
                     save: bool = True) -> dict | None:
    """
    Charge les paroles en utilisant un SYSTÈME DE SCORING DE QUALITÉ.

    Modes:
      - fast_first=False (défaut): Fetch complet avec scoring
      - fast_first=True: paroles déjà gardées si elles sont synchronisées (aucune recherche),
        sinon lrclib rapide d'abord, puis recherche complète en arrière-plan
      - save=False: ne touche pas au cache (l'appelant décide quelle version garder)

    Pour une chanson donnée:
      1) Fetch les candidats disponibles (lrclib + YouTube captions)
      2) Scorers chacun selon: SYNC, MATCH MÉTADONNÉES, COHÉRENCE TEMPORELLE,
         QUALITÉ TEXTE
      3) Garder le meilleur score
      4) Genius reste fallback plain-only

    Le scoring permet de choisir la meilleure source même quand elle n'est pas
    la plus prioritaire (ex: lrclib bien syncé vs captions auto pourries).
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    candidates = []
    media_duration = None  # Pourrait être enrichi via WinRT plus tard

    # Paroles choisies dans le menu : prioritaires, pas de recherche réseau.
    chosen = _get_chosen_lyrics(artist, title)
    if chosen:
        print(f"[LYRICS] [OK] paroles choisies manuellement ({chosen['source']})")
        return chosen

    # Fast mode : retourne immédiatement si lrclib trouve
    if fast_first:
        fast_result = _load_lyrics_fast(artist, title, video_id)
        if fast_result and fast_result.get("_cached"):
            # Déjà gardées et synchronisées : on réaffiche exactement ces paroles, sans nouvelle
            # recherche. Une autre version décalerait tout par rapport au réglage du morceau.
            # Pour en changer : menu des paroles.
            return fast_result
        if fast_result:
            # A late upgrade belongs only to this load, even after a song change.
            fast_result = dict(fast_result)
            pending = {}
            fast_result["_refinement"] = pending
            # Le cache garde toujours la version affichée.
            _set_cached(artist, title, fast_result)
            _flush_cache_if_dirty()
            # Continue en arrière-plan pour trouver un meilleur candidat
            def _background_refine():
                try:
                    full_result = _load_lyrics_for(artist, title, video_id, fast_first=False, save=False)
                    if full_result:
                        # Comparer les scores
                        fast_score, _ = score_lyrics_candidate(fast_result, artist, title, media_duration, video_id)
                        full_score, _ = score_lyrics_candidate(full_result, artist, title, media_duration, video_id)
                        if full_score > fast_score * 1.2:  # 20% mieux
                            if _has_sync(fast_result) and _offset_source(artist, title) in ("manual", "auto"):
                                return  # décalage réglé entre-temps sur les paroles affichées : on n'y touche plus
                            print(f"[LYRICS] [REFRESH] Upgrade: {fast_result['source']} -> {full_result['source']} (score {fast_score:.0f} -> {full_score:.0f})")
                            # Met à jour le cache
                            _set_cached(artist, title, full_result, force=True)
                            _flush_cache_if_dirty()
                            with _lock:
                                pending["result"] = full_result
                except Exception as e:
                    print(f"[LYRICS] Background refine error: {e}")

            # Lance en arrière-plan sans bloquer
            import threading
            threading.Thread(target=_background_refine, daemon=True, name="lyrics_refine").start()

            return fast_result

    # ── Cas particuliers : détection automatique ────────────────────────────────
    try:
        import lyrics_special_cases as _lsc
        case_analysis = _lsc.analyze_track(artist, title)

        # Skip instrumental/DJ mix
        if case_analysis.get("should_skip"):
            reason = case_analysis.get("skip_reason", "")
            print(f"[LYRICS] [SKIP]  Skip: {reason}")
            return None

        # Japonais : message informatif
        if case_analysis.get("is_japanese"):
            print(f"[LYRICS] [JP] Contenu japonais détecté - utilisation APIs standards")
    except ImportError:
        pass
    except Exception as e:
        print(f"[LYRICS] Erreur analyse cas particuliers: {e}")

    # Nettoie le titre pour les recherches
    import re as _re
    clean_title = title
    clean_title = _normalize_featuring(clean_title)
    clean_title = _re.sub(r'\s*[\(\[][^\)\]]*[\)\]]\s*$', '', clean_title).strip()
    clean_title = _re.sub(r'\s*[-–]\s*(Official|Video|HD|Remastered|Remaster|Explicit|Lyrics)\b.*$', '', clean_title, flags=_re.IGNORECASE).strip()
    clean_title = _re.sub(r'\s*[-–]\s*\d{4}\s*$', '', clean_title).strip()
    clean_title = _re.sub(r'\s*[\(\[][^()\]]*?(Official|Video|HD|Remaster|Version|Lyrics|Audio)[^)\]]*?[\)\]]', '', clean_title, flags=_re.IGNORECASE).strip()

    # Normaliser les titres alternatifs (slowed + reverb, extended, etc.)
    try:
        import lyrics_special_cases as _lsc
        clean_title = _lsc.normalize_alternative_title(clean_title)
    except ImportError:
        pass

    print(f"[LYRICS] [SEARCH] Recherche multi-sources: {artist!r} / {clean_title!r}")

    # ── Fetch parallèle des candidats ───────────────────────────────────────────
    def _fetch_lrclib_candidate():
        try:
            data = _lrclib_get(artist, clean_title, timeout=15.0)
            if data:
                result = _result_to_lyrics(data)
                if result:
                    # Ajoute les métadonnées pour le scoring
                    result["artistName"] = data.get("artistName")
                    result["trackName"] = data.get("trackName")
                    result["duration"] = data.get("duration")
                    result["source"] = "lrclib"
                    return result
        except Exception as e:
            print(f"[LYRICS]   lrclib erreur: {e}")
        return None

    def _fetch_youtube_candidate():
        if video_id and not _quota_is_blocked():
            try:
                yt_lyrics = _fetch_youtube_captions(video_id)
                if yt_lyrics:
                    yt_lyrics["source"] = f"youtube_captions({video_id[:8]})"
                    return yt_lyrics
            except Exception as e:
                print(f"[LYRICS]   YouTube captions erreur: {e}")
        return None

    # Lance les fetchs en parallèle
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="lyrics_fetch") as executor:
        futures = {
            executor.submit(_fetch_lrclib_candidate): "lrclib",
            executor.submit(_fetch_youtube_candidate): "youtube",
        }

        try:
            for future in as_completed(futures, timeout=20):
                source_name = futures[future]
                try:
                    result = future.result()
                    if result:
                        candidates.append(result)
                        kind = "sync" if _has_sync(result) else "sans horodatage"
                        print(f"[LYRICS]   [V] {source_name}: {len(result.get('synced', []))} lignes {kind}")
                except Exception as e:
                    print(f"[LYRICS]   [X] {source_name} exception: {e}")
        except TimeoutError:
            # Timeout: on attend encore un peu pour les futures qui sont sur le point de finir
            pending = sum(1 for f in futures if not f.done())
            if pending:
                print(f"[LYRICS]   [TIME] Timeout après 20s, {pending} source(s) encore en cours - attente supplémentaire...")

            # Attend jusqu'à 5s de plus pour récupérer les résultats qui arrivent
            from concurrent.futures import wait
            finished, not_finished = wait(futures, timeout=5)

            for future in finished:
                source_name = futures[future]
                try:
                    result = future.result()
                    if result:
                        candidates.append(result)
                        kind = "sync" if _has_sync(result) else "sans horodatage"
                        print(f"[LYRICS]   [V] {source_name}: {len(result.get('synced', []))} lignes {kind} (après timeout)")
                except Exception as e:
                    print(f"[LYRICS]   [X] {source_name} exception (après timeout): {e}")
        except Exception as e:
            print(f"[LYRICS]   [WARN] Erreur inattendue pendant le fetch: {e}")

    # ── Scoring des candidats ───────────────────────────────────────────────────
    if not candidates:
        print(f"[LYRICS] [X] Aucun candidat trouvé")
        # Fallback Genius (plain-only)
        print(f"[LYRICS]   -> Fallback Genius (plain-only)...")
        try:
            data = _genius_fetch(artist, clean_title)
            if data:
                result = _result_to_lyrics(data)
                if result:
                    print(f"[LYRICS] OK Genius (fallback): {artist!r} / {clean_title!r}")
                    result["source"] = "genius_fallback"
                    if save:
                        _set_cached(artist, title, result)
                    return result
        except Exception as e:
            print(f"[LYRICS]   Genius erreur: {e}")
        # Source indépendante de LRCLIB, également disponible sans clé API.
        print("[LYRICS]   -> Fallback lyrics.ovh (plain-only)...")
        for variant in _clean_title(clean_title):
            data = _lyrics_ovh_get(artist, variant, timeout=3.0)
            if data:
                result = _result_to_lyrics(data)
                if result:
                    result["source"] = "lyrics_ovh_fallback"
                    if save:
                        _set_cached(artist, title, result)
                    return result
        return None

    # Score chaque candidat
    scored_candidates = []
    for i, cand in enumerate(candidates):
        score, details = score_lyrics_candidate(
            cand, artist, title, media_duration, video_id
        )
        scored_candidates.append((score, details, cand))
        source = cand.get("source", f"candidate_{i}")
        reasons = "; ".join(details["reason"])
        print(f"[LYRICS]   [STATS] {source}: score={score:.0f} [{reasons}]")

    # Cross-validation si plusieurs candidats sync
    if len(scored_candidates) >= 2:
        synced_candidates = [c for _, _, c in scored_candidates if c.get("synced") and c["synced"][0][0] is not None]
        if len(synced_candidates) >= 2:
            comparisons = _compare_candidates_cross(synced_candidates, artist, title)
            if comparisons:
                print(f"[LYRICS]   [LINK] Cross-validation: {len(comparisons)} paires similaires")

    # Choix du meilleur
    best_score, best_details, best_candidate = max(scored_candidates, key=lambda x: x[0])
    best_source = best_candidate.get("source", "unknown")

    print(f"[LYRICS] [OK] Meilleur candidat: {best_source} (score={best_score:.0f})")

    # Sauvegarde dans le cache avec métadonnées
    if save:
        existing = _get_disk_cache().get(_cache_key(artist, title), {})
        _set_cached_lyrics(
            artist, title,
            best_candidate.get("synced", []),
            best_candidate.get("plain", ""),
            existing.get("offset", 0.5),
            source=best_candidate.get("source"),
        )
        _flush_cache_if_dirty()

    return best_candidate


# ── Choix manuel des paroles (menu de l'UI Phosphor) ────────────────────────────
# Le menu liste toutes les versions trouvées (LRCLIB, sous-titres YouTube,
# Genius, lyrics.ovh). La version choisie est gardée dans le cache avec
# "chosen": True et passe avant toute recherche automatique pour ce morceau.

_candidate_sets: dict = {}   # token -> {"target": (artist, title), "items": {id: lyrics}}
_pending_choice = None       # {"key": cache_key, "lyrics": dict} à appliquer par _run


def _source_label(source) -> str:
    """Nom lisible d'une source de paroles."""
    s = str(source or "")
    if not s:
        return "auto"
    if s.startswith("choix:"):
        return "Choisies · " + s[6:]
    if s == "cache":
        return "Cache"
    if s.startswith("youtube_captions"):
        return "Sous-titres YouTube"
    if s.startswith("lrclib"):
        return "LRCLIB"
    if s.startswith("genius"):
        return "Genius"
    if s.startswith("lyrics_ovh"):
        return "lyrics.ovh"
    return s


def _search_title(title: str) -> str:
    """Même nettoyage de titre que _load_lyrics_for."""
    import re as _re
    t = _normalize_featuring(title)
    t = _re.sub(r'\s*[\(\[][^\)\]]*[\)\]]\s*$', '', t).strip()
    t = _re.sub(r'\s*[-–]\s*(Official|Video|HD|Remastered|Remaster|Explicit|Lyrics)\b.*$', '', t, flags=_re.IGNORECASE).strip()
    t = _re.sub(r'\s*[-–]\s*\d{4}\s*$', '', t).strip()
    t = _re.sub(r'\s*[\(\[][^()\]]*?(Official|Video|HD|Remaster|Version|Lyrics|Audio)[^)\]]*?[\)\]]', '', t, flags=_re.IGNORECASE).strip()
    try:
        import lyrics_special_cases as _lsc
        t = _lsc.normalize_alternative_title(t)
    except Exception:
        pass
    return t or title


def _get_chosen_lyrics(artist: str, title: str) -> dict | None:
    """Paroles choisies dans le menu pour ce morceau, ou None."""
    entry = _get_disk_cache().get(_cache_key(artist, title)) or {}
    if not entry.get("chosen") or not entry.get("synced"):
        return None
    lines = [tuple(l) if isinstance(l, (list, tuple)) else (None, str(l)) for l in entry["synced"]]
    return {"synced": lines, "plain": entry.get("plain", ""),
            "source": "choix:" + str(entry.get("chosen_source") or "manuel"), "chosen": True}


def _apply_pending_choice(lyrics, artist: str, title: str):
    """Remplace les paroles en cours si un choix vient d'être fait pour ce morceau."""
    global _pending_choice
    with _lock:
        pending = _pending_choice
        if pending is None:
            return lyrics
        _pending_choice = None
    if pending["key"] == _cache_key(artist, title):
        print(f"[LYRICS] [OK] nouvelles paroles appliquées ({pending['lyrics'].get('source')})")
        return pending["lyrics"]
    return lyrics


def _catalog_key(text: str) -> str:
    import unicodedata
    folded = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in folded if c.isalnum())


def _catalog_artists(artist: str) -> list[str]:
    cleaned = _clean_artist(artist)
    # Une virgule peut appartenir au nom (« Tyler, The Creator »).
    primary = re.split(r"\s+(?:feat\.?|ft\.?|featuring|x|&)\s+|;\s*|,\s+(?!the\s)",
                       cleaned, maxsplit=1, flags=re.I)[0]
    return list(dict.fromkeys(a for a in (artist, cleaned, primary) if a))


def _lrclib_all(artist: str, title: str, timeout: float = 4.0) -> list:
    """Toutes les versions LRCLIB plausibles (get + search), sans doublon."""
    import urllib.request, urllib.parse, urllib.error, json as _json
    headers = {"User-Agent": "BoxScreen (https://github.com/) lyrics-sync"}
    found, seen = [], set()
    artists = _catalog_artists(artist)
    artist_keys = {_catalog_key(a) for a in artists} - {""}
    titles = list(dict.fromkeys(t for t in (title, _search_title(title), *_clean_title(title)) if t))
    title_keys = {_catalog_key(t) for t in titles} - {""}
    deadline = time.monotonic() + 21

    def add(entry):
        if not isinstance(entry, dict):
            return
        if not (entry.get("syncedLyrics") or entry.get("plainLyrics")):
            return
        credits = _catalog_artists(entry.get("artistName") or "")
        if not artist_keys.intersection(_catalog_key(a) for a in credits):
            return
        track = entry.get("trackName") or ""
        if (_catalog_key(track) not in title_keys
                and _fuzzy_match(title, track) < 0.88):
            return
        ident = entry.get("id") or (entry.get("artistName"), entry.get("trackName"), entry.get("duration"))
        if ident in seen:
            return
        seen.add(ident)
        found.append(entry)

    def get_json(url):
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=min(timeout, max(0.1, deadline - time.monotonic()))) as r:
            return _json.loads(r.read().decode())

    try:
        params = urllib.parse.urlencode({"artist_name": artist, "track_name": title})
        add(get_json(f"https://lrclib.net/api/get?{params}"))
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print(f"[LYRICS]   menu lrclib /get: HTTP {e.code}")
    except Exception as e:
        print(f"[LYRICS]   menu lrclib /get: {e}")

    queries = [{"artist_name": artist, "track_name": title}]
    for variant in titles:
        for credit in reversed(artists):
            query = {"artist_name": credit, "track_name": variant}
            if query not in queries:
                queries.append(query)
    queries.append({"q": f"{artists[-1]} {titles[-1]}"})
    queries.append({"track_name": titles[-1]})
    for q in queries:
        if time.monotonic() >= deadline:
            break
        try:
            results = get_json("https://lrclib.net/api/search?" + urllib.parse.urlencode(q))
        except Exception as e:
            print(f"[LYRICS]   menu lrclib /search: {e}")
            continue
        if not isinstance(results, list):
            continue
        for x in results:
            add(x)
    return sorted(found, key=lambda x: (
        _catalog_key(x["trackName"]) == _catalog_key(title),
        bool(x.get("syncedLyrics")),
        _catalog_key(x["artistName"]) == _catalog_key(artist),
    ), reverse=True)


def _lyrics_signature(lines) -> tuple:
    texts = [str(l[1]).strip().lower() for l in (lines or [])
             if isinstance(l, (list, tuple)) and len(l) >= 2 and l[1] and str(l[1]).strip()]
    return (len(texts), tuple(texts[:6]))


def list_lyrics_candidates(artist: str | None = None, title: str | None = None) -> dict:
    """Cherche toutes les versions de paroles disponibles pour le menu de choix.

    Le choix s'applique toujours au morceau en cours de lecture. artist/title
    permettent de chercher sous un autre nom (titre mal reconnu par le lecteur).
    """
    import uuid
    from concurrent.futures import ThreadPoolExecutor, wait

    state = get_state() or {}
    target_artist = state.get("artist") or ""
    target_title = state.get("title") or ""
    artist = (artist or "").strip() or target_artist
    title = (title or "").strip() or target_title
    if not artist or not title:
        return {"ok": False, "error": "Aucun morceau en cours"}
    if not target_artist or not target_title:
        target_artist, target_title = artist, title

    video_id = None
    if _youtube_video_id and _youtube_title:
        yt, tt = _youtube_title.lower(), target_title.lower()
        if yt in tt or tt in yt:
            video_id = _youtube_video_id

    clean = _search_title(title)
    print(f"[LYRICS] [MENU] recherche de toutes les versions: {artist!r} / {clean!r}")

    def from_lrclib():
        out = []
        for data in _lrclib_all(artist, title):
            res = _result_to_lyrics(data)
            if res:
                res.update(artistName=data.get("artistName"), trackName=data.get("trackName"),
                           albumName=data.get("albumName"), duration=data.get("duration"),
                           source="lrclib", _kind="sync" if data.get("syncedLyrics") else "texte")
                out.append(res)
        return out

    def from_youtube():
        if not video_id or _quota_is_blocked():
            return []
        res = _fetch_youtube_captions(video_id)
        if res:
            res["source"] = f"youtube_captions({video_id[:8]})"
            res["_kind"] = "sync"
            return [res]
        return []

    def from_genius():
        data = _genius_fetch(artist, clean)
        res = _result_to_lyrics(data) if data else None
        if res:
            res.update(source="genius", _kind="texte")
            return [res]
        return []

    def from_ovh():
        for variant in _clean_title(clean)[:2]:
            data = _lyrics_ovh_get(artist, variant, timeout=4.0)
            res = _result_to_lyrics(data) if data else None
            if res:
                res.update(source="lyrics_ovh", _kind="texte")
                return [res]
        return []

    found = []
    pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="lyrics_menu")
    futures = [pool.submit(f) for f in (from_lrclib, from_youtube, from_genius, from_ovh)]
    done, _ = wait(futures, timeout=25)
    pool.shutdown(wait=False)
    for f in done:
        try:
            found.extend(f.result() or [])
        except Exception as e:
            print(f"[LYRICS]   menu source en erreur: {e}")

    media_duration = get_duration() or None
    current_sig = _lyrics_signature(state.get("lines"))
    token = uuid.uuid4().hex[:12]
    items, rows, seen_sig = {}, [], set()
    for i, cand in enumerate(found):
        sig = _lyrics_signature(cand.get("synced"))
        identity = (cand.get("source"), cand.get("_kind"), cand.get("artistName"), cand.get("trackName"),
                    cand.get("albumName"), cand.get("duration"), tuple(map(tuple, cand.get("synced") or [])))
        if not sig[0] or identity in seen_sig:
            continue
        seen_sig.add(identity)
        try:
            score, _ = score_lyrics_candidate(cand, artist, title, media_duration, video_id)
        except Exception:
            score = 0.0
        cid = f"c{i}"
        items[cid] = cand
        rows.append({
            "id": cid,
            "source": _source_label(cand.get("source")),
            "kind": cand.get("_kind", "texte"),
            "artist": cand.get("artistName") or "",
            "track": cand.get("trackName") or "",
            "album": cand.get("albumName") or "",
            "duration": cand.get("duration"),
            "lines": sig[0],
            "preview": [str(l[1]).strip() for l in cand["synced"] if l[1] and str(l[1]).strip()][:4],
            "score": round(score),
            "current": sig == current_sig,
        })
    rows.sort(key=lambda r: (
        bool(r["track"]) and _catalog_key(r["track"]) == _catalog_key(title),
        r["kind"] == "sync", r["score"], r["current"],
    ), reverse=True)
    for i, row in enumerate(rows):
        row["best"] = i == 0

    with _lock:
        _candidate_sets[token] = {"target": (target_artist, target_title), "items": items}
        while len(_candidate_sets) > 5:
            _candidate_sets.pop(next(iter(_candidate_sets)))

    entry = _get_disk_cache().get(_cache_key(target_artist, target_title)) or {}
    print(f"[LYRICS] [MENU] {len(rows)} version(s) trouvée(s)")
    return {"ok": True, "token": token, "artist": target_artist, "title": target_title,
            "searched": {"artist": artist, "title": title}, "media_duration": media_duration,
            "chosen": bool(entry.get("chosen")), "candidates": rows}


def choose_lyrics(token: str, cand_id: str) -> dict:
    """Applique une version du menu au morceau en cours et la garde pour la suite."""
    global _pending_choice
    with _lock:
        cset = _candidate_sets.get(token)
    if not cset or cand_id not in cset["items"]:
        return {"ok": False, "error": "Liste expirée, relance la recherche"}
    cand = cset["items"][cand_id]
    artist, title = cset["target"]
    label = _source_label(cand.get("source"))
    if cand.get("trackName"):
        label += f" · {cand.get('artistName') or ''} - {cand['trackName']}".rstrip()
    synced = [tuple(l) for l in cand.get("synced") or []]
    lyrics = {"synced": synced, "plain": cand.get("plain", ""), "source": "choix:" + label, "chosen": True}

    key = _cache_key(artist, title)
    with _cache_lock:
        entry = _get_disk_cache().setdefault(key, {"artist": artist, "title": title, "offset": 0.5})
        entry.update(synced=synced, plain=lyrics["plain"], chosen=True,
                     chosen_source=label, chosen_at=time.time())
        _mark_cache_dirty()
        _flush_cache_if_dirty(force=True)
    with _lock:
        _pending_choice = {"key": key, "lyrics": lyrics}
    print(f"[LYRICS] [MENU] choix enregistré: {artist} - {title} -> {label}")
    return {"ok": True, "source": _source_label(lyrics["source"])}


def reset_lyrics_choice() -> dict:
    """Oublie le choix manuel du morceau en cours et relance la recherche automatique."""
    global _pending_choice
    state = get_state() or {}
    artist, title = state.get("artist") or "", state.get("title") or ""
    if not artist or not title:
        return {"ok": False, "error": "Aucun morceau en cours"}
    key = _cache_key(artist, title)
    with _cache_lock:
        entry = _get_disk_cache().get(key)
        if entry:
            for k in ("chosen", "chosen_source", "chosen_at"):
                entry.pop(k, None)
            _mark_cache_dirty()
            _flush_cache_if_dirty(force=True)
    video_id = _youtube_video_id if (_youtube_title and _youtube_title.lower() in title.lower()) else None
    lyrics = _load_lyrics_for(artist, title, video_id, fast_first=False, save=False)
    if not lyrics:
        return {"ok": False, "error": "Aucune parole trouvée automatiquement"}
    _set_cached(artist, title, lyrics, force=True)      # demande explicite : remplace les paroles gardées
    _flush_cache_if_dirty(force=True)
    with _lock:
        _pending_choice = {"key": key, "lyrics": lyrics}
    return {"ok": True, "source": _source_label(lyrics.get("source"))}


# ── Thread principal ──────────────────────────────────────────────────────────

def _same_playback_track(artist, title, other_artist, other_title):
    """YouTube sépare l'artiste du titre, Windows peut les mettre dans le même champ."""
    first, second = _normalize_for_match(title), _normalize_for_match(other_title)
    if not first or not second:
        return False
    first_artist = _normalize_for_match(_remove_topic_noise(artist))
    second_artist = _normalize_for_match(_remove_topic_noise(other_artist))
    if first == second:
        return (not first_artist or not second_artist or first_artist == second_artist
                # YouTube Music : l'extension dit « LinLin », Windows « LinLin et Theodora »
                or _artiste_principal(artist) == _artiste_principal(other_artist) != "")
    return first == f"{second_artist} - {second}" or second == f"{first_artist} - {first}"


def _is_tuned(entry) -> bool:
    """True si le morceau a un réglage à lui : décalage (manuel ou auto) ou paroles choisies."""
    return bool(entry) and (entry.get("offset_source") in ("manual", "auto")
                            or bool(entry.get("chosen") and entry.get("synced")))


def _adopt_song_settings(src: tuple, dst: tuple) -> bool:
    """Un même morceau vu sous deux noms (lecteur Windows et extension YouTube).

    Si le nom d'arrivée n'a encore aucun réglage, il reprend les paroles et le décalage
    du nom de départ. Sinon rien ne bouge. Renvoie True si quelque chose a été repris.
    """
    import copy
    cache = _get_disk_cache()
    src_key, dst_key = _cache_key(*src), _cache_key(*dst)
    old = cache.get(src_key)
    if src_key == dst_key or not _is_tuned(old) or not _timed(old.get("synced")):
        return False
    if _is_tuned(cache.get(dst_key)):
        return False
    with _cache_lock:
        cache[dst_key] = {**copy.deepcopy(old), "artist": dst[0], "title": dst[1]}
        _mark_cache_dirty()
    _flush_cache_if_dirty()
    print(f"[LYRICS] réglages repris de « {src[0]} - {src[1]} » pour « {dst[0]} - {dst[1]} »")
    return True


# ── YouTube Music ─────────────────────────────────────────────────────────────
# Le même morceau y a un autre nom (« D GA (feat. Theodora) » / « D GA (ft. Theodora) ») et souvent un autre
# son : la version audio, sans l'intro du clip. Les paroles se partagent, les réglages de temps non.

_REGLAGES_TEMPS = ("offset", "offset_source", "offset_at", "auto_offset_raw", "auto_score", "speed", "speed_ok",
                   "karaoke_aligned", "align_failure")
_MEME_SON_S = 1.5          # deux durées plus proches que ça : le même enregistrement


def _artiste_principal(artist: str) -> str:
    first = re.split(r"\s+(?:feat\.?|ft\.?|featuring|x|&|et|and)\s+|;\s*|,\s+(?!the\s)",
                     _remove_topic_noise(artist or ""), maxsplit=1, flags=re.IGNORECASE)[0]
    return _catalog_key(first)


def _meme_morceau(artist: str, title: str) -> tuple:
    """Ce qui reste d'un morceau sans les invités ni les mentions : (artiste, titre, version)."""
    who, t = _artiste_principal(artist), title or ""
    if " - " in t and _artiste_principal(t.split(" - ", 1)[0]) == who:
        t = t.split(" - ", 1)[1]
    return who, _catalog_key(_normalize_for_match(t)), _detect_version_suffix(t)


def _duree_connue(entry: dict, artist: str, title: str, sauf=None) -> float:
    """Durée de la version sur laquelle ce morceau a été réglé, 0 si on ne sait pas."""
    try:
        known = entry.get("duree") or (entry.get("karaoke_aligned") or {}).get("duration")
        if known:
            return float(known)
        import wrapped
        want = _meme_morceau(artist, title)
        for play in reversed(wrapped.load_history()):
            if (play.get("vid") and play["vid"] != sauf and play.get("duration")
                    and _meme_morceau(play.get("artist"), play.get("title")) == want):
                return float(play["duration"])
    except Exception as e:
        print(f"[LYRICS] durée d'avant inconnue : {type(e).__name__}")
    return 0.0


def _choisir_version(artist: str, title: str, music: bool, duration=None, video_id=None) -> bool:
    """Le clip et la version de YouTube Music ont chacun leurs réglages de temps, dans la même entrée.

    « regle_sur » dit à qui sont ceux en place ; les autres attendent dans « versions ». Même durée : même son,
    les réglages servent aux deux. Renvoie True si les réglages en place ont changé.
    """
    cache, key = _get_disk_cache(), _cache_key(artist, title)
    want = "music" if music else "youtube"
    duration = float(duration or 0)
    with _cache_lock:
        entry = cache.get(key)
        if entry is None:
            if not music:
                return False
            entry = cache[key] = {"artist": artist, "title": title, "regle_sur": want}
        here = entry.get("regle_sur", "youtube")
        if here == want:
            if duration and entry.get("duree") != duration:
                entry["duree"] = duration
                _mark_cache_dirty()
            return False
        before = _duree_connue(entry, artist, title, sauf=video_id)
        if before and duration and abs(before - duration) <= _MEME_SON_S:
            return False
        versions = entry.setdefault("versions", {})
        kept = {k: entry.pop(k) for k in _REGLAGES_TEMPS if k in entry}
        if before:
            kept["duree"] = before
        versions[here] = kept
        entry.pop("duree", None)
        entry.update(versions.pop(want, {}))
        if duration:
            entry["duree"] = duration
        entry["regle_sur"] = want
        _mark_cache_dirty()
    _flush_cache_if_dirty()
    print(f"[LYRICS] réglages de la version {'YouTube Music' if music else 'YouTube'} : {artist} - {title}")
    return True


def _reprendre_jumeau(artist: str, title: str, duration=None) -> bool:
    """Pas encore de paroles sous ce nom : on reprend celles du même morceau gardé sous un autre nom
    (choisies dans le menu d'abord). Le décalage ne suit que si c'est le même son."""
    import copy
    cache, key = _get_disk_cache(), _cache_key(artist, title)
    if _timed((cache.get(key) or {}).get("synced")):
        return False
    want = _meme_morceau(artist, title)
    if not want[0] or not want[1]:
        return False
    twins = [e for k, e in list(cache.items()) if k != key and isinstance(e, dict) and _timed(e.get("synced"))
             and _meme_morceau(e.get("artist"), e.get("title")) == want]
    if not twins:
        return False
    best = max(twins, key=lambda e: (bool(e.get("chosen")), e.get("offset_source") in ("manual", "auto"),
                                     e.get("last_played") or 0))
    fields = ["synced", "plain", "source", "chosen", "chosen_source", "chosen_at"]
    duration = float(duration or 0)
    before = _duree_connue(best, best.get("artist"), best.get("title")) if duration else 0
    if before and abs(before - duration) <= _MEME_SON_S:
        fields += _REGLAGES_TEMPS
    with _cache_lock:
        entry = cache.setdefault(key, {"artist": artist, "title": title})
        entry.update({k: copy.deepcopy(best[k]) for k in fields if k in best})
        _mark_cache_dirty()
    _flush_cache_if_dirty()
    print(f"[LYRICS] paroles reprises de « {best.get('artist')} - {best.get('title')} » pour « {artist} - {title} »")
    return True


def _windows_track() -> tuple | None:
    """(artiste, titre, position) du morceau tel que le lecteur Windows le donne, ou None."""
    r = _winrt_fetch()
    if not r or not r[1]:
        return None
    a, t = r[0], r[1]
    if " - " in t and not a:
        a, t = [x.strip() for x in t.split(" - ", 1)]
    return _clean_artist(a), t, r[2]


def _windows_name() -> tuple | None:
    """(artiste, titre) du morceau tel que le lecteur Windows le nomme, ou None."""
    track = _windows_track()
    return track[:2] if track else None


def _name_overlap(a: tuple, b: tuple) -> float:
    """Part de mots communs entre deux noms de morceau (artiste, titre), de 0 à 1."""
    import re as _re
    words = lambda parts: set(_re.findall(r"\w+", " ".join(str(x or "") for x in parts).lower()))
    x, y = words(a), words(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def _run():
    global _state, _running, _beat_counter, _last_beat_ts, _last_beat_seq, _song_start_beats, _last_sync_pos
    global _youtube_pos, _youtube_pos_t, _youtube_artist, _youtube_title, _youtube_video_id
    global _calibration_active, _calibration_samples, _calibrated_offset, _calibration_done, _calibrated_speed
    global _first_listen_mode, _next_sample_pos, _sample_interval
    global _kf_state, _kf_covariance, _kf_process_noise, _kf_measurement_noise, _calibration_stats
    global _current_search_key, _youtube_captions_tried
    global _youtube_last_video_id, _youtube_video_ids_seen

    last_key       = None
    lyrics         = None
    artist         = ""
    title          = ""
    fail_count     = 0
    FETCH_INTERVAL = 2.0
    SMTC_CLOCK_GRACE = 2 * FETCH_INTERVAL
    FAIL_CLEAR     = 15  # 15 échecs = 30 secondes avant de désactiver (était 5)
    last_fetch_t   = -FETCH_INTERVAL
    last_yt_key    = None
    last_yt_version = None   # dernière vidéo passée par _choisir_version

    # ── Position tracking ─────────────────────────────────────────────────
    smtc_pos        = None    # dernière position SMTC reçue (secondes)
    smtc_pos_t      = None    # monotonic au moment où smtc_pos a été lu
    song_start_t    = None    # monotonic quand la chanson a été détectée
    last_youtube_position = None
    last_youtube_t  = None    # monotonic de last_youtube_position
    yt_windows      = None    # (artiste, titre, position) que Windows donnait pendant que l'extension parlait
    yt_quiet_same   = False   # extension muette, mais Windows confirme que c'est toujours le même morceau

    def _raw_pos(playing: bool) -> float | None:
        global _beat_counter, _last_sync_pos, _youtube_pos, _youtube_pos_t
        """
        Estime la position de lecture brute avec beat-sync.
        Priorité : extension YouTube, lecteur Windows, dernière position YouTube, timer local.
        """
        # ── YouTube extension (priorité absolue) ───────────────────────────────────
        if yt_key:
            elapsed = time.monotonic() - yt_pos_t if playing else 0.0
            yt_current = yt_pos + elapsed
            # Utiliser YouTube comme référence pour resync les beats
            if _beat_counter >= 4:
                try:
                    import bpm_source as _bs
                    bpm = _bs.get_bpm()
                    if bpm and bpm > 0:
                        # Resync beat_counter sur YouTube position
                        expected_beats = int(yt_current * bpm / 60)
                        if abs(expected_beats - _beat_counter) > 2:  # désync de +2 beats
                            _beat_counter = expected_beats
                            _last_sync_pos = yt_current
                except Exception:
                    pass
            return yt_current

        # Follow the player's absolute clock; detected beats cannot locate a song.
        if smtc_pos is not None and smtc_pos_t is not None:
            elapsed = min(SMTC_CLOCK_GRACE, time.monotonic() - smtc_pos_t)
            return smtc_pos + elapsed if playing else smtc_pos

        if last_youtube_position is not None:
            return last_youtube_position

        # ── Fallback timer local ──────────────────────────────────────────────
        if song_start_t is not None:
            # Timer local depuis que la chanson a été détectée
            return time.monotonic() - song_start_t

        return None

    def _effective_pos(raw: float | None) -> float | None:
        """
        Position effective = position brute corrigée par l'offset calibré.

        sample = raw_pos - lyric_ts  (positif = lecture en avance sur la parole)
        donc la position synchronisée sur les paroles = raw_pos - offset.
        L'offset vient de l'auto-calibration ou du cache de la chanson.
        """
        if raw is None:
            return None
        offset = _calibrated_offset or 0.0
        speed = _calibrated_speed or 1.0
        # Version accélérée ou ralentie : position brute = vitesse x heure des paroles + décalage
        return (raw - offset) / speed

    while _running:
        try:
            now = time.monotonic()
            with _lock:
                yt_artist, yt_title, yt_id = _youtube_artist, _youtube_title, _youtube_video_id
                yt_pos, yt_pos_t = _youtube_pos, _youtube_pos_t
                yt_music, yt_duration = _youtube_music, _youtube_duration
            yt_key = None
            if yt_artist and yt_title and yt_pos is not None and yt_pos_t is not None and now - yt_pos_t < 3:
                yt_key = f"yt:{yt_id or '?'}|{yt_artist.lower()}|{yt_title.lower()}"
    
            if (yt_key and yt_key != last_yt_key) or now - last_fetch_t >= FETCH_INTERVAL:
                last_fetch_t = now
                last_yt_key = yt_key
    
                # ── YouTube extension (priorité absolue) ────────────────────────────────
                if yt_key:
                    global _youtube_captions_tried  # Déclarer global ici pour toute la section

                    # Ce que Windows dit du morceau pendant que l'extension parle : si l'extension
                    # se tait ensuite, on saura que Windows parle toujours du même morceau.
                    yt_quiet_same = False
                    if yt_key != last_key:
                        yt_windows = None
                    try:
                        yt_windows = _windows_track() or yt_windows
                    except Exception:
                        pass
    
                    # Clé UNIQUE basée sur video_id pour détecter tout changement de vidéo
                    # (video_id change TOUJOURS la clé, même si artiste/titre identiques)
                    # Re-fetch si nouvelle vidéo (video_id changé) OU si on a pas encore essayé les captions
                    need_refetch = (yt_key != last_key) or (
                        yt_id and not _youtube_captions_tried and not _has_sync(lyrics)
                    )

                    # Détecte si le nom de la chaîne est suspect (playlist/remixer)
                    # Patterns: (mimijil), (DJ X), etc.
                    import re as _re
                    suspicious_patterns = [
                        r'\([^)]*mimi[^)]*\)',
                        r'\([^)]*dj\s*\w*[^)]*\)',
                        r'\([^)]*mix[^)]*\)',
                        r'\([^)]*edit[^)]*\)',
                    ]
                    is_suspicious_channel = any(_re.search(p, yt_artist, _re.IGNORECASE) for p in suspicious_patterns)

                    # SAUF si le nom de chaîne est suspect ET qu'on a déjà des lyrics SMTC
                    if (is_suspicious_channel and _has_sync(lyrics)
                            and _same_playback_track(artist, title, yt_artist, yt_title)):
                        # On a déjà des bons lyrics via SMTC -> ignorer YouTube
                        need_refetch = False
                        if int(now) % 30 == 0:  # Log toutes les 30s pour éviter spam
                            print(f"[LYRICS] [SKIP]  Skip YouTube (chaîne suspecte: {yt_artist}) - utilise SMTC")

                    # Si on a déjà des lyrics pour CETTE chanson (même artiste/titre), pas besoin de refaire
                    if (last_key and not last_key.startswith("yt:") and _has_sync(lyrics)
                            and _same_playback_track(artist, title, yt_artist, yt_title)):
                        yt_name = (_clean_artist(_remove_topic_noise(yt_artist)), yt_title)
                        if is_suspicious_channel or _cache_key(artist, title) == _cache_key(*yt_name):
                            last_key = yt_key
                            need_refetch = False
                            if int(now) % 30 == 0:
                                print(f"[LYRICS] [SKIP]  Lyrics déjà chargés pour cette chanson")
                        else:
                            # Windows a vu le morceau en premier, sous un autre nom que l'extension.
                            # On garde un seul nom par morceau (celui de l'extension) : sinon, selon
                            # qui arrive en premier, on retombe sur d'autres paroles et un autre décalage.
                            try:
                                _adopt_song_settings((artist, title), yt_name)
                            except Exception as e:
                                print(f"[LYRICS] reprise des réglages impossible : {e}")
                            need_refetch = True

                    # YouTube Music ou YouTube : chacun ses réglages de temps (_choisir_version)
                    if yt_key != last_yt_version:
                        last_yt_version = yt_key
                        try:
                            if _choisir_version(_clean_artist(_remove_topic_noise(yt_artist)), yt_title,
                                                yt_music, yt_duration, yt_id):
                                need_refetch = True
                        except Exception as e:
                            print(f"[LYRICS] réglages de la version impossibles : {e}")

                    if need_refetch:
                        # Annule toute recherche en cours
                        global _current_search_key
                        _current_search_key = None  # <- Annule la recherche précédente
                        _youtube_captions_tried = False  # Reset pour nouvelle vidéo
    
                        # Nouvelle vidéo YouTube -> fetch lyrics
                        # Nettoie les noms YouTube (retire " - Topic - " etc.)
                        clean_artist = _remove_topic_noise(yt_artist)
                        print(f"[LYRICS] YouTube: {clean_artist} - {yt_title}")
                        artist, title = _clean_artist(clean_artist), yt_title
                        key = yt_key
                        last_key = key
                        fail_count = 0
                        smtc_pos = smtc_pos_t = None
    
                        # AFFICHAGE IMMÉDIAT : Recherche en cours...
                        with _lock:
                            _state = {
                                "artist": artist,
                                "title": title,
                                "lines": [],
                                "current_idx": 0,
                                "position": None,
                                "has_sync": False,
                                "loading": True,  # <- État de chargement
                            }
    
                        # Morceau réglé avant la réparation des « ft. » (titres.py) : ses réglages sont rangés
                        # sous l'ancien nom mélangé, on les reprend.
                        try:
                            _adopt_song_settings((artist, titres.abimer(title)), (artist, title))
                        except Exception as e:
                            print(f"[LYRICS] reprise des réglages impossible : {e}")
                        # Même morceau déjà réglé sous son nom Windows : on reprend ses réglages.
                        try:
                            windows_name = _windows_name()
                            if windows_name and _same_playback_track(*windows_name, artist, title):
                                _adopt_song_settings(windows_name, (artist, title))
                        except Exception as e:
                            print(f"[LYRICS] reprise des réglages impossible : {e}")

                        try:
                            _reprendre_jumeau(artist, title, yt_duration)
                        except Exception as e:
                            print(f"[LYRICS] reprise des paroles impossible : {e}")

                        # Première écoute jamais ? (vérifier avant _fetch qui ajoute au cache)
                        _first_listen_mode = _cache_key(artist, title) not in _get_disk_cache()
    
                        # Fast mode: lrclib rapide d'abord, puis smart refinement
                        lyrics = _load_lyrics_for(artist, title, yt_id, fast_first=True)
    
                        # Marquer qu'on a essayé les captions pour cette vidéo
                        _youtube_captions_tried = True
    
                        if lyrics:
                            print(f"[LYRICS] {len(lyrics['synced'])} lignes")
                        else:
                            print("[LYRICS] introuvable")
    
                        if _first_listen_mode and lyrics:
                            print("[LYRICS] suivi des horodatages du lecteur")
    
                        # Reset beat tracking + calibration
                        _beat_counter = 0
                        _last_beat_seq = None
                        _song_start_beats = None
                        _last_sync_pos = None
                        _calibration_active = False
                        _calibration_samples = []
                        _calibrated_offset, _calibration_done = _load_offset(artist, title)
                        _calibrated_speed = _load_speed(artist, title)
                        _next_sample_pos = 5.0  # Premier sample à 5s
                        _kalman_init()  # Reset Kalman filter
                    # Même vidéo, rien à faire
                else:
                    # ── Pas de YouTube -> essai BPM/SMTC ────────────────────────────────────
                    r_from_bpm = None
                    try:
                        import bpm_source as _bs
                        bpm_artist, bpm_title = None, None
                        if hasattr(_bs, '_get_now_playing'):
                            result = _bs._get_now_playing()
                            if result:
                                bpm_artist, bpm_title = result
                                # Nettoie le nom : retire " - Topic - " et autres bruits
                                if bpm_artist and " - Topic - " in bpm_artist:
                                    bpm_artist = bpm_artist.replace(" - Topic - ", " ")
                        if bpm_artist and bpm_title:
                            bpm_artist = _remove_topic_noise(bpm_artist)
                            r_from_bpm = (bpm_artist, bpm_title, None)
                    except Exception:
                        pass
    
                    r = _winrt_fetch() or r_from_bpm
                    yt_quiet_same = False
    
                    if r is None:
                        fail_count += 1
                        if fail_count == 1:
                            print("[LYRICS] aucune session média détectée")
                        elif fail_count % 5 == 0:
                            print(f"[LYRICS] toujours rien ({fail_count}/{FAIL_CLEAR})")
                        if fail_count >= FAIL_CLEAR:
                            with _lock:
                                _state = None
                            last_key = None
                            lyrics = None
                            song_start_t = None
                    else:
                        a, t, p = r
                        fail_count = 0
    
                        # Morceau suivi par l'extension, et Windows redonne la position qu'il donnait
                        # déjà quand elle parlait (Chrome ne la met pas à jour) : position périmée,
                        # on ne saute pas dessus, l'horloge YouTube continue.
                        frozen = bool(last_key and last_key.startswith("yt:")
                                      and yt_windows is not None and p == yt_windows[2])
                        if p is not None and p >= 0 and p != smtc_pos and not frozen:
                            smtc_pos = p
                            smtc_pos_t = now
    
                        if not t:
                            continue
                        if " - " in t and not a:
                            parts = [x.strip() for x in t.split(" - ", 1)]
                            a, t = parts[0], parts[1]
                        a = _clean_artist(a)
                        key = f"{a.lower()}|{t.lower()}"
                        if last_key and last_key.startswith("yt:") and (
                                _same_playback_track(artist, title, a, t)
                                or (yt_windows is not None and (a, t) == yt_windows[:2]
                                    and _name_overlap((artist, title), (a, t)) >= 0.4)):
                            # L'extension peut se taire brièvement. Le lecteur Windows peut
                            # suivre la position du même morceau sans recharger ses paroles.
                            # Même morceau si les noms se ressemblent, ou si Windows donne toujours
                            # le nom qu'il donnait quand l'extension parlait (l'extension réécrit
                            # parfois le titre : « ft. » déplacé, mentions retirées).
                            key = last_key
                            yt_quiet_same = True
                        if key != last_key:
                            artist, title = a, t
                            last_key = key
                            lyrics = None
                            song_start_t = now
                            smtc_pos = p if p is not None and p >= 0 else None
                            smtc_pos_t = now if smtc_pos is not None else None
                            last_youtube_position = None
                            print(f"[LYRICS] ~ {artist} - {title}  [SMTC pos={p}]")
    
                            # RESET calibration quand la chanson change
                            _calibration_active = False
                            _calibration_samples = []
                            _calibration_done = False
                            _calibrated_offset = None
                            _calibrated_speed = 1.0
                            _next_sample_pos = 5.0
                            _first_listen_mode = True
                            _kalman_init()
    
                            # Annule toute recherche en cours
                            _current_search_key = None  # <- Annule la recherche précédente
    
                            # AFFICHAGE IMMÉDIAT : Recherche en cours...
                            with _lock:
                                _state = {
                                    "artist": artist,
                                    "title": title,
                                    "lines": [],
                                    "current_idx": 0,
                                    "position": None,
                                    "has_sync": False,
                                    "loading": True,  # <- État de chargement
                                }
    
                            try:
                                _reprendre_jumeau(artist, title)
                            except Exception as e:
                                print(f"[LYRICS] reprise des paroles impossible : {e}")

                            # Première écoute jamais ? (vérifier avant _fetch_lyrics qui ajoute au cache)
                            _first_listen_mode = _cache_key(artist, title) not in _get_disk_cache()
    
                            # Si l'extension YouTube a un video_id pour CETTE chanson, on
                            # tente d'abord les captions YouTube (synchro) même en SMTC.
                            vid = None
                            if (_youtube_video_id and _youtube_title
                                    and _youtube_title.lower() in title.lower()):
                                vid = _youtube_video_id
                            lyrics = _load_lyrics_for(artist, title, vid, fast_first=True)
                            if lyrics:
                                print(f"[LYRICS] {len(lyrics['synced'])} lignes")
                            else:
                                print("[LYRICS] introuvable")
    
                            if _first_listen_mode and lyrics:
                                print("[LYRICS] suivi des horodatages du lecteur")
    
                            # Reset beat tracking + calibration
                            _beat_counter = 0
                            _last_beat_seq = None
                            _song_start_beats = None
                            _last_sync_pos = None
                            _calibration_active = False
                            _calibration_samples = []
                            _calibrated_offset, _calibration_done = _load_offset(artist, title)
                            _calibrated_speed = _load_speed(artist, title)
                            _next_sample_pos = 5.0  # Premier sample à 5s
                            _kalman_init()  # Reset Kalman filter
    
            # Apply upgrades before calculating the active line at the current clock.
            lyrics = _apply_lyrics_refinement(lyrics)
            lyrics = _apply_pending_choice(lyrics, artist, title)

            # ── Mise à jour state ──────────────────────────────────────────────
            if last_key is not None:
                playing = youtube_playing() if yt_key else _is_playing()
                raw_pos = _raw_pos(playing)
                eff_pos = _effective_pos(raw_pos)
                if yt_key:
                    last_youtube_position = raw_pos
                    last_youtube_t = time.monotonic()
                elif smtc_pos_t is not None:
                    playing = playing and now - smtc_pos_t < SMTC_CLOCK_GRACE
                elif last_youtube_position is not None:
                    # Extension muette : si Windows confirme le même morceau en lecture, l'horloge
                    # YouTube continue (avant : paroles figées). En pause, elle reste sur place.
                    t_now = time.monotonic()
                    if not playing:
                        last_youtube_t = t_now
                    elif yt_quiet_same and last_youtube_t is not None:
                        last_youtube_position += t_now - last_youtube_t
                        last_youtube_t = t_now
                        raw_pos = last_youtube_position
                        eff_pos = _effective_pos(raw_pos)
                    else:
                        playing = False                 # pas encore confirmé par Windows : on attend sur place
                clock_source = ("youtube" if yt_key
                                else "player" if smtc_pos is not None or last_youtube_position is not None
                                else "estimated")
                with _lock:
                    if lyrics and lyrics["synced"]:
                        idx = _current_idx(lyrics["synced"], eff_pos) \
                              if eff_pos is not None and lyrics["synced"][0][0] is not None else 0
                        _state = {
                            "artist":      artist,
                            "title":       title,
                            "lines":       _display_lines(lyrics["synced"]),
                            "_timed_lines": lyrics["synced"],
                            "current_idx": idx,
                            "position":    eff_pos,
                            "position_t":  time.monotonic(),
                            "playing":     playing,
                            "align_state": _align_state(artist, title, lyrics["synced"]),
                            "karaoke":     _karaoke_for(lyrics["synced"], idx, artist, title),
                            "translation": _translation_for(lyrics["synced"], idx, artist, title),
                            "raw_position": raw_pos,
                            "offset": _calibrated_offset or 0.0,
                            "offset_source": _offset_source(artist, title),
                            "clock_source": clock_source,
                            "has_sync":    lyrics["synced"][0][0] is not None,
                            "source":      _source_label(lyrics.get("source")),
                            "chosen":      bool(lyrics.get("chosen")),
                            "loading":     False,  # <- Chargement terminé
                        }
                    else:
                        _state = {
                            "artist": artist, "title": title,
                            "lines": [], "current_idx": 0, "position": None, "has_sync": False,
                            "offset": _calibrated_offset or 0.0,
                            "loading": False,  # <- Pas de lyrics trouvées
                        }
    
            # ── Cadence de la boucle ───────────────────────────────────────────
            # Tour rapide pour un suivi fluide de la position; le fetch reste
            # limité à FETCH_INTERVAL via le garde-fou en tête de boucle.
            time.sleep(0.05)
        except Exception as e:
            # Protection: empêche le thread de crasher définitivement
            import traceback
            print(f"[LYRICS] [WARN] Erreur dans la boucle principale: {e}")
            print(f"[LYRICS] Stack trace: {traceback.format_exc()[-500:]}")  # Derniers 500 chars
            time.sleep(1.0)


# ── API publique ────────────────────────────────────────────────────────────────
def start():
    """Démarre la boucle de fetch des paroles dans un thread daemon.

    Idempotent : un second appel ne lance pas de thread supplémentaire.
    """
    global _running, _thread
    if _running and _thread is not None and _thread.is_alive():
        return
    _running = True
    _thread = threading.Thread(target=_run, name="lyrics_source", daemon=True)
    _thread.start()


def stop():
    """Arrête la boucle de fetch, flush le cache et attend la fin du thread."""
    global _running, _thread
    _running = False
    # Flush le cache pour sauvegarder la calibration en cours
    _flush_cache_if_dirty(force=True)
    if _thread is not None:
        _thread.join(timeout=2.0)
        _thread = None


# ── Karaoké ──────────────────────────────────────────────────────────────────
_display_cache = {"src": None, "lines": None}
_karaoke_cache = {"src": None, "idx": None, "info": None}


def _display_lines(synced):
    """Lignes sans les heures de mots <mm:ss.xx> (paroles enrichies), gardées en cache."""
    if _display_cache["src"] is not synced:
        import karaoke
        _display_cache["lines"] = [(t, karaoke.strip_tags(text)) for t, text in synced]
        _display_cache["src"] = synced
    return _display_cache["lines"]


_karaoke_version = 0


def lyrics_sig(lines) -> str:
    """Empreinte d'une version des paroles (nombre de lignes, première et dernière heure)."""
    ts = [t for t, _ in lines if t is not None]
    return f"{len(lines)}:{ts[0]:.2f}:{ts[-1]:.2f}" if ts else f"{len(lines)}"


def set_karaoke_learned(artist, title, sig, lines, rate):
    """Karaoké appris sur la voix (lyrics_calibrator) : début, fin et limites des mots par ligne."""
    global _karaoke_version
    entry = _get_disk_cache().setdefault(_cache_key(artist, title), {"artist": artist, "title": title})
    old = entry.get("karaoke_learned") or {}
    merged = dict(old.get("lines", {})) if old.get("sig") == sig else {}
    for k, v in lines.items():
        prev = merged.get(str(k))
        if prev and len(prev[2]) == len(v[2]):          # déjà appris : moyenne des écoutes
            v = [round((prev[0] + v[0]) / 2, 3), round((prev[1] + v[1]) / 2, 3),
                 [round((x + y) / 2, 3) for x, y in zip(prev[2], v[2])]]
        merged[str(k)] = v
    entry["karaoke_learned"] = {"sig": sig, "rate": rate if rate else old.get("rate"), "lines": merged}
    _karaoke_version += 1
    _mark_cache_dirty()
    _flush_cache_if_dirty()


_sig_cache = {"src": None, "sig": None}


def _sig_of(synced):
    if _sig_cache["src"] is not synced:
        _sig_cache.update(src=synced, sig=lyrics_sig(synced))
    return _sig_cache["sig"]


def set_translation(artist, title, sig, lang, lines):
    """Traduction anglaise des lignes (lyrics_translate), gardée dans le cache des paroles."""
    entry = _get_disk_cache().setdefault(_cache_key(artist, title), {"artist": artist, "title": title})
    entry["translation"] = {"sig": sig, "lang": lang, "lines": list(lines)}
    _mark_cache_dirty()
    _flush_cache_if_dirty()


def _translation_for(synced, idx, artist, title):
    """Traduction de la ligne idx, ou None (pas traduit, masqué avec T, ou paroles différentes)."""
    data = _get_disk_cache().get(_cache_key(artist, title), {}).get("translation")
    if not data or data.get("sig") != _sig_of(synced):
        return None
    try:
        import lyrics_translate
        if not lyrics_translate.enabled():
            return None
    except Exception:
        return None
    lines = data.get("lines") or []
    return (lines[idx] or None) if 0 <= idx < len(lines) else None


_aligned_sig_cache = (None, None)


def _align_state(artist, title, synced):
    if aligned_for(synced, artist, title):
        return "Karaoké aligné"
    entry = _get_disk_cache().get(_cache_key(artist, title), {})
    failure = entry.get("align_failure")
    if failure:
        return "Échec : " + failure["raison"]
    return "Karaoké estimé"


def aligned_for(synced, artist, title):
    global _aligned_sig_cache
    data = _get_disk_cache().get(_cache_key(artist, title), {}).get("karaoke_aligned")
    if data:
        if synced is not _aligned_sig_cache[0]:
            from karaoke_align import signature
            _aligned_sig_cache = (synced, signature(synced))
        if data.get("sig") == _aligned_sig_cache[1]:
            return data
    return None


def _learned_for(synced, artist, title):
    data = _get_disk_cache().get(_cache_key(artist, title), {}).get("karaoke_learned")
    if data and data.get("sig") == lyrics_sig(synced):
        return data
    return None


def _karaoke_for(synced, idx, artist="", title=""):
    """Mots minutés de la ligne en cours (voir karaoke.py), recalculés au changement de ligne
    ou quand le calibreur a appris quelque chose de nouveau sur ce morceau."""
    if (_karaoke_cache["src"] is not synced or _karaoke_cache["idx"] != idx
            or _karaoke_cache.get("version") != _karaoke_version):
        try:
            import karaoke
            info = karaoke.for_line(synced, idx, _learned_for(synced, artist, title),
                                    aligned_for(synced, artist, title))
        except Exception as e:
            print(f"[LYRICS] karaoké indisponible : {e}")
            info = None
        _karaoke_cache.update(src=synced, idx=idx, info=info, version=_karaoke_version)
    return _karaoke_cache["info"]


def _is_playing() -> bool:
    """Indique si la session du lecteur Windows est en lecture."""
    try:
        import smtc
        snap = smtc.snapshot()
        return bool(snap["fresh"] and snap["current_playing"])
    except Exception:
        return False


def get_state(*, timed_lines=False) -> dict | None:
    """Retourne l'état courant des paroles (copie), ou None si rien en lecture."""
    with _lock:
        if _state is None:
            return None
        state = dict(_state)
        raw = state.pop("_timed_lines", None)
        if timed_lines and raw is not None:
            state["lines"] = raw
        return state


def resync():
    """Force un re-fetch des paroles + recalibration (Ctrl+Shift+L).

    Réinitialise les clés de recherche et l'état de calibration pour que la
    boucle _run relance un fetch complet au prochain tour.
    """
    global _current_search_key, _youtube_captions_tried
    global _calibration_active, _calibration_samples, _calibration_done
    global _calibrated_offset, _next_sample_pos, _first_listen_mode
    with _lock:
        _current_search_key = None
        _youtube_captions_tried = False
        _calibration_active = False
        _calibration_samples = []
        _calibration_done = False
        _calibrated_offset = None
        _next_sample_pos = 5.0
        _first_listen_mode = True
        current = (_state.get("artist"), _state.get("title")) if _state else None
    if current and current[0] is not None and current[1]:
        # Le décalage gardé pour ce morceau reste appliqué (avant : remis à zéro jusqu'au morceau suivant).
        offset, done = _load_offset(*current)
        with _lock:
            _calibrated_offset, _calibration_done = offset, done
    _kalman_init()
    print("[LYRICS] [REFRESH] resync demandé - recherche + recalibration relancées")
