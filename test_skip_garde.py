"""Skip monte la garde (skip_garde.py) : le journal de Windows Defender, les états, les phrases.
Lancer : python3 -m unittest test_skip_garde
Jamais le vrai journal ni le vrai Defender ici : lignes fabriquées, vérification fausse."""
import unittest
from unittest import mock

import skip_garde as sg

T = 1_800_000_000.0


def xml(n, i, **data):
    d = "".join(f'<Data Name="{k.replace("_", " ")}">{v}</Data>' for k, v in data.items())
    return (f'<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><Provider Name="x"/>'
            f'<EventID>{i}</EventID><EventRecordID>{n}</EventRecordID></System><EventData>{d}</EventData></Event>')


def ligne(i, n=1, **data):
    return {"n": n, "id": i, "data": {k.replace("_", " "): v for k, v in data.items()}}


class Base(unittest.TestCase):
    def setUp(self):
        self.vus = []
        self.dits = []
        for nom, v in {"_e": sg._neuf(), "_dernier": None, "_diffuser": lambda t, d: self.vus.append((t, d)),
                       "_en_partie": lambda: False, "parler": self.parler}.items():
            p = mock.patch.object(sg, nom, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("builtins.print")
        p.start()
        self.addCleanup(p.stop)

    def parler(self):
        self.dits += [s for s, _ in sg._e["a_dire"]]
        sg._e["a_dire"].clear()

    def tour(self, now, *lignes, marche=True):
        if sg._dernier is None:
            sg._dernier = 0
        return sg.tour(now, lambda apres=None: list(lignes), lambda: marche)


class Journal(Base):
    def test_decoder(self):
        t = xml(8, 1001, Scan_ID="{A}") + "\r\n" + xml(7, 1000, Scan_ID="{A}") + "<Event>casse</Event>"
        r = sg.decoder(t)
        self.assertEqual([(x["n"], x["id"], x["data"]["Scan ID"]) for x in r], [(7, 1000, "{A}"), (8, 1001, "{A}")])
        self.assertEqual(sg.decoder(""), [])
        self.assertEqual(sg.decoder(xml(3, 1116, Path="a&#x1;b"))[0]["data"]["Path"], "ab")

    def test_texte(self):
        self.assertEqual(sg._texte("é<".encode("utf-16-le")), "é<")
        self.assertEqual(sg._texte(b"\xff\xfe" + "é".encode("utf-16-le")), "é")
        self.assertEqual(sg._texte("é".encode()), "é")
        self.assertEqual(sg._texte(b"\xe9"), "é")

    def test_lire_ne_demande_que_les_lignes_utiles(self):
        with mock.patch.object(sg, "_commande", return_value=b"") as c:
            self.assertEqual(sg.lire(42), [])
            q = c.call_args[0][0]
            self.assertTrue(any("EventRecordID>42" in a and "EventID=1116" in a for a in q))
            c.return_value = None
            self.assertIsNone(sg.lire(42))

    def test_fichier_sans_son_chemin(self):
        f = lambda p: sg.fichier({"Path": p})
        self.assertEqual(f(r"file:_C:\Users\tour\Downloads\setup.exe"), "setup.exe")
        self.assertEqual(f(r"containerfile:_C:\a\b.zip; file:_C:\a\b.zip->c.exe"), "b.zip")
        self.assertEqual(f("regkey:_HKLM\\x"), "un fichier")
        self.assertEqual(f(""), "un fichier")
        self.assertLessEqual(len(f("file:_C:\\" + "a" * 90 + ".exe")), 40)

    def test_premiere_lecture_ne_rejoue_rien(self):
        self.assertTrue(sg.tour(T, lambda apres=None: [ligne(1116, 500, Detection_ID="{D}")], lambda: True))
        self.assertEqual(sg._dernier, 500)
        self.assertEqual((self.vus, self.dits), ([], []))

    def test_windows_ne_repond_pas(self):
        self.assertFalse(sg.tour(T, lambda apres=None: None, lambda: True))
        self.assertIsNone(sg._dernier)


class Etats(Base):
    def test_analyse_propre_et_muette(self):
        self.tour(T, ligne(1000, 1, Scan_ID="{A}"))
        self.assertEqual(sg.etat()["etat"], "analyse")
        self.tour(T + 60, ligne(1001, 2, Scan_ID="{A}"))
        self.assertEqual((sg.etat()["etat"], sg.etat()["fin"]), ("calme", "propre"))
        self.assertEqual([d["etat"] for _, d in self.vus], ["analyse", "calme"])
        self.assertEqual(self.dits, [])

    def test_analyse_arretee_ou_oubliee(self):
        self.tour(T, ligne(1000, 1, Scan_ID="{A}"), ligne(1000, 2, Scan_ID="{B}"))
        self.tour(T, ligne(1002, 3, Scan_ID="{A}"))
        self.assertEqual(sg.etat()["etat"], "analyse")
        self.tour(T, ligne(1002, 4, Scan_ID="{B}"))
        self.assertEqual(sg.etat()["fin"], "arret")
        self.tour(T, ligne(1000, 5, Scan_ID="{C}"))
        self.tour(T + sg.ANALYSE_MAX + 1)
        self.assertEqual(sg.etat()["etat"], "calme")

    def test_menace_reglee_tout_de_suite_reste_montree(self):
        self.tour(T, ligne(1116, 1, Detection_ID="{D}", Path="file:_C:\\x.exe"),
                  ligne(1117, 2, Detection_ID="{D}", Action_ID="2", Error_Code="0x00000000"))
        self.assertEqual(sg.etat()["etat"], "menace")
        self.tour(T + 5)
        self.assertEqual(sg.etat()["etat"], "menace")
        self.tour(T + sg.SCENE)
        self.assertEqual((sg.etat()["etat"], sg.etat()["fin"]), ("calme", "regle"))
        self.assertEqual(self.dits, ["menace", "quarantaine"])

    def test_menace_pas_reglee(self):
        for k, l in enumerate((ligne(1118, 2, Detection_ID="{D}"),
                               ligne(1117, 2, Detection_ID="{D}", Action_ID="9", Error_Code="0x00000000"),
                               ligne(1117, 2, Detection_ID="{D}", Action_ID="2", Error_Code="0x80070005"))):
            with self.subTest(k):
                sg._e.clear()
                sg._e.update(sg._neuf())
                self.dits.clear()
                self.tour(T, ligne(1116, 1, Detection_ID="{D}"))
                self.tour(T + 5, l)
                self.tour(T + 3600, l)
                self.assertEqual(sg.etat()["etat"], "menace")
                self.assertEqual(self.dits, ["menace", "echec"])

    def test_plusieurs_menaces_une_phrase(self):
        self.tour(T, *[ligne(1116, n, Detection_ID=f"{{{n}}}") for n in range(1, 6)])
        self.assertEqual(self.dits, ["menace"])

    def test_protection_coupee(self):
        self.tour(T, ligne(5001, 1))
        self.assertEqual(sg.etat()["etat"], "calme", "une coupure courte ne compte pas")
        self.tour(T + sg.GRACE, marche=False)
        self.assertEqual(sg.etat()["etat"], "garde")
        self.tour(T + sg.GRACE + 5, ligne(5000, 2))
        self.assertEqual(sg.etat()["etat"], "calme")
        self.assertEqual(self.dits, ["coupee", "revenue"])

    def test_protection_revenue_sans_ligne_dans_le_journal(self):
        self.tour(T, ligne(5001, 1))
        self.tour(T + sg.GRACE, marche=True)
        self.assertEqual((sg.etat()["etat"], self.dits), ("calme", []))
        self.tour(T, ligne(5001, 2))
        self.tour(T + sg.GRACE, marche=False)
        self.tour(T + sg.GRACE + sg.REVERIFIE, marche=True)
        self.assertEqual((sg.etat()["etat"], self.dits), ("calme", ["coupee", "revenue"]))

    def test_deja_coupee_au_lancement(self):
        sg.tour(T, lambda apres=None: [], lambda: False)
        self.assertEqual(sg.etat()["etat"], "garde")

    def test_clic(self):
        self.assertEqual(sg.vu(), {"ok": False})
        with mock.patch.object(sg.os, "startfile", create=True) as ouvre:
            self.tour(T, ligne(1116, 1, Detection_ID="{D}"))
            self.assertTrue(sg.vu()["ok"])
            ouvre.assert_called_once()
            self.assertEqual((sg.etat()["etat"], sg.etat()["fin"]), ("calme", "vu"))
            sg._e["garde"] = True
            sg.vu()
            sg.publier()
            self.assertEqual(sg.etat()["etat"], "garde", "un clic ne rallume pas la protection")
            sg._e["essai"] = "menace"
            sg.publier()
            sg.vu()
            self.assertEqual(ouvre.call_count, 2, "un essai n'ouvre rien")

    def test_essai(self):
        fils = []
        with mock.patch.object(sg.threading, "Thread", lambda target, **k: mock.Mock(start=lambda: fils.append(target))), \
                mock.patch.object(sg, "SCENES", {"tout": (("analyse", 0, None), ("menace", 0, "essai"))}):
            self.assertFalse(sg.essai("nimporte")["ok"])
            self.assertTrue(sg.essai()["ok"])
            fils[0]()
        self.assertEqual([d["etat"] for _, d in self.vus], ["analyse", "menace", "calme"])
        self.assertEqual(self.dits, ["essai", "essai_regle"])
        self.assertTrue(self.vus[1][1]["essai"] and not self.vus[2][1]["essai"])


class Telechargements(Base):
    def setUp(self):
        super().setUp()
        self.disque = {"C:/vieux.zip": 10}
        self.lache = True

    def coup(self, now=T):
        sg.guetter(now, lambda: dict(self.disque), lambda p: self.lache)

    def test_ce_qui_est_deja_la_ne_compte_pas(self):
        self.coup()
        self.coup()
        self.assertEqual(sg._e["file"], [])

    def test_un_fichier_entier_une_seule_fois(self):
        self.coup()
        self.disque["C:/a.exe"] = 0
        self.coup()
        self.coup()
        self.assertEqual(sg._e["file"], [], "vide : le navigateur vient de poser le nom")
        self.disque["C:/a.exe"] = 50
        self.coup()
        self.disque["C:/a.exe"] = 90
        self.coup()
        self.assertEqual(sg._e["file"], [], "il grossit encore")
        self.lache = False
        self.coup()
        self.assertEqual(sg._e["file"], [], "pas encore lâché")
        self.lache = True
        for _ in range(3):
            self.coup()
        self.assertEqual(sg._e["file"], ["C:/a.exe"])

    def test_lecture_seule_et_retelecharge(self):
        self.coup()
        self.disque["C:/a.pdf"] = 5
        self.lache = False
        self.coup()
        self.coup(T + sg.FORCE)
        self.assertEqual(len(sg._e["file"]), 1)
        del self.disque["C:/a.pdf"]
        self.coup()
        self.disque["C:/a.pdf"] = 5
        self.lache = True
        self.coup()
        self.coup()
        self.assertEqual(len(sg._e["file"]), 2)

    def test_coupe_dans_le_toml(self):
        self.coup()
        self.disque["C:/a.exe"] = 5
        with mock.patch.object(sg, "_phrases", lambda: {"reglages": {"telechargements": False}}):
            self.coup()
            self.coup()
        self.coup()
        self.coup()
        self.assertEqual(sg._e["file"], [])

    def test_vrai_dossier(self):
        import tempfile
        from pathlib import Path
        import phospho_surveille as ps
        with tempfile.TemporaryDirectory() as d:
            for n in ("a.zip", "b.crdownload", "c.tmp", "desktop.ini"):
                (Path(d) / n).write_bytes(b"x")
            (Path(d) / "dossier").mkdir()
            with mock.patch.object(ps, "reglages", lambda: {"telechargement": {"dossiers": [d]}}):
                self.assertEqual([Path(p).name for p in sg.fichiers()], ["a.zip"])
        with mock.patch.object(ps, "reglages", lambda: {"telechargement": {"dossiers": [d]}}):
            self.assertIsNone(sg.fichiers())

    def test_extension(self):
        self.assertEqual([sg.extension(p) for p in ("a.final.PDF", "a", "a.troploong", "a.<b>")], ["pdf", "fichier", "fichier", "fichier"])

    def inspecte(self, *resultats, partie=None):
        faits = []
        suite = iter(resultats)
        with mock.patch.object(sg.os.path, "exists", lambda p: True), \
                mock.patch.object(sg, "analyser", lambda p, t: (faits.append(p), next(suite))[1]):
            if partie:
                with mock.patch.object(sg, "_en_partie", lambda: len(faits) >= partie - 1):
                    sg.inspecter(lambda s: None)
            else:
                sg.inspecter(lambda s: None)
        return faits

    def test_inspecter(self):
        sg._e["file"] = ["C:/a.zip", "C:/b.exe"]
        self.assertEqual(self.inspecte(True, True), ["C:/a.zip", "C:/b.exe"])
        self.assertEqual([(d["etat"], d["objet"]) for _, d in self.vus], [("analyse", "zip"), ("analyse", "exe"), ("calme", None)])
        self.assertEqual((sg.etat()["fin"], self.dits), ("propre", []))
        self.assertNotIn("a.zip", str(self.vus))
        self.assertFalse(sg._inspecte.locked())

    def test_une_partie_commence(self):
        sg._e["file"] = ["C:/a.zip", "C:/b.exe"]
        self.assertEqual(self.inspecte(True, True, partie=2), ["C:/a.zip"])
        self.assertEqual(sg._e["file"], ["C:/b.exe"])

    def test_louche_la_menace_passe_devant(self):
        sg._e["file"] = ["C:/a.exe"]
        with mock.patch.object(sg.os.path, "exists", lambda p: True), mock.patch.object(sg, "analyser", lambda p, t: False):
            sg.inspecter(lambda s: self.tour(T, ligne(1116, 1, Detection_ID="{D}")))
        self.assertEqual(sg.etat()["etat"], "menace")
        self.assertEqual(self.dits, ["menace"])

    def test_verifier_a_la_voix(self):
        import tempfile
        import phospho_surveille as ps
        for resultat, phrase in ((True, "verifie"), (None, "verifie_rate")):
            fils = []
            self.dits.clear()
            with tempfile.TemporaryDirectory() as d, mock.patch.object(ps, "reglages", lambda: {"telechargement": {"dossiers": [d]}}), \
                    mock.patch.object(sg, "MPCMD", d), mock.patch.object(sg, "analyser", lambda p, t: resultat), \
                    mock.patch.object(sg.threading, "Thread", lambda target, **k: mock.Mock(start=lambda: fils.append(target))):
                self.assertTrue(sg.verifier(lambda s: None)[0])
                self.assertEqual(sg.verifier()[0], False, "une à la fois")
                fils[0]()
            self.assertEqual(self.dits, [phrase])
            self.assertFalse(sg._inspecte.locked())
        with mock.patch.object(ps, "reglages", lambda: {}):
            self.assertFalse(sg.verifier()[0])

    def test_la_phrase_est_reconnue_meme_dite_a_skip(self):
        import phospho_reponses
        import skip_voix
        for t in ("Phospho, vérifie mes téléchargements", "Skip, vérifie mes téléchargements", "scanne le dossier de téléchargements s'il te plaît"):
            self.assertEqual(phospho_reponses.match(t)["nom"], "verifier_telechargements", t)
            self.assertIsNone(skip_voix.pour_skip(t), t)
        self.assertEqual(phospho_reponses.match("préviens-moi quand le téléchargement est fini")["nom"], "surveiller")
        self.assertIsNotNone(skip_voix.pour_skip("Skip, j'ai encore perdu"))


class Phrases(unittest.TestCase):
    def test_le_fichier_jamais_a_voix_haute_ni_devant_un_invite(self):
        for _ in range(20):
            bulle, voix = sg.composer("menace", {"fichier": "setup.exe"})
            self.assertIn("setup.exe", bulle)
            self.assertNotIn("setup.exe", voix)
            self.assertNotIn("{", voix)
            self.assertNotIn("setup.exe", sg.composer("menace", {"fichier": "setup.exe"}, invite=True)[0])

    def test_toutes_les_phrases_existent(self):
        textes = sg._phrases()
        for s in {"menace", "echec", "coupee", "revenue", "essai", "essai_regle", "essai_coupee", "regle", *sg.ACTIONS.values()}:
            self.assertTrue(textes.get(s), s)
        for s in ("verifie_debut", "verifie", "verifie_rate"):
            self.assertTrue(textes.get(s), s)
        for liste in textes.values():
            for p in (liste if isinstance(liste, list) else []):
                self.assertLess(len(p), 180)
                self.assertNotIn("\u2014", p)

    def test_en_partie_il_attend_et_ne_dit_que_le_dernier(self):
        dits = []
        voix = mock.Mock(announce=lambda t, humeur=None: dits.append(t))
        with mock.patch.object(sg, "_e", sg._neuf()), mock.patch.object(sg, "_invite", lambda: False), \
                mock.patch.dict("sys.modules", {"phospho_voice": voix, "phospho_memory": mock.Mock()}):
            sg._phrase("menace", fichier="x")
            sg._phrase("revenue")
            with mock.patch.object(sg, "_en_partie", lambda: True):
                sg.parler()
            self.assertEqual(dits, [])
            with mock.patch.object(sg, "_en_partie", lambda: False):
                sg.parler()
                sg.parler()
        self.assertEqual(dits, [sg._phrases()["revenue"][0]])


if __name__ == "__main__":
    unittest.main()
