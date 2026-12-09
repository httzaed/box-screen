"""Tests de ui_assemble.py : la page du dashboard assemblée à partir de ui/page.html et de ses morceaux.

Lancer : python3 -m unittest test_ui_assemble
"""
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ui_assemble


class Faux(unittest.TestCase):
    """Une petite page de travail, dans un dossier à part."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "ui" / "a").mkdir(parents=True)
        self.ecrire("ui/a/un.css", b"p{color:red}\r\n")
        self.ecrire("ui/a/deux.js", b"let x = 1;\r\nlet y = 2;\r\n")
        self.ecrire("ui/a/trois.html", b"<p>bonjour</p>\r\n")
        self.ecrire("ui/page.html",
                    b"<html><style>\r\n/*@inclure ui/a/un.css*/\r\n</style><body>"
                    b"<!--@inclure ui/a/trois.html-->\r\n<script>\r\n/*@inclure ui/a/deux.js*/\r\n</script>\r\n</body></html>\r\n")
        patches = [mock.patch.object(ui_assemble, "ICI", self.dir),
                   mock.patch.object(ui_assemble, "SQUELETTE", self.dir / "ui" / "page.html"),
                   mock.patch.dict(ui_assemble._cache, {"cle": None, "octets": b""})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.dir, True)

    def ecrire(self, chemin, data):
        (self.dir / chemin).write_bytes(data)

    def test_les_marques_sont_remplacees_par_les_fichiers(self):
        self.assertEqual(ui_assemble.octets(),
                         b"<html><style>\r\np{color:red}\r\n</style><body><p>bonjour</p>\r\n<script>\r\n"
                         b"let x = 1;\r\nlet y = 2;\r\n</script>\r\n</body></html>\r\n")
        self.assertEqual(ui_assemble.morceaux(), ["ui/a/un.css", "ui/a/trois.html", "ui/a/deux.js"])

    def test_page_donne_du_texte_en_fins_de_ligne_simples(self):
        texte = ui_assemble.page()
        self.assertNotIn("\r", texte)
        self.assertIn("let x = 1;\nlet y = 2;\n</script>", texte)

    def test_un_morceau_sans_saut_de_ligne_final_ne_colle_pas_au_suivant(self):
        self.ecrire("ui/a/deux.js", b"let x = 1;")
        self.assertIn(b"let x = 1;\r\n</script>", ui_assemble.octets())

    def test_la_page_suit_les_fichiers_modifies(self):
        avant = ui_assemble.octets()
        self.ecrire("ui/a/un.css", b"p{color:green;margin:0}\r\n")
        apres = ui_assemble.octets()
        self.assertNotEqual(avant, apres)
        self.assertIn(b"p{color:green;margin:0}", apres)

    def test_un_morceau_absent_est_nomme(self):
        (self.dir / "ui/a/un.css").unlink()
        with self.assertRaises(FileNotFoundError) as e:
            ui_assemble.octets()
        self.assertIn("ui/a/un.css", str(e.exception))

    def test_un_chemin_qui_sort_du_dossier_est_refuse(self):
        self.ecrire("ui/page.html", b"<!--@inclure ui/../secret.html-->\r\n</body></html>")
        with self.assertRaises(ValueError):
            ui_assemble.octets()

    def test_ou_retrouve_le_fichier_d_une_ligne_de_la_page(self):
        self.assertEqual(ui_assemble.ou(1), ("ui/page.html (squelette)", None))
        self.assertEqual(ui_assemble.ou(2), ("ui/a/un.css", 1))
        self.assertEqual(ui_assemble.ou(3), ("ui/a/trois.html", 1))
        self.assertEqual(ui_assemble.ou(6), ("ui/a/deux.js", 2))
        self.assertEqual(ui_assemble.ou(7), ("ui/page.html (squelette)", None))

    def test_verifie_ne_dit_rien_quand_tout_va_bien(self):
        self.assertEqual(ui_assemble.verifie(), [])

    def test_verifie_voit_les_fichiers_abimes(self):
        self.ecrire("ui/a/deux.js", b"let x = 1;\r\n\x00\x00")
        soucis = "\n".join(ui_assemble.verifie())
        self.assertIn("octet nul", soucis)
        self.assertIn("pas de saut de ligne", soucis)

    def test_verifie_voit_un_fichier_oublie_ou_cite_deux_fois(self):
        self.ecrire("ui/a/oublie.js", b"let z;\r\n")
        self.ecrire("ui/a/un.before-essai.css", b"p{}\r\n")          # une sauvegarde : ignorée
        self.assertEqual(ui_assemble.verifie(), ["ui/a/oublie.js : fichier présent mais cité nulle part dans ui/page.html"])
        (self.dir / "ui/a/oublie.js").unlink()
        self.ecrire("ui/page.html", (self.dir / "ui/page.html").read_bytes().replace(
            b"</body>", b"<!--@inclure ui/a/trois.html-->\r\n</body>"))
        self.assertIn("ui/a/trois.html : cité 2 fois dans ui/page.html", ui_assemble.verifie())

    def test_verifie_voit_une_page_sans_fin(self):
        self.ecrire("ui/page.html", (self.dir / "ui/page.html").read_bytes().replace(b"</body></html>", b""))
        self.assertIn("la page ne finit pas par </body></html>", ui_assemble.verifie())


class VraiePage(unittest.TestCase):
    """La vraie page du projet."""

    def test_la_vraie_page_est_saine(self):
        self.assertEqual(ui_assemble.verifie(), [])
        page = ui_assemble.page()
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertTrue(page.rstrip().endswith("</body></html>"))
        for repere in ('id="bonhomme"', 'id="chambre"', 'id="labo"', 'id="valo-dash"', "window.phospho"):
            self.assertIn(repere, page)

    def test_node_assemble_la_meme_page(self):
        if not shutil.which("node"):
            self.skipTest("node absent")
        r = subprocess.run(["node", "ui_assemble.cjs", "--sha"], cwd=ui_assemble.ICI, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), hashlib.sha256(ui_assemble.octets()).hexdigest())

    def test_les_scripts_de_la_page_sont_valides(self):
        if not shutil.which("node"):
            self.skipTest("node absent")
        r = subprocess.run(["node", "ui_assemble.cjs", "--verifie"], cwd=ui_assemble.ICI, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()
