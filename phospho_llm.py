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
Sans Ollama, ou s'il ne répond pas : rien ne change, Phospho garde ses phrases habituelles.

Réglages : phospho_llm.json (hors git) ; phrases déjà dites : phospho_lines.json (hors git).
"""

import json
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "phospho_llm.json"
LINES = ROOT / "phospho_lines.json"
API = "http://127.0.0.1:11434"
DEFAULTS = {"enabled": True, "models": ["qwen3.5:9b", "gemma3:4b", "qwen3:4b"], "keep_alive": "30s"}
MAX_LEN = 90
REPLY_LEN = 160
REPEAT_DAYS = 30
TICK = 15                 # s entre deux coups d'œil aux moments
GAP = 120                 # s au moins entre deux générations
TRACK_PLAYS = 5           # un morceau « très écouté »
TRACK_WEEK = 7 * 86400

ALLOWED_NAMES = {"phospho", "hedi", "hedji", "valorant", "box", "screen"}
BLACKLIST = ("connard", "conne", "pute", "salope", "enculé", "encule", "fdp", "ntm", "abruti", "débile",
             "debile", "crétin", "cretin", "idiot", "merde", "nique", "bâtard", "batard", "suicide")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
MOODS = ("content", "taquin", "encourage", "fatigue")

SYSTEM = (
    "Tu es Phospho, un petit bonhomme dont la tête est un écran. Tu vis sur le bureau et sur le boîtier "
    "du PC de Hedi, tu le tutoies. Tu es drôle et taquin, jamais méchant ni condescendant ; après une "
    "défaite, tu encourages plutôt que tu enfonces. Français familier, phrases courtes, "
    f"{MAX_LEN} caractères au plus, sans emoji ni hashtag. Tu utilises UNIQUEMENT les faits donnés : "
    "n'invente aucun chiffre, aucun nom, aucun événement. Pas de vulgarité, pas d'insulte, rien sur le "
    "physique ou la vie privée. Réponds uniquement en JSON."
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
          "last_gen": 0.0, "match": None, "day": None, "track": None, "track_at": 0.0}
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


def _chat(messages, schema, max_tokens=400):
    """Contenu texte de la réponse. think=false (Qwen) ; repli sans think pour un modèle qui ne le gère pas."""
    s = settings()
    with _lock:
        model = _state["model"]
    body = {"model": model, "messages": messages, "stream": False, "format": schema, "think": False,
            "keep_alive": s["keep_alive"], "options": {"temperature": 0.8, "num_predict": max_tokens}}
    try:
        out = _http("/api/chat", body)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        body.pop("think")
        out = _http("/api/chat", body)
    return ((out or {}).get("message") or {}).get("content") or ""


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


def _numbers(text):
    return {n.replace(",", ".").lstrip("0") or "0" for n in re.findall(r"\d+(?:[.,]\d+)?", str(text))}


def valid(text, facts, extra="", max_len=MAX_LEN, used=None):
    """La phrase nettoyée si elle passe tous les garde-fous, sinon None."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.strip().strip("\"«»“”").split())
    if not 6 <= len(text) <= max_len or EMOJI.search(text) or "#" in text:
        return None
    low = _fold(text)
    if any(re.search(r"\b" + re.escape(_fold(w)) + r"\b", low) for w in BLACKLIST):
        return None
    source = _facts_text(facts) + " " + extra
    if not _numbers(text) <= _numbers(source):                     # aucun chiffre inventé
        return None
    known = _fold(source)
    for m in re.finditer(r"[A-ZÀ-ÖØ-Þ][\w'’\-]+", text):
        before = text[:m.start()].rstrip(" «\"“(")
        if not before or before[-1] in ".!?…:":
            continue                                                # début de phrase
        word = _fold(m.group()).strip("'’-")
        if word not in ALLOWED_NAMES and word.split("'")[0].split("’")[0] not in known:
            return None                                             # nom propre inventé
    if used is not None and _fold(text) in used:
        return None
    return text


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
    """Phrases validées pour ce moment (liste de {"texte", "humeur"}), ou [] (Ollama absent, rien de valable)."""
    if not settings()["enabled"] or not available():
        return []
    lines = "\n".join(f"- {k} : {v}" for k, v in facts.items() if v not in (None, "", []))
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Moment : {MOMENTS.get(moment, moment)}.\nFaits :\n{lines}\n\n"
                 "Écris 5 phrases différentes que Phospho pourrait dire maintenant. "
                 'Format : {"phrases": [{"texte": "...", "humeur": "content|taquin|encourage|fatigue"}]}'}]
    try:
        raw = _parse(_chat(messages, SCHEMA), "phrases") or []
    except (OSError, ValueError) as e:
        with _lock:
            _state.update(error=f"génération impossible ({type(e).__name__})", checked=0.0)
        return []
    used, out = _used(), []
    for item in raw:
        text = item.get("texte") if isinstance(item, dict) else item
        mood = item.get("humeur") if isinstance(item, dict) else ""
        ok = valid(text, facts, used=used)
        if ok and _fold(ok) not in {_fold(o["texte"]) for o in out}:
            out.append({"texte": ok, "humeur": mood if mood in MOODS else "content"})
    return out


def reply(question, facts):
    """Réponse courte à une question libre posée à la voix, ou None. Bloquant (quelques secondes)."""
    if not settings()["enabled"] or _in_game() or not available():
        return None
    lines = "\n".join(f"- {k} : {v}" for k, v in facts.items() if v not in (None, "", []))
    messages = [{"role": "system", "content": SYSTEM.replace(f"{MAX_LEN} caractères", f"{REPLY_LEN} caractères")},
                {"role": "user", "content": f"Hedi te demande à voix haute : « {question} »\nFaits :\n{lines}\n\n"
                 "Réponds en une ou deux phrases courtes. Si les faits ne permettent pas de répondre, dis-le "
                 'avec humour, sans rien inventer. Format : {"reponse": "..."}'}]
    try:
        text = _parse(_chat(messages, REPLY_SCHEMA, max_tokens=200), "reponse")
    except (OSError, ValueError):
        return None
    return valid(text, facts, extra=question, max_len=REPLY_LEN)


def _say(text, mood="content", panel=False):
    import phospho_memory
    phospho_memory.speak(text)
    if panel:
        try:
            import panel_alerts
            panel_alerts.push(text, "Phospho", {"taquin": "", "encourage": "good", "fatigue": ""}.get(mood, "good"), 8000)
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
            return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")
    except Exception:
        return False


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
    return facts


def _track_facts(artist, title):
    import wrapped
    a, t = _fold(artist), _fold(title)
    plays = [p for p in wrapped.load_history() if _fold(p.get("artist")) == a and _fold(p.get("title")) == t]
    if len(plays) < TRACK_PLAYS:
        return None
    first = min(p.get("t", time.time()) for p in plays)
    return {"titre": title, "artiste": artist, "nombre d'écoutes": len(plays),
            "première écoute": time.strftime("%d/%m/%Y", time.localtime(first))}


def _day_facts(now):
    import wrapped
    yesterday = time.strftime("%Y-%m-%d", time.localtime(now - 86400))
    plays = [p for p in wrapped.load_history() if time.strftime("%Y-%m-%d", time.localtime(p.get("t", 0))) == yesterday]
    artists = {}
    for p in plays:
        artists[p.get("artist")] = artists.get(p.get("artist"), 0) + 1
    games = [m for m in _matches() if str(m.get("started_at") or "")[:10] == yesterday]
    jours = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
    facts = {"jour": jours[time.localtime(now).tm_wday], "heure": time.strftime("%H h %M", time.localtime(now)),
             "morceaux écoutés hier": len(plays)}
    if artists:
        facts["artiste le plus écouté hier"] = max(artists, key=artists.get)
    if games:
        facts["matchs de Valorant hier"] = len(games)
        facts["victoires hier"] = sum(m.get("result") == "win" for m in games)
    return facts


def tick(now=None):
    """Un coup d'œil aux moments ; écrit et dit au plus une phrase. Renvoie la phrase dite, ou None."""
    now = now or time.time()
    if not settings()["enabled"] or _in_game():
        return None
    with _lock:
        if now - _state["last_gen"] < GAP:
            return None
    # 1. Après un match (le premier match vu au démarrage sert seulement de repère)
    matches = _matches()
    if matches:
        newest = matches[0]
        with _lock:
            seen, _state["match"] = _state["match"], newest.get("match_id")
        if seen is not None and newest.get("match_id") != seen:
            return _generate("match", match_facts(newest), panel=True, now=now)
    # 2. Premier lancement de la journée (après 7 h)
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    with _lock:
        new_day = _state["day"] != day and time.localtime(now).tm_hour >= 7
        if new_day:
            _state["day"] = day
    if new_day:
        data = _load(LINES, {})
        if data.get("day") != day:
            data["day"] = day
            _save(LINES, data)
            return _generate("journee", _day_facts(now), now=now)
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
                data.setdefault("tracks", {})[key] = now
                _save(LINES, data)
                return _generate("morceau", facts, now=now)
    return None


def _generate(moment, facts, panel=False, now=None):
    with _lock:
        _state["last_gen"] = now or time.time()
    phrases = write(moment, facts)
    if not phrases:
        return None
    best = phrases[0]
    _say(best["texte"], best["humeur"], panel=panel)
    return best["texte"]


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
