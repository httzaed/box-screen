"""Jeu de rythme (touche J) : W pour la grosse caisse, D pour la caisse claire, façon Guitar Hero.

PLAN_SANS_TOKENS.md, idée 3, revue le 11 décembre avec Hedi. Sans IA, sans réseau.

Deux modes :
1. Partition : un morceau analysé (analyse_son.py) et calé sur ce qui joue (rythme_prevu.py). Les notes viennent
   de l'analyse, allégées pour être jouables (`notes()`), et arrivent à l'avance. La difficulté suit les parties :
   intro, couplets et fin seulement sur les temps ; refrains et ponts plus chargés ; une note sur chaque temps puis
   chaque demi-temps pendant une montée ; une note double (W et D) sur un drop ; rien sur une coupure.
   Chaque morceau a un niveau (facile, moyen, dur), calculé une fois d'après le nombre de notes par seconde.
2. Oreille : un morceau pas analysé, ou pas calé. Les grosses caisses détectées en direct (bpm_source) servent de
   notes : rien à l'avance, seulement W.

Le catalogue (J) : le morceau en cours, puis les morceaux analysés rangés par niveau. Choisir un morceau le lance
(phospho_dj, la version YouTube analysée), puis le jeu attend le calage, puis décompte 3, 2, 1.

Notation : parfait à 40 ms près, bien à 90 ms. Deux comptes : les notes couvertes (un « bien » vaut 0,75) et les
frappes justes. Précision = les deux multipliés : taper sans arrêt fait perdre. Combo : frappes justes de suite.

Horloge de la partition (11 décembre, après le premier essai) : la position du lecteur, lissée par rythme_prevu
(`Calage.base`), sans attendre que les kicks entendus tombent juste. Le calage sur les kicks échouait sur les
morceaux où la détection en direct entend aussi la basse. Le décalage du lecteur est rattrapé par le réglage :
Hedi tape W sur chaque temps, 16 fois (`calibrage`), l'écart médian est rangé dans rythme.json et retiré de chaque
frappe. Deux réglages : `retard_partition` (contre les temps de l'analyse, sur l'horloge du lecteur) et
`retard_oreille` (contre les grosses caisses détectées).
Pas de recalage automatique sur les frappes pendant la partie : essayé le 11 décembre, il s'emballait. La page
montre les notes avec le même retard que le juge ; Hedi, qui suit la ligne à l'œil avec un peu de retard, faisait
monter le retard, donc les notes arrivaient plus tard, donc il tapait plus tard... jusqu'à 600 ms.

Les notes (11 décembre, après le journal des premières parties) : posées sur la grille (temps et demi-temps), aux
places du groove, et la caisse claire seulement là où il n'y a pas de grosse caisse : sur les morceaux où la
grosse caisse tape chaque temps, l'analyse entendait une caisse claire sur chaque temps (la grosse caisse qui
déborde). Les analyses pas assez sûres (`fiable()` : tempo instable, coups hors de la grille) ne sont pas dans
le catalogue.

Qui juge : le serveur. La page envoie chaque frappe tout de suite (POST /api/rythme/frappe, avec l'âge de la
frappe en ms) ; l'heure est prise ici, sur la même horloge que rythme_prevu et bpm_source (time.monotonic).
Le clavier (led_fans.py, via `clavier()`) suit l'état de la partie : touches qui s'allument avant la note, vert si
juste, rouge si raté.

Routes : GET /api/rythme/catalogue, /api/rythme/classement, /api/rythme/jeu?id=&apres= ;
POST /api/rythme/nouvelle {cle | en_cours, calibrer}, /api/rythme/frappe {id, piste, age}, /api/rythme/abandon.
Données (hors git) : rythme.json. Phrases : phospho_rythme.toml. Test : python3 -m unittest test_rythme
"""
from bisect import bisect_left
import json
import math
import os
from pathlib import Path
import random
import threading
import time
import tomllib
import uuid

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "rythme.json"
PHRASES = ROOT / "phospho_rythme.toml"

# ── Réglages ────────────────────────────────────────────────────────────────
PARFAIT = 0.045         # s (40 ms au départ ; élargi le 11 décembre après les essais de Hedi : « archi dur »)
BIEN = 0.11             # s : au-delà, la frappe est fausse (90 ms au départ)
VAUT_BIEN = 0.75        # un « bien » compte pour 3/4 de note couverte
ECART = 0.16            # s : écart minimum entre deux notes d'une même piste
ECART_PISTES = 0.09     # s : deux notes de pistes différentes plus proches que ça (sans être ensemble) : on garde la première
ENSEMBLE = 0.035        # s : deux notes de pistes différentes plus proches que ça sont jouées ensemble
SUR_LE_TEMPS = 0.045    # s : un coup de l'analyse « sur » un point de la grille
REGULIER_W = 0.3        # une place de la mesure garde ses grosses caisses si elle en a dans 30 % des mesures au moins
REGULIER_D = 0.35       # pareil pour la caisse claire (35 % : l'analyse en entend plus, dont du bruit)
REGULIER_PLANCHER = 0.12  # jamais une place qui a ce coup dans moins de 12 % des mesures
CAISSE_SEULE_MIN = 0.3  # une caisse claire sans grosse caisse, dans 30 % des mesures au moins à une place, sinon :
                        # la grosse caisse tape chaque temps, et la caisse claire tombe avec elle
STABLE_MAX = 0.1        # analyse fiable : tempo assez stable (tempo_stable de analyse_calcul)
SUR_GRILLE_MIN = 0.75   # analyse fiable : au moins 75 % des coups sur la grille (temps et demi-temps)
CALMES = {"intro", "couplet", "fin"}
NIVEAUX = ((1.3, "facile"), (1.75, "moyen"), (math.inf, "dur"))   # notes par seconde (un tiers des morceaux chacun)
DECOMPTE = 3.0          # s
LANCEMENT_MAX = 25.0    # s pour que le morceau choisi démarre
CALAGE_MAX = 25.0       # s pour avoir la position du lecteur ; sinon on joue à l'oreille
PERDU_MAX = 20.0        # s sans calage en pleine partie : on arrête
SILENCE_MAX = 6.0       # s sans morceau (oreille) : on arrête
SANS_PAGE = 4.0         # s sans nouvelles de la page : partie abandonnée
MIN_NOTES = 20          # en dessous, la partie n'est pas gardée
CALIB_FRAPPES = 16
CALIB_FENETRE = 0.25    # s : une frappe de calibrage doit tomber à 250 ms près d'une grosse caisse
CALIB_DISPERSION = 0.06 # s : écart interquartile maximum des frappes de calibrage
MARGE_OREILLE = 0.06    # s : une grosse caisse est détectée un peu après qu'elle sonne
FORT_OREILLE = 0.6      # à l'oreille, seuls les coups assez forts sont des notes à jouer (la détection en direct
ECART_OREILLE = 0.28    # entend aussi les notes de basse) ; et au moins 280 ms entre deux notes à jouer
GARDER = 50             # parties gardées dans le fichier
ECART_JOURNAL = 0.25    # s : dans le journal, écart d'une frappe à la note la plus proche de sa piste, à 250 ms près
APPRIS_N = 40           # frappes près d'une note, au moins, pour apprendre le décalage d'un morceau
APPRIS_DISPERSION = 0.07  # s : écart interquartile maximum de ces frappes (sinon on n'apprend rien)
APPRIS_MIN = 0.02       # s : en dessous, le morceau est bien calé
APPRIS_PART = 0.7       # on bouge de 70 % de l'écart médian (le reste à la partie suivante)
APPRIS_MAX = 0.1        # s : jamais plus de 100 ms de décalage pour un morceau
LISSAGE = 0.02          # position du lecteur lissée à chaque passage du fil (toutes les 20 ms : environ 1 s)
SAUT_BASE = 0.25        # s : au-delà, la position du lecteur a sauté (on la reprend telle quelle)
JOURNAL = ROOT / "rythme_journal.jsonl"
JOURNAL_MAX = 5_000_000 # octets : au-delà, le journal passe en .1, .2... (rien n'est effacé)
TOUR = 0.02             # s entre deux passages du fil de la partie

_lock = threading.RLock()
_jeu = None
_fil = None
_niveaux = {}           # clé -> (date de l'analyse, niveau, notes par seconde, nombre de notes)


# ── Phrases de Phospho ──────────────────────────────────────────────────────

_phrases = {"mtime": None, "data": {}}


def phrases():
    try:
        mtime = PHRASES.stat().st_mtime_ns
    except OSError:
        return _phrases["data"]
    if mtime != _phrases["mtime"]:
        try:
            _phrases["data"] = tomllib.loads(PHRASES.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            print(f"[Rythme] {PHRASES.name} illisible : {exc}", flush=True)
        _phrases["mtime"] = mtime
    return _phrases["data"]


def dire(cas, rng=random, **valeurs):
    choix = phrases().get(cas) or [""]
    texte = rng.choice(choix if isinstance(choix, list) else [choix])
    try:
        return texte.format(**valeurs)
    except (KeyError, IndexError, ValueError):
        return texte


# ── Données ─────────────────────────────────────────────────────────────────

def lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("retard_partition", None)
    data.setdefault("retard_oreille", None)
    data.setdefault("decalages", {})           # clé -> ms : décalage appris de chaque morceau (notes plus tôt si négatif)
    data.setdefault("partition", {})
    data.setdefault("oreille", {})
    data.setdefault("parties", [])
    return data


def ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


# ── Les notes d'un morceau analysé ──────────────────────────────────────────

def _dans(intervalles, t):
    return any(a <= t < b for a, b in intervalles)


def _proche(liste, t, tol):
    i = bisect_left(liste, t - tol)
    return i < len(liste) and liste[i] <= t + tol


def _partie(parties, t):
    for p in parties:
        if p["debut"] <= t < p["fin"]:
            return p
    return None


def _calme(p):
    return p is None or p.get("nom") in CALMES or (p.get("nom") == "morceau" and (p.get("energie") or 0) < 0.5)


def _grille(a):
    """Les points de la grille : chaque temps, et chaque demi-temps entre deux temps.
    [(heure, position dans la mesure de 0 à 7 : pair = sur le temps, impair = entre deux temps)]."""
    temps = list(a.get("temps") or [])
    mesures = list(a.get("mesures") or [])
    decalage = 0
    if mesures and temps:
        premier = min(range(len(temps)), key=lambda i: abs(temps[i] - mesures[0]))
        decalage = premier % 4
    out = []
    for i, t in enumerate(temps):
        pos = 2 * ((i - decalage) % 4)
        out.append((t, pos))
        if i + 1 < len(temps):
            out.append(((t + temps[i + 1]) / 2, pos + 1))
    return out


def _places(grille, present):
    """Pour chaque place de la mesure (0 à 7), la part des mesures où `present(t)` est vrai à cette place."""
    compte, mesures = [0] * 8, max(1, sum(1 for _, pos in grille if pos == 0))
    for t, pos in grille:
        if present(t):
            compte[pos] += 1
    return [c / mesures for c in compte]


def _groove(part, seuil):
    """(places gardées, places du cœur) d'après la part des mesures qui ont ce coup à chaque place.
    Gardée : au moins `seuil` des mesures, ou la moitié de la place la plus fournie (quand l'analyse entend peu ce
    coup), jamais sous REGULIER_PLANCHER. Cœur : au moins les 3/4 de la place la plus fournie (parties calmes).
    Un coup détecté ailleurs, de temps en temps, est plus souvent du bruit qu'une vraie frappe."""
    haut = max(part) if part else 0
    limite = min(seuil, max(REGULIER_PLANCHER, 0.5 * haut))
    gardees = {pos for pos in range(8) if part[pos] >= limite and part[pos] > 0}
    coeur = {pos for pos in gardees if part[pos] >= 0.75 * haut}
    return gardees, coeur


def notes(a):
    """Les notes jouables d'une analyse : [{"t": s, "p": "W"|"D", "drop": bool}], triées.

    Les notes sont posées sur la grille du morceau (temps et demi-temps de l'analyse) :
    - W là où l'analyse entend une grosse caisse ;
    - D là où elle entend une caisse claire SANS grosse caisse au même endroit (sur les morceaux où la grosse
      caisse tape chaque temps, l'analyse « entend » aussi une caisse claire sur chaque temps : c'est la grosse
      caisse qui déborde, pas une vraie caisse claire) ;
    - seulement aux places de la mesure où ce coup revient souvent (le groove), et dans les parties calmes
      seulement aux places du cœur du groove.
    Montée : caisse claire sur chaque temps, puis chaque demi-temps. Drop : W et D ensemble. Coupure : rien."""
    kicks = sorted(a.get("kicks") or [])
    caisses = sorted(a.get("caisses") or [])
    parties = a.get("parties") or []
    coupures = [tuple(c) for c in a.get("coupures") or []]
    montees = [tuple(m) for m in a.get("montees") or []]
    drops = [d["t"] for d in a.get("drops") or [] if "t" in d]
    grille = _grille(a)
    present = {"W": lambda t: _proche(kicks, t, SUR_LE_TEMPS),
               "D": lambda t: _proche(caisses, t, SUR_LE_TEMPS) and not _proche(kicks, t, SUR_LE_TEMPS)}
    seule = _places(grille, present["D"])
    groove = {"W": _groove(_places(grille, present["W"]), REGULIER_W), "D": _groove(seule, REGULIER_D)}
    if max(seule) < CAISSE_SEULE_MIN:
        # Pas de caisse claire seule : la grosse caisse tape chaque temps (house, disco...). La caisse claire (ou le
        # clap) tombe alors avec elle. On la met là où l'analyse l'entend le plus ; si elle l'entend partout (la
        # grosse caisse qui déborde), sur les temps 2 et 4. La grosse caisse laisse ces places à D : pas d'accords.
        part = _places(grille, lambda t: _proche(caisses, t, SUR_LE_TEMPS))
        haut = max(part) if part else 0
        fortes = {pos for pos in range(8) if haut and part[pos] >= max(REGULIER_D, 0.8 * haut)}
        if len(fortes) > 2:
            fortes = set(max(((0, 4), (2, 6)), key=lambda q: (part[q[0]] + part[q[1]], q == (2, 6))))
        if fortes:
            present["D"] = lambda t: _proche(caisses, t, SUR_LE_TEMPS)
            groove["D"] = (fortes, fortes)
            groove["W"] = (groove["W"][0] - fortes, groove["W"][1] - fortes)
    brut = []
    for t, pos in grille:
        if _dans(coupures, t) or _dans(montees, t) or any(abs(t - d) < 0.2 for d in drops):
            continue
        calme = _calme(_partie(parties, t))
        for piste in ("W", "D"):
            gardees, coeur = groove[piste]
            if pos in (coeur if calme else gardees) and present[piste](t):
                brut.append((t, piste))
    for a_, b_ in montees:
        for t, pos in grille:
            if a_ <= t < b_ and not _dans(coupures, t) and (pos % 2 == 0 or t >= (a_ + b_) / 2):
                brut.append((t, "D"))
    brut.sort()
    out, derniere = [], {"W": -9.0, "D": -9.0}
    for t, p in brut:
        if t - derniere[p] < ECART:
            continue
        autre = derniere["D" if p == "W" else "W"]
        if ENSEMBLE < t - autre < ECART_PISTES:
            continue
        out.append({"t": round(t, 3), "p": p, "drop": False})
        derniere[p] = t
    for d in drops:
        if not _dans(coupures, d):
            out += [{"t": round(d, 3), "p": "W", "drop": True}, {"t": round(d, 3), "p": "D", "drop": True}]
    out.sort(key=lambda n: (n["t"], n["p"]))
    return out


def fiable(a):
    """(vrai ou faux, raison) : l'analyse est-elle assez sûre pour faire une partition ?
    Il faut une grille régulière (tempo stable) et des coups qui tombent sur la grille (sinon c'est du bruit)."""
    if (a.get("tempo_stable") or 0) > STABLE_MAX:
        return False, "tempo pas stable"
    coups = list(a.get("kicks") or []) + list(a.get("caisses") or [])
    points = sorted(t for t, _ in _grille(a))
    if not coups or not points:
        return False, "pas de batterie"
    sur = sum(1 for t in coups if _proche(points, t, SUR_LE_TEMPS)) / len(coups)
    if sur < SUR_GRILLE_MIN:
        return False, "coups hors de la grille"
    return True, ""


def niveau(ns, duree):
    """(niveau, notes par seconde) d'une liste de notes."""
    if not ns:
        return "facile", 0.0
    debut, fin = ns[0]["t"], ns[-1]["t"]
    par_s = len(ns) / max(30.0, min(duree or fin, fin) - debut)
    return next(nom for seuil, nom in NIVEAUX if par_s < seuil), round(par_s, 2)


# ── Le juge ─────────────────────────────────────────────────────────────────

class Juge:
    """Compte une partie. Heures en secondes (du morceau en partition, monotonic en mode oreille)."""

    def __init__(self, liste=None):
        self.notes = [dict(n, etat=None) for n in (liste or [])]
        self.faux = 0
        self.combo = 0
        self.combo_max = 0
        self._i = 0                # les notes avant celle-ci sont toutes jugées

    def ajouter(self, t, piste="W", faible=False):
        """Une note de plus (mode oreille : une grosse caisse détectée). Renvoie son numéro.
        Une note faible peut être frappée (ce n'est pas une fausse frappe), mais elle n'est jamais ratée."""
        self.notes.append({"t": t, "p": piste, "drop": False, "etat": None, "faible": faible})
        return len(self.notes) - 1

    def frappe(self, t, piste):
        """Juge une frappe : {"res": "parfait"|"bien"|"faux", "i": numéro de la note, "ecart_ms"}."""
        meilleur = None
        i = bisect_left([n["t"] for n in self.notes], t - BIEN)
        while i < len(self.notes) and self.notes[i]["t"] <= t + BIEN:
            n = self.notes[i]
            if n["p"] == piste and n["etat"] is None and (meilleur is None or (
                    n.get("faible", False), abs(n["t"] - t)) < (self.notes[meilleur].get("faible", False), abs(self.notes[meilleur]["t"] - t))):
                meilleur = i                           # une vraie note passe avant une note faible
            i += 1
        if meilleur is None:
            self.faux += 1
            self.combo = 0
            return {"res": "faux", "i": None, "ecart_ms": None}
        n = self.notes[meilleur]
        ecart = t - n["t"]
        res = "parfait" if abs(ecart) <= PARFAIT else "bien"
        n["etat"] = "hors" if n.get("faible") else res      # une note faible ne compte pas dans la précision
        self.combo += 1
        self.combo_max = max(self.combo_max, self.combo)
        return {"res": res, "i": meilleur, "ecart_ms": round(ecart * 1000)}

    def avancer(self, t):
        """Les notes passées sans frappe à l'heure t deviennent ratées. Renvoie leurs numéros."""
        rates = []
        i = self._i
        while i < len(self.notes) and self.notes[i]["t"] < t - BIEN:
            if self.notes[i]["etat"] is None:
                if self.notes[i].get("faible"):
                    self.notes[i]["etat"] = "hors"
                else:
                    self.notes[i]["etat"] = "rate"
                    rates.append(i)
            i += 1
        self._i = i
        if rates:
            self.combo = 0
        return rates

    def exclure(self, a, b):
        """Les notes entre a et b ne comptent pas (pause, calage perdu, avant le départ)."""
        for n in self.notes:
            if a <= n["t"] <= b and n["etat"] is None:
                n["etat"] = "hors"

    def bilan(self):
        c = {"parfait": 0, "bien": 0, "rate": 0}
        for n in self.notes:
            if n["etat"] in c:
                c[n["etat"]] += 1
        comptees = c["parfait"] + c["bien"] + c["rate"]
        justes = c["parfait"] + c["bien"]
        couverture = (c["parfait"] + VAUT_BIEN * c["bien"]) / comptees if comptees else 0.0
        justesse = justes / (justes + self.faux) if justes + self.faux else 0.0
        return {"parfaits": c["parfait"], "biens": c["bien"], "rates": c["rate"], "faux": self.faux,
                "notes": comptees, "precision": round(100 * couverture * justesse, 1),
                "combo": self.combo, "combo_max": self.combo_max}


def retard_de(ecarts):
    """Le retard mesuré au calibrage (médiane), ou None si les frappes sont trop dispersées."""
    if len(ecarts) < CALIB_FRAPPES:
        return None
    e = sorted(ecarts)
    q1, q3 = e[len(e) // 4], e[(3 * len(e)) // 4]
    if q3 - q1 > CALIB_DISPERSION:
        return None
    return round(e[len(e) // 2], 4)


# ── Le monde autour (remplaçable dans les tests) ────────────────────────────

class Monde:
    """Ce que le jeu lit et fait hors de lui : le morceau qui joue, le calage, les kicks entendus, le lecteur."""

    def cle(self):
        import rythme_prevu
        with rythme_prevu._lock:
            return rythme_prevu._etat["cle"]

    def calage(self):
        """L'horloge du morceau qui joue (rythme_prevu.Calage avec la position du lecteur), ou None.
        On n'attend pas que les kicks entendus tombent juste : le réglage rattrape le décalage du lecteur."""
        import rythme_prevu
        with rythme_prevu._lock:
            cal = rythme_prevu._etat["calage"]
        return cal if cal is not None and cal.base is not None else None

    def kick(self):
        """Le dernier kick détecté en direct : (heure, n°) ou None."""
        import rythme_prevu
        return rythme_prevu._kicks_entendus()

    def lancer(self, vid):
        import phospho_dj
        return phospho_dj.play(vid)

    def morceau_en_cours(self):
        """{"cle", "artist", "title", "vid"} du morceau en lecture, ou None."""
        import wrapped
        cur = wrapped.Tracker._now_playing()
        if not cur:
            return None
        import rythme_prevu
        return {"cle": rythme_prevu.cle_de(cur["artist"], cur["title"]), "artist": cur["artist"],
                "title": cur["title"], "vid": cur.get("vid")}

    def analyse(self, cle):
        import analyse_son
        return analyse_son.lire(cle)

    def index(self):
        import analyse_son
        return analyse_son.lire_index()["morceaux"]

    def extrait(self, cle):
        try:
            import extraits
            return extraits.numero(cle)
        except Exception:
            return None

    def en_partie(self):
        try:
            import karaoke_align
            return karaoke_align.in_game()
        except Exception:
            return False

    def moment(self):
        import rythme_prevu
        return rythme_prevu.moment()


MONDE = Monde()


# ── Catalogue et classements ────────────────────────────────────────────────

def _niveau_de(cle, meta, monde):
    date = meta.get("date")
    connu = _niveaux.get(cle)
    if connu and connu[0] == date:
        return connu[1:]
    a = monde.analyse(cle)
    if not a:
        return None
    ns = notes(a)
    niv, par_s = niveau(ns, a.get("duree"))
    ok = fiable(a)[0]
    _niveaux[cle] = (date, niv, par_s, len(ns), ok)
    return niv, par_s, len(ns), ok


def catalogue(monde=MONDE):
    """Le morceau en cours et les morceaux analysés, du plus facile au plus dur."""
    data = lire()
    morceaux, de_cote = [], 0
    for cle, meta in monde.index().items():
        try:
            nv = _niveau_de(cle, meta, monde)
        except Exception as exc:
            print(f"[Rythme] {cle} : {type(exc).__name__}: {exc}", flush=True)
            nv = None
        if not nv or nv[2] < MIN_NOTES or not nv[3]:
            de_cote += 1                                # analyse pas assez sûre pour une partition
            continue
        rec = data["partition"].get(cle) or {}
        morceaux.append({"cle": cle, "artist": meta.get("artist") or "", "title": meta.get("title") or "",
                         "vid": meta.get("source"), "tempo": meta.get("tempo"), "niveau": nv[0],
                         "par_s": nv[1], "extrait": monde.extrait(cle), "meilleur": rec.get("meilleur"),
                         "parties": rec.get("parties", 0)})
    rang = {nom: i for i, (_, nom) in enumerate(NIVEAUX)}
    morceaux.sort(key=lambda m: (rang[m["niveau"]], m["par_s"]))
    en_cours = None
    try:
        cur = monde.morceau_en_cours()
    except Exception:
        cur = None
    if cur:
        analyse = next((m for m in morceaux if m["cle"] == cur["cle"]), None)
        rec = data["oreille"].get(cur["cle"]) or {}
        en_cours = {**cur, "analyse": bool(analyse), "niveau": analyse["niveau"] if analyse else None,
                    "meilleur": (analyse or {}).get("meilleur") if analyse else rec.get("meilleur")}
    r = data["retard_partition"]
    return {"ok": True, "en_cours": en_cours, "morceaux": morceaux, "de_cote": de_cote, "calibre": r is not None,
            "retard_ms": None if r is None else round(r * 1000)}


def classement(mode, data=None, n=20):
    data = data or lire()
    recs = data.get(mode) or {}
    liste = sorted(({"cle": c, **r} for c, r in recs.items() if r.get("meilleur") is not None),
                   key=lambda r: (-r["meilleur"], -r.get("parties", 0)))
    return liste[:n]


def classements():
    data = lire()
    return {"ok": True, "partition": classement("partition", data), "oreille": classement("oreille", data)}


# ── La partie ───────────────────────────────────────────────────────────────

def _evenement(j, **ev):
    j["seq"] += 1
    ev["seq"] = j["seq"]
    j["evenements"].append(ev)
    j["evenements"] = j["evenements"][-300:]


def _flash(j, piste, genre, now):
    j["flash"][piste] = (genre, now)


def nouvelle(cle=None, en_cours=False, calibrer=False, monde=MONDE, now=None, rng=random):
    """Commence une partie. cle : un morceau du catalogue (il est lancé) ; en_cours : le morceau qui joue."""
    global _jeu
    now = time.monotonic() if now is None else now
    if monde.en_partie():
        return {"ok": False, "message": dire("en_partie", rng)}
    data = lire()
    j = {"id": uuid.uuid4().hex, "seq": 0, "evenements": [], "flash": {}, "vu": now, "debut": now,
         "attente": [], "calib": [], "kick_seq": None, "derniere_s": None, "perdu_a": None, "silence_a": None,
         "retard": data["retard_partition"] or 0.0, "forcer": bool(calibrer),
         "calibrer": bool(calibrer) or data["retard_partition"] is None,
         "depart": None, "fin": None, "message": None, "bilan": None,
         "journal": []}
    if en_cours:
        cur = monde.morceau_en_cours()
        if not cur:
            return {"ok": False, "message": dire("rien_ne_joue", rng)}
        j.update(cle=cur["cle"], artist=cur["artist"], title=cur["title"], vid=cur.get("vid"))
        a = monde.analyse(cur["cle"])
        if a and a.get("kicks") and fiable(a)[0]:
            ns = _decaler(notes(a), data["decalages"].get(cur["cle"]))
            j.update(mode="partition", notes=ns, duree=a.get("duree"), niveau=niveau(ns, a.get("duree"))[0],
                     etat="calage", lance_a=now, calage_a=now)
        else:
            j.update(mode="oreille", notes=[], duree=None, niveau=None, etat="calage", lance_a=now, calage_a=now)
            _vers_oreille(j, now, annoncer=False)
    else:
        meta = monde.index().get(cle or "")
        a = monde.analyse(cle) if meta else None
        if not a or not meta.get("source"):
            return {"ok": False, "message": dire("introuvable", rng)}
        ns = _decaler(notes(a), data["decalages"].get(cle))
        j.update(mode="partition", cle=cle, artist=meta.get("artist") or "", title=meta.get("title") or "",
                 vid=meta["source"], notes=ns, duree=a.get("duree"), niveau=niveau(ns, a.get("duree"))[0],
                 etat="lancement", lance_a=now)
        try:
            monde.lancer(meta["source"])
        except Exception as exc:
            print(f"[Rythme] lancement : {type(exc).__name__}: {exc}", flush=True)
    j["juge"] = Juge(j["notes"])
    j["lue"] = j["cle"]                               # la clé du morceau tel que le lecteur le nomme
    with _lock:
        _jeu = j
    _demarrer(monde)
    annonce = (dire("calibrage" if j["mode"] == "partition" else "calibrage_oreille", rng) if j["calibrer"]
               else dire("annonce", rng, titre=j["title"]))
    return {"ok": True, "id": j["id"], "mode": j["mode"], "cle": j["cle"], "artist": j["artist"],
            "title": j["title"], "vid": j.get("vid"), "niveau": j["niveau"], "calibrer": j["calibrer"],
            "notes": [{"t": n["t"], "p": n["p"], "drop": n["drop"]} for n in j["notes"]],
            "annonce": annonce}


def _vers_oreille(j, now, annoncer=True):
    """Pas d'analyse ou pas de calage : on joue à l'oreille, sur les grosses caisses entendues."""
    j.update(mode="oreille", notes=[], juge=Juge(), niveau=None)
    r = lire()["retard_oreille"]
    j["retard"], j["calibrer"] = r or 0.0, j.get("forcer", False) or r is None
    j["etat"] = "calibrage" if j["calibrer"] else "decompte"
    j["depart"] = now + (0 if j["calibrer"] else DECOMPTE)
    j["kick_seq"] = None
    if annoncer:
        j["message"] = dire("oreille") + (" " + dire("calibrage_oreille") if j["calibrer"] else "")
        _evenement(j, type="mode", mode="oreille", message=j["message"])


def _decaler(ns, ms):
    """Les notes d'un morceau, avec son décalage appris (ms, négatif : plus tôt)."""
    if not ms:
        return ns
    return [{**n, "t": round(n["t"] + ms / 1000, 3)} for n in ns]


def _lecteur(j, monde, t):
    """La position du lecteur à l'instant t (partition), ou None sans horloge. Lissée par le fil de la partie
    (`_lisser`) : la position brute bouge de quelques ms à chaque message de YouTube, et les notes tremblaient."""
    cal = monde.calage()
    if cal is None or monde.cle() != j["lue"]:
        return None
    base = j.get("base")
    return t + (cal.base if base is None else base)


def _lisser(j, monde):
    """À chaque passage du fil (toutes les 20 ms) : la position du lecteur suit la brute doucement, sauf saut."""
    cal = monde.calage()
    if cal is None or monde.cle() != j["lue"]:
        return
    b = cal.base
    if j.get("base") is None or abs(b - j["base"]) > SAUT_BASE:
        j["base"] = b
    else:
        j["base"] += (b - j["base"]) * LISSAGE


def _s(j, monde, t):
    """L'heure du morceau que Hedi entend à l'instant t : le lecteur moins le retard réglé. Tout le jeu (notes
    ratées, frappes, décompte, page, clavier) compte sur cette heure-là."""
    s = _lecteur(j, monde, t)
    return None if s is None else s - j["retard"]


def tour(monde=MONDE, now=None, rng=random):
    """Un passage : fait avancer la partie (lancement, calage, décompte, notes ratées, fin)."""
    now = time.monotonic() if now is None else now
    with _lock:
        j = _jeu
        if j is None or j["etat"] == "fini":
            return
        if now - j["vu"] > SANS_PAGE:
            _abandonner(j, monde)
            return
        if j["mode"] == "partition":
            _tour_partition(j, monde, now, rng)
        else:
            _tour_oreille(j, monde, now, rng)


def _tour_partition(j, monde, now, rng):
    etat = j["etat"]
    _lisser(j, monde)
    if etat == "lancement":
        if monde.cle() != j["lue"] and now >= j.get("regarde_a", 0):
            # La clé lue sur YouTube peut différer de celle de l'analyse : on reconnaît alors la vidéo lancée
            j["regarde_a"] = now + 0.5
            try:
                cur = monde.morceau_en_cours()
            except Exception:
                cur = None
            if cur and cur.get("vid") and cur["vid"] == j.get("vid"):
                j["lue"] = cur["cle"]
        if monde.cle() == j["lue"]:
            j["etat"], j["calage_a"] = "calage", now
        elif now - j["lance_a"] > LANCEMENT_MAX:
            j["message"] = dire("pas_lance", rng)
            _terminer(j, monde, now, rng, garder=False)
        return
    s = _s(j, monde, now)
    if etat == "calage":
        if s is not None:
            if j["calibrer"]:
                j["etat"] = "calibrage"
                _evenement(j, type="calibrage", n=0, total=CALIB_FRAPPES)
            else:
                _depart(j, s + DECOMPTE)
        elif now - j["calage_a"] > CALAGE_MAX:
            _vers_oreille(j, now)
        return
    if etat == "calibrage":
        if s is None:
            j["etat"], j["calage_a"] = "calage", now
        return
    if etat in ("decompte", "joue"):
        if s is None:
            j["etat"], j["perdu_a"] = "perdu", now
            _evenement(j, type="perdu")
            return
        if j["derniere_s"] is not None and not -0.3 < s - j["derniere_s"] < 1.0:
            j["juge"].exclure(min(j["derniere_s"], s), max(j["derniere_s"], s) + 0.5)   # saut dans la lecture
            _evenement(j, type="saut")
        j["derniere_s"] = s
        if etat == "decompte" and s >= j["depart"]:
            j["etat"] = "joue"
        for i in j["juge"].avancer(s):
            _evenement(j, type="rate", i=i)
            _flash(j, j["notes"][i]["p"], "rouge", now)
        fin = (j["notes"][-1]["t"] + 1.5) if j["notes"] else 0
        if s >= fin or (j["duree"] and s >= j["duree"] - 0.3):
            _terminer(j, monde, now, rng)
        return
    if etat == "perdu":
        if s is not None:
            j["juge"].exclure(j["derniere_s"] or 0, s + 0.5)
            j["etat"], j["perdu_a"] = "joue", None
            j["derniere_s"] = s
            _evenement(j, type="repris")
        elif now - j["perdu_a"] > PERDU_MAX or (monde.cle() not in (None, j["lue"])):
            _terminer(j, monde, now, rng)


def _depart(j, depart_s):
    j["depart"] = depart_s
    j["juge"].exclure(-1e9, depart_s - BIEN)
    j["etat"] = "decompte"
    _evenement(j, type="decompte", depart=round(depart_s, 3))


def _tour_oreille(j, monde, now, rng):
    cle = monde.cle()
    if cle is None:
        j["silence_a"] = j["silence_a"] or now
        if now - j["silence_a"] > SILENCE_MAX:
            _terminer(j, monde, now, rng)
        return
    j["silence_a"] = None
    if j.get("lue") and cle != j["lue"]:
        _terminer(j, monde, now, rng)                 # morceau suivant : la partie est finie
        return
    if j["etat"] == "decompte" and now >= j["depart"]:
        j["etat"] = "joue"
    ev = monde.kick()
    if ev and ev[1] is not None and ev[1] != j["kick_seq"]:
        if j["kick_seq"] is not None:
            t = ev[0] - _latence()
            if j["etat"] == "joue" and t >= j["depart"]:
                force = ev[2] if len(ev) > 2 and ev[2] is not None else 1.0
                faible = force < FORT_OREILLE or t - j.get("derniere_note", -9.0) < ECART_OREILLE
                if not faible:
                    j["derniere_note"] = t
                i = j["juge"].ajouter(t, faible=faible)
                _evenement(j, type="coup", i=i, t=round(t, 4), faible=faible)
                if not faible:
                    _flash(j, "W", "coup", now)
            elif j["etat"] == "calibrage":
                j["calib_kicks"] = (j.get("calib_kicks") or [])[-40:] + [t]
                _flash(j, "W", "coup", now)
        j["kick_seq"] = ev[1]
    if j["etat"] == "calibrage":
        _calib_oreille(j, now)
        return
    if j["etat"] != "joue":
        return
    # Les frappes sont jugées quand la grosse caisse a eu le temps d'être détectée
    reste = []
    for t, piste in j["attente"]:
        if now - t < BIEN + MARGE_OREILLE:
            reste.append((t, piste))
            continue
        _juger(j, t, piste, now)
    j["attente"] = reste
    for i in j["juge"].avancer(now - MARGE_OREILLE):
        _evenement(j, type="rate", i=i)
        _flash(j, "W", "rouge", now)


def _latence():
    try:
        import rythme_prevu
        return rythme_prevu.LATENCE
    except Exception:
        return 0.025


def _juger(j, t, piste, now):
    r = j["juge"].frappe(t, piste)
    _evenement(j, type="frappe", piste=piste, t=round(t, 4), **r, combo=j["juge"].combo)
    _noter(j, t, piste, None if r["ecart_ms"] is None else r["ecart_ms"] / 1000, r["res"])
    _flash(j, piste, "vert" if r["res"] != "faux" else "rouge", now)


def _calib_oreille(j, now):
    kicks = j.get("calib_kicks") or []
    reste = []
    for t, piste in j["attente"]:
        if now - t < CALIB_FENETRE + MARGE_OREILLE:
            reste.append((t, piste))
            continue
        proches = [t - k for k in kicks if abs(t - k) <= CALIB_FENETRE]
        if proches:
            _calib_ajouter(j, min(proches, key=abs), now)
    j["attente"] = reste


def _calib_ajouter(j, ecart, now):
    j["calib"].append(ecart)
    _evenement(j, type="calibrage", n=len(j["calib"]), total=CALIB_FRAPPES)
    if len(j["calib"]) < CALIB_FRAPPES:
        return
    r = retard_de(j["calib"])
    if r is None:
        j["calib"] = []
        j["message"] = dire("calibrage_rate")
        _evenement(j, type="calibrage", n=0, total=CALIB_FRAPPES, message=j["message"])
        return
    data = lire()
    data["retard_" + j["mode"]], data["retard_" + j["mode"] + "_date"] = r, time.time()
    ecrire(data)
    j["retard"], j["calibrer"] = r, False
    j["message"] = dire("calibrage_fini", ms=round(r * 1000))
    _evenement(j, type="calibre", retard_ms=round(r * 1000), message=j["message"])
    if j["mode"] == "oreille":
        j["etat"], j["depart"] = "decompte", now + DECOMPTE
        _evenement(j, type="decompte", depart=None)
    return True


def frappe(pid, piste, age_ms=0, monde=MONDE, now=None):
    """Une frappe de Hedi (W ou D), âgée de age_ms quand elle arrive. Renvoie le verdict s'il est déjà connu."""
    now = time.monotonic() if now is None else now
    if piste not in ("W", "D"):
        return {"ok": False}
    with _lock:
        j = _jeu
        if j is None or j["id"] != pid or j["etat"] == "fini":
            return {"ok": False}
        j["vu"] = now
        t = now - max(0.0, min(0.5, float(age_ms or 0) / 1000))
        if j["etat"] == "calibrage":
            if piste != "W":
                return {"ok": True}
            if j["mode"] == "partition":
                s = _lecteur(j, monde, t)
                cal = monde.calage()
                if s is None or cal is None:
                    return {"ok": True}
                # Le temps le plus proche (les temps de l'analyse sont plus sûrs que ses kicks)
                temps = [k for k in (getattr(cal, "temps", None) or cal.kicks) if abs(s - k) <= CALIB_FENETRE]
                proches = [s - k for k in temps]
                if proches:
                    _calib_ajouter(j, min(proches, key=abs), now)
                    if not j["calibrer"]:
                        _depart(j, (_s(j, monde, now) or s) + DECOMPTE)
            else:
                j["attente"].append((t, piste))
            return {"ok": True}
        if j["etat"] != "joue":
            return {"ok": True}
        if j["mode"] == "oreille":
            if piste == "W":
                j["attente"].append((t - j["retard"], piste))
            return {"ok": True, "attente": True}
        s = _s(j, monde, t)
        if s is None:
            return {"ok": True}
        ecart = _ecart(j, s, piste)
        r = j["juge"].frappe(s, piste)
        _evenement(j, type="frappe", piste=piste, t=round(s, 4), **r, combo=j["juge"].combo)
        _flash(j, piste, "vert" if r["res"] != "faux" else "rouge", now)
        _noter(j, s, piste, ecart, r["res"])
        return {"ok": True, **r}


def _ecart(j, s, piste):
    """Frappe moins la note la plus proche de sa piste (jouée ou non), si elle est à 250 ms près ; sinon None."""
    proche = None
    for n in j["notes"]:
        if n["p"] == piste and abs(n["t"] - s) <= ECART_JOURNAL and (proche is None or abs(n["t"] - s) < abs(proche)):
            proche = n["t"] - s
    return None if proche is None else -proche


def _noter(j, s, piste, ecart, res):
    j["journal"].append([round(s, 3), piste, None if ecart is None else round(ecart * 1000), res])
    del j["journal"][:-3000]


def etat(pid, apres=0, monde=MONDE, now=None):
    """Pour la page (toutes les 60 ms) : l'état, l'heure du morceau, les évènements depuis `apres`."""
    now = time.monotonic() if now is None else now
    with _lock:
        j = _jeu
        if j is None or j["id"] != pid:
            return {"ok": False}
        j["vu"] = now
        out = {"ok": True, "mode": j["mode"], "etat": j["etat"], "depart": j["depart"],
               "retard_ms": round(j["retard"] * 1000),
               "evenements": [e for e in j["evenements"] if e["seq"] > apres],
               "message": j["message"], "calib": len(j["calib"]), "calib_total": CALIB_FRAPPES,
               **{k: v for k, v in j["juge"].bilan().items() if k in ("precision", "combo", "notes")}}
        if j["mode"] == "partition":
            s = _s(j, monde, now)
            # L'heure que Hedi entend (le lecteur, moins le retard réglé) : les notes touchent la ligne quand elles sonnent
            out["s"] = None if s is None else round(s, 4)
            if s is not None and j["etat"] in ("decompte", "joue"):
                try:
                    m = monde.moment() or {}
                    out["moment"] = {k: m.get(k) for k in ("partie", "montee", "coupure", "drop_dans")}
                except Exception:
                    pass
        else:
            out["maintenant"] = now
            out["reste_decompte"] = max(0.0, round(j["depart"] - now, 2)) if j["etat"] == "decompte" else None
        if j["bilan"]:
            out["bilan"] = j["bilan"]
        return out


def _journal(j, fin):
    """Une ligne par partie dans rythme_journal.jsonl : chaque frappe (heure entendue, touche, écart en ms à la note
    la plus proche de sa piste, verdict), pour vérifier le réglage. Jamais effacé : au-delà de 5 Mo, .1, .2..."""
    if not j["journal"]:
        return
    ligne = {"date": time.time(), "fin": fin, "cle": j.get("cle"), "mode": j["mode"],
             "retard_ms": round(j["retard"] * 1000), "bilan": {k: v for k, v in j["juge"].bilan().items() if k != "combo"},
             "frappes": j["journal"]}
    try:
        if JOURNAL.exists() and JOURNAL.stat().st_size > JOURNAL_MAX:
            n = 1
            while JOURNAL.with_name(f"{JOURNAL.name}.{n}").exists():
                n += 1
            os.replace(JOURNAL, JOURNAL.with_name(f"{JOURNAL.name}.{n}"))
        with JOURNAL.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"[Rythme] journal : {exc}", flush=True)


def _apprendre(j):
    """Fin de partie : si Hedi a tapé assez souvent, régulièrement, en avance ou en retard de la même façon sur ce
    morceau, c'est l'analyse qui place ses notes un peu tôt ou un peu tard. On le garde pour la prochaine fois.
    Rien ne bouge pendant la partie (un recalage en direct s'emballait). Renvoie le changement en ms, ou 0."""
    if j["mode"] != "partition" or not j.get("cle"):
        return 0
    ecarts = sorted(f[2] / 1000 for f in j["journal"] if f[2] is not None)
    if len(ecarts) < APPRIS_N:
        return 0
    med, q1, q3 = ecarts[len(ecarts) // 2], ecarts[len(ecarts) // 4], ecarts[(3 * len(ecarts)) // 4]
    if q3 - q1 > APPRIS_DISPERSION or abs(med) < APPRIS_MIN:
        return 0
    data = lire()
    avant = (data["decalages"].get(j["cle"]) or 0) / 1000
    apres = max(-APPRIS_MAX, min(APPRIS_MAX, avant + APPRIS_PART * med))
    if round(apres * 1000) == round(avant * 1000):
        return 0
    data["decalages"][j["cle"]] = round(apres * 1000)
    ecrire(data)
    return round((apres - avant) * 1000)


# Le bilan à voix haute (15 décembre) : le ton de la voix de Phospho selon la fin de la partie
VOIX_FIN = {"fin_record": "excite", "fin_bien": "excite", "fin_moyen": "calme", "fin_bof": "agace"}


def _dire_fin(texte, cas):
    """Phospho dit le bilan à voix haute, avec le ton du cas (agacé pour taquiner une partie ratée)."""
    if not texte:
        return
    try:
        import phospho_voice
        phospho_voice.announce(texte, humeur=VOIX_FIN.get(cas, "calme"))
    except Exception:
        pass


def _terminer(j, monde, now, rng=random, garder=True):
    _journal(j, "fini")
    appris = _apprendre(j)
    b = j["juge"].bilan()
    b.update(mode=j["mode"], cle=j.get("cle"), artist=j.get("artist"), title=j.get("title"), niveau=j.get("niveau"),
             appris_ms=appris)
    if garder and b["notes"] >= MIN_NOTES:
        data = lire()
        recs = data[j["mode"]]
        rec = recs.get(j["cle"]) or {}
        ancien = rec.get("meilleur")
        record = ancien is None or b["precision"] > ancien
        rec.update(artist=j["artist"], title=j["title"], niveau=j.get("niveau"),
                   parties=rec.get("parties", 0) + 1, derniere=b["precision"], date=time.time())
        if record:
            rec.update(meilleur=b["precision"], combo_max=b["combo_max"])
        recs[j["cle"]] = rec
        data["parties"] = (data["parties"] + [{"date": time.time(), **{k: b[k] for k in (
            "mode", "cle", "precision", "parfaits", "biens", "rates", "faux", "combo_max")}}])[-GARDER:]
        ecrire(data)
        liste = classement(j["mode"], data, n=10 ** 6)
        b.update(garde=True, record=record and ancien is not None, premier=ancien is None, ancien=ancien,
                 meilleur=rec["meilleur"], rang=next((i + 1 for i, r in enumerate(liste) if r["cle"] == j["cle"]), None),
                 sur=len(liste))
        cas = "fin_record" if b["record"] else "fin_bien" if b["precision"] >= 80 else "fin_moyen" if b["precision"] >= 55 else "fin_bof"
        b["reaction"] = dire(cas, rng, precision=_virgule(b["precision"]), ancien=_virgule(ancien or 0), rang=b["rang"])
        _dire_fin(b["reaction"], cas)
    else:
        b.update(garde=False)
        b["reaction"] = j["message"] or dire("trop_court", rng)
    j["bilan"] = b
    j["etat"] = "fini"
    j["flash"] = {}
    _evenement(j, type="fin", bilan=b)


def _virgule(x):
    return f"{x:.1f}".replace(".", ",").replace(",0", "")


def _abandonner(j, monde):
    _journal(j, "abandon")
    _apprendre(j)
    j["etat"] = "fini"
    j["flash"] = {}
    j["bilan"] = None
    _evenement(j, type="abandon")


def abandon(pid):
    with _lock:
        j = _jeu
        if j is None or j["id"] != pid:
            return {"ok": False}
        if j["etat"] != "fini":
            _abandonner(j, MONDE)
        return {"ok": True}


def actif():
    with _lock:
        return _jeu is not None and _jeu["etat"] != "fini"


# ── Le fil de la partie ─────────────────────────────────────────────────────

def _boucle(monde):
    while True:
        with _lock:
            if _jeu is None or _jeu["etat"] == "fini":
                return
        try:
            tour(monde)
        except Exception as exc:
            print(f"[Rythme] {type(exc).__name__}: {exc}", flush=True)
            time.sleep(0.5)
        time.sleep(TOUR)


def _demarrer(monde):
    global _fil
    if monde is not MONDE:
        return                                         # tests : on fait avancer à la main
    with _lock:
        if _fil and _fil.is_alive():
            return
        _fil = threading.Thread(target=_boucle, args=(monde,), daemon=True, name="rythme-jeu")
        _fil.start()


# ── Le clavier (led_fans.py) ────────────────────────────────────────────────

FOND = (0, 10, 4)
REPOS = (0, 70, 25)
ANNONCE = (170, 255, 200)
COULEURS = {"vert": ((0, 255, 70), 0.16), "rouge": ((255, 15, 35), 0.24), "coup": ((200, 255, 220), 0.1)}
AVANT = 0.3             # s : la touche s'allume avant la note


def _melange(a, b, k):
    k = max(0.0, min(1.0, k))
    return tuple(int(round(x + (y - x) * k)) for x, y in zip(a, b))


def clavier(monde=MONDE, now=None):
    """Les couleurs du clavier pendant une partie : {"fond": rgb, "touches": {"W": rgb, "D": rgb}}, ou None."""
    now = time.monotonic() if now is None else now
    with _lock:
        j = _jeu
        if j is None or j["etat"] == "fini":
            return None
        pistes = ("W",) if j["mode"] == "oreille" else ("W", "D")
        touches = {p: REPOS for p in pistes}
        if j["mode"] == "partition" and j["etat"] in ("decompte", "joue"):
            s = _s(j, monde, now)
            if s is not None:                          # heure entendue : la touche s'allume avant que la note sonne
                for n in j["juge"].notes:
                    if n["t"] > s + AVANT:
                        break
                    if n["t"] >= s - 0.02 and n["etat"] is None:
                        touches[n["p"]] = _melange(REPOS, ANNONCE, 1 - (n["t"] - s) / AVANT)
        for p, (genre, t0) in list(j["flash"].items()):
            couleur, duree = COULEURS[genre]
            age = now - t0
            if p in touches and age < duree:
                touches[p] = _melange(couleur, touches[p], age / duree)
        return {"fond": FOND, "touches": touches}
