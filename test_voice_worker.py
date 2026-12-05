import sys
import threading
from types import SimpleNamespace
from urllib.error import URLError
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import voice_worker
from voice_worker import EN_VOICE, RATE, Speech, Wake, capture, capture_after_wake, split_lang, split_wake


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


class Annonce(unittest.TestCase):
    def test_fin_de_minuteur_lue_a_voix_haute(self):
        speech = Mock()
        speech.synth.return_value = (np.full(1600, 0.1, np.float32), RATE)
        order = {"say": "Ding ! Les 5 minutes sont passées.", "voice": "fr_FR-tom-medium", "radio": False, "volume": 0.6}
        with patch.object(voice_worker.subprocess, "Popen") as popen:
            voice_worker.say_aloud(order, speech)
        speech.synth.assert_called_once_with(order["say"], order)
        popen.return_value.stdin.write.assert_called_once()
        popen.return_value.wait.assert_called_once_with(timeout=40)

    def test_parole_expiree_pendant_la_synthese_reste_silencieuse(self):
        speech = Mock()
        speech.synth.return_value = (np.full(1600, 0.1, np.float32), RATE)
        with patch.object(voice_worker.time, "time", side_effect=[100, 102]), \
                patch.object(voice_worker.subprocess, "Popen") as popen:
            voice_worker.say_aloud({"say": "Le refrain est passé", "expires_at": 101}, speech)
        speech.synth.assert_called_once()
        popen.assert_not_called()

    def test_erreur_de_voix_sans_planter(self):
        speech = Mock()
        speech.synth.side_effect = RuntimeError("voix absente")
        voice_worker.say_aloud({"say": "Ding !"}, speech)                          # écrit l'erreur, continue


class FinDePhraseAvecMusique(unittest.TestCase):
    """Musique au micro : basse à 0,06 un bloc sur deux, 0,02 entre deux. Avant, chaque basse passait pour
    de la parole et l'écoute durait 8 s (journal du 2/12 : 5 demandes sur 32)."""
    def test_fin_reperee_malgre_les_basses(self):
        block = lambda level: np.full((1280, 1), level, np.float32)
        music = [block(0.06 if n % 2 else 0.02) for n in range(200)]
        preroll = np.concatenate([b[:, 0] for b in music[:18]])
        speech = [block(0.25)] * 15                                       # 1,2 s de question
        stream = MagicMock()
        stream.read.side_effect = [(b, False) for b in [block(0.06)] * 4 + speech + music]
        audio = capture_after_wake(stream, preroll, lambda: True)
        after_speech = (len(audio) - len(preroll)) / RATE - 1.52           # 4 blocs de fin de mot + la question
        self.assertLess(after_speech, 1.2)

    def test_piece_calme_inchangee(self):
        block = lambda level: np.full((1280, 1), level, np.float32)
        stream = MagicMock()
        stream.read.side_effect = [(b, False) for b in [block(0.0)] * 4 + [block(0.2)] * 10 + [block(0.0)] * 90]
        audio = capture_after_wake(stream, np.zeros(RATE * 3 // 2, np.float32), lambda: True)
        self.assertLess((len(audio) - RATE * 3 // 2) / RATE, 2.2)


class Verification(unittest.TestCase):
    def test_phospho_au_debut(self):
        self.assertEqual(split_wake("Phospho, c'est quoi ce son ?"), (True, "c'est quoi ce son ?"))
        self.assertEqual(split_wake("Hé Phospho, cache-toi."), (True, "cache-toi."))
        self.assertEqual(split_wake("Fosfo quelle heure il est"), (True, "quelle heure il est"))
        self.assertEqual(split_wake("Phos pho, mets les paroles"), (True, "mets les paroles"))
        self.assertEqual(split_wake("Phosphore !"), (True, ""))
        self.assertEqual(split_wake("Phospho."), (True, ""))
        self.assertEqual(split_wake("Fous fous !"), (True, ""))                    # vrais essais du 2 décembre
        self.assertEqual(split_wake("Fous fous, quelle heure il est"), (True, "quelle heure il est"))
        # « Fosse faux » était refusé ; le 2/12 au soir, c'est ainsi que Whisper écrivait tes vrais appels
        self.assertEqual(split_wake("Fosse faux"), (True, ""))
        self.assertEqual(split_wake("Hey, Phospho, comment tu veux"), (True, "comment tu veux"))   # journal du 2/12
        self.assertEqual(split_wake("Hep Phospho !"), (True, ""))

    def test_journal_prefixes_are_removed_only_after_confirmation(self):
        examples = (
            ("Faut se voir comment tu vas aujourd'hui.", "comment tu vas aujourd'hui."),
            ("Faut souvent qu'elle arrive-t-il.", "qu'elle arrive-t-il."),
            ("Faut se foutre quelle heure est-il ?", "quelle heure est-il ?"),
            ("Faut soit... Comment tu vas aujourd'hui ?", "Comment tu vas aujourd'hui ?"),
            ("Et il faut se foutre comment tu vas aujourd'hui.", "comment tu vas aujourd'hui."),
            ("Faut se, que fais-tu ?", "que fais-tu ?"),
        )
        for text, trailing in examples:
            with self.subTest(text=text):
                self.assertEqual(split_wake(text), (False, text))
                self.assertEqual(split_wake(text, verified=True), (True, trailing))

    def test_formes_du_soir_du_2_decembre(self):
        """Vrais appels refusés à tort par la vérification (journal du 2/12, 17:38 à 18:30)."""
        for text in ("Fousso...", "Fosso ?", "Fousso !", "Fusfo c'est", "Fausse-faire", "Fausseful ?",
                     "Fous-t-vo", "Fausse fausse", "Fausse, faus", "Pousse-faux", "Pousse-vo", "Passe-faux ?"):
            with self.subTest(text=text):
                self.assertTrue(split_wake(text)[0], text)

    def test_nom_retire_de_la_demande(self):
        examples = (
            ("Fus-Fo ? Qu'est-ce que c'est ?", "Qu'est-ce que c'est ?"),
            ("Fausse foi ? J'écoute quoi ?", "J'écoute quoi ?"),
            ("Fausse faux C'est quoi ce son ?", "C'est quoi ce son ?"),
            ("Faut se... Faut se... Qu'est-ce que ce sont ?", "Qu'est-ce que ce sont ?"),   # nom répété
            ("Fosfo, fais gaffe", "fais gaffe"),                                          # « fais » reste
        )
        for text, trailing in examples:
            with self.subTest(text=text):
                self.assertEqual(split_wake(text, verified=True), (True, trailing))
        for text in ("Quelle heure est-il ?", "Fais une pause ?"):                           # rien à retirer
            self.assertEqual(split_wake(text, verified=True), (False, text))

    def test_faux_reveils(self):
        for text in ("Envoie-moi la photo.", "Sophie arrive", "La fosse aux lions", "Phoenix flash mid",
                     "Allez on y va", "", "Il a dit Phospho tout à l'heure", "Bonsoir", "qu'est ce que", "4-2",
                     "Faut faire", "Fausse photo", "Fiasco", "Fous moi la paix", "Passe voir",
                     "Pose-vous là", "Fais gaffe", "Fausse note", "Passe-moi le sel"):
            self.assertFalse(split_wake(text)[0], text)


class VerificationSilencieuse(unittest.TestCase):
    def test_micro_lu_pendant_la_verification(self):
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        for text, expected in (("Phospho, l'heure ?", True), ("la photo", False),
                               ("C'est quoi ce son ?", False), ("Faut soit", False)):
            speech = MagicMock()
            speech.transcribe.side_effect = lambda audio, t=text, **kw: (__import__("time").sleep(0.05), t)[1]
            said, after, heard, clip = Wake().verify(stream, np.zeros(RATE, np.float32), speech)
            self.assertEqual(heard, text)
            self.assertEqual(said, expected)
            self.assertEqual(speech.transcribe.call_args.kwargs, {"words": 8})
            self.assertGreaterEqual(len(after), 1)                       # les blocs lus entre-temps sont gardés

    def test_strong_detection_rechecks_a_truncated_question(self):
        for score, first, retry, expected, calls in (
            (0.999, "Qu'est ce que c", "Fous-fous, c'est quoi ?", True, 2),
            (0.999, "Qu'est ce que c", "Qu'est ce que c'est ?", False, 2),
            (0.95, "Qu'est ce que c", "Fous-fous", False, 1),
            (1.0, "Faut s'en voir", "", True, 1),
            (0.988, "Fous-t-il", "", True, 1),
            (0.95, "Fous-t-il", "", False, 1),
            (0.999, "", "Fous-fous", False, 1),
        ):
            with self.subTest(score=score, first=first, retry=retry), \
                    patch.object(voice_worker, "WAKE_HINT_SCORE", 1.01):   # l'indice a son propre test
                wake = Wake()
                wake.detector = Mock(score=score)
                stream = MagicMock()
                stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
                speech = Mock()
                speech.transcribe.side_effect = [first, retry]
                said, _, heard, _ = wake.verify(stream, np.zeros(3 * RATE // 2, np.float32), speech)
                self.assertEqual(said, expected)
                self.assertEqual(heard, retry if expected and calls == 2 else first)
                self.assertEqual(speech.transcribe.call_count, calls)
                if calls == 2:
                    initial, focused = [call.args[0] for call in speech.transcribe.call_args_list]
                    self.assertLess(len(focused), len(initial))

    def test_hint_is_the_last_resort_for_a_sure_detector(self):
        # 5 décembre : « Phospho » donné à Whisper seulement après les relectures sans indice, et si la note est haute
        for score, hinted, expected, calls in (
            (0.9, "Phospho.", True, 2),
            (0.9, "Plus fort.", False, 2),
            (0.8, "Phospho.", False, 1),
        ):
            with self.subTest(score=score, hinted=hinted):
                wake = Wake()
                wake.detector = Mock(score=score)
                stream = MagicMock()
                stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
                speech = Mock()
                speech.transcribe.side_effect = ["Plus fort", hinted]
                said, _, heard, _ = wake.verify(stream, np.zeros(RATE // 2, np.float32), speech)
                self.assertEqual(said, expected)
                self.assertEqual(speech.transcribe.call_count, calls)
                if calls == 2:
                    self.assertEqual(speech.transcribe.call_args.kwargs["hint"], voice_worker.WAKE_HINT)
                self.assertEqual(wake.via_hint, expected)

    def test_confirmed_recovery_forms_are_removed_from_the_request(self):
        for prefix in ("Faut s'en voir", "Fous-t-il"):
            text = f"{prefix}, quelle heure est-il ?"
            self.assertEqual(split_wake(text, verified=True), (True, "quelle heure est-il ?"))
            self.assertEqual(split_wake(text), (False, text))

    def test_faux_soir_is_removed_after_confirmation(self):
        text = "Faux-soir. T'es trop mémi."
        self.assertEqual(split_wake(text, verified=True), (True, "T'es trop mémi."))
        self.assertEqual(split_wake(text), (False, text))


class ReveilComplet(unittest.TestCase):
    def test_reveil_jusqu_a_la_reponse(self):
        import voice_worker
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        calls = []
        def api(action, **body):
            calls.append((action, body))
            return {"ok": True, "spoken": False} if action in ("check", "thinking") else {}
        speech = MagicMock()
        speech.transcribe.return_value = "Faut soit... c'est quoi ce son ?"
        with patch.object(voice_worker, "api", api), patch.dict(sys.modules, sounddevice=MagicMock()):
            voice_worker.interact("t", speech, MagicMock(is_set=lambda: False),
                                  wake=(stream, np.zeros(RATE, np.float32), [np.zeros(1280, np.float32)] * 3))
        heard = [b for a, b in calls if a == "heard"]
        self.assertEqual(heard[0]["text"], "c'est quoi ce son ?")
        self.assertEqual(calls[-1], ("done", {"id": "t", "note": ""}))

    def test_journal_complet(self):
        import json, tempfile, voice_worker
        from pathlib import Path
        log = Path(tempfile.mkdtemp()) / "log.jsonl"
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        def api(action, **body):
            if action == "heard":
                return {"text": "Gorilla de Little Simz", "speech_text": "<titre>Gorilla</titre> de <en>Little Simz</en>",
                        "voie": "commande", "journal": True, "spoken": True}
            return {"ok": True, "spoken": False} if action in ("check", "thinking") else {}
        speech = MagicMock()
        speech.transcribe.return_value = "Phospho, c'est quoi ce son ?"
        speech.synth.return_value = (np.ones(8, np.float32), RATE)
        with patch.object(voice_worker, "api", api), patch.object(voice_worker, "LOG", log), \
                patch.object(voice_worker, "speak_response"), patch.dict(sys.modules, sounddevice=MagicMock()):
            voice_worker.interact("t", speech, MagicMock(is_set=lambda: False),
                                  wake=(stream, np.zeros(RATE, np.float32), []), woke_at=0.0,
                                  info={"note réveil": 0.97, "vérification": "Phospho", "journal": False})
        entry = json.loads(log.read_text(encoding="utf-8"))
        self.assertEqual((entry["source"], entry["demande"], entry["réponse"], entry["voie"]),
                         ("réveil", "c'est quoi ce son ?", "Gorilla de Little Simz", "commande"))
        self.assertIn("transcription", entry["temps"])
        self.assertNotIn("speech_text", entry)
        self.assertEqual(speech.synth.call_args.args[0], "<titre>Gorilla</titre> de <en>Little Simz</en>")


class WakeRecovery(unittest.TestCase):
    def setUp(self):
        self.idle = self.enterContext(patch.object(voice_worker, "user_idle", return_value=0))

    def test_wake_requires_input_in_the_last_30_seconds(self):
        wake = Wake()
        with patch.object(wake, "ready", return_value=True), \
                patch.object(voice_worker, "api", return_value={"ok": True}) as api:
            for idle, expected in ((None, False), (30, False), (29.999, True), (30, False), (0, True)):
                with self.subTest(idle=idle):
                    self.idle.return_value = idle
                    wake.checked = -10.0
                    self.assertEqual(wake.allowed(), expected)
                    self.assertEqual(api.call_args.kwargs["active"], expected)

    def test_microphone_closes_when_activity_expires_during_a_read(self):
        wake = Wake()
        wake.announced = True
        wake.detector = Mock()
        sd = MagicMock()
        stream = sd.InputStream.return_value.__enter__.return_value
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        self.idle.side_effect = [29.99, 30]
        with patch.object(wake, "ready", return_value=True), \
                patch.object(voice_worker, "api", return_value={"ok": True}):
            wake._listen(MagicMock(**{"empty.return_value": True}), threading.Event(),
                         Mock(), sd, SimpleNamespace(CHUNK=1280))
        sd.InputStream.return_value.__exit__.assert_called_once()
        wake.detector.process.assert_not_called()

    def test_rejected_wake_keeps_buffered_microphone_audio(self):
        wake = Wake()
        wake.announced = True
        wake.detector = Mock(score=0.8)
        model = SimpleNamespace(CHUNK=1280)
        sd = MagicMock()
        stream = sd.InputStream.return_value.__enter__.return_value
        streamed = [np.full(1280, i, np.float32) for i in (0, 3)]
        buffered = [np.full(1280, i, np.float32) for i in (1, 2)]
        stream.read.side_effect = [(block[:, None], False) for block in streamed]
        with patch.object(wake, 'allowed', side_effect=[True, True, False]), \
                patch.object(wake, 'verify', side_effect=[(False, buffered, '', None),
                                                         (False, [], '', None)]) as verify, \
                patch.object(voice_worker, 'api', return_value={}):
            wake._listen(MagicMock(**{'empty.return_value': True}), threading.Event(),
                         Mock(), sd, model)
        self.assertEqual([call.kwargs for call in wake.detector.process.call_args_list],
                         [{}, {'allow_wake': False}, {'allow_wake': False}, {}])
        np.testing.assert_array_equal(verify.call_args.args[1],
                                      np.concatenate([streamed[0], *buffered, streamed[1]]))

    def test_detector_failure_retries_after_30_seconds(self):
        wake = Wake()
        wake.announced = True
        model = MagicMock()
        model.MODEL.is_file.return_value = True
        model.Detector.side_effect = [RuntimeError("busy"), MagicMock()]
        sd = MagicMock()
        stop = threading.Event()
        with patch.dict(sys.modules, sounddevice=sd, phospho_wake=model), \
                patch.object(voice_worker.time, "monotonic", return_value=100) as clock, \
                patch.object(wake, "_listen") as listen:
            wake.listen(MagicMock(), stop, MagicMock())
            self.assertIn("RuntimeError", wake.error)
            clock.return_value = 129.9
            self.assertFalse(wake.ready())
            self.assertEqual(model.Detector.call_count, 1)
            clock.return_value = 130
            self.assertTrue(wake.ready())
            self.assertEqual(wake.error, "")
            wake.listen(MagicMock(), stop, MagicMock())
            self.assertEqual(model.Detector.call_count, 2)
            listen.assert_called_once()

    def test_server_restart_does_not_break_detector(self):
        for verified in (False, True):
            with self.subTest(verified=verified):
                wake = Wake()
                wake.announced = True
                model = MagicMock(CHUNK=1280)
                model.MODEL.is_file.return_value = True
                wake.detector = MagicMock(score=0.8, **{"process.return_value": True})
                detector = wake.detector
                sd = MagicMock()
                stream = sd.InputStream.return_value.__enter__.return_value
                clip = np.zeros(1280, np.float32)
                stream.read.return_value = (clip[:, None], False)
                orders = MagicMock(**{"empty.return_value": True})
                with patch.dict(sys.modules, sounddevice=sd, phospho_wake=model), \
                        patch.object(wake, "verify", return_value=(verified, [], "son", clip)), \
                        patch.object(voice_worker, "api", side_effect=[{"ok": True}, URLError("restart"), {"ok": True}]) as api:
                    wake.listen(orders, threading.Event(), MagicMock())
                    self.assertEqual(wake.error, "")
                    self.assertIs(wake.detector, detector)
                    self.assertEqual(api.call_args.args[0], "wake" if verified else "wake_faux")
                    self.assertTrue(wake.allowed())


class VoiceLevels(unittest.TestCase):
    def test_envelope_tracks_volume_and_silence(self):
        self.assertEqual(voice_worker.envelope(np.zeros(120), 1000), "000")
        self.assertEqual(voice_worker.envelope(np.repeat([0.0, 0.25, 1.0], 40), 1000), "029")
        self.assertEqual(voice_worker.envelope(np.array([]), 1000), "")

    def test_player_signals_start_and_stop_even_on_error(self):
        with patch.dict(sys.modules, winsound=MagicMock(SND_MEMORY=1, SND_NODEFAULT=2)) as modules, \
                patch.object(voice_worker, "_voice_levels") as levels:
            def play(*args):
                levels.assert_called_once_with("lecture", start=True)
                raise RuntimeError("lecture interrompue")

            modules["winsound"].PlaySound.side_effect = play
            with self.assertRaises(RuntimeError):
                voice_worker.play_wav(b"wav", "lecture")
            self.assertEqual(levels.call_count, 2)
            levels.assert_called_with("lecture", stop=True)

    def test_parent_sends_envelope_then_clears_it_on_mute(self):
        data = voice_worker.to_wav(np.repeat([0.0, 1.0], 40), 1000)
        child = MagicMock(**{"poll.return_value": None})
        stop = MagicMock(**{"is_set.return_value": False, "wait.return_value": False})
        with patch.object(voice_worker.subprocess, "Popen", return_value=child) as popen, \
                patch.object(voice_worker, "api", side_effect=[{"spoken": True}, None, {"spoken": False}, None]) as api:
            voice_worker.speak_response({}, "ticket", stop, data=data)
        self.assertEqual(popen.call_args.args[0][-2:], ["--jouer", "ticket"])
        self.assertEqual([entry.args[0] for entry in api.call_args_list], ["check", "levels", "check", "levels"])
        self.assertEqual(api.call_args_list[1].kwargs["levels"], "09")
        self.assertTrue(api.call_args_list[-1].kwargs["stop"])
        child.terminate.assert_called_once()


class PlaybackRecovery(unittest.TestCase):
    def setUp(self):
        self.child = MagicMock(returncode=0)
        self.child.poll.return_value = None
        self.stop = MagicMock(**{"is_set.return_value": False, "wait.return_value": False})
        self.start = self.enterContext(patch.object(voice_worker.subprocess, "Popen", return_value=self.child))
        self.api = self.enterContext(patch.object(voice_worker, "api"))

    def play(self):
        return voice_worker.speak_response({}, "ticket", self.stop, data=b"wav")

    def test_temporary_errors_before_and_during_playback(self):
        allowed = {"spoken": True}
        failure = URLError("restart")
        self.api.side_effect = [failure, allowed, failure, failure, allowed, failure, allowed]
        self.child.poll.side_effect = [None] * 5 + [0, 0]
        self.play()
        self.start.assert_called_once()
        self.child.stdin.write.assert_called_once_with(b"wav")
        self.child.terminate.assert_not_called()
        self.assertEqual(self.api.call_count, 7)

    def test_three_consecutive_errors_stop_playback(self):
        self.api.side_effect = [{"spoken": True}] + [URLError("restart")] * 3
        with self.assertRaises(URLError):
            self.play()
        self.child.terminate.assert_called_once()
        self.child.wait.assert_called_once()

    def test_explicit_mute_stops_playback_immediately(self):
        self.api.side_effect = [{"spoken": True}, {"spoken": False}]
        self.play()
        self.child.terminate.assert_called_once()
        self.assertEqual(self.api.call_count, 2)


class AccentSplitting(unittest.TestCase):
    def test_plain_french(self):
        self.assertEqual(split_lang("Bonjour, on écoute un morceau."), [("fr", "Bonjour, on écoute un morceau.")])

    def test_detects_english_and_french_titles_separately(self):
        text = "Écoute <titre>You Make Me Feel So Good</titre> puis <titre>La vie en rose</titre>."
        self.assertEqual(split_lang(text), [
            ("fr", "Écoute "), ("en", "You Make Me Feel So Good"), ("fr", " puis La vie en rose."),
        ])

    def test_merges_english_segments(self):
        self.assertEqual(split_lang("<en>Good</en> <en>morning</en>"), [("en", "Good morning")])

    def test_broken_markup_falls_back_to_french_and_removes_raw_phonemes(self):
        for text, clean in (
            ("Écoute <en>[[Ascent]]", "Écoute Ascent"),
            ("Écoute Ascent</en>", "Écoute Ascent"),
            ("Écoute <en>Ascent</ en>", "Écoute Ascent"),
            ("Écoute <en>Ascent</titre>", "Écoute Ascent"),
            ("Écoute <en Ascent", "Écoute  Ascent"),
            ("Un <en>ace</en> <titre> incroyable", "Un ace  incroyable"),
        ):
            with self.subTest(text=text):
                self.assertEqual(split_lang(text), [("fr", clean)])

    def test_english_terms_whole_words_only_even_after_apostrophe(self):
        self.assertEqual(split_lang("Un CLUTCH d'Ascent"), [("fr", "Un "), ("en", "CLUTCH"), ("fr", " d'"), ("en", "Ascent")])
        self.assertEqual(split_lang("On avance, sans replacement."), [("fr", "On avance, sans replacement.")])
        with patch.object(voice_worker.Path, "read_text", return_value='{"agents":{"id":"Agent-Exemple"}}'):
            terms = voice_worker._english_terms()
        self.assertIsNotNone(terms.search("Je joue agent-exemple"))
        self.assertIsNone(terms.search("Unagent-exemple"))


class AccentSynthesis(unittest.TestCase):
    settings = {"voice": "fr_FR-tom-medium", "volume": 0.5, "radio": False}

    def voice_at(self, rate, samples):
        chunk = SimpleNamespace(sample_rate=rate, audio_float_array=np.asarray(samples, dtype=np.float32))
        return MagicMock(config=SimpleNamespace(sample_rate=rate), **{"synthesize.side_effect": lambda _: iter([chunk])})

    def test_mixed_rates_resample_before_volume_and_radio(self):
        french = self.voice_at(8, [1, 1, 1, 1])
        english = self.voice_at(4, [0, 1])
        speech = Speech()
        speech.voices.update({self.settings["voice"]: french, EN_VOICE: english})
        with patch.object(voice_worker, "radio_band", side_effect=lambda samples, rate: samples.copy()) as radio:
            audio, rate = speech.synth("Écoute <en>hello</en>", {**self.settings, "radio": True})
        expected = np.array([1, 1, 1, 1, 0, 0.5, 1, 1])
        np.testing.assert_array_equal(radio.call_args.args[0], expected)
        self.assertEqual(radio.call_args.args[1], 8)
        np.testing.assert_allclose(audio, expected * 0.5 * (0.88 + 0.12 * np.cos(2 * np.pi * 42 * np.arange(8) / 8)))
        self.assertEqual(rate, 8)
        self.assertEqual(audio.dtype, np.float32)
        french.synthesize.assert_called_once_with("Écoute")
        english.synthesize.assert_called_once_with("hello")

    def test_vitesse_d_humeur_passee_a_piper(self):
        french = self.voice_at(8, [1])
        french.synthesize.side_effect = lambda text, **opts: iter([
            SimpleNamespace(sample_rate=8, audio_float_array=np.ones(1, dtype=np.float32))
        ])
        speech = Speech()
        speech.voices[self.settings["voice"]] = french
        speech.synth("Coucou", {**self.settings, "length_scale": 0.92})
        self.assertEqual(french.synthesize.call_args.kwargs["syn_config"].length_scale, 0.92)

    def test_only_english_still_uses_french_sample_rate(self):
        speech = Speech()
        french = self.voice_at(8, [1])
        english = self.voice_at(4, [0, 1])
        speech.voices.update({self.settings["voice"]: french, EN_VOICE: english})
        audio, rate = speech.synth("<en>hello</en>", self.settings)
        self.assertEqual(rate, 8)
        self.assertEqual(len(audio), 4)
        french.synthesize.assert_not_called()

    def test_missing_english_voice_falls_back_to_single_french_pass(self):
        french = self.voice_at(8, [1, 1])
        speech = Speech()
        with patch("piper.PiperVoice.load", side_effect=[french, FileNotFoundError("Alan")]) as load, \
                patch("builtins.print") as print_message:
            for _ in range(2):
                audio, rate = speech.synth("Écoute <en>[[hello]]</en>.", self.settings)
                self.assertEqual(rate, 8)
                np.testing.assert_array_equal(audio, [0.5, 0.5])
        self.assertEqual(load.call_count, 2)
        print_message.assert_called_once_with("[Voix] voix anglaise indisponible", flush=True)
        self.assertEqual([call.args for call in french.synthesize.call_args_list],
                         [("Écoute hello.",), ("Écoute hello.",)])


if __name__ == "__main__":
    unittest.main()


class SqueletteDuNom(unittest.TestCase):
    """Refus du 3 au 5 décembre avec une note de 0,99 ou plus (journal) : rattrapés si la note est très haute."""

    def _verify(self, score, text):
        wake = Wake()
        wake.detector = Mock(score=score)
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        speech = Mock()
        speech.transcribe.side_effect = [text, ""]
        return wake.verify(stream, np.zeros(RATE // 2, np.float32), speech)[0]

    def test_formes_rattrapees_si_note_tres_haute(self):
        for text in ("Pousseful", "Faut se voter.", "Faut s'y voir", "Pousse-vous ?"):
            with self.subTest(text=text):
                self.assertTrue(self._verify(0.99, text))
                self.assertFalse(self._verify(0.95, text))
                self.assertFalse(split_wake(text)[0])

    def test_phrases_ordinaires_toujours_refusees(self):
        for text in ("c'est pas possible", "Qu'est ce que c", "Merci.", "mais tu ne pouvais pas",
                     "Fais une pause ?", "je suis un peu folle"):
            with self.subTest(text=text):
                self.assertFalse(self._verify(0.999, text))

    def test_nom_retire_de_la_demande(self):
        self.assertEqual(split_wake("Pousse-vous ? T'es gentil.", verified=True), (True, "T'es gentil."))
        self.assertEqual(split_wake("Faut se voter. Quelle heure est-il ?", verified=True),
                         (True, "Quelle heure est-il ?"))


class EmpreintesDesReveils(unittest.TestCase):
    def test_vrai_reveil_annule_le_faux_d_avant(self):
        wake = Wake()
        wake.detector = Mock()
        window = np.ones((1, 16, 96), np.float32)
        kept = []
        with patch.object(wake, "_keep", side_effect=lambda kind, w: kept.append(kind)):
            wake.pending = (voice_worker.time.monotonic(), window)
            wake._flush()
            self.assertEqual(kept, [])                       # moins de 10 s : on attend
            wake.pending = (voice_worker.time.monotonic() - 11, window)
            wake._flush()
            self.assertEqual(kept, ["non"])
            self.assertIsNone(wake.pending)

    def test_fichier_d_empreintes(self):
        import tempfile
        import phospho_wake
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(phospho_wake, "PRINTS", __import__("pathlib").Path(folder)), \
                patch.dict(phospho_wake.PRINT_MAX, {"non": 4}):
            for i in range(6):
                phospho_wake.save_print("non", np.full((1, 16, 96), i, np.float32))
            prints = phospho_wake.load_prints("non", folder)
        self.assertEqual(len(prints), 3)                    # dépassé à la 5e : on garde 2, puis la 6e
        self.assertEqual(prints[-1, 0, 0], 5)


class TestReveilDu5Decembre(unittest.TestCase):
    def test_four_en_chiffre(self):
        for text in ("Fus4", "Fus4 ?"):
            self.assertTrue(split_wake(text)[0], text)
        for text in ("j'ai perdu 4", "4-2", "comme 4 figures principales."):
            self.assertFalse(split_wake(text)[0], text)

    def test_formes_du_test_acceptees_par_le_squelette(self):
        from voice_worker import skeleton_wake
        for text in ("Pousse vous.", "Pousse-vous ?", "Foussof"):
            self.assertTrue(split_wake(text)[0] or skeleton_wake(text), text)
