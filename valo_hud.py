"""Lecture du HUD de Valorant par capture d'écran (expérimental, Box Screen).

Lit des zones fixes de l'écran en 1920 x 1080 : score, chrono (ou spike posée),
joueurs en vie de chaque côté, vie, bouclier, munitions, crédits, points
d'ultime, compétences dispo, si tu regardes un coéquipier après ta mort, et
dans le menu d'achat tes crédits et le « minimum à la prochaine manche ».
Dans le tableau Tab : ultime, K/D/A, crédits et agent de chaque ligne (icône
comparée aux images de agents_icons/). En haut à droite, le kill feed
(valo_killfeed.py : qui tue qui, toi, headshot, arme, agents).

Les chiffres sont reconnus par comparaison avec des modèles de la police du
jeu (valo_hud_glyphs.json), sans OCR lourd. Une valeur douteuse donne None
plutôt qu'un faux chiffre.

Utilisation :
    python valo_hud.py --test capture1.png capture2.png   lit des captures
    python valo_hud.py --bench 60                         mesure 2 lectures/s pendant 60 s
    python valo_hud.py --bench 60 --hz 1                  idem, 1 lecture/s
    python valo_hud.py --live                             affiche les lectures en direct
    python valo_hud.py --learn capture.png credits 9000   ajoute un modèle de chiffres

Capture : dxcam si installé (le plus rapide, `pip install dxcam`), sinon mss,
sinon Pillow (ImageGrab). Si les images sortent noires, passe Valorant en
« Plein écran fenêtré ».
"""
from __future__ import annotations

import base64
import itertools
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
GLYPHS_FILE = HERE / "valo_hud_glyphs.json"
BASE_W, BASE_H = 1920, 1080
G = 20                       # taille des modèles normalisés (G x G)

# Zones en 1920 x 1080 : (x0, y0, x1, y1)
ZONES = {
    "score_ally":   (790, 32, 858, 68),
    "timer":        (915, 28, 1005, 66),
    "score_enemy":  (1064, 32, 1130, 68),
    "health":       (574, 1000, 652, 1050),
    "shield":       (545, 1017, 566, 1034),
    "ammo":         (1250, 996, 1329, 1050),
    "reserve":      (1350, 1012, 1400, 1040),
    "credits":      (1770, 1032, 1876, 1058),
    "shop_credits": (300, 216, 382, 248),
    "shop_min":     (300, 258, 384, 284),
}
# Tableau des scores (Tab) : 5 lignes alliées puis 5 ennemies, colonnes fixes.
SB_ROWS = (356, 390, 424, 458, 492, 586, 620, 654, 688, 722)
SB_COLS = {"ult": (830, 915), "k": (936, 970), "d": (976, 1010), "a": (1016, 1050),
           "cr": (1200, 1275)}
for _i, _y in enumerate(SB_ROWS):
    for _f, (_x0, _x1) in SB_COLS.items():
        # Bande serrée (chiffres de y-5 à y+4) : les traits des lignes voisines restent dehors.
        ZONES[f"sb{_i}_{_f}"] = (_x0, _y - 7, _x1, _y + 5)
SB_ZONES = {z for z in ZONES if z.startswith("sb")}

# Seuil plancher de blancheur par zone (le texte du HUD est blanc). Le bandeau
# du haut a un fond clair : seul le blanc presque pur compte.
FLOORS = {"shop_min": 100, "shield": 100, "score_ally": 232, "timer": 232, "score_enemy": 232,
          "health": 200, "ammo": 200, "reserve": 190, "credits": 190,
          **{z: 110 for z in SB_ZONES}}
DEFAULT_FLOOR = 150
# Hauteur des chiffres (px) dans chaque zone, mesurée sur de vraies captures.
EXPECTED_H = {"score_ally": 20, "score_enemy": 20, "timer": 25, "health": 33, "shield": 13,
              "ammo": 33, "reserve": 14, "credits": 13, "shop_credits": 17, "shop_min": 10,
              **{z: 10 for z in SB_ZONES}}
# Gros chiffres : on efface les traits fins du cadre du HUD (1 à 2 px).
OPEN_ZONES = {"timer", "health", "ammo"}
# Zones où le symbole ¤ peut précéder le nombre.
CURRENCY_ZONES = {"credits", "shop_credits", "shop_min"} | {z for z in SB_ZONES if z.endswith("_cr")}
# Zones où le symbole ¤ est toujours là : le premier caractère est écarté d'office.
CURRENCY_ALWAYS = {z for z in SB_ZONES if z.endswith("_cr")}

ULT_C, ULT_Y = 1128, 1033            # centre de la rangée des losanges sous le X
ABILITY_Y = 1045
ABILITY_X = {"Q": 790, "E": 903, "C": 1016, "X": 1129}
# Les cases sont toujours dans l'ordre du jeu (sort 1, sort 2, signature, ulti), quelles que soient les
# touches de Hedi : « Q E C X » ci-dessus sont des noms de cases, pas les lettres affichées sous les sorts.
CHARGE_Y = ABILITY_Y - 3              # barre sous chaque sort : un segment par charge, vert si prête
CHARGE_HALF = 56                      # demi-largeur d'une case
CHARGE_MIN = 10                       # un segment fait au moins 10 px (2 charges : ~34 px, 1 charge : ~72 px)
SHOP_PANEL = (40, 120, 380, 210)     # fond sombre du panneau joueur dans le menu d'achat
# Portraits du bandeau du haut, du plus proche du score au plus éloigné. Les morts
# disparaissent et les vivants se serrent vers le centre.
ALLY_SLOTS = (729, 664, 597, 531, 465)
ENEMY_SLOTS = (1191, 1256, 1323, 1389, 1455)
PORTRAIT_Y = (32, 70)
PORTRAIT_MIN_STD = 46                # un portrait est très contrasté, une case vide non
SPECTATE_MIN_IOU = 0.4               # texte « SWITCH PLAYER » en bas à gauche
SHOP_MIN_IOU = 0.4                   # texte « MIN NEXT ROUND » du menu d'achat
SB_MIN_IOU = 0.4                     # en-têtes « ULTIMATE … CREDS » du tableau Tab


# ---------------------------------------------------------------- image

def _whiteness(rgb):
    rgb = rgb.astype(np.int16)
    mn = rgb.min(2)
    mx = rgb.max(2)
    return np.clip(mn - (mx - mn), 0, 255).astype(np.uint8)   # pénalise la couleur


def _otsu(g):
    h = np.bincount(g.ravel(), minlength=256).astype(np.float64)
    w0 = np.cumsum(h)
    w1 = w0[-1] - w0
    m = np.cumsum(h * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        mu0 = m / w0
        mu1 = (m[-1] - m) / w1
        var = w0 * w1 * (mu0 - mu1) ** 2
    var[~np.isfinite(var)] = 0
    return int(np.argmax(var))


def _min_rg(rgb):
    """Texte blanc ou jaune (ta ligne dans le tableau) sur fond turquoise ou rouge."""
    rgb = rgb.astype(np.int16)
    return np.minimum(rgb[..., 0], rgb[..., 1]).astype(np.uint8)


def _binarize(rgb, floor, opening=False, channel=None):
    g = (channel or _whiteness)(rgb)
    m = g > max(_otsu(g), floor)
    if opening:
        # ouverture 2 x 2 : ne garde que les pixels couverts par un carré 2 x 2 plein
        core = m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]
        o = np.zeros_like(m)
        o[:-1, :-1] |= core
        o[1:, :-1] |= core
        o[:-1, 1:] |= core
        o[1:, 1:] |= core
        m = o
    return m


def _zone_glyphs(rgb, zone):
    """Caractères d'une zone : [(":" ou ".", None) ou ("?", vecteur)].
    Les chiffres d'un nombre ont tous le même haut et le même bas : un morceau qui
    dépasse vient du décor. Loin du nombre, on l'ignore ; collé au nombre, la
    lecture n'est pas fiable et la zone est rendue vide."""
    x0, y0, x1, y1 = ZONES[zone]
    mask = _binarize(rgb[y0:y1, x0:x1], FLOORS.get(zone, DEFAULT_FLOOR), zone in OPEN_ZONES,
                     _min_rg if zone in SB_ZONES else None)
    segs = _segments(mask)
    if not segs:
        return []
    # Les chiffres de chaque zone ont une hauteur connue : un morceau bien plus grand
    # ou bien plus petit ne peut pas servir de référence.
    exp = EXPECTED_H.get(zone)
    sized = [s for s in segs if (exp is None or 0.7 * exp <= s[3] - s[2] <= 1.3 * exp)
             and s[1] - s[0] > max(2, round(0.12 * (s[3] - s[2])))]
    if not sized:
        return []
    tall_seg = max(sized, key=lambda s: s[3] - s[2])
    tall = tall_seg[3] - tall_seg[2]
    if tall < 7:
        return []
    t_ref, b_ref = tall_seg[2], tall_seg[3]
    tol = max(2, round(0.12 * tall))
    out, kept_x, junk_x = [], [], []
    currency_skipped = False
    for sx0, sx1, t, b in segs:
        h, w = b - t, sx1 - sx0
        if h <= 0.35 * tall and w <= 0.35 * tall:
            if zone == "timer" and abs(b - b_ref) <= 2:
                out.append((".", None))      # chrono à décimales (« 26.34 »)
            continue                         # virgule, poussière
        if w <= max(2, 0.22 * h) and h < 0.9 * tall and abs(b - b_ref) <= tol:
            if zone == "timer":
                out.append((":", None))      # deux-points
            continue
        if w <= max(2, round(0.12 * tall)):
            continue                         # trait de 1 ou 2 px (virgule étirée, bord) : jamais un chiffre
        if abs(t - t_ref) > tol or abs(b - b_ref) > tol or w > 1.3 * tall or h > 1.3 * tall:
            if zone in CURRENCY_ZONES and not kept_x and not junk_x and h >= 0.4 * tall:
                currency_skipped = True
                continue                     # symbole ¤ devant les crédits
            junk_x.append((sx0, sx1))        # morceau de décor
            continue
        out.append(("?", _norm(mask[t:b, sx0:sx1]).ravel()))
        kept_x.append((sx0, sx1))
    if kept_x and junk_x:
        lo, hi = kept_x[0][0], kept_x[-1][1]
        gap = 0.5 * tall
        if any(j1 > lo - gap and j0 < hi + gap for j0, j1 in junk_x):
            return []
    if zone in CURRENCY_ALWAYS and not currency_skipped and out and out[0][0] == "?":
        out = out[1:]                        # le symbole ¤
    return out


def _segments(mask):
    """Découpe en caractères par colonnes vides. Renvoie [(x0, x1, y0, y1)]."""
    cols = mask.any(0)
    out, start = [], None
    for i, v in enumerate(list(cols) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            rows = np.nonzero(mask[:, start:i].any(1))[0]
            out.append((start, i, int(rows[0]), int(rows[-1]) + 1))
            start = None
    return out


def _holes(vec):
    """Nombre de trous d'un caractère normalisé (0 pour 1, 1 pour 0, 2 pour 8…).
    Nombre d'Euler par motifs 2 x 2, en supposant un seul morceau d'encre."""
    m = np.pad(vec.reshape(G, G) > 0.5, 1).astype(np.int8)
    a, b, c, d = m[:-1, :-1], m[:-1, 1:], m[1:, :-1], m[1:, 1:]
    s = a + b + c + d
    euler = (int((s == 1).sum()) - int((s == 3).sum()) - 2 * int(((s == 2) & (a == d)).sum())) // 4
    return max(0, 1 - euler)


def _norm(mask):
    """Recadre un caractère et le ramène à G x G en gardant ses proportions."""
    ys, xs = np.nonzero(mask)
    m = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = m.shape
    nw = max(1, min(G, round(w * G / h)))
    im = Image.fromarray((m * 255).astype(np.uint8)).resize((nw, G), Image.BILINEAR)
    out = np.zeros((G, G), np.float32)
    off = (G - nw) // 2
    out[:, off:off + nw] = np.asarray(im, np.float32) / 255.0
    return out


# ---------------------------------------------------------------- modèles

class Glyphs:
    def __init__(self, path=GLYPHS_FILE):
        self.path = Path(path)
        self.items = []                      # [{"c", "src", "zone", "bits"}]
        self.raw_patterns = {}               # motifs fixes (texte « SWITCH PLAYER »…)
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.items = data["glyphs"]
            self.raw_patterns = data.get("patterns", {})
        self._build()

    def _build(self):
        self.patterns = {}
        for name, p in self.raw_patterns.items():
            x0, y0, x1, y1 = p["box"]
            bits = np.unpackbits(np.frombuffer(base64.b64decode(p["bits"]), np.uint8))
            self.patterns[name] = {"box": p["box"], "floor": p.get("floor", 150),
                                   "mask": bits[:(y1 - y0) * (x1 - x0)].reshape(y1 - y0, x1 - x0).astype(bool)}
        if not self.items:
            self.chars, self.mat, self.weight = [], np.zeros((0, G * G), np.float32), np.zeros(0)
            return
        self.chars = [g["c"] for g in self.items]
        self.mat = np.stack([
            np.frombuffer(base64.b64decode(g["bits"]), np.uint8).astype(np.float32) / 255.0
            for g in self.items])
        # Les vrais exemples du jeu passent avant les modèles tirés d'une police proche.
        self.weight = np.array([1.0 if g["src"] == "jeu" else 1.15 for g in self.items], np.float32)
        for g, v in zip(self.items, self.mat):
            if "h" not in g:
                g["h"] = _holes(v)           # mis en cache : le calcul est le plus lent
        self.holes = np.array([g["h"] for g in self.items], np.int8)

    def add(self, c, vec, zone, src="jeu"):
        bits = base64.b64encode((np.clip(vec, 0, 1) * 255).astype(np.uint8).tobytes()).decode()
        self.items.append({"c": c, "src": src, "zone": zone, "bits": bits})

    def save(self):
        data = {"size": G, "glyphs": self.items, "patterns": self.raw_patterns}
        self.path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        self._build()

    def classify(self, vec):
        if not len(self.chars):
            return None, 1.0
        d = np.abs(self.mat - vec.reshape(1, -1)).mean(1) * self.weight
        # Le nombre de trous ne dépend pas de la taille : il départage 0 / 8, 6 / 5…
        d = d + HOLE_PENALTY * (self.holes != _holes(vec))
        i = int(np.argmin(d))
        return self.chars[i], float(d[i])


_GLYPHS = None


def glyphs():
    global _GLYPHS
    if _GLYPHS is None:
        _GLYPHS = Glyphs()
    return _GLYPHS


MAX_DIST = 0.16              # au-delà, le caractère est jugé illisible
HOLE_PENALTY = 0.08


def read_text(rgb, zone):
    """Lit les caractères d'une zone. Renvoie (texte, pire_distance) ou (None, None)."""
    items = _zone_glyphs(rgb, zone)
    if not items:
        return None, None
    text, worst = "", 0.0
    for i, (kind, vec) in enumerate(items):
        if vec is None:
            text += kind
            continue
        c, d = glyphs().classify(vec)
        if c == "¤" and i == 0 and zone in CURRENCY_ZONES:
            continue                         # symbole des crédits : sa forme varie, on l'ignore
        worst = max(worst, d)
        text += c if c is not None else "?"
    return text, worst


def read_number(rgb, zone):
    text, worst = read_text(rgb, zone)
    if text is None or worst is None or worst > MAX_DIST:
        return None
    digits = "".join(ch for ch in text.replace("¤", "") if ch.isdigit())
    if not digits or "?" in text:
        return None
    return int(digits)


def read_timer(rgb):
    """Chrono en secondes : « 1:21 » donne 81, « 26.34 » donne 26.34. None si illisible."""
    text, worst = read_text(rgb, "timer")
    if not text or worst is None or worst > MAX_DIST:
        return None
    if text.count(":") == 1 and "." not in text:
        m, _, s = text.partition(":")
        if m.isdigit() and s.isdigit() and len(s) == 2:
            return int(m) * 60 + int(s)
    if text.count(".") == 1 and ":" not in text:
        a, _, b = text.partition(".")
        if a.isdigit() and b.isdigit() and len(b) == 2:
            return round(int(a) + int(b) / 100, 2)
    return None


def spike_planted(rgb):
    """La spike posée remplace le chrono par une icône rouge."""
    x0, y0, x1, y1 = ZONES["timer"]
    z = rgb[y0:y1, x0:x1].astype(np.int16)
    red = (z[..., 0] >= 170) & (z[..., 1] <= 80) & (z[..., 2] <= 80)
    return int(red.sum()) >= 150


def alive(rgb):
    """Joueurs en vie (alliés, ennemis) d'après les portraits du bandeau du haut."""
    y0, y1 = PORTRAIT_Y
    out = []
    for slots in (ALLY_SLOTS, ENEMY_SLOTS):
        n = 0
        for x in slots:
            if float(rgb[y0:y1, x - 16:x + 16, :3].std()) < PORTRAIT_MIN_STD:
                break
            n += 1
        out.append(n)
    return out


def scoreboard_open(rgb):
    iou = _pattern_iou(rgb, "sb_header")
    return bool(iou is not None and iou >= SB_MIN_IOU)


def _read_ult_cell(rgb, zone):
    """« 6 / 8 » donne (6, 8), « READY » donne "ready"."""
    items = _zone_glyphs(rgb, zone)
    if len(items) == 5:
        return "ready"
    if len(items) != 3:
        return None
    out = []
    for kind, vec in (items[0], items[2]):
        c, d = glyphs().classify(vec)
        if c is None or not c.isdigit() or d > MAX_DIST:
            return None
        out.append(int(c))
    return tuple(out) if out[0] <= out[1] else None


def _is_me(rgb, y):
    """Ta ligne est encadrée d'un trait jaune de 1 px, en haut ET en bas (même quand
    tu es mort). Une ligne voisine n'en touche qu'un des deux."""
    def yellow_line(ys):
        best = 0
        for yy in ys:
            line = rgb[yy, 700:1280].astype(np.int16)
            yel = ((line[:, 0] >= 200) & (line[:, 1] >= 200) & (line[:, 2] <= 190)
                   & (line[:, 0] - line[:, 2] >= 50))
            best = max(best, int(yel.sum()))
        return best >= 300
    return yellow_line((y - 18, y - 17, y - 16)) and yellow_line((y + 16, y + 17, y + 18))


# ---------------------------------------------------------------- agents du tableau Tab
# Chaque ligne commence par l'icône de l'agent. On la compare aux images de agents_icons/
# (une par agent, fond transparent, nommée par le slug : jett.webp, kay-o.png…).
# Avec la liste des 5 agents de l'équipe (client Riot), on cherche la meilleure répartition
# des 5 icônes : c'est le cas normal. Sans liste, on garde l'agent le plus proche
# seulement s'il se détache assez du 2e.
READS_AGENTS = True                  # read_frame accepte agents=(alliés, ennemis)
AGENTS_DIR = HERE / "agents_icons"
AGENT_X, AGENT_DY, AGENT_SIZE = 572, -16, 33     # carré de l'icône (x, décalage depuis le centre de la ligne, côté)
AGENT_MIN_GAP = 0.01                 # sans liste : écart minimal avec le 2e agent le plus proche
_agents = {"key": None, "t": {}}


def agent_templates(folder=None):
    """{slug: (masque, couleurs, somme des carrés)} : images de agents_icons/ réduites à la
    taille de l'icône du tableau. Relu si un fichier change."""
    folder = Path(folder) if folder else AGENTS_DIR
    try:
        files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg"))
        key = (str(folder), tuple((p.name, p.stat().st_mtime) for p in files))
    except OSError:
        return {}
    if _agents["key"] != key:
        t = {}
        for p in files:
            try:
                im = Image.open(p).convert("RGBA").resize((AGENT_SIZE, AGENT_SIZE), Image.BOX)
            except Exception:
                continue
            a = np.asarray(im, dtype=np.float32) / 255
            m = a[..., 3] > 0.6
            if m.sum() >= 20:
                c = a[..., :3][m]
                t[p.stem.lower()] = (m, c, float((c * c).sum()))
        _agents.update(key=key, t=t)
    return _agents["t"]


def _icon_dist(g, tmpl):
    """Écart moyen entre l'icône lue et un modèle, sur la silhouette du modèle.
    La luminosité est ajustée : l'icône d'un joueur mort est assombrie."""
    m, c, cc = tmpl
    gv = g[m]
    k = min(1.3, max(0.25, float((gv * c).sum()) / max(cc, 1e-6)))
    return float(np.abs(gv - k * c).mean())


def row_agent_dists(rgb, y, names=None):
    """{slug: écart} pour l'icône de la ligne centrée sur y."""
    t = agent_templates()
    g = rgb[y + AGENT_DY:y + AGENT_DY + AGENT_SIZE, AGENT_X:AGENT_X + AGENT_SIZE, :3].astype(np.float32) / 255
    if g.shape[:2] != (AGENT_SIZE, AGENT_SIZE):
        return {}
    return {n: _icon_dist(g, t[n]) for n in (names if names is not None else t) if n in t}


def read_sb_agents(rgb, rows_y, candidates=None):
    """Agent (slug) de chaque ligne d'une équipe, None si pas sûr.
    candidates : les 5 agents de l'équipe d'après le client Riot (slugs), dans n'importe quel ordre."""
    t = agent_templates()
    if not t:
        return [None] * len(rows_y)
    cands = [c for c in (candidates or []) if c in t]
    if len(cands) == len(rows_y) == len(set(cands)):
        d = [[row_agent_dists(rgb, y, cands).get(c, 9.0) for c in cands] for y in rows_y]
        best = min(itertools.permutations(range(len(cands))), key=lambda p: sum(d[i][p[i]] for i in range(len(p))))
        return [cands[j] for j in best]
    out = []
    for y in rows_y:
        ds = sorted((v, n) for n, v in row_agent_dists(rgb, y).items())
        out.append(ds[0][1] if len(ds) >= 2 and ds[1][0] - ds[0][0] >= AGENT_MIN_GAP else None)
    return out


def read_scoreboard(rgb, agents=None):
    """Tableau Tab : [alliés, ennemis], 5 joueurs chacun, dans l'ordre affiché.
    Les crédits ennemis sont ceux du début de la manche : ils ne baissent pas
    quand l'ennemi achète. agents : (slugs alliés, slugs ennemis) d'après le client Riot,
    pour savoir quel agent est sur quelle ligne (clé "agent", None si pas sûr)."""
    teams = [[], []]
    for i, y in enumerate(SB_ROWS):
        row = {"ult": _read_ult_cell(rgb, f"sb{i}_ult"),
               "k": read_number(rgb, f"sb{i}_k"), "d": read_number(rgb, f"sb{i}_d"),
               "a": read_number(rgb, f"sb{i}_a"), "credits": read_number(rgb, f"sb{i}_cr")}
        if i < 5 and _is_me(rgb, y):
            row["me"] = True
        teams[i // 5].append(row)
    for ti, team in enumerate(teams):
        cands = agents[ti] if agents and len(agents) > ti else None
        for row, slug in zip(team, read_sb_agents(rgb, SB_ROWS[ti * 5:(ti + 1) * 5], cands)):
            row["agent"] = slug
    return teams


def team_summary(team):
    """Résumé d'une équipe du tableau : argent total (None s'il manque un chiffre),
    ultimes prêts, joueurs lus."""
    creds = [p["credits"] for p in team]
    return {"credits": None if None in creds else sum(creds),
            "ults_ready": sum(1 for p in team if p["ult"] == "ready"),
            "ult_points": sum(p["ult"][0] for p in team if isinstance(p["ult"], tuple))}


def spectating(rgb):
    """Vrai si tu regardes un coéquipier (après ta mort) : le HUD montre alors SES chiffres."""
    iou = _pattern_iou(rgb, "switch_player")
    return None if iou is None else iou >= SPECTATE_MIN_IOU


# ---------------------------------------------------------------- formes

def _is_teal(p):
    r, g, b = (int(v) for v in p[:3])
    return g >= 170 and g - r >= 50 and b >= 120


def _teal_row(row):
    row = row.astype(np.int16)
    return (row[:, 1] >= 170) & (row[:, 1] - row[:, 0] >= 50) & (row[:, 2] >= 120)


def read_ult(rgb):
    """Points d'ultime (chargés, total). Les losanges chargés sont turquoise et se
    remplissent par la gauche ; la rangée est centrée sous le X, un losange tous les 8 px.
    Le premier losange chargé donne donc le nombre total."""
    x0 = ULT_C - 44
    row = _teal_row(rgb[ULT_Y, x0:ULT_C + 45])
    runs, start = [], None
    for i, v in enumerate(list(row) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if 4 <= i - start <= 9:
                runs.append(x0 + (start + i - 1) / 2)
            start = None
    if runs:
        n = int(round((ULT_C - runs[0]) / 4)) + 1
        if not 4 <= n <= 10:
            return None
        grid = [runs[0] + 8 * k for k in range(n)]
        if len(runs) > n or any(abs(runs[k] - grid[k]) > 1.5 for k in range(len(runs))):
            return None
        return len(runs), n
    # Aucun losange chargé : les vides sont un voile clair posé sur le décor.
    for n in range(10, 3, -1):
        grid = [ULT_C - 4 * (n - 1) + 8 * k for k in range(n)]
        if (all(_lighter(rgb, c) for c in grid)
                and not _lighter(rgb, grid[0] - 8) and not _lighter(rgb, grid[-1] + 8)):
            return 0, n
    return None


def _lighter(rgb, cx):
    y = ULT_Y
    c = float(rgb[y - 2:y + 3, cx, :3].astype(np.float32).mean())
    bg = (float(rgb[y - 2, cx - 4, :3].astype(np.float32).mean())
          + float(rgb[y - 2, cx + 4, :3].astype(np.float32).mean())) / 2
    return c - bg > 10


def read_abilities(rgb):
    out = {}
    for k, x in ABILITY_X.items():
        pts = [rgb[ABILITY_Y, x + dx] for dx in (-15, 0, 15)]
        out[k] = sum(_is_teal(p) for p in pts) >= 2
    return out


# Lettres sous les sorts : C, Q et E ne sont pas dans le même ordre selon l'agent (Clove : Q C E, Hush : C Q E).
# Modèles relevés sur une capture 1920 x 1080 (29/11) ; l'ulti est toujours X.
KEY_Y = 1066                          # milieu des lettres
KEY_DX = -3                           # les lettres sont un peu à gauche du centre de la case
KEY_MIN = 0.5                         # ressemblance minimale (part des pixels en commun) pour chaque lettre
KEY_MARGE = 0.25                      # la meilleure répartition doit battre la suivante d'autant
KEY_MODELES = {
    "Q": (".#####.", ".######", "###..##", "##...##", "###..##", "###.###", ".######", "..#####", "......#"),
    "C": (".####", "##.##", "#....", "#....", "#....", "#....", "##.##", ".####"),
    "E": ("#####", "##...", "#....", "#####", "####.", "#....", "##...", "#####"),
}
# Chaque modèle a une bordure vide d'un pixel : un pixel blanc juste à côté de la lettre compte contre elle
# (sinon le C, plus petit, ressemble autant au Q que le Q lui-même).
_KEY_MASKS = {k: np.pad(np.array([[c == "#" for c in r] for r in v]), 1) for k, v in KEY_MODELES.items()}


def _key_scores(rgb, x):
    """Ressemblance de la lettre sous la case (centre x) avec Q, C et E (0 à 1)."""
    cx = x + KEY_DX
    g = _whiteness(rgb[KEY_Y - 10:KEY_Y + 11, cx - 10:cx + 11])
    m = g > max(_otsu(g), 120)
    out = {}
    for k, t in _KEY_MASKS.items():
        th, tw = t.shape
        best = 0.0
        for y0 in range(0, m.shape[0] - th + 1):
            for x0 in range(0, m.shape[1] - tw + 1):
                win = m[y0:y0 + th, x0:x0 + tw]
                union = int((win | t).sum())
                if union:
                    best = max(best, float((win & t).sum()) / union)
        out[k] = best
    return out


def read_keys(rgb):
    """Lettre affichée sous chaque case de sort : {"Q": "C", "E": "Q", "C": "E", "X": "X"} (noms de cases →
    lettres), ou None si la lecture n'est pas sûre. Les trois lettres sont toujours C, Q et E, une par case :
    on garde la répartition qui ressemble le plus, si elle est nette."""
    cases = ("Q", "E", "C")
    sc = {c: _key_scores(rgb, ABILITY_X[c]) for c in cases}
    perms = []
    for p in itertools.permutations("CQE"):
        vals = [sc[c][l] for c, l in zip(cases, p)]
        perms.append((sum(vals), min(vals), p))
    perms.sort(reverse=True)
    tot, low, best = perms[0]
    if low < KEY_MIN or tot - perms[1][0] < KEY_MARGE:
        return None
    return {**dict(zip(cases, best)), "X": "X"}


def read_charges(rgb):
    """Charges prêtes de chaque sort : nombre de segments verts dans la barre sous la case."""
    out = {}
    for k, x in ABILITY_X.items():
        teal = _teal_row(rgb[CHARGE_Y, x - CHARGE_HALF:x + CHARGE_HALF + 1, :3])
        n, run = 0, 0
        for v in list(teal) + [False]:
            if v:
                run += 1
            else:
                n += run >= CHARGE_MIN
                run = 0
        out[k] = n
    return out


def _pattern_iou(rgb, name):
    pat = glyphs().patterns.get(name)
    if not pat:
        return None
    x0, y0, x1, y1 = pat["box"]
    g = _whiteness(rgb[y0:y1, x0:x1])
    q = g > max(_otsu(g), pat.get("floor", 150))
    ref = pat["mask"]
    union = int((q | ref).sum())
    return float((q & ref).sum()) / union if union else 0.0


def shop_open(rgb):
    """Menu d'achat ouvert : le texte « MIN NEXT ROUND » est à sa place."""
    iou = _pattern_iou(rgb, "min_next_round")
    if iou is None:
        x0, y0, x1, y1 = SHOP_PANEL
        return float(rgb[y0:y1, x0:x1].mean()) < 95 and read_number(rgb, "shop_credits") is not None
    return iou >= SHOP_MIN_IOU


# ---------------------------------------------------------------- kill feed
# Lu par valo_killfeed.py (à part : le kill feed a ses propres modèles et sa mémoire des lignes vues).
READS_KILLFEED = True                # read_frame accepte moi= (slug de ton agent), pour le kill feed
_kf = {"mod": None, "err": None}


def read_killfeed(rgb, agents=None, moi=None):
    """Lignes du kill feed (liste, de haut en bas), ou None si valo_killfeed manque ou plante."""
    if _kf["mod"] is None and _kf["err"] is None:
        try:
            import valo_killfeed
            _kf["mod"] = valo_killfeed
        except Exception as e:                            # noqa: BLE001
            _kf["err"] = str(e)
            print(f"[valo_hud] kill feed indisponible : {e}", file=sys.stderr)
    if _kf["mod"] is None:
        return None
    try:
        return _kf["mod"].lire(rgb, agents, moi)
    except Exception as e:                                # noqa: BLE001
        if _kf["err"] != str(e):
            _kf["err"] = str(e)
            print(f"[valo_hud] kill feed : {e}", file=sys.stderr)
        return None


# ---------------------------------------------------------------- lecture complète

def read_frame(rgb, agents=None, moi=None):
    """Lit une image RGB (numpy H x W x 3). Renvoie un dict.
    agents : (slugs alliés, slugs ennemis) du client Riot, pour les agents du tableau Tab et du kill feed.
    moi : slug de ton agent, pour le kill feed."""
    h, w = rgb.shape[:2]
    if (w, h) != (BASE_W, BASE_H):
        return {"ok": False, "error": f"résolution {w}x{h} non gérée (1920x1080 seulement)"}
    if float(rgb[::16, ::16].mean()) < 3:
        return {"ok": False, "error": "image noire (passe Valorant en plein écran fenêtré)"}
    out = {"ok": True}
    out["shop"] = shop_open(rgb)
    out["score"] = [read_number(rgb, "score_ally"), read_number(rgb, "score_enemy")]
    out["timer"] = read_timer(rgb)
    out["spike"] = out["timer"] is None and spike_planted(rgb)
    in_match = out["spike"] or out["timer"] is not None or None not in out["score"]
    out["alive"] = alive(rgb) if in_match else None     # hors match, pas de bandeau
    if out["shop"]:
        out["credits"] = read_number(rgb, "shop_credits")
        out["min_next"] = read_number(rgb, "shop_min")
    else:
        out["spectating"] = spectating(rgb)
        out["scoreboard"] = read_scoreboard(rgb, agents) if scoreboard_open(rgb) else None
        out["credits"] = read_number(rgb, "credits")
        out["health"] = read_number(rgb, "health")
        out["shield"] = read_number(rgb, "shield")
        out["ammo"] = read_number(rgb, "ammo")
        out["reserve"] = read_number(rgb, "reserve")
        out["ult"] = read_ult(rgb)
        out["abilities"] = read_abilities(rgb)
        out["charges"] = read_charges(rgb)
        out["keys"] = read_keys(rgb)
        if in_match:
            out["killfeed"] = read_killfeed(rgb, agents, moi)
    return out


# ---------------------------------------------------------------- capture

class Capturer:
    """Capture de l'écran principal. Essaie dxcam, puis mss, puis Pillow."""

    def __init__(self, prefer=None):
        self.name = None
        self._cam = self._sct = None
        self._last = None
        self._order = [prefer] if prefer else ["dxcam", "mss", "pil"]
        self._next_backend()

    def _next_backend(self):
        """Passe à la méthode de capture suivante qui démarre."""
        while self._order:
            name = self._order.pop(0)
            try:
                getattr(self, "_init_" + name)()
                self.name = name
                return
            except Exception as e:                       # noqa: BLE001
                print(f"[valo_hud] capture {name} indisponible : {e}", file=sys.stderr)
        raise RuntimeError("aucune méthode de capture disponible")

    def _init_dxcam(self):
        import dxcam
        # BGRA = format natif : dxcam n'a pas besoin d'OpenCV pour le convertir.
        self._cam = dxcam.create(output_color="BGRA")
        if self._cam is None:
            raise RuntimeError("dxcam.create a échoué")

    def _init_mss(self):
        import mss
        self._sct = mss.mss()

    def _init_pil(self):
        from PIL import ImageGrab   # noqa: F401

    def grab(self):
        try:
            return self._grab()
        except Exception as e:                           # noqa: BLE001
            # Une méthode qui échoue à la capture est abandonnée pour la suivante.
            print(f"[valo_hud] capture {self.name} en échec ({e}), on passe à la suivante",
                  file=sys.stderr)
            self.close()
            self._cam = self._sct = None
            self._next_backend()
            print(f"[valo_hud] capture : {self.name}", file=sys.stderr)
            return self._grab()

    def _grab(self):
        if self.name == "dxcam":
            f = self._cam.grab()
            if f is None:                 # pas de nouvelle image depuis la dernière fois
                return self._last
            self._last = f[:, :, 2::-1]   # BGRA -> RGB, sans copie
            return self._last
        if self.name == "mss":
            shot = self._sct.grab(self._sct.monitors[1])
            a = np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)
            return a[:, :, 2::-1]        # BGRA -> RGB
        from PIL import ImageGrab
        return np.asarray(ImageGrab.grab().convert("RGB"))

    def close(self):
        try:
            if self._cam is not None:
                self._cam.release()
        except Exception:                                 # noqa: BLE001
            pass


def load_image(path):
    return np.asarray(Image.open(path).convert("RGB"))


# ---------------------------------------------------------------- modes

def _fmt(r):
    if not r.get("ok"):
        return r.get("error", "?")
    parts = [f"score {r['score'][0]}-{r['score'][1]}"]
    t = r.get("timer")
    if r.get("spike"):
        parts.append("spike posée")
    elif isinstance(t, float):
        parts.append(f"chrono {t:.2f}")
    else:
        parts.append("chrono " + (f"{t // 60}:{t % 60:02d}" if t is not None else "?"))
    if r.get("alive"):
        parts.append("en vie {}v{}".format(*r["alive"]))
    parts.append(f"crédits {r.get('credits')}")
    if r["shop"]:
        parts.append(f"menu d'achat, min prochaine manche {r.get('min_next')}")
    else:
        u = r.get("ult")
        ab = "".join(k for k, v in (r.get("abilities") or {}).items() if v) or "-"
        if r.get("spectating"):
            parts.append("tu regardes un coéquipier")
        if r.get("scoreboard"):
            al, en = (team_summary(t) for t in r["scoreboard"])
            parts.append(f"tableau : argent {al['credits']} contre {en['credits']}, "
                         f"ultimes prêts {al['ults_ready']} contre {en['ults_ready']}")
            parts.append("agents : " + " ".join(p.get("agent") or "?" for p in r["scoreboard"][0])
                         + " / " + " ".join(p.get("agent") or "?" for p in r["scoreboard"][1]))
        parts += [f"vie {r.get('health')}", f"bouclier {r.get('shield')}",
                  f"munitions {r.get('ammo')}/{r.get('reserve')}",
                  f"ultime {u[0]}/{u[1]}" if u else "ultime ?", f"compétences {ab}"]
        for l in r.get("killfeed") or []:
            qui = {"tueur": "toi", "victime": "toi"}
            t = qui.get(l.get("moi")) if l.get("moi") == "tueur" else (l.get("agent_tueur") or l["tueur"])
            v = qui.get(l.get("moi")) if l.get("moi") == "victime" else (l.get("agent_victime") or l["victime"])
            parts.append(f"kill feed {t} > {v}" + (" HS" if l.get("headshot") else "")
                         + (f" ({l['arme']})" if l.get("arme") else ""))
    return " | ".join(parts)


def cmd_test(paths):
    for p in paths:
        r = read_frame(load_image(p))
        print(f"{Path(p).name}: {_fmt(r)}")


def _rss_mb():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1e6
    except Exception:                                     # noqa: BLE001
        return None


def cmd_bench(seconds, hz, prefer=None):
    cap = Capturer(prefer)
    print(f"Capture : {cap.name}. Mesure pendant {seconds} s à {hz} lecture(s)/s…")
    period = 1.0 / hz
    grab_ms, read_ms, n, empty = [], [], 0, 0
    rss0 = _rss_mb()
    cpu0, wall0 = time.process_time(), time.perf_counter()
    next_t = wall0
    last = None
    try:
        while time.perf_counter() - wall0 < seconds:
            t0 = time.perf_counter()
            frame = cap.grab()
            t1 = time.perf_counter()
            if frame is None:
                empty += 1
            else:
                last = read_frame(frame)
                read_ms.append((time.perf_counter() - t1) * 1000)
            grab_ms.append((t1 - t0) * 1000)
            n += 1
            if n % max(1, int(hz * 5)) == 0 and last:
                print("  ", _fmt(last))
            next_t += period
            time.sleep(max(0.0, next_t - time.perf_counter()))
    except KeyboardInterrupt:
        pass
    cpu = time.process_time() - cpu0
    wall = time.perf_counter() - wall0
    cap.close()
    rss = _rss_mb()
    ncpu = os.cpu_count() or 1

    def stat(v):
        return f"moyenne {np.mean(v):.1f} ms, max {np.max(v):.1f} ms" if v else "aucune"

    lines = [
        f"Méthode de capture : {cap.name}",
        f"Lectures : {n} en {wall:.0f} s ({empty} sans nouvelle image)",
        f"Capture : {stat(grab_ms)}",
        f"Lecture du HUD : {stat(read_ms)}",
        f"Processeur : {cpu / wall * 100:.1f} % d'un cœur, soit {cpu / wall * 100 / ncpu:.2f} % "
        f"de tout le processeur ({ncpu} cœurs logiques)",
        f"Mémoire : {rss:.0f} Mo" + (f" (dont {rss - rss0:.0f} Mo pendant la mesure)" if rss0 else "")
        if rss else "Mémoire : psutil absent",
    ]
    print("\n".join(lines))
    (HERE / "valo_hud_bench.txt").write_text(
        time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"Résultat enregistré dans {HERE / 'valo_hud_bench.txt'}")


def cmd_live(hz, prefer=None):
    cap = Capturer(prefer)
    print(f"Capture : {cap.name}. Ctrl+C pour arrêter.")
    try:
        while True:
            f = cap.grab()
            if f is not None:
                print(json.dumps(read_frame(f), ensure_ascii=False), flush=True)
            time.sleep(1.0 / hz)
    except KeyboardInterrupt:
        pass
    finally:
        cap.close()


def learn(rgb, zone, label, store=None, src="jeu"):
    """Ajoute les caractères d'une zone comme modèles. `label` = texte attendu,
    sans virgules (ex. « 9000 », « ¤800 », « 1:21 »). Renvoie le nombre ajouté."""
    store = store or glyphs()
    keep = _zone_glyphs(rgb, zone)
    label = label.replace(",", "")
    if (zone in CURRENCY_ZONES and len(keep) == len(label) + 1 and keep[0][0] == "?"
            and not label.startswith("¤")):
        label = "¤" + label
    if len(keep) != len(label):
        raise ValueError(f"{zone} : {len(keep)} caractères trouvés pour « {label} »")
    added = 0
    for (kind, vec), c in zip(keep, label):
        if vec is not None:
            store.add(c, vec, zone, src)
            added += 1
    return added


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Lecture du HUD de Valorant (Box Screen)")
    ap.add_argument("--test", nargs="+", metavar="IMAGE")
    ap.add_argument("--bench", type=float, metavar="SECONDES")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--learn", nargs=3, metavar=("IMAGE", "ZONE", "TEXTE"))
    ap.add_argument("--hz", type=float, default=2.0)
    ap.add_argument("--capture", choices=["dxcam", "mss", "pil"])
    a = ap.parse_args(argv)
    if a.test:
        cmd_test(a.test)
    elif a.bench:
        cmd_bench(a.bench, a.hz, a.capture)
    elif a.live:
        cmd_live(a.hz, a.capture)
    elif a.learn:
        n = learn(load_image(a.learn[0]), a.learn[1], a.learn[2])
        glyphs().save()
        print(f"{n} modèle(s) ajouté(s) dans {GLYPHS_FILE.name}")
    else:
        ap.print_help()


if __name__ == "__main__":
    main(sys.argv[1:])
