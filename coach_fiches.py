"""Fiches de coaching Valorant : une fiche par match, rangée dans le dossier de sa session.

    coaching/
      2026-12-05_session-1/
        _session.md                          le bilan de la session et la liste des matchs
        14h18_Haven_Hush_defaite_10-13.md    un match : résumé, instants manqués, bons moments, manche par manche

Les fiches sont écrites à partir du récap de fin de match (valorant_recaps.json), sans IA et sans réseau.
La zone de chaque mort (« A Main ») vient des plans gardés sur le disque par valorant_maps.py : s'ils manquent,
la fiche est écrite sans zone. Le bilan par map et par zone de tout l'historique est dans coaching/_deathmap.md.
Elles servent de matière à un coaching fait plus tard, à froid : rien n'est affiché ni dit pendant une partie.

Une session = des matchs qui s'enchaînent avec moins de 2 h entre la fin de l'un et le début du suivant.
La journée de jeu va de 8 h à 8 h, comme dans le reste de Box Screen : un match à 2 h du matin compte pour la veille.

Les sorts viennent du journal de l'écran (valorant_screen_log.jsonl) : sorts prêts et charges, case par case\n(ordre du jeu : sort 1, sort 2, signature, ulti ; les lettres des touches de Hedi ne comptent pas).
Riot ne dit pas quand un sort est lancé, l'écran si. Sans journal pour ce match, la fiche est écrite sans sorts.

À la main :  python3 coach_fiches.py            (ré)écrit les fiches de tous les récaps gardés
"""
import datetime as _dt
import json
import os
import re
import threading
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "coaching"
INDEX = FOLDER / "index.json"               # identifiant de match → fichier, pour ne jamais écrire deux fois le même
RECAPS = ROOT / "valorant_recaps.json"
HISTORY = ROOT / "valorant_history.json"
SCREEN_LOG = ROOT / "valorant_screen_log.jsonl"   # ce que valo_hud lit sur l'écran pendant la partie (et son .1)

DAY_START_HOUR = 8                           # comme valorant_source.DAY_START_HOUR
SESSION_GAP_S = 2 * 3600                     # comme valorant_source.SESSION_GAP_S
HALF = {"Compétition": 12, "Non classé": 12, "Premier": 12, "Swiftplay": 4, "Vélocité": 4}
NO_SHEET = ("Deathmatch", "Combat à mort")   # pas d'équipes ni de manches : pas de fiche
TEAM_ECO = (7500, 19500)                     # équipement de l'équipe à 5 : éco < 7 500 ≤ force < 19 500 ≤ achat complet
FULL_BUY = 3900                              # équipement d'un joueur : fusil et armure lourde
LIGHT_BUY = 2000
TRADE_MS = 5000                              # une mort est « vengée » si le tueur meurt dans les 5 s
ADVANTAGE = 2                                # joueurs d'avance pour parler d'un avantage
LEAD = 4                                     # manches d'avance pour parler d'une avance au score

WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]
_lock = threading.Lock()                     # une seule écriture à la fois (deux récaps peuvent arriver ensemble)
RESULTS = {"win": "Victoire", "loss": "Défaite", "draw": "Nul"}
ENDS = {"elim": "élimination", "defuse": "spike désamorcée", "spike": "spike explosée", "time": "temps écoulé"}
SIDES = {"atk": "attaque", "def": "défense"}
PARTS = {"combat": "combat", "degats": "dégâts", "kast": "KAST", "survie": "survie", "entrees": "entrées",
         "impact": "impact", "assists": "assists"}
MODE_NAMES = {"Skirmish2v2": "Escarmouche 2v2", "Skirmish": "Escarmouche"}


# ── Petits outils ────────────────────────────────────────────────────────────

def _local(iso):
    try:
        return _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError):
        return None


def game_day(iso):
    t = _local(iso)
    return (t - _dt.timedelta(hours=DAY_START_HOUR)).date() if t else None


def _clock(ms):
    """Temps dans la manche : 65 000 ms → « 1:05 »."""
    s = max(0, int(ms or 0)) // 1000
    return f"{s // 60}:{s % 60:02d}"


def _date(day):
    return f"{WEEKDAYS[day.weekday()]} {day.day}{'er' if day.day == 1 else ''} {MONTHS[day.month - 1]} {day.year}"


def _slug(text):
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-") or "x"


def _rank(n):
    return f"{n}{'er' if n == 1 else 'e'}" if isinstance(n, int) else "?"


def _n(n, word, plural=None):
    return f"{n} {word if n <= 1 else plural or word + 's'}"


def _zone(map_name, pos):
    """Le repère de la map le plus proche d'une position [x, y] : « A Main ». Vide si la position ou le plan manque."""
    if not pos:
        return ""
    try:
        import valorant_maps
        return valorant_maps.zone_at(map_name, pos)
    except Exception:
        return ""


def _eco(value, size=5):
    """Type d'achat d'une équipe : éco, force ou achat complet (seuils de Box Screen, ramenés à la taille de l'équipe)."""
    if not value:
        return ""
    low, high = (x * size / 5 for x in TEAM_ECO)
    return "éco" if value < low else "force" if value < high else "complet"


# ── Lecture d'un match ───────────────────────────────────────────────────────

def _sides(recap, start=None):
    """Mon côté à chaque manche : « atk », « def » ou "" si on ne sait pas.
    start : mon côté à la manche 1 s'il est connu (historique). Sinon on le déduit de qui pose la spike."""
    rounds, players = recap.get("rounds") or [], recap.get("players") or []
    half = HALF.get(recap.get("mode"))
    seen = {}                                     # manche → mon côté, quand la spike a été posée
    for r in rounds:
        who = (r.get("plant") or {}).get("p")
        if isinstance(who, int) and 0 <= who < len(players):
            seen[r["n"]] = "atk" if players[who].get("team") == "ally" else "def"
    if not half:
        return [seen.get(r["n"], "") for r in rounds]

    def first_half_like(n):                       # la manche n se joue-t-elle du même côté que la manche 1 ?
        i = n - 1
        return i < half or (i >= 2 * half and (i - 2 * half) % 2 == 0)

    if start not in ("atk", "def"):
        votes = [side if first_half_like(n) else ("def" if side == "atk" else "atk") for n, side in seen.items()]
        start = max(set(votes), key=votes.count) if votes else ""
    if not start:
        return ["" for _ in rounds]
    other = "def" if start == "atk" else "atk"
    return [start if first_half_like(r["n"]) else other for r in rounds]


def _round(r, players, me, side, score_before):
    """Tout ce qu'on peut dire d'une manche, de mon point de vue."""
    team = [p.get("team") for p in players]
    alive = {"ally": team.count("ally"), "enemy": team.count("enemy")}
    size = alive["ally"]
    kf = sorted((k for k in r.get("kf") or [] if isinstance(k.get("v"), int) and 0 <= k["v"] < len(players)),
                key=lambda k: k.get("t") or 0)
    plant, defuse = r.get("plant") or {}, r.get("defuse") or {}
    plant_t = plant.get("t") if plant.get("t") is not None else None
    planted_by_us = isinstance(plant.get("p"), int) and team[plant["p"]] == "ally" if plant else None
    out = {"n": r.get("n"), "win": bool(r.get("win")), "kind": r.get("kind") or "", "side": side,
           "ceremony": r.get("ceremony") or "", "score_before": score_before,
           "eco_us": r.get("eco_ally") or 0, "eco_them": r.get("eco_enemy") or 0, "size": size,
           "plant_t": plant_t, "plant_site": plant.get("site") or "", "planted_by_us": planted_by_us,
           "defused": bool(defuse), "steps": [], "my_kills": [], "death": None, "first_kill": False,
           "first_death": False, "clutch": None, "best_lead": None, "worst_gap": None, "plant_state": None,
           "plant_me_alive": None, "revived": False}
    mine = (r.get("pl") or [None] * len(players))[me] or {}
    out.update(weapon=mine.get("w") or r.get("weapon") or "", armor=mine.get("ar") or "", value=mine.get("val"),
               left=mine.get("rem"), damage=mine.get("dmg"))
    others = sorted(p.get("val") for i, p in enumerate(r.get("pl") or []) if p and i != me
                    and team[i] == "ally" and p.get("val") is not None)
    out["team_value"] = others[len(others) // 2] if others else None           # achat médian de mes coéquipiers
    first_real = next((k for k in kf if isinstance(k.get("k"), int) and not k.get("tk")), None)
    out["first_kill"] = bool(first_real and first_real["k"] == me)
    out["first_death"] = bool(kf and kf[0]["v"] == me)
    plant_done = False
    dead = set()
    for k in kf:
        t = k.get("t") or 0
        if plant_t is not None and not plant_done and t >= plant_t:
            plant_done = True
            out["plant_state"] = (alive["ally"], alive["enemy"])
            out["plant_me_alive"] = out["death"] is None
        victim = k["v"]
        mark = ""
        if victim in dead:
            # Un joueur réanimé (Sage, Clove) meurt une 2e fois : on ne sait pas quand il est revenu,
            # donc le compte ne bouge pas et la manche est marquée (les comptes y sont approximatifs).
            out["revived"] = True
            out["steps"].append(f"{alive['ally']}v{alive['enemy']}r")
            if victim == me and out["death"]:
                out["death"]["t"] = t
            continue
        dead.add(victim)
        alive[team[victim]] -= 1
        if victim == me:
            killer = k.get("k") if isinstance(k.get("k"), int) else None
            traded = killer is not None and any(
                x["v"] == killer and isinstance(x.get("k"), int) and team[x["k"]] == "ally"
                and 0 <= (x.get("t") or 0) - t <= TRADE_MS for x in kf)
            out["death"] = {"t": t, "by": players[killer].get("agent") if killer is not None else "",
                            "weapon": k.get("w") or "", "traded": traded, "after_plant": plant_done,
                            "state": (alive["ally"], alive["enemy"]), "at": k.get("at"), "from": k.get("from")}
            mark = "x"
        elif k.get("k") == me and not k.get("tk") and team[victim] == "enemy":
            out["my_kills"].append({"t": t, "victim": players[victim].get("agent") or "", "weapon": k.get("w") or ""})
            mark = "+"
        out["steps"].append(f"{alive['ally']}v{alive['enemy']}{mark}")
        gap = alive["ally"] - alive["enemy"]
        if alive["enemy"] > 0 and gap >= ADVANTAGE and (out["best_lead"] is None or gap > out["best_lead"]["gap"]):
            out["best_lead"] = {"gap": gap, "state": (alive["ally"], alive["enemy"]), "t": t,
                                "me_alive": out["death"] is None}
        if alive["ally"] > 0 and -gap >= ADVANTAGE and (out["worst_gap"] is None or -gap > out["worst_gap"]["gap"]):
            out["worst_gap"] = {"gap": -gap, "state": (alive["ally"], alive["enemy"]), "t": t,
                                "me_alive": out["death"] is None}
        # Seul contre N. En 2 contre 2, un contre un n'est pas un clutch : il faut au moins 2 adversaires.
        if (out["clutch"] is None and alive["ally"] == 1 and out["death"] is None and size > 1
                and alive["enemy"] >= (1 if size > 2 else 2)):
            out["clutch"] = {"vs": alive["enemy"], "t": t, "after_plant": plant_done, "kills": 0}
        elif out["clutch"] is not None and mark == "+":
            out["clutch"]["kills"] += 1
    if plant_t is not None and not plant_done:
        out["plant_state"] = (alive["ally"], alive["enemy"])
        out["plant_me_alive"] = out["death"] is None
    # Fin de la manche (pour les sorts lus sur l'écran) : désamorçage, explosion, ou dernier mort.
    ends = [k.get("t") or 0 for k in kf] + ([defuse["t"]] if defuse.get("t") is not None else [])
    if out["kind"] == "spike" and plant_t is not None:
        ends.append(plant_t + 45000)
    out["end_t"] = max(ends) if ends else None
    return out


def analyse(recap, start=None):
    """Le match relu manche par manche : {"rounds", "missed", "good", "halves", ...}. Ne lève pas sur un récap incomplet."""
    players = [p for p in recap.get("players") or [] if isinstance(p, dict)]
    me = next((i for i, p in enumerate(players) if p.get("self")), None)
    rounds_in = [r for r in recap.get("rounds") or [] if isinstance(r, dict)]
    out = {"rounds": [], "missed": [], "good": [], "halves": [], "lead_lost": None, "comeback": None}
    if me is None or not rounds_in:
        return out
    sides = _sides(recap, start)
    won = lost = 0
    for r, side in zip(rounds_in, sides):
        info = _round(r, players, me, side, (won, lost))
        won, lost = won + info["win"], lost + (not info["win"])
        info["score_after"] = (won, lost)
        out["rounds"].append(info)

    for r in out["rounds"]:
        n = r["n"]
        c, d = r["clutch"], r["death"]
        if c and not r["win"]:
            how = (f"mort à {_clock(d['t'])}" if d else ENDS.get(r["kind"], "manche perdue"))
            text = (f"Clutch perdu : seul contre {c['vs']} à {_clock(c['t'])}"
                    f"{', spike posée' if c['after_plant'] else ''}, {_n(c['kills'], 'kill')} ensuite, {how}.")
            out["missed"].append({"n": n, "kind": "clutch perdu", "text": text})
        elif c and r["win"]:
            out["good"].append({"n": n, "kind": "clutch gagné",
                                "text": f"Clutch gagné : seul contre {c['vs']} à {_clock(c['t'])}, "
                                        f"{_n(c['kills'], 'kill')} ensuite."})
        lead = r["best_lead"]
        if lead and not r["win"] and lead["me_alive"]:          # sans moi, c'est l'affaire de mes coéquipiers
            a, e = lead["state"]
            mine = f"je meurs à {_clock(d['t'])}" if d else "je finis vivant"
            out["missed"].append({"n": n, "kind": "avantage perdu",
                                  "text": f"Avantage perdu : {a} contre {e} à {_clock(lead['t'])}, manche perdue ({mine})."})
        gap = r["worst_gap"]
        if gap and r["win"] and gap["me_alive"] and not c:      # le clutch gagné est déjà compté à part
            a, e = gap["state"]
            mine = f" avec {len(r['my_kills'])} kills de ma part" if len(r["my_kills"]) >= 2 else ""
            out["good"].append({"n": n, "kind": "manche retournée",
                                "text": f"Manche retournée : {a} contre {e} à {_clock(gap['t'])}, gagnée quand même{mine}."})
        if r["first_death"] and d and not d["traded"]:
            out["missed"].append({"n": n, "kind": "première mort",
                                  "text": f"Première mort de la manche à {_clock(d['t'])}, pas vengée "
                                          f"(tué par {d['by'] or 'la spike'}{', ' + d['weapon'] if d['weapon'] else ''})"
                                          f"{', manche perdue' if not r['win'] else ''}."})
        if d and not r["my_kills"] and (r["damage"] or 0) == 0 and (r["value"] or 0) >= FULL_BUY and not r["first_death"]:
            out["missed"].append({"n": n, "kind": "mort sans dégâts",
                                  "text": f"Mort à {_clock(d['t'])} sans aucun dégât, avec un achat complet "
                                          f"({r['weapon'] or 'arme inconnue'})."})
        if r["planted_by_us"] and not r["win"] and r["plant_state"] and r["plant_me_alive"]:
            a, e = r["plant_state"]
            if a >= e:
                out["missed"].append({"n": n, "kind": "après-pose perdue",
                                      "text": f"Spike posée à {a} contre {e} ({_clock(r['plant_t'])}"
                                              f"{', site ' + r['plant_site'] if r['plant_site'] else ''}), "
                                              f"puis manche perdue ({ENDS.get(r['kind'], r['kind'])})."})
        us, them = _eco(r["eco_us"], r["size"]), _eco(r["eco_them"], r["size"])
        if us == "complet" and them == "éco" and not r["win"]:
            out["missed"].append({"n": n, "kind": "perdu contre une éco",
                                  "text": f"Manche perdue contre une éco : {r['eco_us']} d'équipement contre {r['eco_them']}."})
        if us == "éco" and them == "complet" and r["win"]:
            out["good"].append({"n": n, "kind": "éco gagnée",
                                "text": f"Éco gagnée : {r['eco_us']} d'équipement contre {r['eco_them']}."})
        value, mates, left = r["value"], r["team_value"], r["left"]
        if value is not None and mates is not None and r["eco_us"]:
            if value >= FULL_BUY and mates < LIGHT_BUY:
                out["missed"].append({"n": n, "kind": "achat à contretemps",
                                      "text": f"Achat complet ({value}) alors que l'équipe économise "
                                              f"(achat médian {mates}){', manche perdue' if not r['win'] else ''}."})
            elif value < LIGHT_BUY and mates >= FULL_BUY and (left or 0) >= FULL_BUY:
                out["missed"].append({"n": n, "kind": "achat à contretemps",
                                      "text": f"Pas d'achat ({value}) alors que l'équipe achète (médian {mates}) "
                                              f"et qu'il me restait {left} crédits."})
        if len(r["my_kills"]) >= 3:
            out["good"].append({"n": n, "kind": "multi-kill",
                                "text": f"{len(r['my_kills'])} kills dans la manche"
                                        f"{'' if r['win'] else ' (manche perdue quand même)'}."})
        if r["first_kill"] and r["win"]:
            out["good"].append({"n": n, "kind": "premier kill", "text": "Premier kill de la manche, manche gagnée."})
        if r["revived"]:                                # un joueur est revenu : les « seul contre N » sont à vérifier
            for item in out["missed"] + out["good"]:
                if item["n"] == n and item["kind"] in ("clutch perdu", "clutch gagné", "avantage perdu",
                                                       "manche retournée", "après-pose perdue"):
                    item["text"] += " (Compte approximatif : une réanimation dans la manche.)"

    # Mi-temps et prolongation
    half = HALF.get(recap.get("mode"))
    if half:
        blocks = [("1re mi-temps", out["rounds"][:half]), ("2e mi-temps", out["rounds"][half:2 * half]),
                  ("Prolongation", out["rounds"][2 * half:])]
        for name, rs in blocks:
            if rs:
                side = rs[0]["side"] if name != "Prolongation" else ""
                out["halves"].append({"name": name, "side": side, "won": sum(r["win"] for r in rs),
                                      "lost": sum(not r["win"] for r in rs)})
    # Avance perdue ou remontée, au score
    best = max(((r["score_after"][0] - r["score_after"][1], r) for r in out["rounds"]), key=lambda x: x[0])
    worst = min(((r["score_after"][0] - r["score_after"][1], r) for r in out["rounds"]), key=lambda x: x[0])
    if recap.get("result") == "loss" and best[0] >= LEAD:
        out["lead_lost"] = best[1]["score_after"]
    if recap.get("result") == "win" and worst[0] <= -LEAD:
        out["comeback"] = worst[1]["score_after"]
    return out


# ── Écriture d'une fiche ─────────────────────────────────────────────────────

def _count(items):
    kinds = {}
    for item in items:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    return ", ".join(f"{n} × {kind}" for kind, n in sorted(kinds.items(), key=lambda x: -x[1]))


def _rr(recap, earned=None):
    rr = recap.get("rr") if isinstance(recap.get("rr"), dict) else None
    if rr and rr.get("earned") is not None:
        return f"{rr['earned']:+d} RR ({rr.get('tier') or ''}, {rr.get('before')} → {rr.get('after')})".replace(" (, ", " (")
    return f"{int(earned):+d} RR" if isinstance(earned, (int, float)) else ""


# ── Mes sorts, lus sur l'écran ───────────────────────────────────────────────

SLOTS = ("Q", "E", "C", "X")                # cases du HUD dans l'ordre du jeu (noms de valo_hud, pas les touches)
SLOT_NAMES = ("sort 1", "sort 2", "signature", "ulti")
KITS = {"Miks": ("M-pulse", "Harmonize", "smokes", "ulti"),
        "Omen": ("Shrouded Step", "Paranoia", "smokes", "ulti"),
        "Brimstone": ("Stim Beacon", "Incendiary", "smokes", "ulti"),
        "Clove": ("Pick-me-up", "Meddle", "smokes", "ulti"),
        "Hush": ("Flow", "Flashbulb", "Displacement", "Suspension")}
SMOKERS = {"Miks", "Omen", "Brimstone", "Clove"}   # contrôleurs : leur signature (3e case) est leurs smokes
SMOKE = "C"                                  # chez ces contrôleurs, les smokes sont la signature (3e case)
USE_MIN_S = 1.0                              # un sort éteint moins d'1 s : lecture ratée, pas un sort lancé
EARLY_MS = 15000                             # smokes « tout de suite » : dans les 15 premières secondes


def screen_rows(match_ids, path=None):
    """{match: [lignes « hud » du journal de l'écran]} pour ces matchs (journal courant et son .1)."""
    path = Path(path) if path else SCREEN_LOG
    wanted = {m for m in match_ids if m}
    out = {}
    for f in (path.with_suffix(".jsonl.1"), path):
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    if '"hud"' not in line or not any(m in line for m in wanted):
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("type") == "hud" and row.get("match") in wanted:
                        out.setdefault(row["match"], []).append(row)
        except OSError:
            continue
    return out


def _ts(iso):
    try:
        return _dt.datetime.fromisoformat(str(iso)).timestamp()
    except ValueError:
        return None


def _counts(r):
    """Charges prêtes par case : lues si le journal les a, sinon 1 ou 0 (sort allumé ou pas)."""
    ch, ab = r.get("charges"), r.get("abilities")
    if isinstance(ch, dict):
        return {k: int(ch.get(k) or 0) for k in SLOTS}
    if isinstance(ab, dict):
        return {k: int(bool(ab.get(k))) for k in SLOTS}
    return None


def _names(agent):
    return dict(zip(SLOTS, KITS.get(agent, SLOT_NAMES)))


def _say(state, names):
    """« smokes ×2, Harmonize » : les sorts prêts, dans l'ordre des cases."""
    if not state:
        return ""
    return ", ".join(names[k] + (f" ×{state[k]}" if state[k] > 1 else "") for k in SLOTS if state[k])


def sorts(rows, rounds):
    """Mes sorts manche par manche : {n: {"start", "uses", "plant", "death"}}.
    rows : lignes « hud » du match. rounds : les manches de analyse() (pose, fin, ma mort).
    start = charges prêtes au début de l'action ({case: nombre}), uses = [(case, ms, charges lancées)],
    plant / death = charges encore prêtes à la pose / juste avant ma mort (None si ça ne s'applique pas)."""
    by = {}
    for r in rows or []:
        t = _ts(r.get("t"))
        if t is not None and isinstance(r.get("round"), int):
            by.setdefault(r["round"], []).append((t, r))
    out = {}
    for info in rounds:
        rs = sorted(by.get(info["n"]) or [], key=lambda x: x[0])
        if not rs:
            continue
        # Début de l'action : le minuteur de la manche (100 s) est lu, ou à défaut la pose de spike.
        start = next((t - (100 - r["timer"]) for t, r in rs if isinstance(r.get("timer"), (int, float))
                      and 45 < r["timer"] <= 100 and not r.get("spike") and not r.get("shop")), None)
        if start is None and info.get("plant_t") is not None:
            start = next((t - info["plant_t"] / 1000 for t, r in rs if r.get("spike")), None)
        if start is None:
            continue
        stop = info["death"]["t"] if info.get("death") else info.get("end_t")
        end = start + stop / 1000 - (1.0 if info.get("death") else 0) if stop is not None else None
        state, first, moves, timeline = None, None, {k: [] for k in SLOTS}, []
        for t, r in rs:
            if end is not None and t >= end:
                break
            cur = _counts(r)
            if cur is None or r.get("health") is None or r.get("spectating") or r.get("shop"):
                continue
            if t <= start:
                state = cur                          # fin de la phase d'achat : ce qui est acheté
                continue
            if first is None:
                first = dict(state or cur)
                state = dict(first)
            if sum(cur[k] < state[k] for k in SLOTS) >= 3:
                continue                             # trois sorts qui baissent d'un coup : HUD caché (carte, Tab)
            for k in SLOTS:
                if state[k] != cur[k]:
                    moves[k].append((t, state[k], cur[k]))
            state = cur
            timeline.append((t, cur))
        if first is None:
            continue
        uses = []
        for k, ch in moves.items():
            for i, (t, before, after) in enumerate(ch):
                if after >= before:
                    continue
                back = next((t2 for t2, _, a2 in ch[i + 1:] if a2 >= before), None)
                if back is None or back - t >= USE_MIN_S:
                    uses.append((k, int((t - start) * 1000), before - after))
        uses.sort(key=lambda u: u[1])

        def at(ms):
            """Charges prêtes à ce moment (dernière lecture avant)."""
            s_ = first
            for t, cur in timeline:
                if t - start > ms / 1000:
                    break
                s_ = cur
            return dict(s_)

        plant = None
        if info.get("plant_t") is not None and info.get("plant_me_alive"):
            plant = at(info["plant_t"])
        death = at(info["death"]["t"]) if info.get("death") else None
        out[info["n"]] = {"start": first, "uses": uses, "plant": plant, "death": death}
    return out


def _sorts_lines(recap, a, by):
    """La section « Mes sorts » de la fiche (vide s'il n'y a rien de lu)."""
    if not by:
        return []
    agent = recap.get("agent")
    names = _names(agent)
    smokes = agent in SMOKERS
    rounds = {r["n"]: r for r in a["rounds"]}
    lines = ["", "## Mes sorts", "",
             "Lus sur l'écran pendant la partie : sorts prêts et nombre de charges (×2). "
             "La lecture peut se tromper sur une manche. Temps comptés comme chez Riot."
             + (" Match lu avant le 7 décembre au soir : sans les charges, et un sort lancé n'était noté "
                "qu'au changement suivant (un mort, l'ulti...), donc ses temps sont en retard."
                if a.get("sorts_old") else ""), ""]
    n = len(by)
    if smokes:
        # Séparé par côté : en défense, smoker les entrées tout de suite est normal ; en attaque, ça se discute.
        early = [k for k, v in by.items() if any(u == SMOKE and ms < EARLY_MS for u, ms, _ in v["uses"])]
        groups = [(f"en {SIDES[s]}", [k for k in by if rounds[k]["side"] == s]) for s in ("atk", "def")]
        groups.append(("côté inconnu", [k for k in by if rounds[k]["side"] not in SIDES]))
        parts = []
        for label, ks in groups:
            if ks:
                e = sorted(k for k in early if k in ks)
                parts.append(f"{label} {len(e)} manches sur {len(ks)}" + (f" ({', '.join(map(str, e))})" if e else ""))
        lines.append("- Smokes lancées dans les 15 premières secondes : " + " · ".join(parts))
        ours = [k for k, v in by.items() if v["plant"] is not None and rounds[k]["planted_by_us"]]
        kept = [k for k in ours if by[k]["plant"][SMOKE]]
        if ours:
            lost = [k for k in ours if k not in kept and not rounds[k]["win"]]
            lines.append(f"- Smokes encore prêtes quand on pose (moi vivant) : {len(kept)} poses sur {len(ours)}"
                         + (f" · manches perdues sans smoke à la pose : {', '.join(map(str, sorted(lost)))}"
                            if lost else ""))
        wasted = [k for k, v in by.items() if v["death"] and v["death"][SMOKE]]
        lines.append(f"- Mort avec des smokes encore prêtes : {_n(len(wasted), 'fois', 'fois')}"
                     + (f" (manches {', '.join(map(str, sorted(wasted)))})" if wasted else ""))
    else:
        full = [k for k, v in by.items() if v["death"] and sum(v["death"][s] for s in SLOTS[:3]) >= 2]
        lines.append(f"- Mort avec au moins deux charges encore prêtes : {_n(len(full), 'fois', 'fois')}"
                     + (f" (manches {', '.join(map(str, sorted(full)))})" if full else ""))
    ults = sorted(k for k, v in by.items() if any(u == "X" for u, _, _ in v["uses"]))
    lines.append(f"- Ulti lancé : {_n(len(ults), 'fois', 'fois')}" + (f" (manches {', '.join(map(str, ults))})" if ults else ""))
    lines.append("")
    for k in sorted(by):
        v, r = by[k], rounds[k]
        parts = [f"Manche {k} ({'gagnée' if r['win'] else 'perdue'})", f"prêts au début : {_say(v['start'], names) or 'rien'}"]
        if v["uses"]:
            parts.append("lancés : " + ", ".join(f"{names[u]}{f' ×{c}' if c > 1 else ''} {_clock(ms)}"
                                                 for u, ms, c in v["uses"]))
        if v["plant"] is not None:
            parts.append(f"à la pose : {_say(v['plant'], names) or 'plus rien'}")
        if v["death"] is not None:
            parts.append(f"à ma mort : {_say(v['death'], names) or 'plus rien'}")
        lines.append("- " + " · ".join(parts))
    return lines


def _coeur_lines(recap, a, resume=None):
    """La section « Mon cœur » : ton pouls pendant le match, lu par la caméra (pouls.py). Vide sans mesure."""
    if resume is None:
        try:
            import pouls
            resume = pouls.resume_match(recap.get("match_id"))
        except Exception:
            resume = None
    if not resume or not resume.get("manches"):
        return []
    base = resume["repos"]
    rounds = {r["n"]: r for r in a["rounds"]}
    lines = ["", "## Mon cœur", "",
             "Mon pouls lu par la caméra sur mon visage (une estimation, à quelques battements près, pas une mesure "
             "médicale). Repos : " + (f"{base} bpm, ma médiane hors partie des 7 derniers jours."
                                      if resume["repos_de"] == "jours" else f"{base} bpm, le plus calme de ce match."),
             "", f"- Moyenne du match : {resume['moy']} bpm, plus haut : {resume['max']} bpm "
             f"({resume['mesures']} mesures sûres)."]
    if resume.get("pic"):
        pic = resume["pic"]
        r = rounds.get(pic["manche"])
        quoi = ""
        if r:
            quoi = " · " + ("gagnée" if r["win"] else "perdue") + (f" · {len(r['my_kills'])} kill(s)" if r["my_kills"] else "")
            if r.get("death"):
                quoi += " · mort"
        lines.append(f"- Le plus haut : manche {pic['manche']}, {pic['bpm']} bpm{quoi}.")
    lines += ["", "| # | Pouls moyen | Plus haut | Au-dessus du repos | Manche |", "|---|---|---|---|---|"]
    for n, m in resume["manches"].items():
        r = rounds.get(n)
        fin = ("gagnée" if r["win"] else "perdue") + (" · mort" if r.get("death") else "") if r else ""
        ecart = m["moy"] - base
        lines.append(f"| {n} | {m['moy']} | {m['max']} | {'+' if ecart >= 0 else ''}{ecart} | {fin} |")
    return lines


def sheet(recap, start=None, earned=None, session=None, screen=None):
    """Le texte de la fiche d'un match (Markdown). screen : les lignes « hud » du journal de l'écran pour ce match."""
    a = analyse(recap, start)
    try:
        a["sorts"] = sorts(screen, a["rounds"]) if screen else {}
        a["sorts_old"] = not any(isinstance(r.get("charges"), dict) for r in screen or [])
    except Exception as exc:                   # une lecture d'écran bizarre ne doit pas empêcher la fiche
        print(f"[COACH] sorts non lus ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        a["sorts"] = {}
    me = recap.get("me") or {}
    when = _local(recap.get("started_at"))
    result = RESULTS.get(recap.get("result"), "Résultat inconnu")
    score = f"{recap.get('rounds_won')}-{recap.get('rounds_lost')}"
    lines = [f"# {recap.get('map')} · {result} {score} · {recap.get('agent')}", ""]
    meta = []
    if when:
        meta.append(f"{_date(when.date())}, {when:%H} h {when:%M}")
    if recap.get("duration_s"):
        meta.append(f"{round(recap['duration_s'] / 60)} min")
    meta.append(MODE_NAMES.get(recap.get("mode"), str(recap.get("mode") or "")))
    rr = _rr(recap, earned)
    if rr:
        meta.append(rr)
    lines.append("- " + " · ".join(m for m in meta if m))
    if session:
        lines.append(f"- {session}")
    lines.append(f"- Match : {recap.get('match_id')}")

    # En bref
    brief = [f"{result} {score} sur {recap.get('map')} avec {recap.get('agent')}"]
    if me.get("kills") is not None:
        brief.append(f"{me.get('kills')}/{me.get('deaths')}/{me.get('assists')}, note {me.get('grade')}")
    if a["lead_lost"]:
        brief.append(f"avance perdue (mené {a['lead_lost'][0]}-{a['lead_lost'][1]})")
    if a["comeback"]:
        brief.append(f"remontée (mené {a['comeback'][0]}-{a['comeback'][1]} avant de gagner)")
    brief.append(_n(len(a["missed"]), "instant manqué", "instants manqués"))
    brief.append(_n(len(a["good"]), "bon moment", "bons moments"))
    lines += ["", "## En bref", "", "- " + ", ".join(brief) + "."]
    if a["missed"]:
        lines.append("- Instants manqués : " + _count(a["missed"]) + ".")
    if a["good"]:
        lines.append("- Bons moments : " + _count(a["good"]) + ".")

    # Mon match
    lines += ["", "## Mon match", ""]
    if me.get("kills") is not None:
        lines.append(f"- Kills / morts / assists : {me.get('kills')} / {me.get('deaths')} / {me.get('assists')}")
        stats = [("ACS", me.get("acs"), ""), ("dégâts par manche", me.get("adr"), ""),
                 ("tirs à la tête", me.get("hs"), " %"), ("KAST", me.get("kast"), " %")]
        lines.append("- " + " · ".join(f"{name} {value}{unit}" for name, value, unit in stats if value is not None))
        allies = sorted((p for p in recap.get("players") or [] if p.get("team") == "ally"),
                        key=lambda p: -(p.get("acs") or 0))
        rank = next((i + 1 for i, p in enumerate(allies) if p.get("self")), None)
        lines.append(f"- Note {me.get('grade')} ({me.get('perf')} sur 1000, 500 = joueur moyen) · "
                     f"{_rank(me.get('perf_rank'))} sur {me.get('lobby') or len(recap.get('players') or [])} dans la partie"
                     + (f" · {_rank(rank)} de l'équipe à l'ACS" if rank else ""))
        parts = me.get("perf_parts") or {}
        if parts:
            lines.append("- Détail de la note (50 = joueur moyen) : "
                         + ", ".join(f"{PARTS.get(k, k)} {v}" for k, v in parts.items()))
        lines.append(f"- Premiers kills : {me.get('fb', 0)} · premières morts : {me.get('fd', 0)}"
                     f" · spikes posées : {me.get('plants', 0)} · désamorcées : {me.get('defuses', 0)}")
        if me.get("weapons"):
            lines.append("- Armes : " + ", ".join(f"{w} ({_n(n, 'kill')})" for w, n in me["weapons"]))
    deaths = [r["death"] for r in a["rounds"] if r["death"]]
    if deaths:
        traded = sum(d["traded"] for d in deaths)
        early = sum(1 for d in deaths if d["t"] < 30000)
        by = {}
        for d in deaths:
            if d["by"]:
                by[d["by"]] = by.get(d["by"], 0) + 1
        top = sorted(by.items(), key=lambda x: -x[1])[:3]
        lines.append(f"- Mes morts : {len(deaths)}, dont {traded} vengées dans les 5 s et {early} dans les 30 premières "
                     f"secondes" + (" · tué surtout par " + ", ".join(f"{k} ({n})" for k, n in top) if top else ""))
    zones = [(_zone(recap.get("map"), d.get("at")), _zone(recap.get("map"), d.get("from"))) for d in deaths]
    if any(z for z, _ in zones):
        top = lambda names: ", ".join(f"{k} ({n})" for k, n in sorted(
            {x: names.count(x) for x in set(names)}.items(), key=lambda kv: (-kv[1], kv[0]))[:5])
        lines.append("- Où je meurs : " + top([z for z, _ in zones if z]))
        if any(src for _, src in zones):
            lines.append("- Où sont les tueurs : " + top([src for _, src in zones if src]))
    alive_end = sum(1 for r in a["rounds"] if not r["death"])
    if a["rounds"]:
        lines.append(f"- Manches finies vivant : {alive_end} sur {len(a['rounds'])}")

    # Mi-temps et économie
    if a["halves"]:
        lines += ["", "## Le match", ""]
        for h in a["halves"]:
            side = f" ({SIDES[h['side']]})" if h["side"] in SIDES else ""
            lines.append(f"- {h['name']}{side} : {h['won']}-{h['lost']}")
        eco = {}
        for r in a["rounds"]:
            kind = _eco(r["eco_us"], r["size"])
            if kind:
                pair = eco.setdefault(kind, [0, 0])
                pair[0] += r["win"]
                pair[1] += 1
        if eco:
            lines.append("- Manches gagnées selon notre achat : " + ", ".join(
                f"{kind} {eco[kind][0]} sur {eco[kind][1]}" for kind in ("complet", "force", "éco") if kind in eco))

    for title, items, empty in (("Instants manqués", a["missed"], "Aucun instant manqué repéré."),
                                ("Bons moments", a["good"], "Aucun repéré.")):
        lines += ["", f"## {title} ({len(items)})", ""]
        if not items:
            lines.append(empty)
        by_round = {r["n"]: r for r in a["rounds"]}
        for i, item in enumerate(items, 1):
            r = by_round[item["n"]]
            side = f", {SIDES[r['side']]}" if r["side"] in SIDES else ""
            lines.append(f"{i}. Manche {item['n']} ({r['score_before'][0]}-{r['score_before'][1]}{side}) · {item['text']}")

    lines += _sorts_lines(recap, a, a["sorts"])
    lines += _coeur_lines(recap, a)

    # Manche par manche
    half = HALF.get(recap.get("mode"))
    lines += ["", "## Manche par manche", "",
              "Les temps sont comptés depuis le début de la manche, tels que Riot les donne.",
              "Déroulé : nombre de vivants (nous contre eux) après chaque mort. `+` = un kill à moi, `x` = ma mort, "
              "`r` = un joueur réanimé meurt une 2e fois (dans cette manche, les comptes sont approximatifs).",
              "Ma mort : la zone est le repère de la map le plus proche (nom du jeu), puis la zone du tueur.", "",
              "| # | Côté | Score | Fin | Achat nous / eux | Mon achat | K | Dégâts | Ma mort | Déroulé |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for r in a["rounds"]:
        d = r["death"]
        death = "vivant" if not d else (f"{_clock(d['t'])} par {d['by'] or 'la spike'}"
                                        + (" (vengée)" if d["traded"] else ""))
        if d:
            z, src = _zone(recap.get("map"), d.get("at")), _zone(recap.get("map"), d.get("from"))
            death += (f" · {z}" if z else "") + (f", tué depuis {src}" if z and src else "")
        us, them = _eco(r["eco_us"], r["size"]), _eco(r["eco_them"], r["size"])
        buys = f"{us} {r['eco_us']} / {them} {r['eco_them']}" if r["eco_us"] or r["eco_them"] else ""
        if buys and half and r["n"] in (1, half + 1):
            buys = f"pistolets {r['eco_us']} / {r['eco_them']}"
        mine = " ".join(str(x) for x in (r["weapon"], f"({r['value']})" if r["value"] else "") if x)
        end = ("gagnée" if r["win"] else "perdue") + " · " + ENDS.get(r["kind"], r["kind"] or "?")
        if r["plant_t"] is not None:
            end += f" · pose {'nous' if r['planted_by_us'] else 'eux'} {_clock(r['plant_t'])}"
        if r["ceremony"]:
            end += f" · {r['ceremony']}"
        lines.append(f"| {r['n']} | {SIDES.get(r['side'], '')} | {r['score_after'][0]}-{r['score_after'][1]} | {end} | "
                     f"{buys} | {mine} | {len(r['my_kills'])} | {r['damage'] if r['damage'] is not None else ''} | "
                     f"{death} | {' '.join(r['steps'])} |")
    return "\n".join(lines) + "\n", a


# ── Sessions et fichiers ─────────────────────────────────────────────────────

def sessions(recaps):
    """Range les récaps par session : {identifiant de match: (jour de jeu, numéro de session, rang dans la session)}."""
    days = {}
    for r in recaps:
        day, when = game_day(r.get("started_at")), _local(r.get("started_at"))
        if day and when and r.get("mode") not in NO_SHEET and r.get("match_id"):
            days.setdefault(day, []).append((when, r))
    out = {}
    for day, items in days.items():
        items.sort(key=lambda x: x[0])
        number, rank, last_end = 0, 0, None
        for when, r in items:
            if last_end is None or (when - last_end).total_seconds() > SESSION_GAP_S:
                number, rank = number + 1, 0
            rank += 1
            last_end = when + _dt.timedelta(seconds=int(r.get("duration_s") or 0))
            out[r["match_id"]] = (day, number, rank)
    return out


def _name(recap):
    when = _local(recap.get("started_at"))
    result = {"win": "victoire", "loss": "defaite", "draw": "nul"}.get(recap.get("result"), "match")
    return (f"{when:%Hh%M}_{_slug(recap.get('map'))}_{_slug(recap.get('agent'))}_{result}_"
            f"{recap.get('rounds_won')}-{recap.get('rounds_lost')}.md")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _history():
    """({match: mon côté de départ}, {match: RR gagnés}) lus dans l'historique local, s'il est là."""
    data = _load(HISTORY, {})
    rows = data.get("rows") if isinstance(data, dict) else None
    rows = rows.values() if isinstance(rows, dict) else rows or []
    starts = {r.get("id"): (r.get("detail") or {}).get("start") for r in rows if isinstance(r, dict)}
    elo = data.get("elo") if isinstance(data, dict) and isinstance(data.get("elo"), dict) else {}
    return starts, {k: v.get("earned") for k, v in elo.items() if isinstance(v, dict)}


def _session_text(day, number, entries):
    """Le bilan d'une session. entries : [(récap, analyse, nom du fichier, RR)] dans l'ordre des matchs."""
    won = sum(1 for r, *_ in entries if r.get("result") == "win")
    lost = sum(1 for r, *_ in entries if r.get("result") == "loss")
    lines = [f"# Session {number} du {_date(day)}", ""]
    bilan = f"- {_n(len(entries), 'match')} : {_n(won, 'victoire')}, {_n(lost, 'défaite')}"
    rr = [e for *_, e in entries if isinstance(e, (int, float))]
    if rr:
        bilan += f" · {sum(rr):+d} RR"
    lines.append(bilan)
    k, d, s = (sum(int((r.get("me") or {}).get(x) or 0) for r, *_ in entries) for x in ("kills", "deaths", "assists"))
    lines.append(f"- Kills / morts / assists cumulés : {k} / {d} / {s}")
    missed = [m for _, a, *_ in entries for m in a["missed"]]
    good = [m for _, a, *_ in entries for m in a["good"]]
    lines.append(f"- Instants manqués : {len(missed)}" + (f" ({_count(missed)})" if missed else ""))
    lines.append(f"- Bons moments : {len(good)}" + (f" ({_count(good)})" if good else ""))
    if any((x.get("death") or {}).get("at") for _, a, *_ in entries for x in a["rounds"]):
        lines.append("- Où je meurs, map par map et zone par zone : `_deathmap.md`, à la racine du dossier coaching "
                     "(la carte est sur le dashboard, touche D)")
    lines += ["", "## Matchs", ""]
    for i, (r, a, name, earned) in enumerate(entries, 1):
        when, me = _local(r.get("started_at")), r.get("me") or {}
        lines.append(f"{i}. {when:%H} h {when:%M} · {r.get('map')} · {r.get('agent')} · "
                     f"{MODE_NAMES.get(r.get('mode'), r.get('mode'))} · "
                     f"{RESULTS.get(r.get('result'), '?')} {r.get('rounds_won')}-{r.get('rounds_lost')} · "
                     f"{me.get('kills')}/{me.get('deaths')}/{me.get('assists')} · note {me.get('grade')}"
                     + (f" · {int(earned):+d} RR" if isinstance(earned, (int, float)) else "")
                     + f" · {_n(len(a['missed']), 'instant manqué', 'instants manqués')} · fiche : {name}")
    return "\n".join(lines) + "\n"


def write_all(recaps, only_day=None, folder=None):
    """Écrit les fiches et les bilans de session de ces récaps (tous, ou ceux d'une journée de jeu).
    folder : le dossier des fiches (coaching/ par défaut). Renvoie la liste des fichiers écrits."""
    with _lock:
        return _write_all(recaps, only_day, Path(folder) if folder else FOLDER)


def _write_all(recaps, only_day, root):
    recaps = [r for r in recaps if isinstance(r, dict) and r.get("match_id") and r.get("rounds")]
    where = sessions(recaps)
    starts, earned = _history()
    screen = screen_rows([r["match_id"] for r in recaps])
    index_path = root / INDEX.name
    index = _load(index_path, {})
    index = index if isinstance(index, dict) else {}
    groups, written = {}, []
    for r in sorted(recaps, key=lambda r: r.get("started_at") or ""):
        place = where.get(r["match_id"])
        if place and (only_day is None or place[0] == only_day):
            groups.setdefault(place[:2], []).append(r)
    for (day, number), items in sorted(groups.items()):
        folder = root / f"{day.isoformat()}_session-{number}"
        entries = []
        for rank, r in enumerate(items, 1):
            rr = earned.get(r["match_id"])
            if isinstance(r.get("rr"), dict) and r["rr"].get("earned") is not None:
                rr = r["rr"]["earned"]
            label = f"Session {number} du {_date(day)}, match {rank} sur {len(items)}"
            text, a = sheet(r, starts.get(r["match_id"]), rr, label, screen.get(r["match_id"]))
            path = folder / _name(r)
            old = index.get(r["match_id"])
            if old and old != path.relative_to(root).as_posix():
                try:                                   # la fiche a changé de session ou de nom : l'ancienne s'en va
                    (root / old).unlink()
                except OSError:
                    pass
            _write(path, text)
            index[r["match_id"]] = path.relative_to(root).as_posix()
            written.append(path)
            entries.append((r, a, path.name, rr))
        _write(folder / "_session.md", _session_text(day, number, entries))
        written.append(folder / "_session.md")
    if written:
        _write(index_path, json.dumps(index, ensure_ascii=False, indent=1))
    return written


# ── Ce que les fiches disent d'utile avant un match, et la bête noire de la semaine ──

ADVICE = {
    "première mort": ("tu es mort en premier {n} fois sans être vengé", "Laisse entrer un coéquipier avant toi."),
    "clutch perdu": ("tu as perdu {n} clutchs", "Seul contre plusieurs, joue le temps et la spike."),
    "avantage perdu": ("vous avez perdu {n} manches avec deux joueurs d'avance", "À l'avantage, restez groupés."),
    "après-pose perdue": ("vous avez perdu {n} manches après la pose", "Une fois la spike posée, joue la spike."),
    "mort sans dégâts": ("tu es mort {n} fois sans faire de dégâts", "Prends ton premier duel à deux."),
    "perdu contre une éco": ("vous avez perdu {n} manches contre une éco", "Contre une éco, garde tes distances."),
    "achat à contretemps": ("tu as acheté {n} fois à contretemps", "Achète avec l'équipe."),
}
ADVICE_MATCHES = 3                           # derniers matchs relus pour le conseil


def _all_recaps():
    items = (_load(RECAPS, {}) or {}).get("items") or {}
    return [it.get("recap") for it in items.values() if isinstance(it, dict) and isinstance(it.get("recap"), dict)]


def conseil(map_name, recaps=None):
    """Une phrase pour la sélection d'agent : l'instant manqué qui revient le plus sur cette map, dans mes
    derniers matchs à manches. None s'il n'y a rien à dire (map jamais jouée, aucun instant manqué)."""
    wanted = str(map_name or "").strip().lower()
    if not wanted:
        return None
    try:
        recaps = _all_recaps() if recaps is None else recaps
        played = sorted((r for r in recaps if isinstance(r, dict) and str(r.get("map") or "").lower() == wanted
                         and r.get("mode") in HALF and r.get("rounds")), key=lambda r: r.get("started_at") or "")
        played = played[-ADVICE_MATCHES:]
        kinds = {}
        for r in played:
            for item in analyse(r)["missed"]:
                kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    except Exception as exc:
        print(f"[COACH] conseil indisponible ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        return None
    kinds = {k: n for k, n in kinds.items() if k in ADVICE and n >= 2}
    if not kinds:
        return None
    kind, n = max(kinds.items(), key=lambda x: x[1])
    fact, tip = ADVICE[kind]
    scope = "ton dernier match" if len(played) == 1 else f"tes {len(played)} derniers matchs"
    return f"Sur {played[-1].get('map')}, {fact.format(n=n)} dans {scope}. {tip}"


def bete_noire(recaps=None, now=None, days=7):
    """L'agent adverse qui m'a le plus tué sur les derniers jours : {"agent", "kills", "matchs"} ou None."""
    import time
    now = time.time() if now is None else now
    try:
        recaps = _all_recaps() if recaps is None else recaps
        kills, seen = {}, {}
        for r in recaps:
            when = _local(r.get("started_at")) if isinstance(r, dict) else None
            if not when or now - when.timestamp() > days * 86400 or r.get("mode") in NO_SHEET:
                continue
            players = [p for p in r.get("players") or [] if isinstance(p, dict)]
            me = next((i for i, p in enumerate(players) if p.get("self")), None)
            if me is None:
                continue
            for rd in r.get("rounds") or []:
                for k in (rd.get("kf") or []) if isinstance(rd, dict) else []:
                    killer = k.get("k")
                    if (k.get("v") == me and isinstance(killer, int) and 0 <= killer < len(players)
                            and players[killer].get("team") == "enemy" and players[killer].get("agent")):
                        agent = players[killer]["agent"]
                        kills[agent] = kills.get(agent, 0) + 1
                        seen.setdefault(agent, set()).add(r.get("match_id"))
    except Exception as exc:
        print(f"[COACH] bête noire indisponible ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        return None
    if not kills:
        return None
    agent = max(kills, key=lambda a: (kills[a], a))
    return {"agent": agent, "kills": kills[agent], "matchs": len(seen[agent])}


def on_recap(recap, recaps, folder=None):
    """Appelé par valorant_source quand un récap vient d'être gardé : réécrit les fiches de sa journée de jeu.
    recaps : tous les récaps gardés (pour numéroter les sessions). folder : le dossier des fiches. Ne lève jamais."""
    try:
        day = game_day(recap.get("started_at"))
        if day is None or recap.get("mode") in NO_SHEET:
            return []
        both = {r.get("match_id"): r for r in recaps if isinstance(r, dict)}
        both[recap.get("match_id")] = recap           # la version reçue peut porter le RR
        return write_all(list(both.values()), only_day=day, folder=folder)
    except Exception as exc:
        print(f"[COACH] fiche non écrite ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        return []


def rebuild():
    """Réécrit les fiches de tous les récaps gardés dans valorant_recaps.json."""
    items = (_load(RECAPS, {}) or {}).get("items") or {}
    return write_all([it.get("recap") for it in items.values() if isinstance(it, dict)])


if __name__ == "__main__":
    files = rebuild()
    print(f"{len(files)} fichiers écrits dans {FOLDER}" if files else "Aucun récap à écrire (valorant_recaps.json absent ou vide).")
