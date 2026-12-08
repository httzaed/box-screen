"""Tests de phospho_jeu.py : la page du jeu et les images du kit servies à cette page.

Lancer : python3 -m unittest test_phospho_jeu
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phospho_jeu


class PageTest(unittest.TestCase):
    def test_page_absente(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(phospho_jeu, "PAGE", Path(d) / "phospho_jeu.html"):
                self.assertIsNone(phospho_jeu.page())

    def test_page_lue_en_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "phospho_jeu.html"
            f.write_bytes("<!DOCTYPE html><title>Phospho · le jeu</title> cœur".encode("utf-8"))
            with mock.patch.object(phospho_jeu, "PAGE", f):
                self.assertEqual(phospho_jeu.page(), "<!DOCTYPE html><title>Phospho · le jeu</title> cœur")

    def test_la_vraie_page_est_entiere(self):
        # Les écritures croisées Windows / VM ont déjà coupé des fichiers : on vérifie la fin.
        if not phospho_jeu.PAGE.is_file():
            self.skipTest("phospho_jeu.html absent")
        brut = phospho_jeu.PAGE.read_bytes()
        self.assertNotIn(b"\x00", brut)
        self.assertTrue(brut.rstrip().endswith(b"</body></html>"))
        self.assertIn("// ── Jeu : fonctions de calcul ──", phospho_jeu.page())


class KitTest(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.addCleanup(self.dossier.cleanup)
        kit = Path(self.dossier.name) / "phospho_kit"
        kit.mkdir()
        (kit / "normal-content.png").write_bytes(b"\x89PNG content")
        (kit / "valo-neutre.png").write_bytes(b"\x89PNG rouge")
        (Path(self.dossier.name) / "secret.png").write_bytes(b"secret")
        (Path(self.dossier.name) / "phospho_llm.json").write_text("{}", encoding="utf-8")
        patch = mock.patch.object(phospho_jeu, "KIT_DIR", kit)
        patch.start()
        self.addCleanup(patch.stop)

    def test_image_presente(self):
        self.assertEqual(phospho_jeu.kit_image("normal-content"), b"\x89PNG content")
        self.assertEqual(phospho_jeu.kit_image("valo-neutre"), b"\x89PNG rouge")

    def test_image_absente(self):
        self.assertIsNone(phospho_jeu.kit_image("normal-triste"))

    def test_noms_refuses(self):
        refuses = [
            "", "content", "normal", "normal-", "bleu-content", "normal-Content", "normal-content.png",
            "../secret", "normal-../secret", "..", "normal-content/../../secret", "normal-content\\..\\secret",
            "../phospho_llm", "normal-" + "a" * 25, "normal-content\n", " normal-content", "normal content",
            None, 12, b"normal-content",
        ]
        for nom in refuses:
            with self.subTest(nom=nom):
                self.assertIsNone(phospho_jeu.kit_image(nom))

    def test_un_nom_accepte_ne_sort_jamais_du_kit(self):
        # Seuls des lettres minuscules, des chiffres et un tiret : aucun séparateur de dossier possible.
        for nom in ("normal-content", "valo-neutre", "normal-chante2", "valo-" + "z" * 24):
            self.assertTrue(phospho_jeu._NOM.fullmatch(nom), nom)
            self.assertNotIn("/", nom)
            self.assertNotIn("\\", nom)
            self.assertNotIn(".", nom)


if __name__ == "__main__":
    unittest.main()
