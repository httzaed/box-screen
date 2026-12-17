"""Analyse de la structure sonore, côté serveur (analyse_son.py). Lancer : python3 -m unittest test_analyse_son"""
from collections import Counter
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import analyse_son

M1 = {"cle": "a|un", "artist": "A", "title": "Un", "vid": "aaaaaaaaaaa", "duration": 200, "pour": "semaine"}
M2 = {"cle": "b|deux", "artist": "B", "title": "Deux", "vid": None, "duration": 180, "pour": "tout"}


def analyse(**kw):
    base = {"version": 1, "duree": 200.0, "tempo": 120.0, "tonalite": "la mineur", "mode": "mineur",
            "temps": [0.5, 1.0], "mesures": [0.5], "parties": [{"nom": "refrain"}], "drops": [],
            "energie": [0.5, 0.5], "son": {"basses": 0.4, "brillance_hz": 1500, "dynamique_db": 8.0,
                                           "part": {"vocals": 0.3}}, "densite": 3.0}
    base.update(kw)
    return base


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dir = tmp / "analyses"
        self.enterContext(patch.object(analyse_son, "DIR", self.dir))
        self.enterContext(patch.object(analyse_son, "INDEX", self.dir / "index.json"))
        self.enterContext(patch.object(analyse_son, "_active", None))
        self.enterContext(patch.object(analyse_son, "_liste", {"at": time.monotonic(), "morceaux": [M1, M2]}))
        self.enterContext(patch.object(analyse_son, "_status", {"etat": "en attente"}))
        self.enterContext(patch.object(analyse_son, "version", return_value=1))
        self.en_partie = self.enterContext(patch.object(analyse_son, "_en_partie", return_value=False))
        self.repos = self.enterContext(patch.object(analyse_son, "_repos", return_value=1000))

    def ecrire(self, travail, data):
        Path(travail["sortie"]).write_text(json.dumps(data), encoding="utf-8")


class Travail(Base):
    def test_premier_morceau_avec_la_video(self):
        t = analyse_son.job()
        self.assertEqual((t["kind"], t["artist"], t["video_id"]), ("analyse", "A", "aaaaaaaaaaa"))
        self.assertEqual(Path(t["sortie"]).parent, self.dir)
        self.assertNotIn("cle", t)
        self.assertIsNone(analyse_son.job())               # un seul à la fois

    def test_pas_en_partie(self):
        self.en_partie.return_value = True
        self.assertIsNone(analyse_son.job())
        self.assertEqual(analyse_son.status()["etat"], "pause en partie")

    def test_pas_quand_le_pc_est_utilise(self):
        self.repos.return_value = 14 * 60
        self.assertIsNone(analyse_son.job())
        self.assertEqual(analyse_son.status()["etat"], "en pause (PC utilisé)")

    def test_resultat_range_et_suivant(self):
        t = analyse_son.job()
        self.ecrire(t, analyse())
        self.assertTrue(analyse_son.finish({"id": t["id"], "source": "aaaaaaaaaaa", "duree": 200}))
        index = analyse_son.lire_index()
        self.assertEqual(index["morceaux"]["a|un"]["tempo"], 120.0)
        self.assertEqual(analyse_son.lire("a|un")["tonalite"], "la mineur")
        t2 = analyse_son.job()
        self.assertEqual(t2["artist"], "B")
        self.assertNotIn("video_id", t2)

    def test_fichier_abime_compte_comme_echec(self):
        t = analyse_son.job()
        Path(t["sortie"]).write_text("{pas du json", encoding="utf-8")
        analyse_son.finish({"id": t["id"], "source": "x", "duree": 1})
        index = analyse_son.lire_index()
        self.assertIn("a|un", index["echecs"])
        self.assertFalse(Path(t["sortie"]).exists())
        self.assertEqual(analyse_son.job()["artist"], "B")  # l'échec attend 7 jours

    def test_erreur_de_l_atelier(self):
        t = analyse_son.job()
        analyse_son.finish({"id": t["id"], "error": "Téléchargement audio : 403"})
        self.assertEqual(analyse_son.lire_index()["echecs"]["a|un"]["raison"], "Téléchargement audio : 403")

    def test_mauvais_identifiant_refuse(self):
        analyse_son.job()
        self.assertFalse(analyse_son.finish({"id": "autre"}))
        self.assertFalse(analyse_son.heartbeat("autre"))

    def test_ancienne_version_refaite(self):
        self.dir.mkdir()
        (self.dir / "x.json").write_text("{}", encoding="utf-8")
        index = {"morceaux": {"a|un": {"fichier": "x.json", "version": 0}}, "echecs": {}}
        self.assertEqual([m["cle"] for m in analyse_son.a_faire([M1], index, 1)], ["a|un"])
        index["morceaux"]["a|un"]["version"] = 1
        self.assertEqual(analyse_son.a_faire([M1], index, 1), [])

    def test_echec_retente_apres_7_jours(self):
        index = {"morceaux": {}, "echecs": {"a|un": {"at": 1000.0}}}
        self.assertEqual(analyse_son.a_faire([M1], index, 1, now=1000.0 + 86400), [])
        self.assertEqual(len(analyse_son.a_faire([M1], index, 1, now=1000.0 + 8 * 86400)), 1)

    def test_tout_est_analyse(self):
        for _ in range(2):
            t = analyse_son.job()
            self.ecrire(t, analyse())
            analyse_son.finish({"id": t["id"], "source": "s", "duree": 200})
        self.assertIsNone(analyse_son.job())
        self.assertEqual(analyse_son.status()["prets"], 2)


class Bibliotheque(Base):
    def test_toute_la_bibliotheque_est_demandee(self):
        analyse_son._liste["at"] = None
        with patch("extraits.morceaux_voulus", return_value=[M2]) as voulus:
            self.assertEqual(analyse_son.job()["artist"], "B")
        voulus.assert_called_once_with(tous=True)


class Profil(unittest.TestCase):
    def test_pondere_par_les_ecoutes(self):
        analyses = {"a|un": analyse(tempo=90.0, mode="mineur", tonalite="la mineur"),
                    "b|deux": analyse(tempo=130.0, mode="majeur", tonalite="do majeur", drops=[{"t": 60}])}
        p = analyse_son.profil(analyses, Counter({"a|un": 3, "b|deux": 1}))
        self.assertEqual(p["morceaux"], 2)
        self.assertEqual(p["tempo_moyen"], 100.0)
        self.assertEqual(p["mineur_pct"], 75)
        self.assertEqual(p["drop_pct"], 25)
        self.assertEqual(p["tonalites"][0], "la mineur")
        self.assertEqual(p["tempos"]["posé (80-100)"], 75)
        texte = analyse_son.texte_profil(p)
        self.assertIn("100 BPM", texte)
        self.assertNotIn("—", texte)

    def test_vide(self):
        self.assertEqual(analyse_son.texte_profil(analyse_son.profil({}, Counter())), "Pas encore d'analyse.")


if __name__ == "__main__":
    unittest.main()
