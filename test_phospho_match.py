"""Le résultat du match à voix haute (phospho_match.py)."""
import random
import unittest
from datetime import datetime, timezone

import phospho_match as pm

NOW = datetime(2026, 12, 14, 21, 0, tzinfo=timezone.utc).timestamp()


def recap(result="win", mode="Compétition", mid="m1", fini_il_y_a=60, rr=None, rw=13, rl=9):
    debut = datetime.fromtimestamp(NOW - fini_il_y_a - 1800, timezone.utc).isoformat().replace("+00:00", "Z")
    r = {"match_id": mid, "started_at": debut, "duration_s": 1800, "result": result, "mode": mode, "map": "Ascent",
         "agent": "Clove", "rounds_won": rw, "rounds_lost": rl, "me": {"kills": 21, "deaths": 14}}
    if rr is not None:
        r["rr"] = rr
    return r


class Phrase(unittest.TestCase):
    def setUp(self):
        self.rng = random.Random(1)

    def test_victoire_excitee_defaite_calme(self):
        texte, humeur, _ = pm.phrase(recap("win", mode="Non classé"), [], self.rng)
        self.assertEqual(humeur, "excite")
        self.assertIn("13 à 9", texte)
        texte, humeur, _ = pm.phrase(recap("loss", mode="Non classé", rw=9, rl=13), [], self.rng)
        self.assertEqual(humeur, "calme")
        self.assertIn("9 à 13", texte)

    def test_trois_defaites_de_suite_agace(self):
        matches = [{"match_id": "m1", "result": "loss"}, {"match_id": "m0", "result": "loss"},
                   {"match_id": "mz", "mode": "Deathmatch", "result": "win"},          # sauté
                   {"match_id": "my", "result": "loss"}, {"match_id": "mx", "result": "win"}]
        texte, humeur, _ = pm.phrase(recap("loss", mode="Non classé"), matches, self.rng)
        self.assertEqual(humeur, "agace")
        self.assertIn("3", texte)
        self.assertEqual(pm.serie([{"match_id": "m0", "result": "loss"}], "m1", "loss"), 2)   # pas encore listé

    def test_rr_et_montee_de_rang_en_competitive(self):
        rr = {"earned": 18, "move": "up", "tier": "Platine 1"}
        texte, humeur, _ = pm.phrase(recap("win", rr=rr), [], self.rng)
        self.assertIn("18 RR", texte)
        self.assertIn("Platine 1", texte)
        self.assertEqual(humeur, "excite")
        texte, humeur, _ = pm.phrase(recap("loss", rr={"earned": -15, "move": "down", "tier": "Or 3"}), [], self.rng)
        self.assertIn("15 RR", texte)
        self.assertNotIn("-15", texte)
        self.assertIn("Or 3", texte)
        self.assertEqual(humeur, "calme")

    def test_rien_pour_le_deathmatch_ou_sans_resultat(self):
        self.assertIsNone(pm.phrase(recap("win", mode="Deathmatch"), []))
        self.assertIsNone(pm.phrase(recap(None), []))

    def test_toutes_les_phrases_se_remplissent(self):
        v = {"score": "13 à 9", "map": "Ascent", "agent": "Clove", "kills": 21, "morts": 14, "n": 3, "rr": 18,
             "rang": "Or 2"}
        data = pm.phrases()
        for cas in ("victoire", "victoire_serie", "defaite", "defaite_serie", "egalite", "rr_gagne", "rr_perdu",
                    "promu", "retrograde"):
            with self.subTest(cas=cas):
                self.assertTrue(data.get(cas))
                for texte in data[cas]:
                    texte.format(**v)
                    self.assertNotIn("—", texte)


class Guetteur(unittest.TestCase):
    def test_dit_une_fois_apres_les_rr_en_competitive(self):
        g = pm.Guetteur()
        r = recap("win")
        self.assertIsNone(g.voir(r, [], "MENUS", NOW))                    # les RR ne sont pas encore là
        self.assertIsNone(g.voir(r, [], "MENUS", NOW + 10))
        r["rr"] = {"earned": 20, "move": "", "tier": "Or 2"}
        dit = g.voir(r, [], "MENUS", NOW + 12)
        self.assertIn("20 RR", dit[0])
        self.assertIsNone(g.voir(r, [], "MENUS", NOW + 14))               # une seule fois
        self.assertEqual(g.dit, "m1")

    def test_sans_rr_il_parle_quand_meme_apres_40_s(self):
        g = pm.Guetteur()
        r = recap("loss")
        self.assertIsNone(g.voir(r, [], "MENUS", NOW))
        dit = g.voir(r, [], "MENUS", NOW + pm.ATTENTE_RR + 1)
        self.assertNotIn("RR", dit[0])

    def test_hors_competitive_tout_de_suite(self):
        self.assertIsNotNone(pm.Guetteur().voir(recap("win", mode="Swiftplay"), [], "MENUS", NOW))

    def test_jamais_en_partie_ni_pour_un_vieux_match(self):
        g = pm.Guetteur()
        r = recap("win", mode="Swiftplay")
        self.assertIsNone(g.voir(r, [], "PREGAME", NOW))
        g = pm.Guetteur()
        self.assertIsNone(g.voir(recap("win", mode="Swiftplay", fini_il_y_a=3600), [], "MENUS", NOW))
        self.assertEqual(g.dit, "m1")                                       # noté, jamais dit
        g = pm.Guetteur()
        r = recap("win")
        g.voir(r, [], "MENUS", NOW)                                         # il attend les RR...
        self.assertIsNone(g.voir(r, [], "PREGAME", NOW + 5))               # ... la suivante est lancée
        self.assertEqual(g.dit, "m1")

    def test_deja_dit_avant_le_redemarrage(self):
        self.assertIsNone(pm.Guetteur(dit="m1").voir(recap("win", mode="Swiftplay"), [], "MENUS", NOW))


if __name__ == "__main__":
    unittest.main()
