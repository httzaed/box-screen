from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import phospho_memory as memory


class Mood(unittest.TestCase):
    def test_etiquette_dans_la_bulle_et_uniquement_avec_son_texte(self):
        with TemporaryDirectory() as tmp, patch.object(memory, "_companion", None), \
                patch.object(memory, "FILE", Path(tmp) / "memory.json"):
            memory.speak("Il y a un an, un ace sur Ascent.", label="Souvenir")
            self.assertEqual(memory.state(dict)["label"], "Souvenir")
            memory.speak("Une annonce normale.")
            self.assertIsNone(memory.state(dict)["label"])

    def test_l_humeur_suit_la_bulle_et_disparait_avec_elle(self):
        with TemporaryDirectory() as tmp, patch.object(memory, "_companion", None), \
                patch.object(memory, "FILE", Path(tmp) / "memory.json"), \
                patch.object(memory.time, "time", return_value=100) as clock:
            memory.speak("Un petit clin d'œil.", "taquin")
            self.assertEqual(memory.state(dict)["mood"], "taquin")
            memory.speak("Une annonce normale.")
            self.assertIsNone(memory.state(dict)["mood"])
            memory.speak("Un petit clin d'œil.", "taquin")
            clock.return_value += 8
            bubble = memory.state(dict)
            self.assertEqual(bubble["text"], "")
            self.assertIsNone(bubble["mood"])


if __name__ == "__main__":
    unittest.main()
