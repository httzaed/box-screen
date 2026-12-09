"""Blind test (touche Q, ou « Phospho, blind test ») : 10 extraits, Hedi devine l'artiste et le titre.

PLAN_SANS_TOKENS.md, idée 1. Sans IA, sans réseau : les extraits sont déjà prêts (extraits.py), les phrases de
Phospho sont écrites à l'avance (phospho_blindtest.toml), la voix passe par Whisper en local.

Points : l'artiste 1, le titre 2, +1 si la première bonne réponse arrive en moins de 5 s.
Une partie :
  - jusqu'à 3 morceaux ratés les fois d'avant (un raté revient jusqu'à ce que Hedi trouve le titre ; plus il est
    récent, plus il a de chances de revenir) ;
  - 3 morceaux « oubliés » (très écoutés il y a des mois, plus du tout depuis) ;
  - le reste au hasard parmi les extraits prêts.

Déroulé (la page mène, le serveur juge) :
  POST /api/blindtest/nouvelle   → les numéros des 10 extraits (jamais les titres)
  POST /api/blindtest/manche     → la manche i commence (le micro écoute sans le mot « Phospho »)
  POST /api/blindtest/reponse    → réponse tapée ; les réponses dites passent par phospho_voice → entendu()
  GET  /api/blindtest/etat       → les résultats arrivés depuis (la voix y passe aussi)
  POST /api/blindtest/fin        → fin de la manche : le morceau est dévoilé
  POST /api/blindtest/terminer   → score, record, morceaux ratés
  POST /api/blindtest/abandon    → partie quittée en route
  GET  /api/blindtest/carnet     → les 10 dernières parties

Données (hors git) : blindtest.json. Test : python3 -m unittest test_blindtest
"""
import difflib
import json
import os
from pathlib import Path
import random
import re
import threading
import time
import tomllib
import uuid

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "blindtest.json"
PHRASES = ROOT / "phospho_blindtest.toml"

MANCHES = 10
MIN_EXTRAITS = 5          # en dessous, pas de partie
RATES_MAX = 3
OUBLIES_MAX = 3
POINTS_ARTISTE = 1
POINTS_TITRE = 2
BONUS = 1
BONUS_S = 5.0             # s : bonne réponse assez rapide pour le bonus
GARDER = 50               # parties gardées dans le fichier
RATE_RECENT = 3 * 86400   # un raté de moins de 3 jours revient presque à coup sûr
RATE_PROBA = (0.9, 0.5)   # chance de revenir : récent, plus ancien

_lock = threading.Lock()
_partie = None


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
            print(f"[Blind test] {PHRASES.name} illisible : {exc}", flush=True)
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
    data.setdefault("parties", [])
    data.setdefault("rates", {})
    data.setdefault("record", 0)
    return data


def ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


# ── Reconnaître une réponse ─────────────────────────────────────────────────

def _mots(texte):
    import wrapped
    return re.findall(r"[a-z0-9]+", wrapped._fold(texte))


def nettoyer_titre(titre):
    """Le titre sans ce qui gêne pour deviner : (feat. …), [Clip], « - Remix », etc."""
    titre = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", str(titre or ""))
    titre = re.split(r"\s+[-–—|]\s+", titre)[0]
    titre = re.split(r"\b(?:feat|ft)\b\.?", titre, flags=re.I)[0]
    return " ".join(titre.split())


def _serre(mot):
    """Lettres répétées réduites à une : « AAAHH MEN » et « amen » se rapprochent (aahmen, amen)."""
    return re.sub(r"(.)\1+", r"\1", mot)


def correspond(reponse, nom, seuil=0.8):
    """La réponse contient-elle ce nom ? Tolère les fautes (la voix écorche les noms), les espaces
    (« pink pantheress » = « PinkPantheress ») et les lettres répétées (« AAAHH MEN » = « amen »).
    Un nom court (moins de 4 lettres) doit être dit tel quel."""
    rep, cible = [_serre(m) for m in _mots(reponse)], [_serre(m) for m in _mots(nom)]
    if not rep or not cible:
        return False
    n = len(cible)
    if any(rep[k:k + n] == cible for k in range(len(rep) - n + 1)):
        return True
    cle = "".join(cible)
    if len(cle) < 4:
        return False
    if cle in "".join(rep):
        return True
    for taille in {max(1, n - 1), n, n + 1}:
        for k in range(len(rep) - taille + 1):
            if difflib.SequenceMatcher(None, "".join(rep[k:k + taille]), cle).ratio() >= seuil:
                return True
    return False


# ── Choisir les extraits ────────────────────────────────────────────────────

def _prets():
    """{clé: entrée de l'index} pour les extraits dont le fichier est là."""
    import extraits
    return {cle: m for cle, m in extraits.lire_index()["morceaux"].items() if extraits.chemin(m.get("n"))}


def _oublies():
    try:
        import extraits
        return {m["cle"] for m in extraits._voulus() if m.get("pour") == "oubli"}
    except Exception as exc:
        print(f"[Blind test] oubliés indisponibles ({type(exc).__name__})", flush=True)
        return set()


def choisir(prets, rates, oublies, now=None, rng=random, total=MANCHES):
    """Les clés des morceaux de la partie, dans l'ordre de jeu."""
    now = time.time() if now is None else now
    pris = []

    def prendre(cles, combien):
        for cle in cles:
            if len([c for c in pris if c in cles]) >= combien or len(pris) >= total:
                break
            if cle in prets and cle not in pris:
                pris.append(cle)

    revenants = []
    for cle, r in sorted(rates.items(), key=lambda kv: -float(kv[1].get("depuis") or 0)):
        recent = now - float(r.get("depuis") or 0) < RATE_RECENT
        if rng.random() < RATE_PROBA[0 if recent else 1]:
            revenants.append(cle)
    prendre(revenants, RATES_MAX)
    passe = sorted(oublies)
    rng.shuffle(passe)
    prendre(passe, OUBLIES_MAX)
    reste = sorted(prets)
    rng.shuffle(reste)
    prendre(reste, total)
    rng.shuffle(pris)
    return sans_doublon_a_la_suite(pris, prets)


def sans_doublon_a_la_suite(pris, prets):
    """Pas deux fois le même artiste à la suite, si on peut l'éviter (on échange avec un autre morceau)."""
    artiste = lambda k: prets[pris[k]].get("artist")

    def colle(k):
        return 0 < k < len(pris) and artiste(k) == artiste(k - 1)

    for k in range(1, len(pris)):
        if not colle(k):
            continue
        for j in range(len(pris)):
            if j in (k - 1, k):
                continue
            pris[k], pris[j] = pris[j], pris[k]
            if not any(colle(x) for x in (j, j + 1, k, k + 1)):
                break
            pris[k], pris[j] = pris[j], pris[k]
    return pris


# ── La partie ───────────────────────────────────────────────────────────────

def _en_partie_valorant():
    import karaoke_align
    return karaoke_align.in_game()


def nouvelle(now=None, rng=random):
    global _partie
    if _en_partie_valorant():
        return {"ok": False, "message": dire("en_partie", rng)}
    prets = _prets()
    if len(prets) < MIN_EXTRAITS:
        return {"ok": False, "message": dire("pas_assez", rng, prets=len(prets))}
    with _lock:
        data = lire()
        cles = choisir(prets, data["rates"], _oublies(), now, rng)
        _partie = {"id": uuid.uuid4().hex, "debut": time.time() if now is None else now,
                   "manches": [{"cle": c, **{k: prets[c].get(k) for k in ("n", "artist", "title", "vid")},
                                "artiste": False, "titre": False, "points": 0, "t0": None, "fini": False}
                               for c in cles],
                   "i": None, "score": 0, "seq": 0, "evenements": []}
        return {"ok": True, "id": _partie["id"], "manches": [m["n"] for m in _partie["manches"]],
                "record": data["record"], "annonce": dire("annonce", rng, n=len(cles))}


def _la(pid, i=None):
    if not _partie or _partie["id"] != pid:
        return None
    if i is None:
        return _partie
    if not isinstance(i, int) or not 0 <= i < len(_partie["manches"]):
        return None
    return _partie["manches"][i]


def manche(pid, i, now=None):
    with _lock:
        m = _la(pid, i)
        if m is None or m["fini"]:
            return {"ok": False}
        m["t0"] = time.monotonic() if now is None else now
        _partie["i"] = i
    _ecouter()
    return {"ok": True}


def _ecouter():
    """Le micro écoute la réponse sans le mot « Phospho » (même chose que le bouton du micro)."""
    try:
        import phospho_voice
        phospho_voice.listen(blindtest=True)
    except Exception as exc:
        print(f"[Blind test] micro indisponible ({type(exc).__name__})", flush=True)


def ecoute():
    """Une manche est ouverte : ce que la voix entend est une réponse au blind test."""
    with _lock:
        return bool(_partie and _partie["i"] is not None and not _partie["manches"][_partie["i"]]["fini"])


def _juger(m, texte, source, now, rng):
    """Note la réponse. Renvoie le résultat (dict) ajouté aux évènements de la partie."""
    avant = (m["artiste"], m["titre"])
    points_avant = m["points"]
    if not m["artiste"] and correspond(texte, m.get("artist") or ""):
        m["artiste"] = True
        m["points"] += POINTS_ARTISTE
    if not m["titre"] and correspond(texte, nettoyer_titre(m.get("title"))):
        m["titre"] = True
        m["points"] += POINTS_TITRE
    nouveau = (m["artiste"], m["titre"]) != avant
    bonus = False
    if nouveau and avant == (False, False) and m["t0"] is not None and now - m["t0"] <= BONUS_S:
        m["points"] += BONUS
        bonus = True
    _partie["score"] += m["points"] - points_avant
    termine = m["artiste"] and m["titre"]
    if termine:
        reaction = dire("rapide" if bonus else "tout", rng)
    elif nouveau and m["titre"]:
        reaction = dire("titre", rng)
    elif nouveau:
        reaction = dire("artiste", rng)
    else:
        reaction = None
    _partie["seq"] += 1
    r = {"seq": _partie["seq"], "i": _partie["manches"].index(m), "source": source, "bon": nouveau,
         "artiste": m["artiste"], "titre": m["titre"], "bonus": bonus, "points": m["points"],
         "score": _partie["score"], "termine": termine, "reaction": reaction, "texte": str(texte)[:80]}
    if termine:
        r.update(_finir(m))
    _partie["evenements"].append(r)
    del _partie["evenements"][:-20]
    return r


def _finir(m):
    m["fini"] = True
    _partie["i"] = None
    return {"revele": {"artist": m.get("artist"), "title": m.get("title"), "vid": m.get("vid")}}


def reponse(pid, i, texte, now=None, rng=random):
    """Réponse tapée."""
    with _lock:
        m = _la(pid, i)
        if m is None or m["fini"] or m["t0"] is None:
            return {"ok": False}
        return {"ok": True, **_juger(m, texte, "clavier", time.monotonic() if now is None else now, rng)}


def entendu(texte, now=None, rng=random):
    """Réponse dite (appelé par phospho_voice). Renvoie ce que Phospho dit, ou None : il se tait."""
    with _lock:
        if not _partie or _partie["i"] is None:
            return None
        m = _partie["manches"][_partie["i"]]
        if m["fini"] or not str(texte or "").strip():
            return None
        r = _juger(m, texte, "voix", time.monotonic() if now is None else now, rng)
        return r["reaction"] if r["bon"] else None


def etat(pid, apres=0):
    with _lock:
        p = _la(pid)
        if p is None:
            return {"ok": False}
        return {"ok": True, "score": p["score"], "i": p["i"],
                "evenements": [e for e in p["evenements"] if e["seq"] > apres]}


def fin(pid, i, rng=random):
    """Fin de la manche (temps écoulé ou « passer ») : le morceau est dévoilé."""
    with _lock:
        m = _la(pid, i)
        if m is None:
            return {"ok": False}
        deja = m["fini"]
        out = _finir(m) if not deja else {"revele": {"artist": m.get("artist"), "title": m.get("title"),
                                                     "vid": m.get("vid")}}
        if not deja and not (m["artiste"] or m["titre"]):
            reaction = dire("rate", rng, artiste=m.get("artist") or "")
        elif not deja and not m["titre"]:
            reaction = dire("titre_rate", rng, titre=nettoyer_titre(m.get("title")))
        else:
            reaction = None
        return {"ok": True, **out, "points": m["points"], "artiste": m["artiste"], "titre": m["titre"],
                "score": _partie["score"], "reaction": reaction}


def terminer(pid, now=None, rng=random):
    global _partie
    with _lock:
        p = _la(pid)
        if p is None:
            return {"ok": False}
        _partie = None
        now = time.time() if now is None else now
        data = lire()
        for m in p["manches"]:
            if m["titre"]:
                data["rates"].pop(m["cle"], None)
            elif m["t0"] is not None:                    # manche jouée et titre pas trouvé
                r = data["rates"].setdefault(m["cle"], {"fois": 0})
                r.update(fois=r["fois"] + 1, depuis=now, artist=m.get("artist"), title=m.get("title"))
        jouees = [m for m in p["manches"] if m["t0"] is not None]
        maxi = len(p["manches"]) * (POINTS_ARTISTE + POINTS_TITRE + BONUS)
        ancien = data["record"]
        record = p["score"] > ancien
        if record:
            data["record"] = p["score"]
        data["parties"].append({"date": now, "score": p["score"], "max": maxi, "manches": len(jouees),
                                "trouves": sum(1 for m in jouees if m["titre"]),
                                "rates": [{"artist": m.get("artist"), "title": m.get("title")}
                                          for m in jouees if not m["titre"]]})
        del data["parties"][:-GARDER]
        ecrire(data)
        part = p["score"] / maxi if maxi else 0
        cas = "record" if record and ancien > 0 else "fin_haut" if part >= 0.6 else "fin_moyen" if part >= 0.3 else "fin_bas"
        return {"ok": True, "score": p["score"], "max": maxi, "record": data["record"], "nouveau_record": record,
                "ancien_record": ancien, "rates": data["parties"][-1]["rates"],
                "reaction": dire(cas, rng, score=p["score"], record=ancien)}


def abandon(pid):
    global _partie
    with _lock:
        if _la(pid) is None:
            return {"ok": False}
        _partie = None
        return {"ok": True}


def carnet(n=10):
    """Les n dernières parties, la plus récente en premier (pour le carnet de la chambre)."""
    data = lire()
    return {"record": data["record"], "parties": list(reversed(data["parties"][-n:])),
            "rates_en_attente": len(data["rates"])}
