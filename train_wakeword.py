"""Entraîne le mot de réveil « Phospho » : écrit models/phospho_wake.npz (la tête lue par phospho_wake.py).

Dans l'atelier IA (une fois « py -3.12 ia_setup.py voix » passé) :
    .phospho-ia\\Scripts\\python.exe train_wakeword.py

D'où viennent les exemples :
  - « Phospho » dit par les voix Piper de models/piper (tom, siwis), à plusieurs vitesses et hauteurs ;
  - tes propres enregistrements, s'il y en a (voice_worker.py --exemples) : models/phospho_exemples/oui_*.wav
    (« Phospho ») et non_*.wav (phrases sans « Phospho »). Ce sont eux qui comptent le plus pour ta voix ;
  - pour ce qui ne doit PAS réveiller : des phrases ordinaires, des mots proches (photo, Phoenix, fosse…),
    des bouts de « Phospho » coupé, du bruit, de la musique synthétique, du brouhaha.
    « Phosphore » n'en fait pas partie : il se prononce presque pareil, et Whisper l'accepte comme réveil.
Chaque extrait est mélangé à un fond (bruit, musique, voix), avec écho et égaliseur au hasard.

Vrais exemples de ta chambre (5 décembre), utilisés tels quels, sans mélange ni déformation :
  - models/empreintes/oui.f16 et non.f16 : les empreintes gardées à chaque réveil confirmé ou refusé ;
  - models/phospho_exemples/non_auto_*.wav et non_lot*.wav : les sons des faux réveils (musique, bruit).
Les 20 % les plus récents servent de test : le tableau « vrais réveils » dit combien de tes « Phospho »
passeraient et combien des faux réveils récents passeraient encore, pour chaque seuil.
Les faux réveils comptés ici sont ceux du détecteur seul : chaque réveil est ensuite vérifié en silence par
Whisper (il doit entendre « Phospho »), et un faux réveil ne fait rien bouger. On vise donc surtout à
reconnaître le mot.

La synthèse des voix est gardée dans models/wake_cache.npz : relancer après de nouveaux enregistrements
prend quelques minutes au lieu d'une demi-heure (--sans-cache pour tout refaire).

À la fin : le taux de « Phospho » reconnus et le nombre de faux réveils par heure sur 30 min de son
sans « Phospho », et le seuil retenu (enregistré dans le .npz). Durée : quelques minutes.
"""
import argparse
import os
import time
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

import phospho_wake as pw

ROOT = Path(__file__).resolve().parent
RATE = pw.RATE
MIN_THRESHOLD = 0.5      # en dessous, le détecteur réveille Whisper pour un rien
MAX_CHECKS = 120         # vérifications Whisper par heure acceptées sur le test (parole continue)
REAL_POS_WEIGHT = 5.0    # un vrai « Phospho » de ta chambre compte comme 5 synthétiques
REAL_NEG_WEIGHT = 4.0    # un vrai faux réveil compte un peu plus qu'un négatif synthétique (3)
REAL_TEST = 0.2          # part la plus récente des vrais exemples gardée pour le test
L = int(pw.CLIP * RATE)

WAKE_TEXTS = ["Phospho", "Phospho !", "Phospho ?", "Phospho.", "Phospho,", "Phospho…", "Fosfo !",
              "Hé Phospho", "Hé, Phospho !", "Eh Phospho", "Hey Phospho", "Dis Phospho", "Oh Phospho",
              "Allô Phospho ?", "Phospho ! Phospho !"]
CONFUSABLES = ["photo", "fosse", "fossé", "fossile", "Phoenix", "Fokus",
               "faux", "fausse photo", "Sophie", "Spotify", "fiasco", "Fosco", "Bosco", "bof", "pos", "Pho",
               "fosse aux lions", "faut faire", "fils", "Sophia", "photos", "fausse", "Picasso", "presto",
               "Esposito", "Alfonso", "Fortnite", "Fade", "Sova", "Astra", "Omen", "Phoenix arrive",
               "mon pote Fred", "pas faux", "trop fort", "transfo", "info", "logo", "vidéo", "Toto", "Coco",
               "costaud", "fiasco total", "Fausto", "folklo", "foot", "salut", "allô"]
SUBJECTS = ["je", "tu", "on", "il", "elle", "mon pote", "la team", "l'équipe adverse", "Sage", "Jett", "ma mère",
            "le prof", "Diego", "Lucho", "personne", "tout le monde"]
VERBS = ["joue", "regarde", "écoute", "prépare", "lance", "coupe", "monte", "ferme", "ouvre", "retourne",
         "attend", "cherche", "trouve", "perd", "gagne", "répète", "explique", "envoie", "rate", "plante"]
OBJECTS = ["la spike", "le son", "la vidéo", "le montage", "une partie", "les paroles", "le dashboard",
           "le boîtier", "la musique", "un café", "le script", "la miniature", "les sous-titres", "Valorant",
           "la map", "le rang", "les RR", "une photo", "la playlist", "le clavier", "les LED",
           "le micro", "TikTok", "le live", "un message", "la réunion", "le tournage", "l'interview"]
ENDS = ["", " ce soir", " demain", " maintenant", " encore", " direct", " tranquille", " vite fait",
        " sur Ascent", " en B", " au mid", " avant minuit", " avec moi", " pour rien"]
FIXED = ["C'est quoi ce son ?", "Quelle heure il est ?", "Mets les paroles.", "Cache-toi.", "Reviens.",
         "Ils sont trois en B, je répète, trois en B.", "Rotate, rotate !", "Bien joué la team.",
         "J'ai plus de balles.", "Spike posée sur A.", "Il est low, il est low !", "Nice one.",
         "Allez on se concentre.", "J'achète ou je save ?", "Faut qu'on parle du script.",
         "Envoie-moi la photo.", "La photo est floue.", "Phoenix flash mid.",
         "Ouais, ouais, je sais.", "Attends deux secondes.", "Tu m'entends ?", "Coupe le micro.",
         "On fait une pause ?", "Ça tourne ?", "Moteur, action.", "Bon, on reprend.", "Merci beaucoup.",
         "Je reviens dans cinq minutes.", "Il fait trop chaud ici.", "La vidéo a fait un million de vues.",
         "Abonnez-vous à Sans Transition.", "Le lien est en description.", "Oh non, pas encore.",
         "Baby I need you tonight.", "I don't wanna go home.", "Yeah, yeah, let's go.", "Dímelo, baby.",
         "Na na na na na.", "Oh oh oh, eh eh.", "Fais-le, fais-le !", "C'est fou ça.", "Trop bien."]


def sentences(rng, n):
    out = list(FIXED) + [f"{c}." for c in CONFUSABLES] + [f"Regarde, {c} !" for c in CONFUSABLES[:20]]
    while len(out) < n:
        s = f"{rng.choice(SUBJECTS)} {rng.choice(VERBS)} {rng.choice(OBJECTS)}{rng.choice(ENDS)}"
        out.append(s[0].upper() + s[1:] + rng.choice([".", " !", " ?", ","]))
    return out


# ── Son ─────────────────────────────────────────────────────────────────────

def trim(x, thresh=0.02):
    """Coupe les silences au début et à la fin (seuil sur l'enveloppe par 10 ms)."""
    if not len(x):
        return x
    frames = np.sqrt(np.convolve(x ** 2, np.ones(160) / 160, mode="same"))
    loud = np.where(frames > thresh * max(frames.max(), 1e-6))[0]
    if not len(loud):
        return x[:0]
    return x[max(0, loud[0] - 160):loud[-1] + 160]


class Voices:
    def __init__(self, folder):
        from piper import PiperVoice
        self.voices = [PiperVoice.load(str(p)) for p in sorted(Path(folder).glob("*.onnx"))
                       if p.with_suffix(".onnx.json").is_file()]
        if not self.voices:
            raise SystemExit(f"Aucune voix Piper dans {folder}")

    def say(self, text, rng, voice=None):
        from piper import SynthesisConfig
        v = self.voices[voice if voice is not None else rng.integers(len(self.voices))]
        cfg = SynthesisConfig(length_scale=float(rng.uniform(0.75, 1.35)), noise_scale=float(rng.uniform(0.3, 1.0)),
                              noise_w_scale=float(rng.uniform(0.4, 1.1)))
        chunks = list(v.synthesize(text, syn_config=cfg))
        audio = np.concatenate([c.audio_float_array for c in chunks]) if chunks else np.zeros(0, np.float32)
        sr = v.config.sample_rate
        g = np.gcd(sr, RATE)
        return trim(resample_poly(audio, RATE // g, sr // g).astype(np.float32))


def read_wav(path):
    with wave.open(str(path)) as w:
        sr, n, ch, width = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        data = np.frombuffer(w.readframes(n), {2: np.int16, 4: np.int32}[width]).astype(np.float32)
    data = data.reshape(-1, ch).mean(1) / (32768.0 if width == 2 else 2 ** 31)
    if sr != RATE:
        g = np.gcd(sr, RATE)
        data = resample_poly(data, RATE // g, sr // g)
    return trim(data.astype(np.float32))


def speaker(x, rng):
    """Autre « voix » : plus aiguë ou plus grave (et un peu plus rapide ou lente)."""
    r = rng.uniform(0.86, 1.15)
    up, down = int(round(r * 100)), 100
    return resample_poly(x, down, up).astype(np.float32)


def reverb(x, rng):
    rt = rng.uniform(0.08, 0.6)
    n = int(rt * RATE)
    t = np.arange(n) / RATE
    ir = rng.normal(0, 1, n) * np.exp(-6.9 * t / rt)
    ir[0] = rng.uniform(3, 12)
    ir /= np.abs(ir).sum() ** 0.5 * 4
    y = fftconvolve(x, ir)[:len(x) + n // 2]
    return (y / (np.abs(y).max() + 1e-6) * np.abs(x).max()).astype(np.float32)


def colour(x, rng):
    if rng.random() < 0.5:
        sos = butter(2, rng.uniform(2500, 7000), fs=RATE, btype="lowpass", output="sos")
        x = sosfilt(sos, x)
    if rng.random() < 0.5:
        sos = butter(2, rng.uniform(80, 350), fs=RATE, btype="highpass", output="sos")
        x = sosfilt(sos, x)
    return x.astype(np.float32)


def noise(n, rng):
    kind = rng.integers(3)
    w = rng.normal(0, 1, n)
    if kind == 1:                                     # rose
        f = np.fft.rfft(w)
        f /= np.sqrt(np.arange(1, len(f) + 1))
        w = np.fft.irfft(f, n)
    elif kind == 2:                                   # brun
        w = np.cumsum(w)
        w -= np.convolve(w, np.ones(400) / 400, mode="same")
    return (w / (np.abs(w).max() + 1e-6)).astype(np.float32)


def music(n, rng):
    """Musique synthétique : accords, basse et grosse caisse au tempo."""
    t = np.arange(n) / RATE
    bpm = rng.uniform(70, 160)
    beat = 60 / bpm
    out = np.zeros(n)
    root = rng.uniform(110, 330)
    for k, ratio in enumerate((1, 1.26, 1.5, 2)[:rng.integers(2, 5)]):
        out += np.sin(2 * np.pi * root * ratio * t + rng.uniform(0, 6)) * (0.6 / (k + 1))
    out += 0.8 * np.sin(2 * np.pi * root / 2 * t) * (np.sin(2 * np.pi * t / beat) > 0)
    phase = (t % beat) / beat
    out += 1.5 * np.sin(2 * np.pi * 55 * t) * np.exp(-phase * 25)
    if rng.random() < 0.5:
        out += 0.4 * rng.normal(0, 1, n) * np.exp(-((t + beat / 2) % beat) / beat * 40)
    return (out / (np.abs(out).max() + 1e-6)).astype(np.float32)


def place(dst, src, end):
    """Copie src dans dst pour qu'il finisse à l'indice end (coupé s'il dépasse)."""
    start = end - len(src)
    a, b = max(0, start), min(len(dst), end)
    if b > a:
        dst[a:b] += src[a - start:b - start]


def db(x):
    return 10 ** (x / 20)


# ── Extraits ────────────────────────────────────────────────────────────────

class Maker:
    def __init__(self, wake, near, speech, rng):
        self.wake, self.near, self.speech, self.rng = wake, near, speech, rng

    def background(self):
        rng = self.rng
        bg = np.zeros(L, np.float32)
        kind = rng.choice(["calme", "bruit", "musique", "voix", "mix"], p=[0.25, 0.2, 0.25, 0.15, 0.15])
        if kind in ("bruit", "mix"):
            bg += noise(L, rng) * db(rng.uniform(-50, -25))
        if kind in ("musique", "mix"):
            bg += music(L, rng) * db(rng.uniform(-40, -15))
        if kind in ("voix", "mix"):
            for _ in range(rng.integers(1, 4)):
                s = self.speech[rng.integers(len(self.speech))]
                place(bg, s * db(rng.uniform(-40, -20)), int(rng.integers(len(s) // 2, L + len(s))))
        bg += rng.normal(0, db(rng.uniform(-75, -55)), L).astype(np.float32)        # souffle du micro
        return bg

    def voice(self, x):
        rng = self.rng
        if rng.random() < 0.6:
            x = speaker(x, rng)
        if rng.random() < 0.5:
            x = reverb(x, rng)
        x = colour(x, rng)
        return x / (np.abs(x).max() + 1e-6)

    def finish(self, fg, bg):
        rng = self.rng
        level = db(rng.uniform(-28, -3))
        y = bg + fg * level
        if rng.random() < 0.1:
            y = np.clip(y * rng.uniform(1.5, 4), -1, 1)                                # saturation
        return np.clip(y, -1, 1).astype(np.float32)

    def positive(self, own=None):
        rng = self.rng
        bg = self.background()
        fg = np.zeros(L, np.float32)
        src = own if own is not None else self.wake
        w = self.voice(src[rng.integers(len(src))])
        end = L - int(rng.uniform(0.0, 0.28) * RATE)
        place(fg, w, end)
        if rng.random() < 0.35:                         # une phrase qui suit (« Phospho, c'est quoi ce son »)
            s = self.voice(self.speech[rng.integers(len(self.speech))])
            place(fg, s * rng.uniform(0.5, 1), end + int(rng.uniform(0.05, 0.3) * RATE) + len(s))
        if rng.random() < 0.3:                          # quelque chose avant
            s = self.voice(self.speech[rng.integers(len(self.speech))])
            place(fg, s * rng.uniform(0.4, 1), end - len(w) - int(rng.uniform(0.1, 0.6) * RATE))
        return self.finish(fg, bg)

    def negative(self, own=None):
        rng = self.rng
        bg = self.background()
        fg = np.zeros(L, np.float32)
        kind = rng.choice(["phrase", "proche", "coupe", "rien", "perso"], p=[0.45, 0.25, 0.12, 0.08, 0.10])
        if kind == "perso" and not own:
            kind = "phrase"
        if kind == "phrase":
            s = self.voice(self.speech[rng.integers(len(self.speech))])
            place(fg, s, int(rng.integers(L // 3, L + len(s) // 2)))
        elif kind == "proche":
            s = self.voice(self.near[rng.integers(len(self.near))])
            place(fg, s, L - int(rng.uniform(0.0, 0.4) * RATE))
        elif kind == "coupe":                           # « Phos… » : un bout du mot seulement
            w = self.wake[rng.integers(len(self.wake))]
            part = w[:int(len(w) * rng.uniform(0.3, 0.6))] if rng.random() < 0.7 else w[int(len(w) * rng.uniform(0.45, 0.7)):]
            place(fg, self.voice(part), L - int(rng.uniform(0.0, 0.3) * RATE))
        elif kind == "perso":
            s = self.voice(own[rng.integers(len(own))])
            place(fg, s, int(rng.integers(L // 3, L + len(s) // 2)))
        return self.finish(fg, bg)


class _LazyVoices:
    """Ne charge les voix Piper (1,4 Go) que si le cache ne suffit pas."""

    def __init__(self, folder):
        self.folder, self.real = folder, None
        self.n = len([p for p in Path(folder).glob("*.onnx") if p.with_suffix(".onnx.json").is_file()])
        if not self.n:
            raise SystemExit(f"Aucune voix Piper dans {folder}")

    @property
    def voices(self):
        return range(self.n)

    @property
    def loaded(self):
        return self.real is not None

    def say(self, text, rng, voice=None):
        if self.real is None:
            self.real = Voices(self.folder)
        return self.real.say(text, rng, voice)


# ── Réseau (numpy) ──────────────────────────────────────────────────────────

def real_clip_windows(clip):
    """Son d'un faux réveil gardé (1,5 s avant le réveil, 0,32 s après, 0,25 s de silence ajouté) :
    trois fenêtres qui finissent au moment du réveil et juste après, complétées devant par du silence."""
    clip = np.asarray(clip, np.float32)
    nz = np.nonzero(np.abs(clip) > 1e-6)[0]
    clip = clip[:nz[-1] + 1] if len(nz) else clip
    out = []
    for cut in (0, pw.CHUNK * 2, pw.CHUNK * 4):
        part = clip[:len(clip) - cut] if cut else clip
        if len(part) < RATE // 2:
            continue
        out.append(np.pad(part, (max(0, L - len(part)), 0))[-L:])
    return out


def split_recent(items):
    """(entraînement, test) : les REAL_TEST plus récents vont au test."""
    n = int(len(items) * REAL_TEST)
    return (items[:len(items) - n], items[len(items) - n:]) if n else (items, items[:0])


def train_head(X, y, w, rng, epochs=30, hidden=(64, 32), lr=1e-3, batch=256, log=print):
    X = X.reshape(len(X), -1).astype(np.float32)
    mean, std = X.mean(0), X.std(0) + 1e-3
    Xn = (X - mean) / std
    sizes = [Xn.shape[1], *hidden, 1]
    params = []
    for a, b in zip(sizes[:-1], sizes[1:]):
        params += [rng.normal(0, np.sqrt(2 / a), (a, b)).astype(np.float32), np.zeros(b, np.float32)]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    step, decay = 0, 1e-3
    for ep in range(epochs):
        order = rng.permutation(len(Xn))
        total = 0.0
        for i in range(0, len(order), batch):
            idx = order[i:i + batch]
            xb, yb, wb = Xn[idx], y[idx], w[idx]
            xb = xb + rng.normal(0, 0.25, xb.shape).astype(np.float32)   # empreintes bruitées : moins de par cœur
            xb = xb * (rng.random(xb.shape) > 0.1) / 0.9                 # et 10 % masquées au hasard
            acts = [xb]
            h = xb
            for j in range(0, len(params), 2):
                h = h @ params[j] + params[j + 1]
                if j < len(params) - 2:
                    h = np.maximum(h, 0)
                acts.append(h)
            p = 1 / (1 + np.exp(-np.clip(h[:, 0], -30, 30)))
            total += float(np.sum(wb * -(yb * np.log(p + 1e-7) + (1 - yb) * np.log(1 - p + 1e-7))))
            grad = ((p - yb) * wb / wb.sum())[:, None].astype(np.float32)
            grads = [None] * len(params)
            for j in range(len(params) - 2, -1, -2):
                grads[j] = acts[j // 2].T @ grad + decay * params[j]
                grads[j + 1] = grad.sum(0)
                if j:
                    grad = (grad @ params[j].T) * (acts[j // 2] > 0)
            step += 1
            rate = lr * (0.5 * (1 + np.cos(np.pi * ep / epochs)))
            for k, g in enumerate(grads):
                m[k] = 0.9 * m[k] + 0.1 * g
                v[k] = 0.999 * v[k] + 0.001 * g * g
                params[k] -= rate * (m[k] / (1 - 0.9 ** step)) / (np.sqrt(v[k] / (1 - 0.999 ** step)) + 1e-8)
        if ep % 10 == 9 or ep == epochs - 1:
            log(f"  passe {ep + 1}/{epochs} : perte {total / w.sum():.4f}")
    out = {"mean": mean, "std": std}
    for k in range(0, len(params), 2):
        out[f"W{k // 2 + 1}"], out[f"b{k // 2 + 1}"] = params[k], params[k + 1]
    return out


def scores_of(head_params, X):
    h = (X.reshape(len(X), -1) - head_params["mean"]) / head_params["std"]
    n = len([k for k in head_params if k.startswith("W")])
    for i in range(1, n + 1):
        h = h @ head_params[f"W{i}"] + head_params[f"b{i}"]
        if i < n:
            h = np.maximum(h, 0)
    return 1 / (1 + np.exp(-h[:, 0]))


def false_wakes(stream_scores, threshold, hours):
    """Réveils (avec 2 s de pause après chacun) par heure."""
    count, quiet = 0, 0
    for s in stream_scores:
        quiet = max(0, quiet - 1)
        if s >= threshold and quiet == 0:
            count, quiet = count + 1, 25
    return count / hours


# ── Programme ───────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voix", default=str(ROOT / "models" / "piper"))
    ap.add_argument("--exemples", default=str(ROOT / "models" / "phospho_exemples"))
    ap.add_argument("--sortie", default=str(pw.MODEL))
    ap.add_argument("--modeles-oww", default=None, help="dossier de melspectrogram.onnx et embedding_model.onnx")
    ap.add_argument("--positifs", type=int, default=6000)
    ap.add_argument("--negatifs", type=int, default=18000)
    ap.add_argument("--minutes-test", type=float, default=30)
    ap.add_argument("--syntheses", type=float, default=1.0, help="multiplie le nombre de phrases synthétisées")
    ap.add_argument("--sans-voix", type=int, default=None, help="(diagnostic) ne pas entraîner sur cette voix")
    ap.add_argument("--graine", type=int, default=7)
    ap.add_argument("--sans-cache", action="store_true", help="refaire la synthèse des voix")
    a = ap.parse_args()
    t0 = time.time()
    rng = np.random.default_rng(a.graine)
    log = lambda *m: print(f"[{time.time() - t0:5.0f} s]", *m, flush=True)

    cores = max(1, (os.cpu_count() or 2) - 1)                    # tous les cœurs sauf un
    feats = pw.Features(a.modeles_oww, threads=cores)
    voices = _LazyVoices(a.voix)
    n_vox = len(voices.voices)
    train_vox = [i for i in range(n_vox) if i != a.sans_voix]
    log(f"{n_vox} voix Piper, {cores} cœurs pour les empreintes")

    cache_path = ROOT / "models" / "wake_cache.npz"
    cache = {}
    if cache_path.is_file() and not a.sans_cache:
        try:
            with np.load(cache_path) as data:
                cache = {k: data[k] for k in data.files}
        except (OSError, ValueError):
            cache = {}
    names = "+".join(p.stem for p in sorted(Path(a.voix).glob("*.onnx")))

    def bank(texts, count, vox):
        """Phrases synthétisées, reprises du cache si la même demande a déjà été faite."""
        import hashlib
        key = "b" + hashlib.sha1(repr((names, list(texts), count, list(vox), a.graine)).encode()).hexdigest()[:16]
        if key + "_s" in cache:
            flat, ends = cache[key + "_s"], cache[key + "_e"]
            return [flat[ends[i]:ends[i + 1]].astype(np.float32) / 32767 for i in range(len(ends) - 1)]
        clips = [voices.say(texts[i % len(texts)], rng, voice=vox[rng.integers(len(vox))]) for i in range(count)]
        ints = [(np.clip(c, -1, 1) * 32767).astype(np.int16) for c in clips]
        cache[key + "_s"] = np.concatenate(ints) if ints else np.zeros(0, np.int16)
        cache[key + "_e"] = np.cumsum([0] + [len(c) for c in ints]).astype(np.int64)
        return [c.astype(np.float32) / 32767 for c in ints]

    k = a.syntheses
    wake = [x for x in bank(WAKE_TEXTS, int(900 * k), train_vox) if len(x) > 1600]
    near = [x for x in bank(CONFUSABLES + [f"Hé {c}" for c in CONFUSABLES[:15]], int(600 * k), train_vox) if len(x)]
    texts = sentences(np.random.default_rng(a.graine + 1), 900)      # mêmes phrases à chaque fois (cache)
    split = int(len(texts) * 0.8)
    speech = [x for x in bank(texts[:split], int(1400 * k), train_vox) if len(x)]
    log(f"synthèse : {len(wake)} « Phospho », {len(near)} mots proches, {len(speech)} phrases")

    own_yes, own_no, real_wavs = [], [], []
    ex = Path(a.exemples)
    if ex.is_dir():
        own_yes = [x for x in (read_wav(p) for p in sorted(ex.glob("oui_*.wav"))) if len(x) > 1600]
        captured = lambda p: p.name.startswith(("non_auto_", "non_lot"))
        own_no = [x for x in (read_wav(p) for p in sorted(ex.glob("non_*.wav")) if not captured(p)) if len(x)]
        # Sons des faux réveils : déjà le vrai micro, la vraie pièce. Lus sans trim() (le silence compte).
        for p in sorted((p for p in ex.glob("non_*.wav") if captured(p)), key=lambda p: p.name.split("_")[-2:]):
            with wave.open(str(p)) as w:
                data = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            real_wavs.append(data)
    if own_yes or own_no:
        log(f"tes enregistrements : {len(own_yes)} « Phospho », {len(own_no)} phrases")
    real_pos, real_pos_test = split_recent(pw.load_prints("oui"))
    real_neg, real_neg_test = split_recent(pw.load_prints("non"))
    wav_train, wav_test = split_recent(real_wavs)
    log(f"vrais réveils : {len(real_pos) + len(real_pos_test)} « Phospho » et {len(real_neg) + len(real_neg_test)} "
        f"faux réveils en empreintes, {len(real_wavs)} sons de faux réveils")

    if voices.loaded:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(cache_path, **cache)
        log("synthèse gardée en cache")
    maker = Maker(wake, near, speech, rng)
    n_own = a.positifs // 3 if own_yes else 0
    pos = [maker.positive() for _ in range(a.positifs - n_own)] + [maker.positive(own_yes) for _ in range(n_own)]
    neg = [maker.negative(own_no) for _ in range(a.negatifs)]
    log(f"extraits : {len(pos)} positifs, {len(neg)} négatifs")
    X = feats.clips(pos + neg)
    y = np.r_[np.ones(len(pos)), np.zeros(len(neg))].astype(np.float32)
    w = np.r_[np.ones(len(pos)), np.full(len(neg), 3.0)].astype(np.float32)
    wav_x = feats.clips([c for clip in wav_train for c in real_clip_windows(clip)])
    wav_tx = feats.clips([c for clip in wav_test for c in real_clip_windows(clip)])
    extra_neg = np.concatenate([real_neg, wav_x]) if len(wav_x) else real_neg
    if len(real_pos) or len(extra_neg):
        X = np.concatenate([X, real_pos, extra_neg])
        y = np.r_[y, np.ones(len(real_pos)), np.zeros(len(extra_neg))].astype(np.float32)
        w = np.r_[w, np.full(len(real_pos), REAL_POS_WEIGHT), np.full(len(extra_neg), REAL_NEG_WEIGHT)].astype(np.float32)
    log(f"empreintes calculées ({len(real_pos)} vrais « Phospho » et {len(extra_neg)} vrais faux réveils ajoutés)")

    head = train_head(X, y, w, rng, log=log)

    # Test : voix et phrases jamais vues à l'entraînement (si --sans-voix), sinon tirages neufs
    test_vox = [a.sans_voix] if a.sans_voix is not None else list(range(n_vox))
    twake = [x for x in bank(WAKE_TEXTS, int(150 * k), test_vox) if len(x) > 1600]
    tspeech = [x for x in bank(texts[split:], int(300 * k), test_vox) if len(x)]
    tnear = [x for x in bank(CONFUSABLES, int(100 * k), test_vox) if len(x)]
    if voices.loaded:
        np.savez(cache_path, **cache)
    tm = Maker(twake, tnear, tspeech, rng)
    tpos = feats.clips([tm.positive() for _ in range(800)])
    ps = scores_of(head, tpos)

    # 30 min (par défaut) de son continu sans « Phospho » : phrases, mots proches, musique, bruit
    total = int(a.minutes_test * 60 * RATE)
    stream = np.zeros(total, np.float32)
    pos_i = 0
    while pos_i < total:
        seg = int(rng.uniform(5, 30) * RATE)
        part = np.zeros(min(seg, total - pos_i), np.float32)
        kind = rng.integers(4)
        if kind == 0:
            part += music(len(part), rng) * db(rng.uniform(-30, -8))
        elif kind == 1:
            part += noise(len(part), rng) * db(rng.uniform(-45, -20))
        k = 0
        while k < len(part) and kind != 1:
            pool = tnear if rng.random() < 0.1 else (tspeech + own_no)       # surtout des phrases ordinaires
            s = tm.voice(pool[rng.integers(len(pool))])
            s = s * db(rng.uniform(-25, -3))
            n = min(len(s), len(part) - k)
            part[k:k + n] += s[:n]
            k += n + int(rng.uniform(0.2, 2.0) * RATE)
        stream[pos_i:pos_i + len(part)] = np.clip(part, -1, 1)
        pos_i += len(part)
    emb = feats.clip(stream)
    wins = np.lib.stride_tricks.sliding_window_view(emb, (pw.FRAMES, 96)).reshape(-1, pw.FRAMES, 96)
    ss = scores_of(head, wins)
    hours = total / RATE / 3600

    log("Seuil   reconnus   réveils à vérifier / h (avant Whisper)")
    best = None
    for th in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
        rec, fa = float((ps >= th).mean()), false_wakes(ss, th, hours)
        log(f"  {th:.2f}    {rec * 100:5.1f} %    {fa:5.1f}")
        if best is None and th >= MIN_THRESHOLD and fa <= MAX_CHECKS:
            best = th
    best = best or 0.95
    neg_test = np.concatenate([real_neg_test, wav_tx]) if len(wav_tx) else real_neg_test
    if len(real_pos_test) or len(neg_test):
        rs = scores_of(head, real_pos_test) if len(real_pos_test) else np.zeros(0)
        ns = scores_of(head, neg_test) if len(neg_test) else np.zeros(0)
        log(f"Vrais réveils récents jamais vus ({len(rs)} « Phospho », {len(ns)} faux réveils) :")
        log("Seuil   « Phospho » passés   faux réveils qui passent encore")
        for th in (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.98):
            r = f"{(rs >= th).mean() * 100:5.1f} %" if len(rs) else "   — "
            f = f"{(ns >= th).mean() * 100:5.1f} %" if len(ns) else "   — "
            log(f"  {th:.2f}    {r}             {f}")
        log("Le seuil réel est wake_seuil dans phospho_voice.json (0 = celui du modèle) : choisis-le avec ce tableau.")
    # Chaque réveil est revérifié en silence par Whisper (environ 0,5 s de calcul) : on accepte jusqu'à
    # MAX_CHECKS vérifications par heure sur ce test (parole quasi continue) pour reconnaître le mot plus souvent.
    head["threshold"] = np.float32(best)
    head["recall"] = np.float32((ps >= best).mean())
    head["false_per_hour"] = np.float32(false_wakes(ss, best, hours))
    head["trained_at"] = np.float64(time.time())
    head["own_examples"] = np.int32(len(own_yes))
    head["real_examples"] = np.int32(len(real_pos) + len(extra_neg))
    out = Path(a.sortie)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez(out, **head)
    log(f"Seuil retenu {best:.2f} : {head['recall'] * 100:.0f} % reconnus, {head['false_per_hour']:.0f} vérification(s)/h. "
        f"Modèle écrit dans {out}")
    if head["recall"] < 0.75:
        log("Résultat moyen. Enregistre ta voix (voice_worker.py --exemples), puis relance l'entraînement.")


if __name__ == "__main__":
    main()
