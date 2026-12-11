"""Lecture du kill feed de Valorant (en haut à droite de l'écran), pour Box Screen.

Une ligne par élimination : le tueur à gauche, la victime à droite, et entre les deux l'arme,
puis les icônes « headshot » et « à travers un mur ». Les alliés sont en vert, les ennemis en
rouge. Tes lignes à toi ont un cadre jaune (tueur ou victime) ; un petit portrait jaune à gauche
veut dire que tu as aidé.

Lecture sans OCR, en 1920 x 1080 seulement (comme valo_hud.py) :
- les lignes : couleurs exactes du jeu, cases fixes (une ligne garde sa case jusqu'à disparaître) ;
- l'arme et les icônes : formes blanches. L'arme est comparée aux icônes de valorant-api.com
  (dossier killfeed_icons/, à télécharger une fois : `--icones`) ;
- le même joueur : son nom s'écrit pareil à gauche et à droite (forme du texte) ;
- l'agent : portrait comparé aux modèles de killfeed_portraits/ (découpés dans le jeu ;
  23 agents de départ repris de valoscribe, licence MIT, voir LICENSE-valoscribe.txt).
  Les autres s'apprennent en jouant (killfeed_portraits/appris/, hors git) : ton agent sur tes
  lignes, et le dernier agent d'une équipe quand les 4 autres sont reconnus. Un portrait appris
  ne sert qu'une fois vu deux fois pareil (une image abîmée ne fait pas un faux modèle).

Utilisation :
    python valo_killfeed.py --test capture.png ...    lit des captures
    python valo_killfeed.py --icones                   télécharge les icônes des armes (une fois)
    python valo_killfeed.py --verifie [dossier]        lit captures_valo/ et fait une planche
                                                       (killfeed_verifie.png + killfeed_verifie.json)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
import time
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
PORTRAITS = HERE / "killfeed_portraits"            # modèles de départ ; appris/ : ceux appris en jouant
ICONES = HERE / "killfeed_icons"

LARGEUR, HAUTEUR = 1920, 1080
Y0, PAS, HAUT, CASES = 96, 39, 34, 10     # première ligne, écart entre deux lignes, hauteur, nombre de cases
DROITE = 1899                             # bord droit de chaque ligne (toutes alignées à droite)
X_MIN, X_MAX = 1100, 1916
VERT = np.array([102, 194, 169])          # alliés
ROUGE = np.array([240, 92, 86])           # ennemis
JAUNE = np.array([231, 236, 119])         # toi
NOM_APRES_BORD = 68                       # le nom du tueur commence 68 px après le bord gauche de la ligne
PORTRAIT_L, PORTRAIT_H = 64, 34           # portrait : à bord gauche - 1 (tueur), à DROITE - 63 (victime, retourné)
BLANC = 200                               # texte, arme, icônes : les trois couleurs au-dessus

# Icônes de 24 x 24 entre l'arme et la victime ('#' = blanc)
_HEADSHOT = """
...........##...........
...........##...........
...........##...........
.......#...##...#.......
......##...##...##......
.....###...##...###.....
....###....##....###....
...###.....##.....###...
..####.....##.....####..
........................
........................
########........########
########........########
........................
........................
........................
...###.....##.....###...
....###....##....###....
.....###...##...###.....
......##...##...##......
.......#...##...#.......
...........##...........
...........##...........
...........##..........."""
_MUR = """
.....#........###.....##
......###......###....##
.......#####....###...##
.........######..###..##
...........#############
..............##########
.................#######
....................####
.......................#
#..#######..............
############............
##############..........
#############...........
############............
........................
.......................#
....................####
.................#######
..............##########
...........#############
.........######..###..##
.......#####....###...##
......###......###....##
.....#........###.....##"""


def _masque_texte(s):
    return np.array([[c == "#" for c in ligne] for ligne in s.strip().splitlines()])


ICONES_FIXES = {"headshot": _masque_texte(_HEADSHOT), "mur": _masque_texte(_MUR)}
ICONE_IOU = 0.6

# Agents : écart moyen (0 à 255) entre le portrait lu et un modèle
AGENT_SUR = 26        # au-dessous : c'est lui (s'il se détache des autres)
AGENT_ECART = 6       # écart minimal avec le 2e agent
AGENT_AUTRE = 34      # au-dessus pour tous les agents connus de l'équipe : c'est celui qui n'a pas de modèle
APPRIS_PAREIL = 24    # deux portraits appris pareils : écart au-dessous
APPRIS_MAX = 3        # modèles appris gardés par agent et par couleur
NOM_IOU = 0.7         # même joueur : formes du nom qui se recouvrent au moins à 70 %


# ── Bases ─────────────────────────────────────────────────────────────────────

def _proche(a, couleur, tol):
    return np.abs(a.astype(np.int16) - couleur).max(-1) <= tol


def _plages(masque, x0):
    """[(début, fin)] des suites de True."""
    m = np.concatenate(([False], masque, [False]))
    d = np.flatnonzero(m[1:] != m[:-1])
    return [(x0 + int(a), x0 + int(b) - 1) for a, b in zip(d[::2], d[1::2])]


def frontiere(rgb, y0):
    """(x, équipe du tueur, équipe de la victime) : la pointe entre les deux couleurs pleines, ou None.
    Les équipes : 'allie' (vert) ou 'ennemi' (rouge)."""
    best = None
    for dy in (2, 3, 4):
        row = rgb[y0 + dy, X_MIN:X_MAX]
        segs = sorted([(a, b, "allie") for a, b in _plages(_proche(row, VERT, 8), X_MIN) if b - a >= 6]
                      + [(a, b, "ennemi") for a, b in _plages(_proche(row, ROUGE, 8), X_MIN) if b - a >= 6])
        for s1, s2 in zip(segs, segs[1:]):
            if s1[2] != s2[2] and 0 <= s2[0] - s1[1] <= 14 and 1400 < s1[1] < 1890:
                cand = ((s1[1] + s2[0]) // 2, s1[2], s2[2])
                if best is None or cand[0] > best[0]:
                    best = cand
    return best


def segments_blancs(rgb, y0, x0, x1, ecart=7):
    """Formes blanches entre x0 et x1 : [(début, fin, haut, bas)], séparées d'au moins `ecart` colonnes vides."""
    x0, x1 = max(0, x0), min(rgb.shape[1], x1)
    if x1 <= x0:
        return []
    blanc = rgb[y0 + 3:y0 + 31, x0:x1].min(-1) >= BLANC
    cols = blanc.any(0)
    out = []
    st = fin = None
    vide = 0
    for i, v in enumerate(cols):
        if v:
            if st is None:
                st = i
            fin, vide = i, 0
        elif st is not None:
            vide += 1
            if vide >= ecart:
                out.append(_seg(blanc, x0, y0, st, fin))
                st, vide = None, 0
    if st is not None:
        out.append(_seg(blanc, x0, y0, st, fin))
    return out


def _seg(blanc, x0, y0, st, fin):
    rows = np.flatnonzero(blanc[:, st:fin + 1].any(1))
    return (x0 + st, x0 + fin, y0 + 3 + int(rows[0]), y0 + 3 + int(rows[-1]))


def _forme(rgb, seg):
    x0, x1, h, b = seg
    return rgb[h:b + 1, x0:x1 + 1].min(-1) >= BLANC


def _rogner(m):
    r, c = np.flatnonzero(m.any(1)), np.flatnonzero(m.any(0))
    return m[r[0]:r[-1] + 1, c[0]:c[-1] + 1] if len(r) else m


def _iou(a, b):
    """Recouvrement de deux formes de même hauteur (la plus étroite glisse sur l'autre)."""
    if a.shape[0] != b.shape[0]:
        return 0.0
    if a.shape[1] > b.shape[1]:
        a, b = b, a
    best = 0.0
    for dx in range(b.shape[1] - a.shape[1] + 1):
        bb = b[:, dx:dx + a.shape[1]]
        u = int((a | bb).sum())
        if u:
            best = max(best, float((a & bb).sum()) / u)
    return best * a.shape[1] / b.shape[1]


def _icone(m):
    """'headshot', 'mur' ou None pour une forme de 24 x 24 environ."""
    m = _rogner(m)
    best, nom = 0.0, None
    for n, ref in ICONES_FIXES.items():
        h, w = min(m.shape[0], ref.shape[0]), min(m.shape[1], ref.shape[1])
        u = int((m[:h, :w] | ref[:h, :w]).sum())
        v = float((m[:h, :w] & ref[:h, :w]).sum()) / u if u else 0.0
        if v > best:
            best, nom = v, n
    return nom if best >= ICONE_IOU else None


def _icone_seg(rgb, seg, y0):
    """Pour une forme entre l'arme et la pointe : (True, nom) si c'est une icône, (False, None) sinon.
    Une icône inconnue doit avoir la taille exacte des icônes (24 x 24) ; une petite arme (Classic) non."""
    x0, x1, h, b = seg
    w, hh = x1 - x0 + 1, b - h + 1
    if not (20 <= w <= 27 and 20 <= hh <= 26 and h - y0 <= 8):
        return False, None
    nom = _icone(_forme(rgb, seg))
    if nom:
        return True, nom
    return (23 <= w <= 25 and 23 <= hh <= 25), None


def _est_nom(seg, y0, large=12):
    x0, x1, h, b = seg
    return x1 - x0 + 1 >= large and 8 <= h - y0 <= 17 and 19 <= b - y0 <= 29


def _nom(rgb, y0, seg):
    """Le nom du tueur. Le portrait (cheveux blancs de Jett…) peut toucher le nom : la forme est
    alors recoupée plus finement, et on garde les morceaux de texte collés à droite."""
    if _est_nom(seg, y0):
        return seg
    morceaux = segments_blancs(rgb, y0, seg[0], seg[1] + 1, ecart=3)
    garde = []
    for m in reversed(morceaux):
        if not _est_nom(m, y0, large=2) or (garde and garde[0][0] - m[1] > 8):
            break
        garde.insert(0, m)
    if not garde:
        return None
    nom = (garde[0][0], garde[-1][1], min(m[2] for m in garde), max(m[3] for m in garde))
    return nom if _est_nom(nom, y0) else None


def _jaunes(rgb, y0, x0, x1):
    x0, x1 = max(0, x0), min(rgb.shape[1], x1)
    return int(_proche(rgb[max(0, y0 - 2):y0 + HAUT + 2, x0:x1], JAUNE, 20).sum()) if x1 > x0 else 0


# ── Une ligne ─────────────────────────────────────────────────────────────────

def ligne(rgb, case):
    """Lit la case `case` (0 en haut). Renvoie un dict, ou None si la case est vide ou illisible."""
    y0 = Y0 + case * PAS
    if y0 + HAUT + 2 > rgb.shape[0]:
        return None
    f = frontiere(rgb, y0)
    if f is None:
        return None
    bx, tk, tv = f
    segs = segments_blancs(rgb, y0, bx - 560, bx - 2)
    if segs and segs[-1][1] >= bx - 4:
        return None                       # une forme collée à la pointe : ligne cachée par autre chose
    icones = []
    while segs:
        oui, nom_icone = _icone_seg(rgb, segs[-1], y0)
        if not oui:
            break
        segs.pop()
        icones.insert(0, nom_icone)
    if len(segs) < 2:
        return None
    arme, nom = segs[-1], _nom(rgb, y0, segs[-2])
    if nom is None:
        return None
    gauche = nom[0] - NOM_APRES_BORD
    vsegs = segments_blancs(rgb, y0, bx + 4, DROITE - PORTRAIT_L + 2)
    vnoms = [s for s in vsegs if _est_nom(s, y0)]
    if not vnoms:
        return None
    vnom = (vnoms[0][0], vnoms[-1][1], min(s[2] for s in vnoms), max(s[3] for s in vnoms))
    jk = _jaunes(rgb, y0, gauche - 3, gauche + PORTRAIT_L)
    jv = _jaunes(rgb, y0, DROITE - PORTRAIT_L, DROITE + 3)
    ja = _jaunes(rgb, y0, gauche - 160, gauche - 2)
    moi = "tueur" if jk >= 150 else "victime" if jv >= 150 else None
    return {
        "case": case, "x": int(bx), "gauche": int(gauche),
        "tueur": tk, "victime": tv, "moi": moi, "aide": moi is None and ja >= 60,
        "headshot": "headshot" in icones, "mur": "mur" in icones,
        "icones": sum(1 for i in icones if i is None),
        "_arme": _rogner(_forme(rgb, arme)),
        "arme_forme": [int(arme[1] - arme[0] + 1), int(arme[3] - arme[2] + 1)],
        "_nom_t": _rogner(rgb[y0 + 6:y0 + 30, nom[0]:nom[1] + 1].min(-1) >= BLANC),
        "_nom_v": _rogner(rgb[y0 + 6:y0 + 30, vnom[0]:vnom[1] + 1].min(-1) >= BLANC),
        "_y0": y0,
    }


def cle(l):
    """Ce qui ne bouge pas tant que la ligne reste affichée."""
    return (l["case"], l["x"], l["gauche"], l["tueur"], l["victime"], l["moi"], l["aide"], l["headshot"], l["mur"],
            tuple(l["arme_forme"]))


def portrait(rgb, l, cote, marge=0):
    """Portrait du tueur ou de la victime, tourné comme celui du tueur (float32, H x L x 3)."""
    y0 = l["_y0"]
    if cote == "tueur":
        x0 = l["gauche"] - 1
        a = rgb[y0 - marge:y0 + PORTRAIT_H + marge, x0 - marge:x0 + PORTRAIT_L + marge]
    else:
        x1 = DROITE + 1
        a = rgb[y0 - marge:y0 + PORTRAIT_H + marge, x1 - PORTRAIT_L - marge:x1 + marge][:, ::-1]
    return a.astype(np.float32)


# ── Modèles : portraits et armes ──────────────────────────────────────────────

def _fond(a):
    """Pixels du décor derrière le personnage (couleur d'une des équipes) : ignorés dans la comparaison."""
    a = a.astype(np.int16)
    return (np.abs(a - VERT).max(-1) <= 45) | (np.abs(a - ROUGE).max(-1) <= 45)


class Modele:
    __slots__ = ("agent", "image", "garde", "nom")

    def __init__(self, agent, image, nom=""):
        self.agent, self.nom = agent, nom
        self.image = image.astype(np.float32)
        self.garde = ~_fond(image)


def _ecart(region, m):
    """Plus petit écart moyen entre le modèle et la région (le modèle glisse de quelques pixels)."""
    t, g = m.image, m.garde
    h, w = t.shape[:2]
    H, W = region.shape[:2]
    if H < h or W < w or g.sum() < 50:
        return 255.0
    win = np.lib.stride_tricks.sliding_window_view(region, (h, w, 3))[:, :, 0]
    d = (np.abs(win - t).sum(-1) * g).sum((-1, -2)) / (3 * g.sum())
    return float(d.min())


def _slug(nom):
    """'KAY/O' -> 'kay-o', 'Mêlée' -> 'melee' (comme valorant_source.agent_slug)."""
    s = unicodedata.normalize("NFD", str(nom or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


class Modeles:
    """Portraits (de départ + appris) et icônes des armes. Relus si le dossier change."""

    def __init__(self, dossier=PORTRAITS, icones=ICONES):
        self.dossier, self.icones_dir = Path(dossier), Path(icones)
        self._cle = None
        self._vu_a = -1e9
        self.portraits: list[Modele] = []
        self.armes: list[tuple[str, np.ndarray]] = []
        self._lock = threading.Lock()

    def _signature(self):
        out = []
        for d in (self.dossier, self.dossier / "appris", self.icones_dir):
            try:
                out.append(tuple(sorted((p.name, p.stat().st_mtime) for p in d.iterdir() if p.is_file())))
            except OSError:
                out.append(())
        return tuple(out)

    def charger(self, force=False):
        t = time.monotonic()
        if not force and self._cle is not None and t - self._vu_a < 5.0:
            return                            # dossiers relus toutes les 5 s au plus
        self._vu_a = t
        sig = self._signature()
        if sig == self._cle:
            return
        portraits = []
        for d, appris in ((self.dossier, False), (self.dossier / "appris", True)):
            try:
                fichiers = sorted(p for p in d.iterdir() if p.suffix.lower() == ".png")
            except OSError:
                continue
            for p in fichiers:
                agent = p.stem.split("_")[0]
                if appris and not p.stem.endswith("_ok"):
                    continue                  # pas encore confirmé
                try:
                    portraits.append(Modele(agent, np.asarray(Image.open(p).convert("RGB")), p.name))
                except Exception:
                    continue
        armes = []
        try:
            index = json.loads((self.icones_dir / "index.json").read_text(encoding="utf-8"))
        except Exception:
            index = {}
        for fichier, nom in (index.get("armes") or {}).items():
            try:
                a = np.asarray(Image.open(self.icones_dir / fichier).convert("RGBA"))
                m = _rogner(a[..., 3] >= 128)
                if m.size and m.any():
                    armes.append((nom, m))
            except Exception:
                continue
        with self._lock:
            self.portraits, self.armes, self._cle = portraits, armes, sig

    def agents(self):
        return {m.agent for m in self.portraits}


def _redim(m, w, h):
    im = Image.fromarray((m * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)
    return np.asarray(im) >= 128


def arme(forme, armes):
    """Nom de l'arme dont l'icône ressemble le plus à la forme lue, ou None."""
    if forme is None or not forme.size or not armes:
        return None
    h, w = forme.shape
    res = []
    for nom, m in armes:
        r = (m.shape[1] / m.shape[0]) / (w / h)
        if not 0.75 <= r <= 1.33:
            continue
        mm = _redim(m, w, h)
        u = int((mm | forme).sum())
        res.append(((mm & forme).sum() / u if u else 0.0, nom))
    res.sort(reverse=True)
    if not res or res[0][0] < 0.55 or (len(res) > 1 and res[0][0] - res[1][0] < 0.04):
        return None
    return res[0][1]


# ── Le lecteur ────────────────────────────────────────────────────────────────

class Lecteur:
    """Lit le kill feed image après image. Les portraits et l'arme d'une ligne ne sont calculés
    qu'à sa première apparition (la ligne ne bouge pas tant qu'elle reste à l'écran)."""

    def __init__(self, modeles=None, apprendre=True):
        self.modeles = modeles or Modeles()
        self.apprendre = apprendre
        self._vu: dict = {}            # clé de ligne -> (résultat, heure)

    def lire(self, rgb, agents=None, moi=None, now=None):
        h, w = rgb.shape[:2]
        if (w, h) != (LARGEUR, HAUTEUR):
            return []
        now = time.time() if now is None else now
        self.modeles.charger()
        out = []
        for case in range(CASES):
            l = ligne(rgb, case)
            if l is None:
                continue
            k = cle(l)
            old = self._vu.get(k)
            if old is None:
                self._reconnaitre(rgb, l, agents, moi)
                res = {kk: v for kk, v in l.items() if not kk.startswith("_")}
                res["_nom_t"], res["_nom_v"] = l["_nom_t"], l["_nom_v"]
                self._vu[k] = [res, now]
            else:
                old[1] = now
            out.append(self._vu[k][0])
        for k in [k for k, (_, t) in self._vu.items() if now - t > 30]:
            del self._vu[k]
        return out

    # Agents : les 5 de l'équipe d'après le client Riot ; sinon tous les modèles.
    def _reconnaitre(self, rgb, l, agents, moi):
        l["arme"] = arme(l["_arme"], self.modeles.armes)
        connus = self.modeles.agents()
        for cote in ("tueur", "victime"):
            equipe = l[cote]
            cands = None
            if agents and len(agents) == 2:
                cands = agents[0] if equipe == "allie" else agents[1]
            region = portrait(rgb, l, cote, marge=3)
            agent = None
            if l["moi"] == cote and moi:
                agent = moi
            else:
                agent = self._agent(region, cands, connus)
            if agent is None and cands and l["moi"] != cote:
                manquants = [c for c in cands if c not in connus]
                if len(manquants) == 1 and self._tous_loin(region, cands):
                    agent = manquants[0]
            l["agent_" + cote] = agent
            if self.apprendre and agent and (agent not in connus or l["moi"] == cote):
                self._noter(agent, equipe, portrait(rgb, l, cote))

    def _distances(self, region, cands):
        d = {}
        for m in self.modeles.portraits:
            if cands is not None and m.agent not in cands:
                continue
            v = _ecart(region, m)
            if v < d.get(m.agent, 999):
                d[m.agent] = v
        return d

    def _agent(self, region, cands, connus):
        d = sorted((v, a) for a, v in self._distances(region, cands).items())
        if not d or d[0][0] > AGENT_SUR:
            return None
        if len(d) > 1 and d[1][0] - d[0][0] < AGENT_ECART:
            return None
        return d[0][1]

    def _tous_loin(self, region, cands):
        d = self._distances(region, cands)
        return bool(d) and min(d.values()) > AGENT_AUTRE

    def _noter(self, agent, equipe, image):
        """Garde un portrait appris. Il devient un modèle (« _ok ») quand un deuxième portrait du même
        agent lui ressemble ; au plus APPRIS_MAX modèles confirmés par agent et par couleur."""
        if image.shape[:2] != (PORTRAIT_H, PORTRAIT_L) or float(image.std()) < 12:
            return
        d = self.modeles.dossier / "appris"
        try:
            d.mkdir(parents=True, exist_ok=True)
            fichiers = sorted(d.glob(f"{_slug(agent)}_{equipe}_*.png"))
        except OSError:
            return
        ok = [p for p in fichiers if p.stem.endswith("_ok")]
        if len(ok) >= APPRIS_MAX:
            return
        m = Modele(agent, image)
        for p in fichiers:
            if p.stem.endswith("_ok"):
                continue
            try:
                autre = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
            except Exception:
                continue
            region = np.pad(autre, ((3, 3), (3, 3), (0, 0)), mode="edge")
            if _ecart(region, m) <= APPRIS_PAREIL:
                try:
                    p.rename(p.with_name(p.stem + "_ok.png"))
                except OSError:
                    pass
                self.modeles.charger(force=True)
                return
        attente = [p for p in fichiers if not p.stem.endswith("_ok")]
        for p in attente[:max(0, len(attente) - 5)]:
            try:
                p.unlink()                    # 6 portraits en attente au plus
            except OSError:
                pass
        n = hashlib.sha1(image.tobytes()).hexdigest()[:8]
        try:
            Image.fromarray(image.astype(np.uint8)).save(d / f"{_slug(agent)}_{equipe}_{n}.png")
        except OSError:
            pass
        self.modeles.charger(force=True)


_lecteur = None


def lire(rgb, agents=None, moi=None, now=None):
    """Lignes du kill feed, de haut en bas. agents = (5 slugs alliés, 5 slugs ennemis) du client Riot,
    moi = slug de ton agent. Les clés qui commencent par « _ » ne sont pas faites pour le journal."""
    global _lecteur
    if _lecteur is None:
        _lecteur = Lecteur()
    return _lecteur.lire(rgb, agents, moi, now)


# ── Suivi d'une partie : les nouvelles éliminations ───────────────────────────

class Suivi:
    """Transforme les lectures successives en éliminations. Une ligne compte quand elle est vue deux
    lectures de suite pareille (une ligne qui arrive ou une image abîmée ne compte pas). Les joueurs
    sont reconnus à la forme de leur nom : « a1 », « a2 »… pour les alliés, « e1 »… pour les ennemis.

    Chaque élimination porte aussi ce qu'elle veut dire pour toi :
      premier    première élimination de la manche
      serie      tes éliminations dans la manche, en comptant celle-ci (toi tueur)
      fois       toi tueur : combien de fois tu as tué ce joueur dans la partie ;
                 toi victime : combien de fois ce joueur t'a tué
      hs_serie   tes headshots de suite (toi tueur)
      venge      toi tueur : tu viens de tuer celui qui a tué un allié il y a moins de 5 s
                 ({"agent": agent de l'allié, "s": secondes})
      me_venge   un allié vient de tuer celui qui t'a tué il y a moins de 5 s ({"agent": agent de l'allié, "s"})"""

    CONFIRME = 2          # lectures de suite
    OUBLI_S = 20.0        # une ligne disparue depuis ce temps peut revenir comme nouvelle
    DOUBLON_S = 20.0      # même tueur, même victime, même manche, à moins de 20 s : la même
    TRADE_S = 5.0         # « vengé » : dans les 5 s (comme les fiches de coaching)

    def __init__(self):
        self.reset(None)

    def reset(self, match):
        self.match = match
        self.joueurs: list[dict] = []          # {"id", "equipe", "nom", "agent", "moi"}
        self.kills: list[dict] = []
        self._attente: dict = {}               # clé -> (nombre de lectures, heure)
        self._comptees: dict = {}              # clé -> heure de la dernière vue
        self.manche = None

    def joueur(self, equipe, forme, agent=None, moi=False):
        """Numéro du joueur à ce nom (créé s'il est nouveau). L'agent reconnu est gardé."""
        best, bj = 0.0, None
        for j in self.joueurs:
            if j["equipe"] != equipe or abs(j["nom"].shape[1] - forme.shape[1]) > 1:
                continue
            v = _iou(j["nom"], forme)
            if v > best:
                best, bj = v, j
        if bj is None or best < NOM_IOU:
            bj = {"id": f"{'a' if equipe == 'allie' else 'e'}{sum(1 for j in self.joueurs if j['equipe'] == equipe) + 1}",
                  "equipe": equipe, "nom": forme, "agent": None, "moi": False}
            self.joueurs.append(bj)
        if agent and not bj["agent"]:
            bj["agent"] = agent
        if moi:
            bj["moi"] = True
        return bj

    def maj(self, lignes, now, manche=None, match=None):
        """Nouvelles éliminations (liste de dicts) d'après les lignes lues maintenant."""
        if match != self.match:
            self.reset(match)
        if manche is not None and manche != self.manche:
            self.manche = manche
        out = []
        vues = set()
        for l in lignes:
            k = cle(l)
            vues.add(k)
            if k in self._comptees:
                self._comptees[k] = now
                continue
            n, t = self._attente.get(k, (0, now))
            n = n + 1 if now - t <= 1.6 else 1
            self._attente[k] = (n, now)
            if n < self.CONFIRME:
                continue
            del self._attente[k]
            self._comptees[k] = now
            ev = self._kill(l, now)
            if ev:
                out.append(ev)
        for k in [k for k, (_, t) in self._attente.items() if k not in vues and now - t > 1.6]:
            del self._attente[k]
        for k in [k for k, t in self._comptees.items() if now - t > self.OUBLI_S]:
            del self._comptees[k]
        return out

    def _kill(self, l, now):
        jt = self.joueur(l["tueur"], l["_nom_t"], l.get("agent_tueur"), l["moi"] == "tueur")
        jv = self.joueur(l["victime"], l["_nom_v"], l.get("agent_victime"), l["moi"] == "victime")
        for k in reversed(self.kills):
            if now - k["t"] > self.DOUBLON_S:
                break
            if k["manche"] == self.manche and k["j_tueur"] == jt["id"] and k["j_victime"] == jv["id"]:
                return None
        manche = [k for k in self.kills if k["manche"] == self.manche] if self.manche is not None else []
        ev = {"t": round(now, 2), "manche": self.manche, "n": len(manche) + 1 if self.manche is not None else None,
              "tueur": l["tueur"], "victime": l["victime"], "moi": l["moi"], "aide": l["aide"],
              "headshot": l["headshot"], "mur": l["mur"], "arme": l.get("arme"), "arme_forme": l["arme_forme"],
              "j_tueur": jt["id"], "j_victime": jv["id"],
              "agent_tueur": l.get("agent_tueur") or jt["agent"], "agent_victime": l.get("agent_victime") or jv["agent"]}
        ev["premier"] = self.manche is not None and not manche
        recents = [k for k in manche if 0 <= now - k["t"] <= self.TRADE_S]
        if ev["moi"] == "tueur":
            ev["serie"] = 1 + sum(1 for k in manche if k["moi"] == "tueur")
            ev["fois"] = 1 + sum(1 for k in self.kills if k["moi"] == "tueur" and k["j_victime"] == jv["id"])
            n = 0
            for k in reversed(self.kills):
                if k["moi"] != "tueur":
                    continue
                if not k["headshot"]:
                    break
                n += 1
            ev["hs_serie"] = n + 1 if ev["headshot"] else 0
            for k in reversed(recents):
                if k["victime"] == "allie" and k["moi"] != "victime" and k["j_tueur"] == jv["id"]:
                    ev["venge"] = {"agent": k["agent_victime"], "s": round(now - k["t"], 1)}
                    break
        elif ev["moi"] == "victime":
            ev["fois"] = 1 + sum(1 for k in self.kills if k["moi"] == "victime" and k["j_tueur"] == jt["id"])
        elif ev["tueur"] == "allie":
            for k in reversed(recents):
                if k["moi"] == "victime" and k["j_tueur"] == jv["id"]:
                    ev["me_venge"] = {"agent": ev["agent_tueur"], "s": round(now - k["t"], 1)}
                    break
        self.kills.append(ev)
        del self.kills[:-300]
        return ev


def public(l):
    """Une ligne lue, sans ce qui ne va pas au journal (formes, images)."""
    return {k: v for k, v in l.items() if not k.startswith("_")}


# ── Icônes des armes (valorant-api.com) ───────────────────────────────────────

def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "BoxScreen/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def telecharger_icones(dossier=ICONES, log=print):
    """Icônes du kill feed : armes (killStreamIcon) et compétences des agents (displayIcon)."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    index = {"armes": {}, "source": "valorant-api.com", "at": int(time.time())}
    armes = json.loads(_get("https://valorant-api.com/v1/weapons?language=fr-FR")).get("data") or []
    for w in armes:
        url, nom = w.get("killStreamIcon"), w.get("displayName")
        if not url or not nom:
            continue
        f = f"arme_{_slug(nom)}.png"
        (dossier / f).write_bytes(_get(url))
        index["armes"][f] = nom
    agents = json.loads(_get("https://valorant-api.com/v1/agents?isPlayableCharacter=true&language=fr-FR")).get("data") or []
    for a in agents:
        for c in a.get("abilities") or []:
            url, nom = c.get("displayIcon"), c.get("displayName")
            if not url or not nom or c.get("slot") == "Passive":
                continue
            f = f"capacite_{_slug(a.get('displayName'))}_{_slug(c.get('slot'))}.png"
            (dossier / f).write_bytes(_get(url))
            index["armes"][f] = f"{nom} ({a.get('displayName')})"
    (dossier / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"{len(index['armes'])} icônes dans {dossier}")
    return index


# ── Vérification sur des captures ─────────────────────────────────────────────

def _lire_image(p):
    return np.asarray(Image.open(p).convert("RGB"))


def verifier(dossier=None, sortie=None, log=print):
    """Lit toutes les captures d'un dossier ; planche de chaque ligne lue avec ce qui a été compris."""
    from PIL import ImageDraw
    dossier = Path(dossier or HERE / "captures_valo")
    sortie = Path(sortie or HERE / "killfeed_verifie.png")
    fichiers = sorted(p for p in dossier.glob("*.png"))
    lect = Lecteur(apprendre=False)
    suivi = Suivi()
    vues, data = [], []
    for p in fichiers:
        try:
            rgb = _lire_image(p)
        except Exception:
            continue
        lignes = lect.lire(rgb, now=0.0)
        for l in lignes:
            jt = suivi.joueur(l["tueur"], l["_nom_t"], l.get("agent_tueur"))
            jv = suivi.joueur(l["victime"], l["_nom_v"], l.get("agent_victime"))
            data.append({"image": p.name, **public(l), "j_tueur": jt["id"], "j_victime": jv["id"]})
            y0 = Y0 + l["case"] * PAS
            vues.append(Image.fromarray(rgb[y0 - 3:y0 + HAUT + 3, 1300:1920]))
        lect._vu.clear()
    if not vues:
        log("aucune ligne lue")
        return data
    W, H = 620 + 330, HAUT + 6
    planche = Image.new("RGB", (W, H * len(vues)), (20, 20, 20))
    dr = ImageDraw.Draw(planche)
    for i, (v, d) in enumerate(zip(vues, data)):
        planche.paste(v, (0, i * H))
        t = (f"{'A' if d['tueur'] == 'allie' else 'E'}>{'A' if d['victime'] == 'allie' else 'E'} "
             f"{d['j_tueur']}:{d.get('agent_tueur') or '?'} > {d['j_victime']}:{d.get('agent_victime') or '?'}")
        t2 = " ".join(x for x in (
            "MOI-" + d["moi"] if d["moi"] else "", "aide" if d["aide"] else "",
            "HS" if d["headshot"] else "", "mur" if d["mur"] else "",
            (d.get("arme") or "arme?") + f" {d['arme_forme'][0]}x{d['arme_forme'][1]}") if x)
        dr.text((626, i * H + 4), t, fill=(255, 255, 120))
        dr.text((626, i * H + 20), t2, fill=(180, 220, 255))
    planche.save(sortie)
    sortie.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"{len(data)} lignes lues dans {len(fichiers)} captures -> {sortie.name}")
    return data


def main(argv):
    if "--icones" in argv:
        telecharger_icones()
        return 0
    if "--verifie" in argv:
        i = argv.index("--verifie")
        verifier(argv[i + 1] if len(argv) > i + 1 else None)
        return 0
    if "--test" in argv:
        lect = Lecteur(apprendre=False)
        for p in argv[argv.index("--test") + 1:]:
            print(p)
            for l in lect.lire(_lire_image(p), now=0.0):
                print("  ", json.dumps(public(l), ensure_ascii=False))
            lect._vu.clear()
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
