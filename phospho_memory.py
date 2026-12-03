"""Petits souvenirs musicaux partagés entre le dashboard et le bureau."""
import json
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

import wrapped

DAY = 86400
FILE = Path(__file__).with_name("phospho_memory.json")
_lock = threading.Lock()


def track_key(artist, title):
    a = wrapped.clean_artist(artist)[0]
    t = wrapped.clean_title(title, artist)[0]
    return wrapped._key(a) + "|" + wrapped._key(t)


class Companion:
    def __init__(self, path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.data = {}
        self.current = self.bet = None
        self.last_active = self.checked = 0
        self.message = ""
        self.mood = None
        self.label = None
        self.until = 0
        self.serial = 0
        self.history = None

    def save(self):
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def say(self, text, now, mood=None, *, label=None):
        self.message = text
        self.mood = mood
        self.label = label
        self.serial = str(time.time_ns())
        self.until = now + 7

    def learn(self, artist, title, line, now):
        self.data.setdefault("jokes", {})[track_key(artist, title)] = line
        self.save()
        self.say("Celle-là, je la garde.", now)

    def index(self):
        history = wrapped.load_history()
        if self.history is history:
            return
        self.history = history
        self.counts, self.last, self.names = Counter(), {}, {}
        self.pairs = defaultdict(Counter)
        previous = None
        for row in wrapped._prepare(history):
            key = row["tk"]
            self.names[key] = row["ti"]
            self.counts[key] += 1
            self.last[key] = row["t"]
            if previous and previous["tk"] != key and 0 <= row["t"] - previous["t"] <= (
                    previous.get("listened", 0) + wrapped.SESSION_GAP):
                self.pairs[previous["tk"]][key] += 1
            previous = row

    def update(self, d, now):
        if now - self.last_active > wrapped.SESSION_GAP:
            self.current = self.bet = None
        if not d.get("playing") or not d.get("artist") or not d.get("title"):
            return
        self.last_active = now
        key = track_key(d["artist"], d["title"])
        if key != self.current:
            self.index()
            self.current = key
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
        pos = d.get("raw_position") if d.get("raw_position") is not None else d.get("position")
        if self.bet or pos is None or not 1 <= (d.get("duration") or 0) - pos <= 9:
            return
        top = self.pairs.get(key, Counter()).most_common(2)
        if top and top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
            self.bet = top[0][0]
            self.say(f'Je parie sur « {self.names[self.bet]} » après.', now)


_companion = None


def speak(text, mood=None, *, label=None):
    global _companion
    with _lock:
        if _companion is None:
            _companion = Companion(FILE)
        _companion.say(text, time.time(), mood, label=label)


def state(read_music, lesson=None):
    global _companion
    with _lock:
        if _companion is None:
            _companion = Companion(FILE)
        pet = _companion
        now = time.time()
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
        active = now < pet.until
        return {"id": pet.serial, "text": pet.message if active else "",
                "mood": pet.mood if active else None, "label": pet.label if active else None, "wins": pet.data.get("wins", 0), "bets": pet.data.get("bets", 0)}

