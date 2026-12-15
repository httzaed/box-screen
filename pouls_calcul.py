"""Le pouls lu sur le visage par la caméra (15 décembre) : le calcul, numpy seul.

À chaque battement, le sang qui arrive change un tout petit peu la couleur de la peau. Le front et les joues sont
lus image par image (moyenne du rouge, du vert et du bleu), puis la méthode POS (Wang et al., 2017) sépare ce
battement des changements de lumière et des petits mouvements. Le pouls est la fréquence la plus forte entre
42 et 180 battements par minute, sur les 15 dernières secondes. `confiance` (0 à 1) : ce pic contre le plus fort
des autres ; sous 0,6, la mesure n'est pas sûre (tête qui bouge, trop sombre, visage trop loin).

Ce n'est pas un appareil médical : une estimation, à quelques battements près quand on reste en face de la caméra.
Utilisé par vue_worker.py (atelier IA). Rien n'est gardé ici : seulement les moyennes de couleur des 15 dernières
secondes, en mémoire. Test : python3 -m unittest test_pouls_calcul
"""
import numpy as np

FENETRE = 15.0              # secondes de signal pour une mesure
MIN_S = 10.0                # il faut au moins 10 s de visage d'affilée
PERDU = 1.0                 # visage perdu plus longtemps : on repart de zéro
FS = 10.0                   # le signal est remis sur une grille régulière à 10 points par seconde
BANDE = (0.7, 3.0)          # Hz : 42 à 180 battements par minute
POS_S = 1.6                 # secondes de chaque petite fenêtre de POS

# Repères de MediaPipe (Face Mesh, 478 points) : le front et les deux joues
FRONT = (10, 109, 338, 151, 67, 297)
JOUE_G = (50, 101, 118, 117, 123, 187)
JOUE_D = (280, 330, 347, 346, 352, 411)


def zones(points, largeur, hauteur):
    """Les rectangles (x0, y0, x1, y1) en pixels du front et des joues, d'après les repères du visage
    (x, y entre 0 et 1). Liste vide si les repères manquent."""
    if len(points) <= max(FRONT + JOUE_G + JOUE_D):
        return []
    out = []
    for groupe, marge in ((FRONT, 0.0), (JOUE_G, 0.15), (JOUE_D, 0.15)):
        xs = [points[i][0] * largeur for i in groupe]
        ys = [points[i][1] * hauteur for i in groupe]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        dx, dy = (x1 - x0) * marge, (y1 - y0) * marge
        x0, x1, y0, y1 = int(x0 + dx), int(x1 - dx), int(y0 + dy), int(y1 - dy)
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(largeur, x1), min(hauteur, y1)
        if x1 - x0 >= 2 and y1 - y0 >= 2:
            out.append((x0, y0, x1, y1))
    return out


def couleur(image, rects):
    """Moyenne (R, G, B) des pixels de ces rectangles, ou None. image : tableau (hauteur, largeur, 3)."""
    total, n = np.zeros(3), 0
    for x0, y0, x1, y1 in rects:
        part = image[y0:y1, x0:x1].reshape(-1, 3)
        total += part.sum(axis=0)
        n += len(part)
    if n == 0:
        return None
    return total / n


def pos(rgb, fs=FS):
    """POS : le signal du pouls à partir des moyennes RGB (N x 3) sur une grille régulière."""
    n = len(rgb)
    l = max(2, int(POS_S * fs))
    h = np.zeros(n)
    proj = np.array([[0.0, 1.0, -1.0], [-2.0, 1.0, 1.0]])
    for debut in range(0, n - l + 1):
        c = rgb[debut:debut + l]
        moy = c.mean(axis=0)
        if np.any(moy <= 0):
            continue
        cn = c / moy
        s = proj @ cn.T
        e = s[1].std()
        alpha = s[0].std() / e if e > 1e-9 else 0.0
        p = s[0] + alpha * s[1]
        h[debut:debut + l] += p - p.mean()
    return h


def frequence(signal, fs=FS, bande=BANDE):
    """(battements par minute, confiance) du signal : le pic du spectre dans la bande, affiné entre deux cases."""
    x = np.asarray(signal, dtype=float)
    if len(x) < 8 or not np.any(x):
        return None, 0.0
    t = np.arange(len(x))
    x = x - np.polyval(np.polyfit(t, x, 2), t)           # la lente dérive de la lumière
    x = x * np.hanning(len(x))
    nfft = 4096
    spectre = np.abs(np.fft.rfft(x, nfft)) ** 2
    f = np.fft.rfftfreq(nfft, 1 / fs)
    dans = (f >= bande[0]) & (f <= bande[1])
    if not dans.any() or spectre[dans].sum() <= 0:
        return None, 0.0
    idx = np.flatnonzero(dans)
    k = idx[np.argmax(spectre[idx])]
    bord = int(0.05 * nfft / fs)                         # 0,05 Hz (3 bpm)
    if k <= idx[0] + bord or k >= idx[-1] - bord:
        # Le plus fort est collé au bord de la bande : la pente d'un signal lent (lumière qui change, exposition
        # de la caméra), pas un vrai pic. Essais du 15 décembre : sous les lampes rouges, tout s'entassait à 42.
        return float(f[k] * 60), 0.0
    if 0 < k < len(spectre) - 1:                           # affinage parabolique
        a, b, c = spectre[k - 1], spectre[k], spectre[k + 1]
        d = a - 2 * b + c
        k_fin = k + (0.5 * (a - c) / d if d != 0 else 0.0)
    else:
        k_fin = k
    hz = k_fin * fs / nfft
    # Confiance : le pic contre le plus fort des autres pics de la bande (à plus de 0,25 Hz). Deux fois plus fort :
    # 0,5 ; quatre fois : 0,75. Du bruit seul (essais du 15 décembre) reste sous 0,6.
    loin = dans & (np.abs(f - hz) > 0.25)
    autre = spectre[loin].max() if loin.any() else 0.0
    conf = float(1 - autre / spectre[k]) if spectre[k] > 0 else 0.0
    return float(hz * 60), max(0.0, conf)


class Pouls:
    """Les moyennes de couleur du visage au fil des images ; une mesure du pouls à la demande."""

    def __init__(self):
        self.t, self.c = [], []

    def ajouter(self, t, rgb):
        """t : heure (s, monotone). rgb : couleur(...) ou None (pas de visage)."""
        if rgb is None:
            return self.perdu(t)
        if self.t and t - self.t[-1] > PERDU:
            self.t, self.c = [], []
        self.t.append(float(t))
        self.c.append(np.asarray(rgb, dtype=float))
        while self.t and self.t[-1] - self.t[0] > FENETRE:
            self.t.pop(0)
            self.c.pop(0)

    def perdu(self, t):
        if self.t and t - self.t[-1] > PERDU:
            self.t, self.c = [], []

    def duree(self):
        return self.t[-1] - self.t[0] if len(self.t) > 1 else 0.0

    def mesurer(self):
        """{"bpm", "confiance"} ou None (pas assez de signal)."""
        if self.duree() < MIN_S:
            return None
        t = np.array(self.t)
        c = np.array(self.c)
        grille = np.arange(t[0], t[-1], 1 / FS)
        rgb = np.stack([np.interp(grille, t, c[:, i]) for i in range(3)], axis=1)
        bpm, conf = frequence(pos(rgb))
        if bpm is None:
            return None
        return {"bpm": round(bpm, 1), "confiance": round(conf, 3)}
