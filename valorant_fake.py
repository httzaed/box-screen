"""Fausse partie compétitive (Ctrl+Alt+G dans launcher.py).

Sert à voir tout ce qui réagit à une partie classée sans lancer Valorant : écran du boîtier,
dashboard En partie, micro de Phospho coupé, etc.

Image figée, sans chrono : les données du dernier match terminé (le récap : map, les 10 agents,
score final, K/D/A, ton arme), avec tout au maximum : 5 contre 5 en vie, vie 100, bouclier 50,
chargeur plein, 9 000 crédits, ultimes prêts pour les 10, toutes les compétences prêtes (charges comprises).

Rien n'est écrit nulle part : valorant_source marque la partie comme personnalisée pour les
journaux (alertes, lecture d'écran, humeur), comme une vraie partie perso.
"""
from __future__ import annotations

CREDITS_MAX = 9000
ULT_MAX = 8
# Chargeur, réserve de chaque arme (plein)
AMMO = {"Classic": (12, 36), "Shorty": (2, 10), "Frenzy": (13, 39), "Ghost": (15, 45), "Sheriff": (6, 24),
        "Stinger": (20, 60), "Spectre": (30, 90), "Bucky": (5, 10), "Judge": (7, 21), "Bulldog": (24, 72),
        "Guardian": (12, 36), "Phantom": (30, 90), "Vandal": (25, 75), "Marshal": (5, 10), "Outlaw": (2, 10),
        "Operator": (5, 10), "Ares": (50, 100), "Odin": (100, 200)}
AMMO_DEFAULT = AMMO["Vandal"]
SMOKES_X2 = ("Miks", "Omen", "Brimstone", "Clove", "Astra", "Harbor", "Viper")   # signature à 2 charges
_QUEUE_OF = {"Compétition": "competitive", "Non classé": "unrated", "Swiftplay": "swiftplay", "Premier": "premier"}


def start_side(recap: dict) -> str:
    """Côté de départ d'après la première manche : l'équipe qui pose la spike attaque."""
    players = recap.get("players") or []
    rounds = recap.get("rounds") or []
    if not rounds:
        return ""
    r1 = rounds[0]
    for key, attack in (("plant", True), ("defuse", False)):
        p = (r1.get(key) or {}).get("p")
        if isinstance(p, int) and 0 <= p < len(players):
            ally = players[p].get("team") == "ally"
            return "attack" if ally == attack else "defense"
    return ""


def my_weapon(recap: dict) -> str:
    for r in reversed(recap.get("rounds") or []):
        if r.get("weapon") in AMMO:
            return r["weapon"]
    return "Vandal"


class Scenario:
    """Une partie figée, construite depuis un récap (valorant_source._state['recap'])."""

    def __init__(self, recap: dict, tier_id=None):
        if not recap or not recap.get("players"):
            raise ValueError("pas de dernier match")
        self.recap = recap
        self.map = recap.get("map") or ""
        self.mode = recap.get("mode") or "Compétition"
        self.queue_id = _QUEUE_OF.get(self.mode, "competitive")
        players = recap["players"]
        me = next((p for p in players if p.get("self")), players[0])
        self.agent = me.get("agent") or recap.get("agent") or ""
        self.tier_id = me.get("tier_id") if me.get("tier_id") is not None else tier_id
        self.score = (int(recap.get("rounds_won") or 0), int(recap.get("rounds_lost") or 0))
        self.side = start_side(recap)
        self.weapon = my_weapon(recap)
        self.allies = [p for p in players if p.get("team") == "ally"]
        self.enemies = [p for p in players if p.get("team") != "ally"]
        self.party = sum(1 for p in self.allies if p.get("party") or p.get("self")) or 1

    def players(self):
        return [{"team": "ally" if p.get("team") == "ally" else "enemy", "agent": p.get("agent") or "",
                 "self": bool(p.get("self")), "party": bool(p.get("party")), "level": None}
                for p in self.allies + self.enemies]

    def _board(self, team):
        return [{"agent": p.get("agent") or "", "me": bool(p.get("self")), "k": p.get("kills"),
                 "d": p.get("deaths"), "a": p.get("assists"), "ult": "ready", "credits": CREDITS_MAX}
                for p in team]

    def at(self, now: float) -> dict:
        """{'live': …, 'screen': …} : toujours la même image (seul « updated » change)."""
        a, e = self.score
        mag, reserve = AMMO.get(self.weapon, AMMO_DEFAULT)
        live = {"running": True, "state": "INGAME", "map": self.map, "mode": self.mode,
                "queue_id": self.queue_id, "custom": False, "ranked": self.queue_id == "competitive",
                "party_size": self.party, "tier_id": self.tier_id, "side": self.side, "match_id": "simulation",
                "score_ally": a, "score_enemy": e, "agent": self.agent, "agent_state": "ingame",
                "team": [], "players": self.players(), "phase_end": None, "enemy_locks": None,
                "enemy_size": None, "duration_s": self.recap.get("duration_s"), "updated": now}
        hud = {"score": [a, e], "alive": [5, 5], "spike": False, "shop": False, "spectating": False,
               "timer": None, "health": 100, "shield": 50, "ammo": mag, "reserve": reserve,
               "credits": CREDITS_MAX, "ult": [ULT_MAX, ULT_MAX], "min_next": None,
               "abilities": {"Q": True, "E": True, "C": True, "X": True},
               "charges": {"Q": 1, "E": 1, "C": 2 if self.agent in SMOKES_X2 else 1, "X": 1}}
        screen = {"active": True, "updated": now, "error": None, "hud": hud, "match": "simulation",
                  "round": a + e + 1, "post_round": False,
                  "scoreboard": {"at": now, "round": a + e + 1,
                                 "allies": self._board(self.allies), "enemies": self._board(self.enemies)}}
        return {"live": live, "screen": screen}
