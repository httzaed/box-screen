from datetime import datetime
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import phospho_humeur as humeur


def at(hour, minute=0, day=3):
    return datetime(2026, 12, day, hour, minute).timestamp()


class Humeur(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = tmp / "humeur.json"
        self.mood = humeur.Mood(self.path)

    def test_dance_improves_mood_and_shares_cooldown_across_renderers(self):
        now = at(12)
        self.assertTrue(self.mood.record("danse", now))
        self.assertEqual(self.mood.snapshot(now)["score"], 56)
        another_renderer = humeur.Mood(self.path)
        self.assertFalse(another_renderer.record("danse", now + 899))
        self.assertTrue(another_renderer.record("danse", now + 900))
        self.assertIn("une danse", another_renderer.snapshot(now + 900)["raisons"])

    def test_derivation_vers_normal_et_report_a_cinq_heures(self):
        self.mood.record("montee", at(3, 0))
        self.assertEqual(self.mood.snapshot(at(4))["score"], 67)
        self.assertEqual(humeur.day_at(at(4)), "2026-12-02")
        self.assertEqual(humeur.day_at(at(5)), "2026-12-03")
        self.assertEqual(self.mood.snapshot(at(5))["score"], 57)
        self.assertAlmostEqual(self.mood.data["score"], 56.8)
        self.assertEqual(self.mood.snapshot(at(5, day=6))["score"], 55)

    def test_limites_et_rechargement(self):
        now = at(12)
        for i in range(7):
            self.mood.record("defaite", now, key=str(i))
        self.assertEqual(self.mood.snapshot(now), {"score": 37, "niveau": "maussade", "raisons": ["une défaite"]})
        for i in range(7):
            self.mood.record("caresse", now + i * 20)
        self.assertFalse(self.mood.record("caresse", now + 141))
        saved = humeur.Mood(self.path)
        self.assertEqual(saved.snapshot(now + 141)["score"], 47)
        self.assertEqual(saved.snapshot(now + 141)["niveau"], "normal")

    def test_log_seulement_quand_l_humeur_change(self):
        now = at(12)
        with patch("builtins.print") as log:
            self.mood.record("victoire", now, "une victoire sur Ascent", key="un")
            self.mood.record("victoire", now, "une victoire sur Ascent", key="un")
            self.mood.record("defaite", now, key="deux")
            self.mood.snapshot(now + 3600)
        self.assertEqual([call.args[0] for call in log.call_args_list], [
            "[PHOSPHO] mood +8 · normal · 63/100 · une victoire sur Ascent",
            "[PHOSPHO] mood -6 · normal · 57/100 · une défaite",
        ])

    def test_log_humeur_initiale_et_retour_au_calme(self):
        now = at(12)
        with patch("builtins.print") as log:
            self.mood.observe(now, [], {}, None, False, False, False)
            self.mood.record("montee", now)
            self.mood.observe(now + 4 * 3600, [], {}, None, False, False, False)
            self.mood.observe(now + 4 * 3600 + 15, [], {}, None, False, False, False)
        self.assertEqual([call.args[0] for call in log.call_args_list], [
            "[PHOSPHO] mood normal · 55/100",
            "[PHOSPHO] mood +15 · content · 70/100 · une montée de rang",
            "[PHOSPHO] mood normal · 58/100",
        ])

    def test_snapshot_ne_perd_pas_les_points_entre_deux_lectures(self):
        now = at(12)
        self.assertTrue(self.mood.record("caresse", now))
        self.assertFalse(self.mood.record("caresse", now + 19))
        for i in range(20):
            self.mood.snapshot(now + i)
        self.assertTrue(self.mood.record("caresse", now + 20))
        self.assertEqual(self.mood.snapshot(now + 20)["score"], 59)

    def test_match_rang_ace_et_clutch_sont_comptes_une_fois(self):
        now = at(17)
        match = {"match_id": "un", "map": "Ascent", "mode": "Compétition", "result": "win",
                 "started_at": datetime.fromtimestamp(at(16)).isoformat()}
        recap = {"match_id": "un", "duration_s": 3600, "me": {"multis": {"ACE": 1}, "clutches": [{"round": 8}]}}
        self.mood.observe(now - 3600, [], {"tier_id": 11}, None, False, False, True)
        self.mood.observe(now, [match], {"tier_id": 12, "tier": "Or 1"}, recap, True, False, True)
        self.assertEqual(self.mood.snapshot(now)["score"], 55)
        self.mood.observe(now, [match], {"tier_id": 12, "tier": "Or 1"}, recap, False, False, True)
        self.assertEqual(self.mood.snapshot(now, summary=True)["victoires"], 1)
        self.assertEqual(self.mood.snapshot(now)["score"], 88)
        restarted = humeur.Mood(self.path)
        restarted.observe(now + 10, [match], {"tier_id": 12}, recap, False, False, True)
        self.assertEqual(restarted.snapshot(now + 10)["score"], 88)
        self.assertEqual(len(restarted.data["events"]), 4)

    def test_victoire_et_defaite_comptent_seulement_en_competition(self):
        now = at(17)
        start = datetime.fromtimestamp(at(16)).isoformat()
        matches = [{"match_id": "a", "mode": "Non classé", "result": "win", "started_at": start},
                   {"match_id": "b", "mode": "Escarmouche", "result": "loss", "started_at": start},
                   {"match_id": "c", "mode": "Swiftplay", "result": "loss", "started_at": start}]
        self.mood.observe(now, matches, {}, None, False, False, True)
        events = [row["event"] for row in self.mood.data["events"]]
        self.assertNotIn("victoire", events)
        self.assertNotIn("defaite", events)
        self.mood.observe(now, [{"match_id": "d", "mode": "Compétition", "result": "loss", "started_at": start}],
                          {}, None, False, False, True)
        self.assertIn("defaite", [row["event"] for row in self.mood.data["events"]])

    def test_pc_et_jeu_sont_limites(self):
        now = at(1)
        self.mood.observe(now, [], {}, None, True, True, False)
        self.mood.observe(now + 1, [], {}, None, True, True, True)
        self.mood.observe(now + 20, [], {}, None, True, True, True)
        for elapsed in range(300, 7501, 300):
            self.mood.observe(now + elapsed, [], {}, None, True, True, True)
        events = [row["event"] for row in self.mood.data["events"]]
        self.assertEqual(events.count("jeu_long"), 1)
        self.assertEqual(events.count("chaleur"), 1)
        self.assertEqual(events.count("nuit"), 3)

    def test_la_vitesse_reste_normale_pendant_la_selection(self):
        with patch.object(humeur, "snapshot", return_value={"niveau": "rayonnant"}), \
                patch.object(humeur, "in_game", return_value=False) as game:
            self.assertEqual(humeur.voice_speed(), 0.92)
            game.return_value = True
            self.assertEqual(humeur.voice_speed(), 1.0)


if __name__ == "__main__":
    unittest.main()
