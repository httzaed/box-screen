from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import Mock, patch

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
        self.enterContext(patch("phospho_journee.briefing", return_value=None))
        self.enterContext(patch.object(memory, "_concert_waiting", return_value=False))   # le thérémine a ses tests
        self.enterContext(patch.object(memory, "_classement_waiting", return_value=False))
        self.enterContext(patch.object(memory, "_chantier_a_dire", return_value=None))
        self.enterContext(patch.object(memory, "_menage_a_dire", return_value=False))   # le ménage a ses tests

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


class Briefing(unittest.TestCase):
    """Le briefing du premier lancement du jour : une bulle sur la journée d'hier, une seule fois par jour."""

    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(memory, "FILE", folder / "memory.json"))
        self.enterContext(patch.object(memory, "_companion", None))
        self.now = datetime(2026, 12, 6, 14, 3).timestamp()
        self.clock = self.enterContext(patch.object(memory.time, "time", return_value=self.now))
        self.calm = self.enterContext(patch.object(memory, "_calm", return_value=True))
        self.text = self.enterContext(patch("phospho_journee.briefing", return_value="Salut Hedi. Hier : 2 parties."))
        self.arrete = self.enterContext(patch.object(memory, "_arrete", return_value=""))
        self.haut = self.enterContext(patch.object(memory, "_dire_haut"))
        self.enterContext(patch.object(memory, "_concert_waiting", return_value=False))   # le thérémine a ses tests
        self.enterContext(patch.object(memory, "_classement_waiting", return_value=False))
        self.enterContext(patch.object(memory, "_chantier_a_dire", return_value=None))
        self.enterContext(patch.object(memory, "_menage_a_dire", return_value=False))   # le ménage a ses tests

    def poll(self, mirror=True):
        return memory.state(dict, allow_mirror=mirror)

    def test_une_bulle_longue_au_premier_passage_puis_plus_rien_de_la_journee(self):
        bubble = self.poll()
        self.assertEqual((bubble["text"], bubble["label"], bubble["ms"]),
                         ("Salut Hedi. Hier : 2 parties.", "Hier", memory.BRIEFING_BUBBLE * 1000))
        self.clock.return_value += 3600
        self.assertEqual(self.poll()["text"], "")
        with patch.object(memory, "_companion", None):          # relance du launcher le même jour
            self.assertEqual(self.poll()["text"], "")
        self.text.assert_called_once()

    def test_dit_a_voix_haute_avec_l_arrete_du_jour(self):
        self.arrete.return_value = "À la mairie, l'arrêté numéro 4 : Le métro est gratuit."
        bubble = self.poll()
        self.assertEqual(bubble["text"], "Salut Hedi. Hier : 2 parties. À la mairie, l'arrêté numéro 4 : Le métro est gratuit.")
        self.assertEqual(bubble["ms"], (memory.BRIEFING_BUBBLE + memory.ARRETE_BUBBLE) * 1000)
        self.assertEqual([c.args for c in self.haut.call_args_list],
                         [("Salut Hedi. Hier : 2 parties.", "calme"),
                          ("À la mairie, l'arrêté numéro 4 : Le métro est gratuit.", "calme")])

    def test_la_journee_change_a_5_h(self):
        self.poll()
        self.clock.return_value = datetime(2026, 12, 7, 2, 0).timestamp()
        self.assertEqual(self.poll()["text"], "")
        self.clock.return_value = datetime(2026, 12, 7, 9, 0).timestamp()
        self.assertEqual(self.poll()["label"], "Hier")

    def test_il_attend_que_hedi_soit_la_et_hors_partie(self):
        self.calm.return_value = False
        self.assertEqual(self.poll()["text"], "")
        self.clock.return_value += 10
        self.calm.return_value = True
        self.assertEqual(self.poll()["label"], "Hier")

    def test_rien_a_dire_hier_pas_de_bulle_et_pas_de_nouvel_essai(self):
        self.text.return_value = None
        self.assertEqual(self.poll()["text"], "")
        self.clock.return_value += 60
        self.poll()
        self.text.assert_called_once()

    def test_le_bureau_et_le_boitier_ne_le_declenchent_pas(self):
        self.assertEqual(self.poll(mirror=False)["text"], "")
        self.text.assert_not_called()


class DireHaut(unittest.TestCase):
    def test_seulement_si_rien_ne_joue(self):
        voice = Mock()
        with patch.dict(sys.modules, phospho_voice=voice), patch("music_playback.music_on", return_value=True):
            self.assertFalse(memory._dire_haut("Salut Hedi.", "excite"))
        voice.announce.assert_not_called()
        with patch.dict(sys.modules, phospho_voice=voice), patch("music_playback.music_on", return_value=False):
            memory._dire_haut("Salut Hedi.", "excite")
        voice.announce.assert_called_once_with("Salut Hedi.", humeur="excite")

    def test_l_arrete_du_jour(self):
        with patch("ville.mairie", return_value={"numero": 12, "phrase": "Les loyers sont gelés.", "texte": "X"}):
            self.assertEqual(memory._arrete(0), "À la mairie, l'arrêté numéro 12 : Les loyers sont gelés.")
        with patch("ville.mairie", return_value={"numero": 1, "phrase": ""}):
            self.assertEqual(memory._arrete(0), "")


class Offers(unittest.TestCase):
    """Pendant une pause de musique, Phospho propose un morceau. Un clic sur lui, ou « vas-y », et il le lance."""
    now = 100 * memory.DAY + 40000

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.pet = memory.Companion(Path(folder) / "memory.json")
        self.pet.data["briefing_day"] = self.day(self.now)        # le briefing du jour est déjà passé
        self.enterContext(patch.object(memory, "_companion", self.pet))
        self.history = []
        self.enterContext(patch.object(memory.wrapped, "load_history", return_value=self.history))
        self.enterContext(patch.object(memory.wrapped, "load_exclude",
                                       return_value={"include": [], "artists": [], "titles": []}))
        self.enterContext(patch.object(memory.wrapped, "_songs_with_lyrics", return_value=set()))
        self.enterContext(patch.object(memory, "_calm", return_value=True))
        self.concert = self.enterContext(patch.object(memory, "_concert_waiting", return_value=False))
        self.classement = self.enterContext(patch.object(memory, "_classement_waiting", return_value=False))
        self.chantier = self.enterContext(patch.object(memory, "_chantier_a_dire", return_value=None))
        self.menage = self.enterContext(patch.object(memory, "_menage_a_dire", return_value=False))
        self.carte = self.enterContext(patch.object(memory, "_carte_a_dire", return_value=None))
        self.enterContext(patch.object(memory, "_projet_a_demander", return_value=False))   # jamais le vrai carnet
        self.haut = self.enterContext(patch.object(memory, "_dire_haut"))
        self.mood = self.enterContext(patch("phospho_humeur.record"))
        self.enterContext(patch("phospho_humeur.day_at", side_effect=lambda t: f"jour-{int(t // memory.DAY)}"))
        self.gouts = self.enterContext(patch("phospho_gouts.snapshot", return_value={
            "artiste_du_mois": {"artist": "Peggy Gou", "ak": "peggygou", "ecoutes": 23}}))
        self.launch = self.enterContext(patch("phospho_dj.launch", return_value="lancé"))
        self.find = self.enterContext(patch("phospho_dj.find", return_value={
            "vid": "AAAAAAAAAAA", "artiste": "Peggy Gou", "titre": "Lobster Telephone"}))

    @staticmethod
    def day(t):
        return f"jour-{int(t // memory.DAY)}"

    def heard(self, artist, title, days_ago, times=1, vid=None):
        for i in range(times):
            self.history.append({"artist": artist, "title": title, "t": self.now - days_ago * memory.DAY - i * 400,
                                 "listened": 180, "duration": 180, "vid": vid})
        self.history.sort(key=lambda row: row["t"])

    def pause_after(self, artist="Little Simz", title="Woman", gap=60):
        """Un morceau joue, puis la musique s'arrête depuis `gap` secondes."""
        self.heard(artist, title, 0)
        self.heard(artist, "Autre titre", 1)                      # deux morceaux courts : c'est bien un musicien
        self.pet.update({"playing": True, "artist": artist, "title": title, "raw_position": 5, "duration": 180},
                        self.now - gap)
        self.pet.autonomous(self.now)

    def test_il_reclame_son_artiste_du_mois_une_fois_par_jour(self):
        self.pause_after()
        self.assertEqual(self.pet.message, "Hedi, tu me mets du Peggy Gou ? Clique sur moi pour dire oui.")
        self.assertEqual(self.pet.ms, memory.OFFER_BUBBLE * 1000)
        self.assertEqual(self.pet.likeable(self.now + 30), self.pet.serial)
        self.pet.until = 0
        self.pet.offer = None
        self.pet.last_offer = 0
        self.pet.autonomous(self.now + 5)                         # même jour : il ne redemande pas
        self.assertIsNone(self.pet.offer)

    def test_dimanche_soir_il_propose_le_classement(self):
        self.classement.return_value = True
        with patch("phospho_classement.propose", return_value="Hedi, c'est l'heure du classement. On regarde ? Clique sur moi.") as prop:
            self.pet.autonomous(self.now)
        prop.assert_called_once()
        self.assertEqual(self.pet.message, "Hedi, c'est l'heure du classement. On regarde ? Clique sur moi.")
        self.assertEqual(self.pet.offer["show"], "classement")
        self.assertTrue(self.pet.like(self.pet.serial, self.now + 10))
        self.assertEqual(self.pet.show["what"], "classement")
        self.launch.assert_not_called()

    def test_il_demande_des_nouvelles_d_un_projet(self):
        with patch.object(memory, "_projet_a_demander", return_value=True), \
                patch("phospho_carnet.demander", return_value="T'en es où, Hedi ?"):
            with patch.object(memory, "_pas_seul", return_value=True):
                self.pet.autonomous(self.now)
                self.assertNotEqual(self.pet.message, "T'en es où, Hedi ?")      # pas devant un invité
            self.pet.autonomous(self.now + 10)
        self.assertEqual(self.pet.message, "T'en es où, Hedi ?")
        self.haut.assert_called_once_with("T'en es où, Hedi ?", "calme")

    def test_il_dit_ce_qu_il_a_vu_de_l_appart_puis_les_led_en_or_quand_c_est_range(self):
        self.menage.return_value = True
        with patch("menage.parler", return_value=("Hedi, ça s'entasse.", "taquin", False)) as parle, \
                patch.object(memory, "_leds_or") as leds:
            self.pet.autonomous(self.now)
        parle.assert_called_once()
        self.assertEqual((self.pet.message, self.pet.mood, self.pet.label), ("Hedi, ça s'entasse.", "taquin", "Ménage"))
        self.haut.assert_called_once_with("Hedi, ça s'entasse.", "calme")       # à voix haute si rien ne joue
        self.assertIsNone(self.pet.offer)                           # rien à accepter : il le dit, c'est tout
        leds.assert_not_called()
        self.pet.until = 0
        with patch("menage.parler", return_value=("C'est rangé, Hedi !", "content", True)), \
                patch.object(memory, "_leds_or") as leds:
            self.pet.autonomous(self.now + 60)                       # pas deux phrases à moins de 30 min
            self.assertEqual(self.pet.message, "Hedi, ça s'entasse.")
            self.pet.autonomous(self.now + memory.OFFER_GAP + 5)
        self.assertEqual(self.pet.message, "C'est rangé, Hedi !")
        leds.assert_called_once()
        self.launch.assert_not_called()

    def test_la_carte_graphique_tire_trop_il_le_dit_une_fois_a_voix_haute(self):
        texte = "Hedi, ta carte graphique a le droit de tirer jusqu'à 480 watts."
        self.carte.return_value = texte
        voice = Mock()
        with patch("pc_health.alerte_carte", return_value=texte), patch("pc_health.alerte_carte_dite") as dite, \
                patch.dict(sys.modules, phospho_voice=voice):
            self.pet.autonomous(self.now)
        self.assertEqual((self.pet.message, self.pet.label), (texte, "Carte graphique"))
        dite.assert_called_once_with(self.now)
        voice.announce.assert_called_once_with(texte, humeur="calme")
        self.assertIsNone(self.pet.offer)
        self.launch.assert_not_called()

    def test_il_a_travaille_au_labo_il_propose_d_aller_voir_une_fois(self):
        self.chantier.return_value = "1:3"
        self.pet.autonomous(self.now)
        self.assertEqual(self.pet.message, memory.CHANTIER_OFFER)
        self.assertEqual(self.pet.offer["show"], "labo")
        self.assertEqual(self.pet.like(self.pet.serial, self.now + 1), True)
        self.assertEqual(self.pet.show["what"], "labo")
        self.pet.until = 0
        self.pet.autonomous(self.now + memory.OFFER_GAP + 5)       # même nuit : il ne repropose pas
        self.assertIsNone(self.pet.offer)
        self.chantier.return_value = "1:4"                          # nuit suivante
        self.pet.autonomous(self.now + 2 * memory.OFFER_GAP + 10)
        self.assertEqual(self.pet.offer["show"], "labo")

    def test_un_clic_lance_le_morceau_et_lui_fait_plaisir(self):
        self.pause_after()
        self.assertTrue(self.pet.like(self.pet.serial, self.now + 20))
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[0]["vid"], "AAAAAAAAAAA")
        self.mood.assert_called_once_with("demande", self.now + 20, key=self.day(self.now))
        self.assertEqual(self.pet.message, "Merci Hedi ! « Lobster Telephone », c'est parti.")
        self.assertIsNone(self.pet.offer)
        self.assertFalse(self.pet.like(self.pet.serial, self.now + 21))       # un second clic ne relance rien
        self.launch.assert_called_once()

    def test_oui_a_la_voix_lance_sans_bulle_en_double(self):
        self.pause_after()
        asked = self.pet.message
        with patch.object(memory.time, "time", return_value=self.now + 25):
            track = memory.accept()
        self.assertEqual((track["titre"], track["recherche"]), ("Lobster Telephone", False))
        self.assertEqual(self.pet.message, asked)                 # la réponse parlée fera la bulle
        self.launch.assert_called_once()
        with patch.object(memory.time, "time", return_value=self.now + 26):
            self.assertIsNone(memory.accept())                    # plus rien à accepter

    def test_passe_la_minute_il_n_y_a_plus_rien_a_accepter(self):
        self.pause_after()
        self.assertIsNone(self.pet.accept(self.now + memory.OFFER_WINDOW + 1))
        self.launch.assert_not_called()
        self.mood.assert_not_called()

    def test_pas_de_demande_si_son_artiste_est_deja_passe_aujourd_hui_ou_vient_de_jouer(self):
        self.heard("Peggy Gou", "Lobster Telephone", 0.01)
        self.heard("Peggy Gou", "Han Jan", 12)
        self.pause_after()
        self.assertIsNone(self.pet.offer)
        self.setUp()
        self.pause_after("Peggy Gou", "Lobster Telephone")
        self.assertIsNone(self.pet.offer)

    def test_seulement_pendant_une_pause_de_musique_et_au_calme(self):
        for gap in (5, memory.PAUSE_MAX + 60):
            self.setUp()
            self.pause_after(gap=gap)
            self.assertIsNone(self.pet.offer, gap)
        self.setUp()
        memory._calm.return_value = False
        self.pause_after()
        self.assertIsNone(self.pet.offer)
        self.setUp()                                              # après une vidéo qui n'est pas de la musique
        self.pet.update({"playing": True, "artist": "Mediapart", "title": "Un long débat", "raw_position": 5,
                         "duration": 3000}, self.now - 60)
        self.pet.autonomous(self.now)
        self.assertIsNone(self.pet.offer)

    def test_le_son_oublie_passe_avant_et_revient_au_plus_une_fois_par_semaine(self):
        self.heard("Mahalia", "Sober", 25, times=4)
        self.heard("Justin Timberlake", "SexyBack", 40, times=3)
        self.heard("Justin Timberlake", "Mirrors", 60)
        self.heard("Mahalia", "Récent", 3, times=5)               # écouté il y a 3 jours : pas oublié
        self.pause_after()
        self.assertEqual(self.pet.message, "Ça fait 3 semaines qu'on n'a pas écouté « Sober » de Mahalia. "
                                           "Je le remets ? Clique sur moi.")
        track = self.pet.offer["track"]
        self.assertEqual((track["titre"], track["artiste"], track["vid"]), ("Sober", "Mahalia", None))
        self.assertTrue(self.pet.like(self.pet.serial, self.now + 10))
        self.mood.assert_called_once_with("retrouvailles", self.now + 10, key="mahalia|sober")
        self.assertEqual(self.pet.message, "« Sober », ça faisait longtemps.")
        self.assertNotIn("key", self.pet.data["request"])         # pas de « tu l'as remis pour moi ? » ensuite
        # Dans la semaine : plus de son oublié, il réclame son artiste. La semaine suivante : un autre morceau.
        self.pet.until = self.pet.last_offer = 0
        self.pet.autonomous(self.now + 5)
        self.assertEqual(self.pet.offer["event"], "demande")
        self.pet.until = self.pet.last_offer = 0
        self.pet.offer = None
        later = self.now + 8 * memory.DAY
        self.pet.update({"playing": True, "artist": "Little Simz", "title": "Woman", "raw_position": 5,
                         "duration": 180}, later - 60)
        self.pet.data["asked_day"] = self.pet.data["briefing_day"] = self.day(later)
        self.pet.autonomous(later)
        self.assertEqual(self.pet.offer["track"]["titre"], "SexyBack")

    def test_son_oublie_sans_video_connue_il_la_cherche(self):
        self.heard("Mahalia", "Sober", 30, times=3)
        self.heard("Mahalia", "Autre", 50)
        self.launch.return_value = "recherche"
        self.pause_after()
        self.pet.like(self.pet.serial, self.now + 10)
        self.assertEqual(self.pet.message, "Je te retrouve « Sober » sur YouTube.")
        fail = self.launch.call_args.kwargs["on_fail"]
        with patch.object(memory, "speak") as speak:
            fail()
        speak.assert_called_once_with("Je ne retrouve pas « Sober » sur YouTube.", "fatigue")

    def test_une_autre_bulle_annule_la_proposition(self):
        self.pause_after()
        self.pet.say("Autre chose.", self.now + 5)
        self.assertIsNone(self.pet.offer)
        self.assertIsNone(self.pet.likeable(self.now + 6))

    def test_le_generique_est_signale_a_la_page_pendant_quelques_secondes(self):
        with patch.object(memory.time, "time", return_value=self.now):
            memory.show("generique")
            shown = memory.state(dict)["show"]
            self.assertEqual(shown["what"], "generique")
            self.assertEqual(memory.state(dict)["show"], shown)
        with patch.object(memory.time, "time", return_value=self.now + memory.SHOW_WINDOW + 1):
            self.assertIsNone(memory.state(dict)["show"])


class Concert(unittest.TestCase):
    """Le spectacle du matin : au calme, Phospho montre la leçon de thérémine prise pendant la nuit."""
    now = 100 * memory.DAY + 40000

    def setUp(self):
        import phospho_theremine
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.th = phospho_theremine
        self.enterContext(patch.object(phospho_theremine, "FILE", folder / "theremine.json"))
        self.pet = memory.Companion(folder / "memory.json")
        self.enterContext(patch.object(memory, "_companion", self.pet))
        self.enterContext(patch("phospho_humeur.day_at", return_value="jour"))
        self.pet.data["briefing_day"] = "jour"                    # le briefing du jour est déjà passé
        self.calm = self.enterContext(patch.object(memory, "_calm", return_value=True))
        self.retour = self.enterContext(patch.object(memory, "_retour_waiting", return_value=False))
        self.enterContext(patch.object(memory, "_chantier_a_dire", return_value=None))
        self.enterContext(patch.object(memory, "_menage_a_dire", return_value=False))   # le ménage a ses tests
        self.enterContext(patch.object(memory.wrapped, "load_history", return_value=[]))

    def shown(self, at):
        with patch.object(memory.time, "time", return_value=at):
            return memory.state(dict)["show"]

    def music(self, at):
        self.pet.update({"playing": True, "artist": "Little Simz", "title": "Woman", "raw_position": 5,
                         "duration": 180}, at)

    def test_sans_lecon_il_ne_se_passe_rien(self):
        self.pet.autonomous(self.now)
        self.assertIsNone(self.shown(self.now))
        self.assertEqual(self.pet.message, "")

    def test_au_calme_et_sans_musique_il_joue_tout_seul_une_seule_fois(self):
        self.th.nuit(self.now - 600)
        self.pet.autonomous(self.now)
        self.assertEqual(self.shown(self.now)["what"], "theremine")
        self.assertEqual(self.pet.message, "")                    # pas de bulle : la page fait l'annonce
        self.pet.show = None
        self.pet.autonomous(self.now + 30)                        # déjà demandé : pas de relance tout de suite
        self.assertIsNone(self.shown(self.now + 30))
        self.th.joue(1)                                           # la page l'a joué : plus jamais pour cette leçon
        self.pet.autonomous(self.now + self.th.RELANCE + 60)
        self.assertIsNone(self.shown(self.now + self.th.RELANCE + 60))

    def test_pas_joue_par_la_page_il_redemande_plus_tard(self):
        self.th.nuit(self.now - 600)
        self.pet.autonomous(self.now)
        self.pet.show = None
        later = self.now + self.th.RELANCE + 5
        self.pet.autonomous(later)
        self.assertEqual(self.shown(later)["what"], "theremine")

    def test_il_attend_le_calme_le_briefing_et_sa_phrase_du_retour(self):
        self.th.nuit(self.now - 60)
        self.calm.return_value = False                            # en partie, caché, ou Hedi pas là
        self.pet.autonomous(self.now)
        self.assertIsNone(self.shown(self.now))
        self.calm.return_value = True
        self.retour.return_value = True                           # « va voir ma chambre » n'est pas encore dite
        self.pet.autonomous(self.now + 5)
        self.assertIsNone(self.shown(self.now + 5))
        self.pet.say("T'es là ? Va voir ma chambre.", self.now + 10)
        self.retour.return_value = False
        self.pet.autonomous(self.now + 12)                        # sa bulle est encore à l'écran
        self.assertIsNone(self.shown(self.now + 12))
        self.pet.autonomous(self.now + 20)
        self.assertEqual(self.shown(self.now + 20)["what"], "theremine")

    def test_la_phrase_du_retour_ne_le_bloque_pas_plus_de_trois_minutes(self):
        self.th.nuit(self.now - memory.CONCERT_AFTER - 1)
        self.retour.return_value = True                           # elle ne sera jamais dite (pas de cerveau)
        self.pet.autonomous(self.now)
        self.assertEqual(self.shown(self.now)["what"], "theremine")

    def test_avec_de_la_musique_il_propose_et_un_clic_lance_le_spectacle(self):
        self.th.nuit(self.now - 600)
        self.music(self.now - 5)
        self.pet.autonomous(self.now)
        self.assertEqual(self.pet.message, memory.CONCERT_OFFER)
        self.assertIsNone(self.shown(self.now))                   # rien ne joue par-dessus la musique sans son accord
        self.assertTrue(self.pet.like(self.pet.serial, self.now + 10))
        self.assertEqual(self.shown(self.now + 10)["what"], "theremine")
        self.assertIsNone(self.pet.offer)

    def test_oui_a_la_voix_annonce_le_titre_de_la_lecon(self):
        self.th.nuit(self.now - 600)
        self.music(self.now - 5)
        self.pet.autonomous(self.now)
        with patch.object(memory.time, "time", return_value=self.now + 10):
            said = memory.accept()
        self.assertEqual((said["show"], said["titre"], said["artiste"]), ("theremine", "Trouver une note", ""))
        self.assertEqual(self.shown(self.now + 10)["what"], "theremine")

    def test_la_musique_s_arrete_il_joue_sans_attendre_la_prochaine_proposition(self):
        self.th.nuit(self.now - 600)
        self.music(self.now - 5)
        self.pet.autonomous(self.now)                             # il propose, Hedi ne clique pas
        self.pet.offer = None
        later = self.now + self.th.RELANCE + memory.CONCERT_SILENCE
        self.pet.autonomous(later)
        self.assertEqual(self.shown(later)["what"], "theremine")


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


class Loops(unittest.TestCase):
    """Le même morceau en boucle : Phospho compte et réagit à certains passages."""

    artist, now = MusicBets.artist, MusicBets.now
    listen, play, play_to_the_end = MusicBets.listen, MusicBets.play, MusicBets.play_to_the_end

    def setUp(self):
        MusicBets.setUp(self)
        self.listen([("Intro", "Pont", "Finale")])
        self.leds = self.enterContext(patch.object(memory, "_leds_or"))

    def loop(self, title, times, start=0):
        said = {}
        for i in range(times):
            offset = start + i * 180
            self.play_to_the_end(title, offset)
            if i + 1 < times:
                self.play(title, offset + 180, 0)
                said[i + 2] = self.pet.message if self.pet.until > self.now + offset + 180 else ""
        return said

    def test_il_compte_et_parle_a_4_6_9_13_20(self):
        said = self.loop("Boucle", 21)
        spoken = {n for n, text in said.items() if text}
        self.assertEqual(spoken, {4, 6, 9, 13, 20})
        self.assertIn("Quatrième", said[4])
        self.assertIn("« Boucle »", said[6])
        self.assertEqual(self.pet.loop_n, 21)

    def test_un_autre_morceau_remet_le_compteur_a_un(self):
        self.loop("Boucle", 3)
        self.play("Autre", 3 * 180 + 1, 0)
        self.assertEqual(self.pet.loop_n, 1)
        self.assertEqual(self.pet.loop_key, memory.track_key(self.artist, "Autre"))

    def test_record_de_l_historique_bientot_puis_battu_avec_les_led_en_or(self):
        for i in range(7):
            self.history.append({"artist": self.artist, "title": "Vieux", "t": 1000 + i * 180,
                                 "listened": 180, "duration": 180})
        said = self.loop("Boucle", 8)
        self.assertIn("Encore deux", said[5])
        self.assertIn("7 fois", said[5])
        self.assertIn("Record battu", said[8])
        self.assertIn("« Vieux »", said[8])
        self.leds.assert_called_once_with()

    def test_la_serie_en_cours_ne_compte_pas_comme_ancien_record(self):
        def log_play(*_args):
            self.history.append({"artist": self.artist, "title": "Boucle", "t": self.now + len(self.history) * 180,
                                 "listened": 180, "duration": 180})
        said = {}
        for i in range(9):
            offset = i * 180
            self.play_to_the_end("Boucle", offset)
            log_play()
            self.play("Boucle", offset + 180, 0)
            said[i + 2] = self.pet.message if self.pet.until > self.now + offset + 180 else ""
        self.assertFalse(any("Record" in text or "Encore deux" in text for text in said.values()))
        self.leds.assert_not_called()

    def test_un_petit_record_ne_compte_pas(self):
        for i in range(3):
            self.history.append({"artist": self.artist, "title": "Vieux", "t": 1000 + i * 180,
                                 "listened": 180, "duration": 180})
        said = self.loop("Boucle", 5)
        self.assertFalse(any("ecord" in text for text in said.values()))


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
