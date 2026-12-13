"""Essai de filtres robot pour la voix de Phospho, sur les fichiers de voix_essais/.

Numpy seul, assez rapide pour passer en direct sur chaque réponse (Piper ou une autre voix).
  .phospho-voix/Scripts/python.exe voix_robot.py              tous les .wav de voix_essais/
  .phospho-voix/Scripts/python.exe voix_robot.py fichier.wav  un seul fichier
  .phospho-voix/Scripts/python.exe voix_robot.py --jarvis     l'hologramme et les essais avec réverbération,
                                                              sur les voix Kyutai (voix_essais/jarvis/)
  .phospho-voix/Scripts/python.exe voix_robot.py --jarvis --filtres 8a,8b   seulement ces filtres

Sortie : voix_essais/robot/<filtre>__<fichier>.wav, un fichier par filtre.
Les réglages de chaque filtre sont dans FILTRES : à changer à l'oreille.
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent
ESSAIS = ROOT / "voix_essais"
SORTIE = ESSAIS / "robot"


# ── Briques ──────────────────────────────────────────────────────────────────

def anneau(x, sr, hz, part):
    """Modulation en anneau : la voix multipliée par une sinusoïde. Le son « métal » des robots."""
    t = np.arange(len(x)) / sr
    return x * (1 - part) + x * np.sin(2 * np.pi * hz * t) * part


def peigne(x, sr, echos):
    """Petits échos très courts (quelques ms) : la voix sonne dans une boîte en métal."""
    y = x.copy()
    for ms, gain in echos:
        n = int(sr * ms / 1000)
        if 0 < n < len(x):
            y[n:] += gain * x[:-n]
    return y


def bande(x, sr, bas, haut):
    """Ne garde que les fréquences entre bas et haut (bords adoucis)."""
    spectre = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / sr)
    gain = np.clip((f - bas * 0.7) / (bas * 0.3), 0, 1) * np.clip((haut * 1.3 - f) / (haut * 0.3), 0, 1)
    return np.fft.irfft(spectre * gain, len(x))


def numerique(x, sr, hz, bits):
    """Son d'ordinateur ancien : moins d'échantillons, moins de bits."""
    pas = max(1, int(round(sr / hz)))
    y = np.repeat(x[::pas], pas)[:len(x)]
    q = 2 ** (bits - 1)
    return np.round(y * q) / q


def flanger(x, sr, ms, vitesse, part):
    """Un écho qui ondule : la voix « tourne », comme un hologramme."""
    i = np.arange(len(x), dtype=np.float64)
    retard = (ms / 1000 * sr / 2) * (1 + np.sin(2 * np.pi * vitesse * i / sr))
    y = np.interp(i - retard, i, x, left=0.0)
    return x * (1 - part) + y * part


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


def choeur(x, sr, voix=((18, 1.5, 0.31), (25, 2.0, 0.43)), part=0.45):
    """Deux copies très légèrement décalées et désaccordées : la voix « doublée » des IA de film."""
    i = np.arange(len(x), dtype=np.float64)
    y = np.zeros(len(x))
    for ms, profondeur, vitesse in voix:
        retard = sr * (ms + profondeur * np.sin(2 * np.pi * vitesse * i / sr)) / 1000
        y += np.interp(i - retard, i, x, left=0.0)
    return x * (1 - part) + y / len(voix) * part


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


def holo(x, sr):
    return FILTRES["4_hologramme"](x, sr)


# Essais du 13 décembre : l'hologramme plus robot, avec de la réverbération (« un peu Jarvis »).
JARVIS = {
    "4_hologramme": holo,
    "5_holo_piece": lambda x, sr: reverb(holo(x, sr), sr, 0.5, 0.22),
    "6_holo_salle": lambda x, sr: reverb(holo(x, sr), sr, 1.2, 0.28, predelai_ms=20),
    "7_jarvis": lambda x, sr: reverb(anneau(choeur(bande(x, sr, 140, 7500), sr), sr, 60, 0.15), sr, 0.9, 0.25,
                                     predelai_ms=18, clarte=2),
    "8_jarvis_metal": lambda x, sr: reverb(anneau(choeur(peigne(bande(x, sr, 160, 7000), sr, [(3, 0.45), (6, 0.3)]),
                                                         sr), sr, 70, 0.3), sr, 0.9, 0.25, predelai_ms=18, clarte=2),
    "9_holo_cathedrale": lambda x, sr: reverb(holo(x, sr), sr, 2.4, 0.35, predelai_ms=35, clarte=6),
}


def jarvis_metal(x, sr, voix, anneau_hz=70, balayage=None):
    """Le 8_jarvis_metal, avec une autre ondulation (voix du chœur : retard ms, profondeur ms, vitesse Hz)."""
    y = choeur(peigne(bande(x, sr, 160, 7000), sr, [(3, 0.45), (6, 0.3)]), sr, voix=voix)
    if balayage:
        y = flanger(y, sr, *balayage)
    return reverb(anneau(y, sr, anneau_hz, 0.3), sr, 0.9, 0.25, predelai_ms=18, clarte=2)


LENT = ((18, 3.0, 0.12), (25, 3.5, 0.17))         # ondulation 2,5 fois plus lente et plus ample
JARVIS.update({
    # 13 décembre : « presque ça, mais l'ondulation est trop courte »
    "8a_metal_lent": lambda x, sr: jarvis_metal(x, sr, LENT),
    "8b_metal_lent_balaye": lambda x, sr: jarvis_metal(x, sr, LENT, balayage=(6, 0.1, 0.5)),
    "8c_metal_lent_grave": lambda x, sr: jarvis_metal(x, sr, LENT, anneau_hz=35),
    "8d_metal_tres_lent": lambda x, sr: jarvis_metal(x, sr, ((18, 4.0, 0.07), (25, 5.0, 0.09)), balayage=(8, 0.06, 0.5)),
})


def traiter(fichier, filtres=FILTRES, sortie_dossier=SORTIE):
    x, sr = sf.read(fichier, dtype="float64", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    for nom, filtre in filtres.items():
        sortie = sortie_dossier / f"{nom}__{fichier.name}"
        sf.write(sortie, normaliser(filtre(x, sr)), sr)
    print(f"{fichier.name} : {len(filtres)} filtres")


def main():
    if "--jarvis" in sys.argv:
        # Les voix Kyutai brutes de tes extraits (pas estelle, pas les versions déjà en hologramme)
        dossier = ESSAIS / "jarvis"
        dossier.mkdir(parents=True, exist_ok=True)
        fichiers = [f for f in sorted((ESSAIS / "kyutai").glob("*.wav"))
                    if "__holo" not in f.name and not f.name.startswith("estelle")]
        if not fichiers:
            raise SystemExit("Aucune voix dans voix_essais/kyutai : lance d'abord voix_kyutai.py")
        choix = JARVIS
        if "--filtres" in sys.argv:
            noms = sys.argv[sys.argv.index("--filtres") + 1].split(",")
            choix = {n: f for n, f in JARVIS.items() if any(n.startswith(c.strip()) for c in noms)}
        for f in fichiers:
            traiter(f, choix, dossier)
        print("Les fichiers sont dans", dossier)
        return
    SORTIE.mkdir(parents=True, exist_ok=True)
    fichiers = [Path(a) for a in sys.argv[1:]] or sorted(ESSAIS.glob("*.wav"))
    if not fichiers:
        raise SystemExit("Aucun .wav : lance d'abord voix_test.py")
    for f in fichiers:
        traiter(f)
    print("Les fichiers sont dans", SORTIE)


if __name__ == "__main__":
    main()
