"""
valorant_source.py : stats Valorant pour Box Screen.

Deux sources, combinées dans un seul état :

1. Client Valorant local (le jeu tourne sur ce PC)
   Lit le lockfile du Riot Client puis la présence du joueur sur l'API locale
   (https://127.0.0.1:<port>). Donne l'état live : menu, sélection d'agent,
   en partie, map, mode, score de la manche. Lecture seule.

2. HenrikDev API (https://api.henrikdev.xyz, non officielle, gratuite)
   Rang, RR, dernier gain/perte, peak, 5 derniers matchs.
   Clé à générer sur https://api.henrikdev.xyz/dashboard/ (via leur Discord).

Config : valorant_config.json (modèle : valorant_config.example.json).
Cache  : valorant_cache.json (dernières données HenrikDev, relu au démarrage).

API du module :
    start()            lance le thread de polling (idempotent)
    snapshot()         état complet pour le dashboard (dict JSON-sérialisable)
    panel_mode()       "live" | "menu" | None   (ce que le panel doit montrer)
    panel_priority()   "after_lyrics" | "priority"
    set_panel(mode)    "after_lyrics" | "priority" | "off" (persisté)
    refresh_now()      force un rafraîchissement HenrikDev
    deathmap()         où tu meurs, map par map (écran Deathmap, touche D ; plans dans valorant_maps.py)

Récap immédiat (option riot_recap, activée par défaut, demande aussi live_agent) :
    À la fin d'un match, lit le détail complet du match et ton gain de RR sur les serveurs
    de Riot (pd), avec le jeton du client local. Le récap s'ouvre sans attendre HenrikDev.

Agent en direct (option live_agent, activée par défaut) :
    Pendant la sélection d'agent et la partie, lit l'agent choisi via les serveurs de
    partie de Riot (glz), avec le jeton du client local. Lecture seule : deux requêtes GET
    toutes les 2 s en sélection, puis le match une fois et son ID une fois par minute en partie.
    Ces endpoints ne sont pas officiels : live_agent=false dans valorant_config.json coupe tout.
    Les artworks ASCII sont lus dans agents_ascii/<agent>.txt (route GET /agents/<agent>.txt).
"""

from __future__ import annotations

import base64
import copy
import re
import unicodedata
import datetime as _dt
import json
import os
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_HERE = Path(__file__).parent
CONFIG_PATH = _HERE / "valorant_config.json"
CACHE_PATH = _HERE / "valorant_cache.json"
HISTORY_PATH = _HERE / "valorant_history.json"     # tous les matchs vus, pour les stats (voir VALORANT.md)
MODEL_PATH = _HERE / "valorant_model.json"         # réglage des chances de victoire (valorant_calibrate.py)

HENRIK_BASE = "https://api.henrikdev.xyz"
PANEL_MODES = ("after_lyrics", "priority", "off")

_DEFAULT_CONFIG = {
    "enabled": True,
    "api_key": "",
    "name": "",
    "tag": "",
    "affinity": "eu",
    "platform": "pc",
    "panel": "after_lyrics",
    "live_agent": True,
    "riot_recap": True,
    "screen_read": True,     # lecture de l'écran en partie (valo_hud.py), voir VALORANT_ECRAN_DESIGN.md
    "screen_log": True,      # journal des événements lus à l'écran (valorant_screen_log.jsonl)
    "map_pool": [],          # les 7 maps de l'écran Deathmap (touche D) ; vide = valorant_maps.POOL_DEFAULT
}

# ── Tables de traduction ────────────────────────────────────────────────────

_TIER_FAMILIES = [
    ("Fer", "#7a7f84"),
    ("Bronze", "#b0763d"),
    ("Argent", "#c9d3d6"),
    ("Or", "#e9c349"),
    ("Platine", "#3fb6c1"),
    ("Diamant", "#c78cf0"),
    ("Ascendant", "#3ecf7a"),
    ("Immortel", "#e0455f"),
]
_UNRANKED_COLOR = "#8a8f99"
_RADIANT_COLOR = "#fff1a6"


def tier_info(tier_id) -> tuple[str, str]:
    """id de rang (0 à 27) → (nom français, couleur hex)."""
    try:
        tid = int(tier_id)
    except (TypeError, ValueError):
        return "Non classé", _UNRANKED_COLOR
    if tid == 27:
        return "Radiant", _RADIANT_COLOR
    if 3 <= tid <= 26:
        name, color = _TIER_FAMILIES[(tid - 3) // 3]
        return f"{name} {(tid - 3) % 3 + 1}", color
    return "Non classé", _UNRANKED_COLOR


_TIER_SHORT = {"Fer": "FER", "Bronze": "BRZ", "Argent": "ARG", "Or": "OR", "Platine": "PLAT",
               "Diamant": "DIA", "Ascendant": "ASC", "Immortel": "IMM"}


def tier_short(tier_id) -> str:
    """id de rang → abrégé pour le tableau des scores : « OR 2 », « IMM 1 », « RAD ». Vide si non classé."""
    name, _ = tier_info(tier_id)
    if name == "Radiant":
        return "RAD"
    fam, _, div = name.partition(" ")
    return f"{_TIER_SHORT[fam]} {div}" if fam in _TIER_SHORT else ""


# Noms internes des maps (chemin /Game/Maps/<Code>/...) → nom affiché
_MAP_CODES = {
    "ascent": "Ascent",
    "bonsai": "Split",
    "duality": "Bind",
    "triad": "Haven",
    "port": "Icebox",
    "foxtrot": "Breeze",
    "canyon": "Fracture",
    "pitt": "Pearl",
    "jam": "Lotus",
    "juliett": "Sunset",
    "infinity": "Abyss",
    "rook": "Corrode",
    "plummet": "Summit",
    "range": "Stand de tir",
    "poveglia": "Stand de tir",
    "hurm_alley": "District",
    "hurm_bowl": "Kasbah",
    "hurm_yard": "Piazza",
    "hurm_helix": "Drift",
    "hurm_hightide": "Glitch",
}


def map_name(path_or_name) -> str:
    """'/Game/Maps/Triad/Triad' → 'Haven'. Laisse passer un nom déjà lisible."""
    if not path_or_name:
        return ""
    raw = str(path_or_name).strip()
    parts = [p for p in raw.replace("\\", "/").split("/") if p]
    if not parts:
        return ""
    # /Game/Maps/<Code>/<Code> ou /Game/Maps/HURM/HURM_Alley/HURM_Alley
    after_maps = None
    for i, p in enumerate(parts):
        if p.lower() == "maps" and i + 1 < len(parts):
            after_maps = parts[i + 1]
            break
    for code in (parts[-1], after_maps):
        if code and code.lower() in _MAP_CODES:
            return _MAP_CODES[code.lower()]
    return (after_maps or parts[-1]).replace("_", " ")


_QUEUES = {
    "competitive": "Compétition",
    "unrated": "Non classé",
    "swiftplay": "Swiftplay",
    "spikerush": "Spike Rush",
    "deathmatch": "Deathmatch",
    "ggteam": "Escalation",
    "hurm": "Team Deathmatch",
    "premier": "Premier",
    "newmap": "Nouvelle map",
    "onefa": "Réplication",
    "snowball": "Boules de neige",
    "valaram": "All Random",
}


def queue_name(queue_id, fallback: str = "") -> str:
    if not queue_id:
        return fallback or ""
    return _QUEUES.get(str(queue_id).lower(), fallback or str(queue_id).capitalize())


def agent_slug(name) -> str:
    """'KAY/O' → 'kay-o', 'Reyna' → 'reyna' : nom du fichier agents_ascii/<slug>.txt."""
    s = unicodedata.normalize("NFD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# ── Parsing (fonctions pures, testées dans test_valorant_source.py) ─────────

def decode_presence_private(private_b64) -> dict:
    """Décode le champ 'private' (base64 → JSON) d'une présence Valorant."""
    if not private_b64:
        return {}
    try:
        s = str(private_b64)
        raw = base64.b64decode(s + "=" * (-len(s) % 4))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _pget(d: dict, key: str):
    """Cherche une clé à plat (ancien format) ou dans les sous-objets (format 2024+)."""
    if key in d:
        return d[key]
    for sub in ("matchPresenceData", "partyPresenceData", "playerPresenceData"):
        s = d.get(sub)
        if isinstance(s, dict) and key in s:
            return s[key]
    return None


def parse_presence(private: dict) -> dict:
    """Présence décodée → état live lisible."""
    loop = _pget(private, "sessionLoopState") or None
    flow = _pget(private, "provisioningFlow") or ""
    qid = _pget(private, "queueId") or ""
    custom = flow == "CustomGame"
    if custom:
        # Partie personnalisée : jouée comme une compétition à l'écran (13 manches, mi-temps, prolongation),
        # mais elle ne compte nulle part (historique, stats, récaps, fiches, humeur, journaux). Voir is_custom.
        mode = "Personnalisée"
        qid = "competitive"
    elif flow == "ShootingRange":
        mode = "Stand de tir"
    else:
        mode = queue_name(qid)

    def _int(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    in_match = loop in ("PREGAME", "INGAME")
    return {
        "state": loop,
        "map": map_name(_pget(private, "matchMap")) if in_match else "",
        "mode": mode,
        "queue_id": qid,
        "custom": custom,
        "score_ally": _int(_pget(private, "partyOwnerMatchScoreAllyTeam")) if loop == "INGAME" else None,
        "score_enemy": _int(_pget(private, "partyOwnerMatchScoreEnemyTeam")) if loop == "INGAME" else None,
        "party_size": _int(_pget(private, "partySize")),
        "tier_id": _int(_pget(private, "competitiveTier")),
        "level": _int(_pget(private, "accountLevel")),
    }


def parse_mmr(payload: dict) -> dict:
    """Réponse HenrikDev /v3/by-puuid/mmr → bloc rang."""
    data = (payload or {}).get("data") or {}
    cur = data.get("current") or {}
    tier = cur.get("tier") or {}
    tid = tier.get("id")
    name, color = tier_info(tid)
    peak = data.get("peak") or {}
    peak_tier = peak.get("tier") or {}
    peak_name, peak_color = tier_info(peak_tier.get("id")) if peak_tier else ("", "")
    return {
        "tier_id": tid,
        "tier": name,
        "color": color,
        "rr": cur.get("rr"),
        "last_change": cur.get("last_change"),
        "elo": cur.get("elo"),
        "leaderboard": cur.get("leaderboard_placement"),
        "peak_tier_id": peak_tier.get("id"),
        "peak_tier": peak_name,
        "peak_color": peak_color,
        "peak_season": (peak.get("season") or {}).get("short"),
    }


def is_custom(m) -> bool:
    """Match en partie personnalisée (format v4, ligne d'historique ou match résumé) : il ne compte nulle part."""
    if not isinstance(m, dict):
        return False
    q = (m.get("metadata") or {}).get("queue") or {}
    vals = (q.get("id"), q.get("name"), q.get("mode_type"), m.get("mode"), m.get("queue_id"))
    return any(str(v or "").strip().lower() in ("custom", "customgame", "personnalisée") for v in vals)


def parse_matches(payload: dict, puuid: str) -> list[dict]:
    """Réponse HenrikDev /v4/by-puuid/matches → liste de matchs résumés (du point de vue du joueur)."""
    out = []
    for m in (payload or {}).get("data") or []:
        if is_custom(m):
            continue
        meta = m.get("metadata") or {}
        me = next((p for p in m.get("players") or [] if p.get("puuid") == puuid), None)
        if me is None:
            continue
        stats = me.get("stats") or {}
        teams = m.get("teams") or []
        mine = next((t for t in teams if t.get("team_id") == me.get("team_id")), None)
        rounds = (mine or {}).get("rounds") or {}
        shots = sum(int(stats.get(k) or 0) for k in ("headshots", "bodyshots", "legshots"))
        queue = meta.get("queue") or {}
        won = mine.get("won") if mine else None
        if mine and won is False and rounds.get("won") is not None and rounds.get("won") == rounds.get("lost"):
            result = "draw"
        elif won is True:
            result = "win"
        elif won is False:
            result = "loss"
        else:
            result = None
        try:
            recap = parse_match_recap(m, puuid) or {}
        except Exception:
            recap = {}
        rc = recap.get("me") or {}
        out.append({
            "match_id": meta.get("match_id"),
            "map": map_name((meta.get("map") or {}).get("name")),
            "mode": queue_name(queue.get("id"), queue.get("name") or ""),
            "started_at": meta.get("started_at"),
            "agent": (me.get("agent") or {}).get("name") or "",
            "result": result,
            "rounds_won": rounds.get("won"),
            "rounds_lost": rounds.get("lost"),
            "kills": stats.get("kills"),
            "deaths": stats.get("deaths"),
            "assists": stats.get("assists"),
            "score": stats.get("score"),
            "hs_pct": round(100 * int(stats.get("headshots") or 0) / shots) if shots else None,
            "perf": rc.get("perf"), "grade": rc.get("grade"),
            "perf_rank": rc.get("perf_rank"), "lobby": rc.get("lobby"),
            "duration_s": recap.get("duration_s"), "multis": rc.get("multis"), "clutches": rc.get("clutches"),
        })
    return out


def parse_sessions_region(payload) -> tuple[str, str] | None:
    """/product-session/v1/external-sessions → (région, shard) lus dans -ares-deployment=."""
    for sess in (payload or {}).values() if isinstance(payload, dict) else []:
        if not isinstance(sess, dict) or sess.get("productId") != "valorant":
            continue
        args = ((sess.get("launchConfiguration") or {}).get("arguments")) or []
        for a in args:
            if isinstance(a, str) and a.startswith("-ares-deployment="):
                region = a.split("=", 1)[1].strip().lower()
                if region:
                    shard = "na" if region in ("latam", "br") else region
                    return region, shard
    return None


def parse_pregame_match(payload, puuid: str) -> tuple[str, str] | None:
    """/pregame/v1/matches/<id> → (CharacterID, 'selected'|'locked'|'') pour ce joueur."""
    p = payload or {}
    teams = [p.get("AllyTeam") or {}] + list(p.get("Teams") or [])
    for t in teams:
        for pl in (t or {}).get("Players") or []:
            if pl.get("Subject") == puuid:
                cid = (pl.get("CharacterID") or "").lower()
                st = (pl.get("CharacterSelectionState") or "").lower()
                return (cid, st) if cid else ("", "")
    return None


def parse_coregame_match(payload, puuid: str) -> str:
    """/core-game/v1/matches/<id> → CharacterID de ce joueur."""
    for pl in (payload or {}).get("Players") or []:
        if pl.get("Subject") == puuid:
            return (pl.get("CharacterID") or "").lower()
    return ""


_SIDES = {"red": "attack", "blue": "defense"}   # l'équipe rouge commence en attaque


def parse_party(presences, puuid: str) -> tuple[list[dict], set]:
    """Présences locales → membres de ton groupe (toi en premier) et l'ensemble de leurs puuid."""
    pres = [p for p in presences or [] if p.get("product") == "valorant"]
    mine = next((p for p in pres if p.get("puuid") == puuid), None)
    if mine is None:
        return [], set()
    pid = _pget(decode_presence_private(mine.get("private")), "partyId")
    if not pid:
        return [], {puuid}
    out, ids = [], set()
    for p in pres:
        priv = decode_presence_private(p.get("private"))
        if _pget(priv, "partyId") != pid:
            continue
        try:
            tid = int(_pget(priv, "competitiveTier"))
        except (TypeError, ValueError):
            tid = None
        tier, color = tier_info(tid)
        ids.add(p.get("puuid"))
        out.append({"name": p.get("game_name") or "", "tag": p.get("game_tag") or "",
                    "tier_id": tid, "tier": tier, "color": color,
                    "level": _pget(priv, "accountLevel"), "self": p.get("puuid") == puuid})
    out.sort(key=lambda r: not r["self"])
    return out, ids


def _identity_level(pl: dict):
    ident = pl.get("PlayerIdentity") or {}
    return None if ident.get("HideAccountLevel") else ident.get("AccountLevel")


def parse_pregame_full(payload, puuid: str, party: set | None = None) -> dict:
    """/pregame/v1/matches/<id> → ton équipe en sélection, côté, chrono, verrous adverses."""
    p, party = payload or {}, party or set()
    ally = p.get("AllyTeam") or {}
    team = []
    for pl in ally.get("Players") or []:
        team.append({"cid": (pl.get("CharacterID") or "").lower(),
                     "state": (pl.get("CharacterSelectionState") or "").lower(),
                     "self": pl.get("Subject") == puuid, "party": pl.get("Subject") in party,
                     "level": _identity_level(pl)})
    team.sort(key=lambda r: (not r["self"], not r["party"]))
    ns = p.get("PhaseTimeRemainingNS")
    return {"team": team, "side": _SIDES.get(str(ally.get("TeamID") or "").lower(), ""),
            "phase_left": ns / 1e9 if isinstance(ns, (int, float)) and ns > 0 else None,
            "enemy_locks": p.get("EnemyTeamLockCount"), "enemy_size": p.get("EnemyTeamSize"),
            "ranked": p.get("IsRanked") if isinstance(p.get("IsRanked"), bool) else None}


def parse_coregame_full(payload, puuid: str, party: set | None = None) -> dict:
    """/core-game/v1/matches/<id> → les 10 agents (alliés / adversaires), côté de départ, classée ou non."""
    p, party = payload or {}, party or set()
    players = p.get("Players") or []
    me = next((pl for pl in players if pl.get("Subject") == puuid), None)
    my_team = (me or {}).get("TeamID")
    rows = []
    for pl in players:
        if pl.get("IsCoach"):
            continue
        rows.append({"team": "ally" if pl.get("TeamID") == my_team else "enemy",
                     "cid": (pl.get("CharacterID") or "").lower(),
                     "self": pl.get("Subject") == puuid, "party": pl.get("Subject") in party,
                     "level": _identity_level(pl)})
    rows.sort(key=lambda r: (r["team"] != "ally", not r["self"], not r["party"]))
    mm = p.get("MatchmakingData") or {}
    return {"players": rows, "side": _SIDES.get(str(my_team or "").lower(), ""),
            "ranked": mm.get("IsRanked") if isinstance(mm.get("IsRanked"), bool) else None}


_CEREMONIES = {"ceremonyflawless": "Flawless", "ceremonyace": "Ace", "ceremonyclutch": "Clutch",
               "ceremonythrifty": "Thrifty", "ceremonyteamace": "Team ace", "ceremonycloser": "Closer"}


def _round_kind(result) -> str:
    r = str(result or "").lower()
    if "defus" in r:
        return "defuse"
    if "deton" in r or "explo" in r or "bomb" in r and "defus" not in r:
        return "spike"
    if "elim" in r:
        return "elim"
    if "time" in r or "timer" in r:
        return "time"
    return "other"


def _pu(x) -> str | None:
    return (x or {}).get("puuid")


def _xy(loc) -> list | None:
    """{"x": …, "y": …} → [x, y] en unités du jeu, arrondis. None si la position manque (ou vaut 0, 0)."""
    try:
        x, y = int(round(float(loc["x"]))), int(round(float(loc["y"])))
    except (TypeError, KeyError, ValueError):
        return None
    return [x, y] if (x or y) else None


def kill_positions(k: dict) -> tuple[list | None, list | None]:
    """Où était la victime, et où était le tueur, au moment d'un kill : ([x, y], [x, y]).

    Lit la forme HenrikDev v4 (location, player_locations) et l'ancienne (victim_death_location,
    player_locations_on_kill). Pas de tueur pour une mort à la spike ou une chute."""
    vic = _xy(k.get("location") or k.get("victim_death_location"))
    kp, killer = _pu(k.get("killer")), None
    if kp and kp != _pu(k.get("victim")):
        for pl in k.get("player_locations") or k.get("player_locations_on_kill") or []:
            if isinstance(pl, dict) and (pl.get("puuid") or _pu(pl.get("player")) or pl.get("player_puuid")) == kp:
                killer = _xy(pl.get("location"))
                break
    return vic, killer


def is_real_kill(k: dict, team_of: dict) -> bool:
    """Vrai kill : un tueur, qui n'est pas la victime, et dans l'autre équipe.

    Quand tu meurs de la spike (ou d'une chute), Riot te met comme ton propre tueur :
    ce n'est pas un kill, et le tableau officiel ne le compte pas. Pareil pour un allié tué.
    """
    kp, vp = _pu(k.get("killer")), _pu(k.get("victim"))
    if not kp or kp == vp:
        return False
    tk, tv = team_of.get(kp), team_of.get(vp)
    return not (tk is not None and tv is not None and str(tk).lower() == str(tv).lower())


# Note de performance (0 à 1000, 500 = joueur moyen), dans l'esprit du Tracker Score.
# Chaque critère est comparé à un joueur moyen de Valorant classé (1,0 = dans la moyenne),
# borné entre 0 et 2,5, puis pondéré. Une petite part dépend des manches gagnées par ton équipe.
PERF_REF = {"kpr": 0.72, "dpr": 0.72, "apr": 0.26, "adr": 135.0, "kast": 0.72}
PERF_WEIGHTS = {"combat": 0.25, "degats": 0.25, "kast": 0.15, "survie": 0.10,
                "entrees": 0.10, "impact": 0.10, "assists": 0.05}
PERF_GRADES = ((850, "S"), (750, "A+"), (650, "A"), (560, "B+"), (470, "B"), (380, "C"), (0, "D"))


def perf_grade(score: int) -> str:
    return next(g for floor, g in PERF_GRADES if score >= floor)


def perf_score(p: dict, rounds: int, round_share: float | None = None) -> dict:
    """p : kills, deaths, assists, adr, kast (manches), fb, fd, multi_pts, clutch_pts."""
    R = max(1, int(rounds or 0))
    f = lambda key: float(p.get(key) or 0)
    kpr, dpr, apr = f("kills") / R, f("deaths") / R, f("assists") / R
    ref = PERF_REF
    parts = {
        "combat": kpr / ref["kpr"],
        "degats": (f("adr") / ref["adr"]) if p.get("adr") is not None else kpr / ref["kpr"],
        "kast": (f("kast") / R) / ref["kast"],
        "survie": (1 - dpr) / (1 - ref["dpr"]),
        "entrees": 1 + 5 * (f("fb") - f("fd")) / R,
        "impact": 0.85 + 3 * (f("multi_pts") + f("clutch_pts")) / R,
        "assists": apr / ref["apr"],
    }
    parts = {k: max(0.0, min(2.5, v)) for k, v in parts.items()}
    rating = sum(PERF_WEIGHTS[k] * v for k, v in parts.items())
    if round_share is not None:
        rating += 0.2 * (round_share - 0.5)
    score = int(round(max(0.0, min(1000.0, 500 * rating))))
    # Pour l'affichage : 0 à 100, 50 = dans la moyenne
    return {"score": score, "grade": perf_grade(score),
            "parts": {k: int(round(min(2.0, v) * 50)) for k, v in parts.items()}}


def parse_match_recap(m: dict, puuid: str) -> dict | None:
    """Match complet HenrikDev v4 → récap de fin de match.

    Pseudos : seulement le tien et ceux de ton groupe (même party_id). Les autres joueurs
    sont désignés par leur agent, pour respecter le mode incognito.
    """
    if not isinstance(m, dict):
        return None
    meta = m.get("metadata") or {}
    players = [p for p in m.get("players") or [] if isinstance(p, dict)]
    me = next((p for p in players if p.get("puuid") == puuid), None)
    if me is None:
        return None
    my_team, my_party = me.get("team_id"), me.get("party_id")
    team_of = {p.get("puuid"): p.get("team_id") for p in players}
    teams = {t.get("team_id"): t for t in m.get("teams") or []}
    mine_t = teams.get(my_team) or {}
    rw, rl = (mine_t.get("rounds") or {}).get("won"), (mine_t.get("rounds") or {}).get("lost")
    rounds = m.get("rounds") or []
    n_rounds = len(rounds) or ((rw or 0) + (rl or 0)) or 1

    kills = [k for k in m.get("kills") or [] if isinstance(k, dict)]
    by_round: dict = {}
    for k in kills:
        by_round.setdefault(k.get("round"), []).append(k)
    for ks in by_round.values():
        ks.sort(key=lambda k: k.get("time_in_round_in_ms") or 0)

    # Par joueur et par manche : first blood / first death, KAST, multi-kills, clutchs
    pids = [p.get("puuid") for p in players]
    acc = {pu: {"fb": 0, "fd": 0, "kast": 0, "multi_pts": 0.0, "clutch_pts": 0.0, "plants": 0, "defuses": 0,
                "multis": {"3K": 0, "4K": 0, "ACE": 0}, "clutches": [], "rk": {}} for pu in pids}
    for i, r in enumerate(rounds):
        rid = r.get("id", i)
        ks = by_round.get(rid, [])
        for key, ev in (("plants", "plant"), ("defuses", "defuse")):
            who = _pu((r.get(ev) or {}).get("player"))
            if who in acc:
                acc[who][key] += 1
        real = [k for k in ks if is_real_kill(k, team_of)]
        if real and _pu(real[0].get("killer")) in acc:
            acc[_pu(real[0].get("killer"))]["fb"] += 1
        if ks and _pu(ks[0].get("victim")) in acc:
            acc[_pu(ks[0].get("victim"))]["fd"] += 1
        kc: dict = {}
        for k in real:
            kc[_pu(k.get("killer"))] = kc.get(_pu(k.get("killer")), 0) + 1
        assisted = {_pu(a) for k in ks for a in k.get("assistants") or []}
        deaths = {}
        for k in ks:
            deaths.setdefault(_pu(k.get("victim")), k)
        alive = {t: {pu for pu in pids if team_of.get(pu) == t} for t in set(team_of.values())}
        last_man: dict = {}
        for k in ks:
            v = _pu(k.get("victim"))
            for t, s_ in alive.items():
                s_.discard(v)
            for t, s_ in alive.items():
                others = sum(len(o) for t2, o in alive.items() if t2 != t)
                if t not in last_man and len(s_) == 1 and others:
                    last_man[t] = (next(iter(s_)), others)
        for t, (pu, vs) in last_man.items():
            if r.get("winning_team") == t and pu in acc:
                acc[pu]["clutches"].append({"round": i + 1, "vs": vs})
                acc[pu]["clutch_pts"] += 0.5 * vs
        for pu in pids:
            a = acc[pu]
            n = kc.get(pu, 0)
            a["rk"][rid] = n
            if n >= 5:
                a["multis"]["ACE"] += 1
            elif n >= 3:
                a["multis"]["4K" if n == 4 else "3K"] += 1
            if n >= 3:
                a["multi_pts"] += n - 2
            death = deaths.get(pu)
            traded = False
            if death:
                killer, t0 = _pu(death.get("killer")), death.get("time_in_round_in_ms") or 0
                traded = bool(killer and killer != pu) and any(
                    _pu(k.get("victim")) == killer and team_of.get(_pu(k.get("killer"))) == team_of.get(pu)
                    and 0 <= (k.get("time_in_round_in_ms") or 0) - t0 <= 5000 for k in real)
            if n or pu in assisted or not death or traded:
                a["kast"] += 1

    def visible(p):
        return p.get("puuid") == puuid or (my_party and p.get("party_id") == my_party)

    rows = []
    for p in players:
        st = p.get("stats") or {}
        a = acc.get(p.get("puuid")) or {}
        shots = sum(int(st.get(k) or 0) for k in ("headshots", "bodyshots", "legshots"))
        dmg = (st.get("damage") or {}).get("dealt")
        score = st.get("score") or 0
        show = visible(p)
        ally = p.get("team_id") == my_team
        t = teams.get(p.get("team_id")) or {}
        tw = (t.get("rounds") or {}).get("won")
        adr = round(dmg / n_rounds) if dmg is not None else None
        perf = perf_score({"kills": st.get("kills"), "deaths": st.get("deaths"), "assists": st.get("assists"),
                           "adr": adr, "kast": a.get("kast", 0), "fb": a.get("fb", 0), "fd": a.get("fd", 0),
                           "multi_pts": a.get("multi_pts", 0), "clutch_pts": a.get("clutch_pts", 0)},
                          n_rounds, (tw / n_rounds) if tw is not None and rounds else None)
        tier = (p.get("tier") or {}).get("id") if isinstance(p.get("tier"), dict) else p.get("tier")
        rows.append({
            "_pu": p.get("puuid"), "_party": p.get("party_id"),
            "team": "ally" if ally else "enemy",
            "agent": (p.get("agent") or {}).get("name") or "",
            "name": (p.get("name") or "") if show else "", "tag": (p.get("tag") or "") if show else "",
            "self": p.get("puuid") == puuid, "party": bool(show and p.get("puuid") != puuid),
            "kills": st.get("kills"), "deaths": st.get("deaths"), "assists": st.get("assists"),
            "acs": round(score / n_rounds), "adr": adr,
            "hs": round(100 * int(st.get("headshots") or 0) / shots) if shots else None,
            "fb": a.get("fb", 0), "fd": a.get("fd", 0), "score": score, "dmg": dmg,
            "plants": a.get("plants", 0), "defuses": a.get("defuses", 0),
            "tier_id": tier, "rank": tier_short(tier), "rank_color": tier_info(tier)[1] if tier_short(tier) else "",
            "kast": round(100 * a.get("kast", 0) / n_rounds) if rounds else None,
            "perf": perf["score"], "grade": perf["grade"], "_parts": perf["parts"],
        })
    for i, r_ in enumerate(sorted(rows, key=lambda r_: -r_["perf"])):
        r_["perf_rank"] = i + 1
    rows.sort(key=lambda r: (r["team"] != "ally", -r["acs"]))
    # Groupes (2 joueurs ou plus) : numérotés, ton groupe d'abord. Aucun pseudo, juste un numéro.
    sizes: dict = {}
    for r_ in rows:
        if r_["_party"]:
            sizes[r_["_party"]] = sizes.get(r_["_party"], 0) + 1
    order = [my_party] if sizes.get(my_party, 0) >= 2 else []
    order += [r_["_party"] for r_ in rows if sizes.get(r_["_party"], 0) >= 2 and r_["_party"] not in order]
    order = list(dict.fromkeys(order))
    idx_of: dict = {}
    for i, r_ in enumerate(rows):
        r_["group"] = order.index(r_["_party"]) + 1 if r_["_party"] in order else None
        idx_of[r_.pop("_pu")] = i
        r_.pop("_party")
    for key, pool in (("mvp_match", rows), ("mvp_team", [r for r in rows if r["team"] == "ally"])):
        if pool:
            max(pool, key=lambda r: r["score"])[key] = True

    mine = acc.get(puuid) or {}
    my_kills_by_round = mine.get("rk") or {}
    weapons: dict = {}
    for k in kills:
        if _pu(k.get("killer")) == puuid and is_real_kill(k, team_of):
            w = (k.get("weapon") or {}).get("name") or "Capacité"
            weapons[w] = weapons.get(w, 0) + 1

    rr = []
    for i, r in enumerate(rounds):
        rid = r.get("id", i)
        win = r.get("winning_team") == my_team
        ally_val = enemy_val = 0
        my_weapon = ""
        pl = [None] * len(rows)          # équipement et chiffres de chaque joueur, dans l'ordre du tableau
        for s_ in r.get("stats") or []:
            pu = _pu(s_.get("player"))
            eco = s_.get("economy") or {}
            val = int(eco.get("loadout_value") or 0)
            if team_of.get(pu) == my_team:
                ally_val += val
            else:
                enemy_val += val
            if pu == puuid:
                my_weapon = (eco.get("weapon") or {}).get("name") or ""
            if pu in idx_of:
                dmg_r = sum(int(e.get("damage") or 0) for e in s_.get("damage_events") or [] if isinstance(e, dict))
                pl[idx_of[pu]] = {"w": (eco.get("weapon") or {}).get("name") or "",
                                  "ar": (eco.get("armor") or {}).get("name") or "",
                                  "val": val, "rem": eco.get("remaining"), "dmg": dmg_r}
        ks = by_round.get(rid, [])
        dead = {_pu(k.get("victim")) for k in ks}
        kc_r: dict = {}
        kf = []
        for k in ks:
            kp, vp = _pu(k.get("killer")), _pu(k.get("victim"))
            real = is_real_kill(k, team_of)
            if real:
                kc_r[kp] = kc_r.get(kp, 0) + 1
            kf.append({"t": k.get("time_in_round_in_ms") or 0,
                       "k": idx_of.get(kp) if kp and kp != vp else None, "v": idx_of.get(vp),
                       "w": (k.get("weapon") or {}).get("name") or ("Spike" if kp == vp else "Capacité"),
                       "a": [idx_of[_pu(x)] for x in k.get("assistants") or [] if _pu(x) in idx_of],
                       "tk": bool(kp and kp != vp and not real)})
            at, src = kill_positions(k)              # où la victime est morte, d'où le tueur a tiré (Deathmap, coaching)
            if at:
                kf[-1]["at"] = at
            if src:
                kf[-1]["from"] = src
        for pu, j in idx_of.items():
            if pl[j] is None:
                pl[j] = {"w": "", "ar": "", "val": None, "rem": None, "dmg": None}
            pl[j]["k"] = kc_r.get(pu, 0)
            pl[j]["dead"] = pu in dead

        def ev(name):
            e = r.get(name) or {}
            who = _pu(e.get("player"))
            if not who:
                return None
            return {"p": idx_of.get(who), "t": e.get("round_time_in_ms"), "site": e.get("site") or ""}
        rr.append({"n": i + 1, "win": win, "kind": _round_kind(r.get("result")),
                   "ceremony": _CEREMONIES.get(str(r.get("ceremony") or "").lower(), ""),
                   "my_kills": my_kills_by_round.get(rid, 0), "weapon": my_weapon,
                   "eco_ally": ally_val, "eco_enemy": enemy_val,
                   "kf": kf, "pl": pl, "plant": ev("plant"), "defuse": ev("defuse")})

    best = max(rr, key=lambda x: (x["my_kills"], -x["n"])) if rr else None
    myrow = next(r for r in rows if r["self"])
    parts = myrow.get("_parts") or {}
    for r_ in rows:
        r_.pop("_parts", None)
    won = mine_t.get("won")
    result = "draw" if rw is not None and rw == rl else ("win" if won else "loss" if won is False else None)
    q = meta.get("queue") or {}
    return {
        "match_id": meta.get("match_id"), "started_at": meta.get("started_at"),
        "map": map_name((meta.get("map") or {}).get("name")),
        "mode": queue_name(q.get("id"), q.get("name") or ""),
        "duration_s": round((meta.get("game_length_in_ms") or 0) / 1000) or None,
        "agent": myrow["agent"], "result": result, "rounds_won": rw, "rounds_lost": rl,
        "me": {**myrow, "fd": mine.get("fd", 0), "clutches": mine.get("clutches", []),
               "multis": mine.get("multis", {"3K": 0, "4K": 0, "ACE": 0}),
               "perf_parts": parts, "lobby": len(rows),
               "best_round": {"n": best["n"], "kills": best["my_kills"]} if best and best["my_kills"] else None,
               "weapons": sorted(weapons.items(), key=lambda x: -x[1])[:3]},
        "players": rows, "rounds": rr,
    }


# ── État partagé ────────────────────────────────────────────────────────────

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_wake = threading.Event()

_cfg: dict = dict(_DEFAULT_CONFIG)
_cfg_mtime: float | None = None

_state: dict = {
    "account": {"name": "", "tag": "", "puuid": "", "level": None, "region": ""},
    "live": {"running": False, "state": None, "map": "", "mode": "", "queue_id": "", "custom": False,
             "score_ally": None, "score_enemy": None, "party_size": None,
             "tier_id": None, "level": None, "updated": 0.0,
             "agent": "", "agent_slug": "", "agent_state": "",
             "team": [], "players": [], "party": [], "side": "", "phase_end": None,
             "enemy_locks": None, "enemy_size": None, "ranked": None},
    "rank": None,
    "matches": [],
    "matches_comp": [],
    "recap": None,
    "recap_comp": None,
    "stats": None,
    "henrik": {"ok": False, "error": None, "updated": 0.0, "next": 0.0},
    # Lecture de l'écran (valo_hud) : rien n'est affiché, les données sont publiées pour la suite.
    "screen": {"active": False, "updated": 0.0, "error": None, "hud": None,
               "scoreboard": None, "match": None, "round": None, "rounds": {},
               "killfeed": None, "kills": []},
}

_LIVE_STALE_S = 12.0


def _atomic_write_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + f".{threading.get_ident()}.tmp")   # un fichier par thread
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _load_config() -> None:
    """Relit valorant_config.json s'il a changé (édition à chaud de la clé)."""
    global _cfg, _cfg_mtime
    try:
        mtime = CONFIG_PATH.stat().st_mtime
    except OSError:
        if _cfg_mtime is not None:
            _cfg, _cfg_mtime = dict(_DEFAULT_CONFIG), None
        return
    if mtime == _cfg_mtime:
        return
    try:
        loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        cfg = dict(_DEFAULT_CONFIG)
        cfg.update({k: v for k, v in loaded.items() if k in _DEFAULT_CONFIG})
        if cfg["panel"] not in PANEL_MODES:
            cfg["panel"] = "after_lyrics"
        with _lock:
            _cfg = cfg
        _cfg_mtime = mtime
        print(f"[VALORANT] Config chargée (clé HenrikDev : {'oui' if _api_key() else 'non'})")
    except Exception as e:
        print(f"[VALORANT] Config illisible ({CONFIG_PATH.name}) : {e}")
        _cfg_mtime = mtime


def _api_key() -> str:
    return (os.environ.get("HDEV_API_KEY") or _cfg.get("api_key") or "").strip()


def _load_cache() -> None:
    try:
        data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return
    with _lock:
        if isinstance(data.get("account"), dict):
            _state["account"].update(data["account"])
        if isinstance(data.get("rank"), dict):
            _state["rank"] = data["rank"]
        if isinstance(data.get("matches"), list):
            _state["matches"] = data["matches"]
        if isinstance(data.get("recap"), dict):
            _state["recap"] = data["recap"]
        if isinstance(data.get("matches_comp"), list):
            _state["matches_comp"] = data["matches_comp"]
        if isinstance(data.get("recap_comp"), dict):
            _state["recap_comp"] = data["recap_comp"]
        if isinstance(data.get("stats"), dict):
            _state["stats"] = data["stats"]
        _state["henrik"]["updated"] = float(data.get("updated") or 0)


def _save_cache() -> None:
    with _lock:
        data = copy.deepcopy({
            "account": _state["account"],
            "rank": _state["rank"],
            "matches": _state["matches"],
            "recap": _state["recap"],
            "matches_comp": _state["matches_comp"],
            "recap_comp": _state["recap_comp"],
            "stats": _state["stats"],
            "updated": _state["henrik"]["updated"],
        })
    try:
        _atomic_write_json(CACHE_PATH, data)
    except Exception as e:
        print(f"[VALORANT] Cache non écrit : {e}")


# ── Client local (lockfile + présence) ──────────────────────────────────────

def _lockfile_path() -> Path | None:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        return None
    return Path(base) / "Riot Games" / "Riot Client" / "Config" / "lockfile"


# Le Riot Client sert l'API locale avec un certificat auto-signé : la vérification
# est désactivée UNIQUEMENT pour 127.0.0.1, jamais pour HenrikDev.
_LOCAL_SSL = ssl.create_default_context()
_LOCAL_SSL.check_hostname = False
_LOCAL_SSL.verify_mode = ssl.CERT_NONE

_local_session: dict = {"port": None, "auth": None, "puuid": None, "checked": 0.0}

# Ratés consécutifs de l'API locale (requête en échec, présence absente) avant de
# déclarer le jeu fermé : un seul raté ne doit pas faire clignoter le panel.
_LOCAL_MISS_MAX = 3
_local_miss = {"n": 0}


def _local_miss_or_off() -> str | None:
    """Raté ponctuel : on garde l'état précédent. Raté répété : jeu considéré fermé."""
    _local_miss["n"] += 1
    if _local_miss["n"] < _LOCAL_MISS_MAX:
        with _lock:
            live = _state["live"]
            if live.get("running"):
                return live.get("state") or "MENUS"
    _set_live_off()
    return None


def _read_lockfile() -> tuple[int, str] | None:
    path = _lockfile_path()
    if path is None or not path.exists():
        return None
    try:
        name, pid, port, password, proto = path.read_text(encoding="utf-8").strip().split(":")[:5]
        return int(port), password
    except Exception:
        return None


def _local_get(port: int, auth: str, path: str):
    req = urllib.request.Request(
        f"https://127.0.0.1:{port}{path}",
        headers={"Authorization": "Basic " + auth},
    )
    with urllib.request.urlopen(req, timeout=2, context=_LOCAL_SSL) as r:
        return json.loads(r.read().decode("utf-8"))


def _reset_account_data() -> None:
    """Changement de compte (_lock tenu) : rang, matchs, récaps, stats et caches de l'ancien compte."""
    global _stored_rows, _stored_loaded
    _state.update({"rank": None, "matches": [], "matches_comp": [], "recap": None,
                   "recap_comp": None, "stats": None})
    _state["account"].update({"name": "", "tag": "", "region": "", "level": None})
    _stored_rows, _stored_loaded = [], False
    _riot_rank.clear()
    _select_cache.update(key=None, data=None, ctx=None)
    _tips_cache.update(key=None, data=[])


def _set_live_off() -> None:
    with _lock:
        live = _state["live"]
        live.update({"running": False, "state": None, "map": "", "mode": "", "queue_id": "", "custom": False,
                     "score_ally": None, "score_enemy": None, "party_size": None,
                     "agent": "", "agent_slug": "", "agent_state": "", "party": []})
        live.update(_MATCH_EMPTY)
        live["updated"] = time.time()
    _glz["core_match"], _glz["core_full"] = None, None     # last_match reste, pour le récap


def _poll_local() -> str | None:
    """Met à jour _state['live']. Retourne l'état de boucle (MENUS/PREGAME/INGAME) ou None."""
    lf = _read_lockfile()
    if lf is None:
        _set_live_off()
        return None
    port, password = lf
    auth = base64.b64encode(f"riot:{password}".encode()).decode()

    try:
        # Session : qui est connecté (puuid + Riot ID). Relue toutes les 30 s.
        if (_local_session["port"] != port or _local_session["puuid"] is None
                or time.time() - _local_session["checked"] > 30):
            sess = _local_get(port, auth, "/chat/v1/session")
            _local_session.update({"port": port, "auth": auth, "checked": time.time(),
                                   "puuid": sess.get("puuid")})
            if sess.get("puuid"):
                with _lock:
                    acc = _state["account"]
                    if acc.get("puuid") and acc["puuid"] != sess["puuid"]:
                        # Autre compte connecté : on jette tout ce qui concerne l'ancien
                        _reset_account_data()
                        _henrik_reschedule(5)
                    acc["puuid"] = sess["puuid"]
                    if sess.get("game_name"):
                        acc["name"] = sess["game_name"]
                        acc["tag"] = sess.get("game_tag") or acc.get("tag", "")

        puuid = _local_session["puuid"]
        pres = _local_get(port, auth, "/chat/v4/presences").get("presences") or []
    except Exception:
        # Riot Client ouvert mais API pas prête, ou client en train de se fermer
        return _local_miss_or_off()

    mine = next((p for p in pres if p.get("puuid") == puuid and p.get("product") == "valorant"), None)
    if mine is None:
        return _local_miss_or_off()   # Riot Client ouvert, Valorant pas lancé (ou présence absente un instant)

    _local_miss["n"] = 0
    info = parse_presence(decode_presence_private(mine.get("private")))
    party, party_ids = parse_party(pres, puuid)
    info["party"] = party
    with _lock:
        _state["live"].update(info)
        _state["live"]["running"] = True
        _state["live"]["updated"] = time.time()
        if info.get("level"):
            _state["account"]["level"] = info["level"]
    _poll_agent(port, auth, puuid, info.get("state"), party_ids)
    return info.get("state")


# ── Agent en direct (serveurs de partie glz, lecture seule) ────────────────

AGENTS_PATH = _HERE / "valorant_agents.json"
_PLATFORM_B64 = base64.b64encode(json.dumps({
    "platformType": "PC", "platformOS": "Windows",
    "platformOSVersion": "10.0.19042.1.256.64bit", "platformChipset": "Unknown",
}).encode()).decode()

_glz: dict = {"region": None, "shard": None, "version": None, "access": None, "ent": None,
              "token_at": 0.0, "info_at": 0.0, "core_match": None, "core_full": None, "next": 0.0,
              "last_match": None, "core_checked": 0.0}
_MATCH_EMPTY = {"team": [], "players": [], "side": "", "phase_end": None,
                "enemy_locks": None, "enemy_size": None, "ranked": None, "match_id": ""}
_agents: dict = {}          # uuid → nom affiché
_roles: dict = {}           # nom d'agent → rôle en français
_agents_at = 0.0
_ROLE_FR = {"duelist": "Duelliste", "controller": "Contrôleur", "initiator": "Initiateur", "sentinel": "Sentinelle"}
_agent_note = {"msg": ""}


def _note(msg: str) -> None:
    """Journal de l'agent en direct : une ligne seulement quand le message change."""
    if msg != _agent_note["msg"]:
        _agent_note["msg"] = msg
        print(f"[VALORANT] Agent : {msg}")
        with _lock:
            _state["live"]["agent_note"] = msg


_GLZ_RE = re.compile(r"https://glz-([a-z]+)-1\.([a-z]+)\.a\.pvp\.net")


def _region_from_log() -> tuple[str, str] | None:
    """Secours : l'adresse glz-<région>-1.<shard>.a.pvp.net apparaît dans ShooterGame.log."""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        return None
    try:
        with open(Path(base) / "VALORANT" / "Saved" / "Logs" / "ShooterGame.log", encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = _GLZ_RE.search(line)
                if m:
                    return m.group(1), m.group(2)
    except OSError:
        pass
    return None


def _load_agents() -> None:
    """Table uuid → nom : cache disque, rafraîchi depuis valorant-api.com une fois par jour."""
    global _agents, _agents_at, _roles
    if _agents and _roles and time.time() - _agents_at < 86400:
        return
    try:
        data = json.loads(AGENTS_PATH.read_text(encoding="utf-8"))
        if isinstance(data.get("agents"), dict):
            _agents = data["agents"]
            _roles = data.get("roles") or {}
            _agents_at = float(data.get("at") or 0)
    except Exception:
        pass
    if _agents and _roles and time.time() - _agents_at < 86400:
        return
    try:
        req = urllib.request.Request("https://valorant-api.com/v1/agents?isPlayableCharacter=true",
                                     headers={"User-Agent": "BoxScreen/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            res = json.loads(r.read().decode("utf-8"))
        table = {a["uuid"].lower(): a["displayName"] for a in res.get("data") or [] if a.get("uuid")}
        roles = {a["displayName"]: _ROLE_FR.get(str((a.get("role") or {}).get("displayName") or "").lower(), "")
                 for a in res.get("data") or [] if a.get("displayName")}
        if table:
            _agents, _roles, _agents_at = table, roles, time.time()
            _atomic_write_json(AGENTS_PATH, {"at": _agents_at, "agents": table, "roles": roles})
    except Exception as e:
        _agents_at = time.time() - 86400 + 600   # réessaie dans 10 min
        print(f"[VALORANT] Liste des agents indisponible : {e}")


def _client_version() -> str | None:
    """Version du client, lue dans ShooterGame.log (sinon valorant-api.com)."""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        log = Path(base) / "VALORANT" / "Saved" / "Logs" / "ShooterGame.log"
        try:
            with open(log, encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if "CI server version:" in line:
                        v = line.split("CI server version:", 1)[1].strip()   # release-XX.YY-shipping-N-NNNNNNN
                        if v:
                            return v
        except OSError:
            pass
    try:
        req = urllib.request.Request("https://valorant-api.com/v1/version", headers={"User-Agent": "BoxScreen/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return (json.loads(r.read().decode("utf-8")).get("data") or {}).get("riotClientVersion")
    except Exception:
        return None


def _glz_prepare(port: int, auth: str) -> bool:
    now = time.time()
    if now - _glz["token_at"] > 240 or not _glz["access"]:
        try:
            tok = _local_get(port, auth, "/entitlements/v1/token")
        except Exception as e:
            _note(f"jeton du client local illisible ({e})")
            return False
        _glz.update({"access": tok.get("accessToken"), "ent": tok.get("token"), "token_at": now})
        if not (_glz["access"] and _glz["ent"]):
            _note("le client local n'a pas donné de jeton (accessToken / token vides)")
            return False
    if not _glz["region"] or now - _glz["info_at"] > 600:
        rs, src = None, ""
        try:
            rs, src = parse_sessions_region(_local_get(port, auth, "/product-session/v1/external-sessions")), "client"
        except Exception:
            pass
        if not rs:
            rs, src = _region_from_log(), "ShooterGame.log"
        if not rs and _cfg.get("affinity"):
            reg = str(_cfg["affinity"]).lower()
            rs, src = (reg, "na" if reg in ("latam", "br") else reg), "config"
        if rs:
            if rs != (_glz["region"], _glz["shard"]):
                print(f"[VALORANT] Agent : serveur glz-{rs[0]}-1.{rs[1]} (trouvé via {src})")
            _glz["region"], _glz["shard"] = rs
        _glz["version"] = _client_version() or _glz["version"]
        if not _glz["version"]:
            print("[VALORANT] Agent : version du client introuvable (ShooterGame.log et valorant-api.com)")
        _glz["info_at"] = now
    if not _glz["region"]:
        _note("région introuvable (ni dans le client, ni dans ShooterGame.log, ni dans la config)")
        return False
    return True


def _glz_get(path: str):
    return _riot_get(f"https://glz-{_glz['region']}-1.{_glz['shard']}.a.pvp.net{path}")


def _pd_get(path: str, timeout: float = 8):
    """Serveurs « pd » de Riot (détail des matchs, RR) : mêmes jetons que glz."""
    return _riot_get(f"https://pd.{_glz['shard']}.a.pvp.net{path}", timeout)


def _riot_get(url: str, timeout: float = 4):
    headers = {"Authorization": "Bearer " + _glz["access"], "X-Riot-Entitlements-JWT": _glz["ent"],
               "X-Riot-ClientPlatform": _PLATFORM_B64,
               # Les serveurs de partie refusent souvent l'agent par défaut de Python (Python-urllib)
               "User-Agent": "ShooterGame/13 Windows/10.0.19043.1.256.64bit"}
    if _glz["version"]:
        headers["X-Riot-ClientVersion"] = _glz["version"]
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _set_agent(cid: str, state: str) -> None:
    if cid and cid not in _agents:
        _load_agents()
    name = _agents.get(cid, "") if cid else ""
    if cid and not name:
        _note(f"agent {cid} inconnu dans la liste valorant-api.com")
    elif name:
        _note(f"{name} ({state})")
    with _lock:
        _state["live"].update({"agent": name, "agent_slug": agent_slug(name), "agent_state": state if name else ""})


def _agent_name(cid: str) -> str:
    if cid and cid not in _agents:
        _load_agents()
    return _agents.get(cid, "") if cid else ""


def _named(rows: list[dict]) -> list[dict]:
    """Remplace les uuid d'agent par leur nom (aucun pseudo de joueur ici)."""
    out = []
    for r in rows:
        r = dict(r)
        r["agent"] = _agent_name(r.pop("cid", ""))
        out.append(r)
    return out


def _poll_agent(port: int, auth: str, puuid: str, loop: str | None, party: set | None = None) -> None:
    """Sélection (pregame) puis partie (core-game) : ton agent, ton équipe, les 10 agents. Ne lève jamais."""
    if loop in ("PREGAME", "INGAME") and not _cfg.get("live_agent", True):
        _note("désactivé (live_agent=false)")
    if loop not in ("PREGAME", "INGAME") or not _cfg.get("live_agent", True) or not puuid:
        _glz["core_match"], _glz["core_full"] = None, None
        _set_agent("", "")
        with _lock:
            _state["live"].update(_MATCH_EMPTY)
        return
    if time.time() < _glz["next"]:
        return
    try:
        if not _glz_prepare(port, auth):
            return
        if loop == "PREGAME":
            mid = _glz_get(f"/pregame/v1/players/{puuid}").get("MatchID")
            payload = _glz_get(f"/pregame/v1/matches/{mid}") if mid else None
            res = parse_pregame_match(payload, puuid) if payload else None
            if res:
                _set_agent(res[0], res[1] or "selected")
                if not res[0]:
                    _note("sélection en cours, aucun agent survolé")
                full = parse_pregame_full(payload, puuid, party)
                with _lock:
                    _state["live"].update({
                        "team": _named(full["team"]), "players": [], "side": full["side"],
                        "phase_end": time.time() + full["phase_left"] if full["phase_left"] else None,
                        "enemy_locks": full["enemy_locks"], "enemy_size": full["enemy_size"],
                        "ranked": full["ranked"]})
            else:
                _note("sélection : joueur absent de la réponse pregame")
        else:
            # Une fois le match lu, on ne revérifie son ID qu'une fois par minute (au lieu de toutes les 2 s).
            # Le match n'est retenu qu'après une lecture réussie : un échec est retenté au tour suivant.
            now = time.time()
            if not (_glz["core_match"] and _glz["core_full"]) or now - _glz["core_checked"] > 60:
                mid = _glz_get(f"/core-game/v1/players/{puuid}").get("MatchID")
                _glz["core_checked"] = now
                if mid and not (mid == _glz["core_match"] and _glz["core_full"]):
                    _glz["core_match"], _glz["core_full"] = None, None
                    _glz["last_match"] = mid          # gardé après la partie, pour le récap immédiat
                    full = parse_coregame_full(_glz_get(f"/core-game/v1/matches/{mid}"), puuid, party)
                    if full["players"]:
                        _glz["core_match"], _glz["core_full"] = mid, full
                    else:
                        _note("partie : liste des joueurs vide, nouvel essai dans 2 s")
            full = _glz["core_full"] or {"players": [], "side": "", "ranked": None}
            me = next((r for r in full["players"] if r["self"]), None)
            _set_agent(me["cid"] if me else "", "ingame")
            with _lock:
                _state["live"].update({"team": [], "players": _named(full["players"]), "side": full["side"],
                                       "phase_end": None, "enemy_locks": None, "enemy_size": None,
                                       "ranked": full["ranked"], "match_id": _glz["core_match"] or ""})
    except urllib.error.HTTPError as e:
        where = "sélection (pregame)" if loop == "PREGAME" else "partie (core-game)"
        try:
            detail = e.read().decode("utf-8", "replace").strip().replace("\n", " ")[:220]
        except Exception:
            detail = ""
        ver = _glz["version"] or "aucune"
        _note(f"HTTP {e.code} sur {where}, serveur glz-{_glz['region']}-1.{_glz['shard']}, version {ver}"
              + (f" : {detail}" if detail else ""))
        if e.code in (400, 401, 403):
            _glz["token_at"] = 0.0          # jeton expiré : on le relit au prochain tour
        _glz["next"] = time.time() + (2 if e.code == 404 else 15)
    except Exception as e:
        _glz["next"] = time.time() + 15
        _note(f"indisponible ({e})")


# ── HenrikDev ───────────────────────────────────────────────────────────────

class _HenrikError(Exception):
    def __init__(self, msg: str, retry_after: float | None = None):
        super().__init__(msg)
        self.retry_after = retry_after


# Clé Basic : 30 requêtes / min. Rafraîchissements et rattrapage partagent ce compteur,
# avec une marge, pour ne jamais se faire refuser.
HENRIK_PER_MIN = 25
_henrik_calls: list[float] = []
_henrik_rate_lock = threading.Lock()


def _henrik_slot() -> None:
    """Attend qu'une requête HenrikDev soit permise (fenêtre glissante de 60 s)."""
    while True:
        with _henrik_rate_lock:
            now = time.monotonic()
            while _henrik_calls and now - _henrik_calls[0] >= 60:
                _henrik_calls.pop(0)
            if len(_henrik_calls) < HENRIK_PER_MIN:
                _henrik_calls.append(now)
                return
            wait = 60 - (now - _henrik_calls[0]) + 0.05
        time.sleep(wait)


def _henrik_get(path: str, params: dict | None = None) -> dict:
    _henrik_slot()
    url = HENRIK_BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Authorization": _api_key(),
        "Accept": "application/json",
        "User-Agent": "BoxScreen/1.0 (+valorant_source.py)",
    })
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429:
            ra = e.headers.get("Retry-After") or e.headers.get("X-RateLimit-Reset")
            try:
                ra = float(ra)
            except (TypeError, ValueError):
                ra = 120.0
            raise _HenrikError("Limite de requêtes HenrikDev atteinte", retry_after=ra)
        if e.code in (401, 403):
            raise _HenrikError("Clé HenrikDev refusée (vérifie api_key)")
        if e.code == 404:
            raise _HenrikError("Compte introuvable chez HenrikDev (Riot ID ou région ?)")
        raise _HenrikError(f"HenrikDev HTTP {e.code}")
    except urllib.error.URLError as e:
        raise _HenrikError(f"HenrikDev injoignable ({e.reason})")


def _henrik_reschedule(delay: float) -> None:
    """Avance le prochain rafraîchissement (n'appeler qu'avec _lock tenu ou depuis le thread)."""
    h = _state["henrik"]
    target = time.time() + delay
    if target < h["next"]:
        h["next"] = target
    _wake.set()


# ── Statistiques sur tout l'historique (HenrikDev stored matches) ──────────

def parse_stored(payload, puuid: str) -> list[dict]:
    """/v1/by-puuid/stored-matches → lignes compactes, une par match, du point de vue du joueur."""
    rows = []
    for m in (payload or {}).get("data") or []:
        if not isinstance(m, dict):
            continue
        meta, st, teams = m.get("meta") or {}, m.get("stats") or {}, m.get("teams") or {}
        if st.get("puuid") and puuid and st.get("puuid") != puuid:
            continue
        team = str(st.get("team") or "").lower()
        mine, other = (teams.get("red"), teams.get("blue")) if team == "red" else (teams.get("blue"), teams.get("red"))
        if mine is None or other is None:
            continue
        shots = st.get("shots") or {}
        rows.append({
            "id": meta.get("id"), "at": meta.get("started_at"),
            "mode": str(meta.get("mode") or "").lower(),
            "map": map_name((meta.get("map") or {}).get("name")),
            "agent": (st.get("character") or {}).get("name") or "",
            "season": (meta.get("season") or {}).get("short") or (meta.get("season") or {}).get("id") or "",
            "season_id": str((meta.get("season") or {}).get("id") or "").lower(),
            "tier": st.get("tier"),
            "k": st.get("kills") or 0, "d": st.get("deaths") or 0, "a": st.get("assists") or 0,
            "score": st.get("score") or 0, "dmg": (st.get("damage") or {}).get("made"),
            "dmg_rcv": (st.get("damage") or {}).get("received"),
            "head": shots.get("head") or 0, "body": shots.get("body") or 0, "leg": shots.get("leg") or 0,
            "rw": int(mine), "rl": int(other),
        })
    rows.sort(key=lambda r: r["at"] or "")
    return rows


def row_from_v4(m: dict, puuid: str) -> dict | None:
    """Match complet HenrikDev v4 → même ligne compacte que parse_stored (pour l'historique local)."""
    if not isinstance(m, dict):
        return None
    meta = m.get("metadata") or {}
    me = next((p for p in m.get("players") or [] if isinstance(p, dict) and p.get("puuid") == puuid), None)
    if me is None or not meta.get("match_id"):
        return None
    if meta.get("is_completed") is False:
        return None
    teams = {str(t.get("team_id") or "").lower(): t for t in m.get("teams") or [] if isinstance(t, dict)}
    mine = teams.get(str(me.get("team_id") or "").lower()) or {}
    rw, rl = (mine.get("rounds") or {}).get("won"), (mine.get("rounds") or {}).get("lost")
    if rw is None or rl is None:
        return None
    st = me.get("stats") or {}
    season = meta.get("season") or {}
    q = meta.get("queue") or {}
    return {
        "id": meta.get("match_id"), "at": meta.get("started_at"),
        "mode": str(q.get("id") or q.get("mode_type") or "").lower(),
        "map": map_name((meta.get("map") or {}).get("name")),
        "agent": (me.get("agent") or {}).get("name") or "",
        "season": season.get("short") or season.get("id") or "",
        "season_id": str(season.get("id") or "").lower(),
        "tier": (me.get("tier") or {}).get("id"),
        "k": st.get("kills") or 0, "d": st.get("deaths") or 0, "a": st.get("assists") or 0,
        "score": st.get("score") or 0, "dmg": (st.get("damage") or {}).get("dealt"),
        "dmg_rcv": (st.get("damage") or {}).get("received"),
        "head": st.get("headshots") or 0, "body": st.get("bodyshots") or 0, "leg": st.get("legshots") or 0,
        "rw": int(rw), "rl": int(rl),
        "detail": detail_from_v4(m, puuid),
    }


_HALF = {"competitive": 12, "unrated": 12, "premier": 12, "custom": 12}


def _side(team: str, idx: int, half: int) -> str:
    """Côté d'une équipe à la manche idx (0 = première). Rouge commence en attaque ; en prolongation, ça alterne."""
    red_atk = idx < half or (idx >= 2 * half and (idx - 2 * half) % 2 == 0)
    is_red = team.lower() == "red"
    return "atk" if red_atk == is_red else "def"


def detail_from_v4(m: dict, puuid: str) -> dict | None:
    """Détail d'un match complet v4, de ton point de vue : duels, côtés, armes, économie, spike, groupe, KAST."""
    try:
        meta = m.get("metadata") or {}
        players = [p for p in m.get("players") or [] if isinstance(p, dict)]
        me = next((p for p in players if p.get("puuid") == puuid), None)
        if me is None:
            return None
        my_team = str(me.get("team_id") or "")
        team_of = {p.get("puuid"): str(p.get("team_id") or "") for p in players}
        rounds = m.get("rounds") or []
        kills = [k for k in m.get("kills") or [] if isinstance(k, dict)]
        by_round: dict = {}
        for k in kills:
            by_round.setdefault(k.get("round"), []).append(k)
        half = _HALF.get(str((meta.get("queue") or {}).get("id") or "").lower())

        fb = fd = kast = plants = defuses = 0
        clutch, clutch_try = {}, {}                     # clutchs gagnés / tentés (dernier en vie), par nombre d'adversaires
        multis = {"3K": 0, "4K": 0, "ACE": 0}
        sides = {"atk": [0, 0], "def": [0, 0]}          # [gagnées, jouées]
        pistol = [0, 0]
        eco = {"eco": [0, 0, 0], "force": [0, 0, 0], "full": [0, 0, 0]}   # [gagnées, jouées, tes kills]
        weapons: dict = {}
        seq, ends, eco_us, eco_them = [], [], [], []      # manche par manche (pour régler les chances de victoire)
        tl, rem_us, rem_them = [], [], []                 # chronologie de chaque manche, crédits restants après achat
        deaths = []                                       # mes morts : [manche, dixièmes de s, côté, x, y, x tueur, y tueur, 1re mort, arme]
        for i, r in enumerate(rounds):
            rid = r.get("id", i)
            win = str(r.get("winning_team") or "") == my_team
            seq.append("V" if win else "D")
            ends.append({"elim": "E", "spike": "S", "defuse": "D", "time": "T"}.get(_round_kind(r.get("result")), "?"))
            us = them = 0
            for s_ in r.get("stats") or []:
                v_ = int(((s_.get("economy") or {}).get("loadout_value")) or 0)
                if team_of.get((s_.get("player") or {}).get("puuid")) == my_team:
                    us += v_
                else:
                    them += v_
            eco_us.append(round(us / 100))                    # équipement total de l'équipe, en centaines de crédits
            eco_them.append(round(them / 100))
            ru = rt = 0
            for s_ in r.get("stats") or []:
                v_ = int(((s_.get("economy") or {}).get("remaining")) or 0)
                if team_of.get((s_.get("player") or {}).get("puuid")) == my_team:
                    ru += v_
                else:
                    rt += v_
            rem_us.append(round(ru / 100))
            rem_them.append(round(rt / 100))
            tl.append(_round_timeline(r, by_round.get(rid, []), team_of, my_team))
            ks = sorted(by_round.get(rid, []), key=lambda k: k.get("time_in_round_in_ms") or 0)
            pu = lambda x: (x or {}).get("puuid")
            real = [k for k in ks if is_real_kill(k, team_of)]
            if real and pu(real[0].get("killer")) == puuid:
                fb += 1
            if ks and pu(ks[0].get("victim")) == puuid:
                fd += 1
            mine = [k for k in real if pu(k.get("killer")) == puuid]
            for k in mine:
                w = (k.get("weapon") or {}).get("name") or "Capacité"
                weapons[w] = weapons.get(w, 0) + 1
            n = len(mine)
            if n >= 5:
                multis["ACE"] += 1
            elif n == 4:
                multis["4K"] += 1
            elif n == 3:
                multis["3K"] += 1
            # KAST : kill, assist, survie ou mort échangée (vengé en moins de 5 s)
            assist = any(any(pu(a) == puuid for a in k.get("assistants") or []) for k in ks)
            death = next((k for k in ks if pu(k.get("victim")) == puuid), None)
            traded = False
            if death:
                killer, t0 = pu(death.get("killer")), death.get("time_in_round_in_ms") or 0
                traded = bool(killer and killer != puuid) and any(
                    pu(k.get("victim")) == killer and team_of.get(pu(k.get("killer"))) == my_team
                    and 0 <= (k.get("time_in_round_in_ms") or 0) - t0 <= 5000 for k in real)
            if n or assist or not death or traded:
                kast += 1
            for k in ks:                                # une mort par ligne (deux si tu es réanimé puis retué)
                if pu(k.get("victim")) != puuid:
                    continue
                at, src = kill_positions(k)
                if at:
                    deaths.append([i + 1, int(k.get("time_in_round_in_ms") or 0) // 100,
                                   _side(my_team, i, half) if half else "", at[0], at[1],
                                   src[0] if src else None, src[1] if src else None, int(k is ks[0]),
                                   (k.get("weapon") or {}).get("name") or ("Spike" if pu(k.get("killer")) == puuid else "Capacité")])
            # Clutch : dernier vivant de ton équipe, manche gagnée
            alive = {p for p, t in team_of.items() if t == my_team}
            enemies = {p for p, t in team_of.items() if t != my_team}
            vs = None
            for k in ks:
                v = pu(k.get("victim"))
                alive.discard(v)
                enemies.discard(v)
                if vs is None and alive == {puuid} and enemies:
                    vs = len(enemies)
            if vs:
                clutch_try[str(vs)] = clutch_try.get(str(vs), 0) + 1
            if win and vs:
                clutch[str(vs)] = clutch.get(str(vs), 0) + 1
            if pu((r.get("plant") or {}).get("player")) == puuid:
                plants += 1
            if pu((r.get("defuse") or {}).get("player")) == puuid:
                defuses += 1
            if half:
                sd = _side(my_team, i, half)
                sides[sd][1] += 1
                sides[sd][0] += int(win)
                if i in (0, half):
                    pistol[1] += 1
                    pistol[0] += int(win)
                    continue                                # les manches pistolet ne comptent pas dans l'économie
            val = next((int(((s_.get("economy") or {}).get("loadout_value")) or 0) for s_ in r.get("stats") or []
                        if pu(s_.get("player")) == puuid), None)
            if val is not None and not (half and i in (0, half)):
                typ = "eco" if val < 1500 else "force" if val < 3900 else "full"
                eco[typ][0] += int(win)
                eco[typ][1] += 1
                eco[typ][2] += n
        party = me.get("party_id")
        mates = sorted((p.get("name") or "") for p in players
                       if p.get("puuid") != puuid and party and p.get("party_id") == party and p.get("name"))
        return {"v": DETAIL_VERSION, "rounds": len(rounds), "fb": fb, "fd": fd, "kast": kast, "clutch": clutch,
                "clutch_try": clutch_try, "multis": multis,
                "sides": sides if half else None, "pistol": pistol if half else None, "eco": eco,
                "weapons": weapons, "plants": plants, "defuses": defuses, "mates": mates,
                "seq": "".join(seq), "ends": "".join(ends), "start": _side(my_team, 0, half) if half else None,
                "eco_us": eco_us, "eco_them": eco_them, "tl": tl, "rem_us": rem_us, "rem_them": rem_them,
                "deaths": deaths}
    except Exception:
        return None


def _round_timeline(r: dict, ks: list, team_of: dict, my_team: str) -> str:
    """Chronologie compacte d'une manche, de ton point de vue, en dixièmes de seconde :
    k = un adversaire meurt, d = un allié meurt, p = spike posée, f = spike désamorcée.
    Exemple : « k123d200p350 ». Toutes les morts comptent (chute, spike), car elles changent le nombre de vivants."""
    ev = []
    for k in ks:
        t = k.get("time_in_round_in_ms")
        vic = (k.get("victim") or {}).get("puuid")
        if t is None or vic not in team_of:
            continue
        ev.append((int(t), "d" if team_of[vic] == my_team else "k"))
    for key, code in (("plant", "p"), ("defuse", "f")):
        t = (r.get(key) or {}).get("round_time_in_ms")
        if t is not None:
            ev.append((int(t), code))
    ev.sort()
    return "".join(f"{c}{t // 100}" for t, c in ev)


def merge_rows(*sources) -> list[dict]:
    """Fusionne des listes de lignes (même match = une seule ligne, la plus complète gagne), triées par date."""
    out: dict = {}
    for rows in sources:
        for r in rows or []:
            if not r or not r.get("id") or is_custom(r):
                continue
            old = out.get(r["id"])
            if (old is None or (not old.get("season_id") and r.get("season_id")) or (old.get("dmg") is None and r.get("dmg") is not None)
                    or (not old.get("detail") and r.get("detail")) or (old.get("dmg_rcv") is None and r.get("dmg_rcv") is not None)
                    or ((r.get("detail") or {}).get("v", 2) > (old.get("detail") or {}).get("v", 2))):
                out[r["id"]] = {**(old or {}), **{k: v for k, v in r.items() if v not in (None, "")}} if old else dict(r)
    return sorted(out.values(), key=lambda r: r.get("at") or "")


# ── Historique local (valorant_history.json) ────────────────────────────────

_hist_lock = threading.Lock()
HISTORY_VERSION = 7              # 2 : détail complet par match ; 3 : morts à la spike / chute plus comptées en kills
                                 # 4 : suite des manches (gagnée / perdue, fin, économie des deux équipes)
                                 # 5 : clutchs tentés (pas seulement gagnés)
                                 # 6 : chronologie de chaque manche (morts, spike) et crédits restants des deux équipes
                                 # 7 : position de chacune de tes morts, et du tueur (écran Deathmap, touche D)
DETAIL_VERSION = 7
_history: dict = {"puuid": None, "rows": {}, "backfill_at": 0.0, "v": HISTORY_VERSION, "elo": {}, "elo_at": 0.0}
_hist_file: tuple | None = None   # (HISTORY_PATH, puuid, fichier du compte), voir _hist_target
_hist_loaded = False
_stored_rows: list = []
_stored_loaded = False          # l'historique HenrikDev a-t-il été lu depuis le lancement ?
_backfill_running = False


def _hist_path(puuid: str) -> Path:
    """Un fichier par compte. valorant_history.json reste au compte qui l'occupe déjà ;
    un autre compte va dans valorant_history.<début du puuid>.json, sans rien écraser."""
    try:
        owner = json.loads(HISTORY_PATH.read_text(encoding="utf-8")).get("puuid")
    except Exception:
        owner = None
    if not owner or owner == puuid:
        return HISTORY_PATH
    return HISTORY_PATH.with_name(f"valorant_history.{str(puuid)[:8]}.json")


def _hist_target(puuid: str) -> Path:
    """Fichier du compte, choisi une fois puis gardé (recalculé si le compte change)."""
    global _hist_file
    if not (_hist_file and _hist_file[0] == HISTORY_PATH and _hist_file[1] == puuid):
        _hist_file = (HISTORY_PATH, puuid, _hist_path(puuid))
    return _hist_file[2]


def _hist_load(puuid: str) -> None:
    global _hist_loaded
    if _hist_loaded and _history.get("puuid") == puuid:
        return
    try:
        data = json.loads(_hist_target(puuid).read_text(encoding="utf-8"))
        if data.get("puuid") == puuid and isinstance(data.get("rows"), dict):
            _history.clear()
            _history.update(data)
            for r in _history["rows"].values():           # anciens noms internes gardés tels quels (ex. Plummet → Summit)
                if isinstance(r, dict) and r.get("map"):
                    r["map"] = map_name(r["map"])
            if data.get("v") != HISTORY_VERSION:          # ancien format : on refait le rattrapage pour le détail
                _history.update({"v": HISTORY_VERSION, "backfill_at": 0.0})
        else:
            _history.clear()                              # rien de l'ancien compte (ni sa courbe Elo)
            _history.update({"puuid": puuid, "rows": {}, "backfill_at": 0.0, "v": HISTORY_VERSION})
    except Exception:
        _history.clear()
        _history.update({"puuid": puuid, "rows": {}, "backfill_at": 0.0, "v": HISTORY_VERSION})
    if _history.get("puuid") != puuid or not isinstance(_history.get("elo"), dict):
        _history.update({"elo": {}, "elo_at": 0.0})
    _hist_loaded = True


def _hist_add(rows, puuid: str) -> int:
    """Ajoute des lignes à l'historique local ; renvoie le nombre de matchs nouveaux."""
    with _hist_lock:
        _hist_load(puuid)
        before = len(_history["rows"])
        for r in merge_rows(list(_history["rows"].values()), rows):
            _history["rows"][r["id"]] = r
        return len(_history["rows"]) - before


def elo_of(tier, rr) -> int | None:
    """Elo à la HenrikDev : 100 points par palier à partir de Fer 1 (palier 3), plus les RR."""
    try:
        t, r = int(tier), int(rr)
    except (TypeError, ValueError):
        return None
    return (t - 3) * 100 + r if t >= 3 else None


def parse_comp_updates(payload) -> list[dict]:
    """pd /mmr/v1/players/<puuid>/competitiveupdates → [{id, at, elo, earned}] (matchs classés, hors placement)."""
    out = []
    for x in (payload or {}).get("Matches") or []:
        if not isinstance(x, dict) or not x.get("MatchID"):
            continue
        elo = elo_of(x.get("TierAfterUpdate"), x.get("RankedRatingAfterUpdate"))
        if elo is None:
            continue
        at = _iso_ms(x.get("MatchStartTime"))
        out.append({"id": x["MatchID"], "at": at, "elo": elo, "earned": x.get("RankedRatingEarned")})
    return out


def parse_mmr_history(payload) -> list[dict]:
    """HenrikDev /v1/by-puuid/mmr-history → même forme que parse_comp_updates."""
    out = []
    for x in (payload or {}).get("data") or []:
        if not isinstance(x, dict) or not x.get("match_id"):
            continue
        elo = x.get("elo")
        if not isinstance(elo, (int, float)):
            elo = elo_of(x.get("currenttier"), x.get("ranking_in_tier"))
        if elo is None:
            continue
        at = None
        if isinstance(x.get("date_raw"), (int, float)):
            at = _iso_ms(x["date_raw"] * 1000)
        out.append({"id": x["match_id"], "at": at, "elo": int(elo), "earned": x.get("mmr_change_to_last_game")})
    return out


def _elo_add(entries, puuid: str) -> int:
    """Ajoute des points de la courbe Elo à l'historique local ; renvoie le nombre de nouveaux."""
    n = 0
    with _hist_lock:
        _hist_load(puuid)
        elo = _history["elo"]
        for e in entries or []:
            if not e or not e.get("id") or e.get("elo") is None:
                continue
            old = elo.get(e["id"])
            if old is None:
                n += 1
            elo[e["id"]] = {"at": e.get("at") or (old or {}).get("at"), "elo": int(e["elo"]),
                            "earned": e.get("earned") if e.get("earned") is not None else (old or {}).get("earned")}
    return n


def _elo_rows() -> list[dict]:
    with _hist_lock:
        return sorted(({"id": k, **v} for k, v in (_history.get("elo") or {}).items() if v.get("at")),
                      key=lambda e: e["at"])


def _elo_backfill(puuid: str) -> None:
    """Courbe Elo : remonte l'historique de RR chez Riot (20 matchs par requête, 10 pages au plus). Ne lève jamais."""
    try:
        total = 0
        for page in range(10):
            if not _riot_ready():
                break
            try:
                res = _pd_get(f"/mmr/v1/players/{puuid}/competitiveupdates"
                              f"?startIndex={page * 20}&endIndex={page * 20 + 20}&queue=competitive")
            except Exception:
                break
            got = parse_comp_updates(res)
            total += _elo_add(got, puuid)
            if len((res or {}).get("Matches") or []) < 20:
                break
            if _stop.wait(1.5):
                return
        with _hist_lock:
            _history["elo_at"] = time.time()
        _hist_save()
        _recompute_stats()
        print(f"[VALORANT] Courbe Elo : {total} points ajoutés, {len(_elo_rows())} en tout")
    except Exception as e:
        print(f"[VALORANT] Courbe Elo impossible : {e}")
    finally:
        _elo_job["running"] = False


_elo_job = {"running": False}


def _hist_save() -> None:
    with _hist_lock:
        if not _history.get("puuid"):
            return
        try:
            _atomic_write_json(_hist_target(_history["puuid"]), _history)
        except Exception as e:
            print(f"[VALORANT] Historique local non enregistré : {e}")
    write_deathmap_report()                     # coaching/_deathmap.md suit l'historique (hors verrou, ne lève jamais)


def _hist_rows() -> list[dict]:
    with _hist_lock:
        return list(_history["rows"].values())


def _recompute_stats(newest=None) -> None:
    rows = merge_rows(_stored_rows, _hist_rows())
    try:
        _load_agents()
    except Exception:
        pass
    stats = build_stats(rows, _current_act(), _roles, _elo_rows())
    with _lock:
        prev = _state.get("stats") or {}
        stats.update({"updated": time.time(), "newest": newest if newest is not None else prev.get("newest"),
                      "sources": {"total": len(rows), "henrik_stored": len(_stored_rows), "local": len(_hist_rows())}})
        _state["stats"] = stats


def _backfill(affinity: str, platform: str, puuid: str) -> None:
    """Rattrapage : remonte la liste de matchs v4 page par page (compétition d'abord, puis tous modes)."""
    global _backfill_running
    try:
        total_new = 0
        for mode, max_pages in (("competitive", 30), (None, 15)):
            page, retries = 0, 0
            while page < max_pages:
                params = {"size": 10, "start": page * 10}
                if mode:
                    params["mode"] = mode
                try:
                    res = _henrik_get(f"/valorant/v4/by-puuid/matches/{affinity}/{platform}/{puuid}", params)
                except _HenrikError as e:
                    if getattr(e, "retry_after", None) and retries < 3:
                        retries += 1
                        time.sleep(min(90, float(e.retry_after)))
                        continue                # même page
                    print(f"[VALORANT] Rattrapage interrompu : {e}")
                    break
                retries = 0
                page += 1
                data = (res or {}).get("data") or []
                rows = [r for r in (row_from_v4(m, puuid) for m in data) if r]
                new = _hist_add(rows, puuid)
                total_new += new
                if len(data) < 10:
                    break                       # plus rien plus loin
                time.sleep(2.5)                 # ménage la limite de HenrikDev (30 requêtes / min)
        with _hist_lock:
            _history["backfill_at"] = time.time()
        _hist_save()
        _recompute_stats()
        print(f"[VALORANT] Rattrapage terminé : {total_new} matchs ajoutés, {len(_hist_rows())} dans l'historique local")
    except Exception as e:
        print(f"[VALORANT] Rattrapage impossible : {e}")
    finally:
        _backfill_running = False


def _local_slot(iso: str) -> str | None:
    try:
        dt = _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError):
        return None
    h = dt.hour
    return "matin" if 6 <= h < 12 else "après-midi" if 12 <= h < 18 else "soir" if 18 <= h < 24 else "nuit"


SIG_GAP = 10                     # écart (en points de %) à partir duquel une différence est affichée comme un fait
SIG_MIN = 40                     # … avec au moins autant de matchs de chaque côté
FORM_N = 20                      # forme récente : les N derniers matchs
TREND_N = 20                     # tendance du tir (cases K/D, ACS, headshots) : les 20 derniers matchs…
TREND_POINTS = 60                # … contre ceux d'avant dans les 60 derniers (40 au plus) ; la courbe montre ces 60 matchs
TREND_WIN = 10                   # … en moyenne glissante sur 10 matchs
TEAM_ECO = (75, 195)             # équipement total de l'équipe, en centaines de crédits : éco < 7 500 ≤ force < 19 500 ≤ full


def _wr(w: int, l: int):
    """% de victoires sur les matchs décidés (les nuls et les modes sans vainqueur ne comptent pas)."""
    return round(100 * w / (w + l)) if w + l else None


def _prudent(w: int, l: int) -> int:
    """Score prudent : le % de victoires tiré vers 50 % quand il y a peu de matchs ((V + 5) / (matchs + 10))."""
    return round(100 * (w + 5) / (w + l + 10))


def _margin(w: int, l: int):
    """Marge d'erreur à 95 %, en points de % (± …)."""
    n = w + l
    if not n:
        return None
    p = min(0.9, max(0.1, w / n))
    return round(196 * (p * (1 - p) / n) ** 0.5)


def _gap(a: list, b: list) -> dict:
    """Écart de % de victoires entre deux groupes [V, D] ; sig = assez grand et assez de matchs pour être un fait."""
    wa, wb = _wr(*a), _wr(*b)
    if wa is None or wb is None:
        return {"diff": None, "sig": False}
    diff = wa - wb
    return {"diff": diff, "sig": abs(diff) >= SIG_GAP and sum(a) >= SIG_MIN and sum(b) >= SIG_MIN}


def _res(r) -> str:
    return "win" if r["rw"] > r["rl"] else "loss" if r["rw"] < r["rl"] else "draw"


# Tendance du tir : K/D, ACS et headshots, match par match. La courbe montre les TREND_POINTS derniers matchs
# en moyenne glissante sur TREND_WIN matchs ; la comparaison oppose les TREND_N derniers aux matchs d'avant
# sur la courbe (de 20 à 40). L'écart n'est « net » que s'il dépasse la marge d'erreur à 95 % (1,96 fois
# l'écart type de la différence des moyennes par match), comme les % de victoires de l'écran.
_TREND = {
    "kd": (lambda rs: sum(r["k"] for r in rs) / max(1, sum(r["d"] for r in rs)),
           lambda r: r["k"] / max(1, r["d"]), 2),
    "acs": (lambda rs: sum(r["score"] for r in rs) / max(1, sum(r["rw"] + r["rl"] for r in rs)),
            lambda r: r["score"] / max(1, r["rw"] + r["rl"]), 0),
    "hs": (lambda rs: (100 * sum(r["head"] for r in rs) / s) if (s := sum(r["head"] + r["body"] + r["leg"] for r in rs)) else None,
           lambda r: (100 * r["head"] / s) if (s := r["head"] + r["body"] + r["leg"]) else None, 0),
}


def _arrondi(v, nd):
    return None if v is None else (round(v) if nd == 0 else round(v, nd))


def _ecart_net(a: list, b: list, diff: float):
    """(net, marge) : la différence dépasse-t-elle la marge d'erreur à 95 %, et cette marge (a, b : valeurs par match)."""
    if len(a) < 10 or len(b) < 10:
        return False, None
    var = lambda xs: sum((x - sum(xs) / len(xs)) ** 2 for x in xs) / (len(xs) - 1)
    marge = 1.96 * (var(a) / len(a) + var(b) / len(b)) ** 0.5
    return (abs(diff) > marge if marge > 0 else abs(diff) > 0), marge


def trend_stats(rows: list[dict]) -> dict:
    """{"kd" | "acs" | "hs": {"serie", "recent", "before", "diff", "net", "marge"}, "matchs": [...]} pour les cases
    de l'écran Stats et leur fenêtre de détail (clic sur la case).
    serie : moyenne glissante (TREND_WIN matchs) des TREND_POINTS derniers matchs, du plus ancien au plus récent ;
    recent : les TREND_N derniers matchs ; before : ceux d'avant sur la courbe (before_n, de 20 à 40) ;
    recent / before / diff / net / marge seulement avec au moins 2 × TREND_N matchs ;
    matchs : ces TREND_POINTS matchs un par un (date, agent, map, résultat, k, d, kd, acs, hs)."""
    n = len(rows)
    nb = min(max(0, n - TREND_N), TREND_POINTS - TREND_N)
    out: dict = {"n": TREND_N, "before_n": nb if n >= 2 * TREND_N else 0, "win": TREND_WIN}
    res = {"win": "V", "loss": "D", "draw": "N"}
    out["matchs"] = [{"at": r.get("at"), "agent": r.get("agent") or "", "map": r.get("map") or "", "res": res[_res(r)],
                      "k": r["k"], "d": r["d"], **{k: _arrondi(one(r), max(1, nd)) for k, (_, one, nd) in _TREND.items()}}
                     for r in rows[-TREND_POINTS:]] if n >= 5 else []
    for key, (agg, one, nd) in _TREND.items():
        serie = []
        for i in range(max(TREND_WIN - 1, n - TREND_POINTS), n):
            v = agg(rows[i - TREND_WIN + 1:i + 1])
            if v is not None:
                serie.append(_arrondi(v, max(1, nd)))
        t = {"serie": serie if len(serie) >= 5 else [], "recent": None, "before": None, "diff": None, "net": False, "marge": None}
        if n >= 2 * TREND_N:
            ra, rb = rows[-TREND_N:], rows[-TREND_N - nb:-TREND_N]
            a, b = agg(ra), agg(rb)
            if a is not None and b is not None:
                pa = [x for x in map(one, ra) if x is not None]
                pb = [x for x in map(one, rb) if x is not None]
                net, marge = _ecart_net(pa, pb, sum(pa) / max(1, len(pa)) - sum(pb) / max(1, len(pb)))
                t.update(recent=_arrondi(a, nd), before=_arrondi(b, nd), diff=_arrondi(a - b, nd), net=net,
                         marge=_arrondi(marge, nd))
        out[key] = t
    return out


def _wl(rs) -> list:
    return [sum(1 for r in rs if _res(r) == "win"), sum(1 for r in rs if _res(r) == "loss")]


def aggregate_stats(rows: list[dict], min_games: int | None = None, roles: dict | None = None,
                    elo: list[dict] | None = None) -> dict:
    """Lignes de parse_stored → mains, meilleurs agents, meilleures / pires maps, records, habitudes.

    Seuls les matchs à manches comptent (pas de deathmatch, d'escarmouche 2v2, de Gauntlet…) : leurs
    scores ne veulent pas dire la même chose (un deathmatch n'a qu'une manche, donc chaque 5 kills = un Ace).
    """
    others = sum(1 for r in rows if not is_standard(r))
    rows = [r for r in rows if is_standard(r)]
    n = len(rows)
    if not n:
        return {"games": 0, "other_games": others}
    if min_games is None:
        min_games = 3 if n < 60 else 5

    def summary(rs):
        g = len(rs)
        w, l = _wl(rs)
        k, d, a = (sum(r[x] for r in rs) for x in ("k", "d", "a"))
        rounds = sum(r["rw"] + r["rl"] for r in rs) or 1
        shots = sum(r["head"] + r["body"] + r["leg"] for r in rs)
        dmg = [r for r in rs if r["dmg"] is not None]
        return {"games": g, "wins": w, "losses": l,
                "winrate": _wr(w, l), "score": _prudent(w, l), "margin": _margin(w, l),
                "kd": round(k / max(1, d), 2), "kda": round((k + a) / max(1, d), 2),
                "acs": round(sum(r["score"] for r in rs) / rounds),
                "adr": round(sum(r["dmg"] for r in dmg) / (sum(r["rw"] + r["rl"] for r in dmg) or 1)) if dmg else None,
                "hs": round(100 * sum(r["head"] for r in rs) / shots) if shots else None,
                "rounds_diff": sum(r["rw"] - r["rl"] for r in rs)}

    def group(key):
        out: dict = {}
        for r in rows:
            if r[key]:
                out.setdefault(r[key], []).append(r)
        return [{"name": name, **summary(rs), "share": round(100 * len(rs) / n)} for name, rs in out.items()]

    agents, maps = group("agent"), group("map")
    qual = lambda lst: [x for x in lst if x["games"] >= min_games]
    by_score = lambda x: (x["score"], x["kd"], x["games"])          # classement prudent (petits échantillons)
    agents.sort(key=lambda x: (-x["games"], -x["score"]))
    maps.sort(key=lambda x: (-x["games"], -x["score"]))
    best_maps = sorted(qual(maps), key=by_score, reverse=True)[:3]
    worst_maps = sorted(qual(maps), key=by_score)[:3]
    if len(qual(maps)) < 6:                          # pas assez de maps : pas de doublon entre meilleures et pires
        worst_maps = [m for m in worst_maps if m not in best_maps]

    best_k = max(rows, key=lambda r: (r["k"], r["score"]))
    best_acs = max(rows, key=lambda r: r["score"] / max(1, r["rw"] + r["rl"]))
    streak = {"win": 0, "loss": 0}
    cur, run = None, 0
    for r in rows:
        x = _res(r)
        run = run + 1 if x == cur else 1
        cur = x
        if x in streak:
            streak[x] = max(streak[x], run)
    slots: dict = {}
    for r in rows:
        sl = _local_slot(r["at"])
        if sl:
            slots.setdefault(sl, []).append(r)
    order = ["matin", "après-midi", "soir", "nuit"]
    hours = []
    for sl in order:
        if sl not in slots:
            continue
        rest = [r for s, rs in slots.items() if s != sl for r in rs]
        hours.append({"slot": sl, **{k: v for k, v in summary(slots[sl]).items() if k in ("games", "winrate", "margin", "kd")},
                      **_gap(_wl(slots[sl]), _wl(rest))})
    ranked = [r for r in rows if r["mode"] == "competitive" and r.get("tier")]
    tot = summary(rows)
    # Forme du moment : les derniers matchs comparés à ta moyenne
    form = None
    if n >= 2 * FORM_N:
        f = summary(rows[-FORM_N:])
        form = {"games": FORM_N, "wins": f["wins"], "losses": f["losses"], "winrate": f["winrate"], "kd": f["kd"],
                "acs": f["acs"], "margin": f["margin"],
                "diff_wr": None if f["winrate"] is None or tot["winrate"] is None else f["winrate"] - tot["winrate"],
                "diff_kd": round(f["kd"] - tot["kd"], 2), "diff_acs": f["acs"] - tot["acs"]}
    # Courbe Elo (RR) sur la même période que les matchs de la vue
    pts = [e for e in (elo or []) if e.get("at") and e["at"] >= (rows[0]["at"] or "")][-80:]
    return {
        **tot, "min_games": min_games, "other_games": others,
        "first": rows[0]["at"], "last": rows[-1]["at"],
        "mains": agents[:3],
        "best_agents": sorted(qual(agents), key=by_score, reverse=True)[:3],
        "best_maps": best_maps, "worst_maps": worst_maps,
        "agents_count": len(agents), "maps_count": len(maps),
        "records": {
            "kills": {"value": best_k["k"], "agent": best_k["agent"], "map": best_k["map"], "at": best_k["at"]},
            "acs": {"value": round(best_acs["score"] / max(1, best_acs["rw"] + best_acs["rl"])),
                    "agent": best_acs["agent"], "map": best_acs["map"], "at": best_acs["at"]},
            "win_streak": streak["win"], "loss_streak": streak["loss"],
        },
        "hours": hours,
        "form": form,
        "trend": trend_stats(rows),
        "rank_history": [r["tier"] for r in ranked][-60:],
        "elo_history": [e["elo"] for e in pts] if len(pts) >= 2 else [],
        "elo_first": pts[0]["at"] if len(pts) >= 2 else None,
        **extra_stats(rows, min_games, roles or {}),
    }


STATS_VERSION = 6                # 5 : tendance du tir (trend) ; 6 : ses matchs un par un (fenêtre de détail)


def team_buy(v) -> str:
    """Type d'achat d'une équipe d'après son équipement total (en centaines de crédits)."""
    return "eco" if v < TEAM_ECO[0] else "force" if v < TEAM_ECO[1] else "full"


def extra_stats(rows: list[dict], min_games: int, roles: dict) -> dict:
    """Combos agent × map, rôles, type de partie, dégâts, et tout ce qui vient du détail des matchs."""
    def wr(rs):
        return _wr(*_wl(rs)) if rs else None

    def kd(rs):
        return round(sum(r["k"] for r in rs) / max(1, sum(r["d"] for r in rs)), 2) if rs else None

    out: dict = {}
    # Combos agent × map (classement prudent)
    combos: dict = {}
    for r in rows:
        if r["agent"] and r["map"]:
            combos.setdefault((r["agent"], r["map"]), []).append(r)
    cmin = max(2, min_games - 1)
    cl = []
    for (a, m), rs in combos.items():
        if len(rs) >= cmin:
            w, l = _wl(rs)
            cl.append({"agent": a, "map": m, "games": len(rs), "winrate": _wr(w, l), "score": _prudent(w, l),
                       "margin": _margin(w, l), "kd": kd(rs)})
    best = sorted(cl, key=lambda x: (x["score"], x["kd"], x["games"]), reverse=True)[:5]
    worst = [x for x in sorted(cl, key=lambda x: (x["score"], x["kd"], -x["games"]))[:3] if x not in best]
    out["combos"] = {"best": best, "worst": worst, "min_games": cmin}
    # Rôles
    rl: dict = {}
    for r in rows:
        role = roles.get(r["agent"]) or ""
        if role:
            rl.setdefault(role, []).append(r)
    out["roles"] = sorted([{"role": k, "games": len(v), "winrate": wr(v), "margin": _margin(*_wl(v)), "kd": kd(v),
                            "share": round(100 * len(v) / len(rows))} for k, v in rl.items()], key=lambda x: -x["games"])
    # Type de partie
    ot = [r for r in rows if r["rw"] + r["rl"] > 24]
    close = [r for r in rows if abs(r["rw"] - r["rl"]) <= 2 and max(r["rw"], r["rl"]) >= 13]
    stomp = [r for r in rows if abs(r["rw"] - r["rl"]) >= 7]
    otw, otl = _wl(ot)
    out["game_types"] = {
        "close": {"games": len(close), "winrate": wr(close), "margin": _margin(*_wl(close))},
        "stomp_won": sum(1 for r in stomp if _res(r) == "win"), "stomp_lost": sum(1 for r in stomp if _res(r) == "loss"),
        "overtime": {"games": len(ot), "wins": otw, "losses": otl, "winrate": _wr(otw, otl), "margin": _margin(otw, otl)},
        "flawless_13_0": sum(1 for r in rows if r["rw"] == 13 and r["rl"] == 0),
        "avg_rounds": round(sum(r["rw"] + r["rl"] for r in rows) / len(rows), 1),
    }
    # Dégâts
    dd = [r for r in rows if r.get("dmg") is not None and r.get("dmg_rcv") is not None]
    rounds = sum(r["rw"] + r["rl"] for r in dd) or 1
    out["damage"] = {"ddelta": round((sum(r["dmg"] for r in dd) - sum(r["dmg_rcv"] for r in dd)) / rounds) if dd else None,
                     "dealt": round(sum(r["dmg"] for r in dd) / rounds) if dd else None,
                     "received": round(sum(r["dmg_rcv"] for r in dd) / rounds) if dd else None, "games": len(dd)}
    # Détail (matchs vus en entier)
    det = [r for r in rows if isinstance(r.get("detail"), dict)]
    out["detail_games"] = len(det)
    if not det:
        return out
    D = [r["detail"] for r in det]
    rnd = sum(d.get("rounds") or 0 for d in D) or 1
    clutch: dict = {}
    multis = {"3K": 0, "4K": 0, "ACE": 0}
    weapons: dict = {}
    sides = {"atk": [0, 0], "def": [0, 0]}
    pistol = [0, 0]
    eco = {"eco": [0, 0, 0], "force": [0, 0, 0], "full": [0, 0, 0]}
    tries: dict = {}                                   # clutchs gagnés / tentés (matchs au format 5 seulement)
    for d in D:
        for k, v in (d.get("clutch") or {}).items():
            clutch[k] = clutch.get(k, 0) + v
        if isinstance(d.get("clutch_try"), dict):
            for k, v in d["clutch_try"].items():
                t = tries.setdefault(k, [0, 0])
                t[1] += v
                t[0] += (d.get("clutch") or {}).get(k, 0)
        for k in multis:
            multis[k] += (d.get("multis") or {}).get(k, 0)
        for k, v in (d.get("weapons") or {}).items():
            weapons[k] = weapons.get(k, 0) + v
        for sd in ("atk", "def"):
            x = (d.get("sides") or {}).get(sd)
            if x:
                sides[sd][0] += x[0]
                sides[sd][1] += x[1]
        if d.get("pistol"):
            pistol[0] += d["pistol"][0]
            pistol[1] += d["pistol"][1]
        for t in eco:
            x = (d.get("eco") or {}).get(t)
            if x:
                for j in range(3):
                    eco[t][j] += x[j]
    fb, fd = sum(d.get("fb", 0) for d in D), sum(d.get("fd", 0) for d in D)
    total_k = sum(weapons.values()) or 1
    pct = lambda a, b: round(100 * a / b) if b else None
    pct1 = lambda a, b: round(100 * a / b, 1) if b else None
    try_games = sum(1 for d in D if isinstance(d.get("clutch_try"), dict))
    out["duels"] = {"fb": fb, "fd": fd, "fb_per_game": round(fb / len(D), 1), "fd_per_game": round(fd / len(D), 1),
                    "fb_pct": pct1(fb, rnd), "fd_pct": pct1(fd, rnd), "rounds": rnd,
                    "fb_ratio": round(fb / max(1, fd), 2), "clutch": clutch, "clutches": sum(clutch.values()),
                    "clutch_try": {k: {"won": v[0], "tried": v[1], "rate": pct(v[0], v[1])} for k, v in sorted(tries.items())}
                    if try_games else None,
                    "clutch_try_games": try_games, "multis": multis}
    # Duels par agent, en % des manches (un match peut faire 15 ou 26 manches)
    by_ag: dict = {}
    for r in det:
        if r["agent"]:
            by_ag.setdefault(r["agent"], []).append(r)
    ags = []
    for a, rs in by_ag.items():
        if len(rs) < min_games:
            continue
        ar = sum(r["detail"].get("rounds") or 0 for r in rs)
        afb, afd = sum(r["detail"].get("fb", 0) for r in rs), sum(r["detail"].get("fd", 0) for r in rs)
        ags.append({"name": a, "games": len(rs), "rounds": ar, "fb_pct": pct1(afb, ar), "fd_pct": pct1(afd, ar),
                    "winrate": wr(rs)})
    out["duels_agents"] = sorted(ags, key=lambda x: -x["games"])[:4]
    out["kast"] = pct(sum(d.get("kast", 0) for d in D), rnd)
    out["sides"] = {"atk": pct(*sides["atk"]), "def": pct(*sides["def"]), "atk_rounds": sides["atk"][1],
                    "def_rounds": sides["def"][1], "pistol": pct(*pistol), "pistol_rounds": pistol[1]}
    out["weapons"] = [{"name": k, "kills": v, "share": round(100 * v / total_k)}
                      for k, v in sorted(weapons.items(), key=lambda x: -x[1])[:5]]
    out["economy"] = {t: {"rounds": eco[t][1], "winrate": pct(eco[t][0], eco[t][1]),
                          "kpr": round(eco[t][2] / eco[t][1], 2) if eco[t][1] else None} for t in eco}
    # Économie par équipe (format 4 : équipement des deux équipes à chaque manche), et la manche après le pistolet
    te = {"eco": [0, 0], "force": [0, 0], "full": [0, 0]}
    vs_ = {"full_full": [0, 0], "force_full": [0, 0], "anti_eco": [0, 0]}
    after = {"won": [0, 0], "lost": [0, 0]}
    te_games = 0
    for d in D:
        seq, us, them = d.get("seq") or "", d.get("eco_us") or [], d.get("eco_them") or []
        if not d.get("start") or not seq or len(us) != len(seq) or len(them) != len(seq):
            continue                                    # mode sans mi-temps, ou détail d'avant le format 4
        te_games += 1
        half = 12
        for i, c in enumerate(seq):
            w = int(c == "V")
            if i in (0, half):
                if i + 1 < len(seq):
                    k = "won" if w else "lost"
                    after[k][1] += 1
                    after[k][0] += int(seq[i + 1] == "V")
                continue
            a, b = team_buy(us[i]), team_buy(them[i])
            te[a][0] += w
            te[a][1] += 1
            key = "full_full" if a == b == "full" else "force_full" if a == "force" and b == "full" else \
                "anti_eco" if b == "eco" and a != "eco" else None
            if key:
                vs_[key][0] += w
                vs_[key][1] += 1
    out["team_economy"] = {
        "games": te_games,
        **{t: {"rounds": v[1], "winrate": pct(*v)} for t, v in te.items()},
        "vs": {k: {"rounds": v[1], "winrate": pct(*v)} for k, v in vs_.items()},
        "after_pistol": {k: {"rounds": v[1], "winrate": pct(*v)} for k, v in after.items()},
    } if te_games else None
    out["spike"] = {"plants": sum(d.get("plants", 0) for d in D), "defuses": sum(d.get("defuses", 0) for d in D),
                    "plants_per_game": round(sum(d.get("plants", 0) for d in D) / len(D), 2)}
    solo = [r for r in det if not r["detail"].get("mates")]
    group = [r for r in det if r["detail"].get("mates")]
    mates: dict = {}
    for r in group:
        for nm in r["detail"]["mates"]:
            mates.setdefault(nm, []).append(r)
    out["party"] = {"solo": {"games": len(solo), "winrate": wr(solo), "margin": _margin(*_wl(solo)), "kd": kd(solo)},
                    "group": {"games": len(group), "winrate": wr(group), "margin": _margin(*_wl(group)), "kd": kd(group)},
                    **_gap(_wl(solo), _wl(group)),
                    "mates": sorted([{"name": k, "games": len(v), "winrate": wr(v), "margin": _margin(*_wl(v))}
                                     for k, v in mates.items()], key=lambda x: -x["games"])[:5]}
    return out


def build_stats(rows: list[dict], act: dict | None = None, roles: dict | None = None,
                elo: list[dict] | None = None) -> dict:
    """Les 4 vues de l'écran Stats : tout l'historique / saison en cours, tous modes / compétition.

    Saison en cours : l'acte en cours d'après valorant-api.com (act = {"id", "start", "label"}),
    sinon la saison du match le plus récent. elo : points de la courbe Elo ({at, elo}), triés par date.
    """
    label = ""
    if act and act.get("id") and any(r.get("season_id") == act["id"] for r in rows):
        cur = [r for r in rows if r.get("season_id") == act["id"]]
        season, label = act["id"], act.get("label") or ""
    elif act and act.get("start"):
        cur = [r for r in rows if (r["at"] or "") >= act["start"]]
        season, label = act.get("id") or "", act.get("label") or ""
    else:
        season = rows[-1]["season"] if rows else ""      # saison du match le plus récent
        cur = [r for r in rows if season and r["season"] == season]
        if cur and cur[-1].get("season") and not label:
            label = cur[-1]["season"]
    if label == season or (season and len(season) > 20 and not label):
        label = ""                                      # pas d'uuid brut à l'écran
    short = next((r["season"] for r in reversed(cur) if r["season"] and len(r["season"]) <= 12), "")
    comp = lambda rs: [r for r in rs if r["mode"] == "competitive"]
    return {"v": STATS_VERSION, "season": short, "season_label": label,
            "all": aggregate_stats(rows, roles=roles, elo=elo),
            "competitive": aggregate_stats(comp(rows), roles=roles, elo=elo),
            "season_all": aggregate_stats(cur, roles=roles, elo=elo),
            "season_competitive": aggregate_stats(comp(cur), roles=roles, elo=elo)}


# ── Écran de sélection d'agent : ton bilan sur la map de la partie qui commence ──

MAP_TIPS = {        # repères généraux, volontairement simples (les maps récentes n'en ont pas)
    "Ascent": "Le mid se dispute beaucoup, et les portes de A et B se ferment avec un bouton.",
    "Bind": "Pas de mid : deux téléporteurs relient le côté A et le côté B.",
    "Haven": "Trois sites (A, B, C) : la défense est étalée, les rotations comptent.",
    "Split": "Des cordes pour monter partout : la hauteur et le contrôle du mid comptent.",
    "Icebox": "Des tyroliennes et beaucoup d'angles en hauteur : vérifie au-dessus de toi.",
    "Breeze": "Grande map ouverte avec de longues lignes de tir : l'Operator y est très fort.",
    "Fracture": "L'attaque peut arriver des deux côtés de la map en même temps.",
    "Pearl": "Pas de mécanique spéciale : un long mid et deux sites classiques.",
    "Lotus": "Trois sites (A, B, C) et des portes tournantes à surveiller.",
    "Sunset": "Trois couloirs classiques, avec un mid qui donne sur les deux sites.",
    "Abyss": "Pas de murs au bord de la map : on peut tomber dans le vide.",
}


def _local_date(iso: str):
    try:
        return _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().date()
    except (ValueError, TypeError):
        return None


def map_report(rows: list[dict], map_name: str, roles: dict | None = None, competitive: bool = False,
               today=None) -> dict | None:
    """Ton bilan sur une map, tes agents dessus, ta forme du moment : pour l'écran de sélection d'agent.

    competitive=True : seulement les matchs classés (repli sur tous les modes s'il y en a moins de 3 sur la map).
    """
    if not map_name:
        return None
    roles = roles or {}

    def res(r):
        return "V" if r["rw"] > r["rl"] else "D" if r["rw"] < r["rl"] else "N"

    def summ(rs):
        g = len(rs)
        w = sum(1 for r in rs if res(r) == "V")
        rounds = sum(r["rw"] + r["rl"] for r in rs) or 1
        return {"games": g, "wins": w, "losses": sum(1 for r in rs if res(r) == "D"),
                "winrate": round(100 * w / g) if g else None,
                "kd": round(sum(r["k"] for r in rs) / max(1, sum(r["d"] for r in rs)), 2) if g else None,
                "acs": round(sum(r["score"] for r in rs) / rounds) if g else None}

    def by_agent(rs):
        out: dict = {}
        for r in rs:
            if r["agent"] and r["agent"] != "Unknown":
                out.setdefault(r["agent"], []).append(r)
        lst = [{"name": a, "role": roles.get(a, ""), **summ(x)} for a, x in out.items()]
        for a in lst:                                   # score prudent : 1 victoire sur 1 ne passe pas devant 6 sur 8
            a["score"] = round((a["wins"] + 2) / (a["games"] + 4), 3)
        lst.sort(key=lambda a: (-a["score"], -a["games"]))
        return lst

    std = [r for r in rows if is_standard(r)] or list(rows)     # sans deathmatch ni escarmouches 2v2
    base = [r for r in std if r["mode"] == "competitive"] if competitive else list(std)
    scope = "Compétition" if competitive else "Tous les modes"
    on = [r for r in base if r["map"] == map_name]
    if competitive and len(on) < 3:
        base, scope = list(std), "Tous les modes"
        on = [r for r in base if r["map"] == map_name]
    out = {"map": map_name, "scope": scope, "tip": MAP_TIPS.get(map_name, ""),
           "overall": summ(base), **summ(on), "rounds_diff": sum(r["rw"] - r["rl"] for r in on)}
    # Place de cette map parmi les tiennes (3 matchs minimum)
    maps: dict = {}
    for r in base:
        if r["map"]:
            maps.setdefault(r["map"], []).append(r)
    ranked = sorted(((m, summ(x)) for m, x in maps.items() if len(x) >= 3), key=lambda t: (-t[1]["winrate"], -t[1]["games"]))
    names = [m for m, _ in ranked]
    out["map_rank"] = names.index(map_name) + 1 if map_name in names else None
    out["maps_ranked"] = len(names)
    out["agents"] = by_agent(on)                         # tes agents sur cette map
    out["agents_all"] = by_agent(base)                   # tes agents partout (pour les rôles manquants)
    role_on: dict = {}
    for r in on:
        if roles.get(r["agent"]):
            role_on.setdefault(roles[r["agent"]], []).append(r)
    out["roles"] = sorted(({"role": k, **summ(v)} for k, v in role_on.items()), key=lambda x: -x["games"])
    out["recent"] = [{"res": res(r), "score": f"{r['rw']}-{r['rl']}", "agent": r["agent"], "at": r["at"]}
                     for r in sorted(on, key=lambda r: r["at"] or "")[-5:]]
    # Côtés sur cette map (matchs vus en entier)
    sides = {"atk": [0, 0], "def": [0, 0]}
    for r in on:
        d = r.get("detail") if isinstance(r.get("detail"), dict) else None
        for sd in ("atk", "def"):
            x = ((d or {}).get("sides") or {}).get(sd)
            if x:
                sides[sd][0] += x[0]
                sides[sd][1] += x[1]
    pct = lambda a, b: round(100 * a / b) if b else None
    out["sides"] = {"atk": pct(*sides["atk"]), "def": pct(*sides["def"]),
                    "atk_rounds": sides["atk"][1], "def_rounds": sides["def"][1]}
    # Ta forme du moment (tous modes confondus, du plus ancien au plus récent)
    seq = sorted(rows, key=lambda r: r["at"] or "")
    last10 = [res(r) for r in seq[-10:]]
    streak, kind = 0, (last10[-1] if last10 else "")
    for x in reversed(last10):
        if x != kind:
            break
        streak += 1
    today = today or _dt.date.today()
    tod = [r for r in seq if _local_date(r["at"]) == today]
    out["form"] = {"last": last10, "streak": streak, "streak_kind": kind,
                   "today": {"games": len(tod), "wins": sum(1 for r in tod if res(r) == "V"),
                             "losses": sum(1 for r in tod if res(r) == "D")}}
    return out


# ── Ta journée (panneau 03 du dashboard) : matchs du jour et RR gagnés ou perdus ──

def day_summary(rs: list[dict]) -> dict:
    """Bilan d'une liste de matchs à manches (lignes de l'historique)."""
    g = len(rs)
    if not g:
        return {"games": 0}
    w, l = _wl(rs)
    k, d, a = (sum(r["k"] for r in rs), sum(r["d"] for r in rs), sum(r["a"] for r in rs))
    rw, rl = sum(r["rw"] for r in rs), sum(r["rl"] for r in rs)
    shots = sum(r["head"] + r["body"] + r["leg"] for r in rs)
    return {"games": g, "wins": w, "losses": l, "draws": g - w - l, "winrate": _wr(w, l),
            "kd": round(k / max(1, d), 2), "kda": round((k + a) / max(1, d), 2),
            "acs": round(sum(r["score"] for r in rs) / (rw + rl or 1)), "kpm": round(k / g, 1),
            "rounds_won": rw, "rounds_lost": rl, "rwr": _pctv(rw, rw + rl),
            "hs": round(100 * sum(r["head"] for r in rs) / shots) if shots else None}


def tier_of_elo(elo: int) -> tuple[int, int]:
    """Elo → (palier, RR). Au-delà d'Immortel 1, les RR ne repartent plus de 0 à chaque palier."""
    t = 3 + int(elo) // 100
    if t >= 24:
        return 24, int(elo) - 2100
    return max(3, t), int(elo) % 100


DAY_START_HOUR = 8               # la journée de jeu va de 8 h du matin à 8 h le lendemain


def game_day(iso):
    """Journée de jeu d'un horodatage (heure locale) : une partie à 2 h du matin compte pour la veille."""
    try:
        t = _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except (ValueError, TypeError):
        return None
    return (t - _dt.timedelta(hours=DAY_START_HOUR)).date()


def today_game_day():
    return (_dt.datetime.now() - _dt.timedelta(hours=DAY_START_HOUR)).date()


def today_report(rows: list[dict], elo: list[dict] | None = None, day=None) -> dict:
    """Ta journée (de 8 h à 8 h, heure locale) : bilan des matchs à manches, tous modes et compétition, et RR du jour.

    Deathmatch, escarmouches et autres modes sans manches sont comptés à part (« others »), comme dans l'écran Stats.
    rr : Elo avant le premier match classé du jour, Elo maintenant, écart, et le gain de chaque match classé.
    """
    day = day or today_game_day()
    tod = [r for r in rows if game_day(r.get("at")) == day]
    std = [r for r in tod if is_standard(r)]
    comp = [r for r in std if r.get("mode") == "competitive"]
    pts = [e for e in elo or [] if e.get("at") and e.get("elo") is not None]
    pts.sort(key=lambda e: e["at"])
    before = [e for e in pts if (game_day(e["at"]) or day) < day]
    now = [e for e in pts if game_day(e["at"]) == day]
    earned: dict = {}
    rr = None
    if now:
        first = now[0]
        start = before[-1]["elo"] if before else first["elo"] - (first.get("earned") or 0)
        prev = start
        for e in now:
            earned[e["id"]] = e["earned"] if e.get("earned") is not None else e["elo"] - prev
            prev = e["elo"]
        st, nw = tier_of_elo(start), tier_of_elo(now[-1]["elo"])
        rr = {"start": start, "now": now[-1]["elo"], "delta": now[-1]["elo"] - start, "games": len(now),
              "list": [earned[e["id"]] for e in now],
              "start_tier": st[0], "start_rr": st[1], "now_tier": nw[0], "now_rr": nw[1]}

    perfs = {r["id"]: row_perf(r) for r in std}

    def matches(rs):
        return [{"id": r["id"], "at": r.get("at"), "res": _res(r), "agent": r.get("agent") or "", "map": r.get("map") or "",
                 "mode": r.get("mode") or "", "score": f"{r['rw']}-{r['rl']}", "rr": earned.get(r["id"]),
                 "perf": perfs.get(r["id"])} for r in rs]

    def note(rs):
        """Note du jour : moyenne des notes de perf des games (comme la liste des games du récap)."""
        ps = [perfs[r["id"]] for r in rs if perfs.get(r["id"]) is not None]
        if not ps:
            return {"perf": None, "grade": None, "perf_games": 0}
        s = round(sum(ps) / len(ps))
        return {"perf": s, "grade": perf_grade(s), "perf_games": len(ps)}

    return {"date": day.isoformat(),
            "all": {**day_summary(std), **note(std), "matches": matches(std), "others": len(tod) - len(std)},
            "competitive": {**day_summary(comp), **note(comp), "matches": matches(comp), "others": len(tod) - len(comp)},
            "rr": rr}


def last_day_report(rows: list[dict], elo: list[dict] | None = None, day=None) -> dict | None:
    """La dernière journée jouée avant `day` (matchs à manches) : même forme que today_report, ou None.

    Sert au panneau « Aujourd'hui » tant qu'aucun match n'a été joué dans la journée.
    """
    day = day or today_game_day()
    past = [g for g in (game_day(r.get("at")) for r in rows if is_standard(r)) if g and g < day]
    return today_report(rows, elo, max(past)) if past else None


KD_TREND_N = 60


def kd_trend(rows: list[dict], n: int = KD_TREND_N) -> dict:
    """K/D match par match (parties à manches), du plus ancien au plus récent, pour la courbe du bas du dashboard.

    rows doit déjà être trié par date (merge_rows le fait). « competitive » : seulement les classées (touche C).
    """
    std = [r for r in rows if is_standard(r) and r.get("at")]

    def pts(rs):
        return [{"at": r["at"], "k": r.get("k") or 0, "d": r.get("d") or 0, "res": _res(r)} for r in rs[-n:]]
    return {"all": pts(std), "competitive": pts([r for r in std if r.get("mode") == "competitive"])}


_today_cache: dict = {}


def _today() -> dict | None:
    """Ta journée, recalculée seulement quand un match ou un RR arrive, ou qu'une nouvelle journée commence (8 h)."""
    day = today_game_day()
    with _hist_lock:
        elo = _history.get("elo") or {}
        key = (day, _history.get("puuid"), len(_history.get("rows") or {}), len(elo),
               sum(int(v.get("elo") or 0) + (v.get("earned") or 0) for v in elo.values()),
               id(_stored_rows), len(_stored_rows))
    if _today_cache.get("key") != key:
        rows, elo_rows = merge_rows(_stored_rows, _hist_rows()), _elo_rows()
        val = today_report(rows, elo_rows, day)
        val["last"] = last_day_report(rows, elo_rows, day) if not val["all"]["games"] else None
        _today_cache.update(key=key, val=val, kd=kd_trend(rows))
    return copy.deepcopy(_today_cache["val"])


# ── Conseils de l'écran de sélection : ce que ton historique dit de CETTE partie ──
# Chaque conseil a une priorité ; on garde les 5 plus utiles. Rien qui répète l'écran
# (place de la map, série, meilleur agent seul) sans dire quoi en faire.

_NON_STANDARD = ("deathmatch", "hurm", "skirmish", "ggteam", "snowball", "abilitydraft")
_ROLE_ORDER = ("Contrôleur", "Initiateur", "Sentinelle", "Duelliste")   # le rôle qui manque le plus en premier
_ROLE_ART = {"Contrôleur": "un contrôleur", "Initiateur": "un initiateur", "Sentinelle": "une sentinelle",
             "Duelliste": "un duelliste"}
_SLOT_FR = {"matin": "Le matin", "après-midi": "L’après-midi", "soir": "Le soir", "nuit": "La nuit"}
SESSION_GAP_S = 2 * 3600          # plus de 2 h entre deux matchs = nouvelle session


def is_standard(r: dict) -> bool:
    """Partie à manches (classée, non classée, premier…) : pas deathmatch, escarmouche 2v2, etc."""
    m = str(r.get("mode") or "")
    return not any(m.startswith(x) for x in _NON_STANDARD)


def _ts(iso) -> float | None:
    try:
        return _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return None


def _won(r) -> str:
    return "V" if r["rw"] > r["rl"] else "D" if r["rw"] < r["rl"] else "N"


def _pctv(a, b):
    return round(100 * a / b) if b else None


def _dec(x) -> str:
    return f"{x:.1f}".replace(".", ",")


def _h(s) -> str:
    return str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _n(n: int, w: str) -> str:
    return f"{n} {w}{'s' if n > 1 else ''}"


def tips_context(rows: list[dict], map_name: str, competitive: bool = False) -> dict:
    """Ce dont les conseils ont besoin, calculé une fois par map (le reste dépend du direct)."""
    std = sorted((r for r in rows if is_standard(r)), key=lambda r: r["at"] or "")
    pool = [r for r in std if r["mode"] == "competitive"] if competitive else std
    if len(pool) < 20:                                   # pas assez de classées : comportements sur tout
        pool = std
    det = [r for r in pool if isinstance(r.get("detail"), dict)]
    # Duels par agent (premier kill / première mort)
    duels: dict = {}
    for r in det:
        d = duels.setdefault(r["agent"], [0, 0, 0])
        d[0] += 1
        d[1] += r["detail"].get("fb", 0)
        d[2] += r["detail"].get("fd", 0)
    # Économie et pistolets (partout, puis sur la map)
    eco = {"eco": [0, 0], "force": [0, 0], "full": [0, 0]}
    pis_all, pis_map = [0, 0], [0, 0]
    for r in det:
        for t in eco:
            x = (r["detail"].get("eco") or {}).get(t)
            if x:
                eco[t][0] += x[0]
                eco[t][1] += x[1]
        p = r["detail"].get("pistol")
        if p:
            pis_all[0] += p[0]
            pis_all[1] += p[1]
            if r["map"] == map_name:
                pis_map[0] += p[0]
                pis_map[1] += p[1]
    # Sessions : rang du match dans la session, défaites de suite juste avant
    seq, prev_t, idx, losses = [], None, 0, 0
    for r in std:
        t = _ts(r["at"])
        if t is None:
            continue
        if prev_t is None or t - prev_t > SESSION_GAP_S:
            idx, losses = 0, 0
        idx += 1
        res = _won(r)
        seq.append({"t": t, "res": res, "idx": idx, "before_losses": losses})
        losses = losses + 1 if res == "D" else 0
        prev_t = t
    # Créneaux, solo ou groupe
    slots: dict = {}
    for r in pool:
        sl = _local_slot(r["at"])
        if sl:
            slots.setdefault(sl, []).append(_won(r))
    party = {"solo": [0, 0], "group": [0, 0]}
    for r in det:
        k = "group" if r["detail"].get("mates") else "solo"
        party[k][0] += int(_won(r) == "V")
        party[k][1] += 1
    wins = sum(1 for r in pool if _won(r) == "V")
    seq_wr = _pctv(sum(1 for x in seq if x["res"] == "V"), len(seq))
    tot = [sum(d[0] for d in duels.values()), sum(d[1] for d in duels.values()), sum(d[2] for d in duels.values())]
    return {"games": len(pool), "winrate": _pctv(wins, len(pool)), "seq_winrate": seq_wr,
            "duels": duels, "duels_all": tot, "eco": eco,
            "pistol_all": pis_all, "pistol_map": pis_map, "seq": seq,
            "slots": {k: [v.count("V"), len(v)] for k, v in slots.items()}, "party": party}


def pregame_tips(rep: dict, ctx: dict, live: dict, now: float | None = None) -> list[dict]:
    """Conseils pour la partie qui commence : [{"k", "t" (html avec <b>), "cls": good|bad|"", "p"}], 5 au plus."""
    if not rep:
        return []
    now = now or time.time()
    out: list = []
    add = lambda p, k, t, cls="": out.append({"p": p, "k": k, "t": t, "cls": cls})
    roles = rep.get("role_of") or {}
    me = live.get("agent") or ""
    locked = live.get("agent_state") in ("locked", "ingame") or live.get("state") == "INGAME"
    my_role = roles.get(me, "")
    here = {a["name"]: a for a in rep.get("agents") or []}
    every = {a["name"]: a for a in rep.get("agents_all") or []}
    mp = _h(rep.get("map"))
    ov = (rep.get("overall") or {}).get("winrate")
    sc = lambda a: (a["wins"] + 2) / (a["games"] + 4)            # score prudent (petits échantillons)

    def best_in(role: str, exclude: str = ""):
        """Ton meilleur agent d'un rôle : d'abord sur cette map (2 matchs), sinon partout (3 matchs)."""
        c = [a for a in here.values() if a["role"] == role and a["name"] != exclude and a["games"] >= 2]
        if c:
            return max(c, key=sc), True
        c = [a for a in every.values() if a["role"] == role and a["name"] != exclude and a["games"] >= 3]
        return (max(c, key=sc), False) if c else (None, False)

    def stat(a, on_map):
        ici = " ici" if on_map else ""
        txt = f"{a['wins']} V sur {a['games']}{ici}" if a["games"] < 5 else f"{a['winrate']} %{ici} sur {a['games']} matchs"
        g = every.get(a["name"])
        if on_map and g and g["games"] >= a["games"] + 3:
            txt += f", {g['winrate']} % partout"
        return txt

    # 1. Le choix d'agent (tant que tu n'as pas verrouillé)
    team = live.get("team") or []
    others = [t for t in team if t.get("agent") and not t.get("self")]
    cnt: dict = {}
    for t in others:
        r = roles.get(t["agent"])
        if r:
            cnt[r] = cnt.get(r, 0) + 1
    if not locked and len(others) >= 2:
        missing = [r for r in _ROLE_ORDER if not cnt.get(r)]
        last = len(others) >= 4
        if missing and my_role in missing and (my_role != "Duelliste" or last):
            a = here.get(me)
            ok = a and a["games"] >= 2 and a["winrate"] >= 50
            add(70, "Compo", f"{_h(me)} comble le rôle qui manque ({_h(my_role.lower())})."
                + (f" Ici : <b>{a['wins']} V sur {a['games']}</b>." if ok else ""), "good")
        elif missing and missing[0] != "Duelliste":
            r = missing[0]
            a, on_map = best_in(r)
            many = cnt.get("Duelliste", 0) >= 2 and my_role == "Duelliste"
            head = f"Déjà {cnt['Duelliste']} duellistes. " if many else ""
            head += ("Il reste toi : il manque " if last else "Personne pour l’instant en " if not many else "Il manque ")
            head += f"<b>{_h(_ROLE_ART[r] if (last or many) else r.lower())}</b>."
            if a and sc(a) >= 0.45:
                add(90, "Compo", f"{head} Ton meilleur : <b>{_h(a['name'])}</b>, {stat(a, on_map)}.", "bad")
            elif a:
                add(85, "Compo", f"{head} Celui que tu joues le plus : {_h(a['name'])} ({stat(a, on_map)}).", "bad")
            elif last:
                add(85, "Compo", f"{head} Tu n’en as jamais joué en partie : prends le plus simple à poser.", "bad")
        if my_role == "Duelliste" and cnt.get("Duelliste", 0) >= 2 and not any(o["k"] == "Compo" for o in out):
            add(75, "Compo", f"Déjà <b>{cnt['Duelliste']} duellistes</b> chez tes coéquipiers : un 3e laisse un trou dans la compo.", "bad")

    # 2. Ton agent sur cette map
    mine, mine_all = here.get(me), every.get(me)
    if me and not locked:
        if mine and mine["games"] >= 3 and sc(mine) < 0.42:
            alt, on_map = best_in(my_role, exclude=me)
            if alt and sc(alt) >= sc(mine) + 0.1:
                add(80, "Ton agent", f"{_h(me)} ici : <b>{mine['wins']} V sur {mine['games']}</b>. "
                    f"Même rôle, {_h(alt['name'])} fait mieux : {stat(alt, on_map)}.", "bad")
            elif mine_all and mine_all["games"] >= mine["games"] + 5 and mine_all["winrate"] >= mine["winrate"] + 10:
                add(65, "Ton agent", f"{_h(me)} ici : <b>{mine['wins']} V sur {mine['games']}</b>, "
                    f"contre {mine_all['winrate']} % sur tes autres maps.", "bad")
        elif (not mine_all or mine_all["games"] < 3) and rep.get("scope") == "Compétition":
            main = max((a for a in every.values() if a["games"] >= 10), key=sc, default=None)
            if main and main["name"] != me and main["winrate"] >= 50:
                n = mine_all["games"] if mine_all else 0
                add(60, "Ton agent", f"{_h(me)} : {'jamais joué' if not n else _n(n, 'match') + ' seulement'} en classé. "
                    f"Ton <b>{_h(main['name'])}</b> est plus sûr : {main['winrate']} % sur {main['games']} matchs.", "bad")
        elif mine and mine["games"] >= 4 and sc(mine) >= 0.6:
            add(35, "Ton agent", f"Bon choix : {_h(me)} ici, <b>{mine['wins']} V sur {mine['games']}</b>"
                + (f", K/D {_dec(mine['kd'])}." if mine.get("kd") is not None else "."), "good")
        # Ton rôle sur cette map, face à tes autres rôles
        rl = {x["role"]: x for x in rep.get("roles") or [] if x["games"] >= 4}
        if my_role in rl:
            best_r = max(rl.values(), key=lambda x: x["winrate"])
            if best_r["role"] != my_role and best_r["winrate"] - rl[my_role]["winrate"] >= 15:
                add(55, "Ton rôle", f"Sur {mp}, en {_h(best_r['role'].lower())} tu gagnes <b>{best_r['winrate']} %</b> "
                    f"({best_r['games']} matchs), en {_h(my_role.lower())} {rl[my_role]['winrate']} % ({rl[my_role]['games']}).", "bad")

    # 3. Tes duels avec cet agent
    dd = (ctx.get("duels") or {}).get(me)
    if me and dd and dd[0] >= 5:
        g, fb, fd = dd
        fbg, fdg = fb / g, fd / g
        ta = ctx.get("duels_all") or [0, 0, 0]
        avg = f" (ta moyenne : {_dec(ta[2] / ta[0])})" if ta[0] >= g + 5 else ""
        if my_role == "Duelliste":
            if fd > fb * 1.25:
                add(58, "Duels", f"Avec {_h(me)} : <b>{_dec(fdg)} premières morts par match</b>{avg}, pour {_dec(fbg)} premier kill. "
                    "Entre juste après une utilitaire, avec un coéquipier prêt à te venger.", "bad")
            elif fb >= fd * 1.25:
                add(40, "Duels", f"Avec {_h(me)} tu ouvres bien : <b>{_dec(fbg)} premier kill</b> par match pour {_dec(fdg)} première mort. "
                    "Prends les entrées.", "good")
        elif fdg >= 2 and fd > fb * 1.3:
            add(60, "Duels", f"Avec {_h(me)} : <b>{_dec(fdg)} premières morts par match</b>{avg}. "
                "Laisse l’entrée aux duellistes et joue un temps derrière.", "bad")

    # 4. Côté de départ et pistolet
    sd = rep.get("sides") or {}
    side = live.get("side")
    if side in ("attack", "defense") and sd.get("atk") is not None and sd.get("def") is not None \
            and min(sd.get("atk_rounds") or 0, sd.get("def_rounds") or 0) >= 20:
        atk = side == "attack"
        first, second = (sd["atk"], sd["def"]) if atk else (sd["def"], sd["atk"])
        nm, other = ("attaque", "défense") if atk else ("défense", "attaque")
        if second - first >= 8:
            add(50, "Côté", f"Tu commences en <b>{nm}</b>, ton côté faible ici ({first} % de manches, contre {second} % en {other}). "
                "Une mi-temps serrée, c’est déjà bien.", "bad")
        elif first - second >= 8:
            add(45, "Côté", f"Tu commences en <b>{nm}</b>, ton côté fort ici ({first} % de manches, contre {second} % en {other}). "
                "Prends de l’avance avant la mi-temps.", "good")
    pm, pa = ctx.get("pistol_map") or [0, 0], ctx.get("pistol_all") or [0, 0]
    pw, pr, where = (pm[0], pm[1], " ici") if pm[1] >= 10 else (pa[0], pa[1], "")
    if pr >= 10:
        p = _pctv(pw, pr)
        if p <= 40:
            add(45, "Pistolet", f"Tu gagnes <b>{p} % des pistolets</b>{where} ({pr} manches). "
                "Gagner le premier lance souvent les deux suivantes : joue groupé.", "bad")
        elif p >= 62:
            add(20, "Pistolet", f"Tu gagnes <b>{p} % des pistolets</b>{where} ({pr} manches) : bon départ probable.", "good")

    # 5. Économie
    ec = ctx.get("eco") or {}
    fo, fu, e = ec.get("force") or [0, 0], ec.get("full") or [0, 0], ec.get("eco") or [0, 0]
    if fo[1] >= 20 and fu[1] >= 20:
        fop, fup = _pctv(*fo), _pctv(*fu)
        ep = _pctv(*e) if e[1] >= 20 else None
        if fop <= 35 and fup - fop >= 20:
            add(50, "Économie", f"Tes force-buy gagnent <b>{fop} % des manches</b> ({fo[1]}), contre {fup} % quand tout le monde est équipé. "
                "Mieux vaut une vraie éco pour acheter en entier ensuite.", "bad")
        elif ep is not None and ep >= fop - 3:
            add(40, "Économie", f"Tes manches éco gagnent presque autant que tes force-buy ({ep} % contre {fop} %). "
                "Garde l’argent pour un full achat.", "bad")

    # 6. Ta session : tilt et fatigue, d'après ce qui t'arrive d'habitude
    seq = ctx.get("seq") or []
    cur = []
    if seq and now - seq[-1]["t"] <= SESSION_GAP_S:
        i = len(seq) - 1
        while i >= 0:
            cur.insert(0, seq[i])
            if seq[i]["idx"] == 1:
                break
            i -= 1
    allwr = ctx.get("winrate")
    swr = ctx.get("seq_winrate")
    if cur and swr is not None:
        ls = 0
        for x in reversed(cur):
            if x["res"] != "D":
                break
            ls += 1
        nxt = len(cur) + 1
        k = next((j for j in range(min(ls, 3), 0, -1) if sum(1 for x in seq if x["before_losses"] >= j) >= 20), 0)
        if ls >= 2 and k:
            after = [x for x in seq if x["before_losses"] >= k]
            w = _pctv(sum(1 for x in after if x["res"] == "V"), len(after))
            apres = "une défaite" if k == 1 else f"{k} défaites de suite"
            if w <= swr - 8:
                add(88, "Session", f"<b>{_n(ls, 'défaite')} de suite</b>. Après {apres}, tu gagnes "
                    f"{w} % du match suivant (ta moyenne : {swr} %). Une pause de 10 minutes peut valoir le coup.", "bad")
            elif w >= swr - 2:
                add(45, "Session", f"{_n(ls, 'défaite')} de suite, mais après {apres} tu gagnes {w} % du match suivant "
                    f"(ta moyenne : {swr} %). Rien ne dit que ça va continuer.", "")
        if not any(o["k"] == "Session" for o in out) and nxt >= 4:
            late = [x for x in seq if x["idx"] >= nxt]
            early = [x for x in seq if x["idx"] <= 3]
            if len(late) >= 20 and len(early) >= 20:
                lw = _pctv(sum(1 for x in late if x["res"] == "V"), len(late))
                ew = _pctv(sum(1 for x in early if x["res"] == "V"), len(early))
                if ew - lw >= 8:
                    add(70, "Session", f"<b>{nxt}e match</b> de la session. À partir du {nxt}e, tu gagnes {lw} % "
                        f"(contre {ew} % sur les 3 premiers).", "bad")

    # 7. L'heure
    sl = _local_slot(_dt.datetime.fromtimestamp(now, _dt.timezone.utc).isoformat())
    x = (ctx.get("slots") or {}).get(sl)
    if x and x[1] >= 30 and allwr is not None:
        w = _pctv(*x)
        if w <= allwr - SIG_GAP:
            add(35, "Horaire", f"{_SLOT_FR.get(sl, sl)} tu gagnes <b>{w} %</b> de tes matchs ({x[1]}), ta moyenne est à {allwr} %.", "bad")

    # 8. Seul ou en groupe
    pt = ctx.get("party") or {}
    so, gr = pt.get("solo") or [0, 0], pt.get("group") or [0, 0]
    if team or live.get("players"):
        grouped = any(t.get("party") for t in (team or live.get("players") or []) if not t.get("self"))
        if so[1] >= 30 and gr[1] >= 30:
            sw, gw = _pctv(*so), _pctv(*gr)
            if grouped and sw - gw >= SIG_GAP:
                add(30, "Groupe", f"En groupe tu gagnes <b>{gw} %</b> ({gr[1]} matchs), seul {sw} %. "
                    "Parle aussi aux deux autres, pas seulement à ton groupe.", "bad")
            elif not grouped and gw - sw >= SIG_GAP:
                add(30, "Seul", f"Seul tu gagnes <b>{sw} %</b> ({so[1]} matchs), en groupe {gw} %. Parle tôt à ton équipe.", "bad")

    # 9. La map, seulement si elle sort vraiment de ta moyenne
    if rep.get("games", 0) >= 5 and ov is not None and rep.get("winrate") is not None:
        d = rep["winrate"] - ov
        if d >= 8:
            add(30, "Ta map", f"Une de tes bonnes maps : <b>{rep['winrate']} %</b> sur {rep['games']} matchs (moyenne {ov} %).", "good")
        elif d <= -8:
            add(40, "Ta map", f"Map difficile pour toi : <b>{rep['winrate']} %</b> sur {rep['games']} matchs (moyenne {ov} %). "
                "Joue ce que tu maîtrises le mieux.", "bad")

    out.sort(key=lambda o: -o["p"])
    seen, res = {}, []
    for o in out:                                       # 2 conseils au plus par thème
        if seen.get(o["k"], 0) >= (2 if o["k"] == "Compo" else 1):
            continue
        seen[o["k"]] = seen.get(o["k"], 0) + 1
        res.append(o)
    return res[:5]


_select_cache = {"key": None, "data": None, "ctx": None}
_tips_cache = {"key": None, "data": []}


def _select_report(live: dict) -> dict | None:
    """Bilan de la map pendant la sélection d'agent et la partie (recalculé seulement si la map ou l'historique change)."""
    if live.get("state") not in ("PREGAME", "INGAME") or not live.get("map"):
        return None
    comp = bool(live.get("ranked")) or live.get("queue_id") == "competitive"
    hist = _hist_rows()
    key = (live["map"], comp, len(_stored_rows), len(hist), _dt.date.today())
    if _select_cache["key"] != key:
        try:
            _load_agents()
        except Exception:
            pass
        rows = merge_rows(_stored_rows, hist)
        rep = map_report(rows, live["map"], _roles, comp)
        if rep is not None:
            rep["role_of"] = dict(_roles)                # nom d'agent → rôle, pour la compo de ton équipe
        _select_cache.update(key=key, data=rep, ctx=tips_context(rows, live["map"], comp) if rep else None)
    rep = copy.deepcopy(_select_cache["data"])
    if rep is not None:
        sig = lambda ts: [(t.get("agent"), t.get("self"), t.get("party"), t.get("team")) for t in ts or []]
        tkey = (key, live.get("agent"), live.get("agent_state"), live.get("state"), live.get("side"),
                str(sig(live.get("team"))), str(sig(live.get("players"))), int(time.time() // 300))
        if _tips_cache["key"] != tkey:
            try:
                _tips_cache.update(key=tkey, data=pregame_tips(rep, _select_cache["ctx"] or {}, live))
            except Exception as e:
                _note(f"conseils indisponibles ({e})")
                _tips_cache.update(key=tkey, data=[])
        rep["tips"] = copy.deepcopy(_tips_cache["data"])
    return rep


_acts_cache = {"at": 0.0, "data": None}


def _current_act() -> dict | None:
    """Acte en cours d'après valorant-api.com/v1/seasons (relu une fois par jour)."""
    if time.time() - _acts_cache["at"] > 86400:
        try:
            req = urllib.request.Request("https://valorant-api.com/v1/seasons", headers={"User-Agent": "BoxScreen/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                _acts_cache["data"] = json.loads(r.read().decode("utf-8")).get("data") or []
            _acts_cache["at"] = time.time()
        except Exception as e:
            _acts_cache["at"] = time.time() - 86400 + 600
            print(f"[VALORANT] Liste des saisons indisponible : {e}")
    return pick_current_act(_acts_cache["data"] or [], _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))


def pick_current_act(seasons: list[dict], now_iso: str) -> dict | None:
    """Liste valorant-api /v1/seasons → {"id", "start", "label"} de l'acte en cours."""
    by_id = {str(x.get("uuid") or "").lower(): x for x in seasons if isinstance(x, dict)}
    for x in seasons:
        if not isinstance(x, dict) or "act" not in str(x.get("type") or "").lower():
            continue
        start, end = str(x.get("startTime") or ""), str(x.get("endTime") or "")
        if start[:19] <= now_iso[:19] <= (end[:19] or "9999"):
            parent = by_id.get(str(x.get("parentUuid") or "").lower()) or {}
            title = lambda t: " ".join(w.capitalize() if not any(c.isdigit() for c in w) and w.upper() not in ("I", "II", "III", "IV", "V", "VI") else w for w in str(t or "").split())
            label = " · ".join(t for t in (title(parent.get("displayName")), title(x.get("displayName"))) if t)
            return {"id": str(x.get("uuid") or "").lower(), "start": start, "label": label}
    return None


def _first_recap(payload, puuid: str) -> dict | None:
    for m in (payload or {}).get("data") or []:
        if is_custom(m):
            continue
        try:
            r = parse_match_recap(m, puuid)
        except Exception as e:
            print(f"[VALORANT] Récap du match illisible : {e}")
            r = None
        if r:
            return r
    return None


def _henrik_refresh() -> None:
    global _stored_rows, _stored_loaded, _backfill_running
    with _lock:
        acc = dict(_state["account"])
        cfg = dict(_cfg)
    affinity = (cfg.get("affinity") or acc.get("region") or "eu").lower()
    platform = (cfg.get("platform") or "pc").lower()
    puuid = acc.get("puuid")

    if not puuid:
        name = cfg.get("name") or acc.get("name")
        tag = cfg.get("tag") or acc.get("tag")
        if not (name and tag):
            raise _HenrikError("Riot ID inconnu : lance Valorant une fois ou remplis name/tag dans valorant_config.json")
        res = _henrik_get("/valorant/v2/account/{}/{}".format(
            urllib.parse.quote(name, safe=""), urllib.parse.quote(tag, safe="")))
        d = res.get("data") or {}
        puuid = d.get("puuid")
        if not puuid:
            raise _HenrikError("Réponse compte HenrikDev sans puuid")
        with _lock:
            _state["account"].update({
                "puuid": puuid, "name": d.get("name") or name, "tag": d.get("tag") or tag,
                "region": d.get("region") or "", "level": d.get("account_level") or acc.get("level"),
            })
        if not cfg.get("affinity") and d.get("region"):
            affinity = d["region"].lower()

    mmr = _henrik_get(f"/valorant/v3/by-puuid/mmr/{affinity}/{platform}/{puuid}")
    rank = parse_mmr(mmr)
    acc_from_mmr = (mmr.get("data") or {}).get("account") or {}

    matches_payload = _henrik_get(f"/valorant/v4/by-puuid/matches/{affinity}/{platform}/{puuid}",
                                  {"size": 5})
    matches = parse_matches(matches_payload, puuid)
    recap = _first_recap(matches_payload, puuid)

    # Option « compétition uniquement » du dashboard : les 5 derniers matchs classés, à part
    matches_comp, recap_comp, comp_payload = None, None, None
    try:
        comp_payload = _henrik_get(f"/valorant/v4/by-puuid/matches/{affinity}/{platform}/{puuid}",
                                   {"size": 5, "mode": "competitive"})
        matches_comp = parse_matches(comp_payload, puuid)
        recap_comp = _first_recap(comp_payload, puuid)
    except Exception as e:
        print(f"[VALORANT] Matchs compétitifs indisponibles : {e}")

    with _lock:
        _state["rank"] = _apply_rank_override(rank)
        _state["matches"] = keep_newer(matches, _state.get("matches"))
        _set_recap("recap", recap)
        if matches_comp is not None:
            _state["matches_comp"] = keep_newer(matches_comp, _state.get("matches_comp"))
        _set_recap("recap_comp", recap_comp)
        if acc_from_mmr.get("name") and not _state["account"].get("name"):
            _state["account"]["name"] = acc_from_mmr["name"]
            _state["account"]["tag"] = acc_from_mmr.get("tag", "")
    print(f"[VALORANT] HenrikDev OK : {rank['tier']} {rank.get('rr')} RR, {len(matches)} matchs")

    # Historique local : chaque match complet vu est gardé, même si HenrikDev ne le stocke pas
    seen = [row_from_v4(m, puuid) for m in (matches_payload or {}).get("data") or []]
    if matches_comp is not None:
        seen += [row_from_v4(m, puuid) for m in (comp_payload or {}).get("data") or []]
    if _hist_add([r for r in seen if r], puuid):
        _hist_save()
    with _hist_lock:
        need_backfill = time.time() - (_history.get("backfill_at") or 0) > 86400
    if need_backfill and not _backfill_running:
        _backfill_running = True
        threading.Thread(target=_backfill, args=(affinity, platform, puuid), daemon=True, name="valorant_backfill").start()
        print("[VALORANT] Rattrapage de l'historique lancé en arrière-plan")

    # Statistiques sur tout l'historique : toutes les 30 min, ou dès qu'un nouveau match apparaît
    newest = matches[0].get("match_id") if matches else None
    with _lock:
        st = _state.get("stats") or {}
        due = (not _stored_loaded or st.get("v") != STATS_VERSION
               or time.time() - (st.get("updated") or 0) > 1800 or (newest and newest != st.get("newest")))
    # Courbe Elo : HenrikDev (derniers matchs classés) à chaque recalcul, Riot (tout l'historique) une fois par jour
    if due:
        try:
            _elo_add(parse_mmr_history(_henrik_get(f"/valorant/v1/by-puuid/mmr-history/{affinity}/{puuid}")), puuid)
        except Exception as e:
            print(f"[VALORANT] Historique de RR HenrikDev indisponible : {e}")
    with _hist_lock:
        need_elo = time.time() - (_history.get("elo_at") or 0) > 86400
    if need_elo and not _elo_job["running"] and _riot_ready():
        _elo_job["running"] = True
        threading.Thread(target=_elo_backfill, args=(puuid,), daemon=True, name="valorant_elo").start()
    if due:
        try:
            _stored_rows = parse_stored(_henrik_get(f"/valorant/v1/by-puuid/stored-matches/{affinity}/{puuid}"), puuid)
            _stored_loaded = True
            _recompute_stats(newest)
            with _lock:
                src = (_state.get("stats") or {}).get("sources") or {}
            print(f"[VALORANT] Stats : {src.get('total')} matchs (HenrikDev {src.get('henrik_stored')}, historique local {src.get('local')})")
        except Exception as e:
            print(f"[VALORANT] Stats indisponibles : {e}")


_henrik_thread: threading.Thread | None = None


def _maybe_henrik_async(running: bool) -> None:
    """Lance le rafraîchissement HenrikDev à côté de la boucle locale.

    Les appels HenrikDev (jusqu'à 4 requêtes de 12 s chacune + calcul des stats) bloquaient
    la boucle : l'état local n'était plus relu, devenait périmé (> _LIVE_STALE_S) et le
    panel passait à valorant=None alors que le jeu était ouvert.
    """
    global _henrik_thread
    if _henrik_thread is not None and _henrik_thread.is_alive():
        return
    if not _api_key():
        with _lock:
            _state["henrik"].update({"ok": False, "error": "Pas de clé HenrikDev dans valorant_config.json"})
        return
    with _lock:
        if time.time() < _state["henrik"]["next"]:
            return
    _henrik_thread = threading.Thread(target=_maybe_henrik, args=(running,), daemon=True,
                                      name="valorant_henrik")
    _henrik_thread.start()


def _maybe_henrik(running: bool) -> None:
    if not _api_key():
        with _lock:
            _state["henrik"].update({"ok": False, "error": "Pas de clé HenrikDev dans valorant_config.json"})
        return
    with _lock:
        due = time.time() >= _state["henrik"]["next"]
    if not due:
        return
    try:
        _henrik_refresh()
        with _lock:
            _state["henrik"].update({"ok": True, "error": None, "updated": time.time(),
                                     "next": time.time() + (180 if running else 600)})
        _save_cache()
    except _HenrikError as e:
        delay = e.retry_after if e.retry_after else 300
        with _lock:
            _state["henrik"].update({"ok": False, "error": str(e), "next": time.time() + delay})
        print(f"[VALORANT] {e}")
    except Exception as e:
        with _lock:
            _state["henrik"].update({"ok": False, "error": f"Erreur inattendue : {e}",
                                     "next": time.time() + 300})
        print(f"[VALORANT] Erreur HenrikDev : {e}")


# ── Récap immédiat (serveurs pd de Riot, lecture seule) ─────────────────────
#
# À la fin d'un match, le client local donne le jeton pour lire chez Riot le détail complet
# du match (le même que l'écran de fin) et ton gain de RR. Le match est converti au format
# HenrikDev v4 : le récap, les derniers matchs, l'historique et les stats s'en servent tels quels.
# HenrikDev reste la source de secours (et celle du rang, du peak, de l'historique).

ITEMS_PATH = _HERE / "valorant_items.json"
_items: dict = {"weapons": {}, "gear": {}, "at": 0.0}
_ABILITY_FR = {"ultimate": "Ulti"}


def _load_items() -> None:
    """Tables uuid → nom des armes et des boucliers (valorant-api.com, cache disque, une fois par jour)."""
    if _items["weapons"] and time.time() - _items["at"] < 86400:
        return
    try:
        data = json.loads(ITEMS_PATH.read_text(encoding="utf-8"))
        if isinstance(data.get("weapons"), dict):
            _items.update({"weapons": data["weapons"], "gear": data.get("gear") or {}, "at": float(data.get("at") or 0)})
    except Exception:
        pass
    if _items["weapons"] and time.time() - _items["at"] < 86400:
        return
    try:
        tables = {}
        for key, path in (("weapons", "/v1/weapons"), ("gear", "/v1/gear")):
            req = urllib.request.Request("https://valorant-api.com" + path, headers={"User-Agent": "BoxScreen/1.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                res = json.loads(r.read().decode("utf-8"))
            tables[key] = {str(x["uuid"]).lower(): x.get("displayName") or "" for x in res.get("data") or [] if x.get("uuid")}
        if tables.get("weapons"):
            _items.update({**tables, "at": time.time()})
            _atomic_write_json(ITEMS_PATH, dict(_items))
    except Exception as e:
        _items["at"] = time.time() - 86400 + 600       # réessaie dans 10 min
        print(f"[VALORANT] Liste des armes indisponible : {e}")


def _iso_ms(ms) -> str | None:
    try:
        t = _dt.datetime.fromtimestamp(int(ms) / 1000, _dt.timezone.utc)
    except (TypeError, ValueError, OSError):
        return None
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def riot_to_v4(m: dict, agents: dict | None = None, weapons: dict | None = None, gear: dict | None = None) -> dict | None:
    """Détail de match Riot (pd /match-details/v1) → même forme qu'un match HenrikDev v4."""
    if not isinstance(m, dict) or not isinstance(m.get("matchInfo"), dict):
        return None
    agents, weapons, gear = agents or {}, weapons or {}, gear or {}
    info = m["matchInfo"]
    lo = lambda x: str(x or "").lower()
    team_of = {p.get("subject"): p.get("teamId") for p in m.get("players") or [] if isinstance(p, dict)}
    who = lambda pu: {"puuid": pu, "team": team_of.get(pu)} if pu else None

    def weapon(fd: dict) -> dict:
        typ, item = str(fd.get("damageType") or ""), str(fd.get("damageItem") or "")
        if typ in ("Weapon", "Melee"):
            name = weapons.get(lo(item)) or ""
        elif typ == "Bomb":
            name = "Spike"
        elif typ == "Fall":
            name = "Chute"
        else:
            name = _ABILITY_FR.get(lo(item), "")
        return {"id": item, "name": name or None, "type": typ}

    rounds, shots, dealt, rcv = [], {}, {}, {}
    for r in m.get("roundResults") or []:
        if not isinstance(r, dict):
            continue
        stats = []
        econ = {e.get("subject"): e for e in r.get("playerEconomies") or [] if isinstance(e, dict)}
        for ps in r.get("playerStats") or []:
            pu = ps.get("subject")
            eco = ps.get("economy") or econ.get(pu) or {}
            dmg_ev = []
            for d in ps.get("damage") or []:
                sh = shots.setdefault(pu, [0, 0, 0])
                sh[0] += int(d.get("headshots") or 0)
                sh[1] += int(d.get("bodyshots") or 0)
                sh[2] += int(d.get("legshots") or 0)
                dealt[pu] = dealt.get(pu, 0) + int(d.get("damage") or 0)
                rcv[d.get("receiver")] = rcv.get(d.get("receiver"), 0) + int(d.get("damage") or 0)
                dmg_ev.append({"player": who(d.get("receiver")), "damage": d.get("damage"),
                               "headshots": d.get("headshots"), "bodyshots": d.get("bodyshots"), "legshots": d.get("legshots")})
            stats.append({"player": who(pu), "damage_events": dmg_ev,
                          "stats": {"score": ps.get("score"), "kills": len(ps.get("kills") or [])},
                          "economy": {"loadout_value": eco.get("loadoutValue"), "remaining": eco.get("remaining"),
                                      "weapon": {"id": eco.get("weapon"), "name": weapons.get(lo(eco.get("weapon"))) or None},
                                      "armor": {"id": eco.get("armor"), "name": gear.get(lo(eco.get("armor"))) or None}},
                          "was_afk": ps.get("wasAfk")})
        ev = lambda pu, t, site: {"player": who(pu), "round_time_in_ms": t, "site": site} if pu else None
        rounds.append({"id": r.get("roundNum"), "result": r.get("roundResultCode") or r.get("roundResult"),
                       "ceremony": r.get("roundCeremony"), "winning_team": r.get("winningTeam"),
                       "plant": ev(r.get("bombPlanter"), r.get("plantRoundTime"), r.get("plantSite")),
                       "defuse": ev(r.get("bombDefuser"), r.get("defuseRoundTime"), ""),
                       "stats": stats})

    raw_kills = m.get("kills") or []
    if not raw_kills:            # certaines réponses ne gardent les kills que dans chaque manche
        raw_kills = [dict(k, round=r.get("roundNum")) for r in m.get("roundResults") or []
                     for ps in r.get("playerStats") or [] for k in ps.get("kills") or []]
    kills = [{"round": k.get("round"), "time_in_round_in_ms": k.get("roundTime"), "time_in_match_in_ms": k.get("gameTime"),
              "killer": who(k.get("killer")), "victim": who(k.get("victim")),
              "assistants": [who(a) for a in k.get("assistants") or [] if a],
              "weapon": weapon(k.get("finishingDamage") or {}),
              "location": k.get("victimLocation"),
              "player_locations": [{"player": who(pl.get("subject")), "view_radians": pl.get("viewRadians"),
                                    "location": pl.get("location")}
                                   for pl in k.get("playerLocations") or [] if isinstance(pl, dict)]}
             for k in raw_kills if isinstance(k, dict)]
    if not dealt:                # secours : dégâts par manche au niveau du joueur
        for p in m.get("players") or []:
            for d in p.get("roundDamage") or []:
                dealt[p.get("subject")] = dealt.get(p.get("subject"), 0) + int(d.get("damage") or 0)
                rcv[d.get("receiver")] = rcv.get(d.get("receiver"), 0) + int(d.get("damage") or 0)

    players = []
    for p in m.get("players") or []:
        if not isinstance(p, dict) or p.get("isObserver"):
            continue
        pu, st = p.get("subject"), p.get("stats") or {}
        h, b, l_ = shots.get(pu, [0, 0, 0])
        tid = p.get("competitiveTier")
        players.append({
            "puuid": pu, "name": p.get("gameName") or "", "tag": p.get("tagLine") or "",
            "team_id": p.get("teamId"), "party_id": p.get("partyId"),
            "agent": {"id": p.get("characterId"), "name": agents.get(lo(p.get("characterId"))) or ""},
            "tier": {"id": tid, "name": tier_info(tid)[0]}, "account_level": p.get("accountLevel"),
            "stats": {"score": st.get("score") or 0, "kills": st.get("kills") or 0, "deaths": st.get("deaths") or 0,
                      "assists": st.get("assists") or 0, "headshots": h, "bodyshots": b, "legshots": l_,
                      "damage": {"dealt": dealt.get(pu) if dealt else None, "received": rcv.get(pu) if rcv else None}},
        })

    teams_raw = [t for t in m.get("teams") or [] if isinstance(t, dict)]
    teams = []
    for t in teams_raw:
        others = [o for o in teams_raw if o is not t]
        lost = (others[0].get("roundsWon") if len(others) == 1 else None)
        if lost is None and t.get("roundsPlayed") is not None and t.get("roundsWon") is not None:
            lost = t["roundsPlayed"] - t["roundsWon"]
        teams.append({"team_id": t.get("teamId"), "won": t.get("won"),
                      "rounds": {"won": t.get("roundsWon"), "lost": lost}})

    queue = lo(info.get("queueID")) or ("custom" if lo(info.get("provisioningFlowID")) == "customgame" else "")
    return {
        "metadata": {"match_id": info.get("matchId"), "map": {"id": info.get("mapId"), "name": map_name(info.get("mapId"))},
                     "game_length_in_ms": info.get("gameLengthMillis"), "started_at": _iso_ms(info.get("gameStartMillis")),
                     "is_completed": info.get("isCompleted"), "queue": {"id": queue, "name": queue_name(queue)},
                     "season": {"id": info.get("seasonId"), "short": ""}, "source": "riot"},
        "players": players, "teams": teams, "rounds": rounds, "kills": kills,
    }


def parse_comp_update(payload, match_id: str) -> dict | None:
    """pd /mmr/v1/players/<puuid>/competitiveupdates → gain de RR du match donné."""
    for x in (payload or {}).get("Matches") or []:
        if not isinstance(x, dict) or x.get("MatchID") != match_id:
            continue
        ta, tb = x.get("TierAfterUpdate"), x.get("TierBeforeUpdate")
        name, color = tier_info(ta)
        try:
            move = "up" if int(ta) > int(tb) else "down" if int(ta) < int(tb) else ""
        except (TypeError, ValueError):
            move = ""
        return {"earned": x.get("RankedRatingEarned"), "after": x.get("RankedRatingAfterUpdate"),
                "before": x.get("RankedRatingBeforeUpdate"), "tier_id": ta, "tier": name, "color": color,
                "tier_before": tier_info(tb)[0], "move": move, "afk": x.get("AFKPenalty") or 0,
                "bonus": x.get("RankedRatingPerformanceBonus") or 0}
    return None


_riot_rank: dict = {}          # dernier RR lu chez Riot, prioritaire sur HenrikDev pendant 15 min
_riot_job = {"running": False, "match": None}


def _set_recap(key: str, new: dict | None) -> None:
    """Remplace le récap sans jamais revenir à un match plus ancien, et garde le RR lu chez Riot (_lock tenu)."""
    if not new:
        return
    old = _state.get(key) or {}
    if old.get("match_id") and old.get("match_id") != new.get("match_id") \
            and str(old.get("started_at") or "") > str(new.get("started_at") or ""):
        return
    if old.get("match_id") == new.get("match_id") and old.get("rr") and not new.get("rr"):
        new = {**new, "rr": old["rr"]}
    _state[key] = new


def keep_newer(new_rows: list[dict], old_rows: list[dict], n: int = 5) -> list[dict]:
    """HenrikDev n'a pas encore le match lu chez Riot : on le garde en tête des derniers matchs."""
    ids = {r.get("match_id") for r in new_rows}
    newest = max((str(r.get("started_at") or "") for r in new_rows), default="")
    extra = [r for r in old_rows or [] if r.get("source") == "riot" and r.get("match_id") not in ids
             and str(r.get("started_at") or "") > newest]
    return (extra + list(new_rows))[:n]


def _apply_rank_override(rank: dict | None) -> dict | None:
    """Rang HenrikDev pas encore à jour : on applique le RR lu chez Riot (15 min au plus)."""
    o = _riot_rank
    if not o or time.time() - o["at"] > 900:
        return rank
    if rank and rank.get("tier_id") == o["tier_id"] and rank.get("rr") == o["rr"]:
        _riot_rank.clear()                  # HenrikDev a rattrapé
        return rank
    base = dict(rank) if rank else {"elo": None, "source": "riot"}
    try:
        if base.get("elo") is not None and base["elo"] == (int(base["tier_id"]) - 3) * 100 + int(base["rr"]):
            base["elo"] = (int(o["tier_id"]) - 3) * 100 + int(o["rr"])
    except (TypeError, ValueError, KeyError):
        pass
    name, color = tier_info(o["tier_id"])
    base.update({"tier_id": o["tier_id"], "tier": name, "color": color, "rr": o["rr"], "last_change": o["earned"]})
    return base


def _riot_ready() -> bool:
    """Jetons et région pour les serveurs Riot : relus sur le client local si possible."""
    port, auth = _local_session.get("port"), _local_session.get("auth")
    if port and auth and _lockfile_path() and _read_lockfile():
        try:
            if _glz_prepare(port, auth):
                return True
        except Exception:
            pass
    # Jeu déjà fermé : les jetons lus pendant la partie restent valables un moment
    return bool(_glz["access"] and _glz["ent"] and _glz["shard"] and time.time() - _glz["token_at"] < 2400)


def _apply_riot_match(conv: dict, puuid: str, ended: float) -> dict | None:
    recap = parse_match_recap(conv, puuid)
    if not recap:
        return None
    recap["source"] = "riot"
    comp = str(((conv.get("metadata") or {}).get("queue") or {}).get("id") or "") == "competitive"
    rows = parse_matches({"data": [conv]}, puuid)
    for r in rows:
        r["source"] = "riot"
    with _lock:
        _set_recap("recap", recap)
        if comp:
            _set_recap("recap_comp", recap)
        for key in ("matches",) + (("matches_comp",) if comp else ()):
            cur = [r for r in _state.get(key) or [] if r.get("match_id") != recap["match_id"]]
            _state[key] = (rows + cur)[:5]
        # HenrikDev n'aura pas encore ce match à +45 s : on garde seulement le passage de +150 s
        h = _state["henrik"]
        h["next"] = max(h["next"], time.time() + 120)
    print(f"[VALORANT] Récap lu chez Riot, {round(time.time() - ended)} s après la fin du match")
    if recap.get("match_id"):
        _recap_store(str(recap["match_id"]).lower(), puuid, recap)   # gardé pour le choix du récap
    hrow = row_from_v4(conv, puuid)
    if hrow and _hist_add([hrow], puuid):
        _hist_save()
        try:
            _recompute_stats()
        except Exception as e:
            print(f"[VALORANT] Stats non recalculées : {e}")
    _save_cache()
    return recap


def _riot_rr(mid: str, puuid: str) -> None:
    """Gain de RR du match, quelques essais (Riot le calcule quelques secondes après la fin)."""
    for delay in (2, 5, 10, 20, 30):
        if _stop.wait(delay) or not _riot_ready():
            continue
        try:
            res = _pd_get(f"/mmr/v1/players/{puuid}/competitiveupdates?startIndex=0&endIndex=3&queue=competitive")
        except Exception:
            continue
        rr = parse_comp_update(res, mid)
        if rr is None:
            continue
        with _lock:
            for key in ("recap", "recap_comp"):
                if (_state.get(key) or {}).get("match_id") == mid:
                    _state[key]["rr"] = rr
            if rr.get("after") is not None and rr.get("tier_id") is not None:
                elo_pt = {"id": mid, "at": _iso_ms(time.time() * 1000), "elo": elo_of(rr["tier_id"], rr["after"]),
                          "earned": rr.get("earned")}
                _riot_rank.update({"at": time.time(), "tier_id": rr["tier_id"], "rr": rr["after"], "earned": rr["earned"]})
                _state["rank"] = _apply_rank_override(_state.get("rank"))
        if rr.get("after") is not None and rr.get("tier_id") is not None and _elo_add([elo_pt], puuid):
            _hist_save()
            _recompute_stats()
        sign = "+" if (rr.get("earned") or 0) >= 0 else ""
        print(f"[VALORANT] RR lu chez Riot : {sign}{rr.get('earned')} RR, {rr['tier']} {rr.get('after')} RR")
        _save_cache()
        return


def _riot_recap(mid: str, puuid: str) -> None:
    """Détail du match chez Riot, dès qu'il est prêt (quelques secondes après la fin). Ne lève jamais."""
    ended = time.time()
    try:
        for delay in (3, 4, 6, 8, 12, 20, 30, 45):
            if _stop.wait(delay):
                return
            if not _riot_ready():
                continue
            try:
                m = _pd_get(f"/match-details/v1/matches/{mid}")
            except urllib.error.HTTPError as e:
                if e.code in (400, 401, 403):
                    _glz["token_at"] = 0.0
                continue                      # 404 : pas encore prêt
            except Exception:
                continue
            if not (m.get("matchInfo") or {}).get("isCompleted"):
                continue
            _load_agents()
            _load_items()
            conv = riot_to_v4(m, _agents, _items["weapons"], _items["gear"])
            if conv and is_custom(conv):
                print("[VALORANT] Partie personnalisée : rien d'enregistré")
                return
            if conv and _apply_riot_match(conv, puuid, ended):
                if str((conv["metadata"].get("queue") or {}).get("id")) == "competitive":
                    _riot_rr(mid, puuid)
                return
        print("[VALORANT] Récap Riot indisponible, on attend HenrikDev")
    except Exception as e:
        print(f"[VALORANT] Récap Riot impossible : {e}")
    finally:
        _riot_job["running"] = False


def _start_riot_recap() -> None:
    mid, puuid = _glz.get("last_match"), _local_session.get("puuid")
    if not (mid and puuid) or not (_cfg.get("riot_recap", True) and _cfg.get("live_agent", True)):
        return
    if _riot_job["running"] or _riot_job["match"] == mid:
        return
    _riot_job.update({"running": True, "match": mid})
    threading.Thread(target=_riot_recap, args=(mid, puuid), daemon=True,
                     name="valorant_riot_recap").start()


# ── Récap d'une game au choix (bouton « Récap » hors fin de match) ──────────
#
# L'historique local ne garde qu'un résumé par match : le détail (manches, kills, équipement)
# est relu à la demande, chez Riot (pd, jeton du client local) puis chez HenrikDev,
# et gardé dans valorant_recaps.json pour ne pas le redemander.

RECAPS_PATH = _HERE / "valorant_recaps.json"
RECAPS_KEEP = 60
_recaps_lock = threading.Lock()
_recaps: dict = {}                 # match_id → {"puuid", "saved", "recap"}
_recaps_loaded = False
_recap_jobs: dict = {}             # match_id → threading.Event (un seul chargement à la fois par match)
_MATCH_ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def rr_from_elo(elo, earned) -> dict | None:
    """Point de la courbe Elo d'un match classé → même forme que parse_comp_update (RR du récap)."""
    try:
        elo, earned = int(elo), int(earned)
    except (TypeError, ValueError):
        return None
    if elo < 0:
        return None
    ta, after = tier_of_elo(elo)
    tb, before = tier_of_elo(max(0, elo - earned))
    name, color = tier_info(ta)
    return {"earned": earned, "after": after, "before": before, "tier_id": ta, "tier": name, "color": color,
            "tier_before": tier_info(tb)[0], "move": "up" if ta > tb else "down" if ta < tb else "",
            "afk": 0, "bonus": 0}


_LIST_QUEUES = {"skirmish_2v2": "Escarmouche 2v2", "skirmish": "Escarmouche"}


def row_perf(r: dict) -> int | None:
    """Note de perf (0 à 1000) d'une ligne d'historique, même formule que le récap.

    Les multi-kills et clutchs viennent du résumé (detail), pas du fil des kills :
    la note peut différer de quelques points de celle du récap complet.
    """
    det = (r or {}).get("detail") or {}
    n = det.get("rounds") or 0
    if str(r.get("mode") or "").lower() == "deathmatch" or not n or det.get("kast") is None:
        return None
    mu = det.get("multis") or {}
    multi = (mu.get("3K") or 0) + 2 * (mu.get("4K") or 0) + 3 * (mu.get("ACE") or 0)
    clutch = 0.0
    for vs, cnt in (det.get("clutch") or {}).items():
        try:
            clutch += 0.5 * int(vs) * int(cnt)
        except (TypeError, ValueError):
            pass
    rw = r.get("rw")
    return perf_score({"kills": r.get("k"), "deaths": r.get("d"), "assists": r.get("a"),
                       "adr": round(r["dmg"] / n) if r.get("dmg") is not None else None,
                       "kast": det.get("kast"), "fb": det.get("fb"), "fd": det.get("fd"),
                       "multi_pts": multi, "clutch_pts": clutch},
                      n, rw / n if isinstance(rw, int) else None)["score"]


def match_list_rows(rows: list[dict], elo: dict | None = None, cached=()) -> list[dict]:
    """Lignes de l'historique → liste des games pour le choix du récap, la plus récente d'abord."""
    elo, cached = elo or {}, set(cached or ())
    out = []
    for r in sorted((r for r in rows or [] if r and r.get("id")), key=lambda r: r.get("at") or "", reverse=True):
        mode = str(r.get("mode") or "").lower()
        rw, rl = r.get("rw"), r.get("rl")
        result = None
        if mode != "deathmatch" and isinstance(rw, int) and isinstance(rl, int):
            result = "win" if rw > rl else "loss" if rw < rl else "draw"
        n = ((r.get("detail") or {}).get("rounds") or ((rw or 0) + (rl or 0))) if mode != "deathmatch" else 0
        out.append({
            "id": r["id"], "at": r.get("at"), "mode": mode,
            "mode_name": _LIST_QUEUES.get(mode) or queue_name(mode, mode.replace("_", " ").capitalize()),
            "comp": mode == "competitive", "map": r.get("map") or "", "agent": r.get("agent") or "",
            "k": r.get("k"), "d": r.get("d"), "a": r.get("a"), "rw": rw, "rl": rl, "result": result,
            "acs": round((r.get("score") or 0) / n) if n else None,
            "score": r.get("score") or 0, "rounds": n,         # pour l'ACS moyen de la journée
            "perf": row_perf(r),                                # pour la note moyenne de la journée
            "rr": (elo.get(r["id"]) or {}).get("earned"), "cached": r["id"] in cached,
        })
    return out


def _recaps_load() -> None:
    global _recaps_loaded
    if _recaps_loaded:
        return
    try:
        data = json.loads(RECAPS_PATH.read_text(encoding="utf-8"))
        items = data.get("items") if isinstance(data, dict) else None
        _recaps.update({k: v for k, v in (items or {}).items() if isinstance(v, dict) and isinstance(v.get("recap"), dict)})
        for it in _recaps.values():                     # anciens noms internes gardés tels quels (ex. Plummet → Summit)
            if it["recap"].get("map"):
                it["recap"]["map"] = map_name(it["recap"]["map"])
    except Exception:
        pass
    _recaps_loaded = True


def _recap_cached(mid: str, puuid: str) -> dict | None:
    with _recaps_lock:
        _recaps_load()
        it = _recaps.get(mid)
        return it["recap"] if it and it.get("puuid") == puuid else None


def _recap_store(mid: str, puuid: str, recap: dict) -> None:
    with _recaps_lock:
        _recaps_load()
        _recaps[mid] = {"puuid": puuid, "saved": time.time(), "recap": {k: v for k, v in recap.items() if k != "rr"}}
        for k in sorted(_recaps, key=lambda k: _recaps[k].get("saved") or 0)[:-RECAPS_KEEP]:
            del _recaps[k]
        try:
            tmp = RECAPS_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"items": _recaps}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, RECAPS_PATH)
        except Exception as e:
            print(f"[VALORANT] Récaps non enregistrés : {e}")
        kept = [it["recap"] for it in _recaps.values() if it.get("puuid") == puuid]
    # Fiche de coaching du match (coach_fiches.py) : un fichier par match, rangé par session, pour un coaching
    # à froid. Écrite à côté des récaps, après la partie. Une panne ici ne touche jamais au récap.
    try:
        import coach_fiches
        coach_fiches.on_recap(recap, kept, RECAPS_PATH.parent / "coaching")
    except Exception as e:
        print(f"[COACH] fiche non écrite : {e}")


def _recap_fetch(mid: str, puuid: str) -> tuple[dict | None, str]:
    """Détail du match chez Riot d'abord, puis HenrikDev. Renvoie (récap, raison de l'échec)."""
    why = []
    if _cfg.get("riot_recap", True) and _cfg.get("live_agent", True):
        try:
            if _riot_ready():
                m = _pd_get(f"/match-details/v1/matches/{mid}", timeout=10)
                _load_agents()
                _load_items()
                conv = riot_to_v4(m, _agents, _items["weapons"], _items["gear"])
                r = parse_match_recap(conv, puuid) if conv else None
                if r:
                    r["source"] = "riot"
                    return r, ""
                why.append("Riot : match illisible")
            else:
                why.append("Riot : client fermé")
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                _glz["token_at"] = 0.0
            why.append("Riot : match introuvable" if e.code == 404 else f"Riot : HTTP {e.code}")
        except Exception as e:
            why.append(f"Riot : {e}")
    if _api_key():
        with _lock:
            region = _state["account"].get("region") or ""
        affinity = (_cfg.get("affinity") or region or "eu").lower()
        try:
            res = _henrik_get(f"/valorant/v4/match/{affinity}/{mid}")
            r = parse_match_recap((res or {}).get("data"), puuid)
            if r:
                r["source"] = "henrik"
                return r, ""
            why.append("HenrikDev : match illisible")
        except _HenrikError as e:
            why.append("HenrikDev : match introuvable" if "introuvable" in str(e) else str(e))
        except Exception as e:
            why.append(f"HenrikDev : {e}")
    return None, " · ".join(why) or "Aucune source disponible"


def _with_rr(recap: dict) -> dict:
    """Ajoute le RR du match, lu dans la courbe Elo de l'historique local, s'il manque."""
    if recap.get("rr"):
        return recap
    with _hist_lock:
        e = (_history.get("elo") or {}).get(recap.get("match_id")) or {}
    rr = rr_from_elo(e.get("elo"), e.get("earned"))
    return {**recap, "rr": rr} if rr else recap


def match_list() -> dict:
    """Toutes les games connues (historique local + HenrikDev), pour choisir un récap."""
    with _lock:
        puuid = _state["account"].get("puuid") or ""
        stored = list(_stored_rows)
    if not puuid:
        return {"ok": False, "error": "Compte inconnu : lance Valorant", "matches": []}
    with _hist_lock:
        _hist_load(puuid)
        elo = dict(_history.get("elo") or {})
    with _recaps_lock:
        _recaps_load()
        cached = [k for k, v in _recaps.items() if v.get("puuid") == puuid]
    rows = match_list_rows(merge_rows(stored, _hist_rows()), elo, cached)
    return {"ok": True, "matches": rows, "total": len(rows), "grades": PERF_GRADES}


def recap_for(match_id: str) -> dict:
    """Récap complet d'une game au choix → {"ok": True, "recap": …} ou {"ok": False, "error": …}."""
    mid = str(match_id or "").strip().lower()
    if not _MATCH_ID_RE.match(mid):
        return {"ok": False, "error": "Identifiant de match invalide"}
    with _lock:
        puuid = _state["account"].get("puuid") or ""
        for key in ("recap", "recap_comp"):
            cur = _state.get(key) or {}
            if str(cur.get("match_id") or "").lower() == mid:
                return {"ok": True, "recap": _with_rr(cur)}
    if not puuid:
        return {"ok": False, "error": "Compte inconnu : lance Valorant"}
    hit = _recap_cached(mid, puuid)
    if hit:
        return {"ok": True, "recap": _with_rr(hit)}
    with _recaps_lock:
        job = _recap_jobs.get(mid)
        mine = job is None
        if mine:
            job = _recap_jobs[mid] = threading.Event()
    if not mine:                                   # déjà en cours (double clic) : on attend le premier
        job.wait(40)
        hit = _recap_cached(mid, puuid)
        return {"ok": True, "recap": _with_rr(hit)} if hit else {"ok": False, "error": "Récap indisponible"}
    try:
        recap, why = _recap_fetch(mid, puuid)
        if not recap:
            print(f"[VALORANT] Récap du match {mid[:8]} indisponible : {why}")
            return {"ok": False, "error": why}
        _recap_store(mid, puuid, recap)
        return {"ok": True, "recap": _with_rr(recap)}
    finally:
        with _recaps_lock:
            _recap_jobs.pop(mid, None)
        job.set()


# ── Deathmap (touche D) : où tu meurs, map par map ──────────────────────────

def _deathmap_rows() -> list[dict]:
    """Toutes les parties à manches connues. Sans compte chargé (jeu jamais lancé depuis le démarrage),
    lit quand même l'historique local sur le disque."""
    with _lock:
        puuid = _state["account"].get("puuid") or ""
        stored = list(_stored_rows)
    if puuid:
        with _hist_lock:
            _hist_load(puuid)
        rows = merge_rows(stored, _hist_rows())
    else:
        try:
            data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            rows = merge_rows(list((data.get("rows") or {}).values()))
        except Exception:
            rows = []
    return [r for r in rows if is_standard(r)]


def map_pool() -> list[str]:
    """Les maps de l'écran Deathmap : map_pool de valorant_config.json, sinon le pool compétitif connu."""
    import valorant_maps
    pool = [map_name(m) for m in _cfg.get("map_pool") or [] if isinstance(m, str) and m.strip()]
    return pool or list(valorant_maps.POOL_DEFAULT)


def deathmap() -> dict:
    """Données de l'écran Deathmap (GET /api/valorant/deathmap). Calcul local ; les plans des maps
    sont téléchargés une fois en arrière-plan (valorant_maps.py)."""
    import valorant_maps
    _load_config()
    with _lock:
        season = (_state.get("stats") or {}).get("season") or ""
        label = (_state.get("stats") or {}).get("season_label") or ""
    pool = map_pool()
    valorant_maps.ensure_async(pool)
    out = valorant_maps.build(_deathmap_rows(), pool, season)
    out["season_label"] = label
    out["backfill"] = bool(_backfill_running)
    return out


def write_deathmap_report() -> str | None:
    """Écrit coaching/_deathmap.md : le bilan de tes morts par map et par zone, pour le coaching à froid."""
    import valorant_maps
    try:
        rows = [r for r in _deathmap_rows() if (r.get("detail") or {}).get("deaths")]
        if not rows:
            return None                             # aucune mort localisée pour l'instant : pas de fichier, pas de réseau
        pool = map_pool()
        valorant_maps.ensure_async(pool, then=write_deathmap_report)   # plans manquants : le bilan sera réécrit avec les zones
        text = valorant_maps.report_md(rows, pool)
        path = HISTORY_PATH.parent / "coaching" / "_deathmap.md"
        if not text:
            return None
        try:
            if path.read_text(encoding="utf-8") == text:
                return str(path)                    # rien de nouveau
        except OSError:
            pass
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".md.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
        return str(path)
    except Exception as e:
        print(f"[VALORANT] Bilan Deathmap non écrit : {e}")
        return None


# ── Boucle ──────────────────────────────────────────────────────────────────

_pending_refresh: list[float] = []


def _loop() -> None:
    prev_loop: str | None = None
    prev_running = False
    prev_fake = False
    while not _stop.is_set():
        _load_config()
        enabled = bool(_cfg.get("enabled", True))
        loop_state = None
        fake = _fake["on"]
        if enabled:
            try:
                if fake:
                    with _lock:                    # fausse partie (Ctrl+Alt+G) : le client Riot n'est pas lu
                        loop_state = _state["live"].get("state") or "INGAME"
                else:
                    loop_state = _poll_local()
            except Exception as e:
                print(f"[VALORANT] Client local : {e}")
            running = loop_state is not None
            now = time.time()
            with _lock:
                if running and not prev_running:
                    _henrik_reschedule(5)          # jeu lancé : rang frais
                if prev_loop == "INGAME" and loop_state != "INGAME" and not (fake or prev_fake):
                    # Fin de partie : HenrikDev met un peu de temps à avoir le match
                    _henrik_reschedule(45)
                    _pending_refresh.append(now + 150)
                    _start_riot_recap()            # récap immédiat, sans attendre HenrikDev
                while _pending_refresh and _pending_refresh[0] <= now:
                    _pending_refresh.pop(0)
                    _henrik_reschedule(0)
            _maybe_henrik_async(running)
            prev_loop, prev_running, prev_fake = loop_state, running, fake
        else:
            _set_live_off()
            _local_miss["n"] = 0
            prev_loop, prev_running = None, False
        _wake.clear()
        _wake.wait(2.0 if prev_running else 5.0)


# ── Lecture de l'écran en partie (valo_hud.py) ─────────────────────────────
# Un fil à part capture l'écran 2 fois par seconde, seulement pendant une partie et quand
# la fenêtre de Valorant est au premier plan. Rien n'est lu dans la mémoire du jeu.

SCREEN_PERIOD = 0.5              # secondes entre deux lectures
SCREEN_RELEASE_S = 15.0          # capture libérée après ce temps sans partie
_screen_thread: threading.Thread | None = None
_screen_rt = {"cap": None, "idle_since": 0.0, "hud_mod": None, "import_error": None, "msg": None}
# Journal : premier et dernier tableau Tab lus à chaque manche (argent, ultimes), pour régler plus tard
# les chances de victoire avec l'argent. Les crédits ennemis sont ceux du début de manche.
SCREEN_LOG_PATH = _HERE / "valorant_screen_rounds.json"
SCREEN_LOG_KEEP = 400            # matchs gardés
_screen_log = {"loaded": False, "data": {"v": 1, "matches": {}}, "dirty": False, "saved": 0.0}
# Journal des événements : une ligne JSON par changement lu à l'écran (pas par lecture), pour
# vérifier après coup que les lectures se tiennent (score, vivants, spike, crédits, Tab).
SCREEN_EVENTS_PATH = _HERE / "valorant_screen_log.jsonl"
SCREEN_EVENTS_MAX = 20_000_000   # au-delà, le journal passe en .1 (un seul ancien gardé)
# Une ligne « hud » est écrite quand l'un de ces champs change (le chrono seul ne suffit pas).
_SCREEN_EVENT_KEYS = ("score", "alive", "spike", "shop", "spectating", "credits", "min_next", "ult",
                      "abilities", "charges")   # sorts : une ligne dès qu'un sort s'allume ou s'éteint
_screen_ev = {"last": None, "tab": None, "err": None}
# Stabilisation des lectures (journal du 29/11) : une valeur isolée ne passe pas.
# - vivants : une baisse doit être vue 2 fois de suite ; une hausse de 1 (réanimation) 3 fois ;
#   le retour à 5 seulement au début d'une manche ; toute autre hausse est rejetée ;
# - crédits et ultime : un changement doit être vu 2 fois de suite (sauf menu d'achat pour les crédits) ;
#   hors menu d'achat et hors début de manche, les crédits ne peuvent pas baisser (on ne dépense
#   qu'au menu) ; l'ultime ne baisse que jusqu'à 0 (ultime lancé) ; un total qui change sans
#   changement de joueur est rejeté (adopté après 6 lectures : autre coéquipier regardé) ;
# - case illisible : la dernière valeur sûre est gardée 3 s.
# Fin de manche : le score lu à l'écran change 4 à 8 s avant celui du client Riot. Jusqu'au retour du
# 5 contre 5 de l'achat suivant, le tableau Tab montre encore la manche finie et compte pour elle.
SCREEN_HOLD_S = 3.0
SCREEN_GAP_S = 5.0               # plus de 5 s sans lecture : la stabilisation repart de zéro
SCREEN_RESET_WINDOW_S = 25.0     # après un changement de score, le retour à 5 vivants est accepté
SCREEN_POST_ROUND_MAX_S = 25.0   # la fin de manche ne dure jamais plus
_stab: dict = {}


def _screen_stab_reset() -> None:
    _stab.clear()
    _stab.update(t=0.0, seen={}, score=None, alive=None, a_cand=[None, None], a_n=[0, 0],
                 reset_until=0.0, post_round=False, post_since=0.0,
                 credits=None, c_cand=None, ult=None, u_cand=None, u_total=None, t_cand=None, t_n=0,
                 viewer=None)


def _hold(out: dict, fixed: dict, field: str, raw, now: float) -> None:
    """Case illisible : garde la dernière valeur sûre quelques secondes."""
    seen = _stab["seen"].get(field)
    if _stab[field] is not None and seen is not None and now - seen <= SCREEN_HOLD_S:
        out[field] = copy.deepcopy(_stab[field])
        fixed[field] = raw


def _screen_stabilize(hud: dict, now: float) -> tuple[dict, dict]:
    """Filtre les lectures isolées. Renvoie (lecture stable, {champ: valeur lue écartée})."""
    s = _stab
    if not s or now - s["t"] > SCREEN_GAP_S:
        _screen_stab_reset()
    s["t"] = now
    out, fixed = dict(hud), {}
    shop = bool(hud.get("shop"))
    if shop:
        s["reset_until"] = max(s["reset_until"], now + 5.0)
    # Score lu à l'écran
    sc = hud.get("score")
    if sc and None not in sc:
        sc = [int(sc[0]), int(sc[1])]
        if s["score"] is not None and sum(sc) > sum(s["score"]):
            s.update(post_round=True, post_since=now, reset_until=now + SCREEN_RESET_WINDOW_S)
        s["score"] = sc
        s["seen"]["score"] = now
    else:
        _hold(out, fixed, "score", sc, now)
    # Joueurs en vie
    al = hud.get("alive")
    if al is None or None in al:
        _hold(out, fixed, "alive", al, now)
    else:
        if s["alive"] is None:
            s["alive"] = list(al)
        else:
            new = list(s["alive"])
            for i in (0, 1):
                v, c = int(al[i]), s["alive"][i]
                if v == c:
                    s["a_cand"][i], s["a_n"][i] = None, 0
                    continue
                if v > c and v == 5 and now <= s["reset_until"]:
                    new[i] = v                               # nouvelle manche
                    continue
                need = 2 if v < c else (3 if v == c + 1 else None)
                if need is None:
                    continue                                 # remontée impossible : faux portrait
                if s["a_cand"][i] == v:
                    s["a_n"][i] += 1
                else:
                    s["a_cand"][i], s["a_n"][i] = v, 1
                if s["a_n"][i] >= need:
                    new[i] = v
                    s["a_cand"][i], s["a_n"][i] = None, 0
            s["alive"] = new
        s["seen"]["alive"] = now
        out["alive"] = list(s["alive"])
        if list(al) != s["alive"]:
            fixed["alive"] = list(al)
    # Fin de la fin de manche : 5 contre 5 dans l'achat suivant (ou délai dépassé)
    t = hud.get("timer")
    if s["post_round"] and ((out.get("alive") == [5, 5] and (shop or (isinstance(t, int) and t >= 15)))
                            or now - s["post_since"] > SCREEN_POST_ROUND_MAX_S):
        s["post_round"] = False
    # Crédits
    cr = hud.get("credits")
    if cr is None:
        _hold(out, fixed, "credits", cr, now)
    else:
        if shop or s["credits"] is None or cr == s["credits"]:
            s["credits"], s["c_cand"] = cr, None
        elif cr < s["credits"] and now > s["reset_until"]:
            s["c_cand"] = None                               # baisse hors menu : chiffre mal lu
        elif s["c_cand"] == cr:
            s["credits"], s["c_cand"] = cr, None
        else:
            s["c_cand"] = cr
        s["seen"]["credits"] = now
        out["credits"] = s["credits"]
        if cr != s["credits"]:
            fixed["credits"] = cr
    # Ultime (le joueur regardé change quand on passe en spectateur)
    viewer = bool(hud.get("spectating"))
    if viewer != s["viewer"]:
        s.update(viewer=viewer, ult=None, u_cand=None, u_total=None, t_cand=None, t_n=0)
    u = hud.get("ult")
    if not u:
        if not shop:
            _hold(out, fixed, "ult", u, now)
    else:
        u = [int(u[0]), int(u[1])]
        ok = True
        if s["u_total"] is None or u[1] != s["u_total"]:
            s["t_n"] = s["t_n"] + 1 if s["t_cand"] == u[1] else 1
            s["t_cand"] = u[1]
            need = 2 if s["u_total"] is None else 6          # autre coéquipier regardé : 6 lectures
            if s["t_n"] >= need:
                s.update(u_total=u[1], ult=None, u_cand=None)
            else:
                ok = False
        if ok and s["ult"] is not None and 0 < u[0] < s["ult"][0]:
            ok = False                                       # l'ultime ne redescend qu'à 0
        if ok:
            if s["ult"] is None or u == s["ult"] or s["u_cand"] == u:
                s["ult"], s["u_cand"] = u, None
            else:
                s["u_cand"] = u
            s["seen"]["ult"] = now
        if s["ult"] is not None:
            out["ult"] = list(s["ult"])
        elif "ult" in out:
            out["ult"] = None
        if out.get("ult") != u:
            fixed["ult"] = u
    return out, fixed


def _screen_note(msg: str) -> None:
    """Journal de la lecture d'écran : une ligne seulement quand le message change."""
    if msg != _screen_rt["msg"]:
        _screen_rt["msg"] = msg
        print(f"[VALORANT] Lecture d'écran : {msg}")


def _screen_foreground() -> bool:
    """Vrai si la fenêtre active est Valorant (titre « VALORANT »), sans toucher au processus du jeu."""
    try:
        import ctypes
        u32 = ctypes.windll.user32
    except Exception:
        return False
    hwnd = u32.GetForegroundWindow()
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(128)
    u32.GetWindowTextW(hwnd, buf, 128)
    return buf.value.strip().upper() == "VALORANT"


def _screen_module():
    if _screen_rt["hud_mod"] is None and _screen_rt["import_error"] is None:
        try:
            import valo_hud
            _screen_rt["hud_mod"] = valo_hud
        except Exception as e:                       # numpy ou Pillow absents, fichier manquant…
            _screen_rt["import_error"] = f"valo_hud indisponible : {e}"
            _screen_note(f"coupée ({_screen_rt['import_error']})")
    return _screen_rt["hud_mod"]


def screen_round(score) -> int | None:
    """Numéro de la manche en cours d'après le score (0-0 → manche 1)."""
    if not score or None in score:
        return None
    return int(score[0]) + int(score[1]) + 1


def _screen_events_write(lines: list[dict]) -> None:
    """Ajoute des lignes au journal des événements."""
    if not lines or _state["live"].get("custom"):
        return
    try:
        if SCREEN_EVENTS_PATH.exists() and SCREEN_EVENTS_PATH.stat().st_size > SCREEN_EVENTS_MAX:
            os.replace(SCREEN_EVENTS_PATH, SCREEN_EVENTS_PATH.with_suffix(".jsonl.1"))
        with open(SCREEN_EVENTS_PATH, "a", encoding="utf-8") as f:
            for line in lines:
                f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    except Exception as e:
        _screen_note(f"journal des événements non écrit ({e})")


def _screen_event_lines(now: float, match_id, rnd, hud: dict | None, board: dict | None,
                        error: str | None) -> list[dict]:
    """Ce qui mérite une ligne de journal : un changement, pas une simple lecture."""
    ev = _screen_ev
    base = {"t": _dt.datetime.fromtimestamp(now).isoformat(timespec="milliseconds"),
            "match": match_id, "round": rnd}
    if error:
        out = [{**base, "type": "erreur", "error": error}] if error != ev["err"] else []
        ev["err"] = error
        return out
    ev["err"] = None
    out = []
    if hud is not None:
        key = json.dumps([match_id] + [hud.get(k) for k in _SCREEN_EVENT_KEYS], default=str)
        if key != ev["last"]:
            ev["last"] = key
            out.append({**base, "type": "hud", **{k: hud[k] for k in (
                "score", "score_riot", "timer", "spike", "alive", "shop", "spectating", "credits",
                "min_next", "health", "shield", "ammo", "reserve", "ult", "abilities", "charges", "ecarte") if k in hud}})
    if board is not None:
        key = json.dumps([match_id, rnd, board.get("allies"), board.get("enemies")], default=str)
        if key != ev["tab"]:
            ev["tab"] = key
            out.append({**base, "type": "tab", "allies": board.get("allies"),
                        "enemies": board.get("enemies"), "summary": board.get("summary")})
    return out


def _screen_apply(reading: dict, now: float, match_id=None) -> None:
    """Range une lecture de valo_hud dans _state['screen'] et note les changements au journal."""
    lines: list[dict] = []
    with _lock:
        _screen_apply_locked(reading, now, match_id, lines)
        events_on = bool(_cfg.get("screen_log", True))
    if events_on:
        _screen_events_write(lines)


def _screen_apply_locked(reading: dict, now: float, match_id, lines: list) -> None:
    """Partie de _screen_apply faite sous le verrou ; remplit `lines` pour le journal des événements."""
    scr = _state["screen"]
    if match_id != scr.get("match"):
        scr.update({"match": match_id, "round": None, "rounds": {}, "scoreboard": None, "killfeed": None, "kills": []})
        _screen_stab_reset()
        lines.append({"t": _dt.datetime.fromtimestamp(now).isoformat(timespec="milliseconds"),
                      "match": match_id, "type": "match"})
    scr["updated"] = now
    if not reading.get("ok"):
        scr.update({"active": False, "hud": None, "error": reading.get("error")})
        lines += _screen_event_lines(now, match_id, None, None, None, reading.get("error") or "?")
        return
    scr["active"], scr["error"] = True, None
    live = _state["live"]
    raw = {k: v for k, v in reading.items() if k not in ("ok", "scoreboard", "killfeed")}
    hud, fixed = _screen_stabilize(raw, now)
    sb = reading.get("scoreboard")
    scr["hud"] = hud
    riot = [live.get("score_ally"), live.get("score_enemy")]
    # Le score lu à l'écran change dès la fin de manche ; celui du client Riot 4 à 8 s plus tard.
    score = hud.get("score") if hud.get("score") and None not in hud["score"] else None
    if score is None or (None not in riot and sum(riot) > sum(score)):
        score = riot
    rnd = screen_round(score)
    if rnd is not None and _stab.get("post_round") and score is not riot:
        rnd -= 1                             # fin de manche : on parle encore de la manche finie
    scr["round"] = rnd
    scr["post_round"] = _stab["post_round"]
    if sb:
        mod = _screen_rt["hud_mod"]
        summ = mod.team_summary if mod is not None else None
        board = {"at": now, "round": rnd, "allies": sb[0], "enemies": sb[1]}
        if summ:
            board["summary"] = {"allies": summ(sb[0]), "enemies": summ(sb[1])}
        scr["scoreboard"] = board
        if rnd is not None and "summary" in board:
            # Dernier tableau vu à chaque manche : argent (ennemis : début de manche) et ultimes
            scr["rounds"][str(rnd)] = {"at": now, **board["summary"]}
            _screen_log_note(match_id, rnd, board["summary"], now)
    ev_hud = dict(hud, score_riot=riot) if None not in riot else dict(hud)
    if fixed:
        ev_hud["ecarte"] = fixed             # valeurs lues mais écartées par la stabilisation
    lines += _screen_event_lines(now, match_id, rnd, ev_hud, scr["scoreboard"] if sb else None, None)
    if reading.get("killfeed") is not None:
        _screen_killfeed_locked(reading["killfeed"], now, match_id, rnd, lines)


# Kill feed (valo_killfeed.py) : les lignes lues deviennent des éliminations (une ligne vue deux lectures de
# suite), gardées pour la partie dans _state["screen"]["kills"] (les alertes du dashboard les lisent) et
# notées au journal (type « kill »). 4 kills dans une manche : flash blanc des LED ; 5 (ace) : or.
SCREEN_KILLS_KEEP = 150
_kf_rt = {"suivi": None}


def _screen_killfeed_locked(kf: list, now: float, match_id, rnd, lines: list) -> None:
    mod = sys.modules.get("valo_killfeed")
    if mod is None:
        return
    if _kf_rt["suivi"] is None:
        _kf_rt["suivi"] = mod.Suivi()
    new = _kf_rt["suivi"].maj(kf, now, manche=rnd, match=match_id)
    scr = _state["screen"]
    scr["killfeed"] = [mod.public(l) for l in kf]
    if not new:
        return
    kills = scr.setdefault("kills", [])
    kills.extend(new)
    del kills[:-SCREEN_KILLS_KEEP]
    stamp = _dt.datetime.fromtimestamp(now).isoformat(timespec="milliseconds")
    for ev in new:
        lines.append({"t": stamp, "match": match_id, "round": rnd, "type": "kill",
                      **{k: v for k, v in ev.items() if k != "t"}})
        if ev.get("moi") == "tueur" and ev.get("serie") in (4, 5):
            led = sys.modules.get("led_fans")           # seulement si les LED tournent dans ce programme
            if led is not None and hasattr(led, "effet"):
                try:
                    led.effet("or" if ev["serie"] == 5 else "place")
                except Exception:
                    pass


def _screen_log_note(match_id, rnd: int, summary: dict, now: float) -> None:
    """Garde le premier et le dernier tableau Tab lus à la manche rnd (appelé sous _lock)."""
    if not match_id or rnd is None or _state["live"].get("custom"):
        return
    if not _screen_log["loaded"]:
        try:
            d = json.loads(SCREEN_LOG_PATH.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("matches"), dict):
                _screen_log["data"] = d
        except Exception:
            pass
        _screen_log["loaded"] = True
    m = _screen_log["data"]["matches"].setdefault(str(match_id), {"at": round(now), "rounds": {}})
    entry = {"at": round(now, 1), **summary}
    r = m["rounds"].setdefault(str(rnd), {"first": entry})
    r["last"] = entry
    _screen_log["dirty"] = True


def _screen_log_flush(now: float, force: bool = False) -> None:
    """Écrit le journal sur le disque, au plus toutes les 20 s (ou tout de suite si force)."""
    if not _screen_log["dirty"] or (not force and now - _screen_log["saved"] < 20.0):
        return
    with _lock:
        ms = _screen_log["data"]["matches"]
        for old in sorted(ms, key=lambda k: ms[k].get("at") or 0)[:max(0, len(ms) - SCREEN_LOG_KEEP)]:
            del ms[old]
        data = copy.deepcopy(_screen_log["data"])
        _screen_log["dirty"] = False
    _screen_log["saved"] = now
    try:
        _atomic_write_json(SCREEN_LOG_PATH, data)
    except Exception as e:
        _screen_note(f"journal des manches non écrit ({e})")


def screen_agents():
    """(slugs alliés, slugs ennemis) de la partie d'après le client Riot, pour que valo_hud
    sache quel agent est sur quelle ligne du tableau Tab. None pour une équipe incomplète."""
    with _lock:
        players = list(_state["live"].get("players") or [])
    out = []
    for team in ("ally", "enemy"):
        slugs = [agent_slug(p.get("agent")) for p in players if p.get("team") == team and p.get("agent")]
        out.append(slugs if len(slugs) == 5 and len(set(slugs)) == 5 else None)
    return tuple(out)


def screen_my_agent():
    """Slug de ton agent d'après le client Riot (pour le kill feed : tes lignes ont un cadre jaune), ou None."""
    with _lock:
        players = list(_state["live"].get("players") or [])
    for p in players:
        if p.get("self") and p.get("agent"):
            return agent_slug(p["agent"])
    return None


def screen_round_mode(live: dict) -> bool:
    """Partie à manches (le HUD lu par valo_hud) : pas deathmatch, team deathmatch, escarmouche…"""
    q = str(live.get("queue_id") or "").lower()
    if any(q.startswith(x) for x in _NON_STANDARD):
        return False
    a, b = live.get("score_ally"), live.get("score_enemy")
    return not (a is not None and b is not None and max(a, b) > 25)   # scores de kills : pas des manches


def _screen_wanted() -> bool:
    with _lock:
        if not (_cfg.get("enabled", True) and _cfg.get("screen_read", True)):
            return False
        live = _state["live"]
        return _live_is_fresh(live) and live.get("state") == "INGAME" and screen_round_mode(live)


def _screen_release() -> None:
    cap = _screen_rt["cap"]
    _screen_rt["cap"] = None
    if cap is not None:
        try:
            cap.close()
        except Exception:
            pass


def _screen_step(now: float | None = None) -> float:
    """Une itération du fil de lecture. Retourne le temps d'attente avant la suivante."""
    now = time.time() if now is None else now
    if _fake["on"]:
        return 1.0                       # fausse partie : l'écran simulé est écrit par _fake_loop
    if not (_screen_wanted() and _screen_foreground()):
        with _lock:
            _state["screen"]["active"] = False
        _screen_log_flush(now, force=True)
        if _screen_rt["cap"] is not None and now - _screen_rt["idle_since"] > SCREEN_RELEASE_S:
            _screen_release()
        return 1.0
    _screen_rt["idle_since"] = now
    mod = _screen_module()
    if mod is None:
        with _lock:
            _state["screen"].update({"active": False, "error": _screen_rt["import_error"]})
        return 30.0
    try:
        if _screen_rt["cap"] is None:
            _screen_rt["cap"] = mod.Capturer()
            _screen_note(f"capture {_screen_rt['cap'].name}")
        frame = _screen_rt["cap"].grab()
        if frame is None:
            return SCREEN_PERIOD
        if getattr(mod, "READS_KILLFEED", False):
            reading = mod.read_frame(frame, agents=screen_agents(), moi=screen_my_agent())
        elif getattr(mod, "READS_AGENTS", False):
            reading = mod.read_frame(frame, agents=screen_agents())
        else:
            reading = mod.read_frame(frame)
    except Exception as e:
        _screen_note(f"échec ({e})")
        with _lock:
            _state["screen"].update({"active": False, "error": str(e)[:200]})
        _screen_release()
        return 5.0
    _screen_apply(reading, now, _glz.get("core_match"))
    _screen_log_flush(now)
    return SCREEN_PERIOD


def _screen_loop() -> None:
    while not _stop.is_set():
        try:
            wait = _screen_step()
        except Exception as e:                       # ne jamais tuer le fil
            _screen_note(f"erreur ({e})")
            wait = 5.0
        _stop.wait(wait)
    _screen_log_flush(time.time(), force=True)
    _screen_release()


def screen_snapshot() -> dict:
    """État léger de la lecture d'écran, pour un rafraîchissement fréquent."""
    with _lock:
        snap = copy.deepcopy(_state["screen"])
    snap["fresh"] = bool(snap.get("active")) and time.time() - float(snap.get("updated") or 0) < 3.0
    return snap


def start() -> None:
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _load_config()
    _load_cache()
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="valorant_source")
    _thread.start()
    global _screen_thread
    if _screen_thread is None or not _screen_thread.is_alive():
        _screen_thread = threading.Thread(target=_screen_loop, daemon=True, name="valorant_screen")
        _screen_thread.start()
    print("[VALORANT] Source démarrée")


def stop() -> None:
    _stop.set()
    _wake.set()


def refresh_now() -> None:
    with _lock:
        _state["henrik"]["next"] = 0.0
        if isinstance(_state.get("stats"), dict):
            _state["stats"]["updated"] = 0.0          # « Actualiser » recalcule aussi les stats
    _wake.set()


def set_panel(mode: str) -> bool:
    """Change la place de Valorant dans la cascade du panel et l'enregistre."""
    global _cfg_mtime
    if mode not in PANEL_MODES:
        return False
    with _lock:
        _cfg["panel"] = mode
        cfg = dict(_cfg)
    try:
        current = {}
        if CONFIG_PATH.exists():
            current = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        current.update({"panel": mode})
        for k, v in cfg.items():
            current.setdefault(k, v)
        _atomic_write_json(CONFIG_PATH, current)
        _cfg_mtime = CONFIG_PATH.stat().st_mtime
    except Exception as e:
        print(f"[VALORANT] Réglage panel non enregistré : {e}")
    return True


# Valorant simulé à la main (Ctrl+Alt+V dans launcher.py) : jeu fermé, tout se passe comme si
# Valorant était ouvert dans les menus (écran du boîtier, dashboard en mode Valo, stats).
# Rang, RR et derniers matchs viennent du cache, rafraîchis par HenrikDev. Si le jeu est
# vraiment ouvert, ce sont ses vraies données qui s'affichent. Pas enregistré au redémarrage.
_forced = {"on": False}


def forced() -> bool:
    """Valorant simulé : menus (Ctrl+Alt+V) ou fausse partie (Ctrl+Alt+G). Son écran passe devant tout."""
    return _forced["on"] or _fake["on"]


def toggle_forced() -> bool:
    """Active ou coupe la simulation « Valorant ouvert dans les menus ». Retourne le nouvel état."""
    with _lock:
        _forced["on"] = not _forced["on"]
        on = _forced["on"]
    if on:
        if _thread is None:
            start()
        refresh_now()          # rang et matchs frais si le dernier passage date un peu
    print(f"[VALORANT] Simulation menus : {'oui' if on else 'non'}")
    return on


# Fausse partie compétitive (Ctrl+Alt+G dans launcher.py) : image figée du dernier match classé
# terminé, tout au maximum (valorant_fake.py). Pas de chrono, rien ne bouge. Le client Riot et la
# lecture d'écran sont mis de côté. Rien n'est enregistré : pas de récap, pas d'alerte au journal,
# pas d'humeur. Second appui : retour à la normale.
_fake = {"on": False, "scenario": None, "t0": 0.0, "gen": 0}
FAKE_TICK = 0.5


def fake_game() -> bool:
    return _fake["on"]


def _fake_stop() -> None:
    with _lock:
        _state["screen"].update({"active": False, "hud": None, "scoreboard": None, "match": None,
                                 "round": None, "post_round": False, "killfeed": None, "kills": []})
    _set_live_off()                      # le vrai client reprend au tour suivant
    _wake.set()


def _fake_loop(gen: int) -> None:
    while not _stop.is_set() and _fake["on"] and _fake["gen"] == gen:
        frame = _fake["scenario"].at(time.time())   # même image, « updated » à jour
        with _lock:
            if not _fake["on"] or _fake["gen"] != gen:
                return
            _state["live"].update(frame["live"])
            _state["screen"].update(frame["screen"])
        _stop.wait(FAKE_TICK)


def toggle_fake() -> bool:
    """Lance ou arrête la fausse partie compétitive. Retourne le nouvel état."""
    import valorant_fake
    with _lock:
        _fake["on"] = not _fake["on"]
        _fake["gen"] += 1
        on, gen = _fake["on"], _fake["gen"]
    if not on:
        print("[VALORANT] Fausse partie : arrêtée")
        _fake_stop()
        return False
    if _thread is None:
        start()
    with _lock:
        recap = copy.deepcopy(_state.get("recap_comp") or _state.get("recap"))
        rank = _state.get("rank") or {}
    try:
        sc = valorant_fake.Scenario(recap, tier_id=rank.get("tier_id"))
    except ValueError:
        with _lock:
            _fake["on"] = False
        print("[VALORANT] Fausse partie : pas de dernier match en mémoire (récap vide)")
        return False
    _fake.update(scenario=sc, t0=time.time())
    a, e = sc.score
    print(f"[VALORANT] Fausse partie : {sc.map}, {sc.agent}, {a}-{e} (dernier match, tout au max)")
    threading.Thread(target=_fake_loop, args=(gen,), name="valorant-fake", daemon=True).start()
    _wake.set()
    return True


def _live_is_fresh(live: dict) -> bool:
    return bool(live.get("running")) and time.time() - float(live.get("updated") or 0) < _LIVE_STALE_S


def dashboard_running() -> bool:
    """Whether the dashboard should use its Valorant theme, including simulation."""
    with _lock:
        return _forced["on"] or _live_is_fresh(_state["live"])


def panel_mode() -> str | None:
    """Ce que le panel peut afficher : 'live' (sélection d'agent / partie), 'menu' (jeu ouvert), None."""
    if _thread is None:
        start()
    with _lock:
        live = _state["live"]
        if _forced["on"] and not _live_is_fresh(live):
            return "menu"                  # simulation : jeu fermé, on fait comme s'il était dans les menus
        if not _cfg.get("enabled", True) or _cfg.get("panel") == "off":
            return None
        if not _live_is_fresh(live):
            return None
        return "live" if live.get("state") in ("PREGAME", "INGAME") else "menu"


def panel_priority() -> str:
    with _lock:
        p = _cfg.get("panel", "after_lyrics")
    return p if p in PANEL_MODES else "after_lyrics"


_PANEL_KEYS = ("account", "live", "rank", "matches", "henrik", "screen")


def _snap(keys=None) -> dict:
    if _thread is None:
        start()
    with _lock:
        snap = copy.deepcopy(_state if keys is None else {k: _state[k] for k in keys})
        snap["enabled"] = bool(_cfg.get("enabled", True))
        snap["panel"] = _cfg.get("panel", "after_lyrics")
        snap["configured"] = bool(_api_key())
    snap["live"]["running"] = _live_is_fresh(snap["live"])
    snap["live"]["simulated"] = False
    snap["live"]["fake_game"] = _fake["on"]
    if not snap["live"]["running"]:
        snap["live"]["state"] = None
        if _forced["on"]:
            # Simulation (Ctrl+Alt+V) : jeu fermé, présenté comme ouvert dans les menus
            snap["live"].update({"running": True, "state": "MENUS", "simulated": True})
    # Sans HenrikDev, on garde au moins le rang vu dans la présence locale (sans RR)
    if snap["rank"] is None and snap["live"].get("tier_id"):
        name, color = tier_info(snap["live"]["tier_id"])
        snap["rank"] = {"tier_id": snap["live"]["tier_id"], "tier": name, "color": color,
                        "rr": None, "last_change": None, "source": "local"}
    return snap


def panel_snapshot() -> dict:
    """Ce que dessine le panel du boîtier, sans les stats ni les récaps (bien plus léger)."""
    return _snap(_PANEL_KEYS)


_model_cache = {"mtime": None, "data": None}


def win_model() -> dict | None:
    """Réglage des chances de victoire écrit par valorant_calibrate.py (relu s'il change), ou None."""
    try:
        mt = MODEL_PATH.stat().st_mtime
    except OSError:
        _model_cache.update({"mtime": None, "data": None})
        return None
    if mt != _model_cache["mtime"]:
        try:
            d = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
            _model_cache["data"] = d if isinstance(d, dict) and isinstance(d.get("next"), dict) else None
        except Exception as e:
            _note(f"réglage des chances illisible ({e})")
            _model_cache["data"] = None
        _model_cache["mtime"] = mt
    return _model_cache["data"]


def alert_context() -> dict:
    """Partie en cours au moment d'une alerte (pour alerts_log.jsonl) : match, manche, map, agent."""
    with _lock:
        scr, live = _state["screen"], _state["live"]
        in_game = live.get("state") == "INGAME"
        return {"match": scr.get("match") if in_game else None,
                "round": scr.get("round") if in_game else None,
                "map": live.get("map") or None, "agent": live.get("agent") or None,
                **({"custom": True} if in_game and (live.get("custom") or _fake["on"]) else {})}


def clutch_is_current(context: dict, now: float) -> bool:
    """Le boîtier vérifie que la manche du clutch est encore en cours."""
    with _lock:
        scr, live = _state["screen"], _state["live"]
        rnd = context.get("round")
        if (live.get("state") != "INGAME" or not scr.get("active") or scr.get("post_round")
                or not context.get("match") or context["match"] != scr.get("match")
                or rnd is None or rnd != scr.get("round") or now - scr.get("updated", 0) >= 3):
            return False
        hud = scr.get("hud") or {}
        score = [live.get("score_ally"), live.get("score_enemy")]
        screen_score = hud.get("score")
        return (None not in score and sum(score) == rnd - 1 and not hud.get("shop")
                and hud.get("spectating") is not True
                and (not screen_score or None in screen_score or list(screen_score) == score))


def snapshot() -> dict:
    snap = _snap()
    snap["model"] = win_model()
    try:
        snap["select"] = _select_report(snap["live"]) if snap["live"]["running"] else None
    except Exception as e:
        snap["select"] = None
        _note(f"bilan de map indisponible ({e})")
    try:
        snap["today"] = _today()
    except Exception as e:
        snap["today"] = None
        _note(f"bilan du jour indisponible ({e})")
    snap["kd_trend"] = copy.deepcopy(_today_cache.get("kd"))
    return snap
