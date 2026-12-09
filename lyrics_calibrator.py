"""Calibreur automatique du décalage des paroles.

Idée : on sait quand les paroles disent que ça chante (heures des lignes, mots
estimés par karaoke.py). On écoute le son qui sort du PC et on repère quand une
voix est présente. Le décalage est le retard qui superpose le mieux les deux.

1. Écoute : le son capté par bpm_source (tap_audio), horodaté. On garde
   l'énergie « voix » (bande 250-3500 Hz, sans les coups de batterie) et on la
   range selon la position de lecture brute du morceau (sans décalage).
2. Comparaison : toutes les 5 s, dès 25 s d'écoute, on essaie les décalages
   proches de celui déjà en place (± 1,5 s) et on mesure la ressemblance
   (corrélation). On ne retient un résultat que s'il est net (score suffisant,
   nettement devant le 2e meilleur) et stable sur deux mesures de suite.
   Le calibreur fait donc du réglage fin. Il ne déplace plus les paroles de
   plusieurs secondes tout seul : sur ± 60 s, la recherche trouvait surtout de
   faux pics (paroles envoyées 30 à 50 s à côté, fausses vitesses qui font
   dériver tout le morceau). L'intro d'un clip se règle à la main, une fois.
3. Décalage manuel : il a toujours le dernier mot.
   - Morceau réglé à la main : le calibreur mesure mais ne touche à rien.
   - Chaque fois qu'un réglage manuel existe à côté d'une mesure auto, l'écart
     (manuel - auto) est noté, par sortie audio (casque Bluetooth, enceintes…).
     La médiane de ces écarts corrige ensuite toutes les mesures auto : si tu
     ajoutes toujours +0,3 s sur le casque, le calibreur le fera tout seul.
   - Si tu corriges à la main un décalage auto, ta correction sert aussi
     d'exemple.

Résultat stocké dans le cache des paroles : offset_source = "auto", plus
auto_offset_raw (mesure brute) et auto_score. Apprentissage dans
lyrics_calibration.json.
"""
import json
import os
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "lyrics_calibration.json"

BIN = 0.05             # résolution de la carte (s)
MAX_SONG = 1200.0      # 20 min max
RATE = 44100
DECIM = 4              # analyse à 11 025 Hz
N_FFT, HOP = 512, 256  # ~23 ms par trame à 11 025 Hz
VOICE_LO, VOICE_HI = 250.0, 3500.0
PERC_MEDIAN = 9        # trames : filtre médian qui retire les coups secs
LAG_MIN, LAG_MAX = -60.0, 60.0
COARSE, FINE = 0.25, 0.05
MIN_COVERAGE = 25.0    # s de lecture écoutée avant la 1re mesure
EVAL_EVERY = 5.0
MIN_SCORE = 0.22       # corrélation minimale
MIN_MARGIN = 0.05      # avance minimale sur le 2e meilleur décalage (à plus de 1 s)
STABLE = 0.2           # deux mesures de suite à moins de 0,2 s
APPLY_DELTA = 0.15     # on ne change le décalage appliqué que pour plus de 0,15 s
BIAS_MAX = 0.6         # écart manuel - auto au-delà : mesure ratée ou autres paroles, pas la latence d'une sortie
BIAS_KEEP = 20
BIAS_MIN = 3           # exemples nécessaires avant de corriger
FEATURE_DELAY = 0.05   # l'analyse place la voix ~50 ms trop tôt (mesuré sur sons de test)
AUTO_MAX_SHIFT = 1.5   # le calibreur ne cherche qu'à ± 1,5 s du décalage en place
EDGE = 0.1             # meilleur décalage collé au bord de la fenêtre : pas un vrai pic
SPEED_LAG_WINDOW = 6.0 # une autre vitesse n'est crue que si son décalage reste à ± 6 s de celui en place
SPEED_MIN_SCORE = 0.30 # et avec un score plus exigeant (beaucoup plus de combinaisons essayées)
MIN_GAIN = 0.05        # un autre décalage doit faire nettement mieux que celui en place, sinon on garde


# ── Apprentissage du décalage manuel ─────────────────────────────────────────

_learn_lock = threading.Lock()


def _load_learning():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {"bias": {}}


def _save_learning(data):
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


def record_bias(device, manual, auto_raw, song=""):
    """Note un exemple « manuel - auto » pour une sortie audio. Renvoie l'écart, ou None s'il est rejeté."""
    diff = float(manual) - float(auto_raw)
    if abs(diff) > BIAS_MAX:
        return None
    with _learn_lock:
        data = _load_learning()
        items = data.setdefault("bias", {}).setdefault(device or "?", [])
        items.append({"diff": round(diff, 3), "song": song, "at": int(time.time())})
        del items[:-BIAS_KEEP]
        _save_learning(data)
    print(f"[CALIB] exemple manuel noté ({device or '?'}) : {diff:+.2f} s")
    return diff


def bias_for(device):
    """Correction apprise pour cette sortie (médiane des exemples), 0 si pas assez d'exemples."""
    data = _load_learning().get("bias", {})
    ok = lambda items: [x["diff"] for x in items if abs(x["diff"]) <= BIAS_MAX]   # anciens exemples trop grands ignorés
    diffs = ok(data.get(device or "?", []))
    if len(diffs) < BIAS_MIN:                       # pas assez pour cette sortie : toutes sorties confondues
        diffs = [d for items in data.values() for d in ok(items)]
    if len(diffs) < BIAS_MIN:
        return 0.0
    return float(np.median(diffs))


# ── Signal attendu (paroles) ─────────────────────────────────────────────────

def expected_voice(lines, bin_s=BIN):
    """1 quand les paroles disent qu'on chante, 0 sinon, lissé sur 0,15 s. Index = heure des paroles / bin_s."""
    import karaoke
    end = 0.0
    spans = []
    for i in range(len(lines)):
        info = karaoke.for_line(lines, i)
        if not info:
            continue
        for _, _, t0, t1 in info["words"]:
            spans.append((t0, t1))
            end = max(end, t1)
    if not spans:
        return None
    arr = np.zeros(int(end / bin_s) + 40, dtype=np.float32)
    for t0, t1 in spans:
        a, b = max(0, int(t0 / bin_s)), max(0, int(t1 / bin_s))
        arr[a:b + 1] = 1.0
    k = max(1, int(0.15 / bin_s))
    return np.convolve(arr, np.ones(k) / k, mode="same")


# ── Signal mesuré (voix dans le son) ─────────────────────────────────────────

_FREQS = np.fft.rfftfreq(N_FFT, d=DECIM / RATE)
_BAND = (_FREQS >= VOICE_LO) & (_FREQS <= VOICE_HI)
_WIN = np.hanning(N_FFT).astype(np.float32)


def voice_energy(samples, times):
    """Énergie « voix » par trame. samples : mono 44,1 kHz ; times : heure de chaque échantillon.

    Renvoie (heures des trames, énergie). Les sons tenus (voix, nappes) restent,
    les attaques brèves (batterie) sont retirées par un filtre médian dans le temps.
    """
    n = len(samples) // DECIM * DECIM
    if n < N_FFT * DECIM:
        return np.empty(0), np.empty(0)
    x = samples[:n].reshape(-1, DECIM).mean(axis=1).astype(np.float32)
    t = times[:n].reshape(-1, DECIM).mean(axis=1)
    frames = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(frames)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * _WIN, axis=1))[:, _BAND]
    if frames >= PERC_MEDIAN:
        pad = PERC_MEDIAN // 2
        padded = np.pad(mag, ((pad, pad), (0, 0)), mode="edge")
        windows = np.lib.stride_tricks.sliding_window_view(padded, PERC_MEDIAN, axis=0)
        mag = np.minimum(mag, np.median(windows, axis=-1))
    energy = np.log1p(mag.sum(axis=1))
    ft = t[idx[:, N_FFT // 2]]
    return ft, energy


def _detrend(values, mask, bins):
    """Retire le niveau de fond (moyenne glissante sur ~3 s) puis centre-réduit, seulement là où on a écouté."""
    k = max(3, int(3.0 / BIN))
    v = np.where(mask, values, 0.0)
    num = np.convolve(v, np.ones(k), mode="same")
    den = np.convolve(mask.astype(float), np.ones(k), mode="same")
    base = np.divide(num, den, out=np.zeros_like(num), where=den > 0)
    out = np.where(mask, values - base, 0.0)
    sel = out[mask]
    if sel.size < 2 or sel.std() < 1e-9:
        return None
    out[mask] = (sel - sel.mean()) / sel.std()
    return out


def _prepare(measured, mask, expected):
    vz = _detrend(measured, mask, BIN)
    if vz is None or expected is None:
        return None
    ez = expected - expected.mean()
    if ez.std() < 1e-9:
        return None
    ez = ez / ez.std()
    ri = np.nonzero(mask)[0]
    return vz, ez, ri, vz[ri]


def _scorer(ez, ri, vals):
    """score(décalage, vitesse) : ressemblance quand position brute = vitesse x heure des paroles + décalage."""
    need = 0.6 * len(ri)
    rt = ri * BIN

    def score(lag, speed=1.0):
        ti = np.rint((rt - lag) / speed / BIN).astype(np.int64)
        ok = (ti >= 0) & (ti < len(ez))
        if ok.sum() < need:
            return -1.0
        # Compare only the overlapping excerpt. Its mean and dynamics can
        # differ substantially from the rest of the track.
        heard = vals[ok]
        predicted = ez[ti[ok]]
        heard = heard - heard.mean()
        predicted = predicted - predicted.mean()
        norm = np.linalg.norm(heard) * np.linalg.norm(predicted)
        if norm < 1e-9:
            return -1.0
        return float(np.dot(heard, predicted) / norm) * (len(heard) / len(vals)) ** 0.5
    return score


def _scan(score, speed, lag_min, lag_max):
    coarse = np.arange(lag_min, lag_max + 1e-9, COARSE)
    sc = np.array([score(l, speed) for l in coarse])
    i = int(np.argmax(sc))
    return coarse, sc, i


def best_lag(measured, mask, expected, lag_min=LAG_MIN, lag_max=LAG_MAX):
    """Décalage (s) qui superpose le mieux mesure (position brute) et paroles, à vitesse normale.

    Renvoie (décalage, score, marge) ou None. décalage = position brute - heure des paroles.
    """
    prep = _prepare(measured, mask, expected)
    if prep is None:
        return None
    _, ez, ri, vals = prep
    score = _scorer(ez, ri, vals)
    coarse, sc, i = _scan(score, 1.0, lag_min, lag_max)
    if sc[i] <= 0:
        return None
    fine = np.arange(coarse[i] - 0.5, coarse[i] + 0.5 + 1e-9, FINE)
    fs = np.array([score(l) for l in fine])
    j = int(np.argmax(fs))
    lag, best = float(fine[j]), float(fs[j])
    far = np.abs(coarse - lag) > 1.0
    second = float(sc[far].max()) if far.any() else -1.0
    return round(float(lag) + FEATURE_DELAY, 2), float(best), float(best - second)


def score_at(measured, mask, expected, lag, speed=1.0):
    """Ressemblance pour un décalage donné (même échelle que best_lag), -1 si pas mesurable."""
    prep = _prepare(measured, mask, expected)
    if prep is None:
        return -1.0
    _, ez, ri, vals = prep
    return _scorer(ez, ri, vals)(lag - FEATURE_DELAY, speed)


SPEED_MIN, SPEED_MAX = 0.76, 1.30   # sped up / nightcore jusqu'à x1,3 ; versions ralenties
SPEED_STEP, SPEED_FINE = 0.02, 0.002
SPEED_GAIN = 0.05                   # la vitesse doit faire nettement mieux que la vitesse normale


def best_speed(measured, mask, expected, normal_score, lag_min=LAG_MIN, lag_max=LAG_MAX):
    """Cherche une version accélérée ou ralentie : (décalage, vitesse, score, marge) ou None.

    vitesse < 1 : le morceau joue plus vite que les paroles (sped up). Ne renvoie un
    résultat que s'il bat nettement la vitesse normale.
    """
    prep = _prepare(measured, mask, expected)
    if prep is None:
        return None
    _, ez, ri, vals = prep
    score = _scorer(ez, ri, vals)
    best = None
    for sp in np.arange(SPEED_MIN, SPEED_MAX + 1e-9, SPEED_STEP):
        if abs(sp - 1.0) < 0.015:
            continue
        coarse, sc, i = _scan(score, sp, lag_min, lag_max)
        if best is None or sc[i] > best[0]:
            far = np.abs(coarse - coarse[i]) > 1.0
            best = (sc[i], sp, coarse[i], float(sc[far].max()) if far.any() else -1.0)
    if best is None or best[0] <= 0:
        return None
    _, sp0, lag0, second = best
    top = (-1.0, sp0, lag0)
    for sp in np.arange(sp0 - SPEED_STEP, sp0 + SPEED_STEP + 1e-9, SPEED_FINE):
        for lag in np.arange(lag0 - 0.5, lag0 + 0.5 + 1e-9, FINE * 2):
            v = score(lag, sp)
            if v > top[0]:
                top = (v, sp, lag)
    sc_best, sp, lag = top
    if sc_best < normal_score + SPEED_GAIN:
        return None
    return round(float(lag) + FEATURE_DELAY, 2), round(float(sp), 4), float(sc_best), float(sc_best - second)


# ── Session d'un morceau ─────────────────────────────────────────────────────

class _Song:
    def __init__(self, key, artist, title, lines, manual, manual_offset, ref=0.0):
        self.key, self.artist, self.title = key, artist, title
        self.lines = lines
        self.manual, self.manual_offset = manual, manual_offset
        self.ref = float(ref or 0.0)   # décalage en place (sans l'écart appris) : on cherche autour
        self.base = self.ref           # décalage mesuré actuellement appliqué : il reste tant qu'un autre n'est pas nettement meilleur
        self.undecided = False         # dernière mesure : pas de quoi départager, décalage en place gardé
        nb = int(MAX_SONG / BIN)
        self.sum = np.zeros(nb, dtype=np.float64)
        self.cnt = np.zeros(nb, dtype=np.int32)
        self.expected = expected_voice(lines)
        self.last_eval = 0.0
        self.evaluated_coverage = 0.0
        self.prev = None          # dernière mesure nette (décalage brut)
        self.raw = None           # mesure retenue (stable)
        self.score = 0.0
        self.applied = None
        self.applied_speed = 1.0
        self.applied_score = 0.0  # score de la mesure appliquée : seule une mesure au moins aussi sûre la remplace
        self.speed = 1.0
        self.speed_tried = float("-inf")
        self.learned = {}         # lignes déjà analysées pour le karaoké
        self.learned_logged = 0
        self.bias_noted = False
        self.status = "écoute"

    def add(self, positions, energy):
        b = (positions / BIN).astype(int)
        ok = (b >= 0) & (b < len(self.sum))
        np.add.at(self.sum, b[ok], energy[ok])
        np.add.at(self.cnt, b[ok], 1)

    def coverage(self):
        return float((self.cnt > 0).sum() * BIN)


class Calibrator:
    def __init__(self):
        self.song = None
        self.pmap = deque(maxlen=4000)     # (heure monotonic, position brute)
        self.pending = []                  # blocs audio pas encore analysés
        self._thread = None
        self._stop = threading.Event()

    # Ce que le reste du code peut lire (dashboard)
    def status(self):
        s = self.song
        if not s:
            return None
        return {"status": s.status, "mode": "mesure seule (réglage manuel)" if s.manual else "auto",
                "measured": s.raw, "score": round(s.score, 3), "applied": s.applied,
                "coverage": round(s.coverage()), "bias": round(bias_for(_device()), 2),
                "speed": round(1 / s.speed, 3) if s.speed else 1.0,
                "karaoke_lines": len(s.learned)}

    def _new_song(self, st):
        import lyrics_source as ls
        key = ls._cache_key(st.get("artist", ""), st.get("title", ""))
        entry = ls._get_disk_cache().get(key, {})
        source = entry.get("offset_source")
        manual = source == "manual"
        aligned = ls.aligned_setting(st.get("artist", ""), st.get("title", ""))
        lines = [(t, txt) for t, txt in (st.get("lines") or []) if t is not None]
        ref = entry.get("offset") if manual else entry.get("auto_offset_raw") if source == "auto" else 0.0
        if aligned:
            # Karaoké aligné : le décalage exact est connu, le calibreur mesure seulement (il apprend l'écart).
            ref = aligned[0]
            self.song = _Song(key, st.get("artist", ""), st.get("title", ""), lines, True, aligned[0], ref)
        else:
            self.song = _Song(key, st.get("artist", ""), st.get("title", ""), lines, manual,
                              entry.get("offset") if manual else None, ref)
        if source == "auto" and entry.get("offset") is not None and not aligned:
            # Déjà calé à une écoute précédente : on repart de là, pas de zéro.
            self.song.applied = float(entry["offset"])
            self.song.applied_score = float(entry.get("auto_score") or 0.0)
            self.song.applied_speed = float(entry.get("speed") or 1.0)
        self.song.sig = ls.lyrics_sig(st.get("lines") or [])
        self.song.source_lines = st["lines"]
        self.pmap.clear()
        self.pending.clear()
        if self.song.expected is None:
            self.song.status = "paroles sans heures"

    def _sample_position(self, st):
        rp, pt = st.get("raw_position"), st.get("position_t")
        if rp is None or pt is None or not st.get("playing"):
            return
        if not self.pmap or pt > self.pmap[-1][0]:
            if self.pmap:
                prev_t, prev_pos = self.pmap[-1]
                elapsed = pt - prev_t
                if elapsed > 1.0 or abs(rp - prev_pos - elapsed) > 0.4:
                    self.pmap.clear()
                    self.pending.clear()
            self.pmap.append((pt, float(rp)))

    def _process_audio(self):
        import bpm_source
        self.pending += bpm_source.tap_audio()
        total = sum(len(b) for _, b in self.pending)
        if total < RATE * 2 or len(self.pmap) < 2:       # analyse par paquets de 2 s
            if len(self.pmap) < 2:
                self.pending.clear()
            return
        times = np.concatenate([t_end - (len(b) - np.arange(len(b))) / RATE for t_end, b in self.pending])
        samples = np.concatenate([b for _, b in self.pending]).astype(np.float32)
        self.pending.clear()
        ft, en = voice_energy(samples, times)
        if not len(ft):
            return
        pm = np.array(self.pmap)
        inside = (ft >= pm[0, 0]) & (ft <= pm[-1, 0] + 0.3)   # trames dont on connaît la position
        if not inside.any():
            return
        pos = np.interp(ft[inside], pm[:, 0], pm[:, 1])
        # au-delà du dernier relevé : on prolonge au rythme réel
        late = ft[inside] > pm[-1, 0]
        pos[late] = pm[-1, 1] + (ft[inside][late] - pm[-1, 0])
        self.song.add(pos, en[inside])

    def _evaluate(self, now=None):
        now = time.monotonic() if now is None else now
        s = self.song
        coverage = s.coverage()
        if (s.expected is None or coverage < MIN_COVERAGE
                or coverage - s.evaluated_coverage < 3.0):
            return
        s.evaluated_coverage = coverage
        mask = s.cnt > 0
        measured = np.divide(s.sum, s.cnt, out=np.zeros_like(s.sum), where=mask)
        lo, hi = s.ref - AUTO_MAX_SHIFT, s.ref + AUTO_MAX_SHIFT
        res = best_lag(measured, mask, s.expected, lo, hi)
        if res and not lo + EDGE <= res[0] - FEATURE_DELAY <= hi - EDGE:
            res = None                              # le mieux est au bord : le vrai décalage est ailleurs, on ne touche à rien
        lag, score, margin = res if res else (None, -1.0, 0.0)
        speed = 1.0
        clean = res is not None and score >= MIN_SCORE and margin >= MIN_MARGIN
        # Pas net à vitesse normale (ou déjà trouvé accéléré) : on essaie d'autres vitesses,
        # pas plus d'une fois toutes les 15 s (c'est le calcul le plus lourd).
        tried = False
        if (not clean or s.speed != 1.0) and s.coverage() >= 45 and now - s.speed_tried >= 15:
            s.speed_tried, tried = now, True
            fast = best_speed(measured, mask, s.expected, max(score, 0.0),
                              s.ref - SPEED_LAG_WINDOW, s.ref + SPEED_LAG_WINDOW)
            if fast and fast[2] >= SPEED_MIN_SCORE and fast[3] >= MIN_MARGIN:
                lag, speed, score, margin = fast
                clean = True
        if not clean and not tried and s.prev is not None and s.prev[1] != 1.0:
            return                                  # vitesse en cours de confirmation : on attend le prochain essai
        if not clean:
            s.status = "pas net" if res is None else f"pas net (score {score:.2f})"
            s.prev = None
            return
        s.undecided = False
        if speed == 1.0 and s.speed == 1.0 and abs(lag - s.base) > APPLY_DELTA:
            # Le pic de ressemblance est large : à quelques dixièmes près, deux décalages se valent.
            # Sans gain net, on garde celui en place au lieu de promener les paroles d'une écoute à l'autre.
            here = score_at(measured, mask, s.expected, s.base)
            if score - here < MIN_GAIN:
                lag, score, s.undecided = s.base, max(here, 0.0), True
        stable = s.prev is not None and abs(lag - s.prev[0]) <= STABLE and abs(speed - s.prev[1]) <= 0.006
        s.prev = (lag, speed)
        if not stable:
            s.status = "à confirmer"
            return
        s.raw, s.score, s.speed, s.base = lag, score, speed, lag
        self._use(lag, score, speed)
        try:
            self._learn_lines(measured, mask, lag, speed)
        except Exception as e:
            print(f"[CALIB] apprentissage karaoké : {type(e).__name__}: {e}")

    def _use(self, lag, score, speed=1.0):
        import lyrics_source as ls
        s = self.song
        device = _device()
        if s.manual:
            s.status = "mesuré (réglage manuel gardé)"
            ls.note_auto_offset(s.artist, s.title, lag, score)
            if abs(speed - 1.0) > 0.01 and s.applied_speed != speed:
                ls.set_auto_offset(s.artist, s.title, s.manual_offset or 0.0, lag, score, speed=speed)
                s.applied_speed = speed
            if not s.bias_noted and s.manual_offset is not None and not s.undecided:
                record_bias(device, s.manual_offset, lag, f"{s.artist} - {s.title}")
                s.bias_noted = True
            return
        final = round(lag + bias_for(device), 2)
        s.status = "calé"
        if s.applied is None or abs(final - s.applied) > APPLY_DELTA or s.applied_speed != speed:
            if s.applied is not None and score < s.applied_score:
                return                                  # mesure moins sûre que celle déjà appliquée : on garde
            if ls.set_auto_offset(s.artist, s.title, final, lag, score, speed=speed):
                extra = f", vitesse x{1 / speed:.3f}" if abs(speed - 1.0) > 0.01 else ""
                print(f"[CALIB] {s.artist} - {s.title} : décalage auto {final:+.2f} s "
                      f"(mesure {lag:+.2f}, score {score:.2f}{extra})")
                s.applied, s.applied_speed, s.applied_score = final, speed, score
            else:                                       # réglé à la main entre-temps
                s.manual = True

    def _learn_lines(self, measured, mask, lag, speed):
        """Karaoké calé sur la vraie voix : pour chaque ligne déjà entendue, repère quand la voix
        commence et finit, et cale les limites des mots sur les creux de la voix.

        Mémorisé dans le cache des paroles : dès cette écoute, le rythme moyen de chant du
        morceau sert aux lignes suivantes ; aux écoutes suivantes, chaque ligne est calée.
        """
        import karaoke
        import lyrics_source as ls
        s = self.song
        if ls.aligned_for(s.lines, s.artist, s.title):
            return
        vz = _detrend(measured, mask, BIN)
        if vz is None:
            return
        env = np.convolve(vz, np.ones(2) / 2, mode="same")
        rb = lambda tt: int(round((speed * tt + lag - FEATURE_DELAY) / BIN))
        t_of = lambda j: (j * BIN + FEATURE_DELAY - lag) / speed
        new = 0
        for i, (t, txt) in enumerate(s.lines):
            if i in s.learned or not str(txt).strip() or karaoke.WORD_TAG.search(txt):
                continue
            t_next = s.lines[i + 1][0] if i + 1 < len(s.lines) else t + 6.0
            a, b = rb(t - 0.4), rb(min(t_next, t + 12.0))
            if a < 0 or b >= len(mask) or b - a < 6 or mask[a:b].mean() < 0.8:
                continue                                    # pas encore (entièrement) entendue
            seg = env[a:b]
            voiced = (seg > 0.3) & mask[a:b]
            idx = np.nonzero(voiced)[0]
            if len(idx) < 4:
                continue
            start, end = t_of(a + idx[0]), t_of(a + idx[-1] + 1)
            if start > t + 1.5 or end - start < 0.25 or voiced[idx[0]:idx[-1] + 1].mean() < 0.4:
                continue                                    # pas clair : on garde l'estimation
            text, words, _ = karaoke.line_words(txt, start, None)
            parts = [(w[0], w[1], text[w[0]:w[1]]) for w in words]
            spread = karaoke._spread(parts, start, end)
            bounds = []
            level = float(seg[idx[0]:idx[-1] + 1].mean())
            for w in spread[:-1]:
                bt = w[3]
                lo, hi = rb(bt - 0.15) - a, rb(bt + 0.15) - a
                lo, hi = max(lo, 0), min(hi, len(seg) - 1)
                if hi > lo:
                    j = lo + int(np.argmin(seg[lo:hi + 1]))
                    if seg[j] < level - 0.5:                # vrai creux entre deux mots
                        bt = t_of(a + j)
                prev = bounds[-1] if bounds else start
                bounds.append(round(min(max(bt, prev + 0.08), end - 0.08), 3))
            s.learned[i] = [round(start, 3), round(end, 3), bounds]
            new += 1
        if not new:
            return
        rates = [(v[1] - v[0]) / max(1, len(str(s.lines[k][1]))) for k, v in s.learned.items()]
        rate = float(np.median(rates)) if len(rates) >= 3 else None
        ls.set_karaoke_learned(s.artist, s.title, s.sig, s.learned, rate)
        if len(s.learned) - s.learned_logged >= 10 or not s.learned_logged:
            s.learned_logged = len(s.learned)
            print(f"[CALIB] karaoké : {len(s.learned)} lignes calées sur la voix"
                  + (f", {rate:.3f} s/caractère" if rate else ""))

    def note_aligned(self, artist, title, offset):
        """Un alignement vient de fixer le décalage : même chose qu'un réglage à la main, en exact."""
        self.note_manual(artist, title, offset)

    def note_manual(self, artist, title, offset):
        """Appelé quand tu changes le décalage à la main : ta correction devient un exemple."""
        import lyrics_source as ls
        s = self.song
        key = ls._cache_key(artist, title)
        raw = s.raw if s and s.key == key else ls._get_disk_cache().get(key, {}).get("auto_offset_raw")
        if s and s.key == key:
            s.manual, s.manual_offset = True, offset
            if abs(offset - s.ref) > 0.01:              # on cherche maintenant autour du nouveau réglage
                s.ref, s.base, s.prev = float(offset), float(offset), None
        if raw is not None and not (s and s.key == key and s.bias_noted):
            if record_bias(_device(), offset, raw, f"{artist} - {title}") is not None and s and s.key == key:
                s.bias_noted = True

    def note_auto(self, artist, title, offset):
        """Le réglage manuel a été retiré : le calibreur reprend la main sur ce morceau."""
        import lyrics_source as ls
        s = self.song
        if s and s.key == ls._cache_key(artist, title):
            s.manual, s.manual_offset, s.applied = False, None, offset
            s.bias_noted = False
            s.applied_score = 0.0
            s.ref = s.base = float(offset) if offset is not None else 0.0
            s.prev = None

    def tick(self, now):
        import lyrics_source as ls
        st = ls.get_state(timed_lines=True)
        if not st or not st.get("has_sync") or not st.get("lines"):
            self.song = None
            self.pending.clear()
            return
        key = ls._cache_key(st.get("artist", ""), st.get("title", ""))
        if not self.song or self.song.key != key or self.song.source_lines is not st["lines"]:
            self._new_song(st)
        if not st.get("playing") or st.get("raw_position") is None:
            self.pmap.clear()
            self.pending.clear()
            return
        self._sample_position(st)
        self._process_audio()
        if now - self.song.last_eval >= EVAL_EVERY:
            self.song.last_eval = now
            self._evaluate(now)

    def run(self):
        while not self._stop.wait(0.1):
            try:
                self.tick(time.monotonic())
            except Exception as e:
                print(f"[CALIB] erreur : {type(e).__name__}: {e}")
                time.sleep(2)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self.run, daemon=True, name="lyrics-calib")
            self._thread.start()


def _device():
    try:
        import bpm_source
        return bpm_source.capture_device() or "?"
    except Exception:
        return "?"


calibrator = Calibrator()


def start():
    calibrator.start()
