"""
Vérifie les alertes Valorant après coup : chaque alerte de alerts_log.jsonl est comparée à ce que
l'écran a lu pendant la manche (valorant_screen_log.jsonl).

    python verify_alerts.py              toutes les parties enregistrées
    python verify_alerts.py --jours 1    seulement les dernières 24 h
    python verify_alerts.py --tout       affiche aussi les alertes justes

Ce qui est vérifié :
  - les alertes de manche dont le texte peut se contrôler à l'écran : Retournement, Clutch,
    Clutch en cours, Avantage gâché, Retake, Post-plant, Sans toi, Save, Éclair ;
  - les doublons : le même texte réaffiché à moins de 60 s pendant une partie.
Les autres alertes (stats, sélection, fin de match…) ne se lisent pas à l'écran : elles sont comptées à part.

Une manche se lit ainsi : elle commence quand le score lu à l'écran vaut n-1 manches jouées, et ce qui
est lu après le changement de score (écran de fin de manche) ne compte pas.
"""

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ALERTS = ROOT / "alerts_log.jsonl"
SCREEN = ROOT / "valorant_screen_log.jsonl"


def read_jsonl(path: Path) -> list:
    rows = []
    for p in (path.with_suffix(path.suffix + ".1"), path):     # l'ancien fichier d'abord, s'il a tourné
        if not p.exists():
            continue
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        pass
    return rows


def _pair(v):
    return [int(v[0]), int(v[1])] if isinstance(v, list) and len(v) == 2 and None not in v else None


def rounds_from_screen(rows: list) -> dict:
    """{match: {manche: résumé}} d'après les lectures de l'écran."""
    out = defaultdict(dict)
    for r in rows:
        if r.get("type") != "hud" or not r.get("match") or not isinstance(r.get("round"), int):
            continue
        n = r["round"]
        R = out[r["match"]].setdefault(n, {"alive": [], "spike": False, "dead": False, "timer": None,
                                           "start": None, "end": None, "ended_at": None,
                                           "t0": r["t"], "t1": r["t"], "started_at": None})
        R["t1"] = r["t"]
        score = _pair(r.get("score")) or _pair(r.get("score_riot"))
        if score is None:
            continue
        played = sum(score)
        if played == n - 1:                                   # pendant la manche
            if R["start"] is None:
                R["start"], R["started_at"] = score, r["t"]
            al = _pair(r.get("alive"))
            if al and not r.get("shop"):
                R["alive"].append(al)
            R["spike"] |= bool(r.get("spike"))
            if r.get("spectating") is True and not r.get("shop"):
                R["dead"] = True
            if isinstance(r.get("timer"), (int, float)) and not r.get("spike"):
                R["timer"] = r["timer"]
        elif played == n and R["end"] is None:                # le score vient de changer : fin de manche
            R["end"], R["ended_at"] = score, r["t"]
    for rounds in out.values():
        for n, R in rounds.items():
            nxt = rounds.get(n + 1)
            if R["end"] is None and nxt and nxt.get("start"):
                R["end"], R["ended_at"] = nxt["start"], nxt["started_at"]
            if R["start"] and R["end"] and sum(R["end"]) == sum(R["start"]) + 1:
                R["won"] = R["end"][0] > R["start"][0]
            else:
                R["won"] = None
    return out


NUM = r"(\d)\s*(?:contre|v|vs)\s*(\d)"


def _check(label: str, kind: str, text: str, R: dict):
    """True (juste), False (faux) ou None (pas vérifiable sur cette manche)."""
    al, won = R["alive"], R["won"]
    if label == "Retournement":
        m = re.search(NUM, text)
        if won is None:
            return None
        if not won:
            return False
        if m:
            us, them = int(m.group(1)), int(m.group(2))
            return us >= 1 and [us, them] in al and us - them <= -2
        return any(a[0] >= 1 and a[0] - a[1] <= -2 for a in al)
    if label.startswith("Clutch"):
        m = re.search(r"1\s*(?:contre|v|vs)\s*(\d)|contre\s*(\d)", text)
        vs = int(m.group(1) or m.group(2)) if m else None
        seen = any(a[0] == 1 and a[1] >= 2 and (vs is None or a[1] == vs) for a in al)
        if label == "Clutch en cours":
            return seen
        if not seen:
            return False
        if won is None:
            return None
        return won == (kind != "bad")
    if label == "Avantage gâché":
        m = re.search(NUM, text)
        if won is None:
            return None
        if m:
            a, b = map(int, m.groups())
            return not won and b > 0 and a - b >= 3 and [a, b] in al
        return not won and any(b > 0 and a - b >= 3 for a, b in al)
    if label == "Retake":
        return None if won is None else (won and R["spike"])
    if label == "Post-plant":
        return None if won is None else (not won and R["spike"])
    if label == "Sans toi":
        return None if won is None else (won and R["dead"])
    if label == "Save":
        return None if won is None else (not won and not R["dead"])
    if label == "Éclair":
        return None if R["timer"] is None else R["timer"] >= 70
    return "skip"


ROUND_END_LABELS = {"Retournement", "Avantage gâché", "Retake", "Post-plant", "Sans toi", "Save", "Éclair"}
SCREEN_TOLERANCE = 2.0  # lecture écran parfois publiée après l'alerte


def _timestamp(value):
    try:
        return dt.datetime.fromisoformat(value).timestamp()
    except (TypeError, ValueError):
        return None


def _alert_round(alert, rounds):
    """Sélectionne la manche à partir de l'heure, sans tester le contenu de l'alerte."""
    n = alert["round"]
    if alert.get("round_source") == "alert":
        return n if n in rounds else None
    candidates = [i for i in (n, n - 1) if i in rounds]
    if not candidates:
        return None
    stamp = _timestamp(alert.get("t"))
    label = alert.get("label", "")
    finished = label in ROUND_END_LABELS or (label.startswith("Clutch") and label != "Clutch en cours")
    if stamp is not None and finished:
        endings = {}
        for i in candidates:
            ended = _timestamp(rounds[i]["ended_at"])
            if ended is not None and ended - stamp <= SCREEN_TOLERANCE:
                endings[i] = abs(stamp - ended)
        if endings:
            return min(endings, key=endings.get)
    if label == "Clutch en cours" and n not in rounds and stamp is not None:
        previous = rounds[n - 1]
        start, end = _timestamp(previous["t0"]), _timestamp(previous["t1"])
        if start is None or end is None or not start - SCREEN_TOLERANCE <= stamp <= end + SCREEN_TOLERANCE:
            return None
    return candidates[0]


def _duplicate_runs(items):
    by_text = defaultdict(list)
    for item in items:
        stamp = _timestamp(item.get("t"))
        if stamp is not None:
            by_text[item["text"]].append((stamp, item))
    for stamps in by_text.values():
        first, previous, count = None, None, 0
        for stamp, item in sorted(stamps, key=lambda pair: pair[0]):
            if previous is None or stamp - previous >= 60:
                if count > 1:
                    yield first, count
                first, count = item, 0
            previous = stamp
            count += 1
        if count > 1:
            yield first, count


def verify(alerts: list, screen: list, since: dt.datetime | None = None, show_ok: bool = False) -> str:
    rounds = rounds_from_screen(screen)
    alerts = [a for a in alerts if a.get("match")]
    if since:
        alerts = [a for a in alerts if a.get("t", "") >= since.isoformat()]
    lines, stats = [], Counter()
    by_match = defaultdict(list)
    for a in alerts:
        by_match[a["match"]].append(a)
    for match, items in by_match.items():
        R = rounds.get(match, {})
        head = f"Partie {match[:8]} ({items[0].get('map') or '?'}, {items[0]['t'][:16].replace('T', ' ')})"
        out = []
        for first, count in _duplicate_runs(items):
            out.append(f"  DOUBLON x{count}  [{first['label']}] {first['text'][:70]}")
            stats["doublons"] += count - 1
        for a in items:
            label, n = a.get("label", ""), a.get("round")
            if not isinstance(n, int):
                continue
            chosen = _alert_round(a, R)
            if chosen is None:
                stats["sans lecture d'écran"] += 1
                continue
            selected = R[chosen]
            result = _check(label, a.get("kind", ""), a.get("text", ""), selected)
            if label == "Clutch en cours":
                stamp, ended = _timestamp(a["t"]), _timestamp(selected["ended_at"])
                if stamp is not None and ended is not None and stamp >= ended:
                    result = False
            if result == "skip":
                stats["non vérifiables"] += 1
            elif result is True:
                stats["justes"] += 1
                if show_ok:
                    out.append(f"  ok          {a['t'][11:19]} manche {chosen} [{label}] {a['text'][:60]}")
            elif result is False:
                stats["fausses"] += 1
                seen = selected["alive"]
                worst = min(seen, key=lambda x: (x[0] - x[1], x[0])) if seen else None
                out.append(f"  FAUSSE      {a['t'][11:19]} manche {chosen} [{label}] {a['text'][:60]}"
                           f"\n              écran : {len(seen)} lectures, pire moment {worst}, "
                           f"spike {'oui' if selected['spike'] else 'non'}, gagnée {selected['won']}")
            else:
                stats["incertaines"] += 1
        if out:
            lines.append(head)
            lines.extend(out)
    summary = (f"{len(alerts)} alertes en partie : {stats['justes']} justes, {stats['fausses']} fausses, "
               f"{stats['incertaines']} incertaines (lecture incomplète), {stats['doublons']} en double, "
               f"{stats['non vérifiables']} pas vérifiables à l'écran, {stats['sans lecture d\'écran']} sans lecture d'écran.")
    if stats["doublons"]:
        summary += ("\nUne seule page du dashboard laissée en arrière-plan peut retarder des alertes. "
                    "Dans certaines conditions, Chrome ne vérifie ses minuteurs qu'une fois par minute.")
    return "\n".join(lines + ["", summary])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Vérifie les alertes Valorant avec la lecture de l'écran.")
    ap.add_argument("--jours", type=float, help="seulement les N derniers jours")
    ap.add_argument("--tout", action="store_true", help="affiche aussi les alertes justes")
    args = ap.parse_args(argv)
    since = dt.datetime.now() - dt.timedelta(days=args.jours) if args.jours else None
    alerts, screen = read_jsonl(ALERTS), read_jsonl(SCREEN)
    if not alerts:
        print("Pas encore d'alertes enregistrées (alerts_log.jsonl).")
        return 0
    print(verify(alerts, screen, since, args.tout))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
