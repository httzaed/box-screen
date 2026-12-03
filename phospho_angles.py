"""Angles des phrases musique, à partir des écoutes filtrées par le Wrapped."""
from collections import Counter
from datetime import datetime
import time

import wrapped

DESCRIPTIONS = {
    "boucle_jour": "Hedi vient de remettre ce morceau pour la troisième fois aujourd'hui",
    "retour": "Hedi retrouve un morceau qu'il n'avait pas écouté depuis longtemps",
    "decouverte": "Hedi écoute pour la première fois cet artiste d'après son historique",
    "serie_artiste": "Hedi enchaîne trois morceaux différents du même artiste",
    "heure": "Hedi écoute ce morceau la nuit ou l'écoute généralement la nuit",
    "classement": "ce morceau vient de prendre la tête du classement de la semaine",
    "artiste_du_mois": "l'artiste du mois de Phospho passe et ça lui fait plaisir",
    "pas_son_truc": "Phospho râle avec tendresse sur un morceau, puis danse quand même",
    "humeur": "Phospho réagit au morceau depuis son humeur du jour et parle de ce qu'il ressent",
    "palier": "Hedi atteint un gros palier d'écoutes pour ce morceau",
}
PALIER = {10, 25, 50, 100}


def identity(artist, title):
    a = wrapped.clean_artist(artist)[0]
    ti = wrapped.clean_title(title, artist)[0]
    ak = wrapped._key(a)
    return ak, ak + "|" + wrapped._key(ti)


def prepare(st, raw_plays):
    """Filtre l'écoute en cours avec le même historique et les mêmes règles que le Wrapped."""
    current = {
        "artist": st["artist"], "title": st["title"], "t": st["started_at"],
        "duration": st.get("duration"), "listened": st["listened"], "lyrics": st.get("source"),
        "_phospho_current": True,
    }
    # Le Wrapped enregistre une écoute terminée. L'écoute suivie en direct n'est pas encore dedans.
    plays = wrapped._prepare([*raw_plays, current])
    if not plays or not plays[-1].get("_phospho_current"):
        return None, plays
    return plays[-1], plays[:-1]


def _night(t):
    return time.localtime(t).tm_hour < 5


def _series(st, plays):
    seen = {st["tk"]}
    start = st["t"]
    for row in reversed(plays):
        end = row.get("end") or row["t"] + row.get("listened", 0)
        if (row["ak"] != st["ak"] or row["tk"] in seen or start - end > wrapped.SESSION_GAP):
            break
        seen.add(row["tk"])
        start = row["t"]
    return len(seen)


def candidates(st, plays, now, *, mood=None):
    """Renvoie les angles possibles, chacun avec ses seuls faits, pour une écoute en cours."""
    if not st:
        return {}
    started = st.get("t", now)
    day = datetime.fromtimestamp(started).date()
    plays = [row for row in plays if row["t"] < started]
    track = [row for row in plays if row["tk"] == st["tk"]]
    song = {"titre": st["ti"], "artiste": st["a"]}
    options = {}

    today = 1 + sum(datetime.fromtimestamp(row["t"]).date() == day for row in track)
    if today == 3:
        options["boucle_jour"] = {**song, "écoutes de ce morceau aujourd'hui": today}
    if track:
        gap = int((started - (track[-1].get("end") or track[-1]["t"])) // 86400)
        if gap >= 10:
            options["retour"] = {**song, "jours depuis la dernière écoute": gap}
    if st.get("listened", 0) >= 30 and not any(row["ak"] == st["ak"] for row in plays):
        options["decouverte"] = song.copy()
    if _series(st, plays) == 3:
        options["serie_artiste"] = {"artiste": st["a"], "morceaux d'affilée": 3}

    week_start = wrapped._period_bounds("week", 0, datetime.fromtimestamp(started))[0]
    week = Counter(row["tk"] for row in plays if row["t"] >= week_start.timestamp())
    leaders = week.most_common(1)
    if leaders:
        leader, count = leaders[0]
        if leader != st["tk"] and week[st["tk"]] + 1 > count:
            previous = next(row for row in reversed(plays) if row["tk"] == leader)
            options["classement"] = {**song, "morceau dépassé": previous["ti"]}
    night_share = sum(_night(row["t"]) for row in track) / len(track) if track else 0
    mostly_at_night = len(track) >= 3 and night_share >= 0.6
    if _night(started) or mostly_at_night:
        options["heure"] = {**song, "moment d'écoute": "la nuit"}
        if mostly_at_night:
            options["heure"]["part des écoutes la nuit"] = f"{round(night_share * 100)} %"
    if mood in ("ronchon", "rayonnant"):
        options["humeur"] = {**song, "humeur de Phospho": mood}
    if len(track) + 1 in PALIER:
        options["palier"] = {**song, "nombre total d'écoutes": len(track) + 1}
    return options


def pick(options, recent, now=None):
    """Évite les répétitions immédiates, plafonne chaque angle à deux par jour."""
    day = time.localtime(time.time() if now is None else now)[:3]
    counts = Counter(angle for at, angle in recent if time.localtime(at)[:3] == day)
    previous = recent[-1][1] if recent else None
    eligible = [angle for angle in options if angle != previous and counts[angle] < 2]
    return min(eligible, key=lambda angle: (angle == "palier", counts[angle]), default=None)


def cooldown_key(angle, st, day):
    if angle in ("decouverte", "serie_artiste"):
        return f"{angle}|{st['ak']}"
    if angle in ("heure", "humeur", "artiste_du_mois", "pas_son_truc"):
        return f"{angle}|{day}"
    return st["tk"]
