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


class Flux(unittest.TestCase):
    def test_taille_demandee_a_ffmpeg(self):
        vus = []

        class Faux:
            def __init__(self, args, **k):
                vus.append((args, k))
        with patch.object(w.subprocess, "Popen", Faux):
            w.Flux("cam", 960, 540).ouvrir()
            w.Flux("cam").ouvrir()
        self.assertIn(f"fps={w.IPS},scale=960:540", vus[0][0])
        self.assertEqual(960 * 540 * 3, vus[0][1]["bufsize"])
        self.assertIn(f"fps={w.IPS},scale={w.L}:{w.H}", vus[1][0])   # sans reconnaissance : comme avant

    def test_image_rgb(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("numpy absent")
        f = w.Flux("cam", 4, 2)
        self.assertEqual((2, 4, 3), w.image_rgb(bytes(4 * 2 * 3), f).shape)


class Reglage(unittest.TestCase):
    def test_nombre_borne(self):
        self.assertEqual(0.6, w.nombre(None, 0.6, 0.3, 0.95))
        self.assertEqual(0.7, w.nombre("0.7", 0.6, 0.3, 0.95))
        self.assertEqual(0.95, w.nombre(3, 0.6, 0.3, 0.95))
        self.assertEqual(0.6, w.nombre(float("nan"), 0.6, 0.3, 0.95))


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


class Tele(unittest.TestCase):
    """La télé de la chambre : l'image en 96 x 72 cases de luminosité."""

    def image(self, hauteur, largeur):
        import numpy as np
        img = np.zeros((hauteur, largeur, 3), np.uint8)
        img[:, : largeur // 2, 0] = 200                       # moitié gauche claire (en rouge seulement)
        return img

    def test_taille_miroir_et_lampes_rouges(self):
        for h, l in ((540, 960), (270, 480)):
            g = w.tele_grille(self.image(h, l))
            self.assertEqual(len(g), 96 * 72)
            self.assertTrue(g.isdigit())
            ligne = g[:96]
            self.assertEqual(ligne[0], "0")                   # en miroir : le clair passe à droite
            self.assertEqual(ligne[-1], "9")

    def test_image_unie_ou_trop_petite(self):
        import numpy as np
        g = w.tele_grille(np.full((540, 960, 3), 90, np.uint8))
        self.assertEqual(set(g), {"0"})                       # pas de bruit inventé sur une image unie
        self.assertIsNone(w.tele_grille(np.zeros((20, 20, 3), np.uint8)))
        self.assertIsNone(w.tele_grille(np.zeros((540, 960), np.uint8)))


    def test_cadrage_suit_le_visage(self):
        import numpy as np
        c = w.Cadrage()
        visage = [(0.70, 0.40), (0.80, 0.40), (0.75, 0.55)]   # petit visage à droite, en haut
        for i in range(40):
            y0, x0, ch, cl = c.suivre(visage, 540, 960, i * 0.2)
        self.assertLess(ch, 540)                              # zoomé
        self.assertAlmostEqual(cl / ch, 4 / 3, delta=0.02)
        self.assertTrue(0 <= x0 and x0 + cl <= 960 and 0 <= y0 and y0 + ch <= 540)
        self.assertLess(abs((x0 + cl / 2) - 0.75 * 960), 5)    # centré sur lui
        g = w.tele_grille(np.full((540, 960, 3), 90, np.uint8), cadre=(y0, x0, ch, cl))
        self.assertEqual(len(g), 96 * 72)
        for i in range(40, 60):                               # visage perdu : il attend, puis se desserre
            y0, x0, ch2, _ = c.suivre(None, 540, 960, i * 0.2 + 10)
        self.assertGreater(ch2, ch)

    def test_eclairci(self):
        import numpy as np
        img = np.zeros((540, 960, 3), np.uint8)
        img[:, :, 0] = np.linspace(0, 255, 960).astype(np.uint8)
        g = w.tele_grille(img)
        self.assertGreater(sum(map(int, g)) / len(g), 5)      # la moyenne monte au-dessus de 4,5 (gamma)



class Pouls(unittest.TestCase):
    def test_mesure_envoyee_toutes_les_2_s(self):
        import numpy as np
        import pouls_calcul
        points = [(0.5, 0.5)] * 478
        for groupe, x in ((pouls_calcul.FRONT, 0.45), (pouls_calcul.JOUE_G, 0.35), (pouls_calcul.JOUE_D, 0.6)):
            for k, i in enumerate(groupe):
                points[i] = (x + 0.02 * (k % 3), 0.3 + 0.03 * (k % 2) + (0.2 if groupe != pouls_calcul.FRONT else 0))
        hedi = {"points": points}
        p = pouls_calcul.Pouls()
        envois, dernier = [], 0.0
        with patch.object(w, "api", lambda chemin, corps=None, timeout=2: envois.append((chemin, corps))):
            for i in range(150):
                t = i * 0.1
                image = np.full((270, 480, 3), 120, dtype=np.uint8)
                image[..., 1] = 120 + int(round(3 * np.sin(2 * np.pi * 1.25 * t)))   # 75 battements par minute
                dernier = w.mesurer_pouls(p, image, hedi, t, dernier)
        self.assertTrue(envois)
        self.assertTrue(all(c == "pouls" for c, _ in envois))
        self.assertAlmostEqual(envois[-1][1]["bpm"], 75, delta=4)

    def test_sans_visage_rien(self):
        import pouls_calcul
        p = pouls_calcul.Pouls()
        with patch.object(w, "api") as api:
            for i in range(150):
                w.mesurer_pouls(p, None, None, i * 0.1, 0.0)
        api.assert_not_called()


if __name__ == "__main__":
    unittest.main()
