"""Humeur persistante de Phospho et petits événements qui la font bouger."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import threading
import time

FILE = Path(__file__).with_name("phospho_humeur.json")
BASE = 55
DECAY_PER_HOUR = 3
SESSION_BREAK = 10 * 60
SESSION_LIMIT = 2 * 3600
DANCE_COOLDOWN = 15 * 60
EVENTS = {
    # points, nombre maximal par jour, raison par défaut
    "victoire": (8, None, "une victoire"),
    "defaite": (-6, 3, "une défaite"),
    "ace": (5, None, "un ace"),
    "clutch": (5, None, "un clutch gagné"),
    "montee": (15, None, "une montée de rang"),
    "descente": (-8, None, "une descente de rang"),
    "caresse": (2, 5, "une caresse"),
    "compliment": (3, None, "un compliment"),
    "heure_miroir": (1, None, "une heure miroir partagée"),
    "danse": (1, None, "une danse"),
    "chouchou": (3, 2, "mon morceau chouchou"),
    "decouverte": (2, 3, "une découverte musicale"),
    "pari_gagne": (6, None, "un pari gagné"),
    "pari_perdu": (-1, None, "un pari perdu"),
    "chaleur": (-3, 1, "le PC a chauffé"),
    "jeu_long": (-4, 1, "deux heures de jeu sans pause"),
    "nuit": (-2, None, "le PC encore actif cette nuit"),
    "demande": (4, 1, "tu as mis mon artiste quand je l'ai demandé"),
    "retrouvailles": (3, None, "un vieux morceau retrouvé"),
}
FACES = {"rayonnant": "kiffe", "content": "content", "normal": "neutre",
         "maussade": "ennui", "ronchon": "boude"}
VOICE_SPEED = {"rayonnant": 0.92, "ronchon": 1.1}
LEVELS = ((25, "ronchon"), (45, "maussade"), (65, "normal"), (85, "content"), (101, "rayonnant"))


def day_at(now):
    local = datetime.fromtimestamp(now)
    return (local.date() - timedelta(days=local.hour < 5)).isoformat()


def _day_start(day):
    return datetime.fromisoformat(day).replace(hour=5).timestamp()


def _toward_base(score, seconds):
    gap = abs(score - BASE)
    remaining = max(0, gap - DECAY_PER_HOUR * max(0, seconds) / 3600)
    return BASE + remaining if score >= BASE else BASE - remaining


def _level(points):
    return next(label for bound, label in LEVELS if points < bound)


class Mood:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict) or not {"day", "at", "score", "events"} <= self.data.keys():
                self.data = {}
        except (OSError, ValueError):
            self.data = {}
        self.game_started = self.last_game = None
        self.save_problem = False
        self.logged_level = None

    def _report(self, score, delta=0, reason=None):
        points = round(score)
        level = _level(points)
        if delta:
            print(f"[PHOSPHO] mood {delta:+g} · {level} · {points}/100 · {reason}", flush=True)
        elif level != self.logged_level:
            print(f"[PHOSPHO] mood {level} · {points}/100", flush=True)
        self.logged_level = level

    def _save(self):
        tmp = self.path.with_suffix(".json.tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        except OSError as exc:
            if not self.save_problem:
                print(f"[Phospho] humeur non sauvegardée ({type(exc).__name__})", flush=True)
            self.save_problem = True
        else:
            self.save_problem = False

    def _roll(self, now):
        data = self.data
        today = day_at(now)
        if data and data["day"] >= today:
            return False
        start = _day_start(today)
        score = BASE
        rank = data.get("rank")
        if data:
            elapsed_days = (datetime.fromisoformat(today) - datetime.fromisoformat(data["day"])).days
            if elapsed_days == 1:
                last = _toward_base(data["score"], start - data["at"])
                score += 0.2 * (last - BASE)
        self.data = {"day": today, "at": start, "score": score, "events": [], "rank": rank}
        return True

    def _apply(self, event, now, reason=None, key=None):
        effect, limit, default = EVENTS[event]
        data = self.data
        events = data["events"]
        same = [row for row in events if row["event"] == event]
        if limit is not None and len(same) >= limit:
            return False
        if key is not None and any(row.get("key") == key for row in same):
            return False
        gap = {"caresse": 20, "chouchou": 60, "danse": DANCE_COOLDOWN}.get(event, 0)
        if gap and same and now - same[-1]["at"] < gap:
            return False
        now = max(data["at"], now)
        score = _toward_base(data["score"], now - data["at"])
        if event == "defaite":
            effect = max(effect, min(0, 25 - score))
        result = max(0, min(100, score + effect))
        delta = round(result - score, 1)
        why = reason or default
        data.update(at=now, score=result)
        events.append({"event": event, "key": key, "at": now, "points": effect, "reason": why})
        if delta:
            self._report(result, delta, why)
        return True

    def record(self, event, now, reason=None, key=None):
        with self.lock:
            changed = self._roll(now)
            applied = self._apply(event, now, reason, key)
            if changed or applied:
                self._save()
            return applied

    def snapshot(self, now, *, summary=False, persist=True):
        with self.lock:
            if self._roll(now) and persist:
                self._save()
            data = self.data
            score = round(_toward_base(data["score"], now - data["at"]))
            level = _level(score)
            events = sorted(data["events"], key=lambda row: (abs(row["points"]), row["at"]), reverse=True)
            reasons = list(dict.fromkeys(row["reason"] for row in events if row["points"]))[:3]
            out = {"score": score, "niveau": level, "raisons": reasons}
            if summary:
                out["victoires"] = sum(row["event"] == "victoire" for row in events)
            return out

    def observe(self, now, matches, rank, recap, in_game, hot, active):
        with self.lock:
            changed = self._roll(now)
            if in_game:
                if self.last_game is None or now - self.last_game >= SESSION_BREAK:
                    self.game_started = now
                self.last_game = now
                if now - self.game_started >= SESSION_LIMIT:
                    changed |= self._apply("jeu_long", now)
            if hot:
                changed |= self._apply("chaleur", now)
            hour = time.localtime(now).tm_hour
            if active and 1 <= hour < 5:
                changed |= self._apply("nuit", now, key=str(hour))

            if not in_game:
                for match in reversed(matches):
                    ended = _match_end(match, recap)
                    if ended is None or ended > now or day_at(ended) != self.data["day"]:
                        continue
                    key = str(match.get("match_id") or "")
                    if not key:
                        continue
                    map_name = match.get("map")
                    # victoire / défaite : seulement en compétition
                    event = {"win": "victoire", "loss": "defaite"}.get(match.get("result")) if _is_comp(match) else None
                    if event:
                        reason = EVENTS[event][2] + (" sur " + map_name if map_name else "")
                        changed |= self._apply(event, ended, reason, key)
                    details = recap.get("me") if recap and str(recap.get("match_id")) == key else None
                    stats = details or match
                    for i in range((stats.get("multis") or {}).get("ACE") or 0):
                        changed |= self._apply("ace", ended, key=f"{key}:{i}")
                    for i, clutch in enumerate(stats.get("clutches") or []):
                        changed |= self._apply("clutch", ended, key=f"{key}:{clutch.get('round', i)}")
                tier = rank.get("tier_id")
                if type(tier) is int and tier >= 3 and tier != self.data.get("rank"):
                    before = self.data.get("rank")
                    self.data["rank"] = tier
                    changed = True
                    if before is not None:
                        event = "montee" if tier > before else "descente"
                        reason = EVENTS[event][2]
                        if rank.get("tier"):
                            reason += " (" + rank["tier"] + ")"
                        self._apply(event, now, reason)
            if changed:
                self._save()
            self._report(_toward_base(self.data["score"], now - self.data["at"]))


def _is_comp(match):
    return str(match.get("mode") or match.get("queue_id") or "").strip().lower() in ("compétition", "competitive")


def _match_end(match, recap):
    raw = match.get("started_at")
    if not isinstance(raw, str) or not raw:
        return None
    try:
        start = datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    recent = recap.get("duration_s") if recap and recap.get("match_id") == match.get("match_id") else None
    return start + (recent or match.get("duration_s") or 0)


_instance = None
_instance_lock = threading.Lock()


def _instance_for_file():
    global _instance
    with _instance_lock:
        if _instance is None or _instance.path != FILE:
            _instance = Mood(FILE)
        return _instance


def snapshot(now=None, *, summary=False, persist=True):
    store = _instance_for_file() if persist else Mood(FILE)
    return store.snapshot(time.time() if now is None else now, summary=summary, persist=persist)


def record(event, now=None, reason=None, key=None):
    if event not in EVENTS:
        return False
    return _instance_for_file().record(event, time.time() if now is None else now, reason, key)


def in_game():
    try:
        import valorant_source
        with valorant_source._lock:
            return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")
    except (ImportError, AttributeError, KeyError):
        return False


def voice_speed():
    if in_game():
        return 1.0
    return VOICE_SPEED.get(snapshot()["niveau"], 1.0)


def observe(now, matches):
    import pc_health
    import valorant_source
    with valorant_source._lock:
        rank = dict(valorant_source._state.get("rank") or {})
        recap = valorant_source._state.get("recap")
        # Fausse partie (Ctrl+Alt+G) : ne compte pas comme du jeu pour l'humeur
        playing = valorant_source._state["live"].get("state") == "INGAME" and not valorant_source.fake_game()
    active = playing
    if 1 <= time.localtime(now).tm_hour < 5 and not active:
        from karaoke_align import user_idle
        idle = user_idle()
        active = idle is not None and idle < 10 * 60
    _instance_for_file().observe(now, matches, rank, recap, playing, pc_health.mood_heat(now), active)
