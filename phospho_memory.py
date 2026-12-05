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

    def save(self):
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def say(self, text, now, mood=None, *, label=None, voice_ticket=None):
        self.exchange = None
        self.mirror_offer = None
        self.message = text
        self.mood = mood
        self.label = label
        self.serial = uuid4().hex
        self.until = now + 7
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

    def likeable(self, now):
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
        self.counts, self.last, self.names = Counter(), {}, {}
        self.sequences = defaultdict(Counter)
        before = previous = None
        rows = wrapped._prepare({**row, "order": i} for i, row in enumerate(history))
        for row in rows:
            key = row["tk"]
            self.names[key] = row["ti"]
            self.counts[key] += 1
            self.last[key] = row["t"]
            if before and _follows(before, previous) and _follows(previous, row):
                self.sequences[before["tk"], previous["tk"]][key] += 1
            before, previous = previous, row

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
            joke = self.data.get("jokes", {}).get(key)
            if joke and not message:
                message = joke
            if not message and key in self.names and now - request.get("at", 0) >= 7 * DAY:
                candidates = [k for k in self.counts if k != key and self.counts[k] >= 3
                              and now - self.last[k] >= 14 * DAY]
                if candidates:
                    favorite = max(candidates, key=self.counts.get)
                    self.data["request"] = {"key": favorite, "at": now}
                    self.save()
                    message = f'On remet « {self.names[favorite]} » un jour ?'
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


def speak(text, mood=None, *, label=None, voice_ticket=None):
    with _lock:
        _get_companion().say(text, time.time(), mood, label=label, voice_ticket=voice_ticket)


def speak_exchange(text, *, question, music, ticket, spoken, label=None):
    with _lock:
        _get_companion().say_exchange(text, time.time(), question=question, music=music, ticket=ticket,
                                      spoken=spoken, label=label)


def finish_exchange(ticket):
    with _lock:
        if _companion is not None:
            _companion.finish_exchange(ticket, time.time())


def like(reply_id):
    with _lock:
        return _companion is not None and _companion.like(reply_id, time.time())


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
        active = now < pet.until
        message = {"id": pet.serial, "text": pet.message if active else "",
                   "mood": pet.mood if active else None, "label": pet.label if active else None}
        voice_reply = pet.voice_reply
        if voice_reply and now < voice_reply["until"]:
            message = {key: voice_reply[key] for key in ("id", "text", "mood", "label")}
            message["voice_ms"] = max(1, round((voice_reply["until"] - now) * 1000))
        return {**message, "like_id": pet.likeable(now),
                "wins": pet.data.get("wins", 0), "bets": pet.data.get("bets", 0)}

