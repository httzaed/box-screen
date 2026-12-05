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
            paths = {name: tmp / (name.lower() + ".json") for name in ("FILE", "GOUTS", "VALO", "MEMORY")}
            for name, content in files.items():
                paths[name].write_text(content, encoding="utf-8")
            patches = [mock.patch.object(ch, name, path) for name, path in paths.items()]
            patches.append(mock.patch.object(ch, "_plays", return_value=[]))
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

    def test_snapshot_piece_vide_et_fichiers_abimes(self):
        result, saved = self._run({"GOUTS": "{pas du json", "VALO": "[]"})
        self.assertEqual(result, {"disques": [], "trophee": None, "cadre": None})
        self.assertIsNone(saved)

    def test_snapshot_survit_a_une_sauvegarde_ratee(self):
        result, _ = self._run({"GOUTS": json.dumps({"month": "2026-12", "artiste_du_mois": {"artist": "Peggy Gou"}})},
                              broken_save=True)
        self.assertEqual(result["disques"][0]["artist"], "Peggy Gou")


if __name__ == "__main__":
    unittest.main()
