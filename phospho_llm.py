"""
Phospho écrit ses propres phrases avec un petit modèle local (Ollama), à partir de tes vraies données.

Rien ne sort du PC : Ollama tourne sur la carte graphique (API http://127.0.0.1:11434).
Jamais pendant une partie de Valorant (la carte graphique sert au jeu), et rien de bloquant :
les phrases sont écrites par un fil en arrière-plan, puis Phospho les dit dans sa bulle.

Moments :
  - après un match de Valorant (aussi sur le boîtier, label « Phospho ») ;
  - au premier lancement de la journée ;
  - quand un morceau très écouté démarre (au plus une fois par semaine et par morceau).
Et pour la voix : une question qui ne correspond à aucune commande connue (reply).

Garde-fous (valid) : 90 caractères au plus, pas d'emoji, pas d'insulte, chaque nombre et chaque nom
propre doit venir des faits donnés, pas deux fois la même phrase en 30 jours. Sinon : rejetée.
Pas de phrase creuse : une phrase doit reprendre au moins un fait précis (pas seulement le jour),
et les formules toutes faites (« on commence bien », « bonne journée »...) passent en dernier.

Essai sans rien dire ni retenir : python3 phospho_llm.py --essai [journee|morceau|match]
Sans Ollama, ou s'il ne répond pas : rien ne change, Phospho garde ses phrases habituelles.

Réglages : phospho_llm.json (hors git) ; phrases déjà dites : phospho_lines.json (hors git).
Journal : phospho_llm_log.jsonl (hors git), une ligne par écriture : moment, faits, les 6 propositions avec
la raison de chaque rejet et la note de relecture, et la phrase dite. Les questions posées à la voix n'y vont pas.
"""

import json
import re
import threading
import time
import unicodedata

from phospho_text import strip_tags
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "phospho_llm.json"
LINES = ROOT / "phospho_lines.json"
LOG = ROOT / "phospho_llm_log.jsonl"          # une ligne par écriture : faits, propositions, rejets, notes (hors git)
LOG_MAX = 5 * 1024 * 1024                     # au-delà : l'ancien passe en .1
API = "http://127.0.0.1:11434"
DEFAULTS = {"enabled": True, "models": ["qwen3.5:9b", "gemma3:4b", "qwen3:4b"], "keep_alive": "10m"}
MAX_LEN = 90
REPLY_LEN = 160
REPEAT_DAYS = 30
TICK = 15                 # s entre deux coups d'œil aux moments
GAP = 120                 # s au moins entre deux générations
TRACK_PLAYS = 5           # un morceau « très écouté »
TRACK_WEEK = 7 * 86400
DAY_RETRY = 15 * 60       # après un échec, laisse passer les autres moments

ALLOWED_NAMES = {"phospho", "hedi", "hedji", "valorant", "box", "screen",
                 "mvp", "ace", "gg", "rr", "hs", "elo", "clutch", "ok"}     # mots de jeu courants
BLACKLIST = ("connard", "conne", "pute", "salope", "enculé", "encule", "fdp", "ntm", "abruti", "débile",
             "debile", "crétin", "cretin", "idiot", "merde", "nique", "bâtard", "batard", "suicide")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
MOODS = ("content", "taquin", "encourage", "fatigue")
CONTEXT_KEYS = {"jour", "moment", "mode"}          # le décor : ne suffit pas à rendre une phrase concrète
GENERIC = re.compile(r"\b(on commence bien|bien commence|bonne journee|belle journee|bonne soiree|c'est parti|"
                     r"on est parti|nouvelle journee|quelle journee|on y va|let's go|en forme|pret pour)\b")

SYSTEM = (
    "Tu es Phospho, un petit bonhomme dont la tête est un écran. Tu vis sur le bureau et sur le boîtier "
    "du PC de Hedi, tu le tutoies. Tu es drôle et taquin, jamais méchant ni condescendant ; après une "
    "défaite, tu encourages plutôt que tu enfonces. Français familier et naturel, comme un pote qui parle, "
    f"phrases courtes, {MAX_LEN} caractères au plus, sans emoji ni hashtag. Tu utilises UNIQUEMENT les faits "
    "donnés : n'invente aucun chiffre, aucun nom, aucun événement. Pas de vulgarité, pas d'insulte, rien sur "
    "le physique ou la vie privée.\n"
    "Chaque phrase part d'UN fait précis (un chiffre, un nom de map, d'agent, d'artiste ou de titre) et y "
    "ajoute une idée : une taquinerie, une comparaison, une question ou un petit défi. Ne récite pas le fait "
    "tout seul. Interdit : les phrases creuses qui marcheraient n'importe quel jour (« on commence bien la "
    "journée », « bonne journée », « c'est parti »), les salutations seules, donner l'heure ou la date.\n"
    "Exemples de ton (les faits changent à chaque fois, ne les recopie pas) :\n"
    "- bien : « 18 kills et pas MVP ? Le serveur te doit des excuses. »\n"
    "- bien : « Encore ce son ? À ce rythme, c'est lui qui va t'écouter. »\n"
    "- mauvais (creux) : « Bonjour ! Mercredi, on commence bien la journée. »\n"
    "- mauvais (récité) : « Tu as écouté 12 morceaux hier. »\n"
    "Jamais de comparaison qui rabaisse Hedi (avec un objet, un légume, un débutant), jamais de « tu as enfin "
    "compris ». Tu taquines la situation (la boucle, l'obsession, le score), pas son niveau. Après une victoire, "
    "tu fêtes.\n"
    "Une seule idée par phrase, simple et directe, comme un SMS de pote. Pas de métaphore : si la phrase a besoin "
    "d'être expliquée, elle est ratée. Pour un artiste, répète son nom au lieu de « il » ou « elle ». N'invente "
    "aucun moment (« ce midi », « hier soir ») et ne cite pas de date en chiffres.\n"
    "Réponds uniquement en JSON."
)
REPLY_SYSTEM = (
    "Tu es Phospho, le petit bonhomme de l'écran de Hedi. Tu le tutoies, tu es drôle et bienveillant. "
    f"Réponds directement à sa question en français familier, en une ou deux phrases et {REPLY_LEN} caractères au plus. "
    "Pour une question sur ton humeur ou ce que tu fais, réponds en personnage, sans parler de ses statistiques. "
    "Utilise les faits fournis seulement s'ils répondent à la question. Recopie exactement les chiffres utilisés. "
    "Si une information te manque, dis-le simplement. Pas d'insulte, d'emoji ni de hashtag. "
    "Entoure les mots et titres anglais de <en> et </en> pour leur prononciation. Réponds uniquement en JSON."
)

SCHEMA = {"type": "object", "properties": {"phrases": {"type": "array", "items": {
    "type": "object", "properties": {"texte": {"type": "string"}, "humeur": {"type": "string", "enum": list(MOODS)}},
    "required": ["texte", "humeur"]}}}, "required": ["phrases"]}
REPLY_SCHEMA = {"type": "object", "properties": {"reponse": {"type": "string"}}, "required": ["reponse"]}
MOMENTS = {
    "match": "juste après un match de Valorant",
    "journee": "au premier lancement de la journée",
    "morceau": "au début d'un morceau que Hedi écoute très souvent",
}

_lock = threading.Lock()
_state = {"available": None, "checked": 0.0, "model": None, "last": "", "last_at": 0.0, "error": "",
          "last_gen": 0.0, "match": None, "day": None, "day_retry_at": 0.0, "track": None, "track_at": 0.0,
          "loaded": False}
_thread = None
_stop = threading.Event()


# ── Réglages et mémoire ─────────────────────────────────────────────────────

def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path, data):
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def settings():
    data = _load(CONFIG, {})
    return {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}


def configure(body):
    cur = settings()
    if "enabled" in body:
        if not isinstance(body["enabled"], bool):
            raise ValueError("enabled")
        cur["enabled"] = body["enabled"]
    if "model" in body:
        model = str(body["model"])
        if not re.fullmatch(r"[\w.:/-]{1,60}", model):
            raise ValueError("model")
        cur["models"] = [model] + [m for m in cur["models"] if m != model]
    _save(CONFIG, {k: cur[k] for k in DEFAULTS})
    with _lock:
        _state["checked"] = 0.0
    return status()


def status():
    s = settings()
    with _lock:
        return {"enabled": s["enabled"], "model": _state["model"], "models": s["models"],
                "available": _state["available"], "last": _state["last"], "last_at": _state["last_at"],
                "error": _state["error"]}


# ── Ollama ──────────────────────────────────────────────────────────────────

class Interrupted(OSError):
    """Phrase d'arrière-plan coupée parce que Hedi parle à Phospho."""


_abort = threading.Event()           # posé par interrupt() : la génération d'arrière-plan s'arrête
_local = threading.local()           # _local.background : on écrit une phrase d'arrière-plan (moments)


def interrupt():
    """Hedi parle à Phospho : la phrase écrite en arrière-plan est abandonnée, Ollama est libéré tout de suite
    (fermer la connexion arrête son calcul). Elle sera retentée plus tard (prochaine écoute, 15 min…)."""
    _abort.set()


def _http_stream(path, body, timeout):
    """Requête en flux : on lit Ollama ligne par ligne et on coupe dès que interrupt() est appelé."""
    req = urllib.request.Request(API + path, data=json.dumps({**body, "stream": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    content, last = [], {}
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            if _abort.is_set():
                raise Interrupted("question de Hedi")
            if not line.strip():
                continue
            last = json.loads(line)
            content.append(((last.get("message") or {}).get("content")) or "")
    if _abort.is_set():
        raise Interrupted("question de Hedi")
    return {**last, "message": {"role": "assistant", "content": "".join(content)}}


def _http(path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def available():
    """Ollama répond et un des modèles réglés est installé. Mis en cache 60 s."""
    now = time.monotonic()
    with _lock:
        if _state["available"] is not None and now - _state["checked"] < 60:
            return _state["available"]
    model = None
    try:
        names = {m.get("name") for m in _http("/api/tags", timeout=3).get("models", [])}
        model = next((m for m in settings()["models"] if m in names), None)
        err = "" if model else "aucun modèle réglé n'est installé (ollama list)"
    except (OSError, ValueError) as e:
        err = f"Ollama ne répond pas ({type(e).__name__})"
    with _lock:
        _state.update(available=model is not None, checked=now, model=model, error=err)
    return model is not None


def _chat(messages, schema, max_tokens=400, temperature=0.7, think=False):
    """Contenu texte de la réponse. Sans réflexion par défaut (rapide) ; avec think=True le modèle réfléchit
    avant de répondre (plus lent, plus juste). Repli sans le champ think pour un modèle qui ne le gère pas."""
    s = settings()
    with _lock:
        model = _state["model"]
    body = {"model": model, "messages": messages, "stream": False, "format": schema, "think": think,
            "keep_alive": s["keep_alive"], "options": {"temperature": temperature, "num_predict": max_tokens}}
    timeout = 180 if think else 60
    send = _http_stream if getattr(_local, "background", False) else _http
    try:
        out = send("/api/chat", body, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        e.close()
        body.pop("think")
        out = send("/api/chat", body, timeout=timeout)
    with _lock:
        _state["loaded"] = True
    return ((out or {}).get("message") or {}).get("content") or ""


def _unload():
    """Sort le modèle de la carte graphique (partie qui démarre, phrases coupées). Vrai si c'est fait.
    S'il n'est pas chargé, rien. Si Ollama ne répond pas, on réessaiera au prochain coup d'œil (15 s)."""
    with _lock:
        model, loaded = _state["model"], _state["loaded"]
    if not loaded or not model:
        return False
    try:
        _http("/api/generate", {"model": model, "keep_alive": 0}, timeout=10)
    except (OSError, ValueError):
        return False
    with _lock:
        _state["loaded"] = False
    return True


def _parse(content, key):
    """Le JSON demandé, même entouré de texte ou de ```json (certains modèles ignorent le format sans réflexion)."""
    content = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S).strip()
    for candidate in (content, content[content.find("{"):content.rfind("}") + 1]):
        try:
            data = json.loads(candidate)
            if isinstance(data, dict) and key in data:
                return data[key]
        except ValueError:
            continue
    return None


# ── Garde-fous ──────────────────────────────────────────────────────────────

def _fold(text):
    return unicodedata.normalize("NFKD", str(text).lower()).encode("ascii", "ignore").decode()


def _facts_text(facts):
    return " ".join(f"{k} {v}" for k, v in facts.items())


WORDS = {w: str(i) for i, w in enumerate("zero un deux trois quatre cinq six sept huit neuf dix onze douze treize "
                                         "quatorze quinze seize dix-sept dix-huit dix-neuf vingt".split())}
WORDS.update(trente="30", quarante="40", cinquante="50", soixante="60", cent="100", mille="1000")
del WORDS["un"], WORDS["zero"], WORDS["neuf"]                     # « un » est surtout un article
WORDS.update({w: str(i) for i, w in enumerate("deuxieme troisieme quatrieme cinquieme sixieme septieme "
                                              "huitieme neuvieme dixieme".split(), 2)})


def _numbers(text):
    """Les nombres d'un texte, en chiffres ou en lettres (« sept » compte comme 7)."""
    found = {n.replace(",", ".").lstrip("0") or "0" for n in re.findall(r"\d+(?:[.,]\d+)?", str(text))}
    for w in re.findall(r"[a-z]+(?:-[a-z]+)*", _fold(text)):
        if w in WORDS:
            found.add(WORDS[w])
        else:                                       # « dix-deux » : chaque morceau compte
            found |= {WORDS[x] for x in w.split("-") if x in WORDS}
    return found


def _clean_line(text):
    text = " ".join(text.strip().strip("\"«»“”").split())
    text = re.sub(r"([?!])\.+$", r"\1", text)                     # « pause ?. » → « pause ? »
    return text


def check(text, facts, extra="", max_len=MAX_LEN, used=None, concrete=False):
    """(phrase nettoyée, "") si elle passe tous les garde-fous, sinon (phrase, raison du rejet)."""
    if not isinstance(text, str):
        return "", "pas du texte"
    text = _clean_line(strip_tags(text))
    if not 6 <= len(text) <= max_len:
        return text, "longueur"
    if EMOJI.search(text) or "#" in text:
        return text, "emoji ou hashtag"
    low = _fold(text)
    if any(re.search(r"\b" + re.escape(_fold(w)) + r"\b", low) for w in BLACKLIST):
        return text, "mot interdit"
    source = _facts_text(facts) + " " + extra
    if not _numbers(text) <= _numbers(source):
        return text, "chiffre inventé"
    known = _fold(source)
    for m in re.finditer(r"[A-ZÀ-ÖØ-Þ][\w'’\-]+", text):
        before = text[:m.start()].rstrip(" «\"“(")
        if not before or before[-1] in ".!?…:":
            continue                                                # début de phrase
        word = _fold(m.group()).strip("'’-")
        if word not in ALLOWED_NAMES and word.split("'")[0].split("’")[0] not in known:
            return text, f"nom inventé ({m.group()})"
    if concrete and not _anchors(text, facts):
        return text, "creuse (aucun fait précis)"
    if used is not None and _fold(text) in used:
        return text, "déjà dite"
    return text, ""


def valid(text, facts, extra="", max_len=MAX_LEN, used=None, concrete=False):
    """La phrase nettoyée si elle passe tous les garde-fous, sinon None."""
    text, why = check(text, facts, extra, max_len, used, concrete)
    return None if why else text


def _anchors(text, facts):
    """Nombre de faits précis repris dans la phrase (chiffres et noms ; le jour et le moment ne comptent pas)."""
    low, nums, n = _fold(text), _numbers(text), 0
    for k, v in facts.items():
        if k in CONTEXT_KEYS or v in (None, "", []):
            continue
        v = str(v)
        if _numbers(v) & nums:
            n += 1
            continue
        words = [w for w in re.findall(r"[a-z0-9']{3,}", _fold(v)) if w not in ("les", "des", "une", "sur")]
        if words and any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in words):
            n += 1
    return n


def score(text, facts):
    """Plus c'est haut, mieux c'est : faits repris, pas de formule creuse, pas trop long."""
    s = 2 * min(_anchors(text, facts), 2)
    if GENERIC.search(_fold(text)):
        s -= 3
    if "?" in text:
        s += 0.5                                                    # une question donne envie de répondre
    return s - len(text) / 200


def _used():
    data = _load(LINES, {})
    limit = time.time() - REPEAT_DAYS * 86400
    return {k: v for k, v in (data.get("used") or {}).items() if v >= limit}


def _remember(text):
    data = _load(LINES, {})
    used = _used()
    used[_fold(text)] = time.time()
    data["used"] = used
    _save(LINES, data)


# ── Écrire ──────────────────────────────────────────────────────────────────

def write(moment, facts):
    """Renvoie les phrases validées, sans les afficher."""
    out, entry = _draft(moment, facts)
    if entry is not None:
        _log(entry)
    return out


def _draft(moment, facts):
    if not settings()["enabled"] or _in_game() or not available():
        return [], None
    raw = _ask(moment, facts)
    if raw is None:
        return [], None
    used, out, proposals = _used(), [], []
    for item in raw:
        text = item.get("texte") if isinstance(item, dict) else item
        mood = item.get("humeur") if isinstance(item, dict) else ""
        clean, why = check(text, facts, used=used, concrete=True)
        if not why and _fold(clean) in {_fold(o["texte"]) for o in out}:
            why = "en double"
        proposals.append({"texte": clean, "rejet": why} if why else {"texte": clean})
        if not why:
            out.append({"texte": clean, "humeur": mood if mood in MOODS else "content"})
    if _in_game():
        return [], None
    notes = judge([o["texte"] for o in out], facts) if out else None
    if _in_game() or _abort.is_set():
        return [], None
    if notes:
        for o, n in zip(out, notes):
            o["note"] = n
        kept = {_fold(o["texte"]): o["note"] for o in out}
        for prop in proposals:
            if "rejet" not in prop:
                prop["note"] = kept.get(_fold(prop["texte"]))
                if prop["note"] is not None and prop["note"] < JUDGE_MIN:
                    prop["rejet"] = f"relecture {prop['note']}/10"
        out = [o for o in out if o["note"] >= JUDGE_MIN]
    out.sort(key=lambda o: (o.get("note", 0), score(o["texte"], facts)), reverse=True)   # la meilleure en premier
    with _lock:
        model = _state["model"]
    return out, {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "moment": moment, "modele": model, "faits": facts,
                 "propositions": proposals, "retenue": out[0]["texte"] if out else None, "dite": None}


def _log(entry):
    """Ajoute une ligne au journal (jamais bloquant : une erreur d'écriture est ignorée)."""
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            LOG.replace(LOG.with_name(LOG.name + ".1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass


JUDGE_MIN = 7
JUDGE = (
    "Tu relis des phrases écrites pour Phospho, un petit bonhomme taquin qui parle à Hedi. Note chacune de 0 à 10. "
    "Pour chaque phrase, demande-toi : un pote dirait-il vraiment ça à voix haute ? Est-ce que chaque affirmation "
    "est vraie d'après les faits (attention : la première écoute est la date où Hedi a découvert le morceau, pas "
    "sa date de sortie) ? "
    "0 à 3 : n'a pas de sens, métaphore bizarre, phrase bancale, contredit les faits, ou rabaisse Hedi. "
    "4 à 6 : correcte mais plate. 7 à 10 : se comprend du premier coup, vraie selon les faits, drôle ou touchante, "
    "qu'un pote dirait vraiment. Sois sévère. Réponds uniquement en JSON."
)
JUDGE_SCHEMA = {"type": "object", "properties": {"notes": {"type": "array", "items": {"type": "integer"}}},
                "required": ["notes"]}


def judge(texts, facts):
    """Une note de 0 à 10 par phrase, ou None si la relecture échoue (on garde alors l'ordre par faits repris)."""
    lines = "\n".join(f"- {k} : {v}" for k, v in facts.items() if v not in (None, "", []))
    listing = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(texts))
    messages = [{"role": "system", "content": JUDGE},
                {"role": "user", "content": f"Faits :\n{lines}\n\nPhrases :\n{listing}\n\n"
                 f'Format : {{"notes": [une note par phrase, dans l\'ordre, {len(texts)} notes]}}'}]
    if _in_game():
        return None
    try:
        notes = _parse(_chat(messages, JUDGE_SCHEMA, max_tokens=2500, temperature=0, think=True), "notes")
    except (OSError, ValueError):
        return None
    if not isinstance(notes, list) or len(notes) != len(texts):
        return None
    try:
        return [max(0, min(10, int(n))) for n in notes]
    except (TypeError, ValueError):
        return None


def _ask(moment, facts):
    """Les phrases brutes du modèle (liste), ou None si la génération échoue."""
    lines = "\n".join(f"- {k} : {v}" for k, v in facts.items() if v not in (None, "", []))
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Moment : {MOMENTS.get(moment, moment)}.\nFaits :\n{lines}\n\n"
                 "Écris 6 phrases différentes que Phospho pourrait dire maintenant. Chacune reprend un fait "
                 "précis de la liste, et elles ne partent pas toutes du même fait. "
                 'Format : {"phrases": [{"texte": "...", "humeur": "content|taquin|encourage|fatigue"}]}'}]
    if _in_game():
        return None
    try:
        return _parse(_chat(messages, SCHEMA), "phrases") or []
    except Interrupted:
        return None
    except (OSError, ValueError) as e:
        with _lock:
            _state.update(error=f"génération impossible ({type(e).__name__})", checked=0.0)
        return None


def reply(question, facts):
    """Réponse courte à une question libre posée à la voix, ou None. Bloquant (quelques secondes)."""
    if not settings()["enabled"] or _in_game() or not available():
        return None
    lines = "\n".join(f"- {k} : {v}" for k, v in facts.items() if v not in (None, "", []))
    messages = [{"role": "system", "content": REPLY_SYSTEM},
                {"role": "user", "content": f"Hedi te demande à voix haute : « {question} »\n"
                 f"Faits facultatifs :\n{lines}\n\n"
                 'Format : {"reponse": "..."}'}]
    if _in_game():
        return None
    try:
        text = _parse(_chat(messages, REPLY_SCHEMA, max_tokens=200), "reponse")
    except (OSError, ValueError):
        return None
    if not isinstance(text, str):
        return None
    plain = strip_tags(text)
    clean = valid(plain, facts, extra=question, max_len=REPLY_LEN)
    if clean is None:
        return None
    return _clean_line(text) if plain != text else clean


def warm():
    """Charge le modèle en mémoire en arrière-plan, dès que Phospho entend son nom : quand la question arrive,
    Ollama n'a plus à le recharger (plusieurs secondes). Rien pendant une partie, rien si c'est coupé."""
    interrupt()                               # la question passe avant la phrase d'arrière-plan
    def run():
        try:
            if not settings()["enabled"] or _in_game() or not available():
                return
            with _lock:
                model = _state["model"]
            _http("/api/generate", {"model": model, "prompt": "", "keep_alive": settings()["keep_alive"]}, timeout=60)
            with _lock:
                _state["loaded"] = True
        except Exception:
            pass
    threading.Thread(target=run, daemon=True, name="phospho-llm-warm").start()


def _say(text, mood="content", panel=False):
    import phospho_memory
    text = strip_tags(text)
    phospho_memory.speak(text)
    if panel:
        try:
            import panel_alerts
            panel_alerts.push(text, "Phospho", "" if mood == "fatigue" else "good", 8000)
        except Exception:
            pass
    _remember(text)
    with _lock:
        _state.update(last=text, last_at=time.time())


# ── Moments ─────────────────────────────────────────────────────────────────

def _in_game():
    try:
        import valorant_source
        with valorant_source._lock:
            live = valorant_source._state["live"]
            state = live["state"]
            return state != "MENUS" and not (state is None and live.get("running") is False)
    except Exception:
        return True


def _matches():
    try:
        import valorant_source
        with valorant_source._lock:
            return list(valorant_source._state.get("matches") or [])
    except Exception:
        return []


RESULT = {"win": "victoire", "loss": "défaite", "draw": "égalité"}


def match_facts(m):
    facts = {"map": m.get("map"), "agent": m.get("agent"), "mode": m.get("mode"),
             "résultat": RESULT.get(m.get("result"), m.get("result"))}
    if m.get("rounds_won") is not None and m.get("rounds_lost") is not None:
        facts["score"] = f"{m['rounds_won']} à {m['rounds_lost']}"
    for k, label in (("kills", "kills"), ("deaths", "morts"), ("assists", "assists"), ("hs_pct", "% de headshots"),
                     ("grade", "note"), ("perf_rank", "classement dans la partie")):
        if m.get(k) is not None:
            facts[label] = m[k]
    won, lost = m.get("rounds_won"), m.get("rounds_lost")
    if won is not None and lost is not None:
        gap = abs(won - lost)
        facts["lecture du score"] = ("égalité" if gap == 0 else
                                     ("victoire écrasante" if won > lost else "défaite lourde") if gap >= 7 else
                                     ("victoire serrée" if won > lost else "défaite serrée") if gap <= 2 else
                                     "victoire nette" if won > lost else "défaite nette")
    k, d = m.get("kills"), m.get("deaths")
    if k is not None and d is not None:
        facts["bilan perso"] = ("deux fois plus de kills que de morts" if k >= 2 * max(d, 1) else
                                "plus de kills que de morts" if k > d else
                                "autant de kills que de morts" if k == d else "plus de morts que de kills")
    return facts


def _track_facts(artist, title):
    import wrapped
    a, t = _fold(artist), _fold(title)
    plays = [p for p in wrapped.load_history() if _fold(p.get("artist")) == a and _fold(p.get("title")) == t]
    if len(plays) < TRACK_PLAYS:
        return None
    first = min(p.get("t", time.time()) for p in plays)
    return {"titre": _clean_title(title), "artiste": artist, "nombre d'écoutes par Hedi": len(plays),
            "date où Hedi l'a écouté pour la première fois": _date(first),
            "jours depuis que Hedi l'a découvert": int((time.time() - first) // 86400)}


# Ce qui encombre un titre YouTube : « [music video] », « (Official Audio) », « (Live Session) »…
JUNK = re.compile(r"\s*[\(\[][^\)\]]*(clip|officiel|official|video|vidéo|visuali[sz]er|lyrics?|paroles|audio|"
                  r"\bhd\b|\bhq\b|4k|live|session|music)[^\)\]]*[\)\]]", re.I)


def _clean_title(title):
    return " ".join(JUNK.sub(" ", str(title)).split()) or str(title)


MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre")


def _date(t):
    d = time.localtime(t)
    return f"{d.tm_mday} {MONTHS[d.tm_mon - 1]}"


def _day_facts(now):
    import wrapped
    yesterday = time.strftime("%Y-%m-%d", time.localtime(now - 86400))
    plays = [p for p in wrapped.load_history() if time.strftime("%Y-%m-%d", time.localtime(p.get("t", 0))) == yesterday]
    artists = {}
    for p in plays:
        artists[p.get("artist")] = artists.get(p.get("artist"), 0) + 1
    matches = _matches()
    games = [m for m in matches if str(m.get("started_at") or "")[:10] == yesterday]
    jours = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    hour = time.localtime(now).tm_hour
    facts = {"jour": jours[time.localtime(now).tm_wday],
             "moment": "matin" if hour < 12 else "après-midi" if hour < 18 else "soir"}
    if plays:
        facts["morceaux écoutés hier"] = len(plays)
        top = max(artists, key=artists.get)
        facts["artiste le plus écouté hier"] = top
        facts["écoutes de cet artiste hier"] = artists[top]
        titles = {}
        for p in plays:
            if p.get("title"):
                titles[(p["title"], p.get("artist"))] = titles.get((p["title"], p.get("artist")), 0) + 1
        if titles:
            (title, artist), n = max(titles.items(), key=lambda kv: kv[1])
            if n >= 2:
                facts["morceau en boucle hier"] = f"{title} de {artist}" if artist else title
                facts["écoutes de ce morceau hier"] = n
    else:
        facts["musique hier"] = "aucune"
    if games:
        facts["matchs de Valorant hier"] = len(games)
        facts["victoires hier"] = sum(m.get("result") == "win" for m in games)
    elif matches:
        last = matches[0]
        facts["dernier match"] = (f"{RESULT.get(last.get('result'), last.get('result'))} sur {last.get('map')}"
                                  if last.get("map") else RESULT.get(last.get("result"), last.get("result")))
    return {k: v for k, v in facts.items() if v not in (None, "")}


def tick(now=None):
    """Un coup d'œil aux moments ; écrit et dit au plus une phrase. Renvoie la phrase dite, ou None."""
    now = now or time.time()
    # Hors partie, le modèle reste chargé 10 min (réponses en 1 à 2 s). Dès qu'une partie démarre
    # (sélection d'agent comprise), on le sort de la carte graphique : elle est pour le jeu.
    if _in_game() or not settings()["enabled"]:
        _unload()
        return None
    with _lock:
        if now - _state["last_gen"] < GAP:
            return None
    try:
        import phospho_voice
        if phospho_voice.phase != "repos":            # Hedi parle à Phospho : on ne lance rien maintenant
            return None
    except Exception:
        pass
    # 1. Après un match (le premier match vu au démarrage sert seulement de repère)
    matches = _matches()
    if matches:
        newest = matches[0]
        with _lock:
            seen, _state["match"] = _state["match"], newest.get("match_id")
        if seen is not None and newest.get("match_id") != seen:
            text = _generate("match", match_facts(newest), panel=True, now=now)
            if text is None and _abort.is_set():
                with _lock:
                    _state["match"] = seen               # coupée par une question : retentée au prochain coup d'œil
            return text
    # 2. Premier lancement de la journée (après 7 h)
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    with _lock:
        check_day = _state["day"] != day and now >= _state["day_retry_at"]
    if check_day and time.localtime(now).tm_hour >= 7:
        data = _load(LINES, {})
        if data.get("day") != day:
            with _lock:
                _state["day_retry_at"] = now + DAY_RETRY
            text = _generate("journee", _day_facts(now), now=now)
            if text is None:
                return None
            data = _load(LINES, {})     # _say() a aussi pu modifier ce fichier
            data["day"] = day
            _save(LINES, data)
            with _lock:
                _state["day"] = day
            return text
        with _lock:
            _state["day"] = day
    # 3. Morceau très écouté qui démarre
    try:
        import lyrics_source
        st = lyrics_source.get_state() or {}
    except Exception:
        st = {}
    if st.get("playing") and st.get("title") and st.get("artist"):
        key = _fold(st["artist"]) + "|" + _fold(st["title"])
        with _lock:
            changed, _state["track"] = _state["track"] != key, key
        data = _load(LINES, {})
        said = (data.get("tracks") or {}).get(key, 0)
        if changed and now - said >= TRACK_WEEK:
            facts = _track_facts(st["artist"], st["title"])
            if facts:
                text = _generate("morceau", facts, now=now)
                if text is not None:
                    data = _load(LINES, {})
                    data.setdefault("tracks", {})[key] = now
                    _save(LINES, data)
                return text
    return None


def _generate(moment, facts, panel=False, now=None):
    with _lock:
        _state["last_gen"] = now or time.time()
    _abort.clear()
    _local.background = True
    try:
        phrases, entry = _draft(moment, facts)
    finally:
        _local.background = False
    try:
        if not phrases or _in_game() or _abort.is_set():
            return None
        best = phrases[0]
        _say(best["texte"], best["humeur"], panel=panel)
        entry["dite"] = best["texte"]
        return best["texte"]
    finally:
        if entry is not None:
            _log(entry)


def _history_matches():
    """Les matchs de valorant_history.json, du plus récent au plus ancien, au format de valorant_source."""
    rows = (_load(ROOT / "valorant_history.json", {}) or {}).get("rows") or {}
    out = []
    for r in sorted(rows.values(), key=lambda r: str(r.get("at") or ""), reverse=True):
        rw, rl = r.get("rw"), r.get("rl")
        shots = sum(r.get(k) or 0 for k in ("head", "body", "leg"))
        out.append({"match_id": r.get("id"), "map": r.get("map"), "agent": r.get("agent"),
                    "mode": {"competitive": "Compétition"}.get(r.get("mode"), r.get("mode")),
                    "result": None if None in (rw, rl) else "win" if rw > rl else "loss" if rw < rl else "draw",
                    "rounds_won": rw, "rounds_lost": rl, "kills": r.get("k"), "deaths": r.get("d"),
                    "assists": r.get("a"), "hs_pct": round(100 * r["head"] / shots) if shots and r.get("head") else None})
    return out


def _essai(moment):
    """Montre ce que le modèle propose pour un moment, avec les phrases gardées et les raisons des rejets.
    Ne dit rien et ne retient rien."""
    now = time.time()
    if moment == "match":
        matches = _matches() or _history_matches()
        if not matches:
            print("Aucun match trouvé.")
            return
        facts = match_facts(matches[0])
    elif moment == "morceau":
        import wrapped
        plays = wrapped.load_history()
        counts = {}
        for p in plays:
            if p.get("title") and p.get("artist"):
                counts[(p["artist"], p["title"])] = counts.get((p["artist"], p["title"]), 0) + 1
        if not counts:
            print("Aucune écoute trouvée.")
            return
        artist, title = max(counts, key=counts.get)
        facts = _track_facts(artist, title) or {"titre": title, "artiste": artist}
    else:
        facts = _day_facts(now)
    if not available():
        print("Ollama indisponible :", status()["error"])
        return
    print("Modèle :", status()["model"])
    print("Faits :")
    for k, v in facts.items():
        print(f"  - {k} : {v}")
    raw = _ask(moment, facts) or []
    used = _used()
    kept = []
    print("Phrases proposées :")
    for item in raw:
        text = item.get("texte") if isinstance(item, dict) else item
        clean, why = check(text, facts, used=used, concrete=True)
        if why:
            print(f"  rejetée ({why}) : {clean}")
        else:
            kept.append(clean)
    notes = judge(kept, facts) if kept else None
    rows = [(n, t) for n, t in zip(notes, kept)] if notes else [(None, t) for t in kept]
    for n, text in sorted(rows, key=lambda r: (r[0] or 0, score(r[1], facts)), reverse=True):
        if n is None:
            print(f"  gardée (relecture impossible) : {text}")
        elif n >= JUDGE_MIN:
            print(f"  gardée ({n}/10 à la relecture) : {text}")
        else:
            print(f"  écartée ({n}/10 à la relecture) : {text}")


def _loop():
    while not _stop.wait(TICK):
        try:
            tick()
        except Exception as e:
            with _lock:
                _state["error"] = f"{type(e).__name__}: {e}"[:160]


def start():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="phospho-llm")
    _thread.start()


def stop():
    _stop.set()


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2 and sys.argv[1] == "--essai":
        _essai(sys.argv[2] if len(sys.argv) > 2 else "journee")
    else:
        print("Usage : python3 phospho_llm.py --essai [journee|morceau|match]")
