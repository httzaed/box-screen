import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import wrapped


class CleanTests(unittest.TestCase):
    def test_titles(self):
        self.assertEqual(wrapped.clean_title("Open Arms ft.  deela", "Little Simz"), ("Open Arms", ["Deela"]))
        self.assertEqual(wrapped.clean_title("Video (Visualizer)  Lenae ft.  ravyn", "KAYTRANADA"), ("Video", ["Ravyn Lenae"]))
        self.assertEqual(wrapped.clean_title("Video (Visualizer) ft. Ravyn Lenae", "KAYTRANADA"), ("Video", ["Ravyn Lenae"]))
        self.assertEqual(wrapped.clean_title("B.M.S (by my side) (Clip Officiel)", "Rambo Goyard")[0], "B.M.S (by my side)")
        self.assertEqual(wrapped.clean_title("Kali Uchis – telepatía [Official Music Video]", "KALI UCHIS")[0], "telepatía")
        self.assertEqual(wrapped.clean_title("Sober | A COLORS SHOW", "Mahalia")[0], "Sober")
        self.assertEqual(wrapped.clean_title("Girl Like Me + Kaytranada", "PinkPantheress"), ("Girl Like Me", ["Kaytranada"]))

    def test_chaines_qui_publient_les_autres(self):
        self.assertEqual(wrapped.chaine("COLORS", "Little Simz - Backseat | A COLORS SHOW"), ("Little Simz", "Backseat"))
        self.assertEqual(wrapped.chaine("Elevator Music", "Kaytranada (DJ Set) - Elevator Music"), ("Kaytranada", "DJ Set"))
        self.assertEqual(wrapped.chaine("Mahalia", "Sober | A COLORS SHOW"), ("Mahalia", "Sober | A COLORS SHOW"))
        self.assertEqual(wrapped.chaine("COLORS", "Un live sans tiret"), ("COLORS", "Un live sans tiret"))
        row = wrapped._prepare([{"t": 1, "artist": "COLORS", "title": "La Rvfleuze - Argent Sale | A COLORS SHOW",
                                 "duration": 200, "lyrics": ""}])
        self.assertEqual([(r["a"], r["ti"]) for r in row], [("La Rvfleuze", "Argent Sale")])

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

    def test_depuis_le_debut_meme_quand_windows_refuse_1970(self):
        # Sous Windows, datetime(1970, 1, 2).timestamp() lève OSError 22 : la vue « Depuis le début » plantait
        class Refuse(datetime):
            def timestamp(self):
                raise OSError(22, "Invalid argument")
        wrapped.append_play({"t": datetime(2026, 11, 10).timestamp(), "artist": "Little Simz",
                             "title": "Open Arms (Official Video)", "listened": 180})
        self.assertEqual(wrapped._secondes(Refuse(1970, 1, 2)), 0.0)
        debut, fin, label = wrapped._period_bounds("all", 0, datetime(2026, 11, 27))
        self.assertEqual(debut, datetime(1970, 1, 2))
        with patch.object(wrapped, "_period_bounds", return_value=(Refuse(1970, 1, 2), fin, label)):
            s = wrapped.stats("all", now=datetime(2026, 11, 27))
        self.assertGreaterEqual(s["totals"]["plays"], 1)                    # rien n'est perdu, et pas d'OSError
        self.assertEqual(s["totals"]["plays"], len(wrapped._prepare(wrapped.load_history())))

    def test_vs_previous_compares_same_elapsed_time(self):
        # Semaine d'avant : une écoute le mardi 17, une le samedi 21
        for d in (17, 21):
            wrapped.append_play({"t": datetime(2026, 11, d, 20).timestamp(), "artist": "Little Simz",
                                 "title": "Gorilla (Official Video)", "listened": 600})
        s = wrapped.stats("week", 0, now=datetime(2026, 11, 26, 12))     # jeudi midi
        vp = s["vs_previous"]
        self.assertTrue(vp["partial"])
        self.assertEqual(vp["minutes"], 10)                     # seulement le mardi
        self.assertEqual(vp["top_artist"], "Little Simz")
        full = wrapped.stats("week", -1, now=datetime(2026, 11, 26, 12))
        self.assertFalse(full["vs_previous"]["partial"])

    def test_year_timeline_has_every_month(self):
        s = wrapped.stats("year", 0, now=datetime(2026, 11, 27))
        self.assertEqual([b["date"] for b in s["timeline"]][:2], ["2026-01", "2026-02"])
        self.assertEqual(len(s["timeline"]), 11)                 # janvier à novembre
        self.assertEqual(s["timeline"][-1]["label"], "nov. 2026")

    def test_peak_hour_is_the_hour_of_the_record_day(self):
        wrapped.append_play({"t": datetime(2026, 11, 26, 9).timestamp(), "artist": "Little Simz",
                             "title": "Gorilla (Official Video)", "listened": 60})
        for h in range(3):                                      # beaucoup plus tôt dans la semaine, à 14 h
            wrapped.append_play({"t": datetime(2026, 11, 24, 14, h * 10).timestamp(), "artist": "Little Simz",
                                 "title": "Gorilla (Official Video)", "listened": 300})
        s = wrapped.stats("week", 0, now=datetime(2026, 11, 27))
        self.assertEqual(s["peak"]["date"], "2026-11-24")
        self.assertEqual(s["peak"]["hour"], 14)

    def test_bad_line_is_skipped(self):
        with open(wrapped.HISTORY_FILE, "a", encoding="utf-8") as f:
            f.write('{"t": 1, "tit\n')
        self.assertEqual(len(wrapped.load_history()), 5)


class TrackerTests(unittest.TestCase):
    """Un morceau qui repart à 0 compte comme une nouvelle écoute."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(wrapped, "HISTORY_FILE", Path(self.tmp.name) / "h.jsonl")
        self.p.start()
        self.clock = 1000.0
        self.c = patch.object(wrapped.time, "monotonic", lambda: self.clock)
        self.c.start()
        self.tr = wrapped.Tracker()
        self.tr._sample_extras = lambda: None

    def tearDown(self):
        self.c.stop(); self.p.stop(); self.tmp.cleanup()

    def run_ticks(self, positions, src="youtube", dur=200.0):
        for pos in positions:
            self.clock += 2.0
            song = {"src": src, "app": src, "artist": "Little Simz", "title": "Gorilla",
                    "position": pos, "duration": dur, "vid": None}
            with patch.object(wrapped.Tracker, "_now_playing", staticmethod(lambda s=song: s)):
                self.tr.tick()

    def plays(self):
        self.tr._finish()
        return wrapped.load_history()

    def test_restart_from_zero(self):
        self.run_ticks([2 + 2 * i for i in range(30)] + [2, 4] + [6 + 2 * i for i in range(20)])
        self.assertEqual(len(self.plays()), 2)

    def test_windows_position_stuck_on_repeat(self):
        self.run_ticks([0.0] * 200, src="smtc", dur=200.0)     # 398 s écoutés, position jamais mise à jour
        self.assertEqual(len(self.plays()), 2)


if __name__ == "__main__":
    unittest.main()
