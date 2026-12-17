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

    def test_un_clic_arrete_la_lecture(self):
        speech = Mock()
        speech.synth.return_value = (np.full(1600, 0.1, np.float32), RATE)
        dits = []
        def api(action, timeout=6, **body):
            if action == "annonce":
                dits.append(body["etat"])
                return {"ok": dits.count("lecture") < 2}
            return {}
        with patch.object(voice_worker, "api", api), patch.object(voice_worker.time, "sleep"), \
                patch.object(voice_worker.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = None
            voice_worker.say_aloud({"say": "Le briefing", "annonce": "a1"}, speech)
        popen.return_value.terminate.assert_called_once_with()
        self.assertEqual(dits, ["attente", "debut", "lecture", "lecture", "fin"])

    def test_annonce_coupee_avant_son_tour(self):
        speech = Mock()
        with patch.object(voice_worker, "api", return_value={"ok": False}):
            voice_worker.say_aloud({"say": "La suite", "annonce": "a2"}, speech)
        speech.synth.assert_not_called()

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
        speech.ask.return_value = ("Faut soit... c'est quoi ce son ?", {})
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
        speech.ask.return_value = ("Phospho, c'est quoi ce son ?", {"whisper": "small", "langue": "fr"})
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


class ClicArrete(unittest.TestCase):
    """17 décembre : un clic sur Phospho arrête la conversation ; pas de fenêtre de réponse derrière."""

    def test_pas_de_fenetre_apres_un_clic(self):
        for coupe, attendu in ((True, 0), (False, 6)):
            def api(action, **body):
                return {"heard": {"text": "Oui.", "spoken": True, "suite": 6},
                        "done": {"coupe": True} if coupe else {}}.get(action, {"ok": True})
            speech = MagicMock()
            speech.ask.return_value = ("ça va ?", {})
            with self.subTest(coupe=coupe), patch.object(voice_worker, "api", api), \
                    patch.object(voice_worker, "capture", return_value=np.zeros(RATE, np.float32)), \
                    patch.object(voice_worker, "parler", return_value=not coupe), \
                    patch.dict(sys.modules, sounddevice=MagicMock()):
                self.assertEqual(voice_worker.interact("t", speech, MagicMock(is_set=lambda: False)), attendu)


class DemandeGrosWhisper(unittest.TestCase):
    """5 décembre : les demandes passent par un Whisper plus gros (noms propres, anglais), et le nom
    « Phospho » mal écrit en tête est retiré d'après l'heure des mots."""

    def setUp(self):
        # la liste des noms éteinte, quel que soit le vrai réglage de Hedi (phospho_oreilles.json)
        noms = patch("phospho_noms.actif", return_value=False)
        noms.start()
        self.addCleanup(noms.stop)

    def test_liste_des_noms_allumee(self):
        big = self._big(" Phospho ? Cass est là ?", [("fr", 0.97)])
        with patch("phospho_noms.actif", return_value=True), \
                patch("phospho_noms.indice", return_value="Hedi, Cass. Phospho ?") as indice:
            self._speech(big).ask(np.zeros(4 * RATE, np.float32), 1.7)
        indice.assert_called_once_with(True)
        self.assertEqual(big.transcribe.call_args.kwargs["initial_prompt"], "Hedi, Cass. Phospho ?")

    def _speech(self, big=None):
        speech = Speech()
        speech.whisper = MagicMock()
        speech.big, speech.big_tried, speech.gpu = big, True, big is not None
        return speech

    def _big(self, text, probs):
        big = MagicMock()
        big.detect_language.return_value = (probs[0][0], probs[0][1], probs)
        big.transcribe.return_value = ([SimpleNamespace(text=text)], None)
        return big

    def test_gros_modele_avec_indice_en_francais(self):
        big = self._big(" Phospho ? Tu penses quoi de Bolloré ?", [("fr", 0.97), ("en", 0.01)])
        speech = self._speech(big)
        text, how = speech.ask(np.zeros(4 * RATE, np.float32), 1.7)
        self.assertEqual(text, "Phospho ? Tu penses quoi de Bolloré ?")
        self.assertEqual(how, {"whisper": voice_worker.BIG_MODEL, "langue": "fr", "anglais": 0.01})
        kwargs = big.transcribe.call_args.kwargs
        self.assertEqual((kwargs["language"], kwargs["initial_prompt"]), ("fr", voice_worker.ASK_HINT))
        speech.whisper.transcribe.assert_not_called()
        # la langue est lue sur la demande, sans le nom devant
        self.assertEqual(len(big.detect_language.call_args.args[0]), int(2.3 * RATE))

    def test_anglais_seulement_si_whisper_en_est_sur(self):
        for probs, expected in (([("en", 0.92), ("fr", 0.03)], "en"), ([("en", 0.6), ("fr", 0.3)], "fr"),
                                ([("de", 0.5), ("en", 0.2), ("fr", 0.2)], "fr")):
            with self.subTest(probs=probs):
                big = self._big(" What time is it?", probs)
                _, how = self._speech(big).ask(np.zeros(3 * RATE, np.float32), 1.7)
                self.assertEqual(how["langue"], expected)
                self.assertEqual(big.transcribe.call_args.kwargs["language"], expected)

    def test_detection_de_langue_en_panne_reste_en_francais(self):
        big = self._big(" Ça va ?", [("fr", 0.9)])
        big.detect_language.side_effect = RuntimeError("cuda")
        _, how = self._speech(big).ask(np.zeros(3 * RATE, np.float32), 1.7)
        self.assertEqual((how["langue"], how["anglais"]), ("fr", None))

    def test_sans_gros_modele_on_garde_small(self):
        speech = self._speech()
        speech.whisper.transcribe.return_value = ([SimpleNamespace(text=" Phospho ? Ça va ?")], None)
        text, how = speech.ask(np.zeros(3 * RATE, np.float32), 1.7)
        self.assertEqual((text, how), ("Phospho ? Ça va ?", {"whisper": "small", "langue": "fr"}))
        self.assertEqual(speech.whisper.transcribe.call_args.kwargs["initial_prompt"], voice_worker.ASK_HINT)

    def test_gros_modele_en_panne_retour_a_small(self):
        big = self._big("", [("fr", 0.9)])
        big.transcribe.side_effect = RuntimeError("out of memory")
        speech = self._speech(big)
        speech.whisper.transcribe.return_value = ([SimpleNamespace(text=" Ça va ?")], None)
        with patch("builtins.print"):
            text, how = speech.ask(np.zeros(3 * RATE, np.float32), 1.7)
        self.assertEqual((text, how["whisper"]), ("Ça va ?", "small"))
        self.assertIsNone(speech.big)

    def test_pas_d_indice_au_raccourci(self):
        big = self._big(" Quelle heure est-il ?", [("fr", 0.9)])
        self._speech(big).ask(np.zeros(3 * RATE, np.float32))
        self.assertIsNone(big.transcribe.call_args.kwargs["initial_prompt"])

    def test_gros_modele_pas_charge_sans_carte_graphique(self):
        speech = Speech()
        speech.whisper, speech.gpu = MagicMock(), False
        with patch.dict(sys.modules, faster_whisper=MagicMock()) as modules:
            speech.load_big()
            modules["faster_whisper"].WhisperModel.assert_not_called()
        self.assertIsNone(speech.big)
        self.assertTrue(speech.big_tried)

    def test_gros_modele_absent_un_seul_essai(self):
        speech = Speech()
        speech.whisper, speech.gpu = MagicMock(), True
        fake = MagicMock()
        fake.WhisperModel.side_effect = ValueError("modèle absent du disque")
        with patch.dict(sys.modules, faster_whisper=fake), patch("builtins.print") as printed:
            speech.load_big()
            speech.load_big()
        self.assertEqual(fake.WhisperModel.call_count, 1)
        self.assertIn("ia_setup.py whisper", printed.call_args.args[0])
        self.assertIsNone(speech.big)

    def _words(self, *items):
        return ([SimpleNamespace(words=[SimpleNamespace(word=w, start=a, end=b) for w, a, b in items])], None)

    def test_mots_du_reveil_retires_au_temps(self):
        speech = self._speech()
        speech.whisper.transcribe.return_value = self._words(
            (" Faut", 0.9, 1.1), (" que", 1.1, 1.2), (" je", 1.2, 1.3), (" fasse", 1.3, 1.5), (" voir.", 1.5, 1.7),
            (" Tu", 2.1, 2.2), (" penses", 2.2, 2.5), (" quoi", 2.5, 2.7), (" de", 2.7, 2.8), (" Bolloré ?", 2.8, 3.3))
        self.assertEqual(speech.after_wake(np.zeros(4 * RATE, np.float32), 1.72), "Tu penses quoi de Bolloré ?")
        self.assertTrue(speech.whisper.transcribe.call_args.kwargs["word_timestamps"])

    def test_rien_a_retirer_si_tout_est_dit_apres_le_reveil(self):
        speech = self._speech()
        speech.whisper.transcribe.return_value = self._words((" Il", 2.0, 2.1), (" est", 2.1, 2.2), (" mort", 2.2, 2.5))
        self.assertIsNone(speech.after_wake(np.zeros(4 * RATE, np.float32), 1.72))

    def test_datation_en_panne_ne_change_rien(self):
        speech = self._speech()
        speech.whisper.transcribe.side_effect = RuntimeError("cuda")
        with patch("builtins.print"):
            self.assertIsNone(speech.after_wake(np.zeros(4 * RATE, np.float32), 1.72))

    def _interact(self, speech, wake=True):
        stream = MagicMock()
        stream.read.return_value = (np.zeros((1280, 1), np.float32), False)
        calls = []
        def api(action, **body):
            calls.append((action, body))
            return {"ok": True, "spoken": False} if action in ("check", "thinking") else {}
        with patch.object(voice_worker, "api", api), patch.dict(sys.modules, sounddevice=MagicMock()), \
                patch.object(voice_worker, "capture", return_value=np.zeros(RATE, np.float32)):
            voice_worker.interact("t", speech, MagicMock(is_set=lambda: False),
                                  wake=(stream, np.zeros(RATE, np.float32), []) if wake else None)
        return [b for a, b in calls if a == "heard"][0]["text"]

    def test_nom_non_reconnu_retire_au_temps_dans_la_demande(self):
        speech = MagicMock()
        speech.ask.return_value = ("Faut que je fasse voir. Tu penses quoi de Bolloré ?", {"langue": "fr"})
        speech.after_wake.return_value = "Tu penses quoi de Bolloré ?"
        self.assertEqual(self._interact(speech), "Tu penses quoi de Bolloré ?")
        self.assertAlmostEqual(speech.ask.call_args.args[1], 1.0 + voice_worker.WAKE_TAIL)
        self.assertAlmostEqual(speech.after_wake.call_args.args[1], 1.0 + voice_worker.WAKE_TAIL)

    def test_demande_gardee_si_rien_a_retirer(self):
        speech = MagicMock()
        speech.ask.return_value = ("Il est mort quand ?", {"langue": "fr"})
        speech.after_wake.return_value = None
        self.assertEqual(self._interact(speech), "Il est mort quand ?")

    def test_nom_reconnu_pas_de_seconde_lecture(self):
        speech = MagicMock()
        speech.ask.return_value = ("Phospho ? What time is it?", {"langue": "en"})
        self.assertEqual(self._interact(speech), "What time is it?")
        speech.after_wake.assert_not_called()

    def test_raccourci_sans_nom_ni_seconde_lecture(self):
        speech = MagicMock()
        speech.ask.return_value = ("Faut que je fasse voir ça.", {"langue": "fr"})
        self.assertEqual(self._interact(speech, wake=False), "Faut que je fasse voir ça.")
        self.assertIsNone(speech.ask.call_args.args[1])
        speech.after_wake.assert_not_called()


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
        with patch.object(voice_worker, "effet", side_effect=lambda samples, rate: samples.copy()) as radio:
            audio, rate = speech.synth("Écoute <en>hello</en>", {**self.settings, "radio": True})
        expected = np.array([1, 1, 1, 1, 0, 0.5, 1, 1])
        np.testing.assert_array_equal(radio.call_args.args[0], expected)
        self.assertEqual(radio.call_args.args[1], 8)
        np.testing.assert_allclose(audio, expected * 0.5)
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


class VoixKyutai(unittest.TestCase):
    """La voix de Kyutai (13 décembre, voix_serveur.py à part) : humeur au début du texte, Piper en secours."""
    settings = {"voice": "fr_FR-tom-medium", "volume": 0.5, "radio": False}

    def kyutai(self):
        k = voice_worker.Kyutai(dossier="nulle-part")
        k.ok = True
        k._demander = Mock(side_effect=lambda texte, humeur: (np.full(10, 0.4 if humeur == "agace" else 0.2,
                                                                      np.float32), 24000))
        return k

    def test_mot_d_humeur(self):
        self.assertEqual(voice_worker.extraire_humeur("[agace] Range ta table !"), ("agace", "Range ta table !"))
        self.assertEqual(voice_worker.extraire_humeur("  [Excité] Cent !"), ("excite", "Cent !"))
        self.assertEqual(voice_worker.extraire_humeur("Bonne nuit [calme]"), (None, "Bonne nuit [calme]"))
        self.assertEqual(voice_worker.extraire_humeur("[pizza] non"), (None, "[pizza] non"))

    def test_kyutai_parle_avec_l_humeur_demandee(self):
        k = self.kyutai()
        with patch.object(voice_worker, "KYUTAI", k):
            audio, rate = Speech().synth("[agace] Hedi, la pizza !", self.settings)
        self.assertEqual(rate, 24000)
        k._demander.assert_called_once_with("Édi, la pizza !", "agace")
        np.testing.assert_allclose(audio, np.full(10, 0.4 * 0.5))      # puis le volume

    def test_sans_humeur(self):
        k = self.kyutai()
        with patch.object(voice_worker, "KYUTAI", k):
            Speech().synth("Salut <titre>Witchy</titre>", self.settings)
        k._demander.assert_called_once_with("Salut Witchy", None)

    def test_kyutai_coupe_dans_les_reglages_piper_parle(self):
        k = self.kyutai()
        french = AccentSynthesis.voice_at(None, 8, [1, 1])
        speech = Speech()
        speech.voices[self.settings["voice"]] = french
        with patch.object(voice_worker, "KYUTAI", k):
            speech.synth("[agace] Coucou", {**self.settings, "kyutai": False})
        k._demander.assert_not_called()
        french.synthesize.assert_called_once_with("Coucou")

    def test_kyutai_en_panne_piper_prend_la_phrase(self):
        k = self.kyutai()
        k._demander.side_effect = OSError("serveur parti")
        french = AccentSynthesis.voice_at(None, 8, [1, 1])
        speech = Speech()
        speech.voices[self.settings["voice"]] = french
        with patch.object(voice_worker, "KYUTAI", k), patch("builtins.print"):
            audio, rate = speech.synth("[calme] Coucou", self.settings)
        self.assertEqual(rate, 8)
        french.synthesize.assert_called_once_with("Coucou")

    def test_pret(self):
        self.assertFalse(voice_worker.Kyutai(dossier="nulle-part").pret())
        k = self.kyutai()
        self.assertTrue(k.pret())
        k.processus = Mock(**{"poll.return_value": 1})           # le serveur s'est arrêté
        self.assertFalse(k.pret())

    def test_attend_whisper_avant_de_charger(self):
        appels = []
        def attendre():
            appels.append(1)
            return len(appels) >= 3
        k = voice_worker.Kyutai(dossier="nulle-part")
        with patch.object(voice_worker.time, "sleep"), patch("builtins.print") as dit:
            k._charger(attendre, delai=60)
        self.assertEqual(len(appels), 3)
        self.assertIn("aucun extrait", dit.call_args.args[0])

    def test_deux_morceaux(self):
        dm = voice_worker.deux_morceaux
        self.assertEqual(dm("Salut."), ("Salut.", ""))
        self.assertEqual(dm("À quel point ? Niveau 3 sur 3, gros bazar. Relevé de 14 h 09."),
                         ("À quel point ? Niveau 3 sur 3, gros bazar.", "Relevé de 14 h 09."))
        self.assertEqual(dm("Trois victoires d'affilée, bravo ! Tu continues ?"),
                         ("Trois victoires d'affilée, bravo !", "Tu continues ?"))

    def test_premiere_phrase_lue_pendant_que_le_reste_se_fabrique(self):
        k = self.kyutai()
        speech = Speech()
        lus = []
        response = {**self.settings, "text": "x", "speech_text": "[agace] Dix objets en trop, Hedi ! Range le canapé."}
        with patch.object(voice_worker, "KYUTAI", k), \
                patch.object(voice_worker, "speak_response", side_effect=lambda r, t, s, sp, d: lus.append(d) or True):
            self.assertTrue(voice_worker.parler(response, "jeton", threading.Event(), speech))
        self.assertEqual([c.args for c in k._demander.call_args_list],
                         [("Dix objets en trop, Édi !", "agace"), ("Range le canapé.", "agace")])
        self.assertEqual(len(lus), 2)

    def test_coupe_apres_la_premiere_phrase(self):
        k = self.kyutai()
        response = {**self.settings, "text": "x", "speech_text": "Une phrase assez longue pour compter. Et la suite."}
        with patch.object(voice_worker, "KYUTAI", k), \
                patch.object(voice_worker, "speak_response", return_value=False) as lit:
            self.assertFalse(voice_worker.parler(response, "jeton", threading.Event(), Speech()))
        lit.assert_called_once()

    def test_sans_kyutai_une_seule_lecture(self):
        response = {**self.settings, "text": "x", "speech_text": "Une phrase assez longue pour compter. Et la suite."}
        speech = Mock(**{"synth.return_value": (np.full(8, 0.1, np.float32), 8)})
        with patch.object(voice_worker, "speak_response", return_value=True) as lit:
            voice_worker.parler(response, "jeton", threading.Event(), speech)
        speech.synth.assert_called_once_with(response["speech_text"], response)
        lit.assert_called_once()

    def test_effet_jarvis(self):
        audio = np.sin(np.arange(2400) / 5).astype(np.float32)
        sortie = voice_worker.effet(audio, 24000)
        self.assertGreater(len(sortie), len(audio))                   # la réverbération laisse une queue
        self.assertLess(len(sortie), len(audio) + 24000 * 1.2)
        self.assertEqual(sortie.dtype, np.float32)
        self.assertAlmostEqual(float(np.max(np.abs(sortie))), 0.95, places=4)
        self.assertEqual(len(voice_worker.effet(np.zeros(0, np.float32), 24000)), 0)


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


class FakeMic:
    """Micro simulé : un niveau par bloc de 80 ms, puis du silence."""
    def __init__(self, levels):
        self.levels = iter(levels)
        self.read_blocks = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n):
        self.read_blocks += 1
        return np.full((n, 1), next(self.levels, 0.0), np.float32), False


class FenetreDeReponse(unittest.TestCase):
    """Après une réponse, le micro reste ouvert quelques secondes sans le mot « Phospho »."""
    def _capture(self, levels, seconds=2, allowed=lambda: True, device=3):
        mic = FakeMic(levels)
        with patch.object(voice_worker, "Mic", return_value=mic), patch.object(voice_worker, "mic_device", return_value=device), \
                patch.dict(sys.modules, sounddevice=MagicMock()):
            return voice_worker.capture_follow(allowed, seconds), mic

    def test_personne_ne_parle_la_fenetre_se_referme(self):
        audio, mic = self._capture([0.001] * 100, seconds=2)
        self.assertEqual(len(audio), 0)
        self.assertEqual(mic.read_blocks, voice_worker.SUITE_WARMUP + 25)             # 0,5 s ignorée puis 2 s d'écoute

    def test_hedi_enchaine_sa_phrase_est_gardee_jusqu_au_silence(self):
        levels = [0.001] * 10 + [0.2] * 12 + [0.001] * 40
        audio, mic = self._capture(levels, seconds=6)
        self.assertGreater(len(audio), 12 * voice_worker.BLOCK)
        self.assertLess(mic.read_blocks, 40)                                          # arrêt peu après la dernière syllabe

    def test_hedi_enchaine_tout_de_suite_le_debut_est_garde(self):
        audio, _ = self._capture([0.001] * 2 + [0.2] * 10 + [0.001] * 40)
        self.assertEqual(int(np.sum(audio > 0.1)), 10 * voice_worker.BLOCK)           # rien de sa phrase n'est perdu

    def test_un_claquement_ou_la_fin_de_sa_propre_voix_ne_comptent_pas(self):
        audio, _ = self._capture([0.3] * 4 + [0.001] * 5 + [0.3, 0.001] * 6 + [0.001] * 60, seconds=2)
        self.assertEqual(len(audio), 0)                                               # jamais 240 ms de suite

    def test_fond_musical_il_faut_parler_plus_fort_que_lui(self):
        audio, _ = self._capture([0.02] * 60, seconds=2)
        self.assertEqual(len(audio), 0)
        audio, _ = self._capture([0.02] * 10 + [0.09] * 10 + [0.02] * 40, seconds=2)
        self.assertGreater(len(audio), 0)

    def test_coupure_et_micro_par_defaut(self):
        self.assertIsNone(self._capture([0.001] * 50, allowed=lambda: False)[0])
        audio, mic = self._capture([0.2] * 50, device=None)                           # l'entrée par défaut entend la musique
        self.assertIsNone(audio)
        self.assertEqual(mic.read_blocks, 0)

    def _interact(self, audio, heard=None, text="Et hier ?"):
        calls = []
        def api(action, **body):
            calls.append((action, body))
            if action == "heard":
                return heard or {}
            return {"ok": True, "spoken": False} if action in ("check", "thinking") else {}
        speech = MagicMock()
        speech.ask.return_value = (text, {"whisper": "small", "langue": "fr"})
        with patch.object(voice_worker, "api", api), patch.dict(sys.modules, sounddevice=MagicMock()), \
                patch.object(voice_worker, "capture_follow", return_value=audio), patch.object(voice_worker, "journal") as log:
            follow = voice_worker.interact("t", speech, MagicMock(is_set=lambda: False), suite=6, info={"journal": True})
        return follow, calls, speech, log

    def test_fenetre_vide_ni_transcription_ni_note_ni_journal(self):
        for audio in (np.empty(0, np.float32), None):
            follow, calls, speech, log = self._interact(audio)
            self.assertFalse(follow)
            self.assertEqual([a for a, _ in calls], ["check", "done"])
            self.assertEqual(calls[-1][1], {"id": "t", "note": ""})
            speech.ask.assert_not_called()
            log.assert_not_called()

    def test_phrase_enchainee_envoyee_sans_chercher_le_nom(self):
        follow, calls, speech, log = self._interact(np.ones(RATE, np.float32),
                                                    heard={"text": "Hier, 2 victoires.", "voie": "claude", "suite": 6})
        self.assertEqual(follow, 6)                                                   # la fenêtre se rouvre derrière
        self.assertEqual([b["text"] for a, b in calls if a == "heard"], ["Et hier ?"])
        speech.ask.assert_called_once()
        self.assertIsNone(speech.ask.call_args.args[1])                               # pas d'indice « Phospho ? »
        self.assertEqual(log.call_args.args[0]["source"], "suite")

    def test_bruit_et_phrases_inventees_par_whisper_jetes(self):
        for text in ("", "  ", "Sous-titres réalisés par la communauté d'Amara.org", "Merci d'avoir regardé cette vidéo !"):
            follow, calls, _, _ = self._interact(np.ones(RATE, np.float32), text=text)
            self.assertFalse(follow, text)
            self.assertNotIn("heard", [a for a, _ in calls], text)
            self.assertEqual(calls[-1], ("done", {"id": "t", "note": ""}))

    def test_reponse_sans_fenetre(self):
        follow, _, _, _ = self._interact(np.ones(RATE, np.float32), heard={"silence": True, "voie": "suite (silence)"})
        self.assertFalse(follow)

    def test_enchainement_jusqu_au_silence_et_six_au_plus(self):
        orders = []
        def api(action, **body):
            orders.append(action)
            return {"id": f"s{len(orders)}", "s": 6}
        with patch.object(voice_worker, "api", api), patch.object(voice_worker, "mic_device", return_value=3), \
                patch.dict(sys.modules, sounddevice=MagicMock()), \
                patch.object(voice_worker, "interact", side_effect=[6, 6, 0]) as interact:
            voice_worker.follow_up(MagicMock(), MagicMock(is_set=lambda: False), 6)
            self.assertEqual(interact.call_count, 3)
            self.assertEqual(interact.call_args.kwargs["suite"], 6.0)
            interact.reset_mock(side_effect=True)
            interact.return_value = 6
            voice_worker.follow_up(MagicMock(), MagicMock(is_set=lambda: False), 6)
            self.assertEqual(interact.call_count, voice_worker.SUITE_MAX)
            interact.reset_mock()
            voice_worker.follow_up(MagicMock(), MagicMock(is_set=lambda: False), 0)   # pas de fenêtre demandée
            interact.assert_not_called()

    def test_serveur_qui_refuse_ou_micro_par_defaut_rien_ne_s_ouvre(self):
        with patch.object(voice_worker, "api", return_value={}), patch.object(voice_worker, "mic_device", return_value=3), \
                patch.dict(sys.modules, sounddevice=MagicMock()), patch.object(voice_worker, "interact") as interact:
            voice_worker.follow_up(MagicMock(), MagicMock(is_set=lambda: False), 6)
            interact.assert_not_called()
        with patch.object(voice_worker, "api") as api, patch.object(voice_worker, "mic_device", return_value=None), \
                patch.dict(sys.modules, sounddevice=MagicMock()):
            voice_worker.follow_up(MagicMock(), MagicMock(is_set=lambda: False), 6)
            api.assert_not_called()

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
