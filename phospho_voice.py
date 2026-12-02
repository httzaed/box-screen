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
# Mot de réveil : état vu par le worker, et compteurs du jour (jamais le texte entendu)
wake = {"seen": -10.0, "listening": False, "model": False, "error": "", "day": "", "ok": 0, "faux": 0}


def blocked():
    if not settings["enabled"] or settings["hidden"]:
        return True
    import valorant_source as valo
    with valo._lock:
        live = valo._state["live"]
        return live["state"] in ("PREGAME", "INGAME") and (
            live.get("ranked") is True or live.get("queue_id") in ("competitive", "", None))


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
    elif ticket and blocked():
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
            lock.wait_for(lambda: phase == "demandé", timeout=3)
            if valid() and phase == "demandé":
                phase, deadline = "écoute", time.monotonic() + 12
                return {"id": ticket}
            return {}
        if action == "wake_ok":
            # Le worker demande chaque seconde s'il peut écouter le mot « Phospho »
            wake.update(seen=time.monotonic(), model=bool(body.get("model")), error=str(body.get("error") or "")[:160])
            wake["listening"] = bool(settings["wake"] and wake["model"] and not valid() and not blocked())
            return {"ok": wake["listening"], "seuil": settings["wake_seuil"], "voix": settings["voice"],
                    "journal": journal_on()}
        if action == "wake_faux":
            # Réveil que Whisper n'a pas confirmé : invisible pour Hedi, seulement compté
            _wake_day()
            wake["faux"] += 1
            return {}
        if action == "wake":
            if not settings["wake"] or valid() or blocked():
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
            hide_after_reply = _words(text) in HIDE_COMMANDS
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


HIDE_COMMANDS = ("cache toi", "phospho cache toi", "gache toi", "phospho gache toi")


def _words(text):
    words = unicodedata.normalize("NFKD", text.lower())
    words = "".join(char for char in words if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", words))


def answer(text, read_music):
    route["last"] = "commande"
    words = _words(text)
    if not words:
        route["last"] = "rien entendu"
        return "J’ai rien entendu. Tu réessaies ?"
    if words in HIDE_COMMANDS:
        return "Je me cache."
    if words in ("reviens", "phospho reviens"):
        configure({"hidden": False})
        return "Coucou !"
    if re.search(r"\b(note du jour|note d aujourd hui|dernier match|derniere partie)\b", words):
        import valorant_source
        snap = valorant_source.snapshot()
        comp = bool(re.search(r"\b(comp|compet|competition|classe|classee)\b", words))
        if re.search(r"\bnote\b", words):
            day = (snap.get("today") or {}).get("competitive" if comp else "all") or {}
            score = day.get("perf")
            return f"Ta note du jour est de {score} sur mille." if score is not None else "Pas encore de note pour cette journée."
        matches = snap.get("matches_comp" if comp else "matches") or []
        if not matches:
            return "Je n’ai pas encore le résultat de ton dernier match."
        match = matches[0]
        result = {"win": "Victoire", "loss": "Défaite", "draw": "Égalité"}.get(match.get("result"), "Dernier match")
        where = f" sur <en>{strip_tags(match['map'])}</en>" if match.get("map") else ""
        rounds = (match.get("rounds_won"), match.get("rounds_lost"))
        score = f", {rounds[0]} à {rounds[1]}" if None not in rounds else ""
        return result + where + score + "."
    if re.search(r"\b(traduction|traduis|traduit|traduire)\b", words):
        import lyrics_translate
        on = not re.search(r"\b(coupe|desactive|enleve|arrete)\b", words)
        lyrics_translate.set_enabled(on)
        return "Traduction activée." if on else "Traduction coupée."
    if re.search(r"\b(c est quoi (ce|le) (son|morceau|titre)|c est quoi (cette|la) (chanson|musique)|quelle musique"
                 r"|quel (son|morceau|titre|artiste)|quelle chanson|qui chante|on ecoute quoi"
                 r"|qu est ce qu on ecoute|j ecoute quoi|qu est ce que j ecoute|morceau en cours)\b", words) and not re.search(r"\bparoles\b", words):
        track = read_music()
        if track.get("title"):
            title = strip_tags(track["title"])
            artist = strip_tags(track.get("artist") or "")
            return f"<titre>{title}</titre>" + (f" de <titre>{artist}</titre>" if artist else "")
        return "Je ne vois aucun morceau en lecture."
    if words in ("heure", "que l heure est il") or re.search(
            r"\b(quelle heure|l heure qu il est|donne moi l heure|dis moi l heure)\b", words):
        return time.strftime("Il est %H h %M.")
    if re.search(r"\bparoles\b", words):
        import render
        on = not re.search(r"\b(enleve|cache|ferme|quitte)\b", words)
        render.set_lyrics_only(on)
        return "Les paroles sont sur le boîtier." if on else "J’ai rangé les paroles."
    if re.search(r"\btemperature\b", words):
        import pc_health
        temp = (pc_health.snapshot().get("gpu") or {}).get("temp")
        return f"La carte graphique est à {temp:g} degrés." if isinstance(temp, (int, float)) else "Je ne vois pas la température."
    rr = (words == "rr" or bool(re.search(r"\b((mes|tes|des|combien (j ai )?de) rr|rr valorant)\b", words)))
    tier = bool(re.search(r"\b((mon|ton|son|quel) rang|rang valorant)\b", words)) or words == "rang"
    if rr or tier:
        import valorant_source
        rank = valorant_source.snapshot().get("rank") or {}
        if rr:
            return f"Tu as {rank['rr']} RR." if rank.get("rr") is not None else "Je ne vois pas tes RR."
        return (f"Ton rang est <en>{strip_tags(rank['tier'])}</en>." if rank.get("tier")
                else "Je ne vois pas ton rang.")

    import valorant_source
    with valorant_source._lock:
        in_game = valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")
    if in_game:
        route["last"] = "partie en cours"
        return "Pas pendant une partie."
    if words in ("ca va", "ca va bien", "comment ca va", "comment vas tu", "comment tu vas",
                 "comment vas tu aujourd hui", "comment tu vas aujourd hui"):
        return "Ça va, mes pixels sont réveillés. Et toi ?"
    free = free_answer(text, read_music)
    if free:
        route["last"] = "ollama"
        return free
    route["last"] = "aide (pas compris)"
    return "Tu peux me demander « C’est quoi ce son ? » ou « Quelle heure est-il ? »."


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
