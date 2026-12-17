"""Souvenirs de Phospho partagés entre le dashboard et le bureau."""
import json
import re
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from random import SystemRandom
from uuid import uuid4

import wrapped

DAY = 86400
LIKE_WINDOW = 12
VOICE_TIMEOUT = 45
MAX_EXCHANGES = 30
TRACK_GAP = 15
BET_WINDOW = 9
LYRIC_START_WINDOW = 0.75
FINAL_LYRIC_DURATION = 5
MIRROR_HOURS = range(9, 24)
MIRROR_DAILY_COUNT = 4
MIRROR_IDLE_LIMIT = 120
# Ce que Phospho dit de lui-même, au calme (Hedi devant le PC, hors partie, Phospho visible et au repos)
ARRETE_BUBBLE = 6                 # secondes de plus quand l'arrêté du jour de la ville s'ajoute au briefing
BRIEFING_BUBBLE = 16              # secondes à l'écran pour le briefing du premier lancement du jour
OFFER_BUBBLE = 15                 # secondes à l'écran pour une proposition
OFFER_WINDOW = 60                 # une proposition se prend pendant 60 s : un clic sur Phospho, ou « Phospho, vas-y »
OFFER_GAP = 30 * 60               # pas deux propositions à moins de 30 min d'écart
PAUSE_MIN, PAUSE_MAX = 45, 10 * 60   # il propose pendant une pause de musique : de 45 s à 10 min après le dernier morceau
FORGOTTEN_EVERY = 7 * DAY         # le son oublié : une fois par semaine au plus
FORGOTTEN_DAYS = 21               # un morceau pas réécouté depuis 3 semaines…
FORGOTTEN_PLAYS = 3               # … alors qu'il a été écouté au moins 3 fois
REQUESTED_KEPT = 12               # les 12 derniers morceaux proposés ne sont pas reproposés
SHOW_WINDOW = 15                  # secondes laissées à la page pour ouvrir ce que Phospho montre (le générique)
CONCERT_SILENCE = 45              # s sans musique pour qu'il joue son thérémine de lui-même ; sinon il propose d'abord
CONCERT_OFFER = "J'ai appris un truc cette nuit, Hedi. Clique sur moi et je te montre ?"
CHANTIER_OFFER = "J'ai travaillé au labo cette nuit, Hedi. Tu viens voir ? Clique sur moi."
CONCERT_AFTER = 3 * 60            # s laissées à la phrase du retour (« va voir ma chambre ») pour passer avant lui
VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
# Le même morceau en boucle : Phospho compte, et réagit à certains passages (sans IA)
LOOP_LINES = {
    4: "Quatrième fois d'affilée. Il te fait quoi, ce morceau, Hedi ?",
    6: "Six fois. Je commence à connaître « {titre} » par cœur.",
    9: "Neuf. Je crois que je vais rêver de « {titre} » cette nuit, Hedi.",
    13: "Treize fois. Je vais finir par chanter avec toi, je te préviens.",
    20: "Vingt fois d'affilée, Hedi. Je me tais et j'écoute avec toi.",
}
LOOP_EVERY = 10                   # après 20 : une phrase toutes les 10 fois
LOOP_GAP = 10 * 60                # dans l'historique, deux écoutes du même morceau à moins de 10 min se suivent
LOOP_RECORD_MIN = 6               # en dessous, un « record » ne veut rien dire
FILE = Path(__file__).with_name("phospho_memory.json")
_lock = threading.Lock()
_mirror_random = SystemRandom()


def track_key(artist, title):
    a = wrapped.clean_artist(artist)[0]
    t = wrapped.clean_title(title, artist)[0]
    return wrapped._key(a) + "|" + wrapped._key(t)


def _playing_track(music):
    if music.get("playing") and music.get("artist") and music.get("title"):
        return {key: music[key] for key in ("artist", "title")}
    return None


def _follows(previous, current):
    end = previous.get("end") or previous["t"] + (previous.get("listened") or 0)
    return current["order"] == previous["order"] + 1 and -5 <= current["t"] - end <= TRACK_GAP


def _topics(text):
    common = {"phospho", "salut", "bonjour", "comment", "pourquoi", "encore", "vraiment",
              "quelle", "quelles", "quels", "morceau", "musique", "ecoute", "aujourd", "maintenant"}
    return set(re.findall(r"[a-z0-9]{5,}", wrapped._fold(text))) - common


def _mirror_slot(now):
    local = datetime.fromtimestamp(now)
    if local.hour not in MIRROR_HOURS or local.minute != local.hour:
        return None
    from karaoke_align import user_idle
    import phospho_humeur
    import phospho_voice

    idle = user_idle()
    if idle is None or idle >= MIRROR_IDLE_LIMIT or phospho_humeur.in_game():
        return None
    voice = phospho_voice.status()
    if voice["hidden"] or voice["phase"] != "repos":
        return None
    return local


def _calm():
    """Hedi est devant le PC, hors partie, et Phospho est visible et au repos."""
    from karaoke_align import user_idle
    import phospho_humeur
    import phospho_voice

    idle = user_idle()
    if idle is None or idle >= MIRROR_IDLE_LIMIT or phospho_humeur.in_game():
        return False
    voice = phospho_voice.status()
    return not voice["hidden"] and voice["phase"] == "repos"


def _concert_waiting(now):
    """Vrai si Phospho a une leçon de thérémine de la nuit à montrer (phospho_theremine.py)."""
    try:
        import phospho_theremine
        return phospho_theremine.attend(now)
    except Exception:
        return False


def _classement_waiting():
    """Vrai le dimanche soir si le classement de la semaine n'a été ni proposé ni vu, et que rien ne joue."""
    try:
        import music_playback
        import phospho_classement
        return phospho_classement.a_proposer(music_on=music_playback.music_on())
    except Exception:
        return False


def _chantier_a_dire():
    """La clé de ce que Phospho a fait cette nuit au labo et n'a pas encore montré (phospho_inventions), ou None."""
    try:
        import phospho_inventions
        said = phospho_inventions.view().get("dire")
        return said["cle"] if said else None
    except Exception:
        return None


def _pas_seul():
    """La pudeur (phospho_potes) : quelqu'un d'autre est devant l'écran avec Hedi."""
    try:
        import phospho_potes
        return phospho_potes.invite()
    except Exception:
        return False


def _retenir(quoi):
    try:
        import phospho_potes
        phospho_potes.retenir(quoi)
    except Exception:
        pass


def _menage_a_dire(now):
    """Vrai si Phospho a quelque chose à dire sur le ménage de l'appart (menage.py : la caméra du salon)."""
    try:
        import menage
        return menage.a_dire_maintenant(now)
    except Exception:
        return False


def _projet_a_demander(now):
    """Vrai si Phospho veut des nouvelles d'un projet que Hedi lui a raconté (phospho_carnet.py)."""
    try:
        import phospho_carnet
        return phospho_carnet.a_demander(now)
    except Exception:
        return False


def _retour_waiting(now):
    """Vrai si la phrase du retour de Hedi (phospho_vie) n'a pas encore été dite."""
    try:
        import phospho_vie
        return phospho_vie.retour(now) is not None
    except Exception:
        return False


def _carte_a_dire(now):
    """La phrase sur la puissance de la carte graphique (pc_health.Garde), ou None."""
    try:
        import pc_health
        return pc_health.alerte_carte(now)
    except Exception:
        return None


def _dire_haut(texte, humeur="calme"):
    """Il le dit aussi à voix haute, seulement si rien ne joue (sinon : la bulle seule, pour ne pas parler
    par-dessus ta musique). Briefing, ménage (15 décembre)."""
    try:
        import music_playback
        if music_playback.music_on() is True:
            return False
        import phospho_voice
        return phospho_voice.announce(texte, humeur=humeur)
    except Exception:
        return False


def _arrete(now):
    """L'arrêté du jour de la mairie de sa ville (ville.mairie), à la fin du briefing. "" sans arrêté."""
    try:
        import ville
        m = ville.mairie(now)
    except Exception:
        return ""
    phrase = " ".join(str(m.get("phrase") or "").split())
    if not phrase:
        return ""
    return f"À la mairie, l'arrêté numéro {m['numero']} : {phrase}" if m.get("numero") else f"À la mairie : {phrase}"


def _leds_or():
    """Les LED en or quelques secondes, comme pour le numéro 1 du classement (led_fans.effet)."""
    try:
        import led_fans
        led_fans.effet("or")
    except Exception:
        pass


def _quand(at, now):
    """« hier », « il y a 3 jours », « il y a 2 mois » : quand a eu lieu l'ancien record."""
    days = int((now - at) // DAY)
    if days < 1:
        return "aujourd'hui"
    if days == 1:
        return "hier"
    return "il y a " + _ago(days)


def _ago(days):
    """« 25 jours » → « 3 semaines » : depuis quand un morceau n'a pas été écouté."""
    if days < 14:
        return f"{days} jours"
    if days < 28:
        return f"{days // 7} semaines"
    return "un mois" if days < 60 else f"{days // 30} mois"


class Companion:
    def __init__(self, path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.data = {}
        self.previous = self.current = self.bet = None
        self.last_active = self.checked = 0
        self.last_position = None
        self.message = ""
        self.mood = None
        self.label = None
        self.until = 0
        self.serial = 0
        self.history = None
        self.exchange = None
        self.mirror_offer = None
        self.voice_reply = None
        self.lyric_occurrence = None
        self.lyric_bubble = None
        self.visible_lyric = None
        self.ms = None
        self.offer = None
        self.show = None
        self.last_offer = self.calm_checked = 0
        self.counts, self.last, self.names, self.artists, self.vids = Counter(), {}, {}, {}, {}
        self.artist_last = {}
        self.sequences = defaultdict(Counter)
        self.loop_key = None
        self.loop_n = 0
        self.loop_since = 0
        self.loops = []                       # séries passées du même morceau : (fois, clé, début, fin)

    def save(self):
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def say(self, text, now, mood=None, *, label=None, voice_ticket=None, seconds=7):
        self.exchange = None
        self.mirror_offer = None
        self.offer = None
        self.message = text
        self.mood = mood
        self.label = label
        self.serial = uuid4().hex
        self.until = now + seconds
        self.ms = round(seconds * 1000) if seconds != 7 else None
        if voice_ticket is not None and text:
            self.voice_reply = {"id": self.serial, "text": text, "mood": mood, "label": label,
                                "ticket": voice_ticket, "min_until": self.until,
                                "until": now + VOICE_TIMEOUT}

    def show_mirror(self, local, now):
        slot = local.strftime("%Y-%m-%d %H:%M")
        if (slot <= self.data.get("last_mirror", "") or now < self.until
                or (self.voice_reply and now < self.voice_reply["until"]) or self.likeable(now)):
            return
        day = local.date().isoformat()
        plan = self.data.get("mirror_plan", {})
        changed = plan.get("day") != day
        if changed:
            previous_hours = plan.get("hours")
            hours = sorted(_mirror_random.sample(MIRROR_HOURS, MIRROR_DAILY_COUNT))
            while hours == previous_hours:
                hours = sorted(_mirror_random.sample(MIRROR_HOURS, MIRROR_DAILY_COUNT))
            self.data["mirror_plan"] = plan = {"day": day, "hours": hours}
        chosen = local.hour in plan["hours"]
        if not (changed or chosen):
            return
        if chosen:
            self.data["last_mirror"] = slot
        try:
            self.save()
        except OSError as exc:
            print(f"[PHOSPHO] heure miroir non sauvegardée ({type(exc).__name__})", flush=True)
        if chosen:
            self.say(f"{local:%Hh%M} pile. On fait un vœu ?", now, "content", label="Heure miroir")
            self.mirror_offer = {"key": slot, "until": now + LIKE_WINDOW}

    def say_exchange(self, text, now, *, question, music, ticket, spoken, label):
        self.say(text, now, label=label, voice_ticket=ticket if spoken else None)
        self.exchange = {
            "id": self.serial, "ticket": ticket, "until": now + (VOICE_TIMEOUT if spoken else LIKE_WINDOW),
            "memory": {"question": question, "answer": text, "track": _playing_track(music), "at": now},
        }

    def finish_exchange(self, ticket, now):
        if self.voice_reply and self.voice_reply["ticket"] == ticket:
            self.voice_reply["until"] = max(now, self.voice_reply["min_until"])
        if self.exchange and self.exchange["ticket"] == ticket:
            self.exchange["until"] = now + LIKE_WINDOW

    # ── Ce que Phospho propose de lui-même ──
    def propose(self, text, now, track, event, key, thanks):
        """Une bulle à laquelle Hedi peut dire oui : un clic sur Phospho, ou « Phospho, vas-y »."""
        self.say(text, now, "content", seconds=OFFER_BUBBLE)
        self.offer = {"track": track, "event": event, "key": key, "thanks": thanks, "until": now + OFFER_WINDOW}
        self.last_offer = now

    def accept(self, now, quiet=False):
        """Hedi a dit oui : Phospho lance le morceau. Renvoie le morceau, ou None s'il n'y avait rien à accepter."""
        offer, self.offer = self.offer, None
        if not offer or now >= offer["until"]:
            return None
        if offer.get("show"):                      # il proposait de montrer quelque chose (son thérémine) : la page l'ouvre
            self.ask_show(offer["show"], now)
            return {"show": offer["show"], "titre": offer.get("titre") or "", "artiste": ""}
        track = offer["track"]
        request = self.data.get("request", {})
        if track.get("tk") and request.get("key") == track["tk"]:
            request.pop("key")                     # sinon « Ah, tu l'as remis pour moi ? » quand il démarre
            try:
                self.save()
            except OSError:
                pass
        import phospho_dj
        import phospho_humeur
        title = track["titre"]
        how = phospho_dj.launch(track, on_fail=lambda: speak(f"Je ne retrouve pas « {title} » sur YouTube.", "fatigue"))
        phospho_humeur.record(offer["event"], now, key=offer["key"])
        if not quiet:
            self.say(offer["thanks"] if how == "lancé" else f"Je te retrouve « {title} » sur YouTube.", now, "content")
        return {**track, "recherche": how != "lancé"}

    def autonomous(self, now):
        """Au calme : le briefing du premier lancement du jour, puis le spectacle de thérémine de la nuit, puis ce
        qu'il a vu de l'appart (le ménage), puis une proposition pendant une pause de musique."""
        import phospho_humeur
        day = phospho_humeur.day_at(now)
        briefing = self.data.get("briefing_day") != day
        pause = PAUSE_MIN <= now - self.last_active <= PAUSE_MAX and now - self.last_offer >= OFFER_GAP
        concert = not briefing and _concert_waiting(now)
        classement = not briefing and _classement_waiting()
        chantier = None
        if not briefing and now - self.calm_checked >= 3 and now - self.last_offer >= OFFER_GAP:
            chantier = _chantier_a_dire()
            if chantier == self.data.get("chantier_dit"):
                chantier = None                    # déjà proposé : la page le dira en ouvrant le labo
        menage_vu = (not briefing and now - self.calm_checked >= 3 and now - self.last_offer >= OFFER_GAP
                     and _menage_a_dire(now))
        carte = not briefing and now - self.calm_checked >= 3 and _carte_a_dire(now)
        projet = (not briefing and now - self.calm_checked >= 3 and now - self.last_offer >= OFFER_GAP
                  and _projet_a_demander(now))
        if _pas_seul():
            # La pudeur (phospho_potes) : devant ses invités, ni briefing, ni ménage, ni classement, ni son oublié
            if briefing or menage_vu:
                _retenir("menage" if menage_vu else "ecoutes")
            briefing = pause = classement = menage_vu = projet = False
        if (not (briefing or pause or concert or classement or chantier or menage_vu or carte or projet) or now < self.until
                or now - self.calm_checked < 3
                or (self.voice_reply and now < self.voice_reply["until"]) or self.likeable(now)):
            return
        self.calm_checked = now
        if not _calm():
            return
        if briefing:
            import phospho_journee
            self.data["briefing_day"] = day
            try:
                self.save()
            except OSError as exc:
                print(f"[PHOSPHO] briefing non noté ({type(exc).__name__})", flush=True)
            text = phospho_journee.briefing(now)
            if text:
                arrete = _arrete(now)
                if arrete:
                    text = f"{text} {arrete}"
                self.say(text, now, "content", label="Hier",
                         seconds=BRIEFING_BUBBLE + (ARRETE_BUBBLE if arrete else 0))
                _dire_haut(text[:len(text) - len(arrete)].strip() if arrete else text, "calme")
                if arrete:
                    _dire_haut(arrete, "calme")      # à part : une annonce est coupée à 200 lettres
            return
        if carte:
            self.carte(now)
            return
        if concert and self.concert(now):
            return
        if classement and now - self.last_offer >= OFFER_GAP:
            # Dimanche soir, rien ne joue : Phospho propose le classement de la semaine (phospho_classement)
            import phospho_classement
            self.say(phospho_classement.propose(), now, "content", seconds=OFFER_BUBBLE)
            self.offer = {"show": "classement", "titre": "le classement", "until": now + OFFER_WINDOW}
            self.last_offer = now
            return
        if chantier:
            # Il a avancé son invention cette nuit (phospho_inventions) : il propose d'aller voir le labo, une fois
            self.data["chantier_dit"] = chantier
            try:
                self.save()
            except OSError:
                pass
            self.say(CHANTIER_OFFER, now, "content", seconds=OFFER_BUBBLE)
            self.offer = {"show": "labo", "titre": "le labo", "until": now + OFFER_WINDOW}
            self.last_offer = now
            return
        if menage_vu and self.menage(now):
            return
        if projet and self.projet(now):
            return
        if pause and self.current in self.names:   # la pause suit un vrai morceau, pas une vidéo
            self.offer_track(now, day)

    def carte(self, now):
        """La carte graphique tire trop pour l'alimentation de 750 W (pc_health.Garde) : il le dit une fois,
        dans sa bulle et à voix haute (c'est le seul vrai risque pour le PC)."""
        try:
            import pc_health
            texte = pc_health.alerte_carte(now)
            if not texte:
                return False
            pc_health.alerte_carte_dite(now)
        except Exception as exc:
            print(f"[PHOSPHO] carte graphique indisponible ({type(exc).__name__})", flush=True)
            return False
        self.say(texte, now, "fatigue", label="Carte graphique", seconds=OFFER_BUBBLE)
        try:
            import phospho_voice
            phospho_voice.announce(texte, humeur="calme")
        except Exception:
            pass
        return True

    def projet(self, now):
        """Il demande où en est un projet que Hedi lui a raconté (phospho_carnet). Vrai s'il a parlé."""
        try:
            import phospho_carnet
            texte = phospho_carnet.demander(now)
        except Exception as exc:
            print(f"[PHOSPHO] carnet indisponible ({type(exc).__name__})", flush=True)
            return False
        if not texte:
            return False
        self.say(texte, now, "content", seconds=OFFER_BUBBLE)
        _dire_haut(texte, "calme")
        self.last_offer = now
        return True

    def menage(self, now):
        """Ce que Phospho a vu de l'appart avec la caméra du salon (menage.py) : une phrase dans sa bulle.
        Les LED passent en or quand Hedi a rangé un vrai bazar. Renvoie True s'il a parlé."""
        try:
            import menage
            dit = menage.parler(now)
        except Exception as exc:
            print(f"[PHOSPHO] ménage indisponible ({type(exc).__name__})", flush=True)
            return False
        if not dit:
            return False
        texte, humeur, lumieres = dit
        self.say(texte, now, humeur, label="Ménage", seconds=OFFER_BUBBLE)
        _dire_haut(texte, menage.voix_du_dernier())
        self.last_offer = now                      # pas de proposition de morceau juste après
        if lumieres:
            _leds_or()
        return True

    def concert(self, now):
        """Le spectacle du matin : ce que Phospho a appris cette nuit au thérémine (phospho_theremine.py).
        Pas de musique depuis 45 s : il joue tout de suite. Sinon il propose, et joue si Hedi clique sur lui ou dit
        « Phospho, vas-y ». Renvoie True s'il a fait quelque chose."""
        import phospho_theremine
        show = phospho_theremine.spectacle()
        if not show or (now - show["at"] < CONCERT_AFTER and _retour_waiting(now)):
            return False                           # rien à montrer, ou sa phrase du retour passe d'abord
        if now - self.last_active >= CONCERT_SILENCE:
            self.ask_show("theremine", now)
        elif now - self.last_offer >= OFFER_GAP:
            self.say(CONCERT_OFFER, now, "content", seconds=OFFER_BUBBLE)
            self.offer = {"show": "theremine", "titre": show["titre"], "until": now + OFFER_WINDOW}
            self.last_offer = now
        else:
            return False
        phospho_theremine.demande(now)
        return True

    def offer_track(self, now, day):
        """Le son oublié (une fois par semaine au plus), sinon son artiste du mois (une fois par jour au plus)."""
        request = self.data.get("request", {})
        if now - request.get("at", 0) >= FORGOTTEN_EVERY:
            asked = set(self.data.get("requested", []))
            old = [k for k in self.counts if k != self.current and k not in asked
                   and self.counts[k] >= FORGOTTEN_PLAYS and now - self.last[k] >= FORGOTTEN_DAYS * DAY]
            if old:
                key = max(old, key=lambda k: (self.counts[k], -self.last[k]))
                self.data["request"] = {"key": key, "at": now}
                self.data["requested"] = [*self.data.get("requested", []), key][-REQUESTED_KEPT:]
                self.save()
                title, artist = self.names[key], self.artists.get(key) or ""
                track = {"tk": key, "titre": title, "artiste": artist, "vid": self.vids.get(key)}
                since = _ago(int((now - self.last[key]) // DAY))
                self.propose(f"Ça fait {since} qu'on n'a pas écouté « {title} »" + (f" de {artist}" if artist else "")
                             + ". Je le remets ? Clique sur moi.", now, track, "retrouvailles", key,
                             f"« {title} », ça faisait longtemps.")
                return
        if self.data.get("asked_day") == day:
            return
        self.data["asked_day"] = day                # une seule tentative par jour, qu'elle aboutisse ou non
        self.save()
        import phospho_dj
        import phospho_gouts
        import phospho_humeur
        favorite = (phospho_gouts.snapshot(now) or {}).get("artiste_du_mois") or {}
        ak = favorite.get("ak")
        if not ak or (self.current or "").startswith(ak + "|"):
            return
        if ak in self.artist_last and phospho_humeur.day_at(self.artist_last[ak]) == day:
            return                                  # déjà passé aujourd'hui : il n'a rien à réclamer
        track = phospho_dj.find(favorite.get("artist") or "")
        if not track or wrapped._key(track["artiste"]) != ak:
            return
        self.propose(f"Hedi, tu me mets du {track['artiste']} ? Clique sur moi pour dire oui.", now, track,
                     "demande", day, f"Merci Hedi ! « {track['titre']} », c'est parti.")

    def ask_show(self, what, now):
        self.show = {"id": uuid4().hex, "what": what, "until": now + SHOW_WINDOW}

    def likeable(self, now):
        if self.offer:
            if now < self.offer["until"]:
                return self.serial
            self.offer = None
        if self.mirror_offer:
            if now < self.mirror_offer["until"]:
                return self.serial
            self.mirror_offer = None
        if self.exchange and now >= self.exchange["until"]:
            self.exchange = None
        return self.exchange["id"] if self.exchange else None

    def like(self, reply_id, now):
        if not isinstance(reply_id, str) or not reply_id or reply_id != self.likeable(now):
            return False
        if self.offer:
            return self.accept(now) is not None
        if self.mirror_offer:
            import phospho_humeur
            key = self.mirror_offer["key"]
            self.mirror_offer = None
            return phospho_humeur.record("heure_miroir", now, key=key)
        previous = self.data.get("liked_exchanges", [])
        self.data["liked_exchanges"] = [*previous, self.exchange["memory"]][-MAX_EXCHANGES:]
        try:
            self.save()
        except OSError:
            self.data["liked_exchanges"] = previous
            raise
        self.exchange = None
        return True

    def related_exchange(self, question, music, now):
        topics = _topics(question)
        track = _playing_track(music)
        for exchange in reversed(self.data.get("liked_exchanges", [])):
            if now - exchange["at"] < DAY:
                continue
            shared = topics & _topics(exchange["question"] + " " + exchange["answer"])
            if len(shared) >= 2 or (shared and track is not None and track == exchange["track"]):
                return exchange.copy()
        return None

    def learn(self, artist, title, line, now):
        self.data.setdefault("jokes", {})[track_key(artist, title)] = line
        self.save()
        self.say("Celle-là, je la garde.", now)

    def update_saved_lyric(self, state):
        if not state or not state.get("has_sync"):
            self.lyric_occurrence = None
            self.lyric_bubble = None
            return None
        position = state.get("position")
        if position is None:
            self.lyric_occurrence = None
            self.lyric_bubble = None
            return None

        idx = state["current_idx"]
        lines = state["lines"]
        start, text = lines[idx] if 0 <= idx < len(lines) else (None, "")
        if start is None or not text or position < start:
            self.lyric_occurrence = None
            self.lyric_bubble = None
            return None

        occurrence = (state["artist"], state["title"], idx, start, text)
        if not state.get("playing"):
            if occurrence != self.lyric_occurrence:
                self.lyric_occurrence = None
                self.lyric_bubble = None
            return None

        if occurrence != self.lyric_occurrence:
            self.lyric_occurrence = occurrence
            self.lyric_bubble = None
            saved = self.data.get("jokes", {}).get(track_key(state["artist"], state["title"]))
            if text == saved and position - start <= LYRIC_START_WINDOW:
                self.lyric_bubble = {"id": uuid4().hex, "text": text}

        if self.lyric_bubble:
            karaoke = state.get("karaoke") or {}
            end = karaoke.get("end")
            if end is None and idx == len(lines) - 1:
                end = start + FINAL_LYRIC_DURATION
            if end is not None and position >= end:
                self.lyric_bubble = None
        return self.lyric_bubble

    def index(self):
        history = wrapped.load_history()
        if self.history is history:
            return
        self.history = history
        self.counts, self.last, self.names, self.artists, self.vids = Counter(), {}, {}, {}, {}
        self.artist_last = {}
        self.sequences = defaultdict(Counter)
        self.loops = []
        before = previous = None
        run = None
        rows = wrapped._prepare({**row, "order": i} for i, row in enumerate(history))
        for row in rows:
            end = row.get("end") or row["t"] + (row.get("listened") or 0)
            if run and run[1] == row["tk"] and row["t"] - run[3] <= LOOP_GAP:
                run[0] += 1
                run[3] = end
            else:
                if run and run[0] >= 2:
                    self.loops.append(tuple(run))
                run = [1, row["tk"], row["t"], end]
            key = row["tk"]
            self.names[key] = row["ti"]
            self.artists[key] = row["a"]
            self.artist_last[row["ak"]] = row["t"]
            if VID_RE.match(str(row.get("vid") or "")):
                self.vids[key] = row["vid"]
            self.counts[key] += 1
            self.last[key] = row["t"]
            if before and _follows(before, previous) and _follows(previous, row):
                self.sequences[before["tk"], previous["tk"]][key] += 1
            before, previous = previous, row
        if run and run[0] >= 2:
            self.loops.append(tuple(run))

    def loop_line(self, key, now, title=""):
        """La phrase de Phospho pour la n-ième écoute d'affilée du même morceau, ou "" (rien à dire).
        Le record vient de l'historique, sans la série en cours (elle y est déjà en partie)."""
        n = self.loop_n
        title = self.names.get(key) or title or "ce morceau"
        old = [run for run in self.loops if run[3] < self.loop_since - 60]
        best = max(old, key=lambda run: (run[0], run[3]), default=None)
        if best and best[0] >= LOOP_RECORD_MIN:
            count, best_key, start, _end = best
            if n == best[0] + 1:
                _leds_or()
                if best_key == key:
                    return f"Record battu, Hedi ! {n} fois d'affilée. L'ancien record, c'était déjà lui : {count} fois."
                return (f"Record battu, Hedi ! {n} fois d'affilée. L'ancien : {count} fois "
                        f"« {self.names.get(best_key, '?')} », {_quand(start, now)}.")
            if n == count - 2 and n >= 4:
                return (f"Encore deux et tu bats ton record : {count} fois "
                        f"« {self.names.get(best_key, '?')} » d'affilée. On y va ?")
        if n in LOOP_LINES:
            return LOOP_LINES[n].format(titre=title)
        if n > 20 and n % LOOP_EVERY == 0:
            return f"{n} fois. J'arrête de compter. Non, je compte encore."
        return ""

    def update(self, d, now):
        gap = now - self.last_active
        if gap > TRACK_GAP:
            self.previous = self.bet = self.last_position = None
        if gap > wrapped.SESSION_GAP:
            self.current = None
        if not d.get("playing") or not d.get("artist") or not d.get("title"):
            return
        self.last_active = now
        key = track_key(d["artist"], d["title"])
        pos = d.get("raw_position")
        if pos is None:
            pos = d.get("position")
        duration = d.get("duration") or 0
        restarted = (key == self.current and self.last_position is not None
                     and pos is not None and 0 <= pos <= BET_WINDOW
                     and duration > 2 * BET_WINDOW and self.last_position > pos + BET_WINDOW
                     and -1 <= duration - self.last_position <= BET_WINDOW)
        self.last_position = pos
        if key != self.current or restarted:
            self.index()
            self.previous, self.current = self.current if gap <= TRACK_GAP else None, key
            if restarted and key == self.loop_key:
                self.loop_n += 1
            else:
                self.loop_key, self.loop_n, self.loop_since = key, 1, now
            request = self.data.get("request", {})
            message = ""
            if self.bet:
                correct = self.bet == key
                self.data["bets"] = self.data.get("bets", 0) + 1
                self.data["wins"] = self.data.get("wins", 0) + int(correct)
                message = ("Je le savais !" if correct else "Raté…") + f' {self.data["wins"]}/{self.data["bets"]}.'
                self.bet = None
                self.save()
                import phospho_humeur
                phospho_humeur.record("pari_gagne" if correct else "pari_perdu", now)
            if key == request.get("key") and now - request["at"] < 3600:
                message = "Ah, tu l’as remis pour moi ?"
                request.pop("key")
                self.save()
            if restarted and not message:
                message = self.loop_line(key, now, wrapped.clean_title(d["title"], d["artist"])[0])
            joke = self.data.get("jokes", {}).get(key)
            if joke and not message:
                message = joke
            # Le morceau oublié n'est plus demandé ici, en plein changement de morceau : Phospho le propose
            # pendant une pause et le lance lui-même si Hedi dit oui (offer_track).
            if message:
                self.say(message, now)
        if (self.bet or self.previous is None or pos is None or pos < 0
                or not 1 <= duration - pos <= BET_WINDOW):
            return
        counts = self.sequences.get((self.previous, key))
        if counts:
            candidate, hits = counts.most_common(1)[0]
            if hits >= 3 and hits * 4 >= 3 * counts.total():
                self.bet = candidate
                self.say(f'Je parie sur « {self.names[self.bet]} » après.', now)


_companion = None


def _get_companion():
    global _companion
    if _companion is None:
        _companion = Companion(FILE)
    return _companion


def speak(text, mood=None, *, label=None, voice_ticket=None, seconds=7):
    with _lock:
        _get_companion().say(text, time.time(), mood, label=label, voice_ticket=voice_ticket, seconds=seconds)


def speak_exchange(text, *, question, music, ticket, spoken, label=None):
    with _lock:
        _get_companion().say_exchange(text, time.time(), question=question, music=music, ticket=ticket,
                                      spoken=spoken, label=label)


def finish_exchange(ticket):
    with _lock:
        if _companion is not None:
            _companion.finish_exchange(ticket, time.time())


def couper_bulle(ticket):
    """Hedi a arrêté Phospho d'un clic : la bulle de cette réponse se ferme tout de suite."""
    with _lock:
        if _companion is not None and _companion.voice_reply and _companion.voice_reply["ticket"] == ticket:
            _companion.voice_reply = None
            _companion.until = time.time()


def couper_annonce():
    """Hedi a fait taire Phospho d'un clic pendant une annonce : sa bulle se ferme aussi."""
    with _lock:
        if _companion is not None:
            _companion.until = time.time()


def like(reply_id):
    with _lock:
        return _companion is not None and _companion.like(reply_id, time.time())


def accept():
    """« Phospho, vas-y » : Hedi accepte à la voix ce que Phospho vient de proposer. Le morceau lancé, ou None."""
    with _lock:
        return _companion.accept(time.time(), quiet=True) if _companion is not None else None


def show(what):
    """Demande à la page d'ouvrir quelque chose (« generique », « theremine ») à son prochain passage."""
    with _lock:
        _get_companion().ask_show(what, time.time())


def related_exchange(question, music):
    with _lock:
        return _get_companion().related_exchange(question, music, time.time())


def update_saved_lyric(state):
    with _lock:
        pet = _get_companion()
        pet.visible_lyric = pet.update_saved_lyric(state)
        return pet.visible_lyric


def saved_lyric():
    with _lock:
        return _get_companion().visible_lyric


def state(read_music, lesson=None, *, allow_mirror=False):
    now = time.time()
    mirror = _mirror_slot(now) if allow_mirror else None
    with _lock:
        pet = _get_companion()
        if lesson is not None or now - pet.checked >= 0.75:
            d = read_music()
            pet.update(d, now)
            pet.checked = now
            if lesson is not None:
                line = lesson.get("line")
                lines = [d.get("current_line"), *d.get("before", []), *d.get("after", [])]
                if (not isinstance(line, str) or not line.strip() or line not in lines
                        or not d.get("title") or (lesson.get("title"), lesson.get("artist"))
                        != (d.get("title"), d.get("artist"))):
                    raise ValueError("La ligne a changé, reclique sur la parole.")
                pet.learn(d["artist"], d["title"], line, now)
        if mirror:
            pet.show_mirror(mirror, now)
        if allow_mirror:
            pet.autonomous(now)
        active = now < pet.until
        message = {"id": pet.serial, "text": pet.message if active else "",
                   "mood": pet.mood if active else None, "label": pet.label if active else None}
        if active and pet.ms:
            message["ms"] = pet.ms
        voice_reply = pet.voice_reply
        if voice_reply and now < voice_reply["until"]:
            message = {key: voice_reply[key] for key in ("id", "text", "mood", "label")}
            message["voice_ms"] = max(1, round((voice_reply["until"] - now) * 1000))
        shown = pet.show if pet.show and now < pet.show["until"] else None
        return {**message, "like_id": pet.likeable(now),
                "show": {"id": shown["id"], "what": shown["what"]} if shown else None,
                "wins": pet.data.get("wins", 0), "bets": pet.data.get("bets", 0)}

