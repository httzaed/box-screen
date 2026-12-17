"""La langue secrète de Skip et Phospho (17 décembre, idée choisie par Hedi : « go, secret »).

Skip ne parle pas. Phospho et lui se parlent par signes : le cœur de Skip bat un rythme et ses signes s'allument
au-dessus de son auréole ; Phospho répond avec les siens, sur son écran. Ils parlent de ce qui se passe vraiment
(un match, la musique, quelqu'un qui arrive...). Hedi doit deviner, comme dans le jeu Chants of Sennaar.

À NE JAMAIS DIRE À HEDI : ce que veulent dire les signes. Tout est dans skip_langue_secret.toml. Il ne veut pas
le savoir : ne pas le citer dans une réponse, un commit ou une doc. Le serveur n'envoie jamais à la page le sens
d'un signe qu'il n'a pas percé.

1. Les scènes : `lire_situation()` regarde l'état du PC, `scene()` (pure) dit ce qui vient de changer. Une scène
   attend que tout soit calme (pas de partie, Phospho ne parle pas), 3 min au plus. ECART entre deux échanges.
   Rien de neuf : ils bavardent de temps en temps, plus vite quand la chambre vient de s'ouvrir.
2. La page joue l'échange (SSE « skip_langue », ui/chambre/langue.js) et répond « vu ». Seulement là, le carnet
   note la scène : l'heure et ce qui se passait (`indices()`), sans trier, à Hedi de faire le lien.
3. Le carnet (touche K dans la chambre, ui/chambre/langue_carnet.js) : il propose un mot pour un signe. Un seul essai
   par signe, puis il doit revoir le signe. Sans IA : `juger()` compare avec les réponses du fichier secret.
4. La langue vit : 6 mots au début, un nouveau tous les PAS_MOT ou dès qu'il en perce un, au plus ENCOURS signes
   pas percés à la fois. Quand il en connaît beaucoup, ils en redessinent deux de temps en temps (`changer()`).

Données : skip_langue.json (hors git). Essais : python3 skip_langue.py (où tu en es, sans rien révéler),
python3 skip_langue.py --essai (un échange tout de suite, launcher ouvert, chambre ouverte).
Test : python3 -m unittest test_skip_langue
"""
import json
from pathlib import Path
import random
import re
import sys
import threading
import time
import tomllib
import unicodedata

ROOT = Path(__file__).resolve().parent
SECRET = ROOT / "skip_langue_secret.toml"
FILE = ROOT / "skip_langue.json"

DEBUT = 6                     # mots connus au premier jour
PAS_MOT = 30 * 3600           # s : un nouveau mot au plus tard
ENCOURS = 8                   # signes inventés et pas encore percés, au plus
ECART = 4 * 60                # s entre deux échanges
BAVARDE = (14 * 60, 30 * 60)  # s sans rien de neuf avant de bavarder (tiré au hasard)
ENTREE = (15, 35)             # s après l'ouverture de la chambre
ATTEND = 180                  # s : une scène qui n'a pas pu être jouée est oubliée
PRESENT = 120                 # s sans clavier ni souris : Hedi n'est plus là
ABSENCE = 20 * 60             # s : après ça, il « revient »
FRAIS = 180                   # s : un évènement reste un indice ce temps-là
REPOS = {"nuit": 3 * 3600, "bazar": 6 * 3600, "range": 6 * 3600, "fichier_sain": 3600, "musique_debut": 40 * 60,
         "musique_fin": 40 * 60, "meme_morceau": 3600, "valo_ouvert": 1800, "valo_ferme": 1800, "retour": 1800}
SCENES_GARDEES = 8            # dernières scènes par signe, dans le carnet
CHANGE_DES = 10               # mots percés avant qu'ils commencent à changer des signes
CHANGE_PAS = 12 * 86400       # s entre deux changements
TOUR = 4

_lock = threading.RLock()
_diffuser = None
_pages = None
_fil = None
_secret = {"mtime": None, "data": {}}
_etat = {"n": 0, "avant": None, "attente": None, "dernier": 0.0, "bavarde": 0.0, "jouee": {}, "offert": None,
         "evenements": []}


# ── Le dictionnaire ──

def secret():
    """Le fichier secret, relu s'il change. {"mots": {id: ...}, "ordre": [...], "scenes": ..., ...}"""
    try:
        mtime = SECRET.stat().st_mtime_ns
        if mtime != _secret["mtime"]:
            brut = tomllib.loads(SECRET.read_text(encoding="utf-8"))
            _secret["data"] = {"mots": {m["id"]: m for m in brut["mot"]}, "ordre": [m["id"] for m in brut["mot"]],
                               "reserve": brut["reserve"]["traits"], "scenes": brut["scenes"], "phrases": brut["phrases"]}
            _secret["mtime"] = mtime
    except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        print(f"[SKIP] dictionnaire illisible ({type(exc).__name__})", flush=True)
    return _secret["data"]


def _vide(now):
    return {"version": 1, "mots": {}, "dernier_mot": now, "change": 0, "reserve": 0, "anciens": [], "echanges": [],
            "dejavus": []}


def lire(now=None):
    """L'état gardé, avec au moins les DEBUT premiers mots."""
    now = time.time() if now is None else now
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("mots"), dict):
            raise ValueError
        for cle, valeur in _vide(now).items():
            data.setdefault(cle, valeur)
    except FileNotFoundError:
        data = _vide(now)
    except (OSError, ValueError):
        # illisible : on met l'ancien de côté au lieu de l'écraser (c'est tout ce que Hedi a percé)
        try:
            FILE.replace(FILE.with_suffix(f".json.abime-{int(now)}"))
            print("[SKIP] carnet des signes illisible, mis de côté", flush=True)
        except OSError:
            pass
        data = _vide(now)
    connus = [m for m in data["mots"] if m in secret().get("mots", {})]
    for mot in secret().get("ordre", [])[:DEBUT]:
        if mot not in connus:
            _inventer(data, mot, now)
    return data


def ecrire(data):
    tmp = FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)


def _inventer(data, mot, now):
    """Un nouveau mot : son numéro (au hasard, il ne dit rien) et son dessin."""
    pris = {m["s"] for m in data["mots"].values()} | {a["s"] for a in data["anciens"]}
    s = random.randrange(100, 1000)
    while s in pris:
        s = random.randrange(100, 1000)
    data["mots"][mot] = {"s": s, "trait": secret()["mots"][mot]["trait"], "ne": now, "vu": 0, "essai_a": -1,
                         "trouve": None, "scenes": [], "note": ""}


def grandir(data, now):
    """Un nouveau mot si c'est l'heure. Vrai si la langue a grandi."""
    reste = [m for m in secret()["ordre"] if m not in data["mots"]]
    if not reste or sum(not m["trouve"] for m in data["mots"].values()) >= ENCOURS:
        return False
    perces = sum(bool(m["trouve"]) and m["trouve"] > data["dernier_mot"] for m in data["mots"].values())
    if not perces and now - data["dernier_mot"] < PAS_MOT:
        return False
    _inventer(data, reste[0], now)
    data["dernier_mot"] = now
    return True


def changer(data, now, rng=random):
    """Il en sait trop : ils redessinent deux signes qu'il a percés. Vrai si c'est fait."""
    perces = [m for m, v in data["mots"].items() if v["trouve"]]
    if len(perces) < CHANGE_DES or now - data["change"] < CHANGE_PAS:
        return False
    reserve = secret()["reserve"]
    if data["reserve"] + 2 > len(reserve):
        return False
    for mot in rng.sample(perces, 2):
        v = data["mots"][mot]
        data["anciens"].append({"s": v["s"], "trait": v["trait"], "sens": secret()["mots"][mot]["sens"], "t": now})
        del data["mots"][mot]
        _inventer(data, mot, now)
        data["mots"][mot]["trait"] = reserve[data["reserve"]]
        data["reserve"] += 1
    data["change"] = now
    return True


# ── Ce qui se passe ──

def lire_situation(now=None):
    """Une photo de ce que le PC sait. Chaque source en panne vaut None : pas de scène inventée."""
    now = time.time() if now is None else now
    s = {"t": now, "idle": None, "musique": None, "titre": None, "valo": None, "partie": False, "match": None,
         "resultat": None, "match_texte": None, "serie": 1, "ami": None, "bazar": None, "garde": None, "garde_fin": None,
         "garde_objet": None, "garde_n": None}

    def essaie(f):
        try:
            f()
        except Exception:
            pass

    def presence():
        from karaoke_align import user_idle
        s["idle"] = user_idle()

    def musique():
        import music_playback
        import wrapped
        s["musique"] = music_playback.music_on()
        m = wrapped.Tracker._now_playing() if s["musique"] else None
        if m and m.get("title"):
            s["titre"] = " · ".join(x for x in (m.get("artist"), m["title"]) if x)
            s["position"] = m.get("position")

    def valorant():
        import phospho_match
        import valorant_source as valo
        with valo._lock:
            live = dict(valo._state.get("live") or {})
            recap = dict(valo._state.get("recap") or {})
            matchs = list(valo._state.get("matches") or [])
        s["valo"] = bool(live.get("running"))
        s["partie"] = live.get("state") in ("PREGAME", "INGAME")
        fin = phospho_match.fin_du_match(recap)
        if recap.get("match_id") and recap.get("result") in ("win", "loss") and fin and now - fin < 15 * 60 \
                and str(recap.get("mode") or "").lower() not in phospho_match.SANS:
            s["match"], s["resultat"] = recap["match_id"], recap["result"]
            s["serie"] = phospho_match.serie(matchs, recap["match_id"], recap["result"])
            s["match_texte"] = (f"{'victoire' if s['resultat'] == 'win' else 'défaite'} "
                                f"{recap.get('rounds_won')} à {recap.get('rounds_lost')} sur {recap.get('map') or '?'}")

    def ami():
        import phospho_potes
        s["ami"] = bool(phospho_potes.invite())

    def bazar():
        import menage
        s["bazar"] = menage.niveau_chambre(now)

    def garde():
        import skip_garde
        e = skip_garde.etat()
        s["garde"], s["garde_fin"], s["garde_objet"], s["garde_n"] = e["etat"], e["fin"], e["objet"], e["n"]

    for f in (presence, musique, valorant, ami, bazar, garde):
        essaie(f)
    return s


def scene(avant, la, vus=()):
    """Ce qui vient de changer entre deux photos : (scène, ce que le carnet peut en dire), ou None. Pure.
    vus : les matchs dont ils ont déjà parlé."""
    if not avant:
        return None
    heure = time.localtime(la["t"]).tm_hour
    if la["match"] and la["match"] not in vus:
        suite = "_serie" if la["serie"] >= 2 else ""
        return ("victoire" if la["resultat"] == "win" else "defaite") + suite, None
    if avant["garde"] == "menace" and la["garde"] == "calme":
        return "danger_fini", "Skip venait de régler une alerte"
    if avant["garde"] == "analyse" and avant["garde_objet"] and la["garde"] == "calme" and la["garde_fin"] == "propre":
        return "fichier_sain", "Skip venait de vérifier un fichier"
    if None not in (avant["ami"], la["ami"]) and avant["ami"] != la["ami"]:
        return ("ami_arrive", "quelqu'un venait de te rejoindre") if la["ami"] else ("ami_part", "tu venais de te retrouver seul")
    if None not in (avant["idle"], la["idle"]) and avant["idle"] >= ABSENCE and la["idle"] < 60:
        duree = f"tu n'étais pas là depuis {_duree(avant['idle'])}"
        return ("matin" if 6 <= heure < 12 and avant["idle"] >= 4 * 3600 else "retour"), duree
    if None not in (avant["bazar"], la["bazar"]):
        if la["bazar"] >= 2 > avant["bazar"]:
            return "bazar", "la caméra du salon venait de passer"
        if la["bazar"] == 0 and avant["bazar"] >= 1:
            return "range", "la caméra du salon venait de passer"
    if None not in (avant["valo"], la["valo"]) and avant["valo"] != la["valo"]:
        return ("valo_ouvert", "Valorant venait de s'ouvrir") if la["valo"] else ("valo_ferme", "Valorant venait de se fermer")
    if avant["musique"] is False and la["musique"]:
        return "musique_debut", "un morceau venait de démarrer"
    if avant["musique"] and la["musique"] is False:
        return "musique_fin", "plus rien ne jouait"
    if la["musique"] and la["titre"] and avant["titre"] == la["titre"] \
            and isinstance(avant.get("position"), (int, float)) and isinstance(la.get("position"), (int, float)) \
            and avant["position"] > 60 and la["position"] < 10:
        return "meme_morceau", "le morceau venait de repartir du début"
    if heure < 5 and (time.localtime(avant["t"]).tm_hour != heure or not avant.get("nuit_vue")):
        return "nuit", None
    return None


def _duree(s):
    return f"{int(s // 3600)} h" if s >= 3600 else f"{int(s // 60)} min"


def indices(la, quoi=None):
    """Ce qui se passait, pour le carnet : tout, sans trier (trier serait souffler la réponse)."""
    faits = [quoi] if quoi else []
    if la.get("match_texte"):
        faits.append("dernier match : " + la["match_texte"])
    if la.get("valo"):
        faits.append("Valorant ouvert")
    faits.append("musique : " + la["titre"] if la.get("musique") and la.get("titre") else
                 "musique en cours" if la.get("musique") else "pas de musique")
    if la.get("ami"):
        faits.append("tu n'étais pas seul")
    return faits


def _lignes(echange):
    return [("skip" if l[0] == "s" else "phospho", l[2:].split()) for l in echange]


def composer(nom, data, rng=random, la=None):
    """Un échange pour cette scène, avec les seuls mots qu'ils ont déjà inventés. [(qui, [mot...])], ou None."""
    scenes = secret()["scenes"]
    choix = [_lignes(e) for e in scenes.get(nom, [])]
    if not choix and nom.endswith("_serie"):
        return None
    ok = [e for e in choix if all(m in data["mots"] for _, mots in e for m in mots)]
    if not ok:
        return composer(nom[:-6], data, rng, la) if nom.endswith("_serie") else None
    # les signes pas encore percés et peu vus reviennent plus souvent ; pas deux fois de suite le même échange
    recent = data["dejavus"][-3:]

    def poids(e):
        mots = {m for _, l in e for m in l}
        p = 1 + sum(2 / (1 + data["mots"][m]["vu"]) + .5 for m in mots if not data["mots"][m]["trouve"])
        return p * (.15 if _cle(e) in recent else 1)
    return rng.choices(ok, [poids(e) for e in ok])[0]


def _cle(echange):
    return "|".join(q[0] + ":" + " ".join(m) for q, m in echange)


# ── Jouer un échange ──

def _signe(data, mot):
    v, m = data["mots"][mot], secret()["mots"][mot]
    return {"s": v["s"], "trait": v["trait"], "rythme": [int(c == "-") for c in m["rythme"]],
            "sens": m["sens"] if v["trouve"] else None}


def envoyer(nom, la, quoi=None, rng=random, now=None):
    """Compose et envoie l'échange à la page. Il n'est noté au carnet que si elle répond « vu »."""
    now = time.time() if now is None else now
    with _lock:
        data = lire(now)
        e = composer(nom, data, rng, la)
        if not e or not _diffuser:
            return False
        _etat["n"] += 1
        _etat["offert"] = {"n": _etat["n"], "e": e, "t": now, "faits": indices(la, quoi), "nom": nom}
        message = {"n": _etat["n"], "lignes": [{"qui": q, "signes": [_signe(data, m) for m in mots]} for q, mots in e],
                   "gene": not nom.startswith("bavardage")}
        _etat["dernier"] = now
        _etat["bavarde"] = now + rng.uniform(*BAVARDE)
    _diffuser("skip_langue", message)
    return True


def vu(n, lieu="chambre", now=None):
    """La page a joué l'échange jusqu'au bout : le carnet le note."""
    now = time.time() if now is None else now
    with _lock:
        o = _etat["offert"]
        if not o or o["n"] != n:
            return False
        _etat["offert"] = None
        data = lire(now)
        lignes = o["e"] if lieu == "chambre" else [l for l in o["e"] if l[0] == "phospho"]   # chambre fermée : Skip n'a pas été vu
        mots = {m for _, l in lignes for m in l if m in data["mots"]}
        if not mots:
            return False
        i = [{"qui": q, "s": [data["mots"][m]["s"] for m in l if m in data["mots"]]} for q, l in lignes]
        for mot in mots:
            v = data["mots"][mot]
            v["vu"] += 1
            v["scenes"] = (v["scenes"] + [{"t": o["t"], "faits": o["faits"], "lignes": i}])[-SCENES_GARDEES:]
        data["dejavus"] = (data["dejavus"] + [_cle(o["e"])])[-12:]
        ecrire(data)
    return True


# ── Deviner ──

PETITS = {"je", "tu", "il", "elle", "on", "ils", "le", "la", "les", "un", "une", "des", "de", "du", "d", "l", "a", "au",
          "se", "s", "est", "c", "ca", "etre", "avoir", "ton", "ta", "mon", "ma", "son", "sa", "j", "t", "as", "ai", "en", "ce", "qu", "que"}


def _plat(texte):
    t = unicodedata.normalize("NFD", str(texte).lower().replace("œ", "oe"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def _coeur(texte):
    """La réponse sans ses petits mots (sauf si elle n'est faite que de ça)."""
    mots = _plat(texte)
    return " ".join([m for m in mots if m not in PETITS] or mots)


def _faute(a, b):
    """Vrai si a et b sont à une faute près (lettre en trop, en moins, changée, ou deux lettres inversées)."""
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:] or \
        (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])


def juger(mot, texte):
    """« juste », « proche » ou « faux ». Une phrase qui contient le mot parmi d'autres est « proche »."""
    m = secret()["mots"][mot]
    brut, coeur = " ".join(_plat(texte)), _coeur(texte)
    dits = [(" ".join(_plat(d)), _coeur(d)) for d in m["dit"]]
    if any(brut == b or _faute(coeur, c) for b, c in dits):
        # une faute d'un mot qui est la réponse d'un autre signe (« jour » et « jouer ») n'est pas une faute
        exact = any(brut == b or coeur == c for b, c in dits)
        autre = any(coeur == _coeur(d) for k, x in secret()["mots"].items() if k != mot for d in x["dit"])
        if exact or not autre:
            return "juste"
    morceaux = coeur.split()
    if any(_faute(x, c) for x in morceaux for _, c in dits) or any(coeur == _coeur(p) or brut == " ".join(_plat(p)) for p in m["proche"]):
        return "proche"
    return "faux"


def _dire(sorte, rng=random):
    return rng.choice(secret()["phrases"][sorte])


def essayer(s, texte, now=None, rng=random):
    """Hedi propose un mot pour le signe s."""
    now = time.time() if now is None else now
    texte = " ".join(str(texte or "").split())[:40]
    with _lock:
        data = lire(now)
        mot = next((k for k, v in data["mots"].items() if v["s"] == s and v["vu"]), None)
        if not mot or not texte or not _plat(texte):
            return {"ok": False, "verdict": "rien"}
        v = data["mots"][mot]
        if v["trouve"]:
            return {"ok": True, "verdict": "deja"}
        if v["essai_a"] >= v["vu"]:
            return {"ok": False, "verdict": "attendre", "phrase": _dire("attendre", rng)}
        verdict = juger(mot, texte)
        v["note"], v["essai_a"] = texte, v["vu"]
        if verdict == "juste":
            v["trouve"] = now
            grandir(data, now)
            _etat["attente"] = {"nom": "compris", "t": now, "quoi": "tu venais de percer un signe", "pas_avant": now + 45}
            print("[SKIP] Hedi a percé un signe", flush=True)
        ecrire(data)
    return {"ok": verdict == "juste", "verdict": verdict, "phrase": _dire(verdict, rng)}


def vue():
    """Le carnet, pour la page : les signes déjà vus, jamais le sens d'un signe pas percé."""
    with _lock:
        data = lire()
        signes = []
        for mot, v in data["mots"].items():
            if not v["vu"]:
                continue
            signes.append({**_signe(data, mot), "vu": v["vu"], "note": v["note"], "trouve": bool(v["trouve"]),
                           "peut": not v["trouve"] and v["essai_a"] < v["vu"], "scenes": v["scenes"][::-1]})
        traits = {v["s"]: v["trait"] for v in data["mots"].values()}
        traits.update({a["s"]: a["trait"] for a in data["anciens"]})
        sens = {v["s"]: secret()["mots"][m]["sens"] for m, v in data["mots"].items() if v["trouve"]}
        sens.update({a["s"]: a["sens"] for a in data["anciens"]})
        montres = {x["s"] for x in signes} | {a["s"] for a in data["anciens"]} | {n for x in signes for sc in x["scenes"] for l in sc["lignes"] for n in l["s"]}
        signes.sort(key=lambda x: x["s"])                # l'ordre d'invention ne doit rien souffler
        return {"signes": signes, "anciens": [{"s": a["s"], "trait": a["trait"], "sens": a["sens"]} for a in data["anciens"]],
                "traits": {str(k): t for k, t in traits.items() if k in montres}, "sens": {str(k): t for k, t in sens.items()}}


def recevoir(action, corps, now=None):
    """Ce que la page envoie (POST /api/skip/langue/<action>)."""
    corps = corps if isinstance(corps, dict) else {}
    now = time.time() if now is None else now
    if action == "vu":
        return {"ok": vu(corps.get("n"), "chambre" if corps.get("chambre") else "dashboard", now)}
    if action == "deviner":
        return {**essayer(corps.get("s"), corps.get("mot"), now), "carnet": vue()}
    if action == "chambre":                              # la chambre vient de s'ouvrir : ils ne restent pas muets longtemps
        with _lock:
            _etat["bavarde"] = min(_etat["bavarde"] or 9e18, max(now + random.uniform(*ENTREE), _etat["dernier"] + ECART))
        return {"ok": True}
    if action == "essai":
        la = lire_situation(now)
        return {"ok": envoyer(_bavardage(la), la, now=now)}
    return {"ok": False}


def montrer():
    """« Phospho, montre-moi le carnet des signes » (phospho_reponses.toml)."""
    with _lock:
        if not any(v["vu"] for v in lire()["mots"].values()):
            return False, "Quels signes ? Je vois pas de quoi tu parles."
    import phospho_memory
    phospho_memory.show("signes")
    return True, "Tu trouveras rien. Mais vas-y, regarde."


# ── En fond ──

def _bavardage(la, rng=random):
    sortes = ["bavardage"] + (["bavardage_musique"] * 2 if la["musique"] else []) + (["bavardage_jeu"] if la["valo"] else [])
    return rng.choice(sortes)


def _calme():
    """Phospho ne parle pas et n'écoute pas, et rien n'attend d'être dit."""
    import phospho_voice as v
    with v.lock:
        if v.ticket or v.announcements or any(time.monotonic() < f for f in v.en_route.values()):
            return False
    e = v.status()
    return not e["hidden"] and e["phase"] == "repos"


def tour(now=None, lire_s=lire_situation, calme=_calme, rng=random):
    """Un passage : repère une scène, et la joue quand c'est calme. Renvoie le nom de la scène jouée, ou None."""
    now = time.time() if now is None else now
    la = lire_s(now)
    with _lock:
        avant = _etat["avant"]
        la["nuit_vue"] = bool(avant and (avant.get("nuit_vue") or time.localtime(now).tm_hour < 5))
        if avant and la["musique"] is None:              # on ne sait pas : on garde ce qu'on savait
            la["musique"], la["titre"] = avant["musique"], avant["titre"]
        if avant and la["bazar"] is None:
            la["bazar"] = avant["bazar"]
        neuf = scene(avant, la, _etat["jouee"].get("matchs", []))
        if avant is None:                                # au démarrage : ce qui est déjà là n'est pas une nouvelle
            _etat["jouee"]["matchs"] = [la["match"]] if la["match"] else []
            _etat["bavarde"] = _etat["bavarde"] or now + rng.uniform(*BAVARDE)
        _etat["avant"] = la
        if neuf:
            nom, quoi = neuf
            if la["match"] and nom.split("_")[0] in ("victoire", "defaite"):
                _etat["jouee"]["matchs"] = (_etat["jouee"].get("matchs", []) + [la["match"]])[-20:]
            if now - _etat["jouee"].get(nom, 0) >= REPOS.get(nom, 0):
                _etat["attente"] = {"nom": nom, "t": now, "quoi": quoi}
        a = _etat["attente"]
        if a and now - a["t"] > ATTEND:
            a = _etat["attente"] = None
        if la["partie"] or la["garde"] in ("menace", "analyse", "garde") or (_pages and not _pages()):
            return None
        if la["idle"] is not None and la["idle"] > PRESENT:
            return None
        if a and now < a.get("pas_avant", 0):
            return None
        if now - _etat["dernier"] < (45 if a else ECART) or (not a and now < _etat["bavarde"]):
            return None
        if not calme():
            return None
        data = lire(now)
        if grandir(data, now) | changer(data, now, rng):
            ecrire(data)
        _etat["attente"] = None
    nom = a["nom"] if a else _bavardage(la, rng)
    ok = envoyer(nom, la, a and a["quoi"], rng, now)
    if not ok and a is None and nom != "bavardage":
        nom = "bavardage"
        ok = envoyer(nom, la, None, rng, now)
    if not ok:
        with _lock:
            if a is None:
                _etat["bavarde"] = now + rng.uniform(*BAVARDE)
        return None
    with _lock:
        _etat["jouee"][nom] = now
    return nom


def _boucle():
    time.sleep(25)                                       # le launcher d'abord
    while True:
        try:
            tour()
        except Exception as exc:
            print(f"[SKIP] signes : {type(exc).__name__}: {exc}", flush=True)
            time.sleep(60)
        time.sleep(TOUR)


def demarrer(diffuser, pages=None):
    """Appelé par control_server.start(). pages() : vrai si un dashboard est ouvert."""
    global _diffuser, _pages, _fil
    _diffuser, _pages = diffuser, pages
    if _fil is None:
        _fil = threading.Thread(target=_boucle, daemon=True, name="skip-langue")
        _fil.start()


def main(args):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--essai" in args:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:7420/api/skip/langue/essai", data=b"{}",
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            ok = json.loads(urllib.request.urlopen(req, timeout=10).read()).get("ok")
        except OSError as exc:
            print(f"Le launcher ne répond pas ({exc}).")
            return 1
        print("Regarde-les, dans la chambre." if ok else "Ils n'ont rien à se dire pour l'instant.")
        return 0
    c = vue()
    print(f"{len(c['signes'])} signes vus, {sum(s['trouve'] for s in c['signes'])} percés.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
