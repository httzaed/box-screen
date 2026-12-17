"""Les paroles restent calées d'une écoute à l'autre.

Ce qui obligeait à recaler : paroles re-téléchargées à chaque écoute (autre version, autres heures),
même morceau rangé sous deux noms (Windows / extension), calibreur qui déplaçait les paroles de
plusieurs dizaines de secondes ou leur donnait une fausse vitesse.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import lyrics_calibrator as lc
import lyrics_source as ls

LINES = [[10.0, "first line"], [20.0, "second line"], [30.0, "third line"]]
OTHER = [(11.5, "first line"), (21.5, "second line"), (31.5, "third line")]


class Base(unittest.TestCase):
    def setUp(self):
        self.cache = {}
        self.enterContext(patch.object(ls, "_get_disk_cache", return_value=self.cache))
        self.enterContext(patch.object(ls, "_mark_cache_dirty"))
        self.enterContext(patch.object(ls, "_flush_cache_if_dirty"))

    def entry(self, artist, title, **more):
        self.cache[ls._cache_key(artist, title)] = {"artist": artist, "title": title, "offset": 0.5, **more}
        return self.cache[ls._cache_key(artist, title)]


class SameLyricsEveryPlay(Base):
    def test_saved_synced_lyrics_are_reused_without_any_search(self):
        self.entry("A", "B", synced=LINES, offset=14.0, offset_source="manual")
        with patch.object(ls, "_lrclib_get", side_effect=AssertionError("réseau")), \
                patch.object(ls.threading, "Thread", side_effect=AssertionError("recherche en arrière-plan")):
            lyrics = ls._load_lyrics_for("A", "B", "video", fast_first=True)
        self.assertEqual(lyrics["synced"], [tuple(l) for l in LINES])
        self.assertIs(ls._apply_lyrics_refinement(lyrics), lyrics)
        self.assertEqual(ls._load_offset("A", "B"), (14.0, True))

    def test_plain_only_cache_still_searches(self):
        self.entry("A", "B", synced=[[None, "plain"]])
        with patch.object(ls, "_lrclib_get", return_value=None) as search, \
                patch.object(ls, "_genius_fetch", return_value=None), \
                patch.object(ls, "_lyrics_ovh_get", return_value=None):
            self.assertIsNone(ls._load_lyrics_for("A", "B", None, fast_first=True))
        search.assert_called()

    def test_search_cannot_swap_lyrics_under_a_tuned_offset(self):
        entry = self.entry("A", "B", synced=LINES, offset=14.0, offset_source="manual")
        self.assertFalse(ls._set_cached_lyrics("A", "B", OTHER, "", 0.5))
        self.assertEqual(entry["synced"], LINES)
        self.assertTrue(ls._set_cached_lyrics("A", "B", OTHER, "", 0.5, force=True))   # menu des paroles
        self.assertEqual(self.cache[ls._cache_key("A", "B")]["synced"], OTHER)
        self.assertEqual(self.cache[ls._cache_key("A", "B")]["offset"], 14.0)

    def test_untuned_song_can_still_get_better_lyrics(self):
        self.entry("A", "B", synced=LINES)
        self.assertTrue(ls._set_cached_lyrics("A", "B", OTHER, "", 0.5, source="lrclib_fast"))
        self.assertEqual(self.cache[ls._cache_key("A", "B")]["source"], "lrclib")

    def test_displayed_fast_result_is_what_the_cache_keeps(self):
        fast = {"synced": list(OTHER), "plain": "", "source": "lrclib_fast"}
        full = {"synced": [tuple(l) for l in LINES], "plain": "", "source": "lrclib"}
        jobs = []

        class Deferred:
            def __init__(self, target, **kwargs):
                jobs.append(target)

            def start(self):
                pass

        real = ls._load_lyrics_for
        with patch.object(ls, "_load_lyrics_fast", return_value=fast), \
                patch.object(ls, "_load_lyrics_for",
                             side_effect=lambda a, t, v, fast_first=False, **kw:
                             real(a, t, v, True) if fast_first else full), \
                patch.object(ls.threading, "Thread", Deferred), \
                patch.object(ls, "score_lyrics_candidate", return_value=(50, {})):
            shown = ls._load_lyrics_for("A", "B", None, True)
            jobs.pop()()                      # recherche complète : pas mieux notée, rien ne change
        self.assertIs(ls._apply_lyrics_refinement(shown), shown)
        self.assertEqual(self.cache[ls._cache_key("A", "B")]["synced"], OTHER)

    def test_resync_hotkey_keeps_the_saved_offset(self):
        self.entry("A", "B", synced=LINES, offset=14.0, offset_source="manual")
        with patch.object(ls, "_state", {"artist": "A", "title": "B"}), \
                patch.object(ls, "_calibrated_offset", 14.0):
            ls.resync()
            self.assertEqual(ls._calibrated_offset, 14.0)

    def test_auto_button_ignores_a_far_measurement(self):
        entry = self.entry("A", "B", synced=LINES, offset=0.0, offset_source="manual", auto_offset_raw=-47.85)
        with patch.object(lc.calibrator, "note_auto"):
            self.assertIsNone(ls.reset_offset_to_auto("A", "B"))
        self.assertNotIn("offset_source", entry)


class OneNamePerSong(Base):
    WINDOWS = ("KAYTRANADA", "KAYTRANADA - Witchy (feat. Childish Gambino) [Official Video]")
    YOUTUBE = ("KAYTRANADA", "Witchy (feat. Childish Gambino) [Official Video]")

    def test_settings_follow_the_song_to_its_youtube_name(self):
        self.entry(*self.WINDOWS, synced=LINES, offset=9.2, offset_source="manual")
        self.assertTrue(ls._adopt_song_settings(self.WINDOWS, self.YOUTUBE))
        got = self.cache[ls._cache_key(*self.YOUTUBE)]
        self.assertEqual((got["offset"], got["offset_source"], got["synced"], got["title"]),
                         (9.2, "manual", LINES, self.YOUTUBE[1]))
        self.assertEqual(ls._load_offset(*self.YOUTUBE), (9.2, True))

    def test_existing_youtube_settings_win(self):
        self.entry(*self.WINDOWS, synced=LINES, offset=9.2, offset_source="manual")
        mine = self.entry(*self.YOUTUBE, synced=LINES, offset=14.0, offset_source="manual")
        self.assertFalse(ls._adopt_song_settings(self.WINDOWS, self.YOUTUBE))
        self.assertEqual(mine["offset"], 14.0)

    def test_nothing_to_take_from_an_untuned_name(self):
        self.entry(*self.WINDOWS, synced=LINES)
        self.assertFalse(ls._adopt_song_settings(self.WINDOWS, self.YOUTUBE))
        self.assertNotIn(ls._cache_key(*self.YOUTUBE), self.cache)


class WhoeverSeesTheSongFirst(Base):
    """Windows ou l'extension peut annoncer le morceau en premier : même résultat dans les deux cas."""
    WINDOWS = ("Ruthee", "Ruthee - Zoblazo (Live Session)", 0.2)
    YOUTUBE = ("vid", "Ruthee", "Zoblazo (Live Session)")

    def play(self, steps, windows=None, playing=True):
        frames, now = [], 100.0
        titles = self.titles = []
        steps = iter(steps)

        def advance(_):
            nonlocal now, windows
            frames.append((ls.get_state(), ls._calibrated_offset))
            titles.append(frames[-1][0]["title"] if frames[-1][0] else None)
            step = next(steps, None)
            if step is None:
                ls._running = False
                return
            now, packet, windows = step
            if packet:
                ls.set_youtube_position(*packet)

        with (patch.multiple(ls, _running=True, _state=None, _youtube_pos=None, _youtube_pos_t=None,
                             _youtube_artist=None, _youtube_title=None, _youtube_video_id=None,
                             _youtube_last_video_id=None, _youtube_video_ids_seen={},
                             _youtube_captions_tried=False, _youtube_moved_t=None, _youtube_duration=None,
                             _calibrated_offset=None, _calibrated_speed=1.0),
              patch.object(ls.time, "monotonic", side_effect=lambda: now),
              patch.object(ls.time, "sleep", side_effect=advance),
              patch("bpm_source._get_now_playing", return_value=None),
              patch.object(ls, "_winrt_fetch", side_effect=lambda: windows),
              patch.object(ls, "_lrclib_get", side_effect=AssertionError("réseau")),
              patch.object(ls, "_align_state"), patch.object(ls, "_karaoke_for"),
              patch.object(ls, "_translation_for"), patch.object(ls, "_is_playing", return_value=playing)):
            ls._run()
        return frames

    def both_orders(self):
        windows_first = self.play([(101.5, (*self.YOUTUBE, 1.5), self.WINDOWS),
                                   (102.0, (*self.YOUTUBE, 2.0), self.WINDOWS)], windows=self.WINDOWS)
        self.assertEqual(self.titles[0], self.WINDOWS[1])         # Windows a bien annoncé le morceau en premier
        extension_first = self.play([(101.5, (*self.YOUTUBE, 1.5), self.WINDOWS),
                                     (102.0, (*self.YOUTUBE, 2.0), self.WINDOWS)])
        self.assertEqual(self.titles[0], None)
        return windows_first[-1], extension_first[-1]

    def test_same_lyrics_and_offset_in_both_orders(self):
        self.entry("ruthee", self.WINDOWS[1], synced=OTHER, offset=15.0, offset_source="manual")
        self.entry("ruthee", self.YOUTUBE[2], synced=LINES, offset=15.1, offset_source="manual")
        for state, offset in self.both_orders():
            self.assertEqual((state["title"], offset, state["lines"]),
                             (self.YOUTUBE[2], 15.1, [tuple(l) for l in LINES]))

    def test_offset_tuned_under_the_windows_name_is_not_lost(self):
        for order in (0, 1):
            self.cache.clear()
            self.entry("ruthee", self.WINDOWS[1], synced=OTHER, offset=15.0, offset_source="manual")
            state, offset = self.both_orders()[order]
            self.assertEqual((state["title"], offset, state["lines"]), (self.YOUTUBE[2], 15.0, OTHER))


class ExtensionGoesQuiet(WhoeverSeesTheSongFirst):
    """L'extension se tait quelques secondes en plein morceau : rien ne doit bouger à l'écran."""
    # L'extension réécrit le titre (« ft. » déplacé) : les deux noms ne se comparent pas lettre à lettre.
    WINDOWS = ("Kaytranada", "KAYTRANADA - Video (Visualizer) ft. Ravyn Lenae", 0.065776)
    YOUTUBE = ("vid", "KAYTRANADA", "Video (Visualizer)  Lenae ft.  ravyn")
    BON = "Video (Visualizer) ft. Ravyn Lenae"     # le nom réparé (titres.py) ; les réglages sont sous l'ancien

    def quiet(self, playing=True):
        self.entry("kaytranada", self.YOUTUBE[2], synced=LINES, offset=-2.0, offset_source="manual")
        steps = [(101.0, (*self.YOUTUBE, 20.0), self.WINDOWS),
                 (103.0, (*self.YOUTUBE, 22.0), self.WINDOWS),
                 (106.5, None, self.WINDOWS),          # 3,5 s sans nouvelles de l'extension
                 (109.0, None, self.WINDOWS),
                 (111.0, None, self.WINDOWS),
                 (112.0, (*self.YOUTUBE, 31.0), self.WINDOWS)]
        with patch.object(ls, "_load_lyrics_for", wraps=ls._load_lyrics_for) as load:
            frames = self.play(steps, playing=playing)
        return frames, load

    def test_same_song_same_lyrics_and_the_clock_keeps_running(self):
        frames, load = self.quiet()
        self.assertEqual(load.call_count, 1)                      # un seul chargement : pas de va-et-vient
        self.assertEqual(self.titles[1:], [self.BON] * 6)
        self.assertEqual([round(state["raw_position"], 1) for state, _ in frames[1:]],
                         [20.0, 22.0, 25.5, 28.0, 30.0, 31.0])
        self.assertTrue(all(state["lines"] and offset == -2.0 for state, offset in frames[1:]))

    def test_paused_video_stays_where_it_stopped(self):
        with patch.object(ls, "youtube_playing", return_value=False):
            frames, load = self.quiet(playing=False)
        self.assertEqual(load.call_count, 1)
        self.assertEqual([round(state["raw_position"], 1) for state, _ in frames[1:]],
                         [20.0, 22.0, 22.0, 22.0, 22.0, 31.0])

    def test_another_song_in_windows_still_takes_over(self):
        self.entry("kaytranada", self.YOUTUBE[2], synced=LINES)
        other = ("Other Artist", "Next song", 1.0)
        self.entry("other artist", "Next song", synced=OTHER)
        self.play([(101.0, (*self.YOUTUBE, 20.0), self.WINDOWS),
                   (106.5, None, other), (109.0, None, other)])
        self.assertEqual(self.titles[1:], [self.BON, "Next song", "Next song"])

    both_orders = None
    test_same_lyrics_and_offset_in_both_orders = None
    test_offset_tuned_under_the_windows_name_is_not_lost = None


class RepairOldAutoSettings(unittest.TestCase):
    def repair(self, data):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ls, "_cache_db_path", lambda: Path(tmp) / "lyrics_cache.db"), \
                patch.object(ls, "_cache_dirty", False):
            count = ls._repair_auto_settings(data)
            return count, ls._cache_dirty

    def test_false_speeds_and_impossible_offsets_are_removed_once(self):
        data = {
            # réglé à la main à 0, fausse vitesse trouvée avec un décalage de -28 s : la vitesse part
            "manual": {"offset": 0.0, "offset_source": "manual", "speed": 1.202, "auto_offset_raw": -28.35},
            # vitesse cohérente avec le réglage manuel : gardée
            "real": {"offset": -8.0, "offset_source": "manual", "speed": 1.082, "auto_offset_raw": -9.05},
            # auto + fausse vitesse : décalage et vitesse partent
            "auto": {"offset": -33.58, "offset_source": "auto", "speed": 1.058, "auto_offset_raw": -33.5,
                     "synced": LINES},
            # auto qui placerait la 1re ligne 34 s avant le début : impossible
            "early": {"offset": -44.7, "offset_source": "auto", "auto_offset_raw": -44.65, "synced": LINES},
            # petits réglages auto et intros de clip : intacts
            "fine": {"offset": 0.12, "offset_source": "auto", "auto_offset_raw": 0.2, "synced": LINES},
            "intro": {"offset": 30.15, "offset_source": "auto", "auto_offset_raw": 30.2, "synced": LINES},
            "clip": {"offset": 14.0, "offset_source": "manual", "synced": LINES},
        }
        count, dirty = self.repair(data)
        self.assertEqual(count, 3)
        self.assertTrue(dirty)
        self.assertEqual((data["manual"]["offset"], data["manual"].get("speed")), (0.0, None))
        self.assertEqual(data["manual"]["speed_rejected"], 1.202)
        self.assertEqual((data["real"]["speed"], data["real"]["speed_ok"]), (1.082, 1))
        for key in ("auto", "early"):
            self.assertNotIn("offset_source", data[key])
            self.assertEqual(ls_offset(data[key]), None)
        self.assertEqual(data["fine"]["offset"], 0.12)
        self.assertEqual(data["intro"]["offset"], 30.15)
        self.assertEqual(data["clip"]["offset"], 14.0)
        self.assertEqual(self.repair(data), (0, False))          # deuxième lancement : plus rien à faire


def ls_offset(entry):
    """Décalage que _load_offset appliquerait à cette entrée."""
    with patch.object(ls, "_get_disk_cache", return_value={ls._cache_key("a", "b"): entry}):
        return ls._load_offset("a", "b")[0]


class CalibratorStaysClose(unittest.TestCase):
    def song(self, **kw):
        cal = lc.Calibrator()
        cal.song = lc._Song("k", "a", "t", [(4, "hello")], False, None, **kw)
        cal.song.cnt[:600] = 1
        return cal

    def evaluate(self, cal, result):
        with patch.object(lc, "best_lag", return_value=result) as search, \
                patch.object(lc, "best_speed", return_value=None), \
                patch.object(cal, "_use") as apply, patch.object(cal, "_learn_lines"):
            cal._evaluate(10)
            cal.song.cnt[600:700] = 1
            cal._evaluate(30)
        return search, apply

    def test_search_stays_around_the_offset_in_place(self):
        search, apply = self.evaluate(self.song(ref=14.0), (14.3, 0.8, 0.3))
        self.assertEqual(search.call_args.args[3:], (12.5, 15.5))
        apply.assert_called_once_with(14.3, 0.8, 1.0)

    def test_best_match_on_the_edge_is_not_applied(self):
        for far in (1.5, -1.5, 1.9, -47.85):
            _, apply = self.evaluate(self.song(), (far + lc.FEATURE_DELAY, 0.8, 0.3))
            apply.assert_not_called()

    def test_offset_in_place_stays_without_a_clear_gain(self):
        with patch.object(lc, "score_at", return_value=0.78):     # presque aussi bien que le meilleur (0,80)
            _, apply = self.evaluate(self.song(ref=14.0), (14.5, 0.8, 0.3))
        apply.assert_called_once_with(14.0, 0.78, 1.0)
        with patch.object(lc, "score_at", return_value=0.3):      # nettement moins bien : on bouge
            _, apply = self.evaluate(self.song(ref=14.0), (14.5, 0.8, 0.3))
        apply.assert_called_once_with(14.5, 0.8, 1.0)

    def test_speed_needs_stronger_evidence_near_the_offset_in_place(self):
        cal = self.song(ref=2.0)
        cal.song.cnt[:1000] = 1                                   # 50 s écoutées
        with patch.object(lc, "best_lag", return_value=None), \
                patch.object(lc, "best_speed", return_value=(2.5, 0.9, 0.27, 0.2)) as speed, \
                patch.object(cal, "_use") as apply, patch.object(cal, "_learn_lines"):
            cal._evaluate(100)
            cal.song.cnt[1000:1100] = 1
            cal._evaluate(200)
        self.assertEqual(speed.call_args.args[4:], (-4.0, 8.0))
        apply.assert_not_called()                                 # 0,27 < 0,30

    def test_weaker_measure_does_not_replace_the_applied_one(self):
        cal = self.song()
        cal.song.applied, cal.song.applied_score = 0.1, 0.4
        with patch.object(ls, "set_auto_offset", return_value=True) as store, \
                patch.object(lc, "bias_for", return_value=0.0), patch.object(lc, "_device", return_value="x"):
            cal._use(0.6, 0.25)
            store.assert_not_called()
            cal._use(0.6, 0.45)
            store.assert_called_once()
        self.assertEqual((cal.song.applied, cal.song.applied_score), (0.6, 0.45))

    def test_previous_listen_is_the_starting_point(self):
        entry = {"offset": 0.35, "offset_source": "auto", "auto_offset_raw": 0.4, "auto_score": 0.33}
        state = {"artist": "a", "title": "t", "lines": [(4, "hello")]}
        cal = lc.Calibrator()
        with patch.object(ls, "_get_disk_cache", return_value={ls._cache_key("a", "t"): entry}):
            cal._new_song(state)
        self.assertEqual((cal.song.ref, cal.song.applied, cal.song.applied_score), (0.4, 0.35, 0.33))

    def test_outliers_do_not_teach_a_device_bias(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lc, "STATE_FILE", Path(tmp) / "c.json"):
            lc._save_learning({"bias": {"Casque": [{"diff": -0.1}, {"diff": -0.1}, {"diff": 1.15}, {"diff": 2.0},
                                                    {"diff": -0.05}]}})
            self.assertAlmostEqual(lc.bias_for("Casque"), -0.1, places=2)
            self.assertIsNone(lc.record_bias("Casque", 1.0, 0.0))


class AlignedKaraokeSetsTheOffset(Base):
    """Karaoké aligné : les mots sont rangés en heure LRC avec lrc = a * audio + b.
    Ils ne tombent sur la voix qu'avec vitesse 1 / a et décalage -b / a, quoi que dise le calibreur."""

    def aligned(self, **more):
        from karaoke_align import signature
        return self.entry("A", "B", synced=LINES, karaoke_aligned={
            "sig": signature(LINES), "at": 1000.0, "lines": {}, "recalage": {"a": 1.0, "b": -2.4}}, **more)

    def test_alignment_gives_offset_and_speed(self):
        self.aligned(offset=0.5)
        self.assertEqual(ls.aligned_setting("A", "B"), (2.4, 1.0))
        self.assertEqual(ls._load_offset("A", "B"), (2.4, True))
        self.assertEqual(ls._load_speed("A", "B"), 1.0)
        self.assertEqual(ls._offset_source("A", "B"), "aligned")

    def test_alignment_beats_old_manual_and_auto(self):
        self.aligned(offset=3.4, offset_source="manual")              # réglé à l'oreille avant l'alignement
        self.assertEqual(ls._load_offset("A", "B"), (2.4, True))
        entry = self.aligned(offset=1.5, offset_source="auto", speed=1.03)
        self.assertEqual(ls._load_offset("A", "B"), (2.4, True))
        self.assertEqual(ls._load_speed("A", "B"), 1.0)
        self.assertFalse(ls.set_auto_offset("A", "B", 0.9, 0.9, 0.8))   # le calibreur ne déplace plus rien
        self.assertEqual((entry["offset"], entry["auto_offset_raw"]), (1.5, 0.9))
        self.assertEqual(ls._load_offset("A", "B"), (2.4, True))

    def test_manual_after_alignment_wins_and_auto_comes_back(self):
        self.aligned()
        with patch.object(ls.time, "time", return_value=2000.0):
            ls.set_song_offset("A", "B", 3.0)
        self.assertIsNone(ls.aligned_setting("A", "B"))
        self.assertEqual(ls._load_offset("A", "B"), (3.0, True))
        self.assertEqual(ls.reset_offset_to_auto("A", "B"), 2.4)        # bouton Auto
        self.assertEqual(ls._load_offset("A", "B"), (2.4, True))

    def test_speed_from_the_fit(self):
        from karaoke_align import signature
        self.entry("A", "B", synced=LINES, karaoke_aligned={
            "sig": signature(LINES), "at": 1.0, "lines": {}, "recalage": {"a": 0.98, "b": -1.0}})
        offset, speed = ls.aligned_setting("A", "B")
        # mot aligné à 30 s dans l'audio -> heure LRC 0,98 * 30 - 1 -> affiché pile à 30 s
        self.assertAlmostEqual((0.98 * 30 - 1.0) * speed + offset, 30.0, places=1)

    def test_changed_lyrics_drop_the_alignment(self):
        entry = self.aligned(offset=1.0, offset_source="auto")
        entry["synced"] = OTHER
        self.assertIsNone(ls.aligned_setting("A", "B"))
        self.assertEqual(ls._load_offset("A", "B"), (1.0, True))

    def test_alignment_arriving_moves_the_playing_song(self):
        self.aligned(offset=0.0, offset_source="auto")
        with patch.object(ls, "_state", {"artist": "A", "title": "B"}), \
                patch.object(ls, "_calibrated_offset", 0.0), patch.object(ls, "_calibrated_speed", 1.03):
            self.assertEqual(ls._apply_aligned_now("A", "B"), (2.4, 1.0))
            self.assertEqual((ls._calibrated_offset, ls._calibrated_speed), (2.4, 1.0))

    def test_calibrator_only_measures_aligned_songs(self):
        self.aligned(offset=0.5)
        cal = lc.Calibrator()
        cal._new_song({"artist": "A", "title": "B", "lines": LINES})
        self.assertTrue(cal.song.manual)
        self.assertEqual(cal.song.manual_offset, 2.4)


if __name__ == "__main__":
    unittest.main()
