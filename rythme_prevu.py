"""Rythme prévu : l'analyse du morceau (analyse_son.py) calée sur ce qui joue, pour les LED et la danse de Phospho.

Le principe :
1. On sait quel morceau joue et à quelle position (extension YouTube, sinon Windows), comme wrapped.py.
2. Si ce morceau a une analyse, on connaît d'avance chaque temps, chaque coup de batterie, les parties,
   les montées, les drops et les coupures.
3. La position du lecteur n'est pas assez précise (YouTube : à 50 ms près, Windows : bien pire). On la recale
   sur les kicks entendus en direct (bpm_source) : chaque kick entendu est comparé au kick prévu le plus proche,
   et l'écart médian corrige l'horloge. C'est ce qui rend les flashs exacts, et sans retard.
4. Tant que les kicks entendus ne tombent pas sur les kicks prévus (pas d'analyse, autre version du morceau,
   saut dans la lecture, pause), `actif()` est faux : les LED et Phospho gardent la détection en direct.

Horloge : time.monotonic(), la même que bpm_source. Le morceau : secondes de la version analysée.
Appelé par led_fans.py (à chaque image) et control_server.py (SSE). Test : python3 -m unittest test_rythme_prevu
"""
from bisect import bisect_right
import threading
import time

LATENCE = 0.025         # s : un kick entendu est daté par bpm_source environ 25 ms après qu'il sonne
AVANCE_LED = 0.03       # s : les LED reçoivent l'image un peu avant (le temps qu'elle parte et s'affiche)
FENETRE = 0.6           # s : recherche du premier calage, de part et d'autre de la position du lecteur
TOLERANCE = 0.05        # s : un kick entendu « tombe juste » à 50 ms près du kick prévu
MIN_KICKS = 8           # kicks entendus avant de se fier au calage
PART_JUSTE = 0.6        # part des derniers kicks entendus qui doivent tomber juste
SAUT = 1.5              # s : la position du lecteur saute de plus que ça : on recommence le calage
TOUR = 0.1              # s entre deux lectures du lecteur et des kicks

FORCES = {"kicks": 1.0, "caisses": 0.9, "charleys": 0.6}
NOMS_LED = {"kick": "kicks", "snare": "caisses", "high": "charleys"}


class Calage:
    """L'horloge du morceau pour une analyse. Toutes les heures sont passées en paramètre (testable)."""

    def __init__(self, analyse):
        self.a = analyse
        self.kicks = list(analyse.get("kicks") or [])
        self.temps = list(analyse.get("temps") or [])
        self.mesures = list(analyse.get("mesures") or [])
        self.coups = {nom: list(analyse.get(nom) or []) for nom in FORCES}
        self.decalage = 0
        if self.mesures and self.temps:
            premier = min(range(len(self.temps)), key=lambda i: abs(self.temps[i] - self.mesures[0]))
            self.decalage = premier % 4
        self.ecarts_base = []       # position du lecteur - heure de lecture (on garde la médiane)
        self.base = None
        self.erreurs = []           # kick entendu - kick prévu (s), les plus récents à la fin
        self.correction = None
        self.dernier_kick = None

    # ── Horloge ──────────────────────────────────────────────────────────────
    def lecteur(self, position, lu_a):
        """Une position du lecteur lue à l'heure lu_a. Renvoie False si la lecture a sauté (calage perdu)."""
        ecart = position - lu_a
        if self.base is not None and abs(ecart - self.base) > SAUT:
            self.ecarts_base, self.erreurs, self.correction = [], [], None
            self.base = None
        self.ecarts_base = (self.ecarts_base + [ecart])[-15:]
        self.base = sorted(self.ecarts_base)[len(self.ecarts_base) // 2]
        return self.base is not None

    def morceau(self, t):
        """Heure dans le morceau à l'instant t (monotonic), ou None sans calage."""
        if self.base is None:
            return None
        return t + self.base - (self.correction or 0.0)

    def instant(self, s):
        """L'instant (monotonic) où l'heure s du morceau sonne."""
        return s - self.base + (self.correction or 0.0)

    # ── Calage sur les kicks entendus ────────────────────────────────────────
    def kick_entendu(self, t):
        """Un kick entendu, daté t par bpm_source."""
        if self.base is None or not self.kicks:
            return
        s = t - LATENCE + self.base            # sans la correction : l'erreur est ce qu'on mesure
        if self.correction is None:
            proches = [s - k for k in self._autour(s, FENETRE)]
        else:
            proches = [s - k for k in self._autour(s - self.correction, 0.25)]
            proches = [min(proches, key=lambda e: abs(e - self.correction))] if proches else []
        if not proches:
            return
        self.erreurs.append(proches)
        self.erreurs = self.erreurs[-24:]
        self._corriger()
        if self.correction is not None and len(self.erreurs) >= 12 and not self.cale():
            self.correction, self.erreurs = None, []          # ça ne tombe plus juste : on recherche le calage

    def _autour(self, s, largeur):
        i = bisect_right(self.kicks, s - largeur)
        out = []
        while i < len(self.kicks) and self.kicks[i] <= s + largeur:
            out.append(self.kicks[i])
            i += 1
        return out

    def _corriger(self):
        if self.correction is None:
            # Premier calage : l'écart qui revient le plus souvent (cases de 20 ms), le plus proche de 0 à égalité
            if len(self.erreurs) < MIN_KICKS:
                return
            compte = {}
            for proches in self.erreurs[-16:]:
                for case in {round(e / 0.02) for e in proches}:
                    compte[case] = compte.get(case, 0) + 1
            meilleur = max(compte.values())
            case = min((c for c, n in compte.items() if n == meilleur), key=abs)
            if meilleur < MIN_KICKS * PART_JUSTE:
                return
            self.correction = case * 0.02
            self.erreurs = [[min(p, key=lambda e: abs(e - self.correction))] for p in self.erreurs]
        recents = [p[0] for p in self.erreurs[-12:] if abs(p[0] - self.correction) < 0.12]
        if recents:
            recents.sort()
            self.correction += (recents[len(recents) // 2] - self.correction) * 0.5

    def cale(self):
        """Vrai si assez de kicks entendus tombent sur les kicks prévus."""
        if self.correction is None or len(self.erreurs) < MIN_KICKS:
            return False
        recents = [p[0] for p in self.erreurs[-12:]]
        justes = sum(1 for e in recents if abs(e - self.correction) <= TOLERANCE)
        return justes >= PART_JUSTE * len(recents)

    # ── Ce que le morceau fait à l'heure s ───────────────────────────────────
    def coup(self, nom, s):
        """Le dernier coup de nom (kicks, caisses, charleys) à l'heure s ou avant, ou None."""
        liste = self.coups.get(nom) or []
        i = bisect_right(liste, s)
        return liste[i - 1] if i else None

    def temps_a(self, s):
        """(n° du dernier temps passé, son heure), n compté pour que n % 4 == 0 sur un début de mesure."""
        i = bisect_right(self.temps, s)
        if not i:
            return None, None
        return i - 1 - self.decalage, self.temps[i - 1]

    def phase(self, s):
        """(position dans le temps en cours, de 0 à 1 ; durée du temps en s), ou (None, None)."""
        i = bisect_right(self.temps, s)
        if not 0 < i < len(self.temps):
            return None, None
        a, b = self.temps[i - 1], self.temps[i]
        return (s - a) / max(1e-3, b - a), b - a

    def energie(self, s):
        e = self.a.get("energie") or []
        return e[min(len(e) - 1, max(0, int(s)))] if e else 0.5

    def moment(self, s):
        """La partie en cours, la montée, la coupure et le prochain drop à l'heure s."""
        parties = self.a.get("parties") or []
        partie, rang = None, 0
        for p in parties:
            if p["debut"] <= s < p["fin"]:
                partie = p
                break
        if partie:
            rang = sum(1 for p in parties if p["lettre"] == partie["lettre"] and p["debut"] < partie["debut"])
        montee = None
        for a, b in self.a.get("montees") or []:
            if a <= s < b:
                montee = round((s - a) / max(0.01, b - a), 3)
        coupure = any(a <= s < b for a, b in self.a.get("coupures") or [])
        a_venir = [d["t"] for d in self.a.get("drops") or [] if d["t"] > s]
        passes = [i for i, d in enumerate(self.a.get("drops") or []) if d["t"] <= s]
        return {"partie": partie["nom"] if partie else None, "lettre": partie["lettre"] if partie else None,
                "rang": rang, "energie_partie": partie["energie"] if partie else None,
                "montee": montee, "coupure": coupure,
                "drop_dans": round(a_venir[0] - s, 3) if a_venir else None,
                "drops_passes": len(passes)}


# ── Le morceau qui joue ─────────────────────────────────────────────────────

def cle_de(artist, title):
    """La clé wrapped « artiste|titre » d'un morceau, comme dans l'historique d'écoute."""
    import wrapped
    a, _ = wrapped.clean_artist(artist)
    t, _ = wrapped.clean_title(title, artist or a)
    return wrapped._key(a) + "|" + wrapped._key(t)


def lecture():
    """(clé, id de vidéo, position, lu_a) du morceau en lecture, ou None. Même source que wrapped.py."""
    import wrapped
    cur = wrapped.Tracker._now_playing()
    if not cur or cur.get("position") is None:
        return None
    lu_a = time.monotonic()
    pos = float(cur["position"])
    if cur["src"] == "youtube":
        try:
            import lyrics_source
            pos_t = lyrics_source._youtube_pos_t
            if pos_t:
                pos += lu_a - pos_t            # l'extension envoie la position toutes les 0,5 s
        except Exception:
            pass
    return cle_de(cur["artist"], cur["title"]), cur.get("vid"), pos, lu_a


def trouver(cle, vid):
    """L'analyse du morceau : par sa clé, sinon par la vidéo YouTube analysée."""
    import analyse_son
    a = analyse_son.lire(cle)
    if a or not vid:
        return a
    for c, m in analyse_son.lire_index()["morceaux"].items():
        if m.get("source") == vid:
            return analyse_son.lire(c)
    return None


# ── Le fil qui suit la lecture ──────────────────────────────────────────────

_lock = threading.Lock()
_etat = {"cle": None, "calage": None, "kick_seq": None, "cherche_a": 0.0}
_fil = None


def _kicks_entendus():
    """Les kicks détectés en direct depuis le dernier passage : [(heure, n°)]."""
    try:
        import bpm_source
        with bpm_source._lock:
            ev = bpm_source._rhythm_events.get("kick")
    except Exception:
        return None
    return ev


def tour(lire=lecture, chercher=trouver, kick=_kicks_entendus):
    """Un passage : relit le lecteur et le dernier kick entendu, met le calage à jour."""
    lu = lire()
    with _lock:
        if not lu:
            _etat.update(cle=None, calage=None)
            return
        cle, vid, pos, lu_a = lu
        if cle != _etat["cle"]:
            _etat.update(cle=cle, calage=None, cherche_a=0.0)
        if _etat["calage"] is None:
            if time.monotonic() < _etat["cherche_a"]:
                return
            _etat["cherche_a"] = time.monotonic() + 10.0      # analyse absente : on regarde de nouveau dans 10 s
            a = chercher(cle, vid)
            if not a or not a.get("kicks"):
                return
            _etat["calage"] = Calage(a)
        cal = _etat["calage"]
        cal.lecteur(pos, lu_a)
        ev = kick()
        if ev and ev[1] and ev[1] != _etat["kick_seq"]:
            if _etat["kick_seq"] is not None:
                cal.kick_entendu(ev[0])
            _etat["kick_seq"] = ev[1]


def _boucle(stop):
    while not stop.wait(TOUR):
        try:
            tour()
        except Exception as exc:
            print(f"[Rythme] {type(exc).__name__}: {exc}", flush=True)
            stop.wait(2)


def demarrer():
    """Lance le fil (une seule fois). Appelé par led_fans.py et control_server.py."""
    global _fil
    with _lock:
        if _fil and _fil.is_alive():
            return
        _fil = threading.Thread(target=_boucle, args=(threading.Event(),), daemon=True, name="rythme-prevu")
        _fil.start()


def _cal():
    with _lock:
        cal = _etat["calage"]
    return cal if cal is not None and cal.cale() else None


def actif():
    return _cal() is not None


def niveaux(release, now=None):
    """Comme bpm_source.get_rhythm_levels : {"kick", "snare", "high"} entre 0 et 1, d'après les coups prévus.
    None si le calage n'est pas sûr (les LED gardent alors le direct)."""
    import math
    cal = _cal()
    if cal is None:
        return None
    s = cal.morceau(time.monotonic() if now is None else now) + AVANCE_LED
    out = {}
    for led, nom in NOMS_LED.items():
        h = cal.coup(nom, s)
        age = s - h if h is not None else None
        out[led] = (FORCES[nom] * (0.6 + 0.4 * cal.energie(h)) * math.exp(-age / release)
                    if age is not None and age < release * 6 else 0.0)
    return out


def temps(now=None):
    """(instant du dernier temps passé, son n°) comme bpm_source.get_beat_event, ou None sans calage sûr.
    n % 4 == 0 sur un début de mesure."""
    cal = _cal()
    if cal is None:
        return None
    s = cal.morceau(time.monotonic() if now is None else now)
    n, h = cal.temps_a(s)
    return None if n is None else (cal.instant(h), n)


def phase(now=None, avance=0.0):
    """(position dans le temps en cours 0-1, durée du temps en s), ou None sans calage sûr."""
    cal = _cal()
    if cal is None:
        return None
    p, d = cal.phase(cal.morceau(time.monotonic() if now is None else now) + avance)
    return None if p is None else (p, d)


def moment(now=None, avance=0.0):
    """La structure à cet instant (partie, montée, coupure, prochain drop), ou None sans calage sûr."""
    cal = _cal()
    if cal is None:
        return None
    s = cal.morceau(time.monotonic() if now is None else now) + avance
    out = cal.moment(s)
    out["cle"] = _etat["cle"]
    out["tempo"] = cal.a.get("tempo")
    return out


def pour_la_page(now=None):
    """Ce que la page reçoit (SSE « structure ») : l'heure du morceau et ce qui l'entoure, ou {"ok": False}."""
    cal = _cal()
    if cal is None:
        return {"ok": False}
    s = cal.morceau(time.monotonic() if now is None else now)
    m = cal.moment(s)
    parties = cal.a.get("parties") or []
    partie = next((p for p in parties if p["debut"] <= s < p["fin"]), None)
    montee = next(([a, b] for a, b in cal.a.get("montees") or [] if a <= s < b), None)
    coupure = next(([a, b] for a, b in cal.a.get("coupures") or [] if a <= s < b), None)
    return {"ok": True, "cle": _etat["cle"], "s": round(s, 3), "tempo": cal.a.get("tempo"),
            "partie": m["partie"], "lettre": m["lettre"], "rang": m["rang"],
            "energie_partie": m["energie_partie"], "debut_partie": partie["debut"] if partie else None,
            "montee": montee, "coupure": coupure, "drop_dans": m["drop_dans"], "drops": m["drops_passes"]}


def etat():
    """Pour vérifier à la main (GET /api/rythme) : le morceau, l'analyse trouvée ou non, le calage."""
    with _lock:
        cal, cle = _etat["calage"], _etat["cle"]
        out = {"cle": cle, "analyse": cal is not None}
        if cal is not None:
            recents = [p[0] for p in cal.erreurs[-12:] if len(p) == 1]
            out.update(cale=cal.cale(), kicks_entendus=len(cal.erreurs),
                       correction_ms=None if cal.correction is None else round(cal.correction * 1000),
                       ecart_ms=[round(1000 * (e - (cal.correction or 0))) for e in recents])
    out.update(pour_la_page())
    return out
