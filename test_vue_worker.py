import json
import unittest
from unittest.mock import patch

import vue_worker as w


class Mesures(unittest.TestCase):
    def test_miroir_et_formes(self):
        m = w.mesure([(0.2, 0.4), (0.4, 0.6)], {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.7,
                                                 "jawOpen": 0.3, "eyeBlinkLeft": 1, "eyeBlinkRight": 1})
        self.assertAlmostEqual(0.4, m["x"])             # à gauche dans l'image = à droite vu de l'écran
        self.assertAlmostEqual(0.0, m["y"])
        self.assertAlmostEqual(0.8, m["sourire"])
        self.assertAlmostEqual(0.3, m["baille"])
        self.assertAlmostEqual(0.0, m["yeux"])

    def test_presence_sans_clignoter(self):
        s = w.Suivi()
        m = w.mesure([(0.5, 0.5)], {})
        self.assertFalse(s.image(m, 0)["present"])        # un visage d'une image ne suffit pas
        self.assertTrue(s.image(m, 0.4)["present"])
        self.assertTrue(s.image(None, 0.5)["present"])    # perdu un instant : toujours là
        self.assertFalse(s.image(None, 0.5 + w.PARTI_APRES)["present"])

    def test_lissage(self):
        s = w.Suivi()
        s.image(w.mesure([(0.5, 0.5)], {}), 0)
        e = s.image(w.mesure([(0.0, 0.5)], {}), 0.4)
        self.assertTrue(0 < e["x"] < 1)


class Reponse(unittest.TestCase):
    def test_propre(self):
        r = w.lire_reponse(json.dumps({"personne": True, "tenue": " chemise   noire ", "tete": "x" * 200,
                                       "fait": 3, "phrase": "Hedi ?"}))
        self.assertEqual("chemise noire", r["tenue"])
        self.assertEqual(80, len(r["tete"]))
        self.assertEqual("", r["fait"])
        self.assertEqual([], r["details"])
        self.assertEqual(["tasse rouge"], w.lire_reponse(json.dumps({"details": [" tasse  rouge", 3, ""]}))["details"])
        self.assertEqual({"erreur": "réponse illisible"}, w.lire_reponse("pas du json"))


class Photo(unittest.TestCase):
    def test_erreur_envoyee_au_serveur(self):
        envois = []
        with patch.object(w, "api", lambda chemin, corps=None, timeout=2: envois.append((chemin, corps))):
            w.faire_photo(None, {"modele": "m"})
        self.assertEqual("photo", envois[0][0])
        self.assertIn("erreur", envois[0][1])


if __name__ == "__main__":
    unittest.main()
