"""Souvenirs de Phospho tirés des dates exactes de ses deux historiques."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
import json

import wrapped

MATCH_HISTORY = Path(__file__).with_name("valorant_history.json")
MUSIC_START = date(2026, 10, 29)
GAPS = {
    7: "une semaine", 14: "deux semaines", 30: "un mois", 60: "deux mois",
    90: "trois mois", 180: "six mois", 365: "un an", 730: "deux ans",
}
EMPTY = "J'ai rien de beau en stock aujourd'hui."


def _calendar_day(at):
    if isinstance(at, (int, float)):
        return datetime.fromtimestamp(at).date()
    if isinstance(at, str):
        stamp = datetime.fromisoformat(at.replace("Z", "+00:00"))
        return stamp.astimezone().date() if stamp.tzinfo else stamp.date()
    return None


def _matches():
    try:
        data = json.loads(MATCH_HISTORY.read_text(encoding="utf-8"))
        rows = data.get("rows") or {}
        return list(rows.values())
    except (OSError, ValueError, AttributeError):
        return []


def _music(day_rows, all_tracks, day):
    if not day_rows:
        return None
    tracks = Counter(p["tk"] for p in day_rows)
    artists = Counter(p["ak"] for p in day_rows)
    top_song, plays = tracks.most_common(1)[0]
    top_artist, artist_plays = artists.most_common(1)[0]
    if plays < 3 and artist_plays < 3:
        return None
    facts = {}
    if artist_plays >= 3:
        artist = next(p["a"] for p in day_rows if p["ak"] == top_artist)
        facts.update({"artiste le plus écouté": artist, "écoutes de cet artiste": artist_plays})
    if plays >= 3:
        row = next(p for p in day_rows if p["tk"] == top_song)
        forgotten = all_tracks[top_song] == day
        facts.update({"titre en boucle": row["ti"], "artiste du morceau": row["a"], "écoutes du morceau": plays,
                      "réécouté depuis": "non" if forgotten else "oui"})
        title = row["ti"]
        if len(title) > 48:
            summary = f'tu écoutais {row["a"]} en boucle.'
        else:
            summary = f'« {title} » tournait en boucle.'
        return (34 + min(plays, 10) + 10 * forgotten, facts, summary, "content")
    return (28 + min(artist_plays, 10), facts, f'{artist} tournait en boucle chez toi.', "content")


def _match_quality(match):
    won, lost = match.get("rw"), match.get("rl")
    if type(won) is not int or type(lost) is not int or match.get("mode") in ("deathmatch", "hurm", "teamdeathmatch"):
        return None
    k, d = match.get("k"), match.get("d")
    if type(k) is not int or type(d) is not int:
        return None
    detail = match.get("detail") or {}
    ace = (detail.get("multis") or {}).get("ACE") or 0
    mvp = detail.get("mvp") is True
    performance = k >= 24 and k >= d + 6
    decisive = won >= 7 and won >= lost + 7 and k >= 15
    if not (ace or mvp or performance or decisive):
        return None
    if won < lost and not (ace or mvp or (k >= 26 and k >= d + 8)):
        return None
    weight = 26 if won < lost else 35
    weight += 20 * bool(ace) + 14 * mvp + min(16, max(0, k - d))
    return weight, k, won, lost, ace, mvp


def _valorant(day_rows):
    results = [m for m in day_rows if type(m.get("rw")) is int and type(m.get("rl")) is int
               and m.get("mode") not in ("deathmatch", "hurm", "teamdeathmatch")]
    wins = sum(m["rw"] > m["rl"] for m in results)
    facts = {"matchs de la journée": len(results), "victoires de la journée": wins}
    ranked = [(quality, m) for m in results if (quality := _match_quality(m)) is not None]
    if not ranked:
        if wins < 3 or wins * 2 <= len(results):
            return None
        return 34 + min(wins, 8), facts, f"tu gagnais {wins} matchs sur Valorant.", "content"
    (weight, k, won, lost, ace, mvp), match = max(ranked, key=lambda pair: pair[0])
    played_map, agent = match.get("map"), match.get("agent")
    result = "victoire" if won > lost else "défaite" if won < lost else "égalité"
    facts.update({"résultat du match": result, "score du match": f"{won} à {lost}", "kills": k})
    if played_map:
        facts["map"] = played_map
    if agent:
        facts["agent"] = agent
    if ace:
        facts["aces"] = ace
    if mvp:
        facts["distinction"] = "MVP"
    where = f" sur {played_map}" if played_map else ""
    if ace:
        action = f"tu faisais un ace{where}."
    elif mvp:
        action = f"tu finissais MVP{where}."
    else:
        with_agent = f" avec {agent}" if agent else ""
        action = f"tu faisais {k} kills{where}{with_agent}."
    return weight, facts, action, "encourage" if won < lost else "content"


def best(now, seen=(), *, music=None, matches=None):
    """Choisit un souvenir vérifiable des dates prévues, avec priorité à l'ancienneté à score égal."""
    today = _calendar_day(now)
    target = {today - timedelta(days=gap): gap for gap in GAPS}
    target = {day: gap for day, gap in target.items() if day.isoformat() not in seen}
    if not target:
        return None
    music = wrapped._prepare(wrapped.load_history()) if music is None else music
    matches = _matches() if matches is None else matches
    today_tracks = {}
    if any(day >= MUSIC_START for day in target):
        current = wrapped.tracker.current()
        if current and current.get("playing") and current.get("listened", 0) >= wrapped.MIN_LISTEN:
            artist, _ = wrapped.clean_artist(current["artist"])
            title, _ = wrapped.clean_title(current["title"], current["artist"])
            today_tracks[wrapped._key(artist) + "|" + wrapped._key(title)] = today

    by_music, by_match = defaultdict(list), defaultdict(list)
    for row in music:
        at = row["t"]
        day = _calendar_day(at)
        if at <= now and day >= MUSIC_START:
            today_tracks[row["tk"]] = max(day, today_tracks.get(row["tk"], day))
            if day in target:
                by_music[day].append(row)
    for row in matches:
        try:
            day = _calendar_day(row.get("at"))
        except (ValueError, OverflowError, OSError):
            continue
        if day in target:
            by_match[day].append(row)

    options = []
    for day, gap in target.items():
        music_choice = _music(by_music[day], today_tracks, day)
        valorant_choice = _valorant(by_match[day])
        for kind, choice in (("musique", music_choice), ("valorant", valorant_choice)):
            if choice is None:
                continue
            weight, facts, action, mood = choice
            when = "il y a " + GAPS[gap]
            facts = {"quand": when, **facts}
            text = f"{when.capitalize()}, {action}"
            options.append((weight, gap, {"date": day.isoformat(), "kind": kind, "facts": facts,
                                         "text": text, "mood": mood}))
    return max(options, key=lambda row: row[:2])[2] if options else None
