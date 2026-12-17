"""La couleur du dashboard (couleurs.py, ui/tableau/palettes.css) : dix palettes entières et lisibles.
Lancer : python3 -m unittest test_couleurs"""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import couleurs
import reglages
import ui_assemble

ICI = Path(__file__).resolve().parent
CSS = (ICI / "ui" / "tableau" / "palettes.css").read_text(encoding="utf-8")
BLOC = re.compile(r"(?m)^(?:body:not\(\.valo\)\[data-couleur=(\w+)\],)?\.pal-(\w+)\{([^}]*)\}")


def palettes():
    out = {}
    for page, pastille, corps in BLOC.findall(CSS):
        out[pastille] = (page, dict(c.split(":", 1) for c in corps.split(";")))
    return out


def contraste(a, b):
    def clarte(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    x, y = sorted((clarte(a), clarte(b)))
    return (y + 0.05) / (x + 0.05)


class Palettes(unittest.TestCase):
    def test_une_palette_par_couleur(self):
        p = palettes()
        self.assertEqual(list(p), [c for c, _ in couleurs.COULEURS])
        self.assertEqual(len(p), 10)
        noms = set(p["vert"][1])
        for id_, (page, tons) in p.items():
            self.assertEqual(set(tons), noms, id_)
            self.assertEqual(page, "" if id_ == "vert" else id_)      # vert : les couleurs d'origine, sans palette

    def test_le_style_ne_cite_que_des_tons_connus(self):
        noms = set(palettes()["vert"][1])
        textes = ui_assemble.page() + (ICI / "phospho_page.html").read_text(encoding="utf-8")
        self.assertLessEqual(set(re.findall(r"var\((--p-\w+)", textes)), noms)

    def test_lisible(self):
        for id_, (_, t) in palettes().items():
            for texte, fond in (("ink", "pan"), ("txt", "pan"), ("dim", "pan"), ("sig", "pan"), ("onsig", "sig"),
                                ("onsig", "aplat")):
                self.assertGreaterEqual(contraste(t["--p-" + texte], t["--p-" + fond]), 4.5, (id_, texte, fond))
            self.assertGreaterEqual(contraste("#f0ede8", t["--p-actif"]), 4.5, id_)

    def test_la_meme_couleur_en_chiffres(self):
        for id_, (_, t) in palettes().items():
            sig = t["--p-sig"]
            self.assertEqual(t["--p-sr"], ",".join(str(int(sig[i:i + 2], 16)) for i in (1, 3, 5)), id_)


class Choix(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.config = Path(d.name) / "dashboard.json"
        p = mock.patch.object(couleurs, "CONFIG", self.config)
        p.start()
        self.addCleanup(p.stop)

    def test_vert_sans_fichier_ou_fichier_abime(self):
        self.assertEqual(couleurs.couleur(), "vert")
        for texte in ("{", "[]", '{"couleur": "kaki"}', '{"couleur": ["violet"]}'):
            self.config.write_text(texte, encoding="utf-8")
            self.assertEqual(couleurs.couleur(), "vert", texte)

    def test_choisie_dans_les_reglages(self):
        e = reglages.changer("dashboard.couleur", "violet")
        r = next(r for r in e["reglages"] if r["cle"] == "dashboard.couleur")
        self.assertEqual((r["valeur"], r["format"], len(r["choix"])), ("violet", "palette", 10))
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8")), {"couleur": "violet"})
        with self.assertRaises(ValueError):
            reglages.changer("dashboard.couleur", "kaki")

    def test_ecrite_sur_la_page(self):
        self.config.write_text('{"couleur": "violet"}', encoding="utf-8")
        page = couleurs.habiller(ui_assemble.page())
        self.assertEqual(page.count('</head><body data-couleur="violet">'), 1)

    def test_le_boitier_suit_sauf_en_vert(self):
        couleurs._boitier.update(t=None, couleur=None, tons=couleurs.BOITIER_VERT)
        self.addCleanup(couleurs._boitier.update, t=None, couleur=None, tons=couleurs.BOITIER_VERT)
        self.assertEqual(couleurs.boitier(10), couleurs.BOITIER_VERT)
        self.config.write_text('{"couleur": "violet"}', encoding="utf-8")
        self.assertEqual(couleurs.boitier(10.5), couleurs.BOITIER_VERT)             # relu une fois par seconde au plus
        t = couleurs.boitier(11.5)
        self.assertEqual(set(t), set(couleurs.BOITIER_VERT))
        self.assertEqual((t["sig"], t["viz1"], t["viz2"]), ((176, 97, 255), (138, 91, 255), (176, 97, 255)))
        with mock.patch.object(couleurs, "PALETTES", self.config.with_name("rien.css")):
            self.config.write_text('{"couleur": "or"}', encoding="utf-8")
            self.assertEqual(couleurs.boitier(13), couleurs.BOITIER_VERT)


if __name__ == "__main__":
    unittest.main()
