"""Ton pouls pendant tes matchs (pouls.py). Jamais de caméra ici : des mesures fabriquées."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pouls

T0 = 1_797_300_000.0


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(pouls, "LOG", self.dir / "pouls_log.jsonl"))
        self.enterContext(mock.patch.object(pouls, "_derniers", []))
        self.enterContext(mock.patch.object(pouls, "_recentes", []))
        self.enterContext(mock.patch.dict(pouls._direct, bpm=None, confiance=0.0, at=0.0))
        self.enterContext(mock.patch.dict(pouls._console, bpm=None, texte=None, at=0.0, sur=0.0))
        self.print = self.enterContext(mock.patch("builtins.print"))


class Recu(Base):
    def test_rangee_avec_le_match_et_la_manche(self):
        self.assertTrue(pouls.recu({"bpm": 98.4, "confiance": 0.8}, now=T0, contexte=("INGAME", "m1", 4)))
        row = pouls.lignes()[0]
        self.assertEqual((row["bpm"], row["match"], row["round"], row["etat"]), (98.4, "m1", 4, "INGAME"))
        self.assertEqual(pouls.direct(T0 + 1), {"bpm": 98, "confiance": 0.8})
        self.assertIsNone(pouls.direct(T0 + 60))                          # plus en direct

    def test_refuse_l_impossible_et_lisse_les_sauts(self):
        self.assertFalse(pouls.recu({"bpm": 260, "confiance": 0.9}, now=T0, contexte=(None, None, None)))
        self.assertFalse(pouls.recu({"bpm": "x"}, now=T0, contexte=(None, None, None)))
        for i, b in enumerate((80, 81, 140)):                              # 140 : un saut isolé
            pouls.recu({"bpm": b, "confiance": 0.9}, now=T0 + i, contexte=(None, None, None))
        self.assertEqual(pouls.direct(T0 + 3)["bpm"], 81)
        pouls.recu({"bpm": 150, "confiance": 0.2}, now=T0 + 4, contexte=(None, None, None))  # pas sûre
        self.assertEqual(pouls.lignes()[-1]["lisse"], None)
        self.assertEqual(pouls.direct(T0 + 4)["bpm"], 81)


class Serie(Base):
    def test_une_serie_reguliere_compte_meme_sous_le_seuil(self):
        for i, b in enumerate((92, 91.5, 90, 88, 86)):
            pouls.recu({"bpm": b, "confiance": 0.4}, now=T0 + 2 * i, contexte=(None, None, None))
        sures = [r["sur"] for r in pouls.lignes()]
        self.assertEqual(sures, [False, False, True, True, True])

    def test_pas_les_sauts_ni_les_series_trop_basses(self):
        for i, b in enumerate((88, 89, 176, 90)):
            pouls.recu({"bpm": b, "confiance": 0.4}, now=T0 + 2 * i, contexte=(None, None, None))
        self.assertFalse(pouls.lignes()[2]["sur"])                        # le saut
        for i, b in enumerate((44, 45, 44, 46)):
            pouls.recu({"bpm": b, "confiance": 0.5}, now=T0 + 100 + 2 * i, contexte=(None, None, None))
        self.assertFalse(any(r["sur"] for r in pouls.lignes()[4:]))
        for i, b in enumerate((80, 81)):
            pouls.recu({"bpm": b, "confiance": 0.4}, now=T0 + 200 + 20 * i, contexte=(None, None, None))
        self.assertFalse(pouls.lignes()[-1]["sur"])                       # trop espacées

    def test_jamais_sous_50(self):
        pouls.recu({"bpm": 46, "confiance": 0.95}, now=T0, contexte=(None, None, None))
        self.assertFalse(pouls.lignes()[-1]["sur"])

    def test_les_anciennes_lignes_sans_sur(self):
        self.assertIsNone(pouls._valeur({"conf": 0.4, "bpm": 80}))
        self.assertEqual(pouls._valeur({"conf": 0.7, "bpm": 80}), 80)


class Console(Base):
    def lignes_console(self):
        return [c.args[0] for c in self.print.call_args_list if c.args and str(c.args[0]).startswith("[VUE POULS")]

    def test_la_ligne_de_l_encadre_yeux(self):
        pouls.recu({"bpm": 92, "confiance": 0.9}, now=T0, contexte=("INGAME", "m1", 7))
        ligne = self.lignes_console()[-1]
        self.assertRegex(ligne, r"^\[VUE POULS \d{2}:\d{2}:\d{2}\] pouls : 92 bpm · en partie, manche 7$")
        import launcher_console
        tag = launcher_console._TAG.match(ligne)
        self.assertEqual(tag[1].upper(), "VUE POULS")
        self.assertIn("VUE POULS", launcher_console._BOX_TAGS)

    def test_pas_de_ligne_pour_un_battement_d_ecart(self):
        for i, b in enumerate((92, 92, 93, 92)):
            pouls.recu({"bpm": b, "confiance": 0.9}, now=T0 + 2 * i, contexte=(None, None, None))
        self.assertEqual(len(self.lignes_console()), 1)
        pouls.recu({"bpm": 100, "confiance": 0.9}, now=T0 + 10, contexte=(None, None, None))
        pouls.recu({"bpm": 101, "confiance": 0.9}, now=T0 + 12, contexte=(None, None, None))
        self.assertEqual(len(self.lignes_console()), 2)                  # la médiane a bougé de 2 et plus
        pouls.recu({"bpm": 101, "confiance": 0.9}, now=T0 + 40, contexte=(None, None, None))
        self.assertEqual(len(self.lignes_console()), 3)                  # rafraîchie après 15 s

    def test_pas_de_mesure_sure(self):
        pouls.recu({"bpm": 80, "confiance": 0.9}, now=T0, contexte=(None, None, None))
        pouls.recu({"bpm": 80, "confiance": 0.2}, now=T0 + 10, contexte=(None, None, None))
        self.assertEqual(len(self.lignes_console()), 1)                  # pas encore 30 s
        pouls.recu({"bpm": 80, "confiance": 0.2}, now=T0 + 40, contexte=(None, None, None))
        self.assertIn("pas de mesure sûre", self.lignes_console()[-1])


class Match(Base):
    def remplir(self):
        for i in range(30):                                               # au calme la veille
            pouls.recu({"bpm": 70 + i % 3, "confiance": 0.9}, now=T0 - 86400 + i * 2, contexte=("MENUS", None, None))
        pouls._derniers.clear()
        for manche, bpm in ((1, 85), (2, 90), (3, 120), (4, 95)):
            for i in range(6):
                pouls.recu({"bpm": bpm + i % 2, "confiance": 0.9}, now=T0 + manche * 100 + i * 2,
                           contexte=("INGAME", "m1", manche))
        pouls.recu({"bpm": 190, "confiance": 0.1}, now=T0 + 450, contexte=("INGAME", "m1", 4))   # pas sûre

    def test_resume_manche_par_manche(self):
        self.remplir()
        r = pouls.resume_match("m1")
        self.assertEqual((r["repos"], r["repos_de"]), (71, "jours"))
        self.assertEqual(sorted(r["manches"]), [1, 2, 3, 4])
        self.assertEqual(r["pic"]["manche"], 3)
        self.assertLessEqual(r["max"], 121)                                # la mesure pas sûre ne compte pas
        self.assertIsNone(pouls.resume_match("autre"))
        self.assertIsNone(pouls.resume_match(None))

    def test_sans_mesure_au_calme_le_repos_vient_du_match(self):
        for i in range(20):
            pouls.recu({"bpm": 90 + i, "confiance": 0.9}, now=T0 + i * 2, contexte=("INGAME", "m2", 1 + i // 10))
        r = pouls.resume_match("m2")
        self.assertEqual(r["repos_de"], "match")

    def test_la_fiche_de_coaching(self):
        self.remplir()
        import coach_fiches
        a = {"rounds": [{"n": 3, "win": False, "my_kills": [1], "death": {"t": 5000}},
                        {"n": 1, "win": True, "my_kills": [], "death": None}]}
        lignes = coach_fiches._coeur_lines({"match_id": "m1"}, a, pouls.resume_match("m1"))
        texte = "\n".join(lignes)
        self.assertIn("## Mon cœur", texte)
        self.assertIn("Le plus haut : manche 3", texte)
        self.assertIn("| 3 |", texte)
        self.assertNotIn("—", texte)
        self.assertEqual(coach_fiches._coeur_lines({"match_id": "x"}, a, None), [])


if __name__ == "__main__":
    unittest.main()
