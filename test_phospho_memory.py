from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import phospho_memory as memory


class Mood(unittest.TestCase):
    def test_bulle_vocale_reste_jusqua_la_fin_de_lecture(self):
        with TemporaryDirectory() as tmp, patch.object(memory, "_companion", None), \
                patch.object(memory, "FILE", Path(tmp) / "memory.json"), \
                patch.object(memory.time, "time", return_value=100) as clock:
            memory.speak_exchange("Une réponse longue.", question="Raconte.", music={},
                                  ticket="lecture", spoken=True, label="Souvenir")
            spoken = memory.state(dict)
            clock.return_value = 110
            memory.speak("Une annonce écrite.")
            memory.finish_exchange("ancien")
            during = memory.state(dict)
            self.assertEqual(during["id"], spoken["id"])
            self.assertEqual(during["text"], spoken["text"])
            self.assertEqual(during["label"], "Souvenir")
            self.assertGreater(during["voice_ms"], 0)
            memory.finish_exchange("lecture")
            self.assertEqual(memory.state(dict)["text"], "Une annonce écrite.")

    def test_bulle_vocale_courte_reste_lisible_apres_lecture(self):
        with TemporaryDirectory() as tmp, patch.object(memory, "_companion", None), \
                patch.object(memory, "FILE", Path(tmp) / "memory.json"), \
                patch.object(memory.time, "time", return_value=100) as clock:
            memory.speak("Salut !", voice_ticket="lecture")
            clock.return_value = 102
            memory.finish_exchange("lecture")
            self.assertEqual(memory.state(dict)["voice_ms"], 5000)
            clock.return_value = 108
            self.assertEqual(memory.state(dict)["text"], "")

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


class MirrorHours(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.path = folder / "memory.json"
        self.enterContext(patch.object(memory, "FILE", self.path))
        self.enterContext(patch.object(memory, "_companion", None))
        self.enterContext(patch("phospho_humeur.FILE", folder / "mood.json"))
        self.enterContext(patch("phospho_humeur._instance", None))
        self.now = datetime(2026, 12, 4, 14, 14).timestamp()
        self.clock = self.enterContext(patch.object(memory.time, "time", return_value=self.now))
        self.idle = self.enterContext(patch("karaoke_align.user_idle", return_value=15))
        self.game = self.enterContext(patch("phospho_humeur.in_game", return_value=False))
        self.voice = self.enterContext(patch("phospho_voice.status", return_value={"hidden": False, "phase": "repos"}))
        self.sample = self.enterContext(patch.object(memory._mirror_random, "sample", return_value=[10, 14, 17, 22]))

    def poll(self):
        return memory.state(dict, allow_mirror=True)

    def test_dashboard_and_desktop_share_a_single_alert_and_point(self):
        import phospho_humeur
        alert = self.poll()
        self.assertIn("14h14", alert["text"])
        self.assertEqual(self.poll()["id"], alert["id"])
        self.assertEqual(phospho_humeur.snapshot()["score"], 55)
        self.assertTrue(memory.like(alert["like_id"]))
        self.assertFalse(memory.like(alert["like_id"]))
        self.assertEqual(phospho_humeur.snapshot()["score"], 56)
        with patch.object(memory, "_companion", None):
            self.assertEqual(self.poll()["text"], "")

    def test_no_alert_outside_slots_away_during_a_match_or_while_busy(self):
        self.clock.return_value = self.now - 1
        self.assertEqual(self.poll()["text"], "")
        self.clock.return_value = self.now
        self.idle.return_value = memory.MIRROR_IDLE_LIMIT
        self.assertEqual(self.poll()["text"], "")
        self.idle.return_value = 15
        self.game.return_value = True
        self.assertEqual(self.poll()["text"], "")
        self.game.return_value = False
        self.voice.return_value["phase"] = "lecture"
        self.assertEqual(self.poll()["text"], "")
        self.voice.return_value.update(phase="repos", hidden=True)
        self.assertEqual(self.poll()["text"], "")
        self.voice.return_value["hidden"] = False
        self.assertIn("14h14", self.poll()["text"])

    def test_missing_the_click_has_no_effect(self):
        import phospho_humeur
        alert = self.poll()
        self.clock.return_value += memory.LIKE_WINDOW
        self.assertFalse(memory.like(alert["like_id"]))
        self.assertIsNone(self.poll()["like_id"])
        self.assertEqual(phospho_humeur.snapshot()["score"], 55)

    def test_schedule_stays_hidden_and_survives_restart_then_rotates(self):
        self.clock.return_value = datetime(2026, 12, 4, 9, 9).timestamp()
        quiet = self.poll()
        self.assertEqual(quiet["text"], "")
        self.assertNotIn("mirror_plan", quiet)
        self.sample.assert_called_once()
        self.clock.return_value = self.now
        with patch.object(memory, "_companion", None):
            self.assertIn("14h14", self.poll()["text"])
        self.sample.assert_called_once()
        self.sample.side_effect = [[10, 14, 17, 22], [9, 11, 19, 21]]
        self.clock.return_value = datetime(2026, 12, 5, 9, 9).timestamp()
        self.assertIn("9h09", self.poll()["text"])
        self.assertEqual(self.sample.call_count, 3)


class MusicBets(unittest.TestCase):
    artist = "Test Artist"
    now = 100 * memory.DAY

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.pet = memory.Companion(Path(folder) / "memory.json")
        self.pet.data["request"] = {"at": self.now}
        self.history = []
        self.enterContext(patch.object(memory.wrapped, "load_history", return_value=self.history))
        self.enterContext(patch.object(memory.wrapped, "load_exclude",
                                       return_value={"include": [], "artists": [], "titles": []}))
        self.enterContext(patch.object(memory.wrapped, "_songs_with_lyrics", return_value=set()))
        self.mood = self.enterContext(patch("phospho_humeur.record"))

    def listen(self, sessions):
        for i, session in enumerate(sessions):
            elapsed = i * 3600 + 1
            for title in session:
                artist = "" if title == "Interruption" else self.artist
                self.history.append({"artist": artist, "title": title, "t": elapsed,
                                     "listened": 180, "duration": 180})
                elapsed += 180

    def play(self, title, offset, position):
        self.pet.update({"playing": True, "artist": self.artist, "title": title,
                         "raw_position": position, "duration": 180}, self.now + offset)

    def play_to_the_end(self, title, offset):
        for position in range(0, 174, 10):
            self.play(title, offset + position, position)
        self.play(title, offset + 174, 174)

    def test_previous_track_changes_the_prediction_and_the_result_is_counted_once(self):
        self.listen([("Intro", "Pont", "Finale")] * 3 + [("Autre", "Pont", "Sortie")] * 5)
        self.play("Intro", 0, 176)
        self.play_to_the_end("Pont", 4)
        self.assertIn("Finale", self.pet.message)
        self.play("Finale", 184, 0)
        self.play("Finale", 185, 1)
        self.assertEqual((self.pet.data["wins"], self.pet.data["bets"]), (1, 1))
        self.mood.assert_called_once_with("pari_gagne", self.now + 184)

    def test_uncertain_or_interrupted_sequences_do_not_trigger_a_bet(self):
        self.listen([("Intro", "Pont", "Finale")] * 3 + [("Intro", "Pont", "Sortie")] * 2
                    + [("Intro", "Pont", "Interruption", "Finale")] * 4)
        self.play("Intro", 0, 177)
        self.play_to_the_end("Pont", 3)
        self.assertIsNone(self.pet.bet)

    def test_a_break_cancels_the_bet_without_scoring_it(self):
        self.listen([("Intro", "Pont", "Finale")] * 3)
        self.play("Intro", 0, 178)
        self.play_to_the_end("Pont", 2)
        self.assertIsNotNone(self.pet.bet)
        self.play("Finale", 240, 0)
        self.assertNotIn("bets", self.pet.data)
        self.assertIsNone(self.pet.previous)
        self.mood.assert_not_called()

    def test_repeated_track_can_resolve_a_bet(self):
        self.listen([("Intro", "Pont", "Pont")] * 3)
        self.play("Intro", 0, 178)
        self.play_to_the_end("Pont", 2)
        self.assertIsNotNone(self.pet.bet)
        self.play("Pont", 182, 0)
        self.assertEqual(self.pet.data["wins"], 1)


class SavedLyrics(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        pet = memory.Companion(Path(folder) / "memory.json")
        self.verse = "Je connais ce refrain"
        pet.learn("Artiste", "Morceau", self.verse, 100)
        self.enterContext(patch.object(memory, "_companion", memory.Companion(pet.path)))
        self.lyrics = {"artist": "Artiste", "title": "Morceau", "has_sync": True,
                       "lines": [(10, self.verse), (12, self.verse), (14, "Autre ligne"), (20, self.verse)],
                       "playing": True}

    def update(self, idx, position, **overrides):
        return memory.update_saved_lyric({**self.lyrics, "current_idx": idx, "position": position, **overrides})

    def test_each_occurrence_shows_the_existing_saved_line_silently(self):
        with patch("phospho_voice.announce") as announce:
            first = self.update(0, 10)
            self.assertEqual(first["text"], self.verse)
            self.assertEqual(self.update(0, 11.9), first)
            repeated = self.update(1, 12)
            self.assertNotEqual(repeated["id"], first["id"])
            self.assertEqual(repeated["text"], self.verse)
            self.assertIsNone(self.update(2, 14))
            self.assertEqual(self.update(3, 20)["text"], self.verse)
            self.assertEqual(memory.saved_lyric()["text"], self.verse)
            announce.assert_not_called()

    def test_pause_resume_and_track_change(self):
        self.assertIsNone(self.update(0, 9.9))
        first = self.update(0, 10)
        self.assertIsNone(self.update(0, 11, playing=False))
        self.assertIsNone(memory.saved_lyric())
        self.assertEqual(self.update(0, 11), first)
        self.assertIsNone(self.update(0, 11.2, title="Autre morceau"))
        self.assertIsNone(memory.saved_lyric())

    def test_bubble_clears_at_the_karaoke_line_end(self):
        karaoke = {"end": 11.5}
        self.assertEqual(self.update(0, 10, karaoke=karaoke)["text"], self.verse)
        self.assertIsNotNone(self.update(0, 11.4, karaoke=karaoke))
        self.assertIsNone(self.update(0, 11.5, karaoke=karaoke))
        self.assertIsNotNone(self.update(1, 12))

    def test_replay_and_seek_do_not_show_a_late_bubble(self):
        first = self.update(0, 10)
        memory.update_saved_lyric(None)
        self.assertIsNone(self.update(0, 11))
        self.assertIsNone(self.update(0, 9.9))
        self.assertNotEqual(self.update(0, 10)["id"], first["id"])
        self.assertEqual(self.update(3, 20)["text"], self.verse)
        self.assertIsNone(self.update(3, 25))


class LikedExchanges(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "memory.json"
        self.pet = memory.Companion(self.path)
        self.music = {"playing": True, "artist": "Doja Cat", "title": "Cards"}

    def reply(self, now, spoken=False):
        self.pet.say_exchange("Le refrain mérite son propre concert.", now,
                              question="Tu connais ce refrain disco ?", music=self.music,
                              ticket="voix", spoken=spoken, label=None)
        return self.pet.serial

    def test_only_the_clicked_exchange_is_saved_and_recalled(self):
        first = self.reply(100)
        second = self.reply(110)
        self.assertFalse(self.pet.like(first, 111))
        self.assertFalse(self.path.exists())
        self.assertTrue(self.pet.like(second, 111))
        self.assertFalse(self.pet.like(second, 112))
        saved = memory.Companion(self.path)
        self.assertEqual(len(saved.data["liked_exchanges"]), 1)
        self.assertIsNone(saved.related_exchange("Ce refrain disco revient ?", self.music, 120))
        future = 110 + memory.DAY
        self.assertIsNone(saved.related_exchange("Quel score sur Ascent ?", self.music, future))
        self.assertEqual(saved.related_exchange("Ce refrain disco revient ?", {}, future), {
            "question": "Tu connais ce refrain disco ?", "answer": "Le refrain mérite son propre concert.",
            "track": {"artist": "Doja Cat", "title": "Cards"}, "at": 110,
        })

    def test_ignoring_the_reply_does_not_save_a_reaction(self):
        reply_id = self.reply(100)
        self.assertFalse(self.pet.like(reply_id, 100 + memory.LIKE_WINDOW))
        self.assertFalse(self.path.exists())

    def test_spoken_reply_stays_likeable_after_playback(self):
        reply_id = self.reply(100, spoken=True)
        self.pet.finish_exchange("voix", 120)
        self.assertTrue(self.pet.like(reply_id, 131))

    def test_a_failed_save_can_be_retried_without_a_duplicate(self):
        reply_id = self.reply(100)
        with patch.object(self.pet, "save", side_effect=OSError):
            with self.assertRaises(OSError):
                self.pet.like(reply_id, 101)
        self.assertTrue(self.pet.like(reply_id, 102))
        self.assertEqual(len(self.pet.data["liked_exchanges"]), 1)


if __name__ == "__main__":
    unittest.main()
