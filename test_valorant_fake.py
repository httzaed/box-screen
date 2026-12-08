import unittest

import valorant_fake as vf


def _recap():
    players = [{"team": "ally", "agent": "Miks", "self": True, "party": False, "kills": 28, "deaths": 18,
                "assists": 9, "tier_id": 12}]
    players += [{"team": "ally", "agent": a, "self": False, "party": False, "kills": 10, "deaths": 15, "assists": 4}
                for a in ("Jett", "Omen", "Sova", "Killjoy")]
    players += [{"team": "enemy", "agent": a, "self": False, "party": False, "kills": 15, "deaths": 16, "assists": 3}
                for a in ("Reyna", "Viper", "Fade", "Cypher", "Raze")]
    # manche 1 : spike posée par le joueur 6 (un ennemi) → on a commencé en défense
    rounds = [{"n": 1, "win": True, "weapon": "Classic", "plant": {"p": 6}, "defuse": {"p": 3}},
              {"n": 2, "win": False, "weapon": "Phantom"}]
    return {"map": "Haven", "mode": "Compétition", "agent": "Miks", "rounds_won": 14, "rounds_lost": 12,
            "duration_s": 2950, "players": players, "rounds": rounds}


class ScenarioTest(unittest.TestCase):
    def setUp(self):
        self.sc = vf.Scenario(_recap(), tier_id=5)

    def test_last_match_data(self):
        live = self.sc.at(1000.0)["live"]
        self.assertEqual((live["map"], live["agent"], live["state"]), ("Haven", "Miks", "INGAME"))
        self.assertEqual((live["score_ally"], live["score_enemy"]), (14, 12))
        self.assertTrue(live["ranked"])
        self.assertEqual(live["queue_id"], "competitive")
        self.assertEqual(live["side"], "defense")
        self.assertEqual(live["tier_id"], 12)
        self.assertEqual(len(live["players"]), 10)
        self.assertEqual(live["duration_s"], 2950)

    def test_everything_full_and_no_timer(self):
        scr = self.sc.at(1000.0)["screen"]
        hud = scr["hud"]
        self.assertIsNone(hud["timer"])
        self.assertFalse(hud["spike"] or hud["shop"] or hud["spectating"])
        self.assertEqual(hud["alive"], [5, 5])
        self.assertEqual((hud["health"], hud["shield"]), (100, 50))
        self.assertEqual((hud["ammo"], hud["reserve"]), vf.AMMO["Phantom"])   # arme de la dernière manche
        self.assertEqual(hud["ult"][0], hud["ult"][1])
        self.assertTrue(all(hud["abilities"].values()))
        board = scr["scoreboard"]
        self.assertEqual(board["round"], 27)
        for p in board["allies"] + board["enemies"]:
            self.assertEqual((p["ult"], p["credits"]), ("ready", vf.CREDITS_MAX))
        self.assertEqual(sum(p["me"] for p in board["allies"]), 1)
        self.assertEqual(board["allies"][0]["k"], 28)

    def test_frozen(self):
        a, b = self.sc.at(1.0), self.sc.at(500.0)
        for f in (a, b):
            f["live"].pop("updated"); f["screen"].pop("updated"); f["screen"]["scoreboard"].pop("at")
        self.assertEqual(a, b)

    def test_no_recap(self):
        with self.assertRaises(ValueError):
            vf.Scenario(None)


if __name__ == "__main__":
    unittest.main()
