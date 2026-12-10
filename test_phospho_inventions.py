"""Tests des inventions de Phospho (phospho_inventions.py). Lancer : python3 -m unittest test_phospho_inventions"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_inventions as inv

H = 3600
RADIO = inv._BY_ID["radio"]
N = len(RADIO["etapes"])


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.enterContext(patch.object(inv, "FILE", Path(self.dir.name) / "inv.json"))
        self.pret = self.enterContext(patch.object(inv, "pret", return_value=False))
        self.t = 1_000_000.0

    def nuits(self, k):
        made = []
        for _ in range(k):
            self.t += 20 * H
            made.append(inv.nuit(self.t))
        return made


class Programme(unittest.TestCase):
    def test_chaque_etape_a_une_piece_un_indice_et_un_trait(self):
        for row in inv.PROGRAMME:
            self.assertTrue(row["nom"] and row["annonce"] and row["module"])
            for e in row["etapes"]:
                self.assertTrue(e["piece"] and e["indice"] and e["trait"].startswith("M"))

    def test_jamais_de_tiret_long(self):
        self.assertNotIn(chr(0x2014), json.dumps(inv.PROGRAMME, ensure_ascii=False) + inv.ATTENTE)


class Nuits(Base):
    def test_une_etape_par_nuit_et_pas_deux_en_16_h(self):
        first = inv.nuit(self.t)
        self.assertEqual((first["id"], first["etape"]), ("radio", 1))
        self.assertIsNone(inv.nuit(self.t + 10 * H))
        self.assertEqual(inv.nuit(self.t + 17 * H)["etape"], 2)

    def test_un_essai_avance_sans_compter_pour_les_16_h(self):
        inv.nuit(self.t)
        self.assertEqual(inv.nuit(self.t + H, force=True)["etape"], 2)
        self.assertEqual(inv.nuit(self.t + 17 * H)["etape"], 3)

    def test_le_nom_n_est_jamais_dit_avant_la_fin(self):
        self.nuits(N - 1)
        seen = json.dumps(inv.view(), ensure_ascii=False)
        self.assertNotIn(RADIO["nom"], seen)
        self.assertNotIn("radio", seen.lower())
        self.assertNotIn("radio", inv.for_prompt().lower())

    def test_le_plan_et_les_pieces_grandissent(self):
        self.nuits(3)
        ch = inv.view()["chantier"]
        self.assertEqual((ch["nuit"], ch["nuits"]), (3, N))
        self.assertEqual(len(ch["plan"]), 3)
        self.assertEqual(ch["pieces"], [e["piece"] for e in RADIO["etapes"][:3]])
        self.assertEqual(ch["indice"], RADIO["etapes"][2]["indice"])

    def test_sans_la_nouveaute_il_attend_sa_derniere_piece(self):
        self.nuits(N - 1)
        self.assertIsNone(self.nuits(1)[0])
        seen = inv.view()
        self.assertTrue(seen["chantier"]["attente"])
        self.assertEqual(seen["chantier"]["nuit"], N - 1)
        self.assertFalse(inv.finie("radio"))

    def test_avec_la_nouveaute_il_finit_et_l_annonce(self):
        self.nuits(N - 1)
        self.pret.return_value = True
        last = self.nuits(1)[0]
        self.assertTrue(last["fini"])
        self.assertTrue(inv.finie("radio"))
        seen = inv.view()
        self.assertIsNone(seen["chantier"])
        self.assertEqual(seen["finies"][0]["nom"], RADIO["nom"])
        self.assertEqual(seen["dire"]["texte"], RADIO["annonce"])
        self.assertIsNone(self.nuits(1)[0])          # programme fini


class Dire(Base):
    def test_il_dit_l_indice_une_seule_fois(self):
        inv.nuit(self.t)
        dire = inv.view()["dire"]
        self.assertEqual(dire["texte"], RADIO["etapes"][0]["indice"])
        self.assertTrue(inv.vu(dire["cle"]))
        self.assertIsNone(inv.view()["dire"])
        self.nuits(1)
        self.assertEqual(inv.view()["dire"]["texte"], RADIO["etapes"][1]["indice"])

    def test_en_attente_il_le_dit_une_fois(self):
        self.nuits(N - 1)
        inv.vu(inv.view()["dire"]["cle"])
        self.nuits(1)
        dire = inv.view()["dire"]
        self.assertEqual(dire["texte"], inv.ATTENTE)
        inv.vu(dire["cle"])
        self.assertIsNone(inv.view()["dire"])

    def test_rien_avant_la_premiere_nuit(self):
        seen = inv.view()
        self.assertIsNone(seen["dire"])
        self.assertEqual(seen["chantier"]["nuit"], 0)
        self.assertEqual(seen["chantier"]["plan"], [])

    def test_fichier_abime(self):
        inv._file().write_text("{pas du json", encoding="utf-8")
        self.assertEqual(inv.nuit(self.t)["etape"], 1)


if __name__ == "__main__":
    unittest.main()
