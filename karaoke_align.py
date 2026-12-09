"""File locale et validation des minutages avant leur entrée dans le cache."""
from collections import Counter
import hashlib
import json
import math
import re
import threading
import time
import uuid

import karaoke
from windows_input import user_idle

_lock = threading.Lock()
_active = None
_startup_deadline = None
_status = {"etat": "estimé", "en_file": 0}
WEEK = 7 * 86400
DAY = 86400


def signature(lines):
    return hashlib.sha256(json.dumps(lines, ensure_ascii=False).encode()).hexdigest()


def clean(raw):
    return " ".join(karaoke.strip_tags(raw).split())


VALIDATION = 6          # version des règles : un rejet plus ancien est retenté une fois
MIN_FIT_LINES = 4       # en dessous, impossible de mesurer un décalage d'ensemble fiable
MAX_DURATION = 600      # s : au-delà, ce n'est pas un morceau (vidéo, émission) : jamais aligné, la carte graphique y passerait une heure
IDLE_BACKLOG = 300      # s sans clavier ni souris avant de rattraper l'historique (le morceau en cours, lui, passe toujours)


INLIER = 1.25           # écart toléré (s) entre une ligne recalée et l'heure LRC
MAX_SHIFT = 30.0        # écart toléré avec le décalage déjà réglé pour ce morceau
OVERLAP = 0.15          # chevauchement entre deux mots corrigé sans rejeter la ligne
TAIL = 0.5              # mot qui dépasse un peu la fin de l'audio : ramené à la fin


def _clean_line(words, spans, duration):
    """Mots d'une ligne remis en ordre, ou None si la ligne est inutilisable.

    Renvoie (mots, complète). Les petits chevauchements et un léger dépassement de la fin
    sont corrigés ; un mot hors de l'audio ou en arrière rejette seulement cette ligne."""
    if len(words) != len(spans):
        return None
    fixed, previous, complete = [], 0.0, True
    for (cs, ce, t0, t1), span in zip(words, spans):
        if (cs, ce) != span:
            return None
        try:
            t0, t1 = float(t0), float(t1)
        except (TypeError, ValueError):
            return None
        if not (math.isfinite(t0) and math.isfinite(t1)):
            return None
        if 0 < previous - t0 <= OVERLAP:
            t0 = previous
        if t1 > duration and t1 - duration <= TAIL:
            t1 = duration
        t0 = min(t0, t1) if t0 > t1 and t0 - t1 <= OVERLAP else t0
        if not 0 <= previous <= t0 <= t1 <= duration:
            return None
        if t0 == t1:
            complete = False
        fixed.append([cs, ce, t0, t1])
        previous = t1
    return fixed, complete


def _fit(pairs, prior=(1.0, 0.0)):
    """Relation entre l'heure de l'audio aligné et l'heure LRC : lrc = a * audio + b.

    pairs : [(n° de ligne, début aligné, début LRC)].
    prior : la relation déjà réglée pour ce morceau (décalage et vitesse de lyrics_source), essayée d'abord.
    Sinon : décalage constant (médiane), puis petite différence de vitesse (±5 %).
    Renvoie (a, b, lignes qui suivent la relation)."""
    def inside(a, b):
        return sum(abs(lrc - (a * al + b)) < INLIER for _, al, lrc in pairs)

    best = prior
    if len(pairs) >= MIN_FIT_LINES and inside(*prior) < 0.8 * len(pairs):
        tries = []
        deltas = sorted(lrc - prior[0] * al for _, al, lrc in pairs)
        tries.append((prior[0], deltas[len(deltas) // 2]))
        slopes = sorted((l2 - l1) / (a2 - a1) for k, (_, a1, l1) in enumerate(pairs)
                        for (_, a2, l2) in pairs[k + 1:] if a2 - a1 > 5)
        if slopes:
            slope = slopes[len(slopes) // 2]
            if 0.95 <= slope / prior[0] <= 1.05:
                rest = sorted(lrc - slope * al for _, al, lrc in pairs)
                tries.append((slope, rest[len(rest) // 2]))
        for a, b in tries:
            if abs(b - prior[1]) <= MAX_SHIFT and inside(a, b) > inside(*best):
                best = (a, b)
    a, b = best
    keep = {i for i, al, lrc in pairs if abs(lrc - (a * al + b)) < INLIER}
    return a, b, keep


def validate(job, result):
    duration = float(result["duration"])
    if not math.isfinite(duration) or abs(duration - job["duration"]) > 2:
        raise ValueError("Durée différente")
    line_count = 0
    lines = {}
    pairs = []
    for i, (start, raw) in enumerate(job["lines"]):
        text = clean(raw)
        spans = [m.span() for m in re.finditer(r"\S+", text)]
        if not spans:
            continue
        line_count += 1
        got = _clean_line(result["lines"].get(str(i), []), spans, duration)
        if got is None:
            continue                                     # cette ligne garde le minutage estimé
        words, complete = got
        lines[i] = (words, complete)
        if start is not None:
            pairs.append((i, words[0][2], float(start)))
    if not line_count:
        raise ValueError("Aucune ligne à aligner")
    # Réglages d'affichage de ce morceau : audio = lrc × speed + offset, donc lrc = audio / speed - offset / speed
    speed = float(job.get("speed") or 1.0)
    prior = (1.0 / speed, -float(job.get("offset") or 0.0) / speed)
    a, b, keep = _fit(pairs, prior)
    offsets = [(i + 1, (a * al + b) - lrc) for i, al, lrc in pairs if i not in keep]
    # Chaque ligne est alignée dans sa propre fenêtre : une ligne ratée (chœurs, ad-libs) ne dit rien des
    # autres. On ne rejette le morceau que si moins de 60 % des lignes collent (autre version, remix).
    if len(offsets) * 5 > len(pairs) * 2 and len(pairs) >= 1:
        line, delta = max(offsets, key=lambda item: abs(item[1]))
        raise ValueError(f"{len(offsets)}/{len(pairs)} lignes décalées de 1,25 s ou plus ; "
                         f"écart maximal ligne {line} : {delta:+.2f} s")
    checked, total, realistic = {}, 0, 0
    for i in sorted(keep):
        words, complete = lines[i]
        total += len(words)
        ok = sum(0.05 <= t1 - t0 <= 3 for _, _, t0, t1 in words)
        realistic += ok
        # Une ligne incomplète ou avec des mots improbables (mots que l'alignement n'a pas trouvés, entassés
        # en fin de fenêtre) garde le minutage habituel dans karaoke.for_line.
        if complete and ok >= 0.8 * len(words):
            checked[str(i)] = [[cs, ce, round(max(0.0, a * t0 + b), 3), round(max(0.0, a * t1 + b), 3)]
                               for cs, ce, t0, t1 in words]
    if not checked or not total:
        raise ValueError("Trop de durées improbables")
    if len(checked) * 2 < line_count:
        raise ValueError(f"Trop peu de lignes alignées ({len(checked)}/{line_count})")
    return {"v": 2, "sig": job["sig"], "at": time.time(), "source": str(result["source"])[:200],
            "duration": duration, "score": realistic / total, "line_count": line_count, "lines": checked,
            "recalage": {"a": round(a, 5), "b": round(b, 3)}}


SLOW = 1.0              # s : au-delà, /align/job et /align/heartbeat disent dans le journal où le temps est passé


class _Chrono:
    """Temps passé à chaque étape d'un appel ; une ligne dans le journal seulement si l'appel est lent."""
    def __init__(self, name):
        self.name = name
        self.start = self.last = time.monotonic()
        self.steps = []

    def step(self, label):
        now = time.monotonic()
        self.steps.append((label, now - self.last))
        self.last = now

    def report(self):
        total = time.monotonic() - self.start
        if total < SLOW:
            return None
        detail = ", ".join(f"{label} {d:.1f} s" for label, d in self.steps if d >= 0.05) or "aucune étape lente"
        line = f"[Karaoké] {self.name} lent : {total:.1f} s ({detail})"
        print(line, flush=True)
        return line


def in_game():
    import valorant_source
    with valorant_source._lock:
        return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")


def status():
    import lyrics_source as ls
    current = ls.get_state() or {}
    with _lock:
        report = {**_status, "lecture": current.get("title"), "artiste_lecture": current.get("artist")}
        if _active and time.monotonic() >= _active["until"]:
            report.update(etat="worker sans réponse", titre=_active["title"])
        return report


def eligible(entry):
    lines = entry.get("synced") or []
    if not lines or any(t is None for t, _ in lines):
        return None
    sig = signature(lines)
    if entry.get("karaoke_aligned", {}).get("sig") == sig:
        return None
    failure = entry.get("align_failure", {})
    if failure.get("sig") == sig:
        reason = failure.get("raison", "")
        wait = DAY if re.search(r"HTTP Error|unable to download|Calcul interrompu|timed out|failed to resolve", reason, re.I) else WEEK
        if failure.get("validation", 1) >= VALIDATION and time.time() - failure["at"] < wait:
            return None
    return sig


def job():
    chrono = _Chrono("/align/job")
    try:
        return _job(chrono)
    finally:
        chrono.report()


def _job(chrono):
    global _active, _startup_deadline
    import lyrics_source as ls
    import wrapped
    with _lock:
        chrono.step("attente du verrou karaoké")
        playing_game = in_game()
        chrono.step("état Valorant")
        if playing_game:
            _active = None
            _status.pop("titre", None)
            _status.update(etat="pause en partie")
            return None
        if _active and time.monotonic() < _active["until"]:
            return None
        _active = None
        current = ls.get_state() or {}
        chrono.step("état des paroles")
        if _startup_deadline is None:
            _startup_deadline = time.monotonic() + 15
        if not current.get("title") and time.monotonic() < _startup_deadline:
            _status.update(etat="attente du lecteur")
            return None
        current_key = ls._cache_key(current.get("artist", ""), current.get("title", ""))
        durations = {}
        videos = {}
        ranks = Counter()
        for play in wrapped.load_history():
            if play.get("duration") and play.get("title") and play.get("artist"):
                key = ls._cache_key(play["artist"], play["title"])
                durations[key] = play["duration"]
                ranks[key] += 1
                if re.fullmatch(r"[a-zA-Z0-9_-]{11}", str(play.get("vid") or "")):
                    videos[key] = play["vid"]              # la version que tu as vraiment écoutée
        chrono.step("historique d'écoute")
        duration = ls.get_duration()
        if duration and current.get("title"):
            durations[current_key] = duration
        cache = ls._get_disk_cache()
        chrono.step("cache des paroles")
        candidates = []
        # Les morceaux déjà calés (décalage trouvé par le calibreur ou réglé à la main) passent d'abord :
        # sans décalage connu, les fenêtres tombent à côté et le morceau est rejeté pour une semaine.
        def order(k):
            calibrated = cache.get(k, {}).get("offset_source") in ("auto", "manual")
            return (calibrated, k == current_key, ranks[k])
        for key in sorted(durations, key=order, reverse=True):
            if durations[key] > MAX_DURATION:
                continue
            entry = cache.get(key, {})
            sig = eligible(entry)
            if sig:
                candidates.append((key, sig))
        chrono.step("tri des morceaux")
        _status["en_file"] = len(candidates)
        if not candidates:
            _status.pop("titre", None)
            entry = cache.get(current_key, {})
            if entry.get("align_failure"):
                _status.update(etat="échec : " + entry["align_failure"]["raison"])
            else:
                _status.update(etat="aligné" if entry.get("karaoke_aligned") else "estimé")
            return None
        idle = user_idle()
        chrono.step("activité clavier / souris")
        if idle is not None and idle < IDLE_BACKLOG:
            mine = [c for c in candidates if c[0] == current_key]
            if not mine:                                       # rien pour le morceau en cours : on attend
                _status.pop("titre", None)
                _status.update(etat="rattrapage en pause (PC utilisé)")
                return None
            candidates = mine
        key, sig = candidates[0]
        entry = cache[key]
        calibrated = entry.get("offset_source") in ("auto", "manual")
        _active = {"id": uuid.uuid4().hex, "key": key, "sig": sig, "artist": entry["artist"],
                   "title": entry["title"], "duration": durations[key], "lines": entry["synced"],
                   "offset": float(entry.get("offset") or 0.0) if calibrated else 0.0,
                   "speed": float(entry.get("speed") or 1.0), "calibrated": calibrated,
                   "until": time.monotonic() + 30}
        _status.update(etat="alignement", titre=entry["title"])
        if key in videos:
            _active["video_id"] = videos[key]
        if key == current_key:
            yt = ls.youtube_now()
            chrono.step("vidéo YouTube")
            if isinstance(yt, dict) and ls._cache_key(yt.get("artist", ""), yt.get("title", "")) == key:
                _active["video_id"] = yt.get("video_id")
        result = dict(_active)
        _active["prioritaire"] = key == current_key
        _active["durations"] = durations
        return result


def heartbeat(token):
    chrono = _Chrono("/align/heartbeat")
    try:
        return _heartbeat(token, chrono)
    finally:
        chrono.report()


def _heartbeat(token, chrono):
    global _active
    import lyrics_source as ls
    with _lock:
        chrono.step("attente du verrou karaoké")
        if not _active or _active["id"] != token:
            return False
        playing_game = in_game()
        chrono.step("état Valorant")
        if playing_game:
            _active = None
            _status.pop("titre", None)
            _status.update(etat="pause en partie")
            return False
        current = ls.get_state() or {}
        chrono.step("état des paroles")
        if not _active["prioritaire"] and current.get("title"):
            key = ls._cache_key(current.get("artist", ""), current["title"])
            if key == _active["key"]:
                _active["prioritaire"] = True
            elif ((ls.get_duration() or _active["durations"].get(key))
                    and eligible(ls._get_disk_cache().get(key, {}))):
                _active = None
                _status.pop("titre", None)
                _status.update(etat="priorité au morceau en lecture")
                return False
        _active["until"] = time.monotonic() + 30
        return True


def finish(body):
    global _active
    import lyrics_source as ls
    with _lock:
        if not _active or _active["id"] != body.get("id"):
            return False
        job = _active
        _active = None
        entry = ls._get_disk_cache().get(job["key"])
        if not entry or signature(entry.get("synced", [])) != job["sig"]:
            return False
        try:
            if body.get("error"):
                raise ValueError(str(body["error"])[:240])
            entry["karaoke_aligned"] = validate(job, body)
            entry.pop("align_failure", None)
            ls._karaoke_version += 1
            _status.update(etat="aligné")
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            entry["align_failure"] = {"at": time.time(), "sig": job["sig"], "raison": str(exc),
                                      "validation": VALIDATION}
            print(f"[Karaoké] Rejet {job['artist']} - {job['title']} : {exc}", flush=True)
            _status.update(etat="échec : " + str(exc))
        ls._mark_cache_dirty()
    ls._flush_cache_if_dirty()
    if entry.get("karaoke_aligned", {}).get("sig") == job["sig"] and "align_failure" not in entry:
        ls._apply_aligned_now(job["artist"], job["title"])   # le morceau en cours se recale tout de suite
    return True
