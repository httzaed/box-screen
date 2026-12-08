"""
bpm_source.py — Music-reactive DSP engine
  • Capture WASAPI loopback via PyAudioWPatch (son système propre)
  • Fallback : sounddevice mic pickup
  • Multiband FFT energy (bass / mid / treble) par bloc de 512 samples
  • Envelope follower asymétrique : attack 5ms, decay 200ms
  • Normalisation adaptative (percentile 95 glissant)
  • Beat detection par flux spectral dans la bande basse
  • BPM estimation par librosa (buffer 4s) + titre via Windows Media Session

Expose :
  start() / stop()
  get_bpm()   -> float | None
  get_level() -> float 0-1  <- énergie basse fréquence normalisée (pour brightness)
  get_beat_event() -> (ts, seq)

Dépendances : pip install PyAudioWPatch sounddevice librosa numpy requests pywin32
              pip install winrt-Windows.Media.Control winrt-Windows.Foundation
"""
import threading
import time
from math import isfinite
import re
import os
import json
from pathlib import Path
import collections
import numpy as np
from rhythm_dsp import RhythmDetector, event_level

_rhythm_events = {}
_rhythm_sensitivity = 1.0
_timing = {}

def configure_rhythm(sensitivity):
    global _rhythm_sensitivity
    _rhythm_sensitivity = min(3.0, max(0.3, float(sensitivity)))

def get_rhythm_levels(release=0.09):
    with _lock:
        events = dict(_rhythm_events)
    now = time.monotonic()
    return {name: event_level(event, now, release) for name, event in events.items()}

def get_timing():
    with _lock:
        return dict(_timing)


# ── Config ────────────────────────────────────────────────────────────────────
DEVICE_IDX   = 0         # fallback mic si loopback indisponible
CAPTURE_RATE = 44100
BLOCK_SIZE   = 512       # ~12ms par bloc — latence très faible

# Bandes fréquentielles (Hz)
BASS_LO, BASS_HI   = 60,  100   # kick drum uniquement
MID_LO,  MID_HI    = 250, 2000  # snare, voix
HI_LO,   HI_HI     = 2000, 8000 # cymbales, hi-hat

# Envelope follower (en "blocs" à ~86 blocs/s)
ATTACK_COEF  = 0.20    # 80% of the new kick in one audio block (~12ms)
DECAY_COEF   = 0.88    # slow decay   (~80ms)

# Normalisation adaptative
NORM_HISTORY = 300     # blocs (~3.5s de mémoire de peak)
NORM_PCT     = 95      # percentile pour le max (évite les outliers)
MIN_SIGNAL   = 5e-7    # plancher — en dessous = silence

# Onset detection pour beat events
ONSET_THRESH    = 1.5   # multiplicateur médiane spectrale
ONSET_MIN_GAP   = 0.18  # s anti-doublon

# BPM estimation
CHUNK_SEC    = 8.0     # fenêtre d'analyse du BPM (8 s : plus stable)
UPDATE_SEC   = 1.5
BPM_MIN      = 60.0
BPM_MAX      = 160.0
EMA_ALPHA    = 0.10
STALE_SEC    = 15.0

# ── État partagé ──────────────────────────────────────────────────────────────
_lock        = threading.Lock()
_current_bpm = None
_last_bpm_t  = 0.0
_level       = 0.0       # énergie basse normalisée 0-1
_level_peak  = 0.0       # plus haut niveau depuis la dernière lecture par take_level_peak()
_beat_seq    = 0
_last_beat_ts = 0.0
_running     = False
_thread      = None

# ── Visualisation data ────────────────────────────────────────────────────────
_spectrum       = [0.0] * 128     # 128-band spectrum for visualization (more for 96 bars display)
_spectrum_smooth = [0.0] * 128   # Smoothed spectrum for temporal filtering
_bass_viz       = 0.0              # Bass level for viz
_mid_viz        = 0.0              # Mid level for viz
_treble_viz     = 0.0              # Treble level for viz
_waveform       = [0.0] * 256      # Recent waveform samples
_viz_fft_mag    = None             # Last FFT magnitude for spectrum
_band_hist      = {               # Band history for graphs
    "bass": collections.deque([0.0] * 60, maxlen=60),
    "mid": collections.deque([0.0] * 60, maxlen=60),
    "treble": collections.deque([0.0] * 60, maxlen=60),
}

# Spectrum smoothing coefficients
SPEC_SMOOTH_ATTACK = 0.15  # attaque quasi instantanée sur les transitoires
SPEC_SMOOTH_DECAY = 0.78   # retombée plus rapide (moins de traîne)


class _BpmMemory:
    """BPM mesuré de chaque morceau, gardé dans bpm_memory.json.

    Quand un morceau repasse, son BPM est connu dès la première seconde. Les mesures
    de chaque écoute s'ajoutent (30 dernières gardées) et la médiane fait foi : une
    mesure ratée (moitié ou double du vrai tempo) ne la déplace pas.
    """
    FILE = Path(__file__).resolve().parent / "bpm_memory.json"
    KEEP = 30
    MIN_SAMPLES = 5        # mesures nécessaires avant de mémoriser un morceau

    def __init__(self):
        self._data = None
        self._key = None
        self._song = None
        self._new = []
        self._saved_at = time.monotonic()

    @staticmethod
    def key(artist, title):
        return re.sub(r"[^0-9a-z]+", "", f"{artist}|{title}".lower()) or f"{artist}|{title}".lower()

    def _load(self):
        if self._data is None:
            try:
                self._data = json.loads(self.FILE.read_text(encoding="utf-8"))
            except (FileNotFoundError, ValueError):
                self._data = {}
        return self._data

    def start(self, artist, title):
        self._key, self._song, self._new = self.key(artist, title), (artist, title), []
        entry = self._load().get(self._key)
        return entry.get("bpm") if entry else None

    def add(self, bpm):
        if self._key and 40 <= bpm <= 220:
            self._new.append(round(float(bpm), 1))
            if time.monotonic() - self._saved_at > 60:
                self.finish(keep_going=True)

    def finish(self, keep_going=False):
        if not self._key or not self._new:
            return
        data = self._load()
        entry = data.get(self._key, {"artist": self._song[0], "title": self._song[1], "samples": []})
        entry["samples"] = (entry.get("samples", []) + self._new)[-self.KEEP:]
        if len(entry["samples"]) >= self.MIN_SAMPLES:
            entry["bpm"] = round(float(np.median(entry["samples"])), 1)
        entry["updated"] = int(time.time())
        data[self._key] = entry
        self._new = []
        self._saved_at = time.monotonic()
        try:
            tmp = self.FILE.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.FILE)
        except Exception as e:
            print(f"[BPM] mémoire non sauvegardée : {e}")
        if not keep_going:
            self._key = None


_bpm_memory = _BpmMemory()


def get_bpm() -> float | None:
    with _lock:
        if _current_bpm is None:
            return None
        if time.monotonic() - _last_bpm_t > STALE_SEC:
            return None
        return _current_bpm


def get_level() -> float:
    """Énergie basse normalisée 0-1. Spike sur kick/beat, bas entre."""
    with _lock:
        return _level


def take_level_peak() -> float:
    """Plus haut niveau depuis le dernier appel, puis repart du niveau actuel.

    Le dashboard reçoit le niveau 30 fois par seconde. Un coup de grosse caisse
    monte et retombe en quelques blocs de 12 ms : une simple lecture tombait
    souvent à côté du pic, et la chambre ratait des coups que les ventilos voyaient.
    """
    global _level_peak
    with _lock:
        peak = max(_level_peak, _level)
        _level_peak = _level
        return peak


_stereo_rms = (0.0, 0.0, 0.0)   # (rms gauche, rms droite, horodatage monotonic)


def _note_stereo(frames):
    """Mémorise le RMS par canal d'un bloc capturé (frames x canaux, ou mono)."""
    global _stereo_rms
    try:
        if frames.ndim > 1 and frames.shape[1] > 1:
            left = float(np.sqrt(np.mean(np.square(frames[:, 0]))))
            right = float(np.sqrt(np.mean(np.square(frames[:, 1]))))
        else:
            left = right = float(np.sqrt(np.mean(np.square(frames))))
        _stereo_rms = (left, right, time.monotonic())
    except Exception:
        pass


def get_stereo_levels() -> tuple:
    """Niveaux gauche / droite 0-1 (échelle dB, -60 dBFS → 0, -6 dBFS → 1)."""
    left, right, ts = _stereo_rms
    if time.monotonic() - ts > 0.5:
        return 0.0, 0.0

    def scale(rms):
        if rms <= 1e-6:
            return 0.0
        return max(0.0, min(1.0, (20.0 * float(np.log10(rms)) + 60.0) / 54.0))

    return scale(left), scale(right)


def get_beat_event() -> tuple:
    with _lock:
        return _last_beat_ts, _beat_seq


# ── Visualization data getters ───────────────────────────────────────────────
def get_viz_spectrum() -> list:
    """Get 64-band spectrum for visualization (0-1 normalized)."""
    with _lock:
        return list(_spectrum)


def get_viz_bands() -> tuple:
    """Get (bass, mid, treble) levels for visualization (0-1 each)."""
    with _lock:
        return float(_bass_viz), float(_mid_viz), float(_treble_viz)


def get_viz_waveform() -> list:
    """Get recent waveform samples (-1 to 1)."""
    with _lock:
        return list(_waveform)


def get_viz_band_history() -> dict:
    """Get band history dict with bass/mid/treble lists."""
    with _lock:
        return {
            "bass": list(_band_hist["bass"]),
            "mid": list(_band_hist["mid"]),
            "treble": list(_band_hist["treble"]),
        }


def _get_audio_data() -> dict:
    """Get real-time audio visualization data."""
    try:
        return {
            'spectrum': get_viz_spectrum(),
            'waveform': get_viz_waveform(),
            'bands': get_viz_bands(),
            'bpm': get_bpm(),
            'level': get_level(),
            'beat': get_beat_event()
        }
    except Exception as e:
        return {'error': str(e)}


# ── Lookup titre -> BPM ───────────────────────────────────────────────────────
# Blacklist des sources audio à ignorer
_BLACKLISTED_SOURCES = {
    "valorant",
    "twitch",
    "www.twitch.tv",
    "twitch.tv",
    "electron",  # Twitch app
}

def _get_now_playing():
    """(artiste, titre) du morceau en cours, lu via smtc.py (jamais bloquant)."""
    try:
        import smtc
        snap = smtc.snapshot()
    except Exception:
        return None
    if not snap["fresh"] or not snap["title"]:
        return None
    source_app = snap["source"]
    if "!" in source_app:
        source_app = source_app.split("!")[0]
    if any(bad in source_app for bad in _BLACKLISTED_SOURCES):
        return None
    artist, title = snap["artist"], snap["title"]
    if " - " in title:
        parts = [p.strip() for p in title.split(" - ", 1)]
        return parts[0], parts[1]
    if artist:
        return artist, title
    return None


_bpm_cache: dict[str, float | None] = {}
_spotify_token = None
_token_expiry  = 0.0

def _spotify_auth():
    global _spotify_token, _token_expiry
    if _spotify_token and time.monotonic() < _token_expiry:
        return _spotify_token
    try:
        import requests, base64
        from spotify_config import SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET
        creds = base64.b64encode(f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}".encode()).decode()
        r = requests.post(
            "https://accounts.spotify.com/api/token",
            data={"grant_type": "client_credentials"},
            headers={"Authorization": f"Basic {creds}"},
            timeout=5
        )
        if r.status_code == 200:
            data = r.json()
            _spotify_token = data["access_token"]
            _token_expiry  = time.monotonic() + data["expires_in"] - 60
            return _spotify_token
    except Exception:
        pass
    return None

def _lookup_bpm(artist, song):
    key = f"{artist.lower()}|{song.lower()}"
    if key in _bpm_cache:
        return _bpm_cache[key]
    bpm = None
    try:
        import requests
        token = _spotify_auth()
        if token:
            h = {"Authorization": f"Bearer {token}"}
            clean = re.sub(r'\s*[\(\[][^\)\]]*[\)\]]', '', song).strip()
            r = requests.get("https://api.spotify.com/v1/search",
                params={"q": f"{artist} {clean}", "type": "track", "limit": 1},
                headers=h, timeout=5)
            items = r.json().get("tracks", {}).get("items", [])
            if items:
                r2 = requests.get(
                    f"https://api.spotify.com/v1/audio-features/{items[0]['id']}",
                    headers=h, timeout=5)
                tempo = r2.json().get("tempo")
                if tempo:
                    bpm = float(tempo)
                    while bpm > 160: bpm /= 2
                    while bpm < 60:  bpm *= 2
    except Exception:
        pass
    _bpm_cache[key] = bpm
    return bpm


# ── DSP helpers ───────────────────────────────────────────────────────────────
def _band_energy(fft_mag, sr, n_fft, lo, hi):
    """Énergie dans une bande [lo, hi] Hz."""
    freqs  = np.fft.rfftfreq(n_fft, 1.0 / sr)
    mask   = (freqs >= lo) & (freqs <= hi)
    return float(np.sum(fft_mag[mask] ** 2))


def _audio_bpm_numpy(samples):
    """Estimation du BPM sans librosa (numpy seul).

    1. Flux spectral : à chaque pas de 11,6 ms, combien l'énergie augmente
       (les attaques de kick, snare, hi-hat ressortent).
    2. Autocorrélation de ce flux : le décalage qui se ressemble le plus
       donne la durée d'un temps.
    Une légère préférence autour de 120 BPM évite les erreurs de x2 / ÷2.
    """
    audio = np.asarray(samples, dtype=np.float32)
    if len(audio) < CAPTURE_RATE * 3:
        return None
    if np.sqrt(np.mean(audio ** 2)) < MIN_SIGNAL:
        return None
    n_fft, hop = 1024, 512
    n = 1 + (len(audio) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    frames = audio[idx] * np.hanning(n_fft).astype(np.float32)
    mag = np.log1p(100.0 * np.abs(np.fft.rfft(frames, axis=1)))
    flux = np.maximum(0.0, np.diff(mag, axis=0)).sum(axis=1)
    flux = flux - flux.mean()
    if flux.std() < 1e-9:
        return None
    fps = CAPTURE_RATE / hop
    ac = np.correlate(flux, flux, mode="full")[len(flux) - 1:]
    min_lag = int(fps * 60.0 / BPM_MAX)
    max_lag = min(len(ac) - 2, int(fps * 60.0 / BPM_MIN) + 1)
    if max_lag <= min_lag + 2:
        return None
    lags = np.arange(min_lag, max_lag + 1)
    bpms = 60.0 * fps / lags
    weight = np.exp(-0.5 * (np.log2(bpms / 120.0) / 0.9) ** 2)
    score = ac[lags] * weight
    i = int(np.argmax(score))
    if score[i] <= 0:
        return None
    # Affinage entre deux décalages (interpolation parabolique)
    lag = float(lags[i])
    if 0 < i < len(score) - 1:
        a, b, c = score[i - 1], score[i], score[i + 1]
        denom = a - 2 * b + c
        if denom != 0:
            lag += 0.5 * (a - c) / denom
    bpm = 60.0 * fps / lag
    while bpm < BPM_MIN:
        bpm *= 2
    while bpm > BPM_MAX:
        bpm /= 2
    return float(bpm)


_librosa_broken = False


def _audio_bpm(ring, buf_size):
    if len(ring) < buf_size:
        return None
    try:
        import librosa
        audio   = np.array(ring, dtype=np.float32)
        if np.sqrt(np.mean(audio ** 2)) < MIN_SIGNAL:
            return None
        audio_r = librosa.resample(audio, orig_sr=CAPTURE_RATE, target_sr=22050)
        onset   = librosa.onset.onset_strength(y=audio_r, sr=22050)
        ests    = []
        try:
            t1, _ = librosa.beat.beat_track(onset_envelope=onset, sr=22050)
            ests.append(float(np.atleast_1d(t1)[0]))
        except Exception: pass
        try:
            t2 = librosa.feature.tempo(onset_envelope=onset, sr=22050)
            ests.append(float(np.atleast_1d(t2)[0]))
        except Exception: pass
        try:
            pulse = librosa.beat.plp(onset_envelope=onset, sr=22050)
            t3 = librosa.feature.tempo(onset_envelope=pulse, sr=22050)
            ests.append(float(np.atleast_1d(t3)[0]))
        except Exception: pass
        if not ests:
            raise RuntimeError("aucune des 3 estimations librosa n'a fonctionné")
        # beat_track peut renvoyer 0. Le doubler ne le fera jamais entrer dans la plage BPM.
        ests = [bpm for bpm in ests if isfinite(bpm) and bpm > 0]
        if not ests:
            return _audio_bpm_numpy(audio)
        def _norm(b):
            while b < BPM_MIN: b *= 2
            while b > BPM_MAX: b /= 2
            return b
        ests = [_norm(e) for e in ests]
        med  = float(np.median(ests))
        close = [e for e in ests if abs(e - med) / med < 0.08]
        return float(np.mean(close)) if close else med
    except Exception as e:
        # Avant, l'erreur était avalée en silence : le BPM restait à 0 sans explication.
        global _librosa_broken
        if not _librosa_broken:
            import sys
            print(f"[BPM] librosa plante ({type(e).__name__}: {e}) : estimation simple (numpy) "
                  f"utilisée à la place. Python : {sys.executable}")
        _librosa_broken = True
        return None


# ── Capture audio (PyAudioWPatch loopback ou sounddevice mic) ─────────────────
class _CaptureResampler:
    """Conversion continue avec NumPy, en blocs DSP de taille constante."""

    def __init__(self, rate):
        self.step = rate / CAPTURE_RATE
        self.position = 0.0
        self.pending = np.empty(0, dtype=np.float32)

    def push(self, samples):
        self.pending = np.concatenate((self.pending, samples))
        offsets = np.arange(BLOCK_SIZE) * self.step
        while self.position + offsets[-1] <= len(self.pending) - 1:
            positions = self.position + offsets
            block = np.interp(positions, np.arange(len(self.pending)),
                              self.pending).astype(np.float32)
            self.position += BLOCK_SIZE * self.step
            # Garder l'échantillon de gauche pour interpoler le bloc suivant.
            consumed = min(int(self.position), len(self.pending))
            self.pending = self.pending[consumed:]
            self.position -= consumed
            yield block


_capture_name = None

# Copie du son capté, horodatée, pour le calibreur des paroles (lyrics_calibrator.py).
# Rien n'est copié tant que personne ne l'a demandé (tap_audio()).
_tap = collections.deque(maxlen=4000)   # ~45 s de blocs de ~12 ms
_tap_on = False


def tap_audio():
    """Vide et renvoie les blocs captés depuis le dernier appel : [(heure monotonic de fin, échantillons mono 44,1 kHz)]."""
    global _tap_on
    _tap_on = True
    out = []
    while _tap:
        out.append(_tap.popleft())
    return out


def capture_device():
    """Nom de la sortie Windows écoutée (pour le calibreur : chaque sortie a sa latence)."""
    return _capture_name
_reopen_warned = False


def _probe_has_sound(pa, pyaudio, dev, seconds=0.6):
    """Écoute une sortie quelques instants : True si du son passe."""
    peak = [0.0]

    def _cb(in_data, frame_count, time_info, status):
        raw = np.frombuffer(in_data, dtype=np.float32)
        if raw.size:
            peak[0] = max(peak[0], float(np.abs(raw).max()))
        return (None, pyaudio.paContinue)

    try:
        stream = pa.open(format=pyaudio.paFloat32, channels=dev["maxInputChannels"],
                         rate=int(dev["defaultSampleRate"]), input=True,
                         input_device_index=dev["index"], frames_per_buffer=BLOCK_SIZE,
                         stream_callback=_cb)
    except Exception:
        return False
    try:
        stream.start_stream()
        time.sleep(seconds)
        stream.stop_stream()
    finally:
        stream.close()
    return peak[0] > 1e-4


def _music_playing_elsewhere():
    """True si Windows dit qu'une musique joue (hors jeu)."""
    try:
        import smtc
        return smtc.music_playing() is True
    except Exception:
        return False


SILENT_REOPEN_S = 10.0   # musique en lecture mais rien capté pendant 10 s -> on rouvre
REOPEN_MIN_S = 20.0      # pas plus d'une réouverture toutes les 20 s


def _open_wasapi(queue_out, running_flag, verbose):
    """Capture la sortie Windows par défaut. Retourne "reopen" si la sortie
    semble avoir changé (musique en lecture mais aucun son capté)."""
    global _capture_name, _reopen_warned
    import pyaudiowpatch as pyaudio
    pa = pyaudio.PyAudio()
    try:
        wasapi_idx = pa.get_host_api_info_by_type(pyaudio.paWASAPI)["index"]

        # Collecte tous les loopback devices (exclut Discord, etc.)
        loopbacks = []
        # BLACKLIST: apps à exclure (noms de loopback devices)
        EXCLUDE = ["discord", "vb-cable", "wave link", "valorant"]  # Apps et périphériques virtuels à ignorer.
        for i in range(pa.get_host_api_info_by_index(wasapi_idx)["deviceCount"]):
            dev = pa.get_device_info_by_host_api_device_index(wasapi_idx, i)
            dev_name_lower = dev.get("name", "").lower()
            if dev.get("isLoopbackDevice", False) and dev["maxInputChannels"] > 0:
                # Exclure les devices blacklistés
                if any(excluded in dev_name_lower for excluded in EXCLUDE):
                    if verbose:
                        print(f"[BPM] loopback exclu (blacklist): {dev['name']}")
                    continue
                loopbacks.append(dev)
                if verbose:
                    print(f"[BPM] [OK] loopback trouve: {dev['name']}")

        if verbose:
            print(f"[BPM] Total loopback devices: {len(loopbacks)}")

        if not loopbacks:
            raise RuntimeError("Aucun loopback trouvé")

        # Suivre la sortie Windows, pas une préférence matérielle : un casque
        # connecté peut rester silencieux pendant que les enceintes jouent.
        loopback_dev = loopbacks[0]
        try:
            default_loopback = pa.get_default_wasapi_loopback()
            match = next((d for d in loopbacks
                          if d["index"] == default_loopback["index"]), None)
            if match is None:
                raise RuntimeError("Sortie Windows absente des loopbacks autorisés")
            loopback_dev = match
            if verbose:
                print(f"[BPM] Sortie Windows par défaut -> {loopback_dev['name']}")
        except Exception as exc:
            print(f"[BPM] Sortie par défaut indisponible ({exc}); "
                  f"repli -> {loopback_dev['name']}")
        if not verbose:
            # Réouverture : la musique joue peut-être sur une autre sortie que celle
            # par défaut (sortie choisie par appli dans Windows). On écoute chaque
            # sortie 0,6 s et on garde la première qui a du son.
            ordered = [loopback_dev] + [d for d in loopbacks if d is not loopback_dev]
            for dev in ordered:
                if _probe_has_sound(pa, pyaudio, dev):
                    loopback_dev = dev
                    break

        rate   = int(loopback_dev["defaultSampleRate"])
        ch     = loopback_dev["maxInputChannels"]
        dev_idx = loopback_dev["index"]
        if verbose or loopback_dev["name"] != _capture_name:
            print(f"[BPM] WASAPI loopback: {loopback_dev['name']} @ {rate}Hz")
        _capture_name = loopback_dev["name"]
        resampler = _CaptureResampler(rate)
        last_sound = [time.monotonic()]

        def _paw_cb(in_data, frame_count, time_info, status):
            if not running_flag[0]:
                return (None, pyaudio.paComplete)
            raw = np.frombuffer(in_data, dtype=np.float32)
            if raw.size and float(np.abs(raw).max()) > 1e-4:
                last_sound[0] = time.monotonic()
            if ch > 1:
                raw = raw.reshape(-1, ch)
                _note_stereo(raw)
                raw = raw.mean(axis=1)
            else:
                _note_stereo(raw)
            now = time.monotonic()
            blocks = list(resampler.push(raw))   # push() est un générateur : on le lit une seule fois
            queue_out.extend((block, now) for block in blocks)
            if _tap_on and blocks:
                try:   # la copie pour le calibreur ne doit jamais arrêter la capture
                    _tap.append((now, np.concatenate(blocks)))
                except Exception:
                    pass
            return (None, pyaudio.paContinue)

        stream = pa.open(
            format=pyaudio.paFloat32,
            channels=ch,
            rate=rate,
            input=True,
            input_device_index=dev_idx,
            frames_per_buffer=BLOCK_SIZE,
            stream_callback=_paw_cb,
        )
        stream.start_stream()
        if verbose:
            print("[BPM] DSP engine actif (loopback propre)")
        opened_at = time.monotonic()
        result = None
        next_check = opened_at
        while running_flag[0] and stream.is_active():
            time.sleep(0.05)
            now = time.monotonic()
            if now < next_check:
                continue
            next_check = now + 1.0
            if now - last_sound[0] < 2.0:
                _reopen_warned = False
            if (now - opened_at > REOPEN_MIN_S and now - last_sound[0] > SILENT_REOPEN_S
                    and _music_playing_elsewhere()):
                if not _reopen_warned:
                    print(f"[BPM] musique en lecture mais rien capté sur {loopback_dev['name']} : "
                          "recherche de la sortie qui joue")
                    _reopen_warned = True
                result = "reopen"
                break
        stream.stop_stream()
        stream.close()
        return result

    finally:
        pa.terminate()


def _open_stream(queue_out, running_flag):
    """
    Essaie PyAudioWPatch (WASAPI loopback), sinon sounddevice mic.
    Pousse des blocs numpy float32 mono dans queue_out.
    Rouvre la capture si la sortie Windows par défaut change en cours de route.
    """
    verbose = True
    opened_once = False
    last_warn = 0.0
    while running_flag[0]:
        try:
            result = _open_wasapi(queue_out, running_flag, verbose)
            opened_once = True
        except Exception as e:
            if not opened_once:
                print(f"[BPM] PyAudioWPatch indisponible ({e}), fallback mic")
                break
            # La capture a déjà marché : la sortie est juste absente un moment
            # (casque Bluetooth qui se reconnecte...). On réessaie, sans passer au micro.
            if time.monotonic() - last_warn > 60:
                print(f"[BPM] réouverture de la capture impossible ({e}) : nouvel essai toutes les 3 s")
                last_warn = time.monotonic()
            time.sleep(3.0)
            verbose = False
            continue
        if not running_flag[0]:
            return
        if result != "reopen":
            # Le flux s'est arrêté tout seul (sortie audio perdue ou changée).
            # Avant, la capture s'arrêtait là pour de bon : plus de beats jusqu'au redémarrage.
            if time.monotonic() - last_warn > 60:
                print("[BPM] capture coupée (sortie audio perdue ?) : réouverture")
                last_warn = time.monotonic()
            time.sleep(1.0)
        verbose = False
    if not running_flag[0]:
        return

    # Fallback sounddevice
    try:
        import sounddevice as sd
        n_ch = min(2, sd.query_devices(DEVICE_IDX)["max_input_channels"])
        print(f"[BPM] device [{DEVICE_IDX}]: {sd.query_devices(DEVICE_IDX)['name']}")

        def _sd_cb(indata, frames, t, status):
            _note_stereo(indata)
            mono = indata.mean(axis=1) if indata.ndim > 1 else indata[:, 0]
            queue_out.append((mono.astype(np.float32), time.monotonic()))

        with sd.InputStream(device=DEVICE_IDX, channels=n_ch,
                            samplerate=CAPTURE_RATE, blocksize=BLOCK_SIZE,
                            dtype="float32", callback=_sd_cb):
            print("[BPM] DSP engine actif (mic fallback)")
            while running_flag[0]:
                time.sleep(0.05)
    except Exception as e:
        print(f"[BPM] erreur audio: {e}")


# ── Boucle principale ─────────────────────────────────────────────────────────
def _detector_loop():
    global _current_bpm, _last_bpm_t, _level, _beat_seq, _last_beat_ts, _running

    try:
        import librosa
        audio_bpm_available = True
    except Exception as e:
        import sys
        audio_bpm_available = False
        print(f"[BPM] librosa indisponible ({type(e).__name__}: {e}) : estimation simple (numpy) utilisée. "
              f"Python utilisé : {sys.executable}")

    # Buffers DSP
    env_bass   = 0.0
    peak_hist  = collections.deque(maxlen=NORM_HISTORY)
    prev_mag   = None
    flux_buf   = collections.deque(maxlen=40)
    last_onset = 0.0
    spectrum_peak_hist = collections.deque(maxlen=NORM_HISTORY)  # Peak history for spectrum normalization

    # Buffer librosa (BPM)
    buf_size   = int(CHUNK_SEC * CAPTURE_RATE)
    ring       = collections.deque(maxlen=buf_size)
    ring_lock = threading.Lock()

    # Queue audio inter-thread
    # Keep only recent audio if processing briefly falls behind (~46ms).
    audio_queue = collections.deque(maxlen=1)
    running_flag = [True]

    # Titre / BPM
    ema_bpm    = None
    mb_bpm     = None
    last_title = ""
    _title_result = [None]

    def _title_worker():
        while _running:
            _title_result[0] = _get_now_playing()
            time.sleep(5.0)
    threading.Thread(target=_title_worker, daemon=True).start()

    # Démarre la capture dans un thread séparé
    cap_thread = threading.Thread(
        target=_open_stream, args=(audio_queue, running_flag), daemon=True
    )
    cap_thread.start()

    from rhythm_dsp import RhythmDetector
    rhythm = RhythmDetector(CAPTURE_RATE)

    # Boucle DSP — consomme la queue audio
    def _process_block(mono):
        nonlocal env_bass, prev_mag, last_onset
        global _level, _level_peak, _beat_seq, _last_beat_ts, _viz_fft_mag

        with ring_lock:
            ring.extend(mono)

        events = rhythm.process(mono, time.monotonic(), _rhythm_sensitivity)
        with _lock:
            _rhythm_events.update(events)

        n    = len(mono)
        if n < 2:
            return
        win  = mono * np.hanning(n)
        mag  = np.abs(np.fft.rfft(win))

        # Store for visualization
        _viz_fft_mag = mag.copy() if _viz_fft_mag is None else _viz_fft_mag * 0.7 + mag * 0.3

        e_bass = _band_energy(mag, CAPTURE_RATE, n, BASS_LO, BASS_HI)
        e_mid  = _band_energy(mag, CAPTURE_RATE, n, MID_LO, MID_HI)
        e_treble = _band_energy(mag, CAPTURE_RATE, n, HI_LO, HI_HI)
        e_bass = max(e_bass, 0.0) ** 0.5

        if e_bass > env_bass:
            env_bass = ATTACK_COEF * env_bass + (1 - ATTACK_COEF) * e_bass
        else:
            env_bass = DECAY_COEF * env_bass + (1 - DECAY_COEF) * e_bass

        peak_hist.append(env_bass)
        if len(peak_hist) >= 10:
            peak = float(np.percentile(peak_hist, NORM_PCT))
            norm = env_bass / max(peak, MIN_SIGNAL)
        else:
            norm = 0.0

        # Update visualization data
        with _lock:
            _level = min(1.0, norm)
            _level_peak = max(_level_peak, _level)

            # Update spectrum (128 bands, log scale)
            if len(mag) >= 64:
                bins = []
                n_bands = 128

                # True logarithmic frequency spacing
                low_idx = 3  # Skip DC and ultra-low
                high_idx = len(mag) - 1

                for i in range(n_bands):
                    # Logarithmic mapping: each band covers a constant ratio of frequencies
                    t0 = i / n_bands
                    t1 = (i + 1) / n_bands

                    # Log scale from low_idx to high_idx
                    lo_idx = int(low_idx * (high_idx / low_idx) ** t0)
                    hi_idx = int(low_idx * (high_idx / low_idx) ** t1)

                    # Ensure at least 1 bin per band
                    if hi_idx <= lo_idx:
                        hi_idx = lo_idx + 1
                    if hi_idx > len(mag):
                        hi_idx = len(mag)

                    bin_val = float(np.mean(mag[lo_idx:hi_idx]))
                    bins.append(bin_val)

                # Track global spectrum peak for adaptive normalization
                max_bin = float(np.max(bins)) if bins else 0.001
                spectrum_peak_hist.append(max_bin)

                if len(spectrum_peak_hist) >= 10:
                    # Use percentile 95 to avoid outliers
                    peak = float(np.percentile(spectrum_peak_hist, NORM_PCT))
                else:
                    peak = max_bin

                # Simple normalization with fixed gain
                # Apply frequency-dependent gain (boost highs)
                norm_bins = []
                for i, b in enumerate(bins):
                    freq_gain = 1.0 + (i / n_bands) * 1.5  # Slight boost for highs
                    norm_val = (b / max(peak, MIN_SIGNAL)) * 3.0 * freq_gain
                    norm_bins.append(min(1.0, norm_val))

                # Apply temporal smoothing
                for i in range(n_bands):
                    current = norm_bins[i]
                    prev = _spectrum_smooth[i]

                    if current > prev:
                        _spectrum_smooth[i] = SPEC_SMOOTH_ATTACK * prev + (1 - SPEC_SMOOTH_ATTACK) * current
                    else:
                        _spectrum_smooth[i] = SPEC_SMOOTH_DECAY * prev + (1 - SPEC_SMOOTH_DECAY) * current

                _spectrum[:] = _spectrum_smooth

            # Update band levels (normalized for viz)
            # Gains augmentés car les énergies brutes sont très faibles
            _bass_viz = min(1.0, e_bass * 500)
            _mid_viz = min(1.0, e_mid * 400)
            _treble_viz = min(1.0, e_treble * 300)

            # Update band history
            _band_hist["bass"].append(_bass_viz)
            _band_hist["mid"].append(_mid_viz)
            _band_hist["treble"].append(_treble_viz)

            # Update waveform (center 256 samples)
            wave_start = max(0, len(mono) // 2 - 128)
            wave_end = min(len(mono), wave_start + 256)
            wave_samples = mono[wave_start:wave_end]
            if len(wave_samples) < 256:
                wave_samples = np.concatenate([wave_samples, np.zeros(256 - len(wave_samples))])
            _waveform[:] = wave_samples[:256]

        if prev_mag is not None and len(mag) == len(prev_mag):
            # Flux spectral sur la bande kick uniquement (60-100 Hz)
            freqs     = np.fft.rfftfreq(n, 1.0 / CAPTURE_RATE)
            kick_mask = (freqs >= 60) & (freqs <= 100)
            diff      = mag - prev_mag
            diff_kick = diff[kick_mask[:len(diff)]]
            flux      = float(np.sum(diff_kick[diff_kick > 0]))
            flux_buf.append(flux)
            if len(flux_buf) >= 8:
                thresh = float(np.median(flux_buf)) * ONSET_THRESH
                now    = time.monotonic()
                if flux > thresh and (now - last_onset) >= ONSET_MIN_GAP:
                    last_onset = now
                    with _lock:
                        _beat_seq    += 1
                        _last_beat_ts = now
        prev_mag = mag  # noqa: F841 — fermeture

    def _dsp_worker():
        global _running
        try:
            while _running:
                try:
                    block = audio_queue.popleft()
                except IndexError:
                    time.sleep(0.002)
                    continue
                started = time.monotonic()
                block, delivered = block
                _process_block(block)
                with _lock:
                    _timing.update(queue_ms=(started-delivered)*1000,
                                   dsp_ms=(time.monotonic()-started)*1000,
                                   block_estimate_ms=BLOCK_SIZE/CAPTURE_RATE*1000)
        except Exception as error:
            print(f"[BPM] DSP error: {error}")
            _running = False

    # Network lookups and tempo analysis must never block real-time beats.
    dsp_thread = threading.Thread(target=_dsp_worker, daemon=True)
    dsp_thread.start()

    last_bpm_update = 0.0
    try:
        while _running:
            time.sleep(0.005)

            now = time.monotonic()
            if now - last_bpm_update < UPDATE_SEC:
                continue
            last_bpm_update = now

            # Titre -> lookup BPM
            now_playing = _title_result[0]
            if now_playing:
                title = f"{now_playing[0]}|{now_playing[1]}"
                if title != last_title:
                    _bpm_memory.finish()
                    last_title = title
                    artist, song = now_playing
                    print(f"[BPM] ~ {artist} - {song}")
                    ema_bpm = None
                    mb_bpm  = None
                    remembered = _bpm_memory.start(artist, song)
                    if remembered:
                        # Déjà entendu : BPM juste tout de suite, l'écoute continue de l'affiner
                        print(f"[BPM] mémoire -> {remembered:.0f} BPM")
                        ema_bpm = remembered
                        with _lock:
                            _current_bpm = remembered
                            _last_bpm_t = now
                    else:
                        result = _lookup_bpm(artist, song)
                        if result:
                            print(f"[BPM] Spotify -> {result:.0f} BPM")
                            mb_bpm = ema_bpm = result

            if mb_bpm:
                with _lock:
                    _current_bpm = mb_bpm
                    _last_bpm_t  = now
                continue

            with ring_lock:
                bpm_samples = list(ring)
            raw = None
            if audio_bpm_available and not _librosa_broken:
                raw = _audio_bpm(bpm_samples, buf_size)
            if raw is None and (not audio_bpm_available or _librosa_broken):
                raw = _audio_bpm_numpy(bpm_samples)
            if raw is None:
                continue
            _bpm_memory.add(raw)
            ema_bpm = raw if ema_bpm is None else ema_bpm * (1-EMA_ALPHA) + raw * EMA_ALPHA
            with _lock:
                _current_bpm = ema_bpm
                _last_bpm_t  = now

    except Exception as e:
        print(f"[BPM] erreur: {e}")
        import traceback; traceback.print_exc()
    finally:
        running_flag[0] = False
        _running = False


def start():
    global _running, _thread
    if _running:
        return
    _running = True
    _thread  = threading.Thread(target=_detector_loop, daemon=True)
    _thread.start()


def stop():
    global _running
    _running = False


# ── Test standalone ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("DSP music engine — lance de la musique. Ctrl+C pour stop.\n")
    start()
    try:
        while True:
            time.sleep(0.05)
            lv  = get_level()
            bpm = get_bpm()
            bar = "█" * int(lv * 40) + "░" * (40 - int(lv * 40))
            bpm_str = f"{bpm:.0f} BPM" if bpm else "--- BPM"
            print(f"\r  [{bar}] {lv:.2f}  {bpm_str}    ", end="", flush=True)
    except KeyboardInterrupt:
        stop()
