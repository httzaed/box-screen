"""Le QR code fait maison (qr_code.py). Lancer : python3 -m unittest test_qr_code

Si OpenCV est là (python3 -m pip install opencv-python), chaque QR code est relu par son lecteur."""
import unittest

import qr_code

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


def relire(m):
    img = np.pad(1 - np.array(m, dtype=np.uint8), 4, constant_values=1) * 255
    img = cv2.resize(img.astype(np.uint8), None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    return cv2.QRCodeDetector().detectAndDecode(img)[0]


class QR(unittest.TestCase):
    TEXTES = ["a", "http://192.168.1.20:7420/salon?c=K7P2QX", "Léa à l'écran " * 3, "x" * 150, "y" * 213]

    def test_taille_selon_la_longueur(self):
        self.assertEqual(len(qr_code.matrice("a")), 21)                                       # version 1
        self.assertEqual(len(qr_code.matrice("http://192.168.1.20:7420/salon?c=K7P2QX")), 29)  # version 3
        with self.assertRaises(ValueError):
            qr_code.matrice("z" * 214)

    def test_les_grands_carres(self):
        m = qr_code.matrice("http://192.168.1.20:7420/salon?c=K7P2QX")
        n = len(m)
        for r, c in ((0, 0), (0, n - 7), (n - 7, 0)):
            self.assertEqual(m[r][c:c + 7], [1] * 7)
            self.assertEqual(m[r + 3][c:c + 7], [1, 0, 1, 1, 1, 0, 1])
        self.assertEqual(m[n - 8][8], 1)

    @unittest.skipIf(cv2 is None, "OpenCV absent : pas de relecture")
    def test_relu_par_un_vrai_lecteur(self):
        for t in self.TEXTES:
            with self.subTest(t=t[:20]):
                self.assertEqual(relire(qr_code.matrice(t)), t)

    @unittest.skipIf(cv2 is None, "OpenCV absent : pas de relecture")
    def test_les_huit_masques(self):
        for masque in range(8):
            for t in ("a", "x" * 150):
                with self.subTest(masque=masque, t=t[:5]):
                    self.assertEqual(relire(qr_code.matrice(t, masque)), t)

    def test_svg(self):
        s = qr_code.svg("hello")
        self.assertTrue(s.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 29 29"'))
        self.assertIn('fill="#000000"', s)


if __name__ == "__main__":
    unittest.main()
