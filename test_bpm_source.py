"""Tests de bpm_source : lecture du pic de niveau pour le dashboard."""
import unittest

import bpm_source


class TakeLevelPeakTest(unittest.TestCase):
    def setUp(self):
        self.saved = (bpm_source._level, bpm_source._level_peak)

    def tearDown(self):
        bpm_source._level, bpm_source._level_peak = self.saved

    def test_rend_le_pic_puis_repart_du_niveau_actuel(self):
        # Un coup est monté à 0,9 entre deux lectures, puis retombé à 0,2
        bpm_source._level_peak = 0.9
        bpm_source._level = 0.2
        self.assertAlmostEqual(bpm_source.take_level_peak(), 0.9)
        self.assertAlmostEqual(bpm_source.take_level_peak(), 0.2)

    def test_jamais_sous_le_niveau_actuel(self):
        bpm_source._level_peak = 0.1
        bpm_source._level = 0.5
        self.assertAlmostEqual(bpm_source.take_level_peak(), 0.5)

    def test_silence(self):
        bpm_source._level_peak = 0.0
        bpm_source._level = 0.0
        self.assertEqual(bpm_source.take_level_peak(), 0.0)


if __name__ == "__main__":
    unittest.main()
