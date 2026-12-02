"""Dialogue local avec le worker vocal. Le texte entendu reste en mémoire."""
import json
from pathlib import Path
import re
import secrets
import threading
import time
import unicodedata

from phospho_text import strip_tags

FILE = Path(__file__).with_name("phospho_voice.json")
SECRET = secrets.token_urlsafe(32)
VOICES = ("fr_FR-tom-medium", "fr_FR-siwis-medium")
lock = threading.Condition()
defaults = {"enabled": True, "spoken": True, "radio": True, "hidden": False,
            "volume": 0.65, "voice": VOICES[0], "wake": True, "wake_seuil": 0.0, "journal_jusqua": 0.0}
try:
    settings = {**defaults, **json.loads(FILE.read_text(encoding="utf-8"))}
except (OSError, ValueError):
    settings = defaults.copy()
# Journal complet (phospho_voice_log.jsonl) : demandé par Hedi le 2 décembre pour améliorer Phospho.
# Il garde aussi le texte entendu, donc il est temporaire : 7 jours à partir du premier lancement,
# puis il s'arrête tout seul. Pour le relancer : remettre "journal_jusqua" à 0 dans phospho_voice.json
# et supprimer la ligne "journal_lance".
JOURNAL_DAYS = 7
if not settings.get("journal_lance"):
    settings["journal_jusqua"] = time.time() + JOURNAL_DAYS * 86400
    settings["journal_lance"] = True
    try:
        FILE.write_text(json.dumps(settings), encoding="utf-8")
    except OSError:
        pass
route = {"last": ""}             # par où est passée la dernière réponse (pour le journal)


def journal_on():
    return time.time() < float(settings.get("journal_jusqua") or 0)
phase = "repos"
ticket = None
deadline = 0
note = ""
hide_after_reply = False
announcements = []               # phrases à dire sans question (fin de minuteur), prises par le worker
# Mot de réveil : état vu par le worker, et compteurs du jour (jamais le texte entendu)
wake = {"seen": -10.0, "listening": False, "model": False, "error": "", "day": "", "ok": 0, "faux": 0}


def _competitive():
    import valorant_source as valo
    with valo._lock:
        live = valo._state["live"]
        return live["state"] in ("PREGAME", "INGAME") and (
            live.get("ranked") is True or live.get("queue_id") in ("competitive", "", None))


def blocked(allow_hidden=False):
    """Micro coupé. allow_hidden : Phospho caché écoute quand même « Phospho, reviens » (mot de réveil)."""
    if not settings["enabled"] or settings["hidden"] and not allow_hidden:
        return True
    return _competitive()


def _in_game():
    import valorant_source
    with valorant_source._lock:
        return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")


def announce(text):
    """Phospho dit une phrase sans qu'on lui ait rien demandé (fin de minuteur). Faux si la voix est coupée."""
    with lock:
        if not settings["spoken"] or _competitive():
            return False
        announcements.append(str(text)[:200])
        del announcements[:-3]
        lock.notify_all()
        return True


def _warm_llm():
    """Prépare Ollama pendant que Hedi parle, au cas où la question demanderait une réponse libre."""
    try:
        import phospho_llm
        phospho_llm.warm()
    except Exception:
        pass


def reset(message=""):
    global ticket, phase, note, hide_after_reply
    ticket, phase, note = None, "repos", message
    hide_after_reply = False


def valid():
    if ticket and time.monotonic() > deadline:
        reset("Le service vocal n’a pas pris la demande." if phase == "demandé"
              else f"Délai dépassé pendant la phase {phase}.")
    elif ticket and blocked(allow_hidden=ticket == wake.get("ticket")):
        reset("Écoute interrompue : micro coupé, Phospho masqué ou partie compétitive.")
    return bool(ticket)


def configure(body):
    with lock:
        for key, value in body.items():
            if key == "journal_jusqua" and type(value) in (int, float):
                continue
            if key not in defaults or type(value) is not type(defaults[key]):
                if key not in ("volume", "wake_seuil") or type(value) not in (int, float):
                    raise ValueError("Réglage vocal inconnu")
            if key in ("volume", "wake_seuil") and not 0 <= value <= 1 or key == "voice" and value not in VOICES:
                raise ValueError("Valeur vocale inconnue")
        updated = {**settings, **body}
        if updated != settings:
            tmp = FILE.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(updated), encoding="utf-8")
            tmp.replace(FILE)
            settings.update(body)
        valid()
        lock.notify_all()


def _wake_day():
    day = time.strftime("%Y-%m-%d")
    if wake["day"] != day:
        wake.update(day=day, ok=0, faux=0)


def status():
    with lock:
        valid()
        _wake_day()
        listening = wake["listening"] and time.monotonic() - wake["seen"] < 4
        return {**settings, "phase": phase, "note": note, "wake_listening": listening, "journal": journal_on(),
                "wake_model": wake["model"], "wake_error": wake["error"],
                "wakes_today": wake["ok"], "false_wakes_today": wake["faux"],
                "wake_seen_s": round(time.monotonic() - wake["seen"], 1)}


def listen():
    global ticket, deadline, phase, note
    from ia_workers import workers
    with lock:
        if blocked() or workers.status()["voix"] != "en marche":
            note = "Micro indisponible"
            return False
        if valid():
            return False
        ticket = secrets.token_hex(16)
        phase, note, deadline = "demandé", "", time.monotonic() + 5
        lock.notify_all()
        _warm_llm()
        return True


def command(action, body, read_music):
    global phase, deadline, ticket, hide_after_reply
    with lock:
        if action == "cmd":
            lock.wait_for(lambda: phase == "demandé" or (announcements and ticket is None), timeout=3)
            if valid() and phase == "demandé":
                phase, deadline = "écoute", time.monotonic() + 12
                return {"id": ticket}
            if announcements and not valid():
                return {"say": announcements.pop(0), "voice": settings["voice"], "radio": settings["radio"],
                        "volume": settings["volume"]}
            return {}
        if action == "wake_ok":
            # Le worker demande chaque seconde s'il peut écouter le mot « Phospho »
            wake.update(seen=time.monotonic(), model=bool(body.get("model")), error=str(body.get("error") or "")[:160])
            wake["listening"] = bool(settings["wake"] and wake["model"] and not valid() and not blocked(allow_hidden=True))
            return {"ok": wake["listening"], "seuil": settings["wake_seuil"], "voix": settings["voice"],
                    "journal": journal_on()}
        if action == "wake_faux":
            # Réveil que Whisper n'a pas confirmé : invisible pour Hedi, seulement compté
            _wake_day()
            wake["faux"] += 1
            return {}
        if action == "wake":
            if not settings["wake"] or valid() or blocked(allow_hidden=True):
                return {}
            ticket = wake["ticket"] = secrets.token_hex(16)
            phase, deadline = "écoute", time.monotonic() + 14
            lock.notify_all()
            _warm_llm()
            return {"id": ticket}
        if not valid() or body.get("id") != ticket:
            return {}
        if action == "check":
            return {"ok": True, "spoken": settings["spoken"]}
        if action == "thinking" and phase == "écoute":
            phase, deadline = "réflexion", time.monotonic() + 90
            return {"ok": True}
        if action == "heard" and phase == "réflexion":
            # La réponse peut passer par le modèle local (quelques secondes) : on libère le verrou pendant
            # ce temps pour que le dashboard puisse continuer à lire l'état.
            asked = ticket
            text = str(body.get("text", ""))[:400]
            if settings["hidden"]:
                # Caché, Phospho n'entend que « reviens » : le reste est ignoré, sans bulle ni voix
                import phospho_reponses
                found = phospho_reponses.match(text)
                if not found or found["nom"] != "reviens":
                    route.update(last="caché (ignoré)", question=None)
                    return {}
            lock.release()
            try:
                reply = answer(text, read_music)
            finally:
                lock.acquire()
            if ticket != asked or phase != "réflexion" or not valid():
                return {}
            import phospho_memory
            display = strip_tags(reply)
            phospho_memory.speak(display)
            hide_after_reply = route.get("question") == "cache_toi"
            phase, deadline = "réponse", time.monotonic() + 45
            return {**settings, "text": display, "speech_text": reply, "voie": route["last"],
                    "journal": journal_on()}
        if action == "done":
            if body.get("faux") is True:
                _wake_day()
                wake["faux"] += 1
                print(f"[Voix] faux réveil ignoré ({wake['faux']} aujourd'hui)", flush=True)
            elif ticket == wake.get("ticket"):
                _wake_day()
                wake["ok"] += 1
            hide = hide_after_reply
            reset(str(body.get("note", ""))[:140])
            if hide:
                configure({"hidden": True})
        return {}


def _words(text):
    words = unicodedata.normalize("NFKD", text.lower())
    words = "".join(char for char in words if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", words))


def answer(text, read_music):
    """Les questions de base sont dans phospho_reponses.toml ; le reste part chez Ollama."""
    import phospho_reponses
    general = phospho_reponses.config()["general"]
    route.update(last="commande", question=None)
    if not _words(text):
        route["last"] = "rien entendu"
        return general["rien_entendu"]
    found = phospho_reponses.match(text)
    in_game = _in_game()
    if found and not (found.get("hors_partie") and in_game):
        route["question"] = found["nom"]
        return phospho_reponses.respond(found, text, read_music)
    if in_game:
        route["last"] = "partie en cours"
        return general["en_partie"]
    free = free_answer(text, read_music)
    if free:
        route["last"] = "ollama"
        return free
    route["last"] = "aide (pas compris)"
    return general["incompris"]


def free_answer(text, read_music):
    """Question libre : le modèle local répond à partir de faits réels (phospho_llm), ou None."""
    try:
        import phospho_llm
        facts = {"heure": time.strftime("%H h %M")}
        track = read_music() or {}
        if track.get("title"):
            facts["morceau en cours"] = track["title"] + (" de " + track["artist"] if track.get("artist") else "")
        matches = phospho_llm._matches()
        if matches:
            m = phospho_llm.match_facts(matches[0])
            facts["dernier match"] = ", ".join(f"{k} {v}" for k, v in m.items() if v not in (None, ""))
        import valorant_source
        with valorant_source._lock:
            rank = dict(valorant_source._state.get("rank") or {})
        if rank.get("tier"):
            facts["rang"] = rank["tier"]
        if rank.get("rr") is not None:
            facts["RR"] = rank["rr"]
        return phospho_llm.reply(text, facts)
    except Exception as exc:
        print(f"[Voix] réponse libre impossible : {exc}", flush=True)
        return None
