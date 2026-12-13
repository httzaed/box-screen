"""Tests de voix_serveur.py sans pocket_tts : un faux modèle."""
import io
import unittest
import wave
from unittest.mock import MagicMock, patch

import numpy as np

import voix_serveur


class Dire(unittest.TestCase):
    def setUp(self):
        self.modele = MagicMock(sample_rate=24000)
        self.modele.generate_audio.side_effect = lambda etat, texte: np.full(100, 0.5, np.float32)
        patch.object(voix_serveur, "modele", self.modele).start()
        patch.object(voix_serveur, "etats", {"calme": ["c1"], "excite": [], "agace": ["a1", "a2"]}).start()
        self.addCleanup(patch.stopall)

    def lire(self, donnees):
        with wave.open(io.BytesIO(donnees), "rb") as w:
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2")

    def test_humeur_demandee(self):
        rate, son = self.lire(voix_serveur.dire("Range ta table", "agace"))
        self.assertEqual(rate, 24000)
        self.assertIn(self.modele.generate_audio.call_args.args[0], ("a1", "a2"))
        self.assertEqual(int(son.max()), int(0.9 * 32767))               # crête ramenée à 0,9

    def test_humeur_sans_extrait_ou_absente_voix_calme(self):
        voix_serveur.dire("Cent !", "excite")
        self.assertEqual(self.modele.generate_audio.call_args.args, ("c1", "Cent !"))
        voix_serveur.dire("Salut", None)
        self.assertEqual(self.modele.generate_audio.call_args.args[0], "c1")


    def test_chiffres_en_mots(self):
        voix_serveur.dire("Il est 15 h 42.", "calme")
        self.assertEqual(self.modele.generate_audio.call_args.args[1], "Il est quinze heures quarante-deux.")


if __name__ == "__main__":
    unittest.main()
