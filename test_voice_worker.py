import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from voice_worker import RATE, Wake, capture, split_wake


class Micro(unittest.TestCase):
    def test_fin_apres_silence(self):
        sd = MagicMock()
        stream = sd.InputStream.return_value.__enter__.return_value
        stream.read.side_effect = [(np.full((RATE // 10, 1), level, np.float32), False)
                                   for level in [0.2] + [0] * 8]
        with patch.dict(sys.modules, sounddevice=sd):
            self.assertEqual(len(capture(lambda: True)), RATE * 9 // 10)

    def test_coupure_jette_le_tampon(self):
        sd = MagicMock()
        samples = np.ones((RATE // 10, 1), np.float32)
        sd.InputStream.return_value.__enter__.return_value.read.return_value = (samples, False)
        allowed = iter([True, False])
        with patch.dict(sys.modules, sounddevice=sd):
            self.assertIsNone(capture(lambda: next(allowed)))


class Verification(unittest.TestCase):
    def test_phospho_au_debut(self):
        self.assertEqual(split_wake("Phospho, c'est quoi ce son ?"), (True, "c'est quoi ce son ?"))
        self.assertEqual(split_wake("Hé Phospho, cache-toi."), (True, "cache-toi."))
        self.assertEqual(split_wake("Fosfo quelle heure il est"), (True, "quelle heure il est"))
        self.assertEqual(split_wake("Phos pho, mets les paroles"), (True, "mets les paroles"))
        self.assertEqual(split_wake("Phosphore !"), (True, ""))
        self.assertEqual(split_wake("Phospho."), (True, ""))

    def test_faux_reveils(self):
        for text in ("Envoie-moi la photo.", "Sophie arrive", "La fosse aux lions", "Phoenix flash mid",
                     "Allez on y va", "", "Il a dit Phospho tout à l'heure"):
            self.assertFalse(split_wake(text)[0], text)


class VerificationSilencieuse(unittest.TestCase):
    def test_micro_lu_pendant_la_verification(self):
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        for text, expected in (("Phospho, l'heure ?", True), ("la photo", False)):
            speech = MagicMock()
            speech.transcribe.side_effect = lambda audio, t=text: (__import__("time").sleep(0.05), t)[1]
            said, after = Wake().verify(stream, np.zeros(RATE, np.float32), speech)
            self.assertEqual(said, expected)
            self.assertGreaterEqual(len(after), 1)                       # les blocs lus entre-temps sont gardés


if __name__ == "__main__":
    unittest.main()
