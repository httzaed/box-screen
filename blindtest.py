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

Avec les potes (salon.py, 14 décembre) : POST /api/blindtest/nouvelle avec {salon: true} lance la partie pour
les téléphones du salon. Chacun répond sur son téléphone (reponse_pote), le serveur juge chaque joueur avec les
mêmes points. Pas de micro (on ne saurait pas qui parle), pas de réponse tapée sur le PC (l'écran est vu par
tous : Hedi joue sur son téléphone aussi). La manche finit au bout du temps, ou dès que tout le monde a tout
trouvé. Les ratés et le record de Hedi ne bougent pas : les scores vont dans le tableau des potes (salon.json).
Le téléphone ne reçoit jamais le titre avant la fin de la manche (pour_pote).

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
MANCHE_S = 20.0           # s : une manche (15 s d'extrait, puis 5 s), comme MANCHE_MS de la page
FIN_VUE = 600             # s : un téléphone voit le classement de la dernière partie pendant 10 min
GARDER = 50               # parties gardées dans le fichier
RATE_RECENT = 3 * 86400   # un raté de moins de 3 jours revient presque à coup sûr
RATE_PROBA = (0.9, 0.5)   # chance de revenir : récent, plus ancien

_lock = threading.Lock()
_partie = None
_fin_salon = None         # la dernière partie entre potes : {date, classement, max, jetons}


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


def nouvelle(now=None, rng=random, joueurs=None):
    """Une partie. joueurs : [(jeton, prénom)] du salon pour jouer entre potes, sinon Hedi seul."""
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
                   "i": None, "score": 0, "seq": 0, "evenements": [], "salon": None}
        out = {"ok": True, "id": _partie["id"], "manches": [m["n"] for m in _partie["manches"]],
               "record": data["record"]}
        if joueurs:
            _partie["salon"] = {t: {"nom": nom, "score": 0} for t, nom in joueurs}
            for m in _partie["manches"]:
                m["j"] = {}
            return {**out, "salon": True, "joueurs": [nom for _, nom in joueurs],
                    "annonce": dire("salon_annonce", rng, n=len(cles), joueurs=len(joueurs))}
        return {**out, "annonce": dire("annonce", rng, n=len(cles))}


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
        entre_potes = bool(_partie["salon"])
    if not entre_potes:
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
        return bool(_partie and not _partie["salon"] and _partie["i"] is not None
                    and not _partie["manches"][_partie["i"]]["fini"])


def _noter(st, m, texte, now):
    """Note la réponse dans st (artiste, titre, points : la manche elle-même pour Hedi seul, la fiche du joueur
    entre potes). Renvoie (nouveau, bonus)."""
    avant = (st["artiste"], st["titre"])
    if not st["artiste"] and correspond(texte, m.get("artist") or ""):
        st["artiste"] = True
        st["points"] += POINTS_ARTISTE
    if not st["titre"] and correspond(texte, nettoyer_titre(m.get("title"))):
        st["titre"] = True
        st["points"] += POINTS_TITRE
    nouveau = (st["artiste"], st["titre"]) != avant
    bonus = False
    if nouveau and avant == (False, False) and m["t0"] is not None and now - m["t0"] <= BONUS_S:
        st["points"] += BONUS
        bonus = True
    return nouveau, bonus


def _juger(m, texte, source, now, rng):
    """Note la réponse. Renvoie le résultat (dict) ajouté aux évènements de la partie."""
    points_avant = m["points"]
    nouveau, bonus = _noter(m, m, texte, now)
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
        if m is None or m["fini"] or m["t0"] is None or _partie["salon"]:
            return {"ok": False}
        return {"ok": True, **_juger(m, texte, "clavier", time.monotonic() if now is None else now, rng)}


def entendu(texte, now=None, rng=random):
    """Réponse dite (appelé par phospho_voice). Renvoie ce que Phospho dit, ou None : il se tait."""
    with _lock:
        if not _partie or _partie["i"] is None or _partie["salon"]:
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
        out = {"ok": True, "score": p["score"], "i": p["i"],
               "evenements": [e for e in p["evenements"] if e["seq"] > apres]}
        if p["salon"]:
            out["joueurs"] = _scores(p)
        return out


def fin(pid, i, rng=random):
    """Fin de la manche (temps écoulé ou « passer ») : le morceau est dévoilé."""
    with _lock:
        m = _la(pid, i)
        if m is None:
            return {"ok": False}
        deja = m["fini"]
        out = _finir(m) if not deja else {"revele": {"artist": m.get("artist"), "title": m.get("title"),
                                                     "vid": m.get("vid")}}
        if p_salon := _partie["salon"]:
            fiches = m.get("j", {})
            if deja or any(f["artiste"] or f["titre"] for f in fiches.values()):
                reaction = None
            else:
                reaction = dire("salon_rate", rng, artiste=m.get("artist") or "")
            return {"ok": True, **out, "points": 0, "artiste": False, "titre": False, "reaction": reaction,
                    "joueurs": [{"nom": p_salon[t]["nom"], "points": f["points"]} for t, f in fiches.items() if f["points"]],
                    "classement": _scores(_partie)}
        if not deja and not (m["artiste"] or m["titre"]):
            reaction = dire("rate", rng, artiste=m.get("artist") or "")
        elif not deja and not m["titre"]:
            reaction = dire("titre_rate", rng, titre=nettoyer_titre(m.get("title")))
        else:
            reaction = None
        return {"ok": True, **out, "points": m["points"], "artiste": m["artiste"], "titre": m["titre"],
                "score": _partie["score"], "reaction": reaction}


# Le bilan à voix haute (15 décembre) : le ton de la voix de Phospho selon la fin de la partie
VOIX_FIN = {"record": "excite", "fin_haut": "excite", "fin_moyen": "calme", "fin_bas": "agace",
            "salon_fin": "excite", "salon_egalite": "excite", "salon_zero": "agace"}


def _dire_fin(texte, cas):
    """Phospho dit le bilan à voix haute, avec le ton du cas (agacé pour taquiner un petit score)."""
    if not texte:
        return
    try:
        import phospho_voice
        phospho_voice.announce(texte, humeur=VOIX_FIN.get(cas, "calme"))
    except Exception:
        pass


def terminer(pid, now=None, rng=random):
    global _partie
    with _lock:
        p = _la(pid)
        if p is None:
            return {"ok": False}
        _partie = None
        now = time.time() if now is None else now
        if p["salon"]:
            return _terminer_salon(p, now, rng)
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
        reaction = dire(cas, rng, score=p["score"], record=ancien)
        _dire_fin(reaction, cas)
        return {"ok": True, "score": p["score"], "max": maxi, "record": data["record"], "nouveau_record": record,
                "ancien_record": ancien, "rates": data["parties"][-1]["rates"], "reaction": reaction}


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


# ── Entre potes (salon.py) ──────────────────────────────────────────────────

def _scores(p):
    """Le classement du moment : [{nom, score, artiste, titre}] (la manche en cours), meilleur score d'abord."""
    m = p["manches"][p["i"]] if p["i"] is not None else None
    lignes = []
    for t, j in p["salon"].items():
        f = (m or {}).get("j", {}).get(t) or {}
        lignes.append({"nom": j["nom"], "score": j["score"], "artiste": bool(f.get("artiste")),
                       "titre": bool(f.get("titre"))})
    return sorted(lignes, key=lambda l: -l["score"])


def reponse_pote(jeton, texte, now=None, rng=random):
    """Réponse tapée sur le téléphone d'un pote. Jamais le titre dans la réponse avant la fin de la manche."""
    with _lock:
        p = _partie
        if not p or not p["salon"] or jeton not in p["salon"] or p["i"] is None:
            return {"ok": False}
        m = p["manches"][p["i"]]
        if m["fini"] or m["t0"] is None or not str(texte or "").strip():
            return {"ok": False}
        now = time.monotonic() if now is None else now
        joueur = p["salon"][jeton]
        st = m["j"].setdefault(jeton, {"artiste": False, "titre": False, "points": 0})
        avant = st["points"]
        nouveau, bonus = _noter(st, m, texte, now)
        joueur["score"] += st["points"] - avant
        tout = st["artiste"] and st["titre"]
        if not nouveau:
            reaction = None
        elif bonus and tout:
            reaction = dire("pote_rapide", rng, nom=joueur["nom"])
        elif tout:
            reaction = dire("pote_tout", rng, nom=joueur["nom"])
        else:
            reaction = dire("pote_titre" if st["titre"] else "pote_artiste", rng, nom=joueur["nom"])
        tous = all((m["j"].get(t) or {}).get("artiste") and (m["j"].get(t) or {}).get("titre") for t in p["salon"])
        p["seq"] += 1
        r = {"seq": p["seq"], "i": p["i"], "source": "pote", "nom": joueur["nom"], "bon": nouveau,
             "artiste": st["artiste"], "titre": st["titre"], "bonus": bonus, "points": st["points"],
             "score": joueur["score"], "termine": tous, "reaction": reaction}
        if tous:
            r["joueurs"] = [{"nom": p["salon"][t]["nom"], "points": f["points"]} for t, f in m["j"].items() if f["points"]]
            r.update(_finir(m))
        if nouveau:
            p["evenements"].append(r)
            del p["evenements"][:-20]
        return {"ok": True, "bon": nouveau, "artiste": st["artiste"], "titre": st["titre"], "bonus": bonus,
                "points": st["points"], "score": joueur["score"]}


def pour_pote(jeton, now=None, maintenant=None):
    """Ce que voit le téléphone d'un pote. partie : None (rien), "autre" (une partie sans lui),
    "en_cours", ou "finie" (le classement de la dernière partie, 10 min)."""
    now = time.monotonic() if now is None else now
    maintenant = time.time() if maintenant is None else maintenant
    with _lock:
        p = _partie
        if p and p["salon"]:
            moi = p["salon"].get(jeton)
            if moi is None:
                return {"partie": "autre"}
            out = {"partie": "en_cours", "id": p["id"], "n": len(p["manches"]), "score": moi["score"],
                   "classement": [{"nom": l["nom"], "score": l["score"]} for l in _scores(p)]}
            i = p["i"]
            if i is not None and not p["manches"][i]["fini"] and p["manches"][i]["t0"] is not None:
                m = p["manches"][i]
                st = m["j"].get(jeton) or {}
                out["manche"] = {"i": i, "reste": round(max(0.0, MANCHE_S - (now - m["t0"])), 1),
                                 "artiste": bool(st.get("artiste")), "titre": bool(st.get("titre")),
                                 "points": st.get("points", 0)}
            finies = [k for k, m in enumerate(p["manches"]) if m["fini"]]
            if finies:
                m = p["manches"][finies[-1]]
                out["revele"] = {"i": finies[-1], "artist": m.get("artist"), "title": m.get("title"),
                                 "points": (m["j"].get(jeton) or {}).get("points", 0)}
            return out
        f = _fin_salon
        if f and maintenant - f["date"] < FIN_VUE and jeton in f["jetons"]:
            return {"partie": "finie", "classement": f["classement"], "max": f["max"]}
        return {"partie": None}


def _terminer_salon(p, now, rng):
    global _fin_salon
    classement = [{"nom": j["nom"], "score": j["score"]} for j in p["salon"].values()]
    classement.sort(key=lambda c: -c["score"])
    maxi = len(p["manches"]) * (POINTS_ARTISTE + POINTS_TITRE + BONUS)
    _fin_salon = {"date": now, "classement": classement, "max": maxi, "jetons": set(p["salon"])}
    try:
        import salon
        tableau = salon.enregistrer("blindtest", classement, maxi, now)
    except Exception as exc:
        print(f"[Blind test] tableau des potes pas écrit ({type(exc).__name__}: {exc})", flush=True)
        tableau = []
    haut = classement[0]["score"] if classement else 0
    gagnants = [c["nom"] for c in classement if c["score"] == haut]
    cas = "salon_zero" if haut <= 0 else "salon_egalite" if len(gagnants) > 1 else "salon_fin"
    if cas == "salon_zero":
        reaction = dire(cas, rng)
    elif cas == "salon_egalite":
        reaction = dire(cas, rng, noms=" et ".join(gagnants), score=haut)
    else:
        reaction = dire(cas, rng, nom=gagnants[0], score=haut)
    _dire_fin(reaction, cas)
    return {"ok": True, "salon": True, "classement": classement, "max": maxi, "score": haut,
            "gagnants": gagnants if haut > 0 else [], "tableau": tableau, "reaction": reaction}
