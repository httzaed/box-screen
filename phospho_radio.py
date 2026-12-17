"""La radio de Phospho (14 décembre, PLAN_SANS_TOKENS.md idée 4) : « Phospho, lance la radio ».

Phospho enchaîne tes morceaux sur YouTube et parle par-dessus l'intro d'un morceau sur deux, comme un animateur :
il présente le titre, fait une dédicace, un flash info à sa sauce, ressort un son oublié, fête son artiste du mois.

Qui fait quoi :
1. La programmation (choisir) : tes morceaux de l'historique (nettoyage du Wrapped, wrapped._prepare), surtout
   ceux du mois, un peu d'oubliés (beaucoup écoutés, plus depuis 60 jours) et son artiste du mois. Jamais deux fois
   le même artiste à la suite, jamais un morceau déjà passé dans l'émission ni écouté depuis moins de 3 h.
2. Les textes : écrits par le cerveau local (phospho_llm.ecrire_local, Mistral sur la 4090 : zéro appel à Claude),
   pendant le morceau d'avant, à partir de faits précis (écoutes, jours sans l'écouter, l'arrêté du jour de sa
   ville, le dernier match). Mêmes garde-fous que ses autres phrases (phospho_llm.check : pas de nom ni de chiffre
   inventé). Sinon une phrase toute faite de phospho_radio.toml. La longueur suit l'intro du morceau quand il est
   analysé (analyse_son.lire : la partie « intro »).
3. L'enchaînement : l'extension youtube_sync envoie la position et la durée de la vidéo (control_server appelle
   position()). 1,5 s avant la fin, le morceau suivant part par phospho_dj.play (même onglet). Quand il commence,
   le son de YouTube baisse (ordre « baisse » dans la réponse à l'extension, version 1.4), Phospho parle
   (phospho_voice.announce, voix Kyutai, et sa bulle), puis le son remonte (« remonte ») après le temps estimé.
4. « Phospho, coupe la radio » : le morceau en cours finit, une phrase de fin, puis YouTube se met en pause
   (sinon YouTube lancerait sa propre suite). « Suivant » pendant la radio : le morceau suivant de la radio.
5. Compétitive (micro coupé, phospho_voice._competitive) : la radio s'arrête à la fin du morceau, et reprend
   après le match (réglage reprise_apres_match du .toml). Hedi n'écoute pas de musique en compétitive.

Données (hors git) : phospho_radio.json (émissions, morceaux passés), phospho_radio_log.jsonl (chaque
intervention : sorte, texte, qui l'a écrit, refus). Essai sans rien lancer : python3 phospho_radio.py
(la programmation et les textes des 5 prochains morceaux). Test : python3 -m unittest test_phospho_radio
"""
import json
import math
import random
import re
import threading
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "phospho_radio.toml"
DATA = ROOT / "phospho_radio.json"
LOG = ROOT / "phospho_radio_log.jsonl"
LOG_MAX = 5 * 1024 * 1024

VID = re.compile(r"^[A-Za-z0-9_-]{11}$")
FIN_AVANT = 1.5          # s avant la fin de la vidéo : on lance la suivante (avant que YouTube lance la sienne)
PAUSE_AVANT = 0.8        # s avant la fin : pause, quand la radio est coupée
JOUE_S = 2.0             # une position reçue il y a moins de 2 s : YouTube joue
DEPART_S = 25.0          # le morceau lancé n'a pas démarré dans ce délai : on oublie de parler dessus
MOTS_S = 2.8             # mots par seconde de la voix Kyutai (avec le filtre), pour savoir quand remonter le son
LATENCE = 1.5            # s : le temps que la voix commence à parler
INTRO_DEFAUT = 8.0       # s : intro supposée d'un morceau pas analysé
RECENT_S = 3 * 3600      # un morceau écouté il y a moins de 3 h ne passe pas
DUREE_MIN, DUREE_MAX = 60, 600
OUBLI_JOURS, OUBLI_ECOUTES = 60, 5
TOP = 80                 # les morceaux les plus écoutés des 30 derniers jours
PARTS = (("top", 0.6), ("oubli", 0.2), ("mois", 0.2))
FLASH_TOUS = 4           # au plus un flash info toutes les 4 interventions
TICK = 2.0

SCHEMA = {"type": "object", "properties": {"texte": {"type": "string"},
                                          "humeur": {"type": "string", "enum": ["calme", "excite", "agace"]}},
          "required": ["texte"]}
SYSTEM = (
    "Tu es Phospho, le petit bonhomme dont la tête est un écran, qui vit sur le PC de Hedi. Ce soir tu animes "
    "{nom}, {slogan} : une radio pirate de gauche, drôle et chaleureuse. Tu tutoies Hedi. Tu parles par-dessus "
    "l'intro du morceau qui commence : ta phrase est lue à voix haute, en français familier et naturel, comme un "
    "animateur de radio libre. {mots} mots au plus, une ou deux phrases. Utilise UNIQUEMENT les faits donnés : "
    "n'invente aucun chiffre, aucun nom, aucun événement. Recopie l'artiste et le titre tels quels. Pas d'emoji, "
    "pas d'insulte, rien sur le physique de Hedi. Ne dis jamais l'heure si elle n'est pas dans les faits. "
    "Réponds uniquement en JSON : {{\"texte\": \"...\", \"humeur\": \"calme|excite|agace\"}}."
)

_lock = threading.Lock()
_conf = {"mtime": None, "data": None}
_etat = {
    "allumee": False, "derniere": False, "coupee_par_match": False,
    "courant": None,      # {"vid", "cle"?, "duree"} : la vidéo qui joue
    "prochain": None,     # le morceau choisi pour après, avec son texte
    "lance": None,        # le morceau qu'on vient de lancer, en attente de son départ : {..., "depuis"}
    "joues": [],          # clés des morceaux passés dans l'émission
    "artistes": [],       # les derniers artistes passés
    "n": 0,               # morceaux lancés dans l'émission
    "dits": 0, "dernier_flash": -99,
    "ordre": [],          # ordres pour l'extension : "baisse", "remonte", "pause"
    "remonte_a": None,    # heure (monotonic) où remonter le son
    "vu": float("-inf"),  # dernière position reçue
    "suivant_parti": None,  # la vidéo pour laquelle le suivant est déjà parti
    "ecriture": None,     # fil qui écrit le texte du prochain
}
_thread = None
_stop = threading.Event()


# ── Réglages et phrases ────────────────────────────────────────────────────

def config():
    """phospho_radio.toml, relu s'il change."""
    try:
        mtime = CONFIG.stat().st_mtime
    except OSError:
        mtime = None
    if _conf["data"] is None or mtime != _conf["mtime"]:
        try:
            data = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        radio = {"nom": "Phospho FM", "slogan": "la radio pirate qui émet depuis ton PC", "parle_chaque": 2,
                 "baisse": 0.3, "reprise_apres_match": True, "mots_max": 32, "mots_min": 10,
                 **(data.get("radio") or {})}
        _conf.update(mtime=mtime, data={"radio": radio, "consignes": data.get("consignes") or {},
                                        "phrases": data.get("phrases") or {}})
    return _conf["data"]


def _champs(texte):
    return set(re.findall(r"\{(\w+)\}", texte))


def phrase(sorte, valeurs, rng=random):
    """Une phrase toute faite de la sorte demandée, avec ses champs remplis, ou "" s'il n'y en a pas."""
    options = [p for p in config()["phrases"].get(sorte) or []
               if _champs(p) <= {k for k, v in valeurs.items() if v not in (None, "")}]
    if not options:
        return ""
    return rng.choice(options).format_map({k: valeurs[k] for k in valeurs})


def _log(entry):
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            LOG.replace(LOG.with_name(LOG.name + ".1"))
        with open(LOG, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _donnees():
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _garder(**changes):
    data = {**_donnees(), **changes}
    try:
        tmp = DATA.with_name(DATA.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(DATA)
    except OSError:
        pass


# ── La programmation ───────────────────────────────────────────────────────

def catalogue(rows, now):
    """Les morceaux qu'on peut passer, par clé « artiste|titre » : artiste, titre, vidéo (la dernière version
    écoutée), durée, écoutes en tout et sur 30 jours, dernière écoute."""
    out = {}
    for r in rows:
        cle = r.get("tk")
        if not cle:
            continue
        d = out.setdefault(cle, {"cle": cle, "ak": r.get("ak"), "artistes": {}, "titres": {}, "vid": None,
                                 "duree": None, "ecoutes": 0, "ecoutes_mois": 0, "derniere": 0.0})
        d["ecoutes"] += 1
        t = float(r.get("t") or 0)
        if now - t <= 30 * 86400:
            d["ecoutes_mois"] += 1
        d["derniere"] = max(d["derniere"], t)
        d["artistes"][r.get("a")] = d["artistes"].get(r.get("a"), 0) + 1
        d["titres"][r.get("ti")] = d["titres"].get(r.get("ti"), 0) + 1
        if VID.match(str(r.get("vid") or "")):
            d["vid"] = r["vid"]
        try:
            if float(r.get("duration") or 0) > 0:
                d["duree"] = float(r["duration"])
        except (TypeError, ValueError):
            pass
    for d in out.values():
        d["artiste"] = max(d.pop("artistes").items(), key=lambda kv: kv[1])[0]
        d["titre"] = max(d.pop("titres").items(), key=lambda kv: kv[1])[0]
    return out


def choisir(cat, *, joues=(), artistes=(), now=None, artiste_du_mois=None, rng=random):
    """Le prochain morceau de l'émission, avec la raison de son choix (« top », « oubli », « mois »), ou None."""
    now = time.time() if now is None else now
    bloques = {a for a in list(artistes)[-2:] if a}
    ok = [d for d in cat.values()
          if d["vid"] and d["duree"] and DUREE_MIN <= d["duree"] <= DUREE_MAX and d["cle"] not in joues
          and now - d["derniere"] >= RECENT_S and d["ak"] not in bloques]
    if not ok:
        return None
    top = sorted((d for d in ok if d["ecoutes_mois"]), key=lambda d: -d["ecoutes_mois"])[:TOP]
    groupes = {
        "top": top,
        "oubli": [d for d in ok if d["ecoutes"] >= OUBLI_ECOUTES and now - d["derniere"] >= OUBLI_JOURS * 86400],
        "mois": [d for d in ok if artiste_du_mois and d["ak"] == artiste_du_mois],
    }
    parts = [(nom, poids) for nom, poids in PARTS if groupes[nom]]
    if parts:
        nom = rng.choices([n for n, _ in parts], [p for _, p in parts])[0]
        liste = groupes[nom]
        poids = [math.sqrt(d["ecoutes_mois"] if nom == "top" else d["ecoutes"]) or 1 for d in liste]
        d = rng.choices(liste, poids)[0]
    else:
        nom, d = "top", rng.choice(ok)
    return {**d, "pour": nom}


def _rows():
    import wrapped
    return wrapped._prepare(wrapped.load_history())


def _artiste_du_mois():
    try:
        import phospho_gouts
        return ((phospho_gouts.snapshot() or {}).get("artiste_du_mois") or {}).get("ak")
    except Exception:
        return None


# ── Les textes ─────────────────────────────────────────────────────────────

def intro(cle):
    """Les secondes d'intro du morceau d'après son analyse (analyse_son), sinon INTRO_DEFAUT."""
    try:
        import analyse_son
        a = analyse_son.lire(cle) or {}
    except Exception:
        a = {}
    parties = a.get("parties") or []
    if parties and isinstance(parties[0], dict) and parties[0].get("nom") == "intro":
        p = parties[0]
        fin = p.get("fin", p.get("end"))
        if fin is None and len(parties) > 1:
            fin = parties[1].get("debut", parties[1].get("start"))
        try:
            return max(3.0, float(fin))
        except (TypeError, ValueError):
            pass
    return INTRO_DEFAUT


def mots_pour(secondes):
    r = config()["radio"]
    return int(max(r["mots_min"], min(r["mots_max"], round((secondes - LATENCE) * MOTS_S))))


def _flash():
    """Des faits pour le flash info : l'arrêté du jour de sa ville, le dernier match, le ménage."""
    out = {}
    try:
        import ville
        m = (ville.etat() or {}).get("mairie") or {}
        if m.get("phrase"):
            out["arrêté du jour de ta ville"] = m["phrase"]
    except Exception:
        pass
    try:
        import phospho_llm
        matches = phospho_llm._matches()
        if matches and time.time() - float(matches[0].get("ended_at") or matches[0].get("t") or 0) < 86400:
            f = phospho_llm.match_facts(matches[0])
            out["dernier match de Hedi"] = {k: v for k, v in f.items() if v not in (None, "")}
    except Exception:
        pass
    return out


def sorte_pour(track, n, dernier_flash, rng=random):
    """Quelle intervention pour ce morceau : ouverture (le premier), oubli, mois, ou annonce / dédicace / flash."""
    if n == 0:
        return "ouverture"
    if track.get("pour") in ("oubli", "mois"):
        return track["pour"]
    choix = ["annonce", "annonce", "dedicace"] + (["flash"] if n - dernier_flash >= FLASH_TOUS else [])
    return rng.choice(choix)


def _pas_seul():
    """La pudeur (phospho_potes) : devant ses invités, pas le nombre d'écoutes de Hedi."""
    try:
        import phospho_potes
        return phospho_potes.invite()
    except Exception:
        return False


def faits(track, sorte, now=None):
    now = time.time() if now is None else now
    r = config()["radio"]
    out = {"nom de la radio": r["nom"], "artiste": track["artiste"], "titre": track["titre"]}
    if _pas_seul():
        return out
    out["écoutes en tout"] = track["ecoutes"]
    if track.get("ecoutes_mois"):
        out["écoutes ces 30 jours"] = track["ecoutes_mois"]
    if sorte == "oubli":
        out["jours sans l'écouter"] = int((now - track["derniere"]) // 86400)
    if sorte == "mois":
        out["c'est ton artiste du mois"] = "oui"
    if sorte in ("ouverture", "fin"):
        out["slogan"] = r["slogan"]
    if sorte == "flash":
        out["flash"] = _flash() or {"rien de neuf": "pas de nouvelle aujourd'hui"}
    return out


def ecrire(track, sorte, *, now=None, rng=random):
    """Le texte d'une intervention : {"texte", "humeur", "par", "refus"?}. Le cerveau local d'abord, sinon une
    phrase toute faite. Jamais Claude."""
    now = time.time() if now is None else now
    r = config()["radio"]
    mots = mots_pour(intro(track["cle"])) if track.get("cle") else r["mots_max"]
    f = faits(track, sorte, now)
    valeurs = {"artiste": track.get("artiste"), "titre": track.get("titre"), "ecoutes": track.get("ecoutes"),
               "ecoutes_mois": track.get("ecoutes_mois") or None, "nom": r["nom"], "slogan": r["slogan"],
               "heure": time.strftime("%H h %M", time.localtime(now)),
               "jours": f.get("jours sans l'écouter")}
    refus = ""
    try:
        import phospho_llm
        consigne = config()["consignes"].get(sorte) or ""
        system = SYSTEM.format(nom=r["nom"], slogan=r["slogan"], mots=mots)
        user = f"Faits : {json.dumps(f, ensure_ascii=False)}\n\n{consigne}"
        raw = phospho_llm.ecrire_local(system, user, SCHEMA)
        if raw:
            texte, humeur = phospho_llm._parse(raw, "texte"), phospho_llm._parse(raw, "humeur")
            if isinstance(texte, str) and texte.strip():
                extra = json.dumps(f, ensure_ascii=False) + " " + r["nom"] + " " + r["slogan"] + " Villejuif"
                clean, refus = phospho_llm.check(texte, {}, extra=extra, max_len=mots * 9, facts_only=True)
                if not refus and len(clean.split()) <= mots + 6:
                    return {"texte": clean, "humeur": humeur if humeur in ("calme", "excite", "agace") else "excite",
                            "par": "local", "sorte": sorte}
                refus = refus or "trop long"
            else:
                refus = "réponse illisible"
    except Exception as exc:
        refus = f"{type(exc).__name__}"
    texte = phrase(sorte, valeurs, rng) or phrase("annonce", valeurs, rng)
    return {"texte": texte, "humeur": "excite" if sorte in ("ouverture", "mois", "oubli") else "calme",
            "par": "phrase toute faite", "sorte": sorte, **({"refus": refus} if refus else {})}


# ── L'antenne ──────────────────────────────────────────────────────────────

def _competitive():
    try:
        import phospho_voice
        return bool(phospho_voice._competitive())
    except Exception:
        return False


def _dire(texte, humeur, label="Radio"):
    """Sa bulle et sa voix. Renvoie True si la voix va parler (sinon on ne baisse pas le son)."""
    from phospho_text import strip_tags
    try:
        import phospho_memory
        phospho_memory.speak(strip_tags(texte), "content", label=label)
    except Exception:
        pass
    try:
        import phospho_voice
        return bool(phospho_voice.announce(texte, humeur=humeur))
    except Exception:
        return False


def _preparer(now=None):
    """Choisit le prochain morceau et écrit son texte, dans un fil (le cerveau local met 1 à 2 s)."""
    with _lock:
        if not _etat["allumee"] or _etat["prochain"] or (_etat["ecriture"] and _etat["ecriture"].is_alive()):
            return
        joues, artistes, n, flash = list(_etat["joues"]), list(_etat["artistes"]), _etat["n"], _etat["dernier_flash"]

    def run():
        try:
            t = time.time() if now is None else now
            track = choisir(catalogue(_rows(), t), joues=joues, artistes=artistes, now=t,
                            artiste_du_mois=_artiste_du_mois())
            if not track:
                return
            parle = n == 0 or n % max(1, int(config()["radio"]["parle_chaque"])) == 0
            if parle:
                track["texte"] = ecrire(track, sorte_pour(track, n, flash), now=t)
            with _lock:
                if _etat["allumee"] and not _etat["prochain"]:
                    _etat["prochain"] = track
        except Exception as exc:
            print(f"[Radio] programmation impossible : {type(exc).__name__}: {exc}", flush=True)

    th = threading.Thread(target=run, daemon=True, name="radio-ecriture")
    with _lock:
        _etat["ecriture"] = th
    th.start()


def _lancer(now):
    """Lance le morceau prêt (phospho_dj.play). Appelé sous _lock."""
    track = _etat["prochain"]
    if not track:
        return False
    _etat["prochain"] = None
    try:
        import phospho_dj
        phospho_dj.play(track["vid"])
    except Exception as exc:
        print(f"[Radio] lancement impossible : {exc}", flush=True)
        return False
    _etat["lance"] = {**track, "depuis": now}
    _etat["joues"] = (_etat["joues"] + [track["cle"]])[-200:]
    _etat["artistes"] = (_etat["artistes"] + [track["ak"]])[-5:]
    _etat["n"] += 1
    print(f"[Radio] {track['artiste']} - {track['titre']} ({track['pour']})", flush=True)
    return True


def allumer(now=None):
    """« Phospho, lance la radio ». Renvoie {"ok", "attend"} : attend = un morceau joue, la radio part après lui."""
    now = time.monotonic() if now is None else now
    with _lock:
        if _etat["allumee"] and not _etat["derniere"]:
            return {"ok": True, "deja": True}
        _etat.update(allumee=True, derniere=False, coupee_par_match=False, prochain=None, lance=None,
                     joues=[], artistes=[], n=0, dits=0, dernier_flash=-99, suivant_parti=None)
        attend = now - _etat["vu"] <= JOUE_S
    _garder(emissions=int(_donnees().get("emissions") or 0) + 1, derniere_emission=time.strftime("%Y-%m-%d %H:%M"))
    _preparer()
    return {"ok": True, "attend": attend, "nom": config()["radio"]["nom"]}


def couper():
    """« Phospho, coupe la radio » : le morceau en cours finit, puis pause."""
    with _lock:
        if not _etat["allumee"]:
            return {"ok": False}
        _etat.update(derniere=True, prochain=None)
    return {"ok": True}


def suivant(now=None):
    """« Suivant » pendant la radio : le prochain morceau de la radio, tout de suite."""
    now = time.monotonic() if now is None else now
    with _lock:
        if not _etat["allumee"] or _etat["derniere"]:
            return False
        if not _etat["prochain"]:
            pass
        else:
            return _lancer(now)
    _preparer()
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        with _lock:
            if _etat["prochain"]:
                return _lancer(now)
        time.sleep(0.1)
    return False


def voix_coupee():
    """Hedi a fait taire Phospho d'un clic (phospho_voice.couper) : le son de YouTube remonte sans attendre."""
    with _lock:
        if _etat["remonte_a"] is not None:
            _etat["remonte_a"] = 0.0


def allumee():
    with _lock:
        return _etat["allumee"] and not _etat["derniere"]


def position(data, now=None):
    """Chaque position envoyée par l'extension (control_server) : vidéo, position, durée."""
    now = time.monotonic() if now is None else now
    vid = str((data or {}).get("videoId") or "")
    try:
        pos = float((data or {}).get("position") or 0)
        duree = float((data or {}).get("duration") or 0)
    except (TypeError, ValueError):
        return
    parler, fin = None, False
    with _lock:
        _etat["vu"] = now
        _etat["courant"] = {"vid": vid, "duree": duree, "pos": pos}
        lance = _etat["lance"]
        if lance and vid == lance["vid"] and pos < 30:
            _etat["lance"] = None
            if lance.get("texte") and _etat["allumee"]:
                parler = lance
        elif lance and now - lance["depuis"] > DEPART_S:
            _etat["lance"] = None
        if not _etat["allumee"] or duree <= 0:
            pass
        elif _etat["derniere"]:
            if pos >= duree - PAUSE_AVANT and _etat["suivant_parti"] != vid:
                _etat["suivant_parti"] = vid
                _etat["ordre"].append("pause")
                _etat.update(allumee=False, derniere=False)
                fin = not _etat["coupee_par_match"]          # en match : pas de phrase de fin
        elif pos >= duree - FIN_AVANT and _etat["suivant_parti"] != vid:
            if _etat["prochain"]:
                _etat["suivant_parti"] = vid
                _lancer(now)
    if fin:
        # La phrase de fin s'écrit dans un fil : on est dans la réponse à l'extension (3 s au plus)
        def au_revoir():
            t = ecrire({"artiste": "", "titre": "", "ecoutes": 0}, "fin")
            if t.get("texte"):
                _dire(t["texte"], t.get("humeur"))
                _log(t)
        threading.Thread(target=au_revoir, daemon=True, name="radio-fin").start()
    if parler:
        t = parler["texte"]
        if t.get("texte"):
            if not parler.get("fin"):
                with _lock:
                    _etat["dits"] += 1
                    if t.get("sorte") == "flash":
                        _etat["dernier_flash"] = _etat["n"] - 1
            va_parler = _dire(t["texte"], t.get("humeur"))
            _log({k: v for k, v in {**t, "artiste": parler.get("artiste"), "titre": parler.get("titre")}.items()
                  if v not in (None, "")})
            if va_parler and not parler.get("fin"):
                duree_voix = LATENCE + len(t["texte"].split()) / MOTS_S
                with _lock:
                    _etat["ordre"].append("baisse")
                    _etat["remonte_a"] = now + duree_voix
    with _lock:
        a_preparer = _etat["allumee"] and not _etat["derniere"] and not _etat["prochain"] and not _etat["lance"]
    if a_preparer:
        _preparer()


def ordre_youtube(evenement, now=None):
    """Ce qu'il faut ajouter à la réponse à l'extension ("position" ou "vie") : baisse, remonte, pause."""
    now = time.monotonic() if now is None else now
    with _lock:
        if _etat["remonte_a"] is not None and now >= _etat["remonte_a"]:
            _etat["remonte_a"] = None
            _etat["ordre"].append("remonte")
        out = {}
        while _etat["ordre"]:
            o = _etat["ordre"].pop(0)
            if o == "baisse":
                out["baisse"] = float(config()["radio"]["baisse"])
            elif o == "remonte":
                out["remonte"] = True
            elif o == "pause":
                out["pause"] = True
        return out


def tick(now=None):
    """Toutes les 2 s : compétitive (coupée puis reprise), son à remonter même sans position."""
    now = time.monotonic() if now is None else now
    compet = _competitive()
    nom = config()["radio"]["nom"]
    dire = None
    with _lock:
        if compet and _etat["allumee"] and not _etat["derniere"]:
            _etat.update(derniere=True, prochain=None, coupee_par_match=True)
            dire = "coupee_par_match"
        elif not compet and _etat["coupee_par_match"] and not _etat["allumee"]:
            _etat["coupee_par_match"] = False
            if config()["radio"]["reprise_apres_match"]:
                dire = "reprise"
    if dire:
        _dire(phrase(dire, {"nom": nom}), "calme")
        if dire == "reprise":
            allumer(now)
    # Rien ne joue : au début de l'émission, ou quand le morceau d'avant est fini, on lance le suivant.
    # Une vidéo mise en pause au milieu ne compte pas : la radio attend.
    with _lock:
        c = _etat["courant"] or {}
        fini = bool(c.get("duree")) and c.get("pos", 0) >= c["duree"] - 3
        if (_etat["allumee"] and not _etat["derniere"] and _etat["prochain"] and not _etat["lance"]
                and now - _etat["vu"] > JOUE_S and (_etat["n"] == 0 or fini or not c)):
            _lancer(now)


def statut():
    with _lock:
        p = _etat["prochain"] or {}
        return {"allumee": _etat["allumee"], "derniere": _etat["derniere"], "n": _etat["n"], "dits": _etat["dits"],
                "nom": config()["radio"]["nom"], "coupee_par_match": _etat["coupee_par_match"],
                "prochain": {"artiste": p.get("artiste"), "titre": p.get("titre"), "pour": p.get("pour"),
                             "texte": (p.get("texte") or {}).get("texte")} if p else None}


def _boucle():
    while not _stop.wait(TICK):
        try:
            tick()
        except Exception as exc:
            print(f"[Radio] {type(exc).__name__}: {exc}", flush=True)


def demarrer():
    """Lancé par control_server.start()."""
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_boucle, daemon=True, name="radio")
    _thread.start()


def _essai(nombre=5):
    """La programmation et les textes des prochains morceaux, sans rien lancer ni rien dire."""
    t = time.time()
    cat = catalogue(_rows(), t)
    mois = _artiste_du_mois()
    joues, artistes, flash = [], [], -99
    print(f"{config()['radio']['nom']} · {len(cat)} morceaux connus")
    for n in range(nombre):
        track = choisir(cat, joues=joues, artistes=artistes, now=t, artiste_du_mois=mois)
        if not track:
            print("plus rien à passer")
            break
        joues.append(track["cle"])
        artistes.append(track["ak"])
        sorte = sorte_pour(track, n, flash)
        if sorte == "flash":
            flash = n
        debut = time.monotonic()
        texte = ecrire(track, sorte, now=t)
        print(f"\n{n + 1}. {track['artiste']} - {track['titre']} ({track['pour']}, intro {intro(track['cle']):.0f} s)")
        print(f"   {sorte}, {texte['par']} en {time.monotonic() - debut:.1f} s"
              + (f" (refusée avant : {texte['refus']})" if texte.get("refus") else "") + f" : {texte['texte']}")


if __name__ == "__main__":
    import sys
    _essai(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 5)
