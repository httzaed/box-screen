import unittest

import karaoke


class KaraokeTests(unittest.TestCase):
    def test_estimated_words_fill_in_order(self):
        info = karaoke.for_line([(10.0, "Open arms, I'm letting you in"), (13.2, "next")], 0)
        self.assertEqual(info["text"], "Open arms, I'm letting you in")
        self.assertFalse(info["exact"])
        self.assertLess(info["end"], 13.2)                    # finit avant la ligne suivante
        self.assertEqual(karaoke.progress(info["words"], 9.0), 0.0)
        mid = karaoke.progress(info["words"], 11.0)
        self.assertTrue(0 < mid < len(info["text"]))
        self.assertEqual(karaoke.progress(info["words"], 20.0), len(info["text"]))

    def test_word_tags_are_used_and_hidden(self):
        info = karaoke.for_line([(0.25, "Baby,  <00:00.48>shake  <00:00.69>your  <00:00.83>ass"), (1.36, "x")], 0)
        self.assertEqual(info["text"], "Baby, shake your ass")
        self.assertTrue(info["exact"])
        self.assertEqual(info["words"][1][2], 0.48)
        self.assertEqual(karaoke.strip_tags("Baby,  <00:00.48>shake"), "Baby, shake")

    def test_empty_or_unsynced(self):
        self.assertIsNone(karaoke.for_line([(5.0, ""), (8.0, "x")], 0))
        self.assertIsNone(karaoke.for_line([(None, "plain")], 0))
        self.assertIsNone(karaoke.for_line([], 0))

    def test_long_gap_does_not_stretch(self):
        info = karaoke.for_line([(0.0, "Yeah"), (30.0, "x")], 0)
        self.assertLess(info["end"], 1.0)


class SmoothTests(unittest.TestCase):
    def test_smooth_progress_is_monotone_and_reaches_the_end(self):
        info = karaoke.for_line([(10.0, "Open arms, I'm letting you in"), (13.2, "x")], 0)
        last = -1.0
        for i in range(400):
            v = karaoke.smooth_progress(info["words"], 9.9 + i * 0.01)
            self.assertGreaterEqual(v, last - 1e-9)
            last = v
        self.assertEqual(karaoke.smooth_progress(info["words"], 20), len(info["text"]))

    def test_clock_catches_up_softly_and_snaps_on_seek(self):
        c = karaoke.SmoothClock()
        self.assertEqual(c.update(10.0, 0.0, True), 10.0)
        p = c.update(10.3, 0.1, True)                     # recalage de +0,2 s : rattrapé en douceur
        self.assertTrue(10.1 < p < 10.3)
        self.assertEqual(c.update(50.0, 0.2, True), 50.0)  # saut dans le morceau : recalé d'un coup


if __name__ == "__main__":
    unittest.main()
