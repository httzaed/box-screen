"""La journée vue par Phospho : le briefing du matin et le générique de fin.

Tout vient des fichiers déjà tenus par le projet, sans réseau et sans appel à l'IA :
  - la musique : listening_history.jsonl (les mêmes écoutes que le Wrapped) ;
  - Valorant   : valorant_history.json (les parties à manches et les RR gagnés ou perdus) ;
  - son humeur : phospho_humeur.json.

La journée de Phospho va de 5 h du matin à 5 h le lendemain, comme son humeur : une partie ou un morceau
à 2 h du matin compte pour la veille.

    briefing()   la phrase du premier lancement du jour, sur la journée d'hier (None s'il ne s'est rien passé)
    generique()  les rubriques du générique de fin, sur la journée en cours

Essai à la main : python phospho_journee.py
"""
import datetime as _dt
import json
import time
from collections import Counter

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
# Modes sans manches (deathmatch, escarmouche…) : pas comptés comme des parties, comme dans l'écran Stats
SANS_MANCHES = ("deathmatch", "hurm", "skirmish", "ggteam", "snowball", "abilitydraft")
CAST = 6                       # artistes cités au générique
HUMEURS = {"rayonnant": "Moi, je pète la forme.", "content": "Moi, ça va bien.", "normal": "Moi, ça va.",
           "maussade": "Moi, bof ce matin.", "ronchon": "Moi, je boude un peu."}
HUMEURS_SOIR = {"rayonnant": "rayonnant", "content": "content", "normal": "tranquille", "maussade": "maussade",
                "ronchon": "ronchon"}


# ── La journée ───────────────────────────────────────────────────────────────

def bounds(day):
    """Début et fin (en secondes) de la journée de Phospho « AAAA-MM-JJ » : de 5 h à 5 h le lendemain."""
    start = _dt.datetime.fromisoformat(day).replace(hour=5)
    return start.timestamp(), (start + _dt.timedelta(days=1)).timestamp()


def today(now=None):
    import phospho_humeur
    return phospho_humeur.day_at(time.time() if now is None else now)


def yesterday(now=None):
    return (_dt.date.fromisoformat(today(now)) - _dt.timedelta(days=1)).isoformat()


def _pluriel(n, mot):
    return f"{n} {mot}" + ("s" if n > 1 else "")


def _minutes(m):
    m = int(round(m))
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def _fois(n):
    return "une fois" if n == 1 else f"{n} fois"


# ── Musique ──────────────────────────────────────────────────────────────────

def music(start, end, plays=None):
    """Les écoutes de musique entre deux instants : minutes, artistes (les plus écoutés d'abord), morceau du jour."""
    import wrapped
    if plays is None:
        plays = wrapped._prepare(wrapped.load_history())
    rows = [p for p in plays if start <= p["t"] < end]
    names, titles = {}, {}
    minutes, counts, listened = Counter(), Counter(), Counter()
    for p in rows:
        names.setdefault(p["ak"], Counter())[p["a"]] += 1
        titles.setdefault(p["tk"], Counter())[p["ti"]] += 1
        seconds = float(p.get("listened") or 0)
        minutes[p["ak"]] += seconds / 60
        counts[p["tk"]] += 1
        listened[p["tk"]] += seconds
    name = lambda ak: names[ak].most_common(1)[0][0]
    out = {"ecoutes": len(rows), "morceaux": len(counts), "minutes": round(sum(minutes.values())),
           "artistes": [{"artiste": name(ak), "minutes": round(m)} for ak, m in minutes.most_common() if round(m) >= 1],
           "top": None}
    if counts:
        tk = max(counts, key=lambda k: (counts[k], listened[k]))
        out["top"] = {"titre": titles[tk].most_common(1)[0][0], "artiste": name(tk.split("|")[0]), "fois": counts[tk]}
    return out


# ── Valorant ─────────────────────────────────────────────────────────────────

def _history():
    import phospho_outils
    try:
        data = json.loads(phospho_outils.MATCHES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {}
    if not isinstance(data, dict):
        return [], {}
    rows = data.get("rows")
    rows = list(rows.values()) if isinstance(rows, dict) else rows or []
    elo = data.get("elo") if isinstance(data.get("elo"), dict) else {}
    return [r for r in rows if isinstance(r, dict) and r.get("at")], elo


def valorant(start, end, history=None):
    """Les parties à manches entre deux instants : bilan, agent le plus joué, map la plus jouée, RR gagnés ou perdus."""
    import phospho_outils
    rows, elo = _history() if history is None else history
    day = []
    for r in rows:
        t = phospho_outils._ts(r["at"])
        if t is not None and start <= t < end and not str(r.get("mode") or "").startswith(SANS_MANCHES):
            day.append(r)
    won = sum(1 for r in day if int(r.get("rw") or 0) > int(r.get("rl") or 0))
    lost = sum(1 for r in day if int(r.get("rw") or 0) < int(r.get("rl") or 0))
    out = {"parties": len(day), "victoires": won, "defaites": lost, "nuls": len(day) - won - lost,
           "agent": None, "map": None, "rr": None}
    for label in ("agent", "map"):
        seen = Counter(str(r[label]) for r in day if r.get(label) and r[label] != "Unknown")
        if seen:
            out[label] = {"nom": seen.most_common(1)[0][0], "parties": seen.most_common(1)[0][1]}
    earned = []
    for e in elo.values():
        t = phospho_outils._ts(e.get("at")) if isinstance(e, dict) else None
        if t is not None and start <= t < end and isinstance(e.get("earned"), int):
            earned.append(e["earned"])
    if earned:
        out["rr"] = sum(earned)
    return out


def _bilan(v):
    parts = [_pluriel(v["victoires"], "victoire"), _pluriel(v["defaites"], "défaite")]
    if v["nuls"]:
        parts.append(_pluriel(v["nuls"], "nul"))
    return ", ".join(parts[:-1]) + " et " + parts[-1]


def _rr(rr):
    if rr is None:
        return ""
    if not rr:
        return "RR inchangés"
    return f"{abs(rr)} RR " + ("gagné" if rr > 0 else "perdu") + ("s" if abs(rr) > 1 else "")


# ── Le briefing du matin ─────────────────────────────────────────────────────

def briefing(now=None, *, plays=None, history=None, level=None):
    """La phrase du premier lancement du jour sur la journée d'hier, ou None s'il ne s'est rien passé hier."""
    now = time.time() if now is None else now
    start, end = bounds(yesterday(now))
    m, v = music(start, end, plays), valorant(start, end, history)
    parts = []
    if v["parties"]:
        rr = _rr(v["rr"])
        parts.append(f"Hier : {_pluriel(v['parties'], 'partie')}, {_bilan(v)}" + (f", {rr}" if rr else "") + ".")
    top = m["top"]
    lead = "Ton" if parts else "Hier, ton"
    if top and top["fois"] >= 2:
        parts.append(f"{lead} morceau : « {top['titre']} » de {top['artiste']}, {_fois(top['fois'])}.")
    elif m["artistes"] and m["artistes"][0]["minutes"] >= 5:
        first = m["artistes"][0]
        parts.append(("Tu" if parts else "Hier, tu") + f" as surtout écouté {first['artiste']}, "
                     f"{_minutes(first['minutes'])}.")
    if not parts:
        return None
    if level is None:
        import phospho_humeur
        level = phospho_humeur.snapshot(now)["niveau"]
    return " ".join(["Salut Hedi.", *parts, HUMEURS.get(level, HUMEURS["normal"])])


# ── Le générique de fin ──────────────────────────────────────────────────────

def _exchanges(start, end):
    """Combien de fois Hedi a parlé à Phospho dans la journée."""
    import phospho_conversation
    count = 0
    try:
        with open(phospho_conversation.FILE, encoding="utf-8") as f:
            for line in f:
                try:
                    at = json.loads(line).get("at")
                except ValueError:
                    continue
                if isinstance(at, (int, float)) and start <= at < end:
                    count += 1
    except OSError:
        pass
    return count


def generique(now=None, *, plays=None, history=None, mood=None, exchanges=None):
    """Le générique de la journée en cours : des rubriques de lignes [à gauche, à droite], comme au cinéma."""
    now = time.time() if now is None else now
    day = today(now)
    start, end = bounds(day)
    m, v = music(start, end, plays), valorant(start, end, history)
    if mood is None:
        import phospho_humeur
        mood = phospho_humeur.snapshot(now)
    if exchanges is None:
        exchanges = _exchanges(start, end)
    date = _dt.date.fromisoformat(day)
    sections = []
    if m["artistes"]:
        sections.append({"titre": "Avec", "lignes": [[a["artiste"], _minutes(a["minutes"])] for a in m["artistes"][:CAST]]})
    if m["top"] and m["top"]["fois"] >= 2:
        top = m["top"]
        sections.append({"titre": "Le morceau du jour",
                         "lignes": [[top["titre"], f"{top['artiste']} · {_fois(top['fois'])}"]]})
    if v["parties"]:
        lines = []
        if v["agent"]:
            lines.append([v["agent"]["nom"], _pluriel(v["agent"]["parties"], "partie")])
        lines.append(["Bilan", _bilan(v)])
        if v["rr"] is not None:
            lines.append(["RR", f"{v['rr']:+d}"])
        if v["map"]:
            lines.append(["Décor principal", v["map"]["nom"]])
        sections.append({"titre": "Sur le terrain", "lignes": lines})
    extras = []
    if m["ecoutes"]:
        extras.append(["Musique", _minutes(m["minutes"])])
        extras.append(["Morceaux différents", str(m["morceaux"])])
    if exchanges:
        extras.append(["Questions à Phospho", str(exchanges)])
    if extras:
        sections.append({"titre": "En chiffres", "lignes": extras})
    feelings = [[str(reason), ""] for reason in (mood.get("raisons") or [])[:3]]
    sections.append({"titre": "Phospho, ce soir", "lignes": [[HUMEURS_SOIR.get(mood.get("niveau"), "tranquille"), ""],
                                                             *feelings]})
    return {"jour": f"{JOURS[date.weekday()]} {date.day} {MOIS[date.month - 1]}",
            "calme": not (m["ecoutes"] or v["parties"]),
            "sections": sections, "fin": "Réalisé par Hedi"}


if __name__ == "__main__":
    print(briefing() or "Rien hier : pas de briefing.")
    print(json.dumps(generique(), ensure_ascii=False, indent=2))
