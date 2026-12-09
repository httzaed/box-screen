import sys
import unittest
from unittest.mock import Mock, patch

import karaoke
import karaoke_align as align


class Alignement(unittest.TestCase):
    def setUp(self):
        self.lines = [[2, "petit écran"]]
        self.cache = {k: {"artist": "A", "title": k, "synced": self.lines} for k in ("favori", "actuel")}
        lyrics = Mock(_karaoke_version=0)
        lyrics.get_state.return_value = {"artist": "A", "title": "actuel"}
        lyrics.get_duration.return_value = 120
        lyrics._cache_key.side_effect = lambda a, t: t
        lyrics._get_disk_cache.return_value = self.cache
        wrapped = Mock()
        wrapped.load_history.return_value = [{"artist": "A", "title": "favori", "duration": 120}] * 5
        self.enterContext(patch.dict(sys.modules, lyrics_source=lyrics, wrapped=wrapped))
        self.game = self.enterContext(patch.object(align, "in_game", return_value=False))
        self.idle = self.enterContext(patch.object(align, "user_idle", return_value=3600))   # PC inutilisé
        self.enterContext(patch.object(align, "_active", None))
        self.enterContext(patch.object(align, "_startup_deadline", 0))
        self.enterContext(patch.object(align, "_status", {}))
        self.result = {"source": "audio", "duration": 120,
                       "lines": {"0": [[0, 5, 2, 2.4], [6, 11, 2.4, 3.2]]}}

    def test_pc_utilise_seulement_le_morceau_en_cours(self):
        self.idle.return_value = 20
        job = align.job()
        self.assertTrue(job is None or job["title"] == "actuel")
        if job is None:
            self.assertEqual(align.status()["etat"], "rattrapage en pause (PC utilisé)")

    def test_priorite_cache_et_lecture(self):
        job = align.job()
        self.assertEqual(job["title"], "actuel")
        self.assertTrue(align.finish(dict(self.result, id=job["id"])))
        data = self.cache["actuel"]["karaoke_aligned"]
        line = karaoke.for_line(self.lines, 0, {"rate": 0.1}, data)
        self.assertTrue(line["aligned"] and line["exact"])
        self.assertEqual(line["words"], self.result["lines"]["0"])
        self.assertEqual(align.job()["title"], "favori")

    def test_version_refusee_et_delai(self):
        job = align.job()
        align.finish(dict(self.result, id=job["id"], duration=123))
        self.assertIn("align_failure", self.cache["actuel"])
        self.assertEqual(align.job()["title"], "favori")
        align.finish({"id": align._active["id"], "error": "Source absente"})
        self.assertIsNone(align.job())
        self.cache["actuel"]["align_failure"]["at"] -= align.WEEK
        self.assertEqual(align.job()["title"], "actuel")

    def test_entree_en_partie(self):
        job = align.job()
        self.game.return_value = True
        self.assertFalse(align.heartbeat(job["id"]))
        self.assertFalse(align.finish(dict(self.result, id=job["id"])))
        self.assertIsNone(align.job())
        self.game.return_value = False
        self.assertEqual(align.job()["title"], "actuel")

    def test_morceau_demarre_pendant_le_calcul_historique(self):
        ls = sys.modules["lyrics_source"]
        ls.get_state.return_value = None
        ancien = align.job()
        self.assertEqual(ancien["title"], "favori")
        ls.get_state.return_value = {"artist": "A", "title": "actuel"}
        self.assertEqual(align.status()["lecture"], "actuel")
        self.assertFalse(align.heartbeat(ancien["id"]))
        self.assertFalse(align.finish(dict(self.result, id=ancien["id"])))
        self.assertNotIn("align_failure", self.cache["favori"])
        self.assertEqual(align.job()["title"], "actuel")

    def test_demarrage_avant_detection_du_lecteur(self):
        ls = sys.modules["lyrics_source"]
        align._startup_deadline = None
        ls.get_state.return_value = None
        self.assertIsNone(align.job())
        ls.get_state.return_value = {"artist": "A", "title": "actuel"}
        self.assertEqual(align.job()["title"], "actuel")

    def test_morceau_sans_paroles_ne_coupe_pas_le_calcul(self):
        ls = sys.modules["lyrics_source"]
        ancien = align.job()
        ls.get_state.return_value = {"artist": "A", "title": "inconnu"}
        self.assertTrue(align.heartbeat(ancien["id"]))

    def test_finir_le_morceau_apres_le_changement_de_piste(self):
        ls = sys.modules["lyrics_source"]
        ls.youtube_now.return_value = {"artist": "A", "title": "actuel", "video_id": "4DMsvCygTaE"}
        premier = align.job()
        self.assertEqual(premier["video_id"], "4DMsvCygTaE")
        ls.get_state.return_value = {"artist": "A", "title": "favori"}
        self.assertTrue(align.heartbeat(premier["id"]))
        self.assertTrue(align.finish(dict(self.result, id=premier["id"])))
        self.assertIn("karaoke_aligned", self.cache["actuel"])
        self.assertEqual(align.job()["title"], "favori")

    def test_decalage_lrc_et_cache_obsolete(self):
        job = align.job()
        self.result["lines"]["0"][0][2:] = [0.1, 0.6]
        with self.assertRaises(ValueError):
            align.validate(job, self.result)
        self.cache["actuel"]["synced"] = [[2, "Autres paroles"]]
        self.assertFalse(align.finish(dict(self.result, id=job["id"])))

    def test_mot_sans_duree_repli_local(self):
        job = align.job()
        job["lines"] = [[2, "A mot"], [4, "un deux trois"]]
        self.result["lines"] = {"0": [[0, 1, 2, 2], [2, 5, 2, 3]],
                                "1": [[0, 2, 4, 4.3], [3, 7, 4.3, 4.6], [8, 13, 4.6, 5]]}
        data = align.validate(job, self.result)
        self.assertEqual(data["score"], 0.8)
        self.assertFalse(karaoke.for_line(job["lines"], 0, aligned=data)["exact"])
        self.assertTrue(karaoke.for_line(job["lines"], 1, aligned=data)["exact"])
        # mot à l'envers : seule la ligne est écartée, le morceau reste aligné
        self.result["lines"]["0"][0][3] = 1.0
        data = align.validate(job, self.result)
        self.assertEqual(set(data["lines"]), {"1"})

    def test_retry_ancien_rejet_une_fois(self):
        entry = self.cache["actuel"]
        failure = {"sig": align.signature(self.lines), "at": align.time.time(),
                   "raison": "Ligne 1, mot 'A' : temps 22.76 à 22.76 s, fin précédente 0 s", "validation": 3}
        entry["align_failure"] = failure
        self.assertTrue(align.eligible(entry))              # règles plus anciennes : nouvel essai
        failure["validation"] = align.VALIDATION
        self.assertIsNone(align.eligible(entry))
        failure["raison"] = "ERROR: unable to download video data: HTTP Error 403: Forbidden"
        self.assertIsNone(align.eligible(entry))
        failure["at"] -= align.DAY                           # erreur réseau : retentée le lendemain
        self.assertTrue(align.eligible(entry))
        failure["raison"] = "Aucune version de la bonne durée"
        self.assertIsNone(align.eligible(entry))

    def test_video_ecoutee_reprise_de_l_historique(self):
        hist = sys.modules["wrapped"].load_history
        hist.return_value = [{"artist": "A", "title": "favori", "duration": 120, "vid": "tJkPh2vluFQ"}] * 5
        sys.modules["lyrics_source"].get_state.return_value = None
        self.assertEqual(align.job()["video_id"], "tJkPh2vluFQ")

    def _lines(self, n=10, gap=4.0):
        return [[2 + k * gap, "un deux"] for k in range(n)]

    def _words(self, lines, shift=0.0, speed=1.0):
        return {str(k): [[0, 2, (t - 0) * speed + shift, (t + 0.4) * speed + shift],
                         [3, 7, (t + 0.4) * speed + shift, (t + 0.9) * speed + shift]]
                for k, (t, _) in enumerate(lines)}

    def test_decalage_constant_recale(self):
        job = align.job()
        job["lines"] = self._lines()
        job["duration"] = self.result["duration"] = 120
        self.result["lines"] = self._words(job["lines"], shift=3.64)   # intro plus longue dans l'audio
        data = align.validate(job, self.result)
        self.assertEqual(len(data["lines"]), 10)
        self.assertAlmostEqual(data["lines"]["0"][0][2], 2.0, places=2)
        self.assertAlmostEqual(data["recalage"]["b"], -3.64, places=2)

    def test_vitesse_differente_recalee(self):
        job = align.job()
        job["lines"] = self._lines(n=20, gap=5)
        self.result["lines"] = self._words(job["lines"], shift=0.5, speed=1.03)
        data = align.validate(job, self.result)
        self.assertGreaterEqual(len(data["lines"]), 18)
        self.assertAlmostEqual(data["lines"]["19"][0][2], job["lines"][19][0], delta=0.3)

    def test_decalage_deja_regle_du_morceau(self):
        """Version plus longue que le LRC, déjà calée par le calibreur (décalage 52 s, vitesse 0,984)."""
        job = align.job()
        job["lines"] = self._lines(n=12, gap=20)
        job["offset"], job["speed"] = 52.25, 0.984
        job["duration"] = self.result["duration"] = 400
        self.result["lines"] = self._words(job["lines"], shift=52.25, speed=0.984)
        data = align.validate(job, self.result)
        self.assertEqual(len(data["lines"]), 12)
        self.assertAlmostEqual(data["lines"]["11"][0][2], job["lines"][11][0], delta=0.05)

    def test_alignement_reussi_recale_le_morceau_tout_de_suite(self):
        import lyrics_source
        job = align.job()
        self.result["id"] = job["id"]
        self.assertTrue(align.finish(self.result))
        lyrics_source._apply_aligned_now.assert_called_once_with("A", "actuel")

    def test_alignement_rejete_ne_recale_rien(self):
        import lyrics_source
        job = align.job()
        self.assertTrue(align.finish({"id": job["id"], "error": "pas de voix"}))
        lyrics_source._apply_aligned_now.assert_not_called()

    def test_job_transmet_le_reglage(self):
        self.cache["actuel"].update(offset=3.5, offset_source="manual", speed=1.02)
        job = align.job()
        self.assertEqual((job["offset"], job["speed"], job["calibrated"]), (3.5, 1.02, True))

    def test_mots_entasses_en_fin_de_fenetre(self):
        """« Failed to align the last N words » : la ligne garde l'estimation, le reste du morceau est gardé."""
        job = align.job()
        job["lines"] = self._lines(n=6)
        self.result["lines"] = self._words(job["lines"])
        t = job["lines"][2][0]
        self.result["lines"]["2"] = [[0, 2, t, t + 0.4], [3, 7, t + 3.98, t + 3.99]]
        data = align.validate(job, self.result)
        self.assertNotIn("2", data["lines"])
        self.assertEqual(len(data["lines"]), 5)

    def test_chevauchement_et_fin_corriges(self):
        job = align.job()
        job["lines"] = [[118.9, "un deux"]]
        self.result["lines"] = {"0": [[0, 2, 118.9, 119.3], [3, 7, 119.22, 119.8]]}
        self.result["duration"] = 119.6
        data = align.validate(job, self.result)
        self.assertEqual(data["lines"]["0"][1][2:], [119.3, 119.6])

    def test_decalage_isole_ou_generalise(self):
        job = align.job()
        job["lines"] = [[i * 4, "mot"] for i in range(5)]
        words = {str(i): [[0, 3, t, t + 0.4]] for i, (t, _) in enumerate(job["lines"])}
        self.result["lines"] = words
        words["1"] = [[0, 3, 5.5, 6]]
        aligned = align.validate(job, self.result)
        self.assertEqual(set(aligned["lines"]), {"0", "2", "3", "4"})
        self.assertFalse(karaoke.for_line(job["lines"], 1, aligned=aligned)["exact"])
        words["2"] = [[0, 3, 10, 10.4]]
        self.assertEqual(set(align.validate(job, self.result)["lines"]), {"0", "3", "4"})   # 2/5 : toléré
        words["3"] = [[0, 3, 20, 20.4]]
        with self.assertRaisesRegex(ValueError, r"3/5 lignes.*ligne 4 : \+8\.00"):
            align.validate(job, self.result)


    def test_morceau_cale_avant_morceau_neuf(self):
        self.cache["favori"].update(offset=1.2, offset_source="auto")
        self.assertEqual(align.job()["title"], "favori")     # « actuel » n'a pas encore de décalage


    def test_video_longue_jamais_alignee(self):
        sys.modules["lyrics_source"].get_duration.return_value = 3600      # vidéo d'une heure en cours
        sys.modules["wrapped"].load_history.return_value = [{"artist": "A", "title": "favori", "duration": 601}]
        self.assertIsNone(align.job())
        self.assertEqual(align.status()["en_file"], 0)

    def test_appel_lent_dit_ou_passe_le_temps(self):
        now = [100.0]
        def slow_game():
            now[0] += 4.2                                     # Valorant tient son verrou 4,2 s
            return False
        self.game.side_effect = slow_game
        with patch.object(align.time, "monotonic", side_effect=lambda: now[0]), \
             patch("builtins.print") as out:
            align.job()
        line = out.call_args_list[-1].args[0]
        self.assertIn("/align/job lent : 4.2 s", line)
        self.assertIn("état Valorant 4.2 s", line)
        self.assertNotIn("état des paroles", line)

    def test_appel_rapide_ne_dit_rien(self):
        with patch("builtins.print") as out:
            align.job()
        self.assertFalse([c for c in out.call_args_list if "lent" in str(c)])
