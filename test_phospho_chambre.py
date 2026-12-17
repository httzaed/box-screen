import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import phospho_chambre as ch


class DisquesTest(unittest.TestCase):
    def test_un_disque_par_mois_qui_s_accumulent(self):
        data = {}
        self.assertTrue(ch.record_disc(data, {"month": "2026-11", "artiste_du_mois": {"artist": "Little Simz", "ecoutes": 9}}))
        self.assertTrue(ch.record_disc(data, {"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou", "ecoutes": 15}}))
        rows = ch.view(data, None, None)["disques"]
        self.assertEqual([r["month"] for r in rows], ["2026-11", "2026-12"])
        self.assertEqual(rows[1], {"month": "2026-12", "artist": "Peggy Gou", "ecoutes": 15, "thumbnail": None})

    def test_le_disque_du_mois_suit_les_gouts_sans_doublon(self):
        data = {}
        gouts = {"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou", "ecoutes": 15}}
        self.assertTrue(ch.record_disc(data, gouts))
        self.assertFalse(ch.record_disc(data, gouts))
        gouts["artiste_du_mois"]["ecoutes"] = 18
        self.assertTrue(ch.record_disc(data, gouts))
        self.assertEqual(len(data["disques"]), 1)
        self.assertEqual(data["disques"]["2026-12"]["ecoutes"], 18)

    def test_pas_de_disque_sans_artiste_ou_sans_mois(self):
        for gouts in ({}, {"month": "2026-12"}, {"month": "2026-12", "artiste_du_mois": None},
                      {"month": "2026-12", "artiste_du_mois": {"artist": "  "}},
                      {"month": None, "artiste_du_mois": {"artist": "X"}}):
            data = {}
            self.assertFalse(ch.record_disc(data, gouts))
            self.assertEqual(ch.view(data, None, None)["disques"], [])


class PochetteTest(unittest.TestCase):
    def _t(self, month):
        return time.mktime(time.strptime(month + "-15 12:00", "%Y-%m-%d %H:%M"))

    def test_la_video_la_plus_ecoutee_du_mois(self):
        dec, nov = self._t("2026-12"), self._t("2026-11")
        plays = [{"ak": "peggygou", "vid": "AAAAAAAAAAA", "t": dec}, {"ak": "peggygou", "vid": "BBBBBBBBBBB", "t": dec},
                 {"ak": "peggygou", "vid": "BBBBBBBBBBB", "t": dec}, {"ak": "peggygou", "vid": "CCCCCCCCCCC", "t": nov},
                 {"ak": "peggygou", "vid": "CCCCCCCCCCC", "t": nov}, {"ak": "peggygou", "vid": "CCCCCCCCCCC", "t": nov},
                 {"ak": "autre", "vid": "DDDDDDDDDDD", "t": dec}, {"ak": "peggygou", "vid": "mauvais id", "t": dec},
                 {"ak": "peggygou", "vid": None, "t": dec}]
        self.assertEqual(ch.cover_vid(plays, "peggygou", "2026-12"), "BBBBBBBBBBB")
        self.assertIsNone(ch.cover_vid(plays, "inconnu", "2026-12"))

    def test_la_pochette_est_cherchee_une_fois_et_gardee(self):
        data, calls = {}, []
        gouts = {"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou", "ak": "peggygou", "ecoutes": 15}}
        ch.record_disc(data, gouts)
        load = lambda: calls.append(1) or [{"ak": "peggygou", "vid": "AAAAAAAAAAA", "t": self._t("2026-12")}]
        self.assertTrue(ch.find_covers(data, load))
        self.assertFalse(ch.find_covers(data, load))
        self.assertEqual(len(calls), 1)
        gouts["artiste_du_mois"]["ecoutes"] = 16
        ch.record_disc(data, gouts)
        self.assertEqual(data["disques"]["2026-12"]["vid"], "AAAAAAAAAAA")
        self.assertEqual(ch.view(data, None, None)["disques"][0]["thumbnail"], "https://i.ytimg.com/vi/AAAAAAAAAAA/hqdefault.jpg")

    def test_pas_de_pochette_trouvee_ou_historique_illisible(self):
        data = {}
        ch.record_disc(data, {"month": "2026-12", "artiste_du_mois": {"artist": "X", "ak": "x"}})
        def broken():
            raise OSError("illisible")
        self.assertFalse(ch.find_covers(data, broken))
        self.assertTrue(ch.find_covers(data, lambda: []))
        self.assertTrue(data["disques"]["2026-12"]["no_vid"])
        self.assertFalse(ch.find_covers(data, lambda: [{"ak": "x", "vid": "AAAAAAAAAAA", "t": 0}]))


class TropheeEtCadreTest(unittest.TestCase):
    def test_clutchs(self):
        self.assertEqual(ch.clutches({"stats": {"all": {"duels": {"clutches": 7}}}}), 7)
        for cache in ({}, {"stats": None}, {"stats": {"all": {"duels": {"clutches": "7"}}}},
                      {"stats": {"all": {"duels": {"clutches": True}}}}):
            self.assertIsNone(ch.clutches(cache))

    def test_pas_de_trophee_a_zero(self):
        self.assertIsNone(ch.view({}, 0, None)["trophee"])
        self.assertIsNone(ch.view({}, None, None)["trophee"])
        self.assertEqual(ch.view({}, 3, None)["trophee"], {"count": 3})

    def test_cadre_prend_le_dernier_echange_garde(self):
        memory = {"liked_exchanges": [{"question": "a", "answer": "Premier.", "at": 10.0},
                                      {"question": "b", "answer": "  Le  dernier. ", "at": 20.0}]}
        self.assertEqual(ch.last_liked(memory), {"text": "Le dernier.", "at": 20.0})
        self.assertIsNone(ch.last_liked({}))
        self.assertIsNone(ch.last_liked({"liked_exchanges": [{"answer": ""}, "x"]}))

    def test_cadre_coupe_les_phrases_trop_longues(self):
        text = ch.last_liked({"liked_exchanges": [{"answer": "mot " * 100, "at": 1}]})["text"]
        self.assertEqual(len(text), ch.CADRE_MAX)
        self.assertTrue(text.endswith("…"))


class SnapshotTest(unittest.TestCase):
    def _run(self, files, broken_save=False):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            paths = {name: tmp / (name.lower() + ".json") for name in ("FILE", "GOUTS", "VALO", "MEMORY", "VALO_HIST")}
            for name, content in files.items():
                paths[name].write_text(content, encoding="utf-8")
            patches = [mock.patch.object(ch, name, path) for name, path in paths.items()]
            patches.append(mock.patch.object(ch, "_plays", return_value=[]))
            patches.append(mock.patch("coach_fiches.bete_noire", return_value=None))
            patches.append(mock.patch.object(ch, "vie", return_value=None))        # la vie secrète a ses propres tests
            patches.append(mock.patch("blindtest.FILE", tmp / "blindtest.json"))     # jamais les vrais fichiers de Hedi
            patches.append(mock.patch("phospho_classement.FILE", tmp / "classement.json"))
            patches.append(mock.patch("menage.FILE", tmp / "menage.json"))
            if broken_save:
                patches.append(mock.patch.object(ch, "_save", side_effect=OSError("plein")))
            for p in patches:
                p.start()
            try:
                result = ch.snapshot()
                saved = json.loads(paths["FILE"].read_text(encoding="utf-8")) if paths["FILE"].exists() else None
            finally:
                for p in patches:
                    p.stop()
            return result, saved

    def test_snapshot_lit_les_trois_fichiers_et_garde_le_disque(self):
        result, saved = self._run({
            "GOUTS": json.dumps({"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou", "ecoutes": 15}}),
            "VALO": json.dumps({"stats": {"all": {"duels": {"clutches": 4}}}}),
            "MEMORY": json.dumps({"liked_exchanges": [{"answer": "Je garde ça.", "at": 5}]}),
        })
        self.assertEqual(result["disques"], [{"month": "2026-12", "artist": "Peggy Gou", "ecoutes": 15, "thumbnail": None}])
        self.assertEqual(result["trophee"], {"count": 4})
        self.assertEqual(result["cadre"], {"text": "Je garde ça.", "at": 5})
        self.assertEqual(saved["disques"]["2026-12"]["artist"], "Peggy Gou")

    def test_snapshot_lit_la_figurine_dans_l_historique_valorant(self):
        result, _ = self._run({"VALO_HIST": json.dumps({"rows": {"m1": {"agent": "Omen", "at": time.time() - 60}}})})
        self.assertEqual(result["figurine"], {"agent": "Omen", "slug": "omen", "parties": 1})

    def test_snapshot_piece_vide_et_fichiers_abimes(self):
        result, saved = self._run({"GOUTS": "{pas du json", "VALO": "[]"})
        self.assertEqual(result, {"disques": [], "trophee": None, "cadre": None,
                                  "aquarium": [], "capsule": None, "avis": None, "vie": None,
                                  "blindtest": None, "disques_or": [], "bazar": {"niveau": 0}, "figurine": None, "dossiers": []})
        self.assertIsNone(saved)

    def test_snapshot_carnet_du_blind_test_et_disques_d_or(self):
        import blindtest
        import phospho_classement
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(blindtest, "FILE", Path(tmp) / "b.json"), \
                mock.patch.object(phospho_classement, "FILE", Path(tmp) / "c.json"):
            blindtest.ecrire({"parties": [{"date": 1, "score": 20, "max": 40, "manches": 10, "trouves": 6, "rates": []}],
                              "rates": {}, "record": 20})
            phospho_classement.ecrire({"semaines": {}, "or": [{"semaine": "2026-12-07", "artist": "Rosalía",
                                                               "title": "Malamente", "vid": "tJkPh2vluFQ"}]})
            self.assertEqual(ch._carnet()["record"], 20)
            self.assertEqual(ch._disques_or()[0]["thumbnail"], "https://i.ytimg.com/vi/tJkPh2vluFQ/hqdefault.jpg")

    def test_snapshot_survit_a_une_sauvegarde_ratee(self):
        result, _ = self._run({"GOUTS": json.dumps({"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou"}})},
                              broken_save=True)
        self.assertEqual(result["disques"][0]["artist"], "Peggy Gou")



NOW = time.mktime((2026, 12, 5, 18, 0, 0, 0, 0, -1))
DAY = 86400


def play(ak, title, days_ago, hours=0, vid=None):
    return {"ak": ak, "a": ak.upper(), "tk": ak + "|" + title, "ti": title, "t": NOW - days_ago * DAY + hours * 3600,
            "vid": vid}


class ExtrasTest(unittest.TestCase):
    def test_aquarium_les_artistes_du_mois_du_plus_ecoute_au_moins_ecoute(self):
        plays = [play("theodora", "go", 1), play("theodora", "fng", 2), play("peggy", "woman", 0),
                 play("ancien", "titre", 20)]                         # novembre : pas dans l'aquarium de décembre
        self.assertEqual(ch.aquarium(plays, NOW), [{"artist": "THEODORA", "ecoutes": 2}, {"artist": "PEGGY", "ecoutes": 1}])
        many = [play(f"a{i}", "t", 0) for i in range(20)]
        self.assertEqual(len(ch.aquarium(many, NOW)), ch.AQUARIUM_MAX)
        self.assertEqual(ch.aquarium([], NOW), [])

    def test_capsule_il_y_a_un_mois_a_cette_heure(self):
        plays = [play("peggy", "woman", 30, hours=-5), play("theodora", "go", 30, hours=1, vid="AAAAAAAAAAA"),
                 play("doja", "mooo", 3)]
        self.assertEqual(ch.capsule(plays, NOW), {"artist": "THEODORA", "title": "go", "vid": "AAAAAAAAAAA",
                                                  "at": NOW - 30 * DAY + 3600, "exact": True})

    def test_capsule_reprend_la_video_d_une_autre_ecoute_du_meme_morceau(self):
        plays = [play("peggy", "woman", 30, hours=-5), play("peggy", "woman", 2, vid="BBBBBBBBBBB")]
        cap = ch.capsule(plays, NOW)
        self.assertEqual((cap["vid"], cap["exact"]), ("BBBBBBBBBBB", False))
        self.assertIsNone(ch.capsule([play("peggy", "woman", 30, vid="pas une vidéo")], NOW)["vid"])

    def test_capsule_vide_sans_ecoute_ce_jour_la(self):
        self.assertIsNone(ch.capsule([play("doja", "mooo", 3), play("doja", "mooo", 45)], NOW))

    def test_une_panne_ne_casse_pas_la_chambre(self):
        with mock.patch.object(ch, "_plays", side_effect=OSError("illisible")), \
                mock.patch("coach_fiches.bete_noire", side_effect=RuntimeError("boum")), mock.patch("builtins.print"):
            self.assertEqual(ch.extras(NOW), {"aquarium": [], "capsule": None, "avis": None})

    def test_avis_de_recherche_vient_des_fiches(self):
        with mock.patch.object(ch, "_plays", return_value=[]), \
                mock.patch("coach_fiches.bete_noire", return_value={"agent": "Chamber", "kills": 56, "matchs": 14}):
            self.assertEqual(ch.extras(NOW)["avis"], {"agent": "Chamber", "kills": 56, "matchs": 14})



class VieSecreteTest(unittest.TestCase):
    def test_la_chambre_recoit_les_traces_de_sa_vie(self):
        import phospho_vie
        with mock.patch.object(phospho_vie, "view", return_value={"nouveau": True, "nuit": {"mot": "Coucou"}}):
            self.assertEqual(ch.vie(), {"nouveau": True, "nuit": {"mot": "Coucou"}})

    def test_une_panne_ne_vide_pas_la_chambre(self):
        import phospho_vie
        with mock.patch.object(phospho_vie, "view", side_effect=OSError("disque")), mock.patch("builtins.print"):
            self.assertIsNone(ch.vie())


class FigurineTest(unittest.TestCase):
    """La figurine de la chambre : l'agent le plus joué du mois, en hologramme ASCII."""

    def at(self, jour, heure=20):
        from datetime import datetime
        return datetime(2026, 12, jour, heure).timestamp()

    def test_l_agent_le_plus_joue_depuis_le_premier_du_mois(self):
        now = self.at(11)
        rows = {"a": {"agent": "Hush", "at": self.at(2)}, "b": {"agent": "Hush", "at": self.at(5)},
                "c": {"agent": "Omen", "at": self.at(10)},
                "d": {"agent": "Omen", "at": self.at(28) - 40 * 86400},       # novembre : ne compte pas
                "e": {"agent": "Omen", "at": self.at(29) - 40 * 86400}}
        self.assertEqual(ch.figurine(rows, now), {"agent": "Hush", "slug": "hush", "parties": 2})

    def test_heure_iso_de_henrikdev_et_millisecondes(self):
        from datetime import datetime, timezone
        now = self.at(11)
        iso = datetime.fromtimestamp(self.at(3), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        rows = [{"agent": "KAY/O", "at": iso}, {"agent": "KAY/O", "at": self.at(4) * 1000}, {"agent": "Sova", "at": self.at(4)}]
        self.assertEqual(ch.figurine(rows, now), {"agent": "KAY/O", "slug": "kay-o", "parties": 2})

    def test_a_egalite_le_plus_recent(self):
        now = self.at(11)
        rows = [{"agent": "Hush", "at": self.at(2)}, {"agent": "Reyna", "at": self.at(9)}]
        self.assertEqual(ch.figurine(rows, now)["agent"], "Reyna")

    def test_rien_ce_mois_ci_ou_lignes_abimees(self):
        now = self.at(11)
        self.assertIsNone(ch.figurine({}, now))
        self.assertIsNone(ch.figurine(None, now))
        self.assertIsNone(ch.figurine([{"agent": "", "at": self.at(3)}, {"agent": "Hush"}, {"agent": "Hush", "at": "pas une date"},
                                       {"agent": "Hush", "at": True}, "ligne", {"agent": "Hush", "at": self.at(12)}], now))

    def test_une_panne_ne_vide_pas_la_chambre(self):
        with mock.patch.object(ch, "_load", side_effect=OSError("disque")), mock.patch("builtins.print"):
            self.assertIsNone(ch._figurine())


if __name__ == "__main__":
    unittest.main()
