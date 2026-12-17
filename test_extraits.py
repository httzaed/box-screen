"""Extraits de 15 s (extraits.py). Lancer : python3 -m unittest test_extraits"""
from datetime import datetime, timedelta
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import extraits

NOW = datetime(2026, 12, 13, 20, 0)                    # un dimanche soir
LUNDI = datetime(2026, 12, 7)


def ecoute(artiste, titre, quand, vid="aaaaaaaaaaa", duree=200):
    return {"tk": f"{artiste}|{titre}", "a": artiste, "ti": titre, "t": quand.timestamp(),
            "vid": vid, "duration": duree}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(extraits, "DIR", tmp / "extraits"))
        self.enterContext(patch.object(extraits, "INDEX", tmp / "extraits" / "index.json"))
        self.enterContext(patch.object(extraits, "_active", None))
        self.enterContext(patch.object(extraits, "_liste", {"at": None, "morceaux": []}))
        self.enterContext(patch.object(extraits, "_status", {"etat": "en attente"}))
        self.rows = []
        wrapped = Mock()
        wrapped._prepare.side_effect = lambda plays: self.rows
        wrapped._period_bounds.return_value = (LUNDI, LUNDI + timedelta(days=7), "semaine")
        self.enterContext(patch.dict(sys.modules, wrapped=wrapped))


class Choix(Base):
    def test_semaine_puis_plus_ecoutes_puis_oublies(self):
        self.rows = ([ecoute("vieux", "tube", NOW - timedelta(days=200))] * 9          # oublié, très écouté avant
                     + [ecoute("star", "hit", NOW - timedelta(days=20))] * 8           # beaucoup, pas cette semaine
                     + [ecoute("neuf", "son", NOW - timedelta(days=1))] * 2)          # cette semaine
        voulus = extraits.morceaux_voulus(NOW)
        self.assertEqual([m["cle"] for m in voulus], ["neuf|son", "vieux|tube", "star|hit"])
        self.assertEqual([m["pour"] for m in voulus], ["semaine", "tout", "tout"])

    def test_oubli_seul_apres_le_top(self):
        self.enterContext(patch.object(extraits, "TOP_TOUT", 1))
        self.rows = ([ecoute("star", "hit", NOW - timedelta(days=2))] * 20
                     + [ecoute("vieux", "tube", NOW - timedelta(days=200))] * 6
                     + [ecoute("peu", "rien", NOW - timedelta(days=200))] * 2)        # trop peu écouté
        voulus = extraits.morceaux_voulus(NOW)
        self.assertEqual([(m["cle"], m["pour"]) for m in voulus], [("star|hit", "semaine"), ("vieux|tube", "oubli")])

    def test_tous_ajoute_le_reste_a_la_fin(self):
        self.enterContext(patch.object(extraits, "TOP_TOUT", 1))
        self.rows = ([ecoute("star", "hit", NOW - timedelta(days=2))] * 20
                     + [ecoute("une", "fois", NOW - timedelta(days=30))]
                     + [ecoute("trois", "fois", NOW - timedelta(days=30))] * 3
                     + [ecoute("sans", "duree", NOW - timedelta(days=30), duree=None)] * 4)
        self.assertEqual([(m["cle"], m["pour"]) for m in extraits.morceaux_voulus(NOW, tous=True)],
                         [("star|hit", "semaine"), ("trois|fois", "reste"), ("une|fois", "reste")])
        self.assertEqual([m["cle"] for m in extraits.morceaux_voulus(NOW)], ["star|hit"])   # le blind test ne change pas

    def test_sans_duree_ou_trop_long_pas_d_extrait(self):
        self.rows = [ecoute("a", "sans", NOW, duree=None), ecoute("b", "mix", NOW, duree=3600),
                     ecoute("c", "ok", NOW)]
        self.assertEqual([m["cle"] for m in extraits.morceaux_voulus(NOW)], ["c|ok"])

    def test_derniere_video_ecoutee_et_nom_le_plus_courant(self):
        self.rows = [ecoute("A", "x", NOW - timedelta(days=3), vid="11111111111"),
                     ecoute("A", "x", NOW - timedelta(days=2), vid="pas-un-id"),
                     ecoute("A", "x", NOW - timedelta(days=1), vid="22222222222")]
        m = extraits.morceaux_voulus(NOW)[0]
        self.assertEqual(m["vid"], "22222222222")
        self.assertEqual((m["artist"], m["title"]), ("A", "x"))

    def test_deja_fait_et_echec_recent_sautes(self):
        voulus = [{"cle": k} for k in ("fait", "rate", "vieil_echec", "neuf")]
        index = {"morceaux": {"fait": {"n": "123456"}},
                 "echecs": {"rate": {"at": 1000.0}, "vieil_echec": {"at": 1000.0 - 8 * 86400}}}
        self.assertEqual([m["cle"] for m in extraits.a_faire(voulus, index, now=1000.0 + 86400)],
                         ["vieil_echec", "neuf"])


class Index(Base):
    def test_ecrit_puis_relu(self):
        self.assertEqual(extraits.lire_index(), {"morceaux": {}, "echecs": {}})
        extraits.ecrire_index({"morceaux": {"a|b": {"n": "123456"}}, "echecs": {}})
        self.assertEqual(extraits.lire_index()["morceaux"]["a|b"]["n"], "123456")
        self.assertFalse(list(extraits.DIR.glob("*.tmp")))

    def test_index_abime_repart_de_zero(self):
        extraits.DIR.mkdir()
        extraits.INDEX.write_text("{coupé", encoding="utf-8")
        self.assertEqual(extraits.lire_index(), {"morceaux": {}, "echecs": {}})

    def test_numero_a_six_chiffres_jamais_reutilise(self):
        index = {"morceaux": {"x": {"n": "100005"}}, "echecs": {}}
        tirages = iter([5, 5, 7])
        self.assertEqual(extraits.nouveau_numero(index, rng=lambda _: next(tirages)), "100007")

    def test_chemin_refuse_tout_sauf_un_numero(self):
        extraits.DIR.mkdir()
        (extraits.DIR / "123456.ogg").write_bytes(b"OggS")
        self.assertEqual(extraits.chemin("123456").name, "123456.ogg")
        for mauvais in ("../index", "12345", "abcdef", "index.json", "1234567", None):
            self.assertIsNone(extraits.chemin(mauvais))


class Travail(Base):
    def setUp(self):
        super().setUp()
        self.rows = [ecoute("Rosalía", "Malamente", NOW, vid="tJkPh2vluFQ", duree=150)]
        self.game = self.enterContext(patch.object(extraits, "_en_partie", return_value=False))
        self.enterContext(patch.object(extraits, "_voulus", lambda: extraits.morceaux_voulus(NOW)))

    def ogg(self, path, taille=5000):
        Path(path).write_bytes(b"OggS" + b"\x01" * taille)

    def test_travail_sans_titre_dans_le_nom(self):
        job = extraits.job()
        self.assertEqual(job["kind"], "extrait")
        self.assertEqual(job["video_id"], "tJkPh2vluFQ")
        self.assertEqual(job["duration"], 150)
        nom = Path(job["sortie"]).name
        self.assertRegex(nom, r"^[0-9]{6}\.ogg$")
        self.assertNotIn("malamente", nom.lower())
        self.assertEqual(Path(job["sortie"]).parent, extraits.DIR)

    def test_bail_un_seul_travail_a_la_fois(self):
        self.assertTrue(extraits.job())
        self.assertIsNone(extraits.job())
        extraits._active["until"] = time.monotonic() - 1        # l'atelier ne répond plus
        self.assertTrue(extraits.job())

    def test_pas_en_partie(self):
        self.game.return_value = True
        self.assertIsNone(extraits.job())
        self.game.return_value = False
        self.assertTrue(extraits.job())

    def test_partie_qui_commence_arrete_le_travail(self):
        job = extraits.job()
        self.assertTrue(extraits.heartbeat(job["id"]))
        self.game.return_value = True
        self.assertFalse(extraits.heartbeat(job["id"]))
        self.assertFalse(extraits.heartbeat("autre"))

    def test_resultat_range_dans_l_index(self):
        job = extraits.job()
        self.ogg(job["sortie"])
        self.assertTrue(extraits.finish({"id": job["id"], "debut": 1.234, "duree": 15}))
        m = extraits.lire_index()["morceaux"]["Rosalía|Malamente"]
        self.assertEqual((m["fichier"], m["debut"], m["duree"]), (Path(job["sortie"]).name, 1.23, 15))
        self.assertEqual(extraits.numero("Rosalía|Malamente"), m["n"])
        self.assertIsNone(extraits.job())                         # plus rien à faire
        self.assertEqual(extraits.status()["prets"], 1)
        self.assertNotIn("Malamente", json.dumps(extraits.status()))

    def test_fichier_abime_compte_comme_echec(self):
        for contenu in (None, b"pas un ogg" * 500, b"OggS"):
            with self.subTest(contenu=contenu):
                job = extraits.job()
                if contenu:
                    Path(job["sortie"]).write_bytes(contenu)
                self.assertTrue(extraits.finish({"id": job["id"], "debut": 0}))
                index = extraits.lire_index()
                self.assertNotIn("Rosalía|Malamente", index["morceaux"])
                self.assertIn("Rosalía|Malamente", index["echecs"])
                self.assertFalse(Path(job["sortie"]).exists())
                index["echecs"].clear()
                extraits.ecrire_index(index)

    def test_echec_pas_retente_avant_7_jours(self):
        job = extraits.job()
        extraits.finish({"id": job["id"], "error": "Téléchargement audio : HTTP Error 403"})
        self.assertIsNone(extraits.job())
        index = extraits.lire_index()
        self.assertIn("403", index["echecs"]["Rosalía|Malamente"]["raison"])
        index["echecs"]["Rosalía|Malamente"]["at"] -= 8 * 86400
        extraits.ecrire_index(index)
        self.assertTrue(extraits.job())

    def test_resultat_d_un_ancien_travail_ignore(self):
        job = extraits.job()
        self.assertFalse(extraits.finish({"id": "ancien"}))
        self.assertEqual(extraits._active["id"], job["id"])


class YouTube(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(extraits, "_yt", {"ordre": None, "depuis": 0.0, "a_pause": False,
                                                          "joue": float("-inf")}))

    def test_pause_puis_reprise(self):
        self.assertEqual(extraits.ordre_youtube("position", now=10), {})
        self.assertTrue(extraits.pause_youtube(now=10.5))
        self.assertEqual(extraits.ordre_youtube("position", now=11), {"pause": True})
        self.assertEqual(extraits.ordre_youtube("vie", now=12), {})          # bien en pause
        self.assertTrue(extraits.reprise_youtube(now=40))
        self.assertEqual(extraits.ordre_youtube("vie", now=41), {"reprise": True})
        self.assertEqual(extraits.ordre_youtube("vie", now=43), {})          # une seule fois

    def test_rien_ne_joue_pas_de_pause_ni_de_reprise(self):
        self.assertFalse(extraits.pause_youtube(now=10))
        self.assertFalse(extraits.reprise_youtube(now=20))
        self.assertEqual(extraits.ordre_youtube("vie", now=21), {})

    def test_hedi_a_mis_pause_lui_meme(self):
        """Il a arrêté sa musique avant le blind test : on ne la relance pas à la fin."""
        extraits.ordre_youtube("position", now=10)
        self.assertFalse(extraits.pause_youtube(now=30))
        self.assertFalse(extraits.reprise_youtube(now=60))

    def test_ordre_trop_vieux_oublie(self):
        extraits.ordre_youtube("position", now=10)
        extraits.pause_youtube(now=10)
        self.assertEqual(extraits.ordre_youtube("position", now=25), {})


if __name__ == "__main__":
    unittest.main()
