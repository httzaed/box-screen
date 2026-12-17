"""Les noms mal entendus (phospho_noms.py) et l'essai des oreilles (essai_oreilles.py), sans micro ni Whisper."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import essai_oreilles as essai
import phospho_noms as noms

T = 1_797_000_000.0


class Corriger(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("phospho_potes.liste", return_value=[{"prenom": "Cass"}, {"prenom": "Théo"}]))
        self.enterContext(patch("phospho_ordres._pote", side_effect=lambda q: "Cass" if q.lower() in ("cas", "cass", "casse") else None))

    def test_erreurs_de_son_journal(self):
        for dit, bon in {
                "Faux, faux ! Eddy, reste avec toi": "Faux, faux ! Hedi, reste avec toi",
                "mais Eddy reste à la maison": "mais Hedi reste à la maison",
                "Pourquoi Bolo rachète des médias ?": "Pourquoi Bolloré rachète des médias ?",
                "Tu penses quoi de Bouloré ?": "Tu penses quoi de Bolloré ?",
                "Ovalo ?": "Ouvre Valo",
                "Je m'appelle Casse la menace.": "Je m'appelle Cass la menace.",
                "oublie casse": "oublie Cass",
                "Tu te souviens de Casse ?": "Tu te souviens de Cass ?",
                "Qu'on casse et là, mets les LED en rose.": "Quand Cass est là, mets les LED en rose.",
                "Quand CAS est là, mets les LED en rose.": "Quand Cass est là, mets les LED en rose."}.items():
            with self.subTest(dit=dit):
                self.assertEqual(noms.corriger(dit), bon)

    def test_ce_qui_est_juste_ne_bouge_pas(self):
        for dit in ("Mets du Eddy de Pretto", "Mets Eddy Mitchell", "Mets du Eddy", "Tu penses quoi de Bolloré ?", "Hedi est là",
                    "On casse tout", "Casse-toi", "Le casse du siècle", "Bolo est passé", "Quand je suis là, baisse le son", "Quand Marie est là, coupe la radio",
                    "Le medium du son"):
            with self.subTest(dit=dit):
                self.assertEqual(noms.corriger(dit), dit)


class Indice(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(noms, "REGLAGE", Path(self.enterContext(tempfile.TemporaryDirectory())) / "o.json"))
        self.enterContext(patch.dict(noms._cache, {"t": None, "noms": []}))
        self.enterContext(patch("phospho_potes.liste", return_value=[{"prenom": "Théo"}]))
        self.enterContext(patch("wrapped.load_history", return_value=[]))
        ecoutes = [{"a": "Theodora", "t": T - 86400}] * 3 + [{"a": "Vieux", "t": T - 90 * 86400}] * 9
        self.enterContext(patch("wrapped._prepare", return_value=ecoutes))

    def test_eteinte_tant_que_hedi_n_a_pas_dit_oui(self):
        self.assertIsNone(noms.indice(False))
        self.assertEqual(noms.indice(True), "Phospho ?")
        noms.activer(True)
        with patch.object(noms.time, "time", return_value=T):
            self.assertTrue(noms.indice(True).endswith("Théo, Theodora. Phospho ?"))
            self.assertNotIn("Vieux", noms.indice(False))
        noms.activer(False)
        self.assertFalse(noms.actif())

    def test_recopie(self):
        liste = "Hedi, Phospho, Valo, Sans Transition."
        self.assertTrue(noms.recopie("Hedi, Phospho, Valo.", liste))
        self.assertFalse(noms.recopie("Ouvre Valo", liste))
        self.assertFalse(noms.recopie("Hedi lance Valo", liste))

    def test_comptes_de_l_essai(self):
        with patch.object(noms.time, "time", return_value=T):
            self.assertEqual(essai.trouves("mets du théodora !", ["Theodora"]), 1)
            self.assertEqual(essai.trouves("valorant", ["Valo"]), 0)
            self.assertEqual(essai.inventes("Ouvre Discord, Théo", "Ouvre Discord"), ["Théo"])
            self.assertEqual(essai.phrases()[-1], ("Mets du Theodora", ["Theodora"]))


if __name__ == "__main__":
    unittest.main()
