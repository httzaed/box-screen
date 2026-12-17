"""Tests de phospho_page.py : la page /phospho, ses polices et le dessin envoyé par le dashboard.

Lancer : python3 -m unittest test_phospho_page
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phospho_page

DESSIN = b'<svg width="300" height="386" viewBox="-10 -30 420 540" xmlns="http://www.w3.org/2000/svg"><g data-face="neutre"/></svg>'


class PageTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.dir = Path(self.d.name)
        phospho_page._cache.update(cle=None, css="")

    def test_page_absente(self):
        with mock.patch.object(phospho_page, "PAGE", self.dir / "absente.html"):
            self.assertIsNone(phospho_page.page())

    def test_polices_reprises_du_dashboard(self):
        page = self.dir / "page.html"
        page.write_text("<style>/*POLICES*/ body{}</style> cœur", encoding="utf-8")
        dash = self.dir / "dash.html"
        dash.write_text("@font-face{font-family:'Oxanium';src:url(a)}\n@font-face{font-family:'Box Terminal';src:local('Consolas')}"
                        "\n@font-face{font-family:'JetBrains Mono';src:url(b)}", encoding="utf-8")
        with mock.patch.object(phospho_page, "PAGE", page), mock.patch.object(phospho_page, "DASHBOARD", dash):
            html = phospho_page.page()
        self.assertIn("font-family:'Oxanium'", html)
        self.assertIn("font-family:'JetBrains Mono'", html)
        self.assertNotIn("Box Terminal", html)
        self.assertNotIn("/*POLICES*/", html)
        self.assertIn("cœur", html)

    def test_sans_dashboard_la_page_reste_servie(self):
        page = self.dir / "page.html"
        page.write_text("<style>/*POLICES*/</style>", encoding="utf-8")
        with mock.patch.object(phospho_page, "PAGE", page), mock.patch.object(phospho_page, "DASHBOARD", self.dir / "non.html"):
            self.assertEqual(phospho_page.page(), "<style></style>")

    def test_la_page_connait_sa_version(self):
        v = phospho_page.version()
        self.assertRegex(v, r"^\w{12}$")
        self.assertIn(f"const PAGE_V = '{v}'", phospho_page.page())

    def test_la_vraie_page_est_entiere(self):
        # Les écritures croisées Windows / VM ont déjà coupé des fichiers : on vérifie la fin.
        if not phospho_page.PAGE.is_file():
            self.skipTest("phospho_page.html absent")
        brut = phospho_page.PAGE.read_bytes()
        self.assertNotIn(b"\x00", brut)
        self.assertTrue(brut.rstrip().endswith(b"</body></html>"))
        self.assertIn(b"/*POLICES*/", brut)


class DessinTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = mock.patch.object(phospho_page, "KIT_DIR", Path(self.d.name) / "phospho_kit")
        p.start()
        self.addCleanup(p.stop)

    def test_aller_retour(self):
        self.assertIsNone(phospho_page.kit_svg("normal"))
        phospho_page.save_svg("normal", DESSIN)
        self.assertEqual(phospho_page.kit_svg("normal"), DESSIN.decode())
        self.assertIsNone(phospho_page.kit_svg("valo"))

    def test_tenue_inconnue(self):
        with self.assertRaises(ValueError):
            phospho_page.save_svg("../x", DESSIN)
        self.assertIsNone(phospho_page.kit_svg("../normal"))

    def test_refuse_ce_qui_n_est_pas_un_dessin_propre(self):
        for data in (b"", b"<html></html>", b'<svg><script>alert(1)</script></svg>',
                     b'<svg onload="x()"></svg>', b'<svg><a href="javascript:x()"/></svg>', b"<svg>" + b" " * 2_000_001):
            with self.assertRaises(ValueError):
                phospho_page.save_svg("valo", data)
        self.assertIsNone(phospho_page.kit_svg("valo"))


class DirectTest(unittest.TestCase):
    """Le vrai Phospho en direct : la clé, puis les poses, et le flux pour la page."""

    def setUp(self):
        phospho_page._live.update(k=None, svg=None, vars="", p={}, seq=0, t=0.0)
        phospho_page._vu[0] = 0.0

    def poster(self, o):
        return phospho_page.live_post(json.dumps(o).encode())

    def test_personne_ne_regarde_au_debut(self):
        self.assertEqual(self.poster({"k": "a1", "svg": DESSIN.decode(), "vars": "--bx-s:#2bff88"}), {"watch": False})

    def test_pose_sans_cle_on_redemande_la_cle(self):
        self.assertTrue(self.poster({"k": "zz", "p": {}})["cle"])

    def test_refuse_les_poses_dangereuses(self):
        self.poster({"k": "a1", "svg": DESSIN.decode()})
        for p in ({"3": {"onclick": "x()"}}, {"3": {"href": "javascript:x()"}}, {"x": {}}, {"3": "rotate(3)"}):
            with self.assertRaises(ValueError):
                self.poster({"k": "a1", "p": p})
        with self.assertRaises(ValueError):
            self.poster({"k": "a2", "svg": "<svg onload=\"x()\"></svg>"})
        with self.assertRaises(ValueError):
            self.poster({"k": "a1", "p": {}, "vars": "--bx-s:red}</style><script>"})

    def test_le_flux_donne_la_cle_puis_les_poses(self):
        self.poster({"k": "a1", "svg": DESSIN.decode(), "vars": "--bx-s:#2bff88"})
        flux = phospho_page.live_messages(attente=0.05)
        m = next(flux)
        self.assertEqual((m["k"], m["svg"], m["p"], m["live"]), ("a1", DESSIN.decode(), {}, True))
        self.assertTrue(phospho_page.watching())          # la page écoute : le dashboard enverra chaque image
        self.assertTrue(self.poster({"k": "a1", "p": {"3": {"transform": "rotate(12 270 308)"}}, "vars": "--bx-s:#ff2b3f"})["watch"])
        m = next(flux)
        self.assertEqual(m, {"p": {"3": {"transform": "rotate(12 270 308)"}}, "vars": "--bx-s:#ff2b3f", "live": True})
        self.assertEqual(next(flux), {"live": True})       # rien de neuf : juste un signal
        self.poster({"k": "b2", "svg": DESSIN.decode()})    # nouvelle clé (dashboard rechargé)
        self.assertEqual(next(flux)["k"], "b2")

    def test_fige_quand_le_dashboard_se_tait(self):
        self.poster({"k": "a1", "svg": DESSIN.decode()})
        phospho_page._live["t"] -= phospho_page.LIVE_AGE + 1
        self.assertFalse(next(phospho_page.live_messages(attente=0.05))["live"])

    def test_rien_avant_la_cle(self):
        self.assertEqual(next(phospho_page.live_messages(attente=0.05)), {"live": False})


if __name__ == "__main__":
    unittest.main()
