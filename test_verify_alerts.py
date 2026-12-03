"""verify_alerts : alertes comparées à la lecture de l'écran, sur des journaux inventés."""
import unittest

import verify_alerts as va


def hud(t, rnd, alive, score, **kw):
    return {"t": f"2026-12-01T20:{t}", "type": "hud", "match": "m1", "round": rnd, "alive": alive,
            "score": score, "score_riot": score, **kw}


SCREEN = [
    # manche 5 (score 2-2) : 2 contre 4, puis gagnée ; l'écran de fin lit 0 contre 2 (ne doit pas compter)
    hud("30:00.0", 5, [5, 5], [2, 2], timer=90),
    hud("30:20.0", 5, [2, 4], [2, 2], timer=60),
    hud("30:40.0", 5, [1, 0], [3, 2], timer=20),
    hud("30:41.0", 5, [0, 2], [3, 2]),
    # manche 6 (score 3-2) : 1 contre 2, perdue
    hud("31:00.0", 6, [5, 5], [3, 2], timer=95),
    hud("31:30.0", 6, [1, 2], [3, 2], timer=30),
    hud("31:50.0", 7, [5, 5], [3, 3], shop=True),
]


def alert(t, rnd, label, kind, text):
    return {"t": f"2026-12-01T20:{t}", "match": "m1", "round": rnd, "map": "Bind", "label": label, "kind": kind, "text": text}


class VerifyTests(unittest.TestCase):
    def test_rounds(self):
        R = va.rounds_from_screen(SCREEN)["m1"]
        self.assertTrue(R[5]["won"])
        self.assertNotIn([0, 2], R[5]["alive"])            # lu après le changement de score : ignoré
        self.assertFalse(R[6]["won"])

    def test_true_false_and_duplicates(self):
        alerts = [
            alert("30:45", 6, "Retournement", "good", "En infériorité 2 contre 4, et pourtant."),
            alert("30:46", 6, "Retournement", "good", "Manche gagnée à 0 contre 2. Personne n'y croyait."),
            alert("31:31", 6, "Clutch en cours", "epic", "1 contre 2. Aucune pression."),
            alert("31:52", 7, "Clutch", "bad", "1v2 perdu."),
            alert("31:53", 7, "Clutch", "bad", "1v2 perdu."),
            alert("31:54", 7, "Note D", "bad", "Note D."),
        ]
        out = va.verify(alerts, SCREEN)
        self.assertIn("FAUSSE", out)
        self.assertIn("0 contre 2", out.split("FAUSSE")[1])
        self.assertIn("4 justes, 1 fausses", out)            # 2 contre 4, clutch en cours, clutch perdu x2
        self.assertIn("DOUBLON x2", out)
        self.assertIn("1 pas vérifiables", out)

    def test_previous_round_cannot_make_current_round_alert_true(self):
        items = [alert("31:51", 6, "Retournement", "good", "On gagne à 2 contre 4 !")]
        out = va.verify(items, SCREEN, show_ok=True)
        self.assertIn("FAUSSE      20:31:51 manche 6", out)
        self.assertIn("0 justes, 1 fausses", out)

    def test_live_clutch_only_uses_current_round(self):
        items = [alert("31:52", 7, "Clutch en cours", "epic", "1 contre 2 !")]
        out = va.verify(items, SCREEN)
        self.assertIn("0 justes, 1 fausses", out)

    def test_live_clutch_after_round_end_is_false_even_if_situation_was_seen(self):
        items = [alert("31:52", 6, "Clutch en cours", "epic", "1 contre 2 !")]
        self.assertIn("0 justes, 1 fausses", va.verify(items, SCREEN))

    def test_throw_requires_the_announced_advantage_with_both_teams_alive(self):
        round_data = {"alive": [[3, 0], [5, 2]], "won": False}
        self.assertTrue(va._check("Avantage gâché", "bad", "5v2 et pourtant perdue.", round_data))
        self.assertFalse(va._check("Avantage gâché", "bad", "3v0 et pourtant perdue.", round_data))

    def test_duplicates_only_within_60_seconds_even_in_unordered_log(self):
        items = [alert(at, 5, "Info", "good", "Même remarque.") for at in
                 ("32:10", "30:10", "31:09.999", "32:09.999", "34:00")]
        out = va.verify(items, SCREEN)
        self.assertEqual(out.count("DOUBLON x2"), 2)
        self.assertIn("2 en double", out)
        self.assertIn("Une seule page", out)

    def test_fast_round_without_timer_is_uncertain(self):
        round_data = {"alive": [], "won": True, "timer": None}
        self.assertIsNone(va._check("Éclair", "good", "Manche éclair", round_data))
        self.assertIs(va._check("Éclair", "good", "Manche éclair", dict(round_data, timer=69)), False)
        self.assertIs(va._check("Éclair", "good", "Manche éclair", dict(round_data, timer=70)), True)


if __name__ == "__main__":
    unittest.main()
