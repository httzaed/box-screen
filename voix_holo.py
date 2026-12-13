"""La voix de Phospho : le filtre « Jarvis métal, ondulation lente et balayée » (choisi par Hedi le 13 décembre,
8b_metal_lent_balaye dans voix_robot.py ; avant : 4_hologramme).

Numpy seul : il tourne dans l'atelier IA (voice_worker.py) comme dans .phospho-voix/ (les essais).
Dans l'ordre : la voix nettoyée (160 à 7000 Hz), deux petits échos (la boîte en métal), deux copies lentement
désaccordées (la voix « doublée » des IA de film), une grande vague lente sur toute la phrase, une touche de
modulation en anneau (le métal), puis une salle moyenne (réverbération, 0,9 s). La réverbération ajoute un peu
de queue à la fin de la phrase. Garder les réglages d'accord avec voix_robot.py (jarvis_metal, LENT).
"""
import numpy as np


def bande(x, sr, bas, haut):
    """Ne garde que les fréquences entre bas et haut (bords adoucis)."""
    spectre = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    gain = np.clip((f - bas * 0.7) / (bas * 0.3), 0, 1) * np.clip((haut * 1.3 - f) / (haut * 0.3), 0, 1)
    return np.fft.irfft(spectre * gain, len(x))


def peigne(x, sr, echos):
    """Petits échos très courts (quelques ms) : la voix sonne dans une boîte en métal."""
    y = x.copy()
    for ms, gain in echos:
        n = int(sr * ms / 1000)
        if 0 < n < len(x):
            y[n:] += gain * x[:-n]
    return y


def flanger(x, sr, ms, vitesse, part):
    """Un écho qui ondule : la voix « tourne », comme un hologramme."""
    i = np.arange(len(x), dtype=np.float64)
    retard = (ms / 1000 * sr / 2) * (1 + np.sin(2 * np.pi * vitesse * i / sr))
    y = np.interp(i - retard, i, x, left=0.0)
    return x * (1 - part) + y * part


def anneau(x, sr, hz, part):
    """Modulation en anneau : la voix multipliée par une sinusoïde. Le son « métal » des robots."""
    t = np.arange(len(x)) / sr
    return x * (1 - part) + x * np.sin(2 * np.pi * hz * t) * part


def choeur(x, sr, voix=((18, 1.5, 0.31), (25, 2.0, 0.43)), part=0.45):
    """Deux copies très légèrement décalées et désaccordées : la voix « doublée » des IA de film."""
    i = np.arange(len(x), dtype=np.float64)
    y = np.zeros(len(x))
    for ms, profondeur, vitesse in voix:
        retard = sr * (ms + profondeur * np.sin(2 * np.pi * vitesse * i / sr)) / 1000
        y += np.interp(i - retard, i, x, left=0.0)
    return x * (1 - part) + y / len(voix) * part


def reverb(x, sr, duree, part, predelai_ms=12, clarte=4, graine=7):
    """Réverbération : la voix dans une pièce (duree = temps pour s'éteindre, en s).
    Une réponse de bruit qui décroît, adoucie (clarte : plus petit = plus sombre), plus quelques premiers échos."""
    rng = np.random.default_rng(graine)
    n = int(sr * duree)
    t = np.arange(n) / sr
    queue = rng.standard_normal(n) * np.exp(-6.9 * t / duree)          # -60 dB au bout de duree
    if clarte > 1:
        noyau = np.ones(clarte) / clarte
        queue = np.convolve(queue, noyau, mode="same")
    ir = np.zeros(int(sr * predelai_ms / 1000) + n)
    ir[-n:] = queue
    for ms, g in ((7, 0.5), (13, 0.35), (21, 0.25), (34, 0.18)):          # premiers échos (murs proches)
        k = int(sr * (predelai_ms + ms) / 1000)
        if k < len(ir):
            ir[k] += g * np.max(np.abs(queue))
    ir /= np.sqrt(np.sum(ir ** 2)) or 1
    taille = 1 << int(np.ceil(np.log2(len(x) + len(ir))))
    mouille = np.fft.irfft(np.fft.rfft(x, taille) * np.fft.rfft(ir, taille), taille)[:len(x) + len(ir) - 1]
    sec = np.concatenate([x, np.zeros(len(ir) - 1)])
    mouille *= (np.max(np.abs(x)) or 1) / (np.max(np.abs(mouille)) or 1)
    return sec * (1 - part) + mouille * part


def normaliser(x, crete=0.95):
    m = np.max(np.abs(x)) or 1.0
    return (x / m * crete).astype(np.float32)


# ── Filtres à écouter ────────────────────────────────────────────────────────

FILTRES = {
    "1_leger": lambda x, sr: peigne(anneau(x, sr, 35, 0.30), sr, [(5, 0.35)]),
    "2_metal": lambda x, sr: bande(peigne(anneau(x, sr, 50, 0.50), sr, [(3, 0.5), (7, 0.3), (11, 0.2)]),
                                   sr, 200, 6000),
    "3_ecran": lambda x, sr: flanger(anneau(numerique(bande(x, sr, 250, 5000), sr, 11025, 10), sr, 30, 0.35),
                                     sr, 2, 0.3, 0.5),
    "4_hologramme": lambda x, sr: anneau(flanger(peigne(x, sr, [(2.5, 0.6), (5, 0.4)]), sr, 4, 0.2, 0.6),
                                         sr, 80, 0.25),
}


LENT = ((18, 3.0, 0.12), (25, 3.5, 0.17))       # chœur : retard ms, profondeur ms, vitesse Hz
BALAYAGE = (6, 0.1, 0.5)                          # la grande vague : retard ms, vitesse Hz, part


def hologramme(x, sr):
    """La voix de Phospho. Renvoie du float32 dont la crête vaut 0,95 (un peu plus long : la réverbération)."""
    x = np.asarray(x, dtype=np.float64)
    if not len(x):
        return x.astype(np.float32)
    y = choeur(peigne(bande(x, sr, 160, 7000), sr, [(3, 0.45), (6, 0.3)]), sr, voix=LENT)
    y = flanger(y, sr, *BALAYAGE)
    return normaliser(reverb(anneau(y, sr, 70, 0.3), sr, 0.9, 0.25, predelai_ms=18, clarte=2))
