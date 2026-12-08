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


if __name__ == "__main__":
    unittest.main()
