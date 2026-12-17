import json
import sys
import tempfile
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch

import phospho_conversation
import phospho_llm as llm
import phospho_voice as voice
from phospho_text import strip_tags


class Dialogue(unittest.TestCase):
    def setUp(self):
        self.live = {"state": "MENUS", "queue_id": ""}
        # Le parcours vocal compare la variante simple. Le tirage est testé à part.
        self.enterContext(patch("phospho_reponses.random.choice", side_effect=lambda options: options[0]))
        self.memory = Mock()
        self.memory.related_exchange.return_value = None
        self.valo = Mock(_lock=threading.Lock(), _state={"live": self.live})
        self.enterContext(patch.dict(sys.modules, valorant_source=self.valo, phospho_memory=self.memory))
        self.enterContext(patch.object(voice, "_warm_llm"))
        self.enterContext(patch("phospho_humeur.snapshot", return_value={"niveau": "normal", "raisons": []}))
        self.enterContext(patch.object(voice, "wake", dict(voice.wake, day="", ok=0, faux=0)))
        self.enterContext(patch.object(voice, "settings", dict(voice.defaults)))
        self.enterContext(patch.object(voice, "announcements", []))
        self.enterContext(patch.object(voice, "en_route", {}))
        self.enterContext(patch.object(voice, "annulees", set()))
        self.enterContext(patch("ia_workers.workers.status", return_value={"voix": "en marche"}))
        self.reply = self.enterContext(patch("phospho_llm.reply", return_value=None))
        # Les échanges des tests ne vont jamais dans le vrai phospho_conversation.jsonl
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(phospho_conversation, "FILE", folder / "conversation.jsonl"))
        self.enterContext(patch("phospho_carnet.FILE", folder / "carnet.json"))      # ni dans le vrai carnet
        self.enterContext(patch("phospho_ordres.FILE", folder / "ordres.json"))
        voice.reset()
        self.addCleanup(voice.reset)

    def command(self, action, **data):
        return voice.command(action, data, lambda: {"artist": "Doja Cat", "title": "Cards"})

    def test_enveloppe_attend_le_depart_et_expire(self):
        broadcast = Mock()
        with patch.object(voice, "_playback", None), patch.object(voice.time, "monotonic", return_value=10.0) as mono, \
                patch.object(voice.time, "time", return_value=100.0):
            self.assertTrue(voice.update_levels({"id": "test", "step": 40, "levels": "09"}, broadcast))
            self.assertIsNone(voice.voice_levels())
            broadcast.assert_not_called()
            self.assertTrue(voice.update_levels({"id": "test", "start": True}, broadcast))
            snapshot = {"step": 40, "levels": "09", "t0": 100060}
            broadcast.assert_called_once_with(snapshot)
            self.assertEqual(voice.voice_levels(), snapshot)
            self.assertEqual(voice.mouth_level(10.11), 1)
            self.live["state"] = "INGAME"
            self.assertIsNone(voice.mouth_level(10.11))
            self.assertFalse(voice.update_levels({"id": "ancien", "stop": True}, broadcast))
            mono.return_value = 11.15
            self.assertIsNone(voice.voice_levels())

    def test_arret_vide_enveloppe(self):
        broadcast = Mock()
        with patch.object(voice, "_playback", None):
            voice.update_levels({"id": "test", "step": 40, "levels": "9"}, broadcast)
            voice.update_levels({"id": "test", "start": True}, broadcast)
            self.assertTrue(voice.update_levels({"id": "test", "stop": True}, broadcast))
            broadcast.assert_called_with(None)
            self.assertIsNone(voice.voice_levels())

    def test_le_chouchou_declenche_un_rougissement_silencieux(self):
        self.assertTrue(voice.listen())
        token = self.command("cmd")["id"]
        self.command("thinking", id=token)
        current = {"playing": True, "artist": "Little Simz", "title": "Gorilla"}
        with patch("phospho_gouts.update", return_value={}), \
                patch("phospho_gouts.relation", return_value="chouchou"), \
                patch("phospho_gouts.blush") as blush:
            result = voice.command("heard", {"id": token, "text": "Tu aimes ce son ?"}, lambda: current)
        self.assertFalse(result["spoken"])
        self.assertEqual(result["speech_text"], "")
        blush.assert_called_once_with()
        self.memory.speak.assert_not_called()

    def test_souvenir_vocal_reserve_et_appose_l_etiquette(self):
        self.assertTrue(voice.listen())
        token = self.command("cmd")["id"]
        self.command("thinking", id=token)
        phrase = "Il y a un an, tu faisais un ace sur Ascent."
        with patch("phospho_llm.find_souvenir", return_value={"date": "2025-12-03", "text": phrase}), \
                patch("phospho_llm.claim_souvenir", return_value=True) as claim:
            result = self.command("heard", id=token, text="Raconte-moi un souvenir")
        claim.assert_called_once_with("2025-12-03")
        self.assertEqual(result["speech_text"], phrase)
        self.memory.speak_exchange.assert_called_once_with(
            phrase, question="Raconte-moi un souvenir", music={"artist": "Doja Cat", "title": "Cards"},
            ticket=token, spoken=True, label="Souvenir")

    def test_raccourci_reponse_et_bulle(self):
        self.assertTrue(voice.listen())
        self.assertFalse(voice.listen())
        token = self.command("cmd")["id"]
        self.assertEqual(voice.status()["phase"], "écoute")
        self.assertFalse(self.command("heard", id="ancien", text="bonjour"))
        self.command("thinking", id=token)
        answer = self.command("heard", id=token, text="C’est quoi ce son ?")
        self.assertEqual(answer["text"], "Cards de Doja Cat")
        self.assertEqual(answer["speech_text"], "<titre>Cards</titre> de <titre>Doja Cat</titre>")
        self.memory.speak_exchange.assert_called_once_with(
            answer["text"], question="C’est quoi ce son ?", music={"artist": "Doja Cat", "title": "Cards"},
            ticket=token, spoken=True, label=None)
        self.command("done", id=token)
        self.memory.finish_exchange.assert_called_once_with(token)
        self.assertEqual(voice.status()["phase"], "repos")

    def test_blind_test_la_phrase_est_une_reponse(self):
        """Pendant une manche, ce que la voix entend va au blind test, et le micro réécoute après."""
        import blindtest
        with patch.object(blindtest, "ecoute", return_value=True), \
                patch.object(blindtest, "entendu", side_effect=[None, "L'artiste, oui ! Et le titre ?"]) as heard:
            voice.listen()
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            self.assertTrue(self.command("heard", id=token, text="c'est Beyoncé")["silence"])   # faux : il se tait
            self.command("done", id=token)
            self.assertEqual(voice.status()["phase"], "demandé")                               # il réécoute tout seul
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            answer = self.command("heard", id=token, text="Rosalía")
            self.assertEqual(answer["text"], "L'artiste, oui ! Et le titre ?")
            self.assertEqual(answer["speech_text"], "[excite] L'artiste, oui ! Et le titre ?")
            self.assertEqual(answer["suite"], 0)
            self.assertEqual(heard.call_args.args[0], "Rosalía")
            self.reply.assert_not_called()
            self.memory.speak_exchange.assert_not_called()

    def test_blind_test_micro_ouvert_par_le_jeu_jamais_chez_claude(self):
        """La manche finit pendant que le micro écoute : la phrase (souvent inventée par Whisper sur la musique)
        ne part ni chez Claude ni vers « J'ai rien entendu »."""
        import blindtest
        with patch.object(blindtest, "ecoute", return_value=False), patch.object(blindtest, "entendu", return_value=None) as heard:
            for text in ("C'est parti.", "", "Sous-titrage ST' 501"):
                with self.subTest(text=text):
                    self.assertTrue(voice.listen(blindtest=True))
                    token = self.command("cmd")["id"]
                    self.command("thinking", id=token)
                    self.assertTrue(self.command("heard", id=token, text=text)["silence"])
                    self.command("done", id=token)
            self.reply.assert_not_called()
            self.assertEqual(voice.status()["phase"], "repos", "manche finie : il ne réécoute pas")
            voice.listen()                                                   # le bouton du micro, lui, répond normalement
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            self.assertEqual(self.command("heard", id=token, text="C’est quoi ce son ?")["text"], "Cards de Doja Cat")
            self.assertEqual(heard.call_count, 1, "seule la phrase vide va au jeu, les phrases inventées s'arrêtent avant")

    def test_coupure_en_competition_et_masque(self):
        voice.listen()
        token = self.command("cmd")["id"]
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertFalse(self.command("check", id=token))
        self.assertFalse(voice.listen())
        self.live.update(state="MENUS")
        voice.settings["hidden"] = True
        self.assertFalse(voice.listen())
        self.assertFalse(self.command("heard", id=token, text="heure"))

    def test_commande_inconnue_et_traduction(self):
        trans = Mock()
        with patch.dict(sys.modules, lyrics_translate=trans):
            self.assertIn("activée", voice.answer("Traduis les paroles", lambda: {}))
            trans.set_enabled.assert_called_once_with(True)
        # « ouvre un navigateur » ouvre Chrome depuis phospho_ouvrir.py : une demande qui n'existe pas
        self.assertIn("Tu peux", voice.answer("ouvre le frigo", lambda: {}))

    def test_question_libre_par_le_modele_local(self):
        self.reply.return_value = "Tu veux une idée de film ou de musique ?"
        self.assertEqual(voice.answer("tu me conseilles quoi pour ce soir", lambda: {"artist": "Doja Cat", "title": "Cards"}),
                         "Tu veux une idée de film ou de musique ?")
        self.reply.assert_called_once_with("tu me conseilles quoi pour ce soir", {})


class VoiceRegressions(Dialogue):
    def test_can_ask_for_phosphos_evening_summary(self):
        with patch.object(llm, "evening_reply", return_value="Je retiens ta victoire sur Bind.") as summary:
            self.assertTrue(voice.listen())
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            result = self.command("heard", id=token, text="Fais le bilan de ta journée.")
            self.assertEqual(result["speech_text"], summary.return_value)
            self.assertTrue(result["spoken"])
            self.assertEqual(result["voie"], "commande")
            summary.assert_called_once_with()
        self.reply.assert_not_called()

    def test_compliment_mimi_answers_without_ollama(self):
        for text in ("T'es mimi.", "T'es mimie.", "T'es trop mémi.", "Tu es vraiment mignon.", "T'es adorable !", "Tu gères !"):
            with self.subTest(text=text):
                self.assertEqual(voice.answer(text, lambda: {}), "Merci. Tu vas me faire rougir des pixels.")
                self.assertEqual(voice.route["question"], "compliment_mimi")
        self.reply.assert_not_called()
        voice.answer("Elle est mimi.", lambda: {})
        self.reply.assert_called_once()

    def test_compliment_adds_three_mood_points_per_exchange(self):
        import phospho_humeur
        from voice_worker import split_wake

        with tempfile.TemporaryDirectory() as folder, patch.object(phospho_humeur, "FILE", Path(folder) / "mood.json"):
            for raw in ("Fosfo, t'es mimi.", "Foussois. T'es gentil."):
                recognized, text = split_wake(raw, verified=True)
                self.assertTrue(recognized)
                self.assertTrue(voice.listen())
                token = self.command("cmd")["id"]
                self.command("thinking", id=token)
                self.assertEqual(self.command("heard", id=token, text=text)["voie"], "commande")
                self.assertEqual(self.command("heard", id=token, text=text), {})
                self.command("done", id=token)
            self.assertTrue(voice.listen())
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            self.command("heard", id=token, text="Elle est mimi.")
            saved = phospho_humeur.Mood(phospho_humeur.FILE)
            self.assertEqual(round(saved.data["score"]), 61)
            self.assertEqual([item["event"] for item in saved.data["events"]], ["compliment", "compliment"])

    def test_small_talk_does_not_send_music_or_match_details(self):
        music = {"artist": "Justin Buisson", "title": "Les IA", "playing": True}
        self.valo._state["rank"] = {"tier": "Or 2", "rr": 42}
        with patch.object(llm, "_matches", return_value=[{"map": "Bind", "result": "win"}]) as matches:
            voice.answer("Tu me remontes le moral ?", lambda: music)
        self.reply.assert_called_once_with("Tu me remontes le moral ?", {})
        matches.assert_not_called()

    def test_free_answer_only_carries_facts_for_the_requested_topic(self):
        music = {"artist": "Doja Cat", "title": "Cards"}
        with patch.object(llm, "_matches", return_value=[{"map": "Bind", "result": "win"}]) as matches:
            voice.free_answer("Tu reconnais ce refrain ?", lambda: music)
            self.reply.assert_called_with("Tu reconnais ce refrain ?", {"morceau en cours": "Cards de Doja Cat"})
            matches.assert_not_called()
            voice.free_answer("Le match, il était sur quelle map ?", lambda: music)
            self.reply.assert_called_with("Le match, il était sur quelle map ?",
                                          {"dernier match de Hedi": {"map": "Bind", "résultat": "victoire"}})

    def test_only_a_related_liked_exchange_reaches_ollama(self):
        memory = {"question": "Tu connais ce refrain disco ?", "answer": "Il mérite son propre concert."}
        music = {"artist": "Doja Cat", "title": "Cards", "playing": True}
        self.memory.related_exchange.return_value = memory
        self.reply.return_value = "Le concert du refrain disco, je prends ma place."
        question = "Tu reconnais ce refrain disco ?"
        self.assertEqual(voice.answer(question, lambda: music), self.reply.return_value)
        self.memory.related_exchange.assert_called_once_with(question, music)
        self.assertEqual(self.reply.call_args.kwargs, {"memory": memory})

    def test_entire_words_and_explicit_questions(self):
        self.valo.snapshot.return_value = {"rank": {"tier": "Or 2", "rr": 10}}
        music = Mock(return_value={"title": "Cards", "artist": "Doja Cat"})
        for text in ("Faut souvent qu'elle arrive-t-il.", "C'est orange", "C'est étrange", "Je suis heureux"):
            with self.subTest(text=text):
                self.assertIn("Tu peux", voice.answer(text, music))
        self.valo.snapshot.assert_not_called()
        self.assertEqual(voice.answer("son rang", music), "Ton rang est Or 2.")
        self.assertEqual(voice.answer("Quel est mon rang ?", music), "Ton rang est Or 2.")
        self.assertEqual(voice.answer("Combien j'ai de RR ?", music), "Tu as 10 RR.")
        self.assertEqual(voice.answer("Mes RR ?", music), "Tu as 10 RR.")
        self.assertRegex(voice.answer("Quelle heure est-il ?", music), r"^Il est \d{2} h \d{2}\.$")
        self.assertEqual(voice.answer("C’est quoi ce son ?", music), "<titre>Cards</titre> de <titre>Doja Cat</titre>")

    def test_map_and_rank_markup(self):
        self.valo.snapshot.return_value = {"matches": [{"map": "Ascent", "result": "win",
                                                        "rounds_won": 13, "rounds_lost": 7}],
                                           "rank": {"tier": "Or 2", "rr": 10}}
        music = lambda: {}
        self.assertEqual(voice.answer("Mon dernier match ?", music), "Victoire sur <en>Ascent</en>, 13 à 7.")
        self.assertEqual(voice.answer("Mon rang ?", music), "Ton rang est Or 2.")
        self.assertEqual(voice.answer("Mes RR ?", music), "Tu as 10 RR.")

    def test_free_response_markup_reaches_only_speech(self):
        self.reply.return_value = "On écoute <en>Cards</en> de [[Doja Cat]]."
        self.assertTrue(voice.listen())
        token = self.command("cmd")["id"]
        self.command("thinking", id=token)
        response = self.command("heard", id=token, text="Qu'est-ce que tu écoutes ?")
        self.assertEqual(response["speech_text"], self.reply.return_value)
        self.assertEqual(response["text"], "On écoute Cards de Doja Cat.")
        self.memory.speak_exchange.assert_called_once_with(
            "On écoute Cards de Doja Cat.", question="Qu'est-ce que tu écoutes ?",
            music={"artist": "Doja Cat", "title": "Cards"}, ticket=token, spoken=True, label=None)

    def test_hide_waits_until_the_worker_finishes(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(voice, "FILE", Path(folder) / "voice.json"):
            voice.listen()
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            reply = self.command("heard", id=token, text="Cache-toi !")
            self.assertEqual(reply["text"], "Je me cache.")
            self.memory.speak.assert_called_once_with("Je me cache.", label=None, voice_ticket=token)
            self.assertTrue(self.command("check", id=token)["spoken"])
            self.assertFalse(voice.status()["hidden"])
            self.command("done", id="ancien")
            self.assertFalse(voice.status()["hidden"])
            self.command("done", id=token)
            self.assertTrue(voice.status()["hidden"])
            self.assertEqual(voice.status()["phase"], "repos")
            self.assertFalse(self.command("check", id=token))

    def test_transcribed_hide_command_replies_and_hides(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(voice, "FILE", Path(folder) / "voice.json"):
            self.assertTrue(voice.listen())
            token = self.command("cmd")["id"]
            self.command("thinking", id=token)
            reply = self.command("heard", id=token, text="Gâche-toi !")
            self.assertEqual(reply["text"], "Je me cache.")
            self.assertEqual(reply["voie"], "commande")
            self.assertFalse(voice.status()["hidden"])
            self.assertTrue(self.command("check", id=token)["spoken"])
            self.command("done", id=token)
            self.assertTrue(voice.status()["hidden"])
        self.reply.assert_not_called()

    def test_transcribed_time_question_bypasses_ollama(self):
        self.assertRegex(voice.answer("Que l’heure est-il ?", lambda: {}), r"^Il est \d{2} h \d{2}\.$")
        self.reply.assert_not_called()

    def test_humeur_repond_directement(self):
        for text in ("Ça va ?", "Comment tu vas ?", "Comment vas-tu aujourd’hui ?"):
            with self.subTest(text=text):
                self.assertEqual(voice.answer(text, lambda: {}), "Aujourd'hui je me sens tranquille. Et toi ?")
                self.assertEqual(voice.route["last"], "commande")
        self.reply.assert_not_called()

    def test_free_question_in_swiftplay_without_loading_ollama(self):
        for state in ("PREGAME", "INGAME"):
            with self.subTest(state=state):
                self.live.update(state=state, queue_id="swiftplay")
                self.assertTrue(voice.listen())
                token = self.command("cmd")["id"]
                self.command("thinking", id=token)
                self.assertEqual(self.command("heard", id=token, text="Comment tu vas ?")["text"],
                                 "Pas pendant une partie.")
                self.assertEqual(voice.answer("C’est quoi ce son ?", lambda: {}), "Je ne vois aucun morceau en lecture.")
                self.command("done", id=token)
        self.reply.assert_not_called()


class Conversation(Dialogue):
    def ask(self, text):
        self.assertTrue(voice.listen())
        token = self.command("cmd")["id"]
        self.command("thinking", id=token)
        result = self.command("heard", id=token, text=text)
        self.command("done", id=token)
        return result

    def test_humeur_de_claude_dans_la_voix_pas_dans_la_bulle(self):
        self.reply.return_value = "Dix objets sur le canapé, Hedi !"
        with patch("phospho_llm.last_brain", return_value="claude"), \
                patch("phospho_llm.derniere_humeur", return_value="agace"):
            result = self.ask("C'est le bordel chez moi ?")
        self.assertEqual(result["text"], "Dix objets sur le canapé, Hedi !")
        self.assertEqual(result["speech_text"], "[agace] Dix objets sur le canapé, Hedi !")
        with patch("phospho_llm.last_brain", return_value="ollama"), \
                patch("phospho_llm.derniere_humeur", return_value="agace"):
            self.assertEqual(self.ask("Et maintenant ?")["speech_text"], "Dix objets sur le canapé, Hedi !")

    def test_cerveau_local_sa_voie_et_son_humeur(self):
        self.reply.return_value = "Tranquille, et toi ?"
        with patch("phospho_llm.last_brain", return_value="local"), \
                patch("phospho_llm.derniere_humeur", return_value="excite"):
            result = self.ask("Coucou, ça va ?")
        self.assertEqual(result["voie"], "local")
        self.assertEqual(result["text"], "Tranquille, et toi ?")
        self.assertEqual(result["speech_text"], "[excite] Tranquille, et toi ?")

    def test_un_ordre_appris_puis_lance(self):
        with patch("phospho_ouvrir.ouvrir", return_value={"ouvert": "DaVinci Resolve"}) as ouvrir:
            self.assertIn("Je le garde ?", voice.answer("Quand je dis mode montage, ouvre DaVinci", dict))
            ouvrir.assert_not_called()
            self.assertIn("retenu", voice.answer("Oui", dict, suite=True))
            self.assertIn("c'est parti", voice.answer("Phospho, mode montage", dict))
            ouvrir.assert_called_once()
        self.reply.assert_not_called()

    def test_le_carnet_repond_sans_cerveau(self):
        self.assertIn("noté", voice.answer("Retiens que je déteste le jazz", dict))
        self.assertEqual(voice.route["question"], "carnet")
        self.reply.assert_not_called()

    def test_les_potes_passent_avant_les_commandes(self):
        with patch("phospho_potes.entendu", return_value="Enchanté Sam ! Bouge pas deux secondes."):
            result = self.ask("Phospho, je m'appelle Sam")
        self.assertEqual(result["text"], "Enchanté Sam ! Bouge pas deux secondes.")
        self.assertEqual(result["voie"], "commande")
        self.reply.assert_not_called()
        with patch("phospho_potes.entendu", return_value=None):
            self.assertEqual(self.ask("Quelle heure est-il ?")["voie"], "commande")

    def test_humeur_des_reponses_ecrites_dans_la_voix_pas_dans_la_bulle(self):
        self.enterContext(patch("phospho_humeur.record"))
        result = self.ask("T'es mimi.")                                   # compliment_mimi : humeur = "excite"
        self.assertEqual(result["text"], "Merci. Tu vas me faire rougir des pixels.")
        self.assertEqual(result["speech_text"], "[excite] Merci. Tu vas me faire rougir des pixels.")
        self.assertEqual(self.ask("Quelle heure est-il ?")["speech_text"][:1], "I")   # sans humeur : calme

    def test_chaque_echange_est_garde_avec_sa_voie(self):
        self.reply.return_value = "Basquiat, c'est un peintre de New York."
        with patch("phospho_llm.last_brain", return_value="claude"):
            result = self.ask("C'est qui Basquiat ?")
        self.assertEqual(result["voie"], "claude")
        self.memory.speak_exchange.assert_called_once()          # une réponse de Claude peut être aimée, comme les autres
        with patch("phospho_llm.last_brain", return_value="ollama"):
            self.assertEqual(self.ask("Et il est né quand ?")["voie"], "ollama")
        kept = phospho_conversation.recent()
        self.assertEqual([(e["hedi"], e["phospho"], e["voie"]) for e in kept], [
            ("C'est qui Basquiat ?", "Basquiat, c'est un peintre de New York.", "claude"),
            ("Et il est né quand ?", "Basquiat, c'est un peintre de New York.", "ollama")])

    def test_rien_entendu_ne_garde_rien(self):
        self.assertTrue(self.ask("...")["text"])                 # Phospho dit qu'il n'a rien entendu
        self.assertEqual(phospho_conversation.recent(), [])


class AccentMarkup(unittest.TestCase):
    def test_ollama_social_reply_gets_the_utterance_alone(self):
        question = "Tu me remontes le moral ?"
        with patch.multiple(llm, settings=Mock(return_value={"enabled": True}),
                            _in_game=Mock(return_value=False), available=Mock(return_value=True),
                            _chat=Mock(return_value=json.dumps({"reponse": "Je viens de gagner sur Bind !"}))):
            self.assertIsNone(llm.reply(question, {}))
            self.assertEqual(llm._chat.call_args.args[0][-1], {"role": "user", "content": question})
            llm._chat.return_value = json.dumps({"reponse": "Je suis là. Tu veux me raconter ?"})
            self.assertEqual(llm.reply(question, {}), "Je suis là. Tu veux me raconter ?")

    def test_strip_tags_including_unclosed_and_raw_phonemes(self):
        self.assertEqual(strip_tags("On écoute <titre>[[Cards]]</titre> de <en>Doja Cat."), "On écoute Cards de Doja Cat.")
        self.assertEqual(strip_tags("Victoire sur <en Ascent"), "Victoire sur  Ascent")

    def test_ollama_validates_visible_text_and_preserves_spoken_markup(self):
        marked = "On écoute <en>Cards</en> de <en>Doja Cat</en>."
        raw = json.dumps({"reponse": marked})
        with patch.multiple(llm, settings=Mock(return_value={"enabled": True}),
                            _in_game=Mock(return_value=False), available=Mock(return_value=True),
                            _chat=Mock(return_value=raw)):
            result = llm.reply("Quel morceau ?", {"morceau": "Cards de Doja Cat"})
            self.assertEqual(result, marked)
            self.assertIn("<en> et </en>", llm._chat.call_args.args[0][0]["content"])
            llm._chat.return_value = json.dumps({"reponse": "On écoute <en>Cards et tu as 999 RR</en>."})
            self.assertIsNone(llm.reply("Quel morceau ?", {"morceau": "Cards de Doja Cat"}))


class MotDeReveil(Dialogue):
    def test_reveil_puis_reponse_et_compteurs(self):
        self.assertFalse(self.command("wake_ok", model=False)["ok"])                 # pas de modèle : pas d'écoute
        self.assertFalse(self.command("wake_ok", model=True, active=False)["ok"])
        self.assertFalse(voice.status()["wake_listening"])
        self.assertTrue(self.command("wake_ok", model=True, active=True)["ok"])
        self.assertTrue(voice.status()["wake_listening"])
        token = self.command("wake", score=0.8)["id"]
        self.assertEqual(voice.status()["phase"], "écoute")
        self.assertFalse(self.command("wake_ok", model=True)["ok"])                  # micro au worker, pas au réveil
        self.command("thinking", id=token)
        self.assertEqual(self.command("heard", id=token, text="c'est quoi ce son")["text"], "Cards de Doja Cat")
        self.command("done", id=token)
        self.command("wake_faux", score=0.6)                                       # refusé par Whisper : invisible
        s = voice.status()
        self.assertEqual((s["wakes_today"], s["false_wakes_today"], s["phase"]), (1, 1, "repos"))

    def test_cache_n_entend_que_reviens(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(voice, "FILE", Path(folder) / "voice.json"):
            voice.settings["hidden"] = True
            self.assertFalse(voice.listen())                                         # raccourci coupé
            self.assertTrue(self.command("wake_ok", model=True)["ok"])
            token = self.command("wake", score=0.8)["id"]
            self.command("thinking", id=token)
            self.assertEqual(self.command("heard", id=token, text="C'est quoi ce son ?"), {})   # ignoré
            self.memory.speak.assert_not_called()
            self.command("done", id=token)
            token = self.command("wake", score=0.8)["id"]
            self.command("thinking", id=token)
            self.assertEqual(self.command("heard", id=token, text="Reviens !")["text"], "Coucou !")
            self.assertFalse(voice.status()["hidden"])
            self.command("done", id=token)
        self.reply.assert_not_called()

    def test_annonce_du_minuteur_par_le_worker(self):
        self.enterContext(patch.object(voice, "announcements", []))
        self.assertTrue(voice.announce("Ding ! Les 5 minutes sont passées."))
        order = self.command("cmd")
        self.assertEqual(order["say"], "Ding ! Les 5 minutes sont passées.")
        self.assertEqual((order["voice"], order["volume"]), (voice.settings["voice"], voice.settings["volume"]))
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertFalse(voice.announce("Ding !"))                                   # jamais en compétition
        self.live.update(state="MENUS")
        voice.settings["spoken"] = False
        self.assertFalse(voice.announce("Ding !"))                                   # réponse orale coupée

    def test_annonce_avec_une_humeur(self):
        self.enterContext(patch.object(voice, "announcements", []))
        self.assertTrue(voice.announce("Numéro 1 !", humeur="excite"))
        self.assertEqual(self.command("cmd")["say"], "[excite] Numéro 1 !")
        self.assertTrue(voice.announce("Encore toi.", humeur="inconnue"))            # humeur inconnue : calme
        self.assertEqual(self.command("cmd")["say"], "Encore toi.")
        self.assertTrue(voice.announce("La ligne", expires_at=10 ** 12, humeur="agace"))
        order = self.command("cmd")
        self.assertEqual((order["say"], order["expires_at"]), ("[agace] La ligne", 10 ** 12))

    def test_une_parole_en_retard_ne_passe_pas_devant_le_minuteur(self):
        self.enterContext(patch.object(voice, "announcements", []))
        with patch.object(voice.time, "time", return_value=100):
            voice.announce("Le refrain est passé", expires_at=99)
            voice.announce("La ligne en cours", expires_at=101)
            voice.announce("Ding !")
            order = self.command("cmd")
            self.assertEqual((order["say"], order["expires_at"]), ("La ligne en cours", 101))
            self.assertEqual(self.command("cmd")["say"], "Ding !")

    def test_j_ecoute_quoi(self):                                                  # journal du 2/12, 18:18
        self.assertTrue(self.command("wake_ok", model=True)["ok"])
        for question in ("J'écoute quoi ?", "Qu'est-ce que j'écoute ?", "C'est quoi cette musique ?",
                         "Quelle musique ?"):
            with self.subTest(question=question):
                token = self.command("wake", score=0.8)["id"]
                self.command("thinking", id=token)
                self.assertEqual(self.command("heard", id=token, text=question)["text"], "Cards de Doja Cat")
                self.command("done", id=token)

    def _answer(self, token, text):
        self.command("thinking", id=token)
        answer = self.command("heard", id=token, text=text)
        self.command("done", id=token)
        return answer

    def test_fenetre_de_reponse_apres_une_reponse(self):
        token = self.command("wake", score=0.9)["id"]
        self.assertEqual(self._answer(token, "c'est quoi ce son")["suite"], 6)       # une vraie réponse : fenêtre de 6 s
        order = self.command("suite")
        self.assertEqual(order["s"], 6)
        status = voice.status()
        self.assertEqual((status["phase"], status["suite_ouverte"]), ("écoute", True))
        self.assertFalse(self.command("wake_ok", model=True)["ok"])                  # le micro est pris par la fenêtre
        self.reply.return_value = "Parce que c'est un tube."
        answer = self._answer(order["id"], "et pourquoi tu l'aimes")
        self.assertEqual((answer["text"], answer["suite"]), ("Parce que c'est un tube.", 6))
        self.assertIs(self.reply.call_args.kwargs["suite"], True)                    # le cerveau sait qu'il n'a pas été appelé
        status = voice.status()
        self.assertEqual((status["phase"], status["suite_ouverte"], status["wakes_today"]), ("repos", False, 1))

    def test_fenetre_de_reponse_il_se_tait_si_ce_n_est_pas_pour_lui(self):
        token = self.command("wake", score=0.9)["id"]
        self._answer(token, "c'est quoi ce son")
        self.memory.reset_mock()
        for heard in ("et je danse danse danse", "", "..."):                         # paroles de chanson, silence, bruit
            order = self.command("suite")
            answer = self._answer(order["id"], heard)
            self.assertEqual(answer.get("silence"), True, heard)
            self.assertNotIn("text", answer)
            self.assertEqual(voice.status()["phase"], "repos")
        self.memory.speak.assert_not_called()                                        # ni bulle, ni voix
        self.memory.speak_exchange.assert_not_called()
        self.assertEqual(phospho_conversation.recent(), phospho_conversation.recent()[:1])   # rien de plus gardé

    def test_demande_normale_incomprise_repond_toujours(self):
        token = self.command("wake", score=0.9)["id"]
        answer = self._answer(token, "et je danse danse danse")                      # avec son nom : il dit qu'il n'a pas compris
        self.assertTrue(answer["text"])
        self.assertEqual(answer["suite"], 0)                                         # mais pas de fenêtre derrière
        self.assertNotIn("suite", self.reply.call_args.kwargs)

    def test_pas_de_fenetre_apres_une_commande_sans_suite_ni_si_coupee(self):
        token = self.command("wake", score=0.9)["id"]
        self.assertEqual(self._answer(token, "Phospho cache-toi")["suite"], 0)
        voice.settings["hidden"] = False
        voice.settings["suite"] = False
        token = self.command("wake", score=0.9)["id"]
        self.assertEqual(self._answer(token, "c'est quoi ce son")["suite"], 0)
        self.assertEqual(self.command("suite"), {})
        voice.settings["suite"] = True
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertEqual(self.command("suite"), {})                                  # jamais en compétition

    def test_un_clic_arrete_la_conversation(self):
        self.assertFalse(voice.couper())                                             # rien en cours : un clic normal
        for etape in ("écoute", "réflexion", "réponse"):
            with self.subTest(etape=etape):
                token = self.command("wake", score=0.9)["id"]
                if etape != "écoute":
                    self.command("thinking", id=token)
                if etape == "réponse":
                    self.command("heard", id=token, text="c'est quoi ce son")
                self.assertEqual(voice.status()["phase"], etape)
                self.assertTrue(voice.couper())
                self.memory.couper_bulle.assert_called_with(token)
                self.assertEqual(voice.status()["phase"], "repos")
                self.assertFalse(voice.occupe())                                     # la musique remonte
                self.assertEqual(self.command("check", id=token), {})                # le worker s'arrête
                self.assertEqual(self.command("done", id=token), {"coupe": True})    # et n'ouvre pas la fenêtre
                self.assertEqual(self.command("done", id=token), {})
        self.assertTrue(self.command("wake", score=0.9)["id"])                       # on peut le rappeler

    def test_un_clic_pendant_la_reflexion_jette_la_reponse(self):
        token = self.command("wake", score=0.9)["id"]
        self.command("thinking", id=token)
        self.reply.side_effect = lambda *a, **k: voice.couper() and "Trop tard."
        self.assertEqual(self.command("heard", id=token, text="raconte un truc sur la lune"), {})
        self.memory.speak_exchange.assert_not_called()
        self.memory.speak.assert_not_called()

    def test_un_clic_ferme_la_fenetre_de_reponse(self):
        token = self.command("suite")["id"]
        self.assertTrue(voice.couper())
        self.assertEqual(self.command("check", id=token), {})

    def test_le_micro_reste_ouvert_pour_l_accord_du_pote(self):
        for attend, suite in ((True, voice.settings["suite_s"]), (False, 0)):
            with patch("phospho_vue.demander", return_value="Tu veux bien ?"), \
                    patch("phospho_vue.attend_accord", return_value=attend):
                token = self.command("wake", score=0.9)["id"]
                self.command("thinking", id=token)
                r = self.command("heard", id=token, text="Prends une photo")
                self.assertEqual((r["text"], r["suite"]), ("Tu veux bien ?", suite))
                self.command("done", id=token)
        with patch("phospho_vue.entendu", return_value="Merci !") as entendu:
            token = self.command("wake", score=0.9)["id"]
            self.command("thinking", id=token)
            self.assertEqual(self.command("heard", id=token, text="je suis d'accord pour la photo")["text"], "Merci !")
        entendu.assert_called_once_with("je suis d'accord pour la photo")

    def test_un_clic_coupe_ce_qu_il_dit_tout_seul(self):
        self.assertFalse(voice.couper())
        for phrase in ("Le briefing.", "L'arrêté du jour.", "La suite."):
            voice.announce(phrase)
        un, deux = self.command("cmd")["annonce"], self.command("cmd")["annonce"]    # le worker en prend d'avance
        self.assertTrue(self.command("annonce", etat="debut", id=un)["ok"])
        self.assertTrue(voice.occupe())
        with patch("phospho_radio.voix_coupee") as radio:
            self.assertEqual(voice.couper(), "annonce")
        radio.assert_called_once_with()
        self.memory.couper_annonce.assert_called_once_with()
        self.assertFalse(voice.occupe())                                             # la musique remonte
        self.assertEqual(voice.announcements, [])
        self.assertFalse(self.command("annonce", etat="lecture", id=un)["ok"])       # la voix s'arrête
        self.command("annonce", etat="fin", id=un)
        self.assertFalse(self.command("annonce", etat="attente", id=deux)["ok"])     # la suivante ne part pas
        self.command("annonce", etat="fin", id=deux)
        self.assertEqual((voice.en_route, voice.annulees), ({}, set()))
        self.assertFalse(voice.couper())                                             # le clic d'après est normal
        voice.announce("Plus tard.")
        trois = self.command("cmd")["annonce"]
        self.assertTrue(self.command("annonce", etat="attente", id=trois)["ok"])     # il peut reparler
        self.command("annonce", etat="fin", id=trois)

    def test_une_annonce_oubliee_par_le_worker_ne_bloque_pas_les_clics(self):
        voice.en_route["vieille"] = voice.time.monotonic() - 1
        self.assertFalse(voice.couper())
        self.assertEqual(voice.en_route, {})

    def test_un_clic_ne_coupe_pas_le_micro_du_blind_test(self):
        self.assertTrue(voice.listen(blindtest=True))
        self.assertFalse(voice.couper())
        self.assertEqual(voice.status()["phase"], "demandé")

    def test_duree_de_la_fenetre_reglable(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(voice, "FILE", Path(folder) / "voice.json"):
            voice.configure({"suite_s": 9})
            self.assertEqual(self.command("suite")["s"], 9)
            for wrong in (1, 40, 4.5, "6"):
                with self.assertRaises(ValueError):
                    voice.configure({"suite_s": wrong})

    def test_pas_de_reveil_en_competition_cache_ou_coupe(self):
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertFalse(self.command("wake_ok", model=True)["ok"])
        self.assertEqual(self.command("wake"), {})
        self.live.update(state="MENUS")
        voice.settings["hidden"] = True
        self.assertTrue(self.command("wake_ok", model=True)["ok"])                  # caché : écoute « reviens »
        voice.settings.update(hidden=False, wake=False)
        self.assertFalse(self.command("wake_ok", model=True)["ok"])
        self.assertEqual(self.command("wake"), {})


class NomPhospho(unittest.TestCase):
    def test_nom_corrige(self):
        self.assertEqual(voice.nom_phospho("T'es gentil, Fosfo."), "T'es gentil, Phospho.")
        self.assertEqual(voice.nom_phospho("fosso mets du son"), "Phospho mets du son")
        self.assertEqual(voice.nom_phospho("Phosfo ? Phospho !"), "Phospho ? Phospho !")

    def test_autres_mots_intacts(self):
        for texte in ("Le phosphore brille", "une fosse", "Fosfomycine", "photo"):
            self.assertEqual(voice.nom_phospho(texte), texte)
