import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import wrapped


class CleanTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(wrapped.clean_title("Open Arms ft.  deela", "Little Simz"), ("Open Arms", ["deela"]))
        self.assertEqual(wrapped.clean_title("B.M.S (by my side) (Clip Officiel)", "Rambo Goyard")[0], "B.M.S (by my side)")
        self.assertEqual(wrapped.clean_title("Kali Uchis – telepatía [Official Music Video]", "KALI UCHIS")[0], "telepatía")
        self.assertEqual(wrapped.clean_title("Sober | A COLORS SHOW", "Mahalia")[0], "Sober")
        self.assertEqual(wrapped.clean_title("Girl Like Me + Kaytranada", "PinkPantheress"), ("Girl Like Me", ["Kaytranada"]))

    def test_artists(self):
        self.assertEqual(wrapped.clean_artist("Aya Nakamura & ‪@larvfleuze‬")[0], "Aya Nakamura")
        self.assertEqual(wrapped.clean_artist("Kali Uchis, El Alfa, JT"), ("Kali Uchis", ["El Alfa", "JT"]))
        self.assertEqual(wrapped.clean_artist("Tyler, The Creator")[0], "Tyler, The Creator")
        self.assertEqual(wrapped._key("Pink Pantheress"), wrapped._key("PinkPantheress"))


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [patch.object(wrapped, "HISTORY_FILE", root / "h.jsonl"),
                        patch.object(wrapped, "EXCLUDE_FILE", root / "x.json"),
                        patch.object(wrapped, "LYRICS_CACHE", root / "none.json")]
        for p in self.patches:
            p.start()
        wrapped._cache["mtime"] = None
        day = datetime(2026, 11, 25, 22, 0).timestamp()
        plays = [("Little Simz", "Open Arms ft. deela (Official Video)", 0), ("Little Simz", "Gorilla", 300),
                 ("Little Simz", "Open Arms ft. deela (Official Video)", 600),
                 ("franceinfo", "Le journal (Clip)", 900), ("BFMTV", "Face à BFM", 1200)]
        for artist, title, dt in plays:
            wrapped.append_play({"t": day + dt, "artist": artist, "title": title, "listened": 180,
                                 "duration": 200, "src": "youtube", "bpm": 120})

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_week(self):
        s = wrapped.stats("week", 0, now=datetime(2026, 11, 27, 12))
        self.assertFalse(s["empty"])
        self.assertEqual(s["totals"]["plays"], 3)               # chaînes d'info exclues
        self.assertEqual(s["top_tracks"][0]["title"], "Open Arms")
        self.assertEqual(s["top_tracks"][0]["plays"], 2)
        self.assertEqual(s["top_artists"][0]["artist"], "Little Simz")
        self.assertEqual(s["on_repeat"]["plays"], 2)
        self.assertEqual(s["tempo"]["avg_bpm"], 120)
        self.assertEqual(len(s["timeline"]), 7)

    def test_empty_and_exclude(self):
        self.assertTrue(wrapped.stats("week", -3, now=datetime(2026, 11, 27))["empty"])
        wrapped.set_excluded("Little Simz", True)
        self.assertTrue(wrapped.stats("week", 0, now=datetime(2026, 11, 27))["empty"])
        wrapped.set_excluded("Little Simz", False)
        self.assertEqual(wrapped.stats("week", 0, now=datetime(2026, 11, 27))["totals"]["plays"], 3)

    def test_discovery_count_is_not_limited_to_displayed_artists(self):
        day = datetime(2026, 11, 24).timestamp()
        for i in range(wrapped.TOP_N + 1):
            wrapped.append_play({"t": day + i * 200, "artist": f"Artiste {i}",
                                 "title": "Titre (Official Video)", "listened": 180})
        s = wrapped.stats("week", now=datetime(2026, 11, 27))
        self.assertEqual(len(s["discoveries"]), wrapped.TOP_N)
        self.assertEqual(s["discovery_count"], wrapped.TOP_N + 2)

    def test_comeback_uses_last_play_before_period_and_first_play_within_it(self):
        for day in (1, 10):
            wrapped.append_play({"t": datetime(2026, 11, day).timestamp(), "artist": "Little Simz",
                                 "title": "Open Arms (Official Video)", "listened": 180})
        s = wrapped.stats("week", now=datetime(2026, 11, 27))
        self.assertEqual(s["comeback"]["title"], "Open Arms")
        self.assertEqual(s["comeback"]["gap_days"], 15)
        self.assertEqual(s["comeback"]["date"], "2026-11-25")
        self.assertIsNone(wrapped.stats("all", now=datetime(2026, 11, 27))["comeback"])

    def test_bad_line_is_skipped(self):
        with open(wrapped.HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write('{"t": 1, "tit\n')
        self.assertEqual(len(wrapped.load_history()), 5)


if __name__ == "__main__":
    unittest.main()
