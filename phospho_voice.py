"""Dialogue local avec le worker vocal.

Chaque échange (ta phrase et la réponse de Phospho) est gardé dans phospho_conversation.jsonl (hors git),
à la demande de Hedi le 5 décembre : rien n'est effacé, voir phospho_conversation.py.

Fenêtre de réponse (6 décembre) : après une réponse de Phospho, le worker reste à l'écoute quelques secondes
("suite_s", 6 par défaut) sans le mot « Phospho ». Si tu enchaînes, c'est une nouvelle demande (action « suite »).
Garde-fous : rien d'entendu, phrase pas comprise ou pas adressée à lui → il se tait, sans bulle ni voix, et la
fenêtre se referme. Pas de fenêtre après une commande qui n'appelle pas de suite (cache-toi, bonne nuit, pause…).
Pour la couper : "suite": false dans phospho_voice.json.
"""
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
            "volume": 0.65, "voice": VOICES[0], "wake": True, "wake_seuil": 0.0, "journal_jusqua": 0.0,
            "lipsync_ms": 60, "suite": True, "suite_s": 6, "sourdine": True, "sourdine_niveau": 0.3}
SUITE_SECONDS = (2, 15)          # durée permise pour la fenêtre de réponse
# Après ces commandes, pas de fenêtre de réponse : elles n'appellent pas de suite
SUITE_SANS = {"cache_toi", "bonne_nuit", "suivant", "precedent", "pause", "lecture", "volume_plus", "volume_moins",
              "paroles_on", "paroles_off", "traduction_on", "traduction_off", "minuteur_annuler", "oui_vas_y",
              "blind_test", "classement", "regarder_ecran", "prendre_photo"}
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
annonce = {"jusqua": 0.0}        # le worker lit une annonce jusqu'à cette heure (monotonic) : la musique baisse
skip_parle = {"jusqua": 0.0}     # Skip parle jusqu'à cette heure (skip_voix.py) : la musique baisse aussi
# Les annonces données au worker et pas encore finies (numéro → heure limite), et celles que Hedi a coupées d'un clic.
# Le worker peut en avoir plusieurs d'avance : il demande pour chacune s'il peut encore la lire.
en_route = {}
annulees = set()
EN_ROUTE_MAX = 180               # sans nouvelles depuis 3 min (worker relancé) : oubliée
ANNONCE_MAX = 45                 # une annonce dont la fin n'arrive pas ne garde pas la musique basse plus longtemps
# Mot de réveil : état vu par le worker, et compteurs du jour (jamais le texte entendu)
wake = {"seen": -10.0, "listening": False, "model": False, "error": "", "day": "", "ok": 0, "faux": 0}
follow = {"ticket": None}        # la demande en cours vient de la fenêtre de réponse (sans le mot « Phospho »)
# Micro ouvert par le blind test : ce qu'il entend ne part jamais ailleurs (ni Claude, ni « J'ai rien entendu »),
# même si la manche s'est finie pendant qu'il écoutait (9 décembre : des « C'est parti » inventés par Whisper
# sur la musique partaient chez Claude entre deux manches).
quiz = {"ticket": None}
coupe = {"ticket": None}         # la demande que Hedi vient d'arrêter d'un clic : pas de fenêtre de réponse derrière


# Une seule lecture à la fois. L'identifiant protège la lecture courante d'un ancien arrêt.
_playback = None


def _current_levels(now):
    global _playback
    if _playback is not None and now >= _playback["expires"]:
        _playback = None
    return _playback


def voice_levels():
    with lock:
        active = _current_levels(time.monotonic())
        if active is not None and active["t0"] is not None and not settings["hidden"] and not _in_game():
            return {key: active[key] for key in ("levels", "step", "t0")}
        return None


def mouth_level(now):
    with lock:
        active = _current_levels(now)
        if active is None or active["t0"] is None or settings["hidden"]:
            return None
        if _in_game():
            return None
        index = int(max(0, now - active["start"]) * 1000 / active["step"])
        return int(active["levels"][index]) / 9 if index < len(active["levels"]) else None


def update_levels(body, broadcast):
    global _playback
    playback_id = body.get("id")
    if not isinstance(playback_id, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", playback_id):
        return False
    with lock:
        now = time.monotonic()
        active = _current_levels(now)
        if body.get("stop") is True:
            if active is None or active["id"] != playback_id:
                return False
            _playback = None
            if active["t0"] is not None:
                broadcast(None)
        elif body.get("start") is True:
            if active is None or active["id"] != playback_id or active["t0"] is not None:
                return False
            delay = settings["lipsync_ms"]
            offset = delay / 1000 if type(delay) is int and -250 <= delay <= 500 else 0.06
            active.update(t0=round((time.time() + offset) * 1000), start=now + offset,
                          expires=now + offset + len(active["levels"]) * active["step"] / 1000 + 1)
            broadcast(voice_levels())
        else:
            levels, step = body.get("levels"), body.get("step")
            if type(step) is not int or step != 40 or not isinstance(levels, str) or not re.fullmatch(r"[0-9]{1,2000}", levels):
                return False
            _playback = dict(id=playback_id, levels=levels, step=step, t0=None, expires=now + 5)
            if active is not None and active["t0"] is not None:
                broadcast(None)
        return True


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


HUMEURS = ("calme", "excite", "agace")      # les tons de la voix Kyutai (voice_worker.extraire_humeur)


def avec_humeur(text, humeur):
    """Le texte à dire, précédé du mot d'humeur (« [excite] ... ») que voice_worker.py retire avant de parler.
    Sans humeur connue : le texte tel quel (voix calme)."""
    return f"[{humeur}] {text}" if humeur in HUMEURS and text else text


def announce(text, *, expires_at=None, humeur=None):
    """Annonce spontanée, avec une date limite de lecture pour les paroles synchronisées.
    humeur : "calme", "excite" ou "agace" (le ton de la voix Kyutai) ; sans : calme."""
    with lock:
        if not settings["spoken"] or _competitive():
            return False
        say = str(text)[:200] if expires_at is None else str(text)
        order = {"say": avec_humeur(say, humeur)}
        if expires_at is not None:
            order["expires_at"] = expires_at
        announcements.append(order)
        del announcements[:-3]
        lock.notify_all()
        return True


def _invite():
    """Quelqu'un d'autre que Hedi est devant l'écran (phospho_potes)."""
    try:
        import phospho_potes
        return bool(phospho_potes.invite())
    except Exception:
        return False


def _attend_accord():
    """Phospho vient de demander à un pote s'il veut être sur la photo (phospho_vue) : le micro reste ouvert."""
    try:
        import phospho_vue
        return phospho_vue.attend_accord()
    except Exception:
        return False


def _warm_llm():
    """Prépare Ollama pendant que Hedi parle, au cas où la question demanderait une réponse libre."""
    try:
        import phospho_llm
        phospho_llm.warm()
    except Exception:
        pass


def reset(message=""):
    global ticket, phase, note, hide_after_reply
    if ticket and phase == "réponse":
        import phospho_memory
        phospho_memory.finish_exchange(ticket)
    ticket, phase, note = None, "repos", message
    hide_after_reply = False


def couper():
    """Un clic sur Phospho : il se tait. Pendant une conversation, il arrête tout (écoute, réflexion ou voix), sans
    rouvrir le micro. Sinon, il coupe ce qu'il dit tout seul (briefing, ménage, radio...) et renvoie "annonce".
    Renvoie False s'il n'y a rien à arrêter. Pendant le blind test, le micro reste au jeu.
    Le worker s'en rend compte seul : son prochain « check » (ou « annonce ») lui dit d'arrêter."""
    with lock:
        if not valid():
            return "annonce" if _couper_skip() else _couper_annonces()
        if ticket == quiz["ticket"]:
            return False
        stopped, hide = ticket, hide_after_reply
        coupe["ticket"] = stopped
        reset()
        _couper_skip()
        import phospho_memory
        phospho_memory.couper_bulle(stopped)
        if hide:                                        # « cache-toi » : il se cache quand même
            configure({"hidden": True})
        lock.notify_all()
        return True


def _couper_skip():
    """Skip parlait : il se tait, et Phospho ne traduit pas (skip_voix.py)."""
    if time.monotonic() >= skip_parle["jusqua"]:
        return False
    import skip_voix
    return skip_voix.couper()


def _couper_annonces():
    """Sous lock. Coupe l'annonce qu'il lit et celles qui attendent. "annonce", ou False s'il ne disait rien."""
    now = time.monotonic()
    for n in [n for n, fin in en_route.items() if now > fin]:
        del en_route[n]
        annulees.discard(n)
    actives = [n for n in en_route if n not in annulees]
    if not actives and not announcements:
        return False
    annulees.update(actives)
    announcements.clear()
    annonce["jusqua"] = 0.0                              # la musique remonte tout de suite
    import phospho_memory
    phospho_memory.couper_annonce()
    try:
        import phospho_radio
        phospho_radio.voix_coupee()                      # la radio remonte aussi le son de YouTube
    except Exception as exc:
        print(f"[Radio] {type(exc).__name__}: {exc}", flush=True)
    return "annonce"


def occupe():
    """Phospho t'écoute, réfléchit, te répond ou lit une annonce : la musique baisse (phospho_sourdine.py).
    Léger (lu 7 fois par seconde) : pas de valid(), seulement l'état."""
    with lock:
        now = time.monotonic()
        return bool(ticket and phase in ("demandé", "écoute", "réflexion", "réponse") and now <= deadline) \
            or now < annonce["jusqua"] or now < skip_parle["jusqua"]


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
                if key not in ("volume", "wake_seuil", "sourdine_niveau") or type(value) not in (int, float):
                    raise ValueError("Réglage vocal inconnu")
            if key == "lipsync_ms" and not -250 <= value <= 500:
                raise ValueError("Décalage vocal inconnu")
            if key == "suite_s" and not SUITE_SECONDS[0] <= value <= SUITE_SECONDS[1]:
                raise ValueError("Durée de la fenêtre de réponse inconnue")
            if key == "sourdine_niveau" and not 0.05 <= value <= 0.9:
                raise ValueError("Niveau de la musique pendant qu'il parle inconnu")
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
                "suite_ouverte": bool(ticket) and ticket == follow["ticket"] and phase == "écoute",
                "wake_model": wake["model"], "wake_error": wake["error"],
                "wakes_today": wake["ok"], "false_wakes_today": wake["faux"],
                "wake_seen_s": round(time.monotonic() - wake["seen"], 1)}


def listen(blindtest=False):
    """Ouvre le micro comme le bouton. blindtest=True : la phrase entendue est une réponse au blind test."""
    global ticket, deadline, phase, note
    from ia_workers import workers
    with lock:
        if blocked() or workers.status()["voix"] != "en marche":
            note = "Micro indisponible"
            return False
        if valid():
            return False
        ticket = secrets.token_hex(16)
        quiz["ticket"] = ticket if blindtest else None
        phase, note, deadline = "demandé", "", time.monotonic() + 5
        lock.notify_all()
        if not blindtest:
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
            while announcements and not valid():
                order = announcements.pop(0)
                expires_at = order.get("expires_at")
                if expires_at is not None and (time.time() >= expires_at or not settings["spoken"] or _competitive()):
                    continue
                import phospho_humeur
                numero = secrets.token_hex(8)
                en_route[numero] = time.monotonic() + EN_ROUTE_MAX
                return {**order, "annonce": numero, "voice": settings["voice"], "radio": settings["radio"],
                        "volume": settings["volume"], "length_scale": phospho_humeur.voice_speed()}
            return {}
        if action == "wake_ok":
            # Le worker demande chaque seconde s'il peut écouter le mot « Phospho »
            wake.update(seen=time.monotonic(), model=bool(body.get("model")), error=str(body.get("error") or "")[:160])
            wake["listening"] = bool(settings["wake"] and wake["model"] and body.get("active", True)
                                     and not valid() and not blocked(allow_hidden=True))
            return {"ok": wake["listening"], "seuil": settings["wake_seuil"], "voix": settings["voice"],
                    "journal": journal_on()}
        if action == "wake_faux":
            # Réveil que Whisper n'a pas confirmé : invisible pour Hedi, seulement compté
            _wake_day()
            wake["faux"] += 1
            return {}
        if action == "suite":
            # Fenêtre de réponse : le worker vient de finir de lire une réponse et reste à l'écoute, sans le nom
            if not settings["suite"] or valid() or blocked():
                return {}
            seconds = settings["suite_s"]
            if type(seconds) is not int or not SUITE_SECONDS[0] <= seconds <= SUITE_SECONDS[1]:
                seconds = defaults["suite_s"]
            ticket = follow["ticket"] = secrets.token_hex(16)
            phase, deadline = "écoute", time.monotonic() + seconds + 16
            lock.notify_all()
            return {"id": ticket, "s": seconds}
        if action == "annonce":
            # Le worker lit une annonce (debut) ou a fini (fin) : la musique baisse pendant ce temps.
            # Avant de la fabriquer (attente) et pendant qu'il la lit (lecture), il demande si Hedi l'a coupée.
            numero, moment = str(body.get("id") or ""), body.get("etat")
            permis = numero not in annulees
            if moment == "debut" and permis:
                annonce["jusqua"] = time.monotonic() + ANNONCE_MAX
            elif moment == "fin":
                annonce["jusqua"] = 0.0
                en_route.pop(numero, None)
                annulees.discard(numero)
            return {"ok": permis}
        if action == "wake":
            if not settings["wake"] or valid() or blocked(allow_hidden=True):
                return {}
            ticket = wake["ticket"] = secrets.token_hex(16)
            phase, deadline = "écoute", time.monotonic() + 14
            lock.notify_all()
            _warm_llm()
            return {"id": ticket}
        if action == "done" and coupe["ticket"] and body.get("id") == coupe["ticket"]:
            coupe["ticket"] = None
            return {"coupe": True}                      # arrêtée d'un clic : le worker n'ouvre pas la fenêtre de réponse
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
            text = noms_entendus(nom_phospho(str(body.get("text", ""))[:400]))
            qui = _qui_parle(body)
            import blindtest
            if asked == quiz["ticket"] or blindtest.ecoute():
                # Blind test : la phrase est une réponse (artiste, titre). Juste : il réagit. Sinon : il se tait.
                found = blindtest.entendu(text) if not SUITE_GHOSTS.search(_words(text)) else None
                route.update(last="blind test", question=None)
                if not found:
                    return {"silence": True, "voie": route["last"], "journal": journal_on()}
                import phospho_humeur
                phase, deadline = "réponse", time.monotonic() + 45
                return {**settings, "text": found, "speech_text": avec_humeur(found, "excite"), "voie": route["last"],
                        "spoken": settings["spoken"], "suite": 0, "journal": journal_on(),
                        "length_scale": phospho_humeur.voice_speed()}
            if settings["hidden"]:
                # Caché, Phospho n'entend que « reviens » : le reste est ignoré, sans bulle ni voix
                import phospho_reponses
                found = phospho_reponses.match(text)
                if not found or found["nom"] != "reviens":
                    route.update(last="caché (ignoré)", question=None)
                    return {}
            metadata = {}
            follow_up = asked == follow["ticket"]
            lock.release()
            try:
                try:
                    music = read_music() or {}
                except (OSError, RuntimeError):
                    music = {}
                reply = answer(text, lambda: music, metadata=metadata, suite=follow_up)
            finally:
                lock.acquire()
            if ticket != asked or phase != "réflexion" or not valid():
                return {}
            if reply is None and (follow_up or route["last"] == "skip"):
                # Skip répond à sa place. Ou fenêtre de réponse : rien d'intelligible, ou une phrase qui n'était pas pour lui. Il se tait.
                return {"silence": True, "voie": route["last"], "journal": journal_on()}
            import phospho_humeur
            import phospho_memory
            if metadata.get("compliment"):
                phospho_humeur.record("compliment", key=asked)
            label = None
            if "souvenir" in metadata:
                import phospho_llm
                import phospho_souvenirs
                if phospho_llm.claim_souvenir(metadata["souvenir"]):
                    label = "Souvenir"
                else:
                    reply = phospho_souvenirs.EMPTY
            blush = metadata.get("gouts_blush") is True
            if blush:
                import phospho_gouts
                phospho_gouts.blush()
                reply = ""
            if metadata.get("genesis_change"):
                import phospho_genesis
                try:
                    phospho_genesis.commit(metadata["genesis_change"])
                except (OSError, ValueError):
                    reply += " Repère de lecture non enregistré."
            display = strip_tags(reply)
            hide_after_reply = route.get("question") == "cache_toi"
            spoken = settings["spoken"] and not blush
            if not blush:
                if display and _words(text):
                    import phospho_conversation
                    phospho_conversation.add(text, display, route["last"], invite=_invite())
                if display and _words(text) and route["last"] in ("commande", "claude", "local", "ollama") and not hide_after_reply:
                    phospho_memory.speak_exchange(display, question=text, music=music, ticket=asked,
                                                  spoken=spoken, label=label)
                else:
                    phospho_memory.speak(display, label=label, voice_ticket=asked if spoken else None)
            # Une vraie question a une réponse plus longue : le temps de la dire en entier
            phase, deadline = "réponse", time.monotonic() + max(45, 25 + len(display) / 8)
            # La fenêtre de réponse s'ouvre après une vraie réponse, pas après une commande sans suite
            window = (settings["suite"] and not blush and bool(display) and not hide_after_reply
                      and route["last"] in ("commande", "claude", "local", "ollama")
                      and (route.get("question") not in SUITE_SANS or _attend_accord()))
            speech = reply
            if route["last"] in ("claude", "local") and reply:
                import phospho_llm
                humeur = phospho_llm.derniere_humeur()
                if humeur:
                    speech = f"[{humeur}] {reply}"           # le ton de la voix Kyutai (voice_worker.py), pas affiché
            elif route["last"] == "commande" and reply:
                speech = avec_humeur(reply, metadata.get("humeur"))   # champ humeur de phospho_reponses.toml
            return {**settings, "text": display, "speech_text": speech, "voie": route["last"],
                    "spoken": spoken, "suite": settings["suite_s"] if window else 0,
                    "journal": journal_on(), "length_scale": phospho_humeur.voice_speed(), "qui": qui}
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
            import blindtest
            if blindtest.ecoute():
                listen(blindtest=True)                     # blind test : le micro réécoute jusqu'à la fin de la manche
        return {}


# Phrases que Whisper écrit tout seul sur de la musique ou du silence (même liste que voice_worker.SUITE_GHOSTS,
# plus celles vues pendant le blind test du 9 décembre)
SUITE_GHOSTS = re.compile(r"sous ?titr|amara org|merci d avoir regarde|abonnez vous|a bientot pour une nouvelle video"
                          r"|^merci( a tous)?$|^c est parti$")


# Whisper écrit souvent son nom « Fosfo », « Fosso », « Phosfo »… Corrigé avant de répondre : sinon Claude
# commentait l'orthographe à voix haute (« Fosfo ou Phospho, je réponds aux deux », 13 décembre).
NOM_PHOSPHO = re.compile(r"\b(?:ph|f)os{1,2}(?:ph|f)?o\b", re.IGNORECASE)


def nom_phospho(text):
    """Son nom tel qu'il s'écrit, quelle que soit la façon dont Whisper l'a entendu."""
    return NOM_PHOSPHO.sub("Phospho", text)


def _qui_parle(body):
    """Qui vient de parler, d'après la signature de sa voix (phospho_qui.py). Pour le journal : « hedi 0.62 »."""
    try:
        import phospho_qui
        r = phospho_qui.phrase(body.get("empreinte"), body.get("parole"))
        return f"{r.get('prenom') or r['qui'] or 'pas sûr'} {r['hedi']}" if r["hedi"] is not None else None
    except Exception as exc:
        print(f"[VOIX] {type(exc).__name__}: {exc}", flush=True)
        return None


def noms_entendus(text):
    """Les autres noms que Whisper écrit mal (« Eddy », « Bolo »…, phospho_noms.py)."""
    try:
        import phospho_noms
        return phospho_noms.corriger(text)
    except Exception as exc:
        print(f"[Voix] noms non corrigés ({type(exc).__name__}: {exc})", flush=True)
        return text


def _words(text):
    words = unicodedata.normalize("NFKD", text.lower())
    words = "".join(char for char in words if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", words))


def answer(text, read_music, *, metadata=None, suite=False):
    """Les questions de base sont dans phospho_reponses.toml ; le reste part chez Claude ou Ollama.
    suite=True : la phrase vient de la fenêtre de réponse (sans le mot « Phospho »). Tout ce qui donnerait
    « je n'ai pas compris » donne alors None : Phospho se tait."""
    import phospho_reponses
    general = phospho_reponses.config()["general"]
    route.update(last="commande", question=None)
    if not _words(text):
        route["last"] = "suite (rien entendu)" if suite else "rien entendu"
        return None if suite else general["rien_entendu"]
    try:
        import phospho_vue                     # un pote répond : « je suis d'accord pour la photo »
        accord = phospho_vue.entendu(text)
    except Exception as exc:
        print(f"[VUE] {type(exc).__name__}: {exc}", flush=True)
        accord = None
    if accord:
        route.update(last="commande", question="prendre_photo")
        return accord
    try:
        import phospho_qui                     # « retiens ma voix, c'est Cass », « oublie ma voix »
        voix = phospho_qui.entendu(text)
    except Exception as exc:
        print(f"[VOIX] {type(exc).__name__}: {exc}", flush=True)
        voix = None
    if voix:
        route.update(last="commande", question="voix")
        return voix
    try:
        import phospho_potes                   # « je m'appelle », « oublie-moi », « tu me reconnais ? »
        potes = phospho_potes.entendu(text)
    except Exception as exc:
        print(f"[POTES] {type(exc).__name__}: {exc}", flush=True)
        potes = None
    if potes:
        route.update(last="commande", question="potes")
        if metadata is not None:
            metadata["humeur"] = "excite"
        return potes
    try:
        import phospho_carnet                  # « retiens que », « tu sais quoi sur moi ? », « oublie ça »
        carnet = phospho_carnet.entendu(text)
    except Exception as exc:
        print(f"[CARNET] {type(exc).__name__}: {exc}", flush=True)
        carnet = None
    if carnet:
        route.update(last="commande", question="carnet")
        return carnet
    try:
        import phospho_ordres                  # « quand je dis mode montage, ouvre DaVinci », puis « mode montage »
        ordre = phospho_ordres.entendu(text, read_music, en_partie=_in_game())
    except Exception as exc:
        print(f"[ORDRES] {type(exc).__name__}: {exc}", flush=True)
        ordre = None
    if ordre:
        route.update(last="commande", question="ordre")
        return ordre
    in_game = _in_game()
    if not in_game:
        try:
            import skip_voix                   # « Skip, j'ai encore perdu » : il répond avec un bout de tes morceaux
            skip = skip_voix.entendu(text)
        except Exception as exc:
            print(f"[Skip] {type(exc).__name__}: {exc}", flush=True)
            skip = None
        if skip == "":
            route.update(last="skip", question="skip")
            return None                        # Skip parle, Phospho se tait (il traduira après)
        if skip:
            route.update(last="commande", question="skip")
            return skip
    found = phospho_reponses.match(text)
    if "genesis" in _words(text).split():
        if in_game:
            route["last"] = "partie en cours"
            return None if suite else general["en_partie"]
        import phospho_genesis
        route["question"] = "genesis"
        return phospho_genesis.answer(text, metadata)
    if found and not (found.get("hors_partie") and in_game):
        route["question"] = found["nom"]
        if metadata is not None and found["nom"] == "compliment_mimi":
            metadata["compliment"] = True
        return phospho_reponses.respond(found, text, read_music, metadata=metadata)
    if in_game:
        route["last"] = "partie en cours"
        return None if suite else general["en_partie"]
    free = free_answer(text, read_music, suite=suite)
    if free:
        route["last"] = _brain()
        return free
    route["last"] = "suite (silence)" if suite else "aide (pas compris)"
    return None if suite else general["incompris"]


def _brain():
    """Le cerveau qui vient de répondre à la question libre : "claude", "local" (le gros modèle sur la 4090)
    ou "ollama" (le petit secours)."""
    try:
        import phospho_llm
        brain = phospho_llm.last_brain()
    except Exception:
        brain = None
    return brain if brain in ("claude", "local") else "ollama"


def free_answer(text, read_music, suite=False):
    """Une question libre reçoit seulement le contexte du sujet qu'elle aborde.
    suite=True : phrase captée sans le mot « Phospho » ; le cerveau peut se taire si elle n'est pas pour lui."""
    try:
        import phospho_llm
        import phospho_memory
        words = _words(text)
        facts = {}
        track = read_music() or {}
        if track.get("title") and re.search(r"\b(musique|chansons?|morceaux?|refrain|paroles|artistes?|titres?|album|ecoutes?|ce son)\b", words):
            facts["morceau en cours"] = track["title"] + (" de " + track["artist"] if track.get("artist") else "")
        if re.search(r"\b(quelle heure|l heure)\b", words):
            facts["heure"] = time.strftime("%H h %M")
        if re.search(r"\b(valorant|matchs?|derniere partie|kills?|headshots?|clutch)\b", words):
            matches = phospho_llm._matches()
            if matches:
                m = phospho_llm.match_facts(matches[0])
                facts["dernier match de Hedi"] = {k: v for k, v in m.items() if v not in (None, "")}
        if re.search(r"\b(rang|rr|elo|rank)\b", words):
            import valorant_source
            with valorant_source._lock:
                rank = dict(valorant_source._state.get("rank") or {})
            if rank.get("tier"):
                facts["rang de Hedi"] = rank["tier"]
            if rank.get("rr") is not None:
                facts["RR de Hedi"] = rank["rr"]
        memory = phospho_memory.related_exchange(text, track)
        extra = {"suite": True} if suite else {}       # sans suite, l'appel reste exactement le même qu'avant
        if memory:
            return phospho_llm.reply(text, facts, memory=memory, **extra)
        return phospho_llm.reply(text, facts, **extra)
    except Exception as exc:
        print(f"[Voix] réponse libre impossible : {exc}", flush=True)
        return None
