"""Le pouls lu sur le visage (pouls_calcul.py) : sur un faux visage fabriqué, jamais de caméra ici."""
import unittest

import numpy as np

import pouls_calcul as pc


def faux_visage(bpm, secondes=15, ips=10, bruit=0.3, seed=0, derive=True):
    """Des moyennes RGB de peau qui battent à `bpm`, avec du bruit, une lumière qui dérive et des images irrégulières."""
    rng = np.random.default_rng(seed)
    t = np.cumsum(rng.uniform(0.08, 0.12, int(secondes * ips)))
    battement = np.sin(2 * np.pi * bpm / 60 * t)
    lumiere = 1 + (0.05 * np.sin(2 * np.pi * 0.05 * t) if derive else 0)
    base = np.array([170.0, 120.0, 100.0])
    rgb = np.outer(lumiere, base) + np.outer(battement, [0.15, 0.6, 0.3]) + rng.normal(0, bruit, (len(t), 3))
    return t, rgb


class Mesure(unittest.TestCase):
    def test_trouve_le_pouls(self):
        for bpm in (55, 72, 96, 130, 165):
            with self.subTest(bpm=bpm):
                p = pc.Pouls()
                for t, c in zip(*faux_visage(bpm, seed=bpm)):
                    p.ajouter(t, c)
                m = p.mesurer()
                self.assertIsNotNone(m)
                self.assertAlmostEqual(m["bpm"], bpm, delta=3)
                self.assertGreater(m["confiance"], 0.6)

    def test_rien_avant_10_secondes(self):
        p = pc.Pouls()
        for t, c in zip(*faux_visage(80, secondes=8)):
            p.ajouter(t, c)
        self.assertIsNone(p.mesurer())

    def test_visage_perdu_on_repart(self):
        p = pc.Pouls()
        t, c = faux_visage(80)
        for ti, ci in zip(t, c):
            p.ajouter(ti, ci)
        p.ajouter(t[-1] + 2, None)
        self.assertEqual(p.duree(), 0.0)

    def test_du_bruit_seul_n_est_pas_sur(self):
        rng = np.random.default_rng(3)
        p = pc.Pouls()
        for i in range(150):
            p.ajouter(i * 0.1, np.array([170.0, 120.0, 100.0]) + rng.normal(0, 0.5, 3))
        m = p.mesurer()
        self.assertTrue(m is None or m["confiance"] < 0.6)


    def test_un_pic_colle_au_bord_n_est_pas_sur(self):
        t = np.arange(150) * 0.1
        lent = np.sin(2 * np.pi * 0.3 * t)                   # une lumière qui varie lentement, sous la bande
        bpm, conf = pc.frequence(lent)
        self.assertEqual(conf, 0.0)


class Zones(unittest.TestCase):
    def test_front_et_joues(self):
        points = [(0.5, 0.5)] * 478
        for i in pc.FRONT:
            points[i] = (0.45 + 0.02 * (i % 5), 0.2 + 0.01 * (i % 3))
        for i in pc.JOUE_G:
            points[i] = (0.35 + 0.02 * (i % 4), 0.5 + 0.02 * (i % 3))
        for i in pc.JOUE_D:
            points[i] = (0.6 + 0.02 * (i % 4), 0.5 + 0.02 * (i % 3))
        rects = pc.zones(points, 960, 540)
        self.assertEqual(len(rects), 3)
        image = np.zeros((540, 960, 3), dtype=np.uint8)
        image[..., 1] = 200
        self.assertEqual(list(pc.couleur(image, rects)), [0, 200, 0])
        self.assertEqual(pc.zones(points[:100], 960, 540), [])


if __name__ == "__main__":
    unittest.main()
