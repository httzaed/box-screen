"""La voix de Skip (17 décembre, choisi par Hedi) : il répond avec des bouts de voix pris dans tes morceaux.

Skip ne parle pas : il passe une phrase chantée de ta bibliothèque (la voix seule, 1 à 5 s), puis Phospho traduit.
« Phospho ? Skip, j'ai encore perdu », « Phospho, Skip en pense quoi ? », « Phospho, demande à Skip si... ».
Parfois il réagit tout seul après un match (`reagir`, appelé par phospho_match.py).

1. Le vocabulaire : les lignes des morceaux calés mot à mot (karaoke_align.py, lyrics_cache.db). L'atelier IA
   (align_worker.py puis skip_coupe.py) télécharge la version calée, garde la voix (demucs) et coupe chaque phrase
   dans skip_voix/<vidéo>/<ligne>.ogg. PC au repos depuis 15 min, jamais en partie ; ou tout de suite avec
   `python3 skip_voix.py --maintenant` (launcher ouvert). Un morceau calé plus tard s'ajoute tout seul.
2. Le tri, une fois tout coupé (le cerveau local et demucs ne tiennent pas ensemble sur la carte) : le local note chaque phrase de 0 à 10 (sert-elle de réponse, sortie de son morceau ?).
3. La réponse : le cerveau local choisit parmi des phrases bien notées (`PROPOSEES`, jamais les `RECENTES`
   dernières) et écrit la traduction de Phospho. Local pas prêt : une phrase au hasard, traduction toute faite
   (skip_voix.toml). Jamais Claude, zéro token.
4. La page joue le son (SSE « skip_dit », ui/chambre/skip_voix.js, Web Audio), la musique baisse
   (phospho_voice.occupe), puis Phospho traduit, bulle « Skip » et voix. Un clic sur Phospho coupe aussi Skip.

Données (hors git) : skip_voix/ (sons, index.json). Ce que tu lui dis n'est pas gardé.
Essai : python3 skip_voix.py (où en est le vocabulaire). Test : python3 -m unittest test_skip_voix
"""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import sqlite3
import threading
import time
import tomllib
import unicodedata
import uuid

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "skip_voix"
INDEX = DIR / "index.json"
PHRASES = ROOT / "skip_voix.toml"
PAROLES = ROOT / "lyrics_cache.db"

VERSION = 1             # monte si la coupe change : tout est refait
DUREE = (0.7, 4.8)      # s : longueur d'une phrase
LETTRES = 70            # au plus
SCORE = 0.85            # qualité du calage du morceau (karaoke_align.validate)
PAR_MORCEAU = 60        # phrases au plus par morceau
RETRY = 7 * 86400       # un échec attend une semaine
BAIL = 30.0             # s : le travail est rendu si l'atelier ne donne plus de nouvelles
REPOS_S = 900           # s sans clavier ni souris (comme l'analyse, choix de Hedi)
DUREE_MAX = 360         # s : un morceau qui traîne plus longtemps est lâché, et retenté une heure après
POLITESSE = 120         # s sans couper après que Phospho s'est servi du cerveau local
CACHE_S = 600.0         # s : la liste des morceaux est relue au plus toutes les 10 min

LOT = 15                # phrases notées d'un coup par le cerveau local
TRI_REPOS = 300         # s de repos avant de trier
NOTE_MIN = 6
PROPOSEES = 160         # phrases montrées au cerveau local pour choisir (tient dans son contexte de 8192)
RECENTES = 40           # pas deux fois la même avant 40 réponses
TRADUCTION = 130        # lettres au plus
REACTION = 0.5          # après un match, il réagit une fois sur deux
REACTION_ECART = 20 * 60

# Jamais dans sa bouche : insultes racistes, homophobes, suicide, viol. Les gros mots, oui.
INTERDIT = re.compile(r"\b(?:n[i1]gg\w*|n[eè]gr\w*|f[a4]gg?\w*|p[eé]d[eé]s?|tapette\w*|tarlouze\w*|youpin\w*|bougnoul\w*|"
                      r"suicid\w*|kill(?:ing)? my ?self|me tuer|viol\w*|rape\w*)\b", re.I)
VID = re.compile(r"[A-Za-z0-9_-]{11}")
NUM = re.compile(r"([A-Za-z0-9_-]{11})-([0-9]{1,4})")

_lock = threading.RLock()
_active = None
_liste = {"at": None, "morceaux": []}
_status = {"etat": "en attente"}
_presse = {"oui": False}                  # --maintenant : sans attendre que le PC soit au repos
# La carte graphique (24 Go) : le cerveau local (16 Go) et la séparation des voix n'y tiennent pas ensemble. Le
# 17 décembre, les deux à la fois : 23,2 Go pris, un morceau bloqué plus de 8 minutes. Donc chacun son tour.
_carte = {"libre": False, "fil": None, "attendre": 0.0}
_parle = {"n": 0, "jusqua": 0.0}
_reagi = {"t": float("-inf")}
_toml = {"mtime": None, "data": {}}
_relais = {"envoyer": None, "pages": lambda: True}
_started = False


# ── L'index ─────────────────────────────────────────────────────────────────

def lire_index():
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    for cle in ("morceaux", "echecs", "notes"):
        data.setdefault(cle, {})
    data.setdefault("recentes", [])
    return data


def ecrire_index(data):
    DIR.mkdir(exist_ok=True)
    tmp = INDEX.with_name("index.json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, INDEX)


# ── Le vocabulaire possible : les lignes calées mot à mot ───────────────────

def garder(texte, duree, mots):
    """Cette ligne peut-elle servir de réponse ? Un premier tri, sans IA."""
    nu = re.sub(r"\([^)]*\)", " ", texte)
    lettres = re.findall(r"[^\W\d_]{2,}", nu)
    return (DUREE[0] <= duree <= DUREE[1] and mots >= 2 and len(texte) <= LETTRES and len(lettres) >= 2
            and len({m.lower() for m in lettres}) >= 2 and not INTERDIT.search(texte))


def phrases_du_morceau(d):
    """{"source", "duration", "sig", "phrases": [{"i", "texte", "t0", "t1"}]} pour une entrée du cache, ou None.
    Les heures rangées sont celles des paroles : paroles = a x audio + b, donc audio = (paroles - b) / a."""
    from karaoke import strip_tags
    cale = d.get("karaoke_aligned") or {}
    recalage, source = cale.get("recalage"), str(cale.get("source") or "")
    if not recalage or not recalage.get("a") or not VID.fullmatch(source) or (cale.get("score") or 0) < SCORE:
        return None
    a, b, lignes = recalage["a"], recalage["b"], d.get("synced") or []
    out, vus = [], set()
    for i, mots in sorted(((int(k), v) for k, v in (cale.get("lines") or {}).items()), key=lambda x: x[0]):
        if i >= len(lignes) or not mots:
            continue
        texte = " ".join(strip_tags(lignes[i][1] or "").split())
        t0, t1 = (mots[0][2] - b) / a, (mots[-1][3] - b) / a
        if t0 < 0 or texte.lower() in vus or not garder(texte, t1 - t0, len(mots)):
            continue
        vus.add(texte.lower())
        out.append({"i": i, "texte": texte, "t0": round(t0, 3), "t1": round(t1, 3)})
    if not out:
        return None
    if len(out) > PAR_MORCEAU:                             # réparties sur tout le morceau
        out = [out[int(k * len(out) / PAR_MORCEAU)] for k in range(PAR_MORCEAU)]
    sig = hashlib.sha1(json.dumps([VERSION, out], ensure_ascii=False).encode()).hexdigest()[:12]
    return {"source": source, "duration": cale.get("duration"), "sig": sig, "phrases": out}


def morceaux():
    db = sqlite3.connect(PAROLES.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        rows = db.execute("SELECT key, data FROM songs").fetchall()
    finally:
        db.close()
    out = {}
    for cle, data in rows:
        try:
            d = json.loads(data)
            m = phrases_du_morceau(d)
        except (ValueError, TypeError, KeyError, IndexError):
            continue
        if m and m["duration"] and m["source"] not in out:
            artiste, _, reste = cle.partition("|")
            out[m["source"]] = {**m, "artist": d.get("artist") or artiste, "title": d.get("title") or reste}
    return list(out.values())


def _voulus():
    now = time.monotonic()
    if _liste["at"] is None or now - _liste["at"] > CACHE_S:
        _liste.update(morceaux=morceaux(), at=now)
    return _liste["morceaux"]


def a_faire(voulus, index, now=None):
    now = time.time() if now is None else now
    out = []
    for m in voulus:
        fait, echec = index["morceaux"].get(m["source"]), index["echecs"].get(m["source"])
        if fait and fait.get("sig") == m["sig"]:
            continue
        if echec and echec.get("sig") == m["sig"] and now - float(echec.get("at") or 0) < RETRY:
            continue
        out.append(m)
    return out


# ── Le travail de l'atelier IA (même principe que analyse_son.py) ───────────

def _en_partie():
    import karaoke_align
    return karaoke_align.in_game()


def _repos():
    from windows_input import user_idle
    return user_idle()


def _faire_de_la_place():
    """Sort le cerveau local de la carte, dans un fil (l'atelier n'attend pas). Vrai quand la place est faite."""
    if _carte["libre"]:
        return True
    if _carte["fil"] is None or not _carte["fil"].is_alive():
        def sortir():
            try:
                import phospho_llm
                phospho_llm.liberer_local()
            except Exception as exc:
                print(f"[Skip] {type(exc).__name__}: {exc}", flush=True)
            _carte["libre"] = True
        _carte["fil"] = threading.Thread(target=sortir, name="skip-place", daemon=True)
        _carte["fil"].start()
    return False


def _local_charge():
    """Le cerveau local est sur la carte, ou Hedi parle à Phospho et il va s'y charger. Ne pas attendre qu'il soit
    chargé : le 17 décembre, coincé par demucs, il a mis 87 s à répondre."""
    import phospho_llm
    import phospho_voice
    return bool(phospho_llm._state["local_loaded"] or phospho_voice.ticket)


def job():
    """Le prochain morceau à couper, ou None. Appelé par align_worker toutes les 2 s environ."""
    global _active
    with _lock:
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return None
        if _active and time.monotonic() < _active["until"]:
            return None
        _active = None
        restants = a_faire(_voulus(), lire_index())
        _status["a_faire"] = len(restants)
        if not restants:
            _status.update(etat="tout est prêt")
            return None
        repos = _repos()
        if not _presse["oui"] and repos is not None and repos < REPOS_S:
            _status.update(etat="en pause (PC utilisé)")
            return None
        if time.monotonic() < _carte["attendre"]:
            return None
        if not _faire_de_la_place():
            return None
        _carte["libre"] = False                            # à refaire avant le morceau suivant
        m = restants[0]
        _active = {**m, "id": uuid.uuid4().hex, "until": time.monotonic() + BAIL, "debut": time.monotonic()}
        _status.update(etat="coupe les phrases")
        return {"id": _active["id"], "kind": "skip", "artist": m["artist"], "title": m["title"],
                "duration": m["duration"], "video_id": m["source"], "sortie": str(DIR / m["source"]),
                "phrases": [{k: p[k] for k in ("i", "t0", "t1")} for p in m["phrases"]]}


def heartbeat(token):
    global _active
    with _lock:
        if not _active or _active["id"] != token:
            return False
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return False
        now = time.monotonic()
        if _local_charge():                                # tu parles à Phospho : il passe avant, on reprendra
            _active = None
            _carte["attendre"] = now + POLITESSE
            _status.update(etat="en pause (Phospho réfléchit)")
            return False
        if now - _active["debut"] > DUREE_MAX:
            m, _active = _active, None
            index = lire_index()
            index["echecs"][m["source"]] = {"at": time.time() - RETRY + 3600, "sig": m["sig"], "raison": "Trop long"}
            ecrire_index(index)
            print(f"[Skip] Trop long, retenté dans une heure : {m['artist']} - {m['title']}", flush=True)
            return False
        _active["until"] = now + BAIL
        return True


def finish(body):
    """Résultat de l'atelier : {"id", "phrases": {"<ligne>": durée}} ou {"id", "error"}."""
    global _active
    with _lock:
        if not _active or _active["id"] != body.get("id"):
            return False
        m, _active = _active, None
        index, nom = lire_index(), f"{m['artist']} - {m['title']}"
        try:
            if body.get("error"):
                raise ValueError(str(body["error"])[:240])
            durees = body.get("phrases") or {}
            faites = {str(p["i"]): {"texte": p["texte"], "duree": round(float(durees[str(p["i"])]), 2)}
                      for p in m["phrases"] if str(p["i"]) in durees
                      and (DIR / m["source"] / f"{p['i']}.ogg").is_file()}
            if not faites:
                raise ValueError("Aucune phrase audible")
            index["morceaux"][m["source"]] = {"sig": m["sig"], "artist": m["artist"], "title": m["title"],
                                              "date": time.time(), "phrases": faites}
            for p in [k for k in index["notes"] if k.startswith(m["source"] + "-")]:
                del index["notes"][p]
            index["echecs"].pop(m["source"], None)
            reste = max(0, (_status.get("a_faire") or 1) - 1)
            print(f"[SKIP ATELIER] {nom} : {len(faites)} phrases · "
                  + (f"encore {reste} morceaux" if reste > 1 else "encore 1 morceau" if reste else "tout est coupé"), flush=True)
        except (ValueError, TypeError) as exc:
            index["echecs"][m["source"]] = {"at": time.time(), "sig": m["sig"], "raison": str(exc)[:240]}
            print(f"[Skip] Échec {nom} : {exc}", flush=True)
        ecrire_index(index)
        return True


# ── Le cerveau local : noter, choisir ───────────────────────────────────────

def _ecrire(system, user, schema, **plus):
    import phospho_llm
    return phospho_llm.ecrire_local(system, user, schema, **plus)


TRI_SYSTEM = (
    "Skip est un robot qui ne parle qu'avec des phrases prises dans des chansons, en français, en anglais ou dans une "
    "autre langue. Tu notes de 0 à 10 chaque phrase : peut-elle servir de réponse dans une conversation, sortie de "
    "sa chanson ? 8 à 10 : courte, claire, avec du caractère, drôle ou vexante. 5 : compréhensible mais banale. "
    "0 à 3 : onomatopée, liste de noms, marque ou référence seule, morceau de phrase qui ne veut rien dire seul. "
    "Les gros mots ne baissent pas la note. Réponds en JSON, une note par phrase, dans l'ordre.")


def noter(textes, ecrire=None):
    """Une note par phrase, ou None si le cerveau local n'est pas là."""
    n = len(textes)
    schema = {"type": "object", "required": ["notes"], "properties": {"notes": {
        "type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 10}, "minItems": n, "maxItems": n}}}
    brut = (ecrire or _ecrire)(TRI_SYSTEM, "\n".join(f"{k}. {t}" for k, t in enumerate(textes, 1)), schema,
                               temperature=0.1, max_tokens=12 * n + 40)
    if brut is None:
        return None
    try:
        notes = json.loads(brut)["notes"]
        if len(notes) == n:
            return [max(0, min(10, int(v))) for v in notes]
    except (ValueError, TypeError, KeyError):
        pass
    return [5] * n                                        # illisible : note moyenne, on ne boucle pas dessus


def vocabulaire(index):
    """{id: {"texte", "duree", "artist", "title"}} de tout ce qui est prêt. id : « vidéo-ligne »."""
    return {f"{vid}-{i}": {**p, "artist": m["artist"], "title": m["title"]}
            for vid, m in index["morceaux"].items() for i, p in m["phrases"].items()}


def _coupe_en_cours():
    """L'atelier coupe, ou il lui reste des morceaux à couper maintenant : le tri attend (une seule carte)."""
    with _lock:
        if _active and time.monotonic() < _active["until"]:
            return True
        return _presse["oui"] and _status["etat"] != "tout est prêt"


def trier_un_lot():
    """Note un lot de phrases. Renvoie le nombre de notes ajoutées, 0 s'il n'y a rien à faire, None si le local dort."""
    with _lock:
        index = lire_index()
        lot = [(k, p["texte"]) for k, p in vocabulaire(index).items() if k not in index["notes"]][:LOT]
    if not lot:
        return 0
    notes = noter([t for _, t in lot])
    if notes is None:
        return None
    with _lock:
        index = lire_index()                               # l'atelier a pu ajouter un morceau entre-temps
        index["notes"].update({k: n for (k, _), n in zip(lot, notes)})
        ecrire_index(index)
        faites, total = len(index["notes"]), len(vocabulaire(index))
    if faites // LOT % 5 == 0 or faites >= total:             # une ligne sur cinq lots suffit
        print(f"[SKIP ATELIER] Le cerveau local note ses phrases : {faites} sur {total}", flush=True)
    return len(lot)


def proposees(index, rng=random):
    """Les phrases parmi lesquelles choisir : bien notées, jamais dites récemment, mélangées."""
    voc, recentes = vocabulaire(index), set(index["recentes"])
    libres = [k for k in voc if k not in recentes] or list(voc)
    for mini in (NOTE_MIN, 4, 0):
        bons = [k for k in libres if index["notes"].get(k, NOTE_MIN) >= mini]
        if len(bons) >= 30 or mini == 0:
            break
    rng.shuffle(bons)
    return [(k, voc[k]) for k in bons[:PROPOSEES]]


CHOIX_SYSTEM = (
    "Skip est un grand robot, le copain de Phospho. Il a l'air froid mais il a un grand cœur et de l'humour. Il ne "
    "parle pas : il répond en passant une phrase prise dans une chanson que Hedi écoute. On te donne ce que Hedi vient "
    "de dire ou de vivre, et des phrases numérotées. "
    "1. Choisis le numéro (n) de la phrase qui fait la réponse la plus juste ou la plus drôle. Elle doit vraiment "
    "répondre : rassurer, se moquer gentiment, dire oui ou non, se vanter. Le sens compte, pas les mots en commun. "
    "2. Écris la traduction de Phospho, petit robot taquin et un peu jaloux, qui explique à Hedi ce que Skip a voulu "
    "dire : une phrase courte en français parlé, vingt mots au plus, qui commence souvent par « Il dit ». Il traduit "
    "à sa façon, un peu faux. Il ne recopie pas les paroles, ne cite ni titre ni artiste, n'invente aucun fait sur "
    "Hedi, aucun chiffre, et ne donne aucun conseil. Réponds en JSON.")


def choisir(situation, candidats, ecrire=None, rng=random):
    """(id, traduction ou None) : la phrase choisie par le cerveau local ; au hasard s'il ne répond pas."""
    schema = {"type": "object", "required": ["n", "traduction"], "properties": {
        "n": {"type": "integer", "minimum": 1, "maximum": len(candidats)}, "traduction": {"type": "string"}}}
    user = "\n".join(f"{k}. {p['texte']}" for k, (_, p) in enumerate(candidats, 1)) + f"\n\n{situation}"
    brut = (ecrire or _ecrire)(CHOIX_SYSTEM, user, schema, temperature=0.7, max_tokens=120)
    try:
        data = json.loads(brut)
        n = int(data["n"])
        if 1 <= n <= len(candidats):
            return candidats[n - 1][0], propre(data.get("traduction"), candidats[n - 1][1]["texte"])
    except (ValueError, TypeError, KeyError):
        pass
    return rng.choice(candidats)[0], None


def propre(texte, paroles=""):
    """La traduction de Phospho si elle est dicible, sinon None (une phrase toute faite prend sa place)."""
    import phospho_llm
    if not isinstance(texte, str):
        return None
    texte = phospho_llm._clean_line(phospho_llm.EMOJI.sub("", re.sub(r"\[[^\]]*\]|[*_#]", "", texte)))
    mots = set(_plat(texte).split())
    if (not 3 <= len(texte) <= TRADUCTION or INTERDIT.search(texte) or mots & set(phospho_llm.BLACKLIST)
            or re.search(r"\d", texte) or paroles and _plat(paroles) in _plat(texte)):
        return None
    return texte


def _config():
    try:
        mtime = PHRASES.stat().st_mtime_ns
        if mtime != _toml["mtime"]:
            _toml.update(data=tomllib.loads(PHRASES.read_text(encoding="utf-8")), mtime=mtime)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"[Skip] {PHRASES.name} illisible : {exc}", flush=True)
    return _toml["data"]


def _dite(cas, rng=random):
    return rng.choice(_config().get(cas) or ["Je traduis pas, c'est privé."])


# ── Est-ce qu'on parle à Skip ? ─────────────────────────────────────────────

def _plat(texte):
    t = unicodedata.normalize("NFKD", str(texte).lower())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c))))


NOM = r"(?:skip{1,2}(?:e?s?|y|ie|i)|skype|squip|sqip|esquip\w?)"          # « Skip » tel que Whisper l'écrit
DEVANT = r"(?:(?:phospho|he|hey|eh|et|ok|bon|alors|salut|coucou|bonjour|bonsoir|allez|psst|dis|dis moi|toi|oui|non|merci|bonne nuit) )*"
A_SKIP = (re.compile(rf"^{DEVANT}{NOM}\b"), re.compile(rf"\b{NOM}$"),
          re.compile(rf"\b(?:demande|dis|parle|raconte)(?: \w+)? a {NOM}\b"),
          re.compile(rf"\b{NOM} (?:il |elle |tu |t )?(?:en )?(?:pense|penses|dit|dis|repond|reponds)\b"))
# « skip cette chanson » : c'est la musique qu'on passe. « c'est qui Skip ? » : la question est pour Phospho
PAS_A_SKIP = (re.compile(rf"\b{NOM} (?:(?:moi|nous) )?(?:ca|cette|ce|la|le|les|l) ?(?:musique|chansons?|morceaux?|son|titre|track|pub|intro|$)"),
              # « Skip, vérifie mes téléchargements » : une commande (skip_garde.py)
              re.compile(rf"\b{NOM} .*\b(?:verifi|scan|analys|inspect|control|regard)\w* .*\btelechargements?$"),
              re.compile(rf"\b(?:qui (?:est|c est)|c est qui|c est quoi|connais|penses quoi de|trouves comment|aimes?)(?: ton copain)? {NOM}$"))


def pour_skip(texte):
    """Ce que Hedi dit à Skip (texte remis au propre), ou None si la phrase n'est pas pour lui."""
    plat = _plat(texte)
    if any(m.search(plat) for m in PAS_A_SKIP) or not any(m.search(plat) for m in A_SKIP):
        return None
    return re.sub(rf"\b{NOM}\b", "Skip", str(texte), flags=re.I).strip()


def entendu(texte):
    """Appelé par phospho_voice.answer. None : pas pour Skip. "" : Skip répond, Phospho se tait. Sinon : ce que
    Phospho répond à sa place (pas encore de voix, dashboard fermé)."""
    dit = pour_skip(texte)
    if dit is None:
        return None
    if not _relais["envoyer"] or not _relais["pages"]():
        return _dite("ferme")
    import phospho_voice
    demande = phospho_voice.ticket
    ok = repondre(f"Hedi dit à Skip : « {dit[:300]} »", lambda: phospho_voice.ticket == demande)
    return "" if ok else _dite("pas_de_voix")


def repondre(situation, encore=lambda: True):
    """Choisit une phrase et la fait dire. Faux si Skip n'a pas encore de vocabulaire.
    encore() : faux si Hedi a tout arrêté d'un clic pendant que le cerveau local choisissait."""
    with _lock:
        candidats = proposees(lire_index())
    if not candidats:
        return False
    cle, traduction = choisir(situation, candidats)
    if not encore():
        return True
    with _lock:
        index = lire_index()
        index["recentes"] = ([k for k in index["recentes"] if k != cle] + [cle])[-RECENTES:]
        ecrire_index(index)
    return dire(cle, dict(candidats)[cle], traduction or _dite("traductions"))


def dire(cle, phrase, traduction):
    import phospho_voice
    duree = float(phrase["duree"])
    with _lock:
        _parle["n"] += 1
        n = _parle["n"]
        _parle["jusqua"] = time.monotonic() + duree + 0.8
        phospho_voice.skip_parle["jusqua"] = _parle["jusqua"]      # la musique baisse
    print(f"[SKIP VOIX] Skip : « {phrase['texte']} » ({phrase['artist']}, {phrase['title']})", flush=True)
    print(f"[SKIP DIT] Phospho traduit : {traduction}", flush=True)
    _relais["envoyer"]("skip_dit", {"id": cle, "duree": duree})
    t = threading.Timer(duree + 0.7, _traduire, (n, traduction))
    t.daemon = True
    t.start()
    return True


def _traduire(n, texte):
    with _lock:
        if n != _parle["n"]:
            return                                          # coupé d'un clic, ou il a redit autre chose
        _parle["jusqua"] = 0.0
    import phospho_memory
    import phospho_voice
    phospho_memory.speak(texte, "taquin", label="Skip", seconds=8)
    phospho_voice.announce(texte)


def couper():
    """Clic sur Phospho pendant que Skip parle : il se tait, pas de traduction. Vrai s'il parlait."""
    with _lock:
        if time.monotonic() >= _parle["jusqua"]:
            return False
        _parle["n"] += 1
        _parle["jusqua"] = 0.0
    import phospho_voice
    phospho_voice.skip_parle["jusqua"] = 0.0
    if _relais["envoyer"]:
        _relais["envoyer"]("skip_tais", {})
    return True


# ── Tout seul : après un match ──────────────────────────────────────────────

def reagir(situation, rng=random):
    """Une fois sur deux, Skip ajoute son mot quand Phospho a fini de parler. Ne bloque pas."""
    now = time.monotonic()
    if now - _reagi["t"] < REACTION_ECART or rng.random() >= REACTION:
        return False
    _reagi["t"] = now
    threading.Thread(target=_reagir, args=(situation,), name="skip-reagit", daemon=True).start()
    return True


def _libre():
    """Personne ne parle, pas de partie, pas de blind test, Phospho pas caché."""
    import blindtest
    import phospho_voice as v
    with v.lock:
        if not v.settings["spoken"] or v.settings["hidden"]:
            return False
        if v.ticket or v.announcements or any(time.monotonic() < f for f in v.en_route.values()):
            return False
    return not v._in_game() and not blindtest.ecoute()


def _reagir(situation, attente=45, pas=0.5):
    time.sleep(1.5 if pas else 0)
    fin = time.monotonic() + attente
    while time.monotonic() < fin:
        if _libre():
            if _relais["envoyer"] and _relais["pages"]():
                repondre(situation)
            return
        time.sleep(pas)


# ── Pour la page et le serveur ──────────────────────────────────────────────

def chemin(cle):
    """Le son d'une phrase (« vidéo-ligne »), ou None."""
    m = NUM.fullmatch(str(cle or ""))
    f = DIR / m.group(1) / f"{m.group(2)}.ogg" if m else None
    return f if f and f.is_file() else None


def statut():
    index = lire_index()
    voc = vocabulaire(index)
    with _lock:
        return {"morceaux": len(index["morceaux"]), "phrases": len(voc), "notees": sum(k in index["notes"] for k in voc),
                "bonnes": sum(index["notes"].get(k, 0) >= NOTE_MIN for k in voc), "echecs": len(index["echecs"]),
                "a_faire": _status.get("a_faire"), "etat": _status["etat"], "presse": _presse["oui"]}


def maintenant():
    """Fabrique et trie tout de suite, sans attendre que le PC soit au repos."""
    with _lock:
        _presse["oui"] = True
        _liste["at"] = None
        _status["etat"] = "en attente"
        return {**statut(), "a_faire": len(a_faire(_voulus(), lire_index()))}


def _boucle():
    """Le tri, en fond : un lot à la fois, PC au repos (ou --maintenant), jamais en partie."""
    while True:
        time.sleep(5)
        try:
            import phospho_voice
            if _en_partie() or phospho_voice.occupe() or _coupe_en_cours():
                continue
            repos = _repos()
            if not _presse["oui"] and repos is not None and repos < TRI_REPOS:
                continue
            while (n := trier_un_lot()) and not _en_partie() and not phospho_voice.occupe() and not _coupe_en_cours():
                pass
            if n is None:
                time.sleep(60)                              # le cerveau local n'est pas prêt
            elif n == 0 and _presse["oui"] and _status["etat"] == "tout est prêt":
                _presse["oui"] = False
                s = statut()
                print(f"[SKIP ATELIER] Vocabulaire prêt : {s['phrases']} phrases, {s['bonnes']} bien notées", flush=True)
        except Exception as exc:                           # jamais d'arrêt de la boucle
            print(f"[Skip] {type(exc).__name__}: {exc}", flush=True)
            time.sleep(60)


def demarrer(envoyer, pages=None):
    """envoyer(type, données) : le SSE de control_server. pages() : un dashboard est-il ouvert ?"""
    global _started
    _relais["envoyer"] = envoyer
    if pages:
        _relais["pages"] = pages
    if not _started:
        _started = True
        threading.Thread(target=_boucle, name="skip-tri", daemon=True).start()


if __name__ == "__main__":
    import sys
    from urllib.request import Request, urlopen
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--maintenant" in sys.argv:
        try:
            with urlopen(Request("http://127.0.0.1:7420/api/skip/maintenant", data=b"{}",
                                 headers={"Content-Type": "application/json"}), timeout=20) as r:
                s = json.load(r)
        except OSError as exc:
            raise SystemExit(f"Le launcher doit être ouvert (et relancé depuis la mise à jour) : {exc}")
        print(f"C'est parti : {s['a_faire']} morceaux à couper. L'avancée : python3 skip_voix.py")
    else:
        index = lire_index()
        voc = vocabulaire(index)
        print(f"Morceaux coupés : {len(index['morceaux'])} · à faire : {len(a_faire(morceaux(), index))} · "
              f"échecs : {len(index['echecs'])}")
        print(f"Phrases : {len(voc)} · notées : {sum(k in index['notes'] for k in voc)} · "
              f"bien notées : {sum(index['notes'].get(k, 0) >= NOTE_MIN for k in voc)}")
        for e in index["echecs"].values():
            print("  raté :", e["raison"])
