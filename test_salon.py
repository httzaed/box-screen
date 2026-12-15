"""Le salon des potes (salon.py). Lancer : python3 -m unittest test_salon"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import salon


class Salon(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(salon, "FILE", tmp / "salon.json"))
        self.enterContext(patch.dict(salon._salon, {"code": "ABC234", "joueurs": {}}))
        salon._salon["joueurs"] = {}

    def test_le_bon_code_seulement(self):
        self.assertFalse(salon.rejoindre("XXXXXX", "Sam", now=0)["ok"])
        r = salon.rejoindre("abc234", "Sam", now=0)
        self.assertTrue(r["ok"])
        self.assertEqual(r["nom"], "Sam")
        self.assertEqual(len(r["t"]), 24)

    def test_prenom_nettoye_et_pas_deux_fois(self):
        self.assertEqual(salon.nettoyer_nom("  <b>Léa</b>   la\nreine des blind tests "), "bLéa/b la reine")
        self.assertFalse(salon.rejoindre("ABC234", "   ", now=0)["ok"])
        salon.rejoindre("ABC234", "Léa", now=0)
        r = salon.rejoindre("ABC234", "lea", now=1)
        self.assertFalse(r["ok"])
        self.assertIn("Léa", r["message"])

    def test_meme_telephone_reste_le_meme_joueur(self):
        r = salon.rejoindre("ABC234", "Sam", now=0)
        r2 = salon.rejoindre("ABC234", "Samuel", r["t"], now=5)
        self.assertEqual(r2["t"], r["t"])
        self.assertEqual([j["nom"] for j in salon.joueurs(now=5)], ["Samuel"])

    def test_presents_absents_et_oubli(self):
        a = salon.rejoindre("ABC234", "Sam", now=0)["t"]
        salon.rejoindre("ABC234", "Léa", now=10)
        self.assertEqual([n for _, n in salon.presents(now=12)], ["Sam", "Léa"])
        self.assertEqual([n for _, n in salon.presents(now=20)], ["Léa"])
        salon.joueur(a, now=21)
        self.assertEqual([n for _, n in salon.presents(now=22)], ["Sam", "Léa"])
        self.assertEqual(salon.joueurs(now=22 + salon.OUBLI), [])

    def test_pas_de_jeton_pour_le_dashboard_et_retirer(self):
        t = salon.rejoindre("ABC234", "Sam", now=0)["t"]
        j = salon.joueurs(now=1)
        self.assertNotIn(t, str(j))
        self.assertTrue(salon.retirer(j[0]["id"]))
        self.assertIsNone(salon.joueur(t))

    def test_salon_plein(self):
        for k in range(salon.JOUEURS_MAX):
            self.assertTrue(salon.rejoindre("ABC234", f"Pote {k}", now=0)["ok"])
        self.assertFalse(salon.rejoindre("ABC234", "Encore un", now=0)["ok"])

    def test_pas_de_rafale(self):
        t = salon.rejoindre("ABC234", "Sam", now=0)["t"]
        self.assertTrue(salon.peut_repondre(t, now=1.0))
        self.assertFalse(salon.peut_repondre(t, now=1.1))
        self.assertTrue(salon.peut_repondre(t, now=1.4))
        self.assertFalse(salon.peut_repondre("inconnu", now=5))

    def test_tableau_des_potes(self):
        salon.enregistrer("blindtest", [{"nom": "Léa", "score": 14}, {"nom": "Sam", "score": 9}], 40, now=1)
        salon.enregistrer("blindtest", [{"nom": "sam", "score": 16}, {"nom": "LEA", "score": 3}], 40, now=2)
        t = salon.tableau()
        self.assertEqual([(l["nom"], l["meilleur"], l["parties"], l["victoires"]) for l in t],
                         [("sam", 16, 2, 1), ("LEA", 14, 2, 1)])
        self.assertEqual(len(salon.lire()["parties"]), 2)

    def test_seul_ne_compte_pas_comme_victoire(self):
        salon.enregistrer("blindtest", [{"nom": "Sam", "score": 9}], 40, now=1)
        self.assertEqual(salon.tableau()[0]["victoires"], 0)

    def test_adresse_de_la_box_d_abord(self):
        with patch("phospho_https.adresses", return_value=["172.20.0.1", "10.0.0.4", "192.168.1.20"]):
            self.assertEqual(salon.adresses()[0], "192.168.1.20")
            self.assertEqual(salon.adresse(), "http://192.168.1.20:7420/salon?c=ABC234")
            self.assertEqual(salon.adresse(1), "http://10.0.0.4:7420/salon?c=ABC234")
            self.assertTrue(salon.qr_svg().startswith("<svg"))

    def test_page_du_telephone(self):
        html = salon.page()
        self.assertIsNotNone(html)
        self.assertNotIn("/*POLICES*/", html)
        self.assertNotIn("—", html)


if __name__ == "__main__":
    unittest.main()
