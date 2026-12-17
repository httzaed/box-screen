"""Wrapped : ce que tu as écouté, par semaine, mois, année ou depuis le début.

Trois parties :

1. Le suivi (Tracker) : toutes les 2 s, regarde ce qui joue (extension YouTube
   d'abord, sinon la session média Windows). Une écoute est enregistrée quand
   tu as écouté au moins 30 s du même morceau. Pause de moins de 5 min : c'est
   la même écoute. Retour au début du morceau : nouvelle écoute.

2. L'historique : listening_history.jsonl, une ligne JSON par écoute, en ajout
   seulement (un fichier abîmé ne perd que la ligne abîmée). On garde les
   données brutes ; le nettoyage (titres, artistes, « est-ce de la musique ? »)
   est refait à chaque calcul, donc l'améliorer corrige aussi le passé.

3. Les stats : stats(period, offset) renvoie un dictionnaire prêt pour
   l'affichage (voir WRAPPED.md pour le détail des champs).

Import du passé : python3 wrapped.py --import-log  (lit launcher-watchdog.log).
"""
import json
import os
import re
import threading
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import titres

ROOT = Path(__file__).resolve().parent
HISTORY_FILE = ROOT / "listening_history.jsonl"
EXCLUDE_FILE = ROOT / "wrapped_exclude.json"
LOG_FILE = ROOT / "launcher-watchdog.log"

TICK = 2.0            # secondes entre deux relevés
MIN_LISTEN = 30.0     # une écoute compte à partir de 30 s
PAUSE_KEEP = 300.0    # pause plus courte : même écoute
LOOP_MARGIN = 10.0    # Windows : écouté plus que la durée + 10 s = le morceau a recommencé
MAX_TRACK_S = 12 * 60  # au-delà, ce n'est pas un morceau (sauf mix / live, voir MIX_RE)
SHORT_TRACK_S = 8 * 60
SESSION_GAP = 15 * 60  # plus de 15 min sans musique : nouvelle session
TOP_N = 5

GAME_SOURCES = ("valorant", "riot", "twitch")
MUSIC_LYRICS = ("LRCLIB", "Genius", "lyrics.ovh", "Choisies")

MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]
MONTHS_SHORT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.",
                "nov.", "déc."]
WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# Chaînes d'info, de débat ou de jeu : jamais comptées comme musique.
# Comparaison sans accents ni majuscules, sur une partie du nom.
DEFAULT_EXCLUDE = {
    "artists": [
        "franceinfo", "bfm", "blast", "humanite", "off investigation", "mediapart",
        "lci", "hugodecrypte", "cnews", "liberation", "arret sur images", "le monde",
        "france culture", "backseat", "viktorovitch", "leaument", "guette", "manon aubry",
        "alma dufour", "melenchon", "zawa prod", "analyses politiques", "sans transition",
        "quotidien", "journal de 20h", "france televisions", "arte", "unknown",
        "valorant", "what why how", "species", "moss", "manon delcourt",
    ],
    "titles": [
        "en direct", "c ce soir", "c dans l", "face a bfm", "conference de presse",
        "patchnote", "meeting",
    ],
}

# Indices forts que c'est de la musique, dans le titre brut.
MARKER_RE = re.compile(
    r"\bofficial\b|\bofficiel\b|\bvisuali[sz]er\b|\blyrics?\b|\bparoles\b|\bft\.|\bfeat\.|"
    r"\bfeaturing\b|\bremix\b|\bmix\b|\blive session\b|\bcolors show\b|\btiny desk\b|"
    r"\bboiler room\b|\bdj set\b|\bmv\b|\bmusic video\b|\bpseudo video\b|\bcover\b|\bclip\b",
    re.IGNORECASE)
# Morceaux longs qui restent de la musique.
MIX_RE = re.compile(r"\b(dj set|boiler room|tiny desk|mix|live|best of|concert|playlist)\b",
                    re.IGNORECASE)

_ZW = re.compile(r"[​-‏‪-‮⁦-⁩]")


# ── Nettoyage ────────────────────────────────────────────────────────────────

def _fold(text):
    """Minuscules, sans accents (pour comparer)."""
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def _key(text):
    """Clé de regroupement : lettres et chiffres seulement. « Pink Pantheress » = « PinkPantheress »."""
    folded = _fold(text)
    alnum = re.sub(r"[\W_]+", "", folded)
    return alnum or folded.strip()


def _spaces(text):
    return re.sub(r"\s+", " ", text).strip(" -–—|,·:")


_ARTIST_SPLIT = re.compile(
    r"\s*(?:,(?!\s*the\b)|\s&\s|\sx\s|\sX\s|\sand\s|\bfeat\.?\s|\bft\.?\s|\bfeaturing\s)\s*",
    re.IGNORECASE)


def clean_artist(raw):
    """Renvoie (artiste principal, [invités])."""
    a = _ZW.sub("", str(raw or ""))
    a = re.sub(r"@\S+", "", a)                       # pseudos YouTube (@larvfleuze)
    a = re.sub(r"\s*-\s*topic\b", "", a, flags=re.I)
    a = re.sub(r"\bvevo\b|\bofficial\b", "", a, flags=re.I)
    a = re.sub(r"\s*\((fr|us|uk)\)", "", a, flags=re.I)
    parts = [_spaces(p) for p in _ARTIST_SPLIT.split(a)]
    parts = [p for p in parts if p]
    if not parts:
        return "", []
    return parts[0], parts[1:]


_TAG_RE = re.compile(
    r"\s*[\(\[][^\)\]]*?\b(official|officiel|clip|video|vidéo|audio|visuali[sz]er|lyrics?|"
    r"paroles|music video|pseudo video|mv|hd|4k|remaster(?:ed)?|explicit)\b[^\)\]]*[\)\]]",
    re.IGNORECASE)
_FEAT_RE = re.compile(r"\s*[\(\[]?\s*\b(?:ft\.?|feat\.?|featuring)\s+([^\)\]]+?)\s*(?:[\)\]]|$)",
                      re.IGNORECASE)


# Chaînes YouTube qui publient les morceaux des autres (14 décembre : « Little Simz - Backseat | A COLORS SHOW »
# était compté pour l'artiste « COLORS »). L'artiste est alors pris dans le titre.
CHAINES = ("COLORS", "A COLORS SHOW", "COLORSxSTUDIOS", "Elevator Music", "NPR Music", "Boiler Room",
           "Altra Moda Music", "La Blogothèque", "Cercle", "Mixmag", "Genius")


def chaine(artist, title):
    """(artiste, titre) d'une écoute publiée par une de ces chaînes : l'artiste vient du titre
    (« Little Simz - Backseat | A COLORS SHOW » → Little Simz, Backseat ; « Kaytranada (DJ Set) - Elevator
    Music » → Kaytranada, DJ Set). Sinon (autre chaîne, pas de « - » dans le titre) : rien ne change."""
    cles = {_key(c) for c in CHAINES}
    t = _ZW.sub("", str(title or "")).split(" | ")[0]
    if _key(artist) not in cles or " - " not in t:
        return artist, title
    head, tail = [_spaces(x) for x in t.split(" - ", 1)]
    if _key(tail) in cles:
        m = re.match(r"(.+?)\s*\((.+)\)$", head)
        return (m.group(1), m.group(2)) if m else (head, title)
    return (head, tail) if head and tail else (artist, title)


def clean_title(raw, artist="", repare=True):
    """Renvoie (titre propre, [invités]). Les « ft. » mélangés par l'ancienne extension YouTube sont remis
    dans l'ordre (titres.py) : les écoutes d'avant et d'après comptent pour le même morceau."""
    t = _ZW.sub("", str(raw or ""))
    if repare:
        t = titres.reparer(t)
    t = re.sub(r"@\S+", "", t)
    t = _TAG_RE.sub("", t)
    t = t.split(" | ")[0]
    # « Artiste - Titre » quand l'artiste est répété dans le titre
    for sep in (" - ", " – ", " — "):
        if sep in t:
            head, tail = t.split(sep, 1)
            if artist and (_key(head) == _key(artist) or _key(artist) in _key(head)):
                t = tail
                break
    t = re.sub(r"\s*[-–]\s*(official|clip|audio|video|lyrics?)\b.*$", "", t, flags=re.I)
    feats = []
    m = _FEAT_RE.search(t)
    if m:
        feats = [_spaces(x) for x in re.split(r",|&| x | and ", m.group(1)) if _spaces(x)]
        t = t[:m.start()] + t[m.end():]
    if " + " in t:                                    # « Stateside + Zara Larsson »
        t, extra = t.split(" + ", 1)
        feats += [_spaces(extra)]
    t = re.sub(r"\(\s*\)|\[\s*\]", "", t)
    return _spaces(t) or _spaces(str(raw or "")), feats


# ── Exclusions ───────────────────────────────────────────────────────────────

def load_exclude():
    data = {"artists": list(DEFAULT_EXCLUDE["artists"]), "titles": list(DEFAULT_EXCLUDE["titles"]),
            "include": []}
    try:
        user = json.loads(EXCLUDE_FILE.read_text(encoding="utf-8"))
        for k in ("artists", "titles", "include"):
            for v in user.get(k, []):
                if v not in data[k]:
                    data[k].append(v)
        for v in user.get("unexclude", []):
            if v in data["artists"]:
                data["artists"].remove(v)
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"[WRAPPED] {EXCLUDE_FILE.name} illisible : {e}")
    data["artists"] = [_fold(x) for x in data["artists"]]
    data["titles"] = [_fold(x) for x in data["titles"]]
    data["include"] = [_key(x) for x in data["include"]]
    return data


def set_excluded(artist, excluded=True):
    """Ajoute ou retire un artiste / une chaîne des exclusions (fichier wrapped_exclude.json)."""
    try:
        user = json.loads(EXCLUDE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        user = {}
    for k in ("artists", "titles", "include", "unexclude"):
        user.setdefault(k, [])
    name = _fold(artist).strip()
    if not name:
        return {"ok": False, "error": "artiste vide"}
    if excluded:
        if name not in user["artists"]:
            user["artists"].append(name)
        user["unexclude"] = [x for x in user["unexclude"] if x != name]
        user["include"] = [x for x in user["include"] if _key(x) != _key(name)]
    else:
        user["artists"] = [x for x in user["artists"] if x != name]
        if name in [_fold(x) for x in DEFAULT_EXCLUDE["artists"]] and name not in user["unexclude"]:
            user["unexclude"].append(name)
        if _key(name) not in [_key(x) for x in user["include"]]:
            user["include"].append(name)
    tmp = EXCLUDE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(user, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, EXCLUDE_FILE)
    _cache["mtime"] = None
    return {"ok": True, "artist": name, "excluded": bool(excluded)}


# ── Historique ───────────────────────────────────────────────────────────────

_write_lock = threading.Lock()
_cache = {"mtime": None, "size": None, "plays": []}


def append_play(rec):
    line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
    with _write_lock:
        with open(HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def load_history():
    """Toutes les écoutes brutes (liste de dicts), triées par début."""
    try:
        st = HISTORY_FILE.stat()
    except FileNotFoundError:
        return []
    if _cache["mtime"] == st.st_mtime and _cache["size"] == st.st_size:
        return _cache["plays"]
    plays = []
    with open(HISTORY_FILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip().strip("\x00")
            if not line:
                continue
            try:
                rec = json.loads(line)
                if rec.get("t") and rec.get("title"):
                    plays.append(rec)
            except ValueError:
                continue
    plays.sort(key=lambda r: r["t"])
    _cache.update(mtime=st.st_mtime, size=st.st_size, plays=plays)
    return plays


LYRICS_CACHE = ROOT / "lyrics_cache.json"
_lyr = {"mtime": None, "titles": set()}


def _songs_with_lyrics():
    """Titres (clés) qui ont des paroles synchronisées de taille « chanson » dans le cache.

    Les sous-titres de débats ont des centaines de lignes sur une heure : on ne
    garde que les entrées de moins de 150 lignes qui finissent avant 12 min.
    """
    try:
        mtime = LYRICS_CACHE.stat().st_mtime
    except FileNotFoundError:
        return set()
    if _lyr["mtime"] == mtime:
        return _lyr["titles"]
    titles = set()
    try:
        data = json.loads(LYRICS_CACHE.read_text(encoding="utf-8"))
        for e in data.values():
            synced = e.get("synced") or []
            if not synced or len(synced) > 150:
                continue
            try:
                if float(synced[-1][0]) > MAX_TRACK_S:
                    continue
            except (TypeError, ValueError, IndexError):
                continue
            title, _ = clean_title(e.get("title"), e.get("artist"))
            titles.add(_key(title))
    except Exception as e:
        print(f"[WRAPPED] cache des paroles illisible : {e}")
    _lyr.update(mtime=mtime, titles=titles)
    return titles


def _prepare(raw_plays):
    """Nettoie les écoutes et décide lesquelles sont de la musique."""
    ex = load_exclude()
    rows = []
    for r in raw_plays:
        brut_a, brut_t = chaine(r.get("artist"), r.get("title"))
        artist, feat_a = clean_artist(brut_a)
        title, feat_t = clean_title(brut_t, brut_a or artist)
        length = r.get("duration") or r.get("max_pos") or r.get("listened") or 0
        rows.append({
            **r, "a": artist, "ti": title, "feat": feat_a + feat_t,
            "ak": _key(artist), "tk": _key(artist) + "|" + _key(title),
            "len": float(length or 0),
            "fa": _fold(r.get("artist")), "ft": _fold(r.get("title")),
        })
    # Artistes reconnus comme musiciens : un indice fort, ou au moins 2 morceaux courts différents
    strong = set()
    shorts = defaultdict(set)
    with_lyrics = _songs_with_lyrics()
    for x in rows:
        if ((x.get("lyrics") or "").startswith(MUSIC_LYRICS) or MARKER_RE.search(x.get("title") or "")
                or (_key(x["ti"]) in with_lyrics and x["len"] <= MAX_TRACK_S)):
            strong.add(x["ak"])
        if 0 < x["len"] <= SHORT_TRACK_S:
            shorts[x["ak"]].add(x["tk"])
    musicians = strong | {a for a, s in shorts.items() if len(s) >= 2} | set(ex["include"])
    out = []
    for x in rows:
        if not x["a"] or _key(x["ti"]) in ("youtube", ""):
            continue
        if x["ak"] not in ex["include"]:
            if any(e and e in x["fa"] for e in ex["artists"]) or any(e and e in x["ft"] for e in ex["titles"]):
                continue
        if x["ak"] not in musicians:
            continue
        if x["len"] > MAX_TRACK_S and not MIX_RE.search(x.get("title") or ""):
            continue
        out.append(x)
    return out


# ── Périodes ─────────────────────────────────────────────────────────────────

def _period_bounds(kind, offset, now=None):
    now = now or datetime.now()
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "week":
        start = day0 - timedelta(days=day0.weekday()) + timedelta(weeks=offset)
        end = start + timedelta(days=7)
        last = end - timedelta(days=1)
        if start.month == last.month:
            label = f"Semaine du {start.day} au {last.day} {MONTHS[last.month - 1]} {last.year}"
        else:
            label = (f"Semaine du {start.day} {MONTHS[start.month - 1]} "
                     f"au {last.day} {MONTHS[last.month - 1]} {last.year}")
    elif kind == "month":
        y, m = now.year, now.month + offset
        while m < 1:
            y, m = y - 1, m + 12
        while m > 12:
            y, m = y + 1, m - 12
        start = datetime(y, m, 1)
        end = datetime(y + (m == 12), m % 12 + 1, 1)
        label = f"{MONTHS[m - 1].capitalize()} {y}"
    elif kind == "year":
        start = datetime(now.year + offset, 1, 1)
        end = datetime(now.year + offset + 1, 1, 1)
        label = str(start.year)
    else:
        start, end, label = datetime(1970, 1, 2), now + timedelta(days=1), "Depuis le début"
    return start, end, label


def _secondes(d):
    """d.timestamp(), sans planter : Windows refuse les heures du tout début de 1970 (OSError 22), et
    « Depuis le début » commence le 2 janvier 1970. Une date trop ancienne vaut 0."""
    try:
        return d.timestamp()
    except (OSError, OverflowError, ValueError):
        return 0.0


def _timeline(kind, start, end, plays, now=None):
    """Minutes par jour (semaine, mois) ou par mois (année, tout).

    Par mois : tous les mois sont là, même vides (sinon le graphique saute les
    mois sans musique). Année en cours : jusqu'au mois actuel. Tout : du premier
    mois écouté au dernier.
    """
    buckets = []
    if kind in ("week", "month"):
        d = start
        while d < end:
            buckets.append({"label": f"{WEEKDAYS[d.weekday()][:3]} {d.day}", "date": d.strftime("%Y-%m-%d"),
                            "minutes": 0.0})
            d += timedelta(days=1)
        for p in plays:
            i = (datetime.fromtimestamp(p["t"]).date() - start.date()).days
            if 0 <= i < len(buckets):
                buckets[i]["minutes"] += p["listened"] / 60
    else:
        months = defaultdict(float)
        for p in plays:
            dt = datetime.fromtimestamp(p["t"])
            months[(dt.year, dt.month)] += p["listened"] / 60
        if kind == "year":
            last = min(end - timedelta(days=1), now or datetime.now())
            first = (start.year, 1)
            stop = (last.year, last.month) if last >= start else first
        elif months:
            first, stop = min(months), max(months)
        else:
            first = stop = None
        y, m = first if first else (0, 0)
        while first and (y, m) <= stop:
            buckets.append({"label": f"{MONTHS_SHORT[m - 1]} {y}", "date": f"{y}-{m:02d}",
                            "minutes": months.get((y, m), 0.0)})
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    for b in buckets:
        b["minutes"] = round(b["minutes"], 1)
    return buckets


def _unique_names(counter, n=3):
    """Invités sans doublons (« theodora » et « Theodora » = une seule personne)."""
    seen, out = set(), []
    for name, _ in counter.most_common():
        if _key(name) not in seen:
            seen.add(_key(name))
            out.append(name)
    return out[:n]


def _display(counter):
    return counter.most_common(1)[0][0] if counter else ""


def stats(period="week", offset=0, now=None):
    """Le Wrapped d'une période. period : week | month | year | all ; offset : 0 = en cours, -1 = précédente."""
    period = period if period in ("week", "month", "year", "all") else "week"
    offset = int(offset or 0) if period != "all" else 0
    if offset > 0:
        offset = 0
    now = now or datetime.now()
    start, end, label = _period_bounds(period, offset, now)
    all_music = _prepare(load_history())
    t0, t1 = _secondes(start), _secondes(end)
    plays = [p for p in all_music if t0 <= p["t"] < t1]

    # Noms affichés : la forme la plus fréquente sur tout l'historique
    a_names, t_names = defaultdict(Counter), defaultdict(Counter)
    first_track, first_artist, last_before = {}, {}, {}
    for p in all_music:
        a_names[p["ak"]][p["a"]] += 1
        t_names[p["tk"]][p["ti"]] += 1
        first_track.setdefault(p["tk"], p["t"])
        first_artist.setdefault(p["ak"], p["t"])
        if p["t"] < t0:
            last_before[p["tk"]] = p

    res = {
        "period": {"kind": period, "offset": offset, "label": label,
                   "start": start.strftime("%Y-%m-%d"), "end": (end - timedelta(days=1)).strftime("%Y-%m-%d"),
                   "is_current": offset == 0,
                   "has_previous": bool(all_music) and all_music[0]["t"] < t0,
                   "has_next": offset < 0},
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "empty": not plays,
    }
    if not plays:
        res.update(totals={"minutes": 0, "plays": 0, "tracks": 0, "artists": 0, "days_active": 0},
                   top_tracks=[], top_artists=[], discoveries=[], discovery_count=0, comeback=None,
                   timeline=_timeline(period, start, end, [], now),
                   by_hour=[0] * 24, on_repeat=None, peak=None, longest_session=None, tempo=None,
                   night_share=0, streak_days=0, profile=None,
                   vs_previous=_vs_previous(period, offset, 0, 0, now, all_music, a_names))
        return res

    minutes = sum(p["listened"] for p in plays) / 60
    days = sorted({datetime.fromtimestamp(p["t"]).date() for p in plays})

    # Morceaux
    tr = defaultdict(lambda: {"plays": 0, "minutes": 0.0, "feat": Counter(), "vid": None, "bpm": []})
    for p in plays:
        e = tr[p["tk"]]
        e["plays"] += 1
        e["minutes"] += p["listened"] / 60
        e["ak"] = p["ak"]
        for f in p["feat"]:
            e["feat"][f] += 1
        e["vid"] = p.get("vid") or e["vid"]
        if p.get("bpm"):
            e["bpm"].append(p["bpm"])
    ranked = sorted(tr.items(), key=lambda kv: (-kv[1]["plays"], -kv[1]["minutes"]))
    top_tracks = [{
        "rank": i + 1, "artist": _display(a_names[e["ak"]]), "title": _display(t_names[k]),
        "featuring": _unique_names(e["feat"]),
        "plays": e["plays"], "minutes": round(e["minutes"], 1),
        "new": t0 <= first_track[k] < t1, "video_id": e["vid"],
        "thumbnail": f"https://i.ytimg.com/vi/{e['vid']}/hqdefault.jpg" if e["vid"] else None,
    } for i, (k, e) in enumerate(ranked[:TOP_N])]

    # Artistes
    ar = defaultdict(lambda: {"minutes": 0.0, "plays": 0, "tracks": Counter()})
    for p in plays:
        e = ar[p["ak"]]
        e["minutes"] += p["listened"] / 60
        e["plays"] += 1
        e["tracks"][p["tk"]] += 1
    a_ranked = sorted(ar.items(), key=lambda kv: (-kv[1]["minutes"], -kv[1]["plays"]))
    top_artists = [{
        "rank": i + 1, "artist": _display(a_names[k]), "minutes": round(e["minutes"], 1),
        "plays": e["plays"], "tracks": len(e["tracks"]),
        "top_track": _display(t_names[e["tracks"].most_common(1)[0][0]]),
        "share": round(e["minutes"] / minutes, 3) if minutes else 0,
        "new": t0 <= first_artist[k] < t1,
    } for i, (k, e) in enumerate(a_ranked[:TOP_N])]

    discoveries = [{"artist": _display(a_names[k]), "minutes": round(e["minutes"], 1),
                    "first_heard": datetime.fromtimestamp(first_artist[k]).strftime("%Y-%m-%d")}
                   for k, e in a_ranked if t0 <= first_artist[k] < t1]

    # Première réécoute de la période après une pause d'au moins deux semaines.
    comeback = None
    for p in plays:
        previous = last_before.pop(p["tk"], None)
        if previous is None or previous.get("approx") or p.get("approx"):
            continue
        previous_day = datetime.fromtimestamp(previous["t"]).date()
        return_day = datetime.fromtimestamp(p["t"]).date()
        gap = (return_day - previous_day).days
        if gap >= 14 and (comeback is None or gap > comeback["gap_days"]):
            vid = p.get("vid")
            comeback = {"artist": _display(a_names[p["ak"]]), "title": _display(t_names[p["tk"]]),
                        "gap_days": gap, "date": return_day.isoformat(),
                        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None}

    # En boucle : le plus d'écoutes d'un même morceau en une journée
    per_day = Counter((datetime.fromtimestamp(p["t"]).date(), p["tk"]) for p in plays)
    (rep_day, rep_tk), rep_n = per_day.most_common(1)[0]
    on_repeat = ({"artist": _display(a_names[tr[rep_tk]["ak"]]), "title": _display(t_names[rep_tk]),
                  "plays": rep_n, "date": rep_day.strftime("%Y-%m-%d"),
                  "weekday": WEEKDAYS[rep_day.weekday()]} if rep_n >= 2 else None)

    # Moments
    by_hour = [0.0] * 24
    night = 0.0
    for p in plays:
        h = datetime.fromtimestamp(p["t"]).hour
        by_hour[h] += p["listened"] / 60
        if h < 5:
            night += p["listened"] / 60
    timeline = _timeline(period, start, end, plays, now)
    best = max(timeline, key=lambda b: b["minutes"])
    # L'heure de pointe du jour (ou du mois) record, pas de toute la période :
    # l'affichage dit « Jour record … surtout vers 22 h ».
    fmt = "%Y-%m-%d" if len(best["date"]) == 10 else "%Y-%m"
    best_hours = [0.0] * 24
    for p in plays:
        dt = datetime.fromtimestamp(p["t"])
        if dt.strftime(fmt) == best["date"]:
            best_hours[dt.hour] += p["listened"]
    peak = {"bucket": best["label"], "date": best["date"], "minutes": best["minutes"],
            "hour": max(range(24), key=lambda h: best_hours[h])}

    # Plus longue session (moins de 15 min entre deux morceaux)
    sessions, cur = [], None
    for p in plays:
        end_t = p.get("end") or p["t"] + p["listened"]
        if cur and p["t"] - cur["end"] <= SESSION_GAP:
            cur["end"] = max(cur["end"], end_t)
            cur["minutes"] += p["listened"] / 60
            cur["tracks"] += 1
        else:
            cur = {"start": p["t"], "end": end_t, "minutes": p["listened"] / 60, "tracks": 1}
            sessions.append(cur)
    ls = max(sessions, key=lambda s: s["minutes"])
    longest_session = {"start": datetime.fromtimestamp(ls["start"]).isoformat(timespec="minutes"),
                       "end": datetime.fromtimestamp(ls["end"]).isoformat(timespec="minutes"),
                       "minutes": round(ls["minutes"], 1), "tracks": ls["tracks"]}

    # Tempo (seulement les écoutes où le BPM a été mesuré)
    with_bpm = [(p["bpm"], p["listened"], p["tk"]) for p in plays if p.get("bpm")]
    tempo = None
    if with_bpm:
        w = sum(x[1] for x in with_bpm)
        avg = sum(b * l for b, l, _ in with_bpm) / w
        per_track = {k: sum(e["bpm"]) / len(e["bpm"]) for k, e in tr.items() if e["bpm"]}
        fast = max(per_track, key=per_track.get)
        slow = min(per_track, key=per_track.get)
        tempo = {"avg_bpm": round(avg),
                 "fastest": {"artist": _display(a_names[tr[fast]["ak"]]), "title": _display(t_names[fast]),
                             "bpm": round(per_track[fast])},
                 "slowest": {"artist": _display(a_names[tr[slow]["ak"]]), "title": _display(t_names[slow]),
                             "bpm": round(per_track[slow])},
                 "measured_share": round(w / 60 / minutes, 2)}

    # Série : jours d'affilée avec de la musique (la plus longue de la période)
    streak = best_streak = 1
    for a, b in zip(days, days[1:]):
        streak = streak + 1 if (b - a).days == 1 else 1
        best_streak = max(best_streak, streak)

    night_share = round(night / minutes, 3) if minutes else 0
    approx = sum(p["listened"] for p in plays if p.get("approx")) / 60
    res.update(
        totals={"minutes": round(minutes), "hours": round(minutes / 60, 1), "plays": len(plays),
                "approx_share": round(approx / minutes, 2) if minutes else 0,
                "tracks": len(tr), "artists": len(ar), "days_active": len(days),
                "first_play": datetime.fromtimestamp(plays[0]["t"]).isoformat(timespec="minutes"),
                "last_play": datetime.fromtimestamp(plays[-1]["t"]).isoformat(timespec="minutes")},
        top_tracks=top_tracks, top_artists=top_artists, discoveries=discoveries[:TOP_N],
        discovery_count=len(discoveries), comeback=comeback,
        timeline=timeline, by_hour=[round(x, 1) for x in by_hour], on_repeat=on_repeat,
        peak=peak, longest_session=longest_session, tempo=tempo, night_share=night_share,
        streak_days=best_streak,
        profile=_profile(plays, ranked, night_share, len(tr)),
        vs_previous=_vs_previous(period, offset, minutes, len(plays), now, all_music, a_names),
    )
    return res


def _profile(plays, ranked, night_share, n_tracks):
    """Un trait de la période, pour une phrase d'accroche (le texte final est au design)."""
    n = len(plays)
    top_share = ranked[0][1]["plays"] / n if n else 0
    if night_share >= 0.25:
        return {"key": "night_owl", "label": "Oiseau de nuit",
                "detail": f"{round(night_share * 100)} % de ton écoute entre minuit et 5 h"}
    if top_share >= 0.2 and n >= 5:
        return {"key": "on_repeat", "label": "En boucle",
                "detail": f"ton morceau n°1 fait {round(top_share * 100)} % de tes écoutes"}
    if n >= 15 and n_tracks / n >= 0.7:
        return {"key": "explorer", "label": "Explorateur",
                "detail": f"{n_tracks} morceaux différents pour {n} écoutes"}
    return {"key": "loyal", "label": "Fidèle",
            "detail": f"{n_tracks} morceaux, réécoutés en moyenne " + f"{n / max(1, n_tracks):.1f}".replace(".", ",") + " fois"}


def _vs_previous(period, offset, minutes, n_plays, now, all_music=None, a_names=None):
    """Comparaison avec la période d'avant.

    Période en cours : on compare au même temps écoulé de la période d'avant
    (mercredi midi contre mercredi midi), sinon la semaine en cours paraît
    toujours en baisse. Période passée : périodes entières.
    """
    if period == "all":
        return None
    now = now or datetime.now()
    cur_start, cur_end, _ = _period_bounds(period, offset, now)
    start, end, label = _period_bounds(period, offset - 1, now)
    partial = offset == 0 and now < cur_end
    cut = min(end, start + (now - cur_start)) if partial else end
    prev = [p for p in (all_music if all_music is not None else _prepare(load_history()))
            if _secondes(start) <= p["t"] < _secondes(cut)]
    pm = sum(p["listened"] for p in prev) / 60
    top = Counter()
    for p in prev:
        top[p["ak"]] += p["listened"]
    top_artist = None
    if top:
        k = top.most_common(1)[0][0]
        top_artist = _display(a_names[k]) if a_names and k in a_names else next(p["a"] for p in prev if p["ak"] == k)
    return {"label": label, "minutes": round(pm), "plays": len(prev),
            "partial": partial, "until": (cut - timedelta(seconds=1)).isoformat(timespec="minutes"),
            "minutes_delta_pct": round((minutes - pm) / pm * 100) if pm else None,
            "top_artist": top_artist}


# ── Suivi en direct ──────────────────────────────────────────────────────────

class Tracker:
    def __init__(self):
        self.play = None
        # Appelé (dans un fil à part) quand une écoute commence à compter : on_compte(morceau, début).
        # Branché par etapes.demarrer (les étapes de ton écoute) ; None : rien.
        self.on_compte = None
        self.last_tick = time.monotonic()
        self._thread = None
        self._stop = threading.Event()

    @staticmethod
    def _now_playing():
        try:
            import lyrics_source
            yt = lyrics_source.youtube_now()
        except Exception:
            yt = None
        if yt and yt.get("title"):
            return {"src": "youtube", "app": "youtube", "artist": yt["artist"], "title": yt["title"],
                    "position": yt.get("position"), "duration": yt.get("duration"),
                    "vid": yt.get("video_id")}
        try:
            import smtc
            snap = smtc.snapshot()
        except Exception:
            return None
        if not (snap.get("fresh") and snap.get("current_playing") and snap.get("title")):
            return None
        app = snap.get("source") or ""
        if any(g in app for g in GAME_SOURCES):
            return None
        artist, title = snap.get("artist") or "", snap["title"]
        if " - " in title and (not artist or _key(artist) in _key(title.split(" - ")[0])):
            artist, title = [x.strip() for x in title.split(" - ", 1)]
        # Position estimée (valeur de Windows + temps écoulé) : la valeur brute reste
        # souvent figée, et on ne voyait jamais le morceau repartir à 0.
        try:
            pos = smtc.live_position(snap)
        except Exception:
            pos = snap.get("position")
        return {"src": "smtc", "app": app, "artist": artist, "title": title,
                "position": pos, "duration": snap.get("duration"), "vid": None}

    @staticmethod
    def _same(a, b):
        return _key(a["artist"]) == _key(b["artist"]) and _key(a["title"]) == _key(b["title"])

    def _start(self, cur):
        self.play = {"cur": cur, "t": time.time(), "listened": 0.0, "last_seen": time.monotonic(),
                     "last_pos": cur.get("position"), "max_pos": cur.get("position") or 0.0,
                     "bpm_sum": 0.0, "bpm_n": 0, "lyrics": None}

    @staticmethod
    def _need(p):
        """Secondes à écouter pour que ça compte : 30 s, ou la moitié d'un morceau de moins d'une minute."""
        dur = p["cur"].get("duration")
        return MIN_LISTEN if not dur or dur >= 60 else dur * 0.5

    def _counts(self, p):
        """L'écoute vient de passer le seuil : on prévient on_compte une fois (les étapes)."""
        if p.get("counted") or p["listened"] < self._need(p):
            return
        p["counted"] = True
        if self.on_compte is None:
            return
        cur = {**p["cur"], "lyrics": p["lyrics"]}

        def run():
            try:
                self.on_compte(cur, p["t"])
            except Exception as e:
                print(f"[WRAPPED] étapes : {type(e).__name__}: {e}")
        threading.Thread(target=run, daemon=True, name="wrapped-compte").start()

    def _finish(self):
        p, self.play = self.play, None
        if not p:
            return
        cur = p["cur"]
        dur = cur.get("duration")
        if p["listened"] < self._need(p):
            return
        rec = {"t": round(p["t"]), "end": round(p["t"] + p["listened"]), "artist": cur["artist"],
               "title": cur["title"], "src": cur["src"], "app": cur["app"],
               "listened": round(p["listened"], 1),
               "duration": round(dur, 1) if dur else None,
               "max_pos": round(p["max_pos"], 1) if p["max_pos"] else None,
               "bpm": round(p["bpm_sum"] / p["bpm_n"], 1) if p["bpm_n"] else None,
               "lyrics": p["lyrics"], "vid": cur.get("vid")}
        try:
            append_play(rec)
        except Exception as e:
            print(f"[WRAPPED] écriture impossible : {e}")

    def _sample_extras(self):
        try:
            import bpm_source
            b = bpm_source.get_bpm()
            if b:
                self.play["bpm_sum"] += b
                self.play["bpm_n"] += 1
        except Exception:
            pass
        try:
            import lyrics_source
            st = lyrics_source.get_state() or {}
            if st.get("source") and _key(st.get("title"))[:12] in _key(self.play["cur"]["title"]):
                self.play["lyrics"] = st["source"]
        except Exception:
            pass

    def tick(self):
        now = time.monotonic()
        dt = min(now - self.last_tick, 5.0)
        self.last_tick = now
        cur = self._now_playing()
        p = self.play
        if cur is None:
            if p and now - p["last_seen"] > PAUSE_KEEP:
                self._finish()
            return
        if p and self._same(p["cur"], cur):
            pos, last = cur.get("position"), p["last_pos"]
            # Revenu au début après avoir bien avancé : on le réécoute
            if pos is not None and last is not None and last > 30 and pos < 15 and pos + 5 < last:
                self._finish()
                self._start(cur)
                return
            p["listened"] += dt
            p["last_seen"] = now
            p["last_pos"] = pos if pos is not None else last
            p["max_pos"] = max(p["max_pos"], pos or 0)
            if cur.get("duration"):
                p["cur"]["duration"] = cur["duration"]
            # Windows ne signale pas toujours le retour à 0 (morceau en boucle) :
            # écouté plus longtemps que le morceau = nouvelle écoute.
            dur = p["cur"].get("duration")
            if cur["src"] == "smtc" and dur and dur >= 60 and p["listened"] >= dur + LOOP_MARGIN:
                extra = p["listened"] - dur
                p["listened"] = dur
                self._finish()
                self._start(cur)
                self.play["listened"] = extra
                self.play["t"] = time.time() - extra
                return
            self._sample_extras()
            self._counts(p)
            return
        self._finish()
        self._start(cur)

    def current(self):
        p = self.play
        if not p:
            return None
        return {"artist": p["cur"]["artist"], "title": p["cur"]["title"], "src": p["cur"]["src"],
                "listened": round(p["listened"], 1), "counts_from": MIN_LISTEN,
                "started_at": p["t"], "duration": p["cur"].get("duration"), "source": p["lyrics"],
                "playing": time.monotonic() - p["last_seen"] < TICK * 2}

    def run(self):
        while not self._stop.wait(TICK):
            try:
                self.tick()
            except Exception as e:
                print(f"[WRAPPED] erreur du suivi : {type(e).__name__}: {e}")

    def start(self):
        if self._thread:
            return
        self._thread = threading.Thread(target=self.run, daemon=True, name="wrapped")
        self._thread.start()
        import atexit
        atexit.register(self._finish)


tracker = Tracker()


def start():
    tracker.start()


# ── Import du journal ────────────────────────────────────────────────────────

_YT_LINE = re.compile(r"\[YT\] (.+?) — (.*?) @ ([0-9.]+)s")
_START_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) Demarrage launcher")
_PANEL_LINE = re.compile(r"\[PANEL (\d{2}):(\d{2}):(\d{2})\]")


def import_from_log(log_path=LOG_FILE, dry_run=False):
    """Recrée les écoutes passées à partir des lignes [YT] du journal du launcher.

    L'heure :
    - « Demarrage launcher » donne l'heure exacte à chaque démarrage ;
    - à partir du 25 novembre, les lignes [PANEL hh:mm:ss] la redonnent toutes les 30 s ;
    - entre deux, l'ancien code écrivait une ligne [CASCADE] par seconde quand de la
      musique ou Valorant tournait : chaque ligne compte pour 1 s. Les moments sans
      rien (aucune ligne) ne sont pas visibles : l'heure peut alors être en avance,
      jamais au-delà du démarrage suivant. Ces écoutes sont marquées "approx".
    Le temps écouté vient de la position de lecture. Ne réimporte pas ce qui l'a déjà été.
    """
    history = load_history()
    done_until = max((r["t"] for r in history if r.get("src") == "log"), default=0)
    first_live = min((r["t"] for r in history if r.get("src") != "log"), default=float("inf"))

    starts = []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = _START_LINE.match(line)
            if m:
                starts.append(datetime.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M:%S"))

    run = -1
    anchor = None          # dernière heure exacte connue
    since = 0.0            # secondes estimées depuis anchor
    exact = False          # True si l'heure vient d'une ligne [PANEL] récente
    plays, cur = [], None

    def now_est():
        t = anchor + timedelta(seconds=since)
        if run + 1 < len(starts):
            t = min(t, starts[run + 1] - timedelta(seconds=1))
        return t

    def close():
        nonlocal cur
        if cur and cur["listened"] >= MIN_LISTEN:
            plays.append(cur)
        cur = None

    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = _START_LINE.match(line)
            if m:
                run += 1
                anchor, since, exact = starts[run], 0.0, False
                continue
            if anchor is None:
                continue
            m = _PANEL_LINE.search(line)
            if m:
                base = now_est()
                t = base.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=int(m.group(3)))
                if t < base - timedelta(hours=12):
                    t += timedelta(days=1)        # passage de minuit
                elif t > base + timedelta(hours=12):
                    t -= timedelta(days=1)
                anchor, since, exact = t, 0.0, True
            if line.startswith("[CASCADE]"):
                since += line.count("[CASCADE]")
            if "[YT]" not in line:
                continue
            for m in _YT_LINE.finditer(line):
                artist, title, pos = m.group(1).strip(), m.group(2).strip(), float(m.group(3))
                ts = now_est().timestamp()
                same = cur and cur["artist"] == artist and cur["title"] == title
                if same and (pos + 5 < cur["last_pos"] or ts - cur["seen"] > PAUSE_KEEP):
                    close()
                    same = False
                if not same:
                    close()
                    cur = {"t": ts, "artist": artist, "title": title, "last_pos": pos,
                           "listened": 0.0, "seen": ts, "max_pos": pos, "exact": exact}
                    continue
                step = pos - cur["last_pos"]
                if 0 < step <= 30:                 # impressions toutes les ~5 s
                    cur["listened"] += step
                cur["last_pos"] = pos
                cur["max_pos"] = max(cur["max_pos"], pos)
                cur["seen"] = ts
        close()

    recs = []
    for p in plays:
        if p["t"] <= done_until or p["t"] >= first_live:
            continue
        rec = {"t": round(p["t"]), "end": round(p["t"] + p["listened"]), "artist": p["artist"],
               "title": p["title"], "src": "log", "app": "youtube",
               "listened": round(p["listened"], 1), "duration": None,
               "max_pos": round(p["max_pos"], 1), "bpm": None, "lyrics": None, "vid": None}
        if not p["exact"]:
            rec["approx"] = True
        recs.append(rec)
    if not dry_run:
        for r in recs:
            append_play(r)
    return recs


if __name__ == "__main__":
    import sys
    if "--import-log" in sys.argv:
        recs = import_from_log(dry_run="--dry-run" in sys.argv)
        print(f"{len(recs)} écoutes importées depuis {LOG_FILE.name}")
    else:
        period = sys.argv[1] if len(sys.argv) > 1 else "week"
        print(json.dumps(stats(period), ensure_ascii=False, indent=2))
