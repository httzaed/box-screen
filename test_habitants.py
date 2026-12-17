"""Les habitants de la ville (habitants.py). Lancer : python3 -m unittest test_habitants"""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import habitants


class Habitants(unittest.TestCase):
    def setUp(self):
        self.fichier = Path(self.enterContext(tempfile.TemporaryDirectory())) / "habitants.json"
        self.enterContext(patch.object(habitants, "FICHIER", self.fichier))

    def test_douze_fondateurs_complets(self):
        f = habitants.fondateurs()
        self.assertEqual(len({x["id"] for x in f}), 12)
        for x in f:
            self.assertTrue(x["metier"] and x["veut"], x["id"])
            self.assertIn(x["quartier"], range(8))
            self.assertIn(x["camp"], ("jardins", "tour", "entre", "temoin"))
            self.assertNotIn("—", "".join(str(v) for v in x.values()))

    def test_chacun_a_sa_silhouette_dans_la_page(self):
        js = (habitants.ROOT / "ui" / "labo" / "fondateurs.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^    ([a-z]+)\(d\)", js, re.M)), {x["id"] for x in habitants.fondateurs()})

    def test_la_page_ne_recoit_ni_camp_ni_secret(self):
        texte = json.dumps(habitants.view(), ensure_ascii=False)
        self.assertNotIn("camp", {k for f in habitants.view()["fondateurs"] for k in f})
        self.assertNotIn("secret", texte)
        self.assertNotIn("local gratuit", texte)

    def test_naissance_gardee_une_seule_fois(self):
        self.assertTrue(habitants.naitre("nour", now=1000))
        self.assertTrue(habitants.naitre("nour", now=2000))
        nes = {f["id"]: f["ne"] for f in habitants.view()["fondateurs"]}
        self.assertEqual(nes["nour"], 1000)
        self.assertIsNone(nes["edmond"])

    def test_inconnu_refuse(self):
        self.assertFalse(habitants.naitre("victor"))
        self.assertFalse(self.fichier.exists())

    def test_fichier_abime(self):
        self.fichier.write_text("[coupé", encoding="utf-8")
        self.assertTrue(all(f["ne"] is None for f in habitants.view()["fondateurs"]))


if __name__ == "__main__":
    unittest.main()
