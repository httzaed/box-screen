import unittest

import numpy as np

import valo_hud as hud

TEAL, GREY = (90, 230, 170), (120, 120, 120)


def bar(segments):
    """Image 1920 x 1080 noire avec, sous chaque case, une barre de segments verts (prêts) ou gris (vides).
    segments : {case: "VV"} (2 charges prêtes), "VG" (1 sur 2), "V" (1 sur 1), "" (pas de barre)."""
    img = np.zeros((1080, 1920, 3), dtype=np.uint8)
    for k, x in hud.ABILITY_X.items():
        seg = segments.get(k, "")
        if not seg:
            continue
        width = 72 // len(seg)
        for i, c in enumerate(seg):
            x0 = x - 36 + i * (width + 4)
            img[hud.CHARGE_Y - 3:hud.CHARGE_Y + 4, x0:x0 + width] = TEAL if c == "V" else GREY
    return img


class Charges(unittest.TestCase):
    def test_segments_verts_comptes(self):
        got = hud.read_charges(bar({"Q": "VV", "E": "V", "C": "VG", "X": ""}))
        self.assertEqual(got, {"Q": 2, "E": 1, "C": 1, "X": 0})

    def test_rien_de_pret(self):
        self.assertEqual(hud.read_charges(bar({"Q": "GG", "E": "G", "C": "GG"})), {"Q": 0, "E": 0, "C": 0, "X": 0})

    def test_trois_charges(self):
        self.assertEqual(hud.read_charges(bar({"E": "VVV"}))["E"], 3)


def lettres(ordre):
    """Image grise avec les lettres sous les cases, dans l'ordre donné (ex. "QCE" : Q sous la 1re case)."""
    img = np.full((1080, 1920, 3), 60, dtype=np.uint8)
    for case, lettre in zip(("Q", "E", "C"), ordre):
        m = np.array([[c == "#" for c in r] for r in hud.KEY_MODELES[lettre]])
        h, w = m.shape
        x0, y0 = hud.ABILITY_X[case] + hud.KEY_DX - w // 2, hud.KEY_Y - h // 2
        img[y0:y0 + h, x0:x0 + w][m] = (235, 235, 235)
    return img


class Lettres(unittest.TestCase):
    def test_ordres(self):
        for ordre in ("CQE", "QCE", "QEC", "EQC"):
            got = hud.read_keys(lettres(ordre))
            self.assertEqual("".join(got[c] for c in ("Q", "E", "C")), ordre)
            self.assertEqual(got["X"], "X")

    def test_rien_a_lire(self):
        self.assertIsNone(hud.read_keys(np.zeros((1080, 1920, 3), dtype=np.uint8)))


if __name__ == "__main__":
    unittest.main()
