"""Phospho regarde l'écran (phospho_ecran.py), sans Windows ni Ollama."""
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from PIL import Image

import menage
import phospho_conversation as conversation
import phospho_ecran as ecran
import phospho_reponses as rep

PRINCIPAL, DROITE = (0, 0, 2560, 1440), (2560, 0, 4480, 1080)


class Phrases(unittest.TestCase):
    def test_les_bonnes_phrases(self):
        for q in ("C'est quoi ça ?", "Phospho, explique-moi cette erreur", "Résume-moi cette page", "Lis-moi ça",
                  "Traduis-moi cet article", "Regarde mon écran", "C'est quoi ce message d'erreur ?",
                  "Tu penses quoi de cette miniature ?"):
            self.assertEqual((rep.match(q) or {}).get("nom"), "regarder_ecran", q)
        for q in ("C'est quoi ce son ?", "Traduis les paroles", "Tu me vois ?", "C'est quoi sur moi ?", "Traduis",
                  "C'est quoi la plus-value ?", "Tu penses quoi de Mélenchon ?", "Regarde le salon"):
            self.assertNotEqual((rep.match(q) or {}).get("nom"), "regarder_ecran", q)


class Cadre(unittest.TestCase):
    def test_zone(self):
        ecrans = [PRINCIPAL, DROITE]
        self.assertEqual(ecran.cadrer("Chrome", (100, 100, 1500, 1200), ecrans), (100, 100, 1500, 1200))
        self.assertEqual(ecran.cadrer("Chrome", (-8, -8, 2568, 1448), ecrans), PRINCIPAL)          # agrandie
        self.assertEqual(ecran.cadrer("Chrome", (100, 100, 1500, 1200), ecrans, entier=True), PRINCIPAL)
        self.assertEqual(ecran.cadrer("Discord", (2600, 50, 4400, 1000), ecrans, entier=True), DROITE)
        self.assertEqual(ecran.cadrer("Hedji’s Dashboard", DROITE, ecrans), PRINCIPAL)
        self.assertEqual(ecran.cadrer("", None, ecrans), PRINCIPAL)
        self.assertEqual(ecran.cadrer("menu", (10, 10, 60, 60), ecrans), PRINCIPAL)                # minuscule

    def test_curseur_et_image(self):
        self.assertEqual(ecran._place((1280, 360), PRINCIPAL), (50, 25))
        self.assertIsNone(ecran._place((3000, 10), PRINCIPAL))
        v = ecran.preparer(Image.new("RGB", (3840, 2160), "white"))
        self.assertEqual(Image.open(io.BytesIO(v["image"])).size, (1920, 1080))
        self.assertFalse(v["noir"])
        self.assertTrue(ecran.preparer(Image.new("RGB", (800, 600), "black"))["noir"])


class Texte(unittest.TestCase):
    def test_morceaux(self):
        texte = "C'est une erreur de Python. " * 12
        parts = ecran.morceaux(texte.strip())
        self.assertTrue(all(len(p) <= ecran.MORCEAU for p in parts))
        self.assertEqual(" ".join(parts), texte.strip())
        longue = "mot " * 120
        self.assertEqual(" ".join(ecran.morceaux(longue.strip())), longue.strip())
        court = ecran.raccourcir("Une phrase assez longue pour compter. " * 30)
        self.assertLessEqual(len(court), ecran.LONGUEUR)
        self.assertTrue(court.endswith("."))


class Demande(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(conversation, "FILE", self.tmp / "conversation.jsonl"))
        self.enterContext(patch.object(menage, "_occupe", threading.Lock()))
        self.valo = self.enterContext(patch.object(menage, "_valorant_ouvert", return_value=False))
        self.liberer = self.enterContext(patch.object(ecran, "liberer"))
        self.installe = self.enterContext(patch.object(ecran, "installe", return_value=True))
        self.vue = {"image": b"jpeg", "noir": False, "titre": "Banque", "curseur": (50, 25)}
        self.capturer = self.enterContext(patch.object(ecran, "capturer", side_effect=lambda entier: self.vue))
        self.place = self.enterContext(patch.object(ecran, "_faire_de_la_place", return_value=True))
        self.warm = self.enterContext(patch("phospho_llm.warm"))
        self.dire = self.enterContext(patch.object(ecran, "dire"))
        self.corps = []
        self.reponse = "C'est une erreur de **Python**."
        self.enterContext(patch.object(ecran.urllib.request, "urlopen", side_effect=self.ollama))

    def ollama(self, demande, timeout):
        self.corps.append(json.loads(demande.data))
        if isinstance(self.reponse, Exception):
            raise self.reponse
        return io.BytesIO(json.dumps({"message": {"content": json.dumps({"reponse": self.reponse})}}).encode())

    def demander(self, q="C'est quoi ça ?"):
        dit = ecran.demande(q)
        for t in threading.enumerate():
            if t.name == "ecran":
                t.join(5)
        return dit

    def test_de_la_photo_a_la_reponse(self):
        self.assertIsNone(self.demander())
        self.capturer.assert_called_once_with(entier=False)
        self.dire.assert_called_once_with("C'est une erreur de Python.")
        corps = self.corps[0]
        self.assertEqual((corps["model"], corps["options"]["num_ctx"]), (ecran.MODELE, ecran.CONTEXTE))
        self.assertIn("50 % de la gauche", corps["messages"][1]["content"])
        self.assertEqual(conversation.recent()[-1]["voie"], "ecran")
        self.assertEqual(self.vue, {})                                    # l'image est oubliée
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["conversation.jsonl"])
        self.liberer.assert_called_once()
        self.warm.assert_called_once()
        self.assertFalse(menage._occupe.locked())

    def test_longue_reponse_dite_en_entier(self):
        self.reponse = "Cette phrase fait à peu près cent caractères pour que les morceaux se remplissent très mal, tu vois. " * 9
        self.demander()
        self.assertLessEqual(len(ecran.morceaux(self.dire.call_args[0][0])), 3)

    def test_ecran_entier(self):
        self.demander("Regarde mon écran")
        self.capturer.assert_called_once_with(entier=True)

    def test_refus(self):
        self.valo.return_value = True
        self.assertIn("Valorant", self.demander())
        self.valo.return_value = False
        self.installe.return_value = False
        self.assertIn("modèle", self.demander())
        self.installe.return_value = True
        with menage._occupe:
            self.assertIn("déjà", self.demander())
        self.vue["noir"] = True
        self.assertIn("noir", self.demander())
        self.capturer.side_effect = OSError("pas d'écran")
        self.assertIn("pas à voir", self.demander())
        self.assertFalse(menage._occupe.locked())
        self.assertEqual(self.corps, [])

    def test_pannes(self):
        self.reponse = OSError("Ollama fermé")
        self.assertIsNone(self.demander())
        self.assertIn("ne répond pas", self.dire.call_args[0][0])
        self.assertFalse(menage._occupe.locked())
        self.assertEqual(conversation.recent(), [])
        self.vue = {"image": b"jpeg", "noir": False, "titre": "", "curseur": None}
        self.place.return_value = False
        self.demander()
        self.assertIn("pas la place", self.dire.call_args[0][0])


class Place(unittest.TestCase):
    def test_attend_que_le_cerveau_soit_sorti(self):
        carte = iter([{"vram_used_mb": 22000, "vram_total_mb": 24000}, {"vram_used_mb": 7000, "vram_total_mb": 24000}])
        with patch.object(ecran, "_noms", return_value=set()), patch.object(ecran.time, "sleep"), \
                patch.object(menage, "_carte", side_effect=lambda: next(carte)), \
                patch("phospho_llm.liberer_local") as sortir:
            self.assertTrue(ecran._faire_de_la_place())
            self.assertEqual(sortir.call_count, 2)


class Ollama(unittest.TestCase):
    def test_la_panne_dit_pourquoi(self):
        erreur = HTTPError("http://x", 500, "Internal Server Error", None, io.BytesIO(b'{"error": "CUDA error"}'))
        with patch.object(ecran.urllib.request, "urlopen", side_effect=erreur):
            with self.assertRaisesRegex(ecran.Panne, "500.*CUDA error"):
                ecran._ollama("/api/chat", {"a": 1})

    def test_installe(self):
        with patch.object(ecran, "_noms", return_value={"qwen3-vl:30b-a3b-instruct"}):
            self.assertFalse(ecran.installe())
        with patch.object(ecran, "_noms", side_effect=OSError):
            self.assertTrue(ecran.installe())


if __name__ == "__main__":
    unittest.main()
