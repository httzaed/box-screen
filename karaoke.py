"""Paroles karaoké : quand chaque mot de la ligne en cours est chanté.

Deux cas :
1. Paroles « enrichies » (quelques-unes sur LRCLIB) : chaque mot a son heure,
   écrite dans la ligne sous la forme <mm:ss.xx>. On s'en sert telle quelle.
2. Cas courant, une heure par ligne seulement : on estime. La ligne est
   chantée à partir de son heure, pendant environ 0,1 s par caractère (mesure
   sur le cache : médiane 0,08 s, trois quarts des lignes sous 0,115 s), sans
   déborder sur la ligne suivante. Le temps est partagé entre les mots selon
   leur nombre de syllabes.

Les heures sont dans la même échelle que celles des lignes (position déjà
corrigée par le décalage calibré).
"""
import re

WORD_TAG = re.compile(r"\s*<(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?>\s*")
_VOWELS = re.compile(r"[aeiouyàâäéèêëîïôöùûüœæáíóúãõåø]+", re.IGNORECASE)
_SPACES = re.compile(r"\s+")

SEC_PER_CHAR = 0.10   # durée chantée estimée par caractère
MIN_SUNG = 0.5        # une ligne courte dure au moins 0,5 s
SAFETY = 0.92         # on finit un peu avant la ligne suivante
DEFAULT_GAP = 4.0     # dernière ligne : temps disponible supposé


def strip_tags(text):
    """Texte affichable : sans les heures de mots <mm:ss.xx>."""
    if not text or "<" not in text:
        return text
    return _SPACES.sub(" ", WORD_TAG.sub(" ", text)).strip()


def _tag_time(m):
    frac = m.group(3) or "0"
    return int(m.group(1)) * 60 + int(m.group(2)) + int(frac) / (10 ** len(frac))


def _syllables(word):
    return max(1, len(_VOWELS.findall(word)))


def _spread(words, t0, t1):
    """Partage [t0, t1] entre les mots selon leurs syllabes. words = [(début, fin, mot)]."""
    weights = [_syllables(w) + 0.5 for _, _, w in words]
    total = sum(weights) or 1.0
    out, t = [], t0
    for (cs, ce, _), wgt in zip(words, weights):
        dt = (t1 - t0) * wgt / total
        out.append([cs, ce, round(t, 3), round(t + dt, 3)])
        t += dt
    return out


def line_words(raw_text, start, next_start=None):
    """Découpe une ligne en mots minutés.

    Renvoie (texte affiché, mots, fin) où mots = [[car_début, car_fin, t_début, t_fin], ...]
    (positions de caractères dans le texte affiché). Mots vides si la ligne n'a pas d'heure.
    """
    raw_text = raw_text or ""
    if start is None:
        return strip_tags(raw_text), [], None
    avail = (next_start - start) if next_start is not None and next_start > start else DEFAULT_GAP

    tags = list(WORD_TAG.finditer(raw_text))
    if tags:
        # Morceaux : avant la 1re balise (commence à l'heure de la ligne), puis un par balise
        pieces, pos, t = [], 0, start
        for m in tags:
            pieces.append((raw_text[pos:m.start()], t))
            t, pos = _tag_time(m), m.end()
        pieces.append((raw_text[pos:], t))
        text, words = "", []
        timed = [(p.strip(), pt) for p, pt in pieces if p.strip()]
        for i, (piece, pt) in enumerate(timed):
            if text:
                text += " "
            base = len(text)
            text += piece
            if i + 1 < len(timed):
                end = timed[i + 1][1]
            else:
                end = min(start + avail * SAFETY, pt + max(MIN_SUNG, len(piece) * SEC_PER_CHAR))
            end = max(end, pt + 0.05)
            parts = [(base + m.start(), base + m.end(), m.group()) for m in re.finditer(r"\S+", piece)]
            words += _spread(parts, pt, end)
        return text, words, (words[-1][3] if words else None)

    text = _SPACES.sub(" ", raw_text).strip()
    parts = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]
    if not parts:
        return text, [], None
    sung = min(avail * SAFETY, max(MIN_SUNG, len(text) * SEC_PER_CHAR))
    words = _spread(parts, start, start + sung)
    return text, words, words[-1][3]


def progress(words, pos):
    """Avancée dans la ligne, en caractères (nombre à virgule) : 0 = rien chanté."""
    if not words or pos is None:
        return 0.0
    done = 0.0
    for cs, ce, t0, t1 in words:
        if pos < t0:
            return done
        if pos < t1:
            return cs + (ce - cs) * (pos - t0) / max(t1 - t0, 1e-3)
        done = float(ce)
    return done


def _knots(words):
    """Points (heure, caractère) aux limites des mots. Les espaces sont traversés pendant le mot d'avant."""
    xs, ys = [float(words[0][2])], [float(words[0][0])]
    for i, (cs, ce, t0, t1) in enumerate(words):
        if i:
            if t0 - xs[-1] > 1e-3:
                xs.append(float(t0))
                ys.append(float(cs))
            else:
                ys[-1] = float(cs)
        if t1 - xs[-1] > 1e-3:
            xs.append(float(t1))
            ys.append(float(ce))
        else:
            ys[-1] = float(ce)
    return xs, ys


def smooth_progress(words, pos):
    """Comme progress(), mais sans à-coups : la vitesse change en douceur d'un mot à l'autre
    (courbe d'Hermite monotone), démarre et finit doucement. Même calcul côté dashboard (JS)."""
    if not words or pos is None:
        return 0.0
    xs, ys = _knots(words)
    if pos <= xs[0]:
        return 0.0
    if pos >= xs[-1]:
        return ys[-1]
    n = len(xs)
    h = [xs[k + 1] - xs[k] for k in range(n - 1)]
    d = [(ys[k + 1] - ys[k]) / h[k] for k in range(n - 1)]
    m = [0.0] * n                                   # pentes : 0 aux bouts (départ et arrivée en douceur)
    for k in range(1, n - 1):
        if d[k - 1] > 0 and d[k] > 0:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    k = 0
    while k < n - 2 and pos > xs[k + 1]:
        k += 1
    t = (pos - xs[k]) / h[k]
    t2, t3 = t * t, t * t * t
    return ((2 * t3 - 3 * t2 + 1) * ys[k] + (t3 - 2 * t2 + t) * h[k] * m[k]
            + (-2 * t3 + 3 * t2) * ys[k + 1] + (t3 - t2) * h[k] * m[k + 1])


class SmoothClock:
    """Horloge d'affichage sans sauts.

    La position reçue est recalée par à-coups (l'extension YouTube l'envoie environ
    une fois par seconde). On avance à vitesse réelle et on rattrape l'écart en douceur
    (15 % par image) ; au-delà de 0,4 s d'écart (saut dans le morceau), on se recale d'un coup.
    """
    SNAP = 0.4
    CATCH_UP = 0.15

    def __init__(self):
        self.pos = None
        self.at = None

    def update(self, target, now, playing):
        if target is None:
            self.pos = None
            return None
        if self.pos is None or self.at is None:
            self.pos, self.at = target, now
            return target
        predicted = self.pos + ((now - self.at) if playing else 0.0)
        err = target - predicted
        self.pos = target if abs(err) > self.SNAP else predicted + err * self.CATCH_UP
        self.at = now
        return self.pos


def _learned_words(raw_text, start, nxt, idx, learned):
    """Mots calés sur la voix (appris par lyrics_calibrator), ou None."""
    if not learned or WORD_TAG.search(raw_text or ""):
        return None
    text = _SPACES.sub(" ", raw_text or "").strip()
    parts = [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]
    if not parts:
        return None
    line = (learned.get("lines") or {}).get(str(idx))
    if line:
        s0, s1, bounds = line
        if bounds and len(bounds) == len(parts) - 1:
            times = [s0] + list(bounds) + [s1]
            words = [[cs, ce, round(times[i], 3), round(times[i + 1], 3)] for i, (cs, ce, _) in enumerate(parts)]
        else:
            words = _spread(parts, s0, s1)
        return text, words, words[-1][3]
    rate = learned.get("rate")
    if rate and start is not None:                   # rythme de chant appris sur ce morceau
        avail = (nxt - start) if nxt is not None and nxt > start else DEFAULT_GAP
        words = _spread(parts, start, start + min(avail * SAFETY, max(MIN_SUNG, len(text) * rate)))
        return text, words, words[-1][3]
    return None


def for_line(lines, idx, learned=None, aligned=None):
    """Infos karaoké de la ligne idx d'une liste [(heure, texte brut), ...].

    learned : ce que lyrics_calibrator a appris sur la voix de ce morceau (facultatif)."""
    if not lines or not 0 <= idx < len(lines):
        return None
    start, raw = lines[idx][0], lines[idx][1]
    nxt = None
    for j in range(idx + 1, len(lines)):
        if lines[j][0] is not None:
            nxt = lines[j][0]
            break
    if aligned:
        words = aligned.get("lines", {}).get(str(idx))
        if words:
            return {"text": " ".join(strip_tags(raw).split()), "start": start, "end": words[-1][3],
                    "words": words, "exact": True, "aligned": True}
    got = _learned_words(raw, start, nxt, idx, learned) if start is not None else None
    if got:
        text, words, end = got
        return {"text": text, "start": start, "end": end, "words": words, "exact": False, "learned": True}
    text, words, end = line_words(raw, start, nxt)
    if not words:
        return None
    return {"text": text, "start": start, "end": end, "words": words,
            "exact": bool(WORD_TAG.search(raw or ""))}
