"""python3 -m unittest test_skip_coupe (il faut numpy ; ffmpeg pour le dernier)"""
from pathlib import Path
import shutil
import tempfile
import unittest

import numpy as np

import skip_coupe as c

SR = 44100
T = np.arange(10 * SR) / SR


def voix(*segments):
    x = np.random.default_rng(1).normal(0, 1e-4, len(T))
    for a, b in segments:
        ici = (T >= a) & (T < b)
        x[ici] += .3 * np.sin(2 * np.pi * 220 * T[ici])
    return x.astype(np.float32)


class Bornes(unittest.TestCase):
    def coupe(self, *segments):
        i, j = c.bornes(voix(*segments), SR, 3, 5)
        return i / SR, j / SR

    def test_laisse_finir_la_note_tenue(self):
        i, j = self.coupe((3, 5.7))
        self.assertTrue(2.9 <= i <= 3 and 5.7 <= j <= 5.85, (i, j))

    def test_un_trou_entre_deux_mots_n_est_pas_la_fin(self):
        self.assertGreaterEqual(self.coupe((3, 4.97), (5.05, 5.6))[1], 5.6)

    def test_ne_mange_pas_le_debut(self):
        self.assertLessEqual(self.coupe((2.75, 5))[0], 2.75)

    def test_la_voix_enchaine(self):
        j = self.coupe((1, 9))[1]
        self.assertTrue(4.9 <= j <= 5.7, j)


class Fabriquer(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg absent")
    def test_un_morceau(self):
        class Piste:
            def __init__(self, a): self.a = a
            def __getitem__(self, i): return Piste(self.a[i])
            def cpu(self): return self
            def numpy(self): return self.a
        v = voix((3, 5))
        pistes = Piste(np.stack([np.stack([v, v])]))
        with tempfile.TemporaryDirectory() as d:
            sortie = Path(d) / "skip_voix" / "abcdefghijk"
            r = c.fabriquer({"sortie": str(sortie), "phrases": [{"i": 4, "t0": 3, "t1": 5}, {"i": 9, "t0": 7, "t1": 8}]},
                            "x", d, separer=lambda p: (None, pistes, ["vocals"], SR))
            self.assertEqual(list(r["phrases"]), ["4"])          # rien de chanté à la ligne 9
            self.assertEqual((sortie / "4.ogg").read_bytes()[:4], b"OggS")


if __name__ == "__main__":
    unittest.main()
