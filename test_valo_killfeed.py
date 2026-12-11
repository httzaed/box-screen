import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import valo_killfeed as kf

FOND = (40, 44, 48)


def image():
    return np.full((kf.HAUTEUR, kf.LARGEUR, 3), FOND, dtype=np.uint8)


def texte(img, x, y0, largeur, haut=12, bas=22):
    """Un « nom » : des lettres blanches de 4 px séparées de 2 px."""
    for xx in range(x, x + largeur, 6):
        img[y0 + haut:y0 + bas + 1, xx:min(xx + 4, x + largeur)] = 255


def icone(img, x, y0, nom):
    m = kf.ICONES_FIXES[nom]
    zone = img[y0 + 5:y0 + 5 + m.shape[0], x:x + m.shape[1]]
    zone[m] = 255


def portrait_modele(nom):
    return np.asarray(Image.open(kf.PORTRAITS / f"{nom}.png").convert("RGB"))


def dessiner(img, case=0, tueur="allie", victime="ennemi", x=1780, nom_t=40, nom_v=36, arme=60,
             icones=("headshot",), moi=None, aide=False, p_tueur=None, p_victime=None):
    """Une ligne du kill feed comme le jeu la dessine (couleurs exactes, formes blanches)."""
    y0 = kf.Y0 + case * kf.PAS
    ct = kf.VERT if tueur == "allie" else kf.ROUGE
    cv = kf.VERT if victime == "allie" else kf.ROUGE
    gauche = x - 8 - 34 * len(icones) - 12 - arme - 20 - nom_t - kf.NOM_APRES_BORD
    img[y0:y0 + kf.HAUT, gauche - 1:x] = ct
    img[y0:y0 + kf.HAUT, x:kf.DROITE + 1] = cv
    if p_tueur is not None:
        img[y0:y0 + p_tueur.shape[0], gauche - 1:gauche - 1 + p_tueur.shape[1]] = p_tueur
    if p_victime is not None:
        v = p_victime[:, ::-1]
        img[y0:y0 + v.shape[0], kf.DROITE + 1 - v.shape[1]:kf.DROITE + 1] = v
    texte(img, gauche + kf.NOM_APRES_BORD, y0, nom_t)
    xa = gauche + kf.NOM_APRES_BORD + nom_t + 20
    img[y0 + 8:y0 + 27, xa:xa + arme] = 255
    xi = xa + arme + 22
    for n in icones:
        icone(img, xi, y0, n)
        xi += 34
    texte(img, x + 10, y0, nom_v)
    if moi == "tueur":
        img[y0 - 2:y0 + kf.HAUT + 2, gauche - 3:gauche] = kf.JAUNE
        img[y0 - 2:y0, gauche - 3:gauche + 60] = kf.JAUNE
        img[y0 + kf.HAUT:y0 + kf.HAUT + 2, gauche - 3:gauche + 60] = kf.JAUNE
    if moi == "victime":
        img[y0 - 2:y0 + kf.HAUT + 2, kf.DROITE:kf.DROITE + 3] = kf.JAUNE
        img[y0 - 2:y0, kf.DROITE - 60:kf.DROITE + 3] = kf.JAUNE
        img[y0 + kf.HAUT:y0 + kf.HAUT + 2, kf.DROITE - 60:kf.DROITE + 3] = kf.JAUNE
    if aide:
        img[y0 + 4:y0 + 30, gauche - 40:gauche - 37] = kf.JAUNE
        img[y0 + 4:y0 + 7, gauche - 40:gauche - 14] = kf.JAUNE
    return gauche


class Lecture(unittest.TestCase):
    def test_une_ligne(self):
        img = image()
        gauche = dessiner(img, case=1, tueur="ennemi", victime="allie", icones=("headshot", "mur"))
        l = kf.ligne(img, 1)
        self.assertIsNotNone(l)
        self.assertEqual((l["tueur"], l["victime"]), ("ennemi", "allie"))
        self.assertEqual(l["gauche"], gauche)
        self.assertTrue(l["headshot"] and l["mur"])
        self.assertEqual(l["arme_forme"], [60, 19])
        self.assertIsNone(l["moi"])
        self.assertFalse(l["aide"])

    def test_cases_vides(self):
        self.assertEqual(kf.Lecteur(apprendre=False).lire(image(), now=0), [])
        img = image()
        dessiner(img, case=3)
        self.assertEqual([l["case"] for l in kf.Lecteur(apprendre=False).lire(img, now=0)], [3])

    def test_toi_tueur_victime_aide(self):
        img = image()
        dessiner(img, case=0, moi="tueur", icones=())
        dessiner(img, case=1, tueur="ennemi", victime="allie", moi="victime")
        dessiner(img, case=2, aide=True)
        l = kf.Lecteur(apprendre=False).lire(img, now=0)
        self.assertEqual([x["moi"] for x in l], ["tueur", "victime", None])
        self.assertEqual([x["aide"] for x in l], [False, False, True])
        self.assertFalse(l[0]["headshot"])

    def test_forme_collee_a_la_pointe(self):
        img = image()
        dessiner(img, case=0)
        y0 = kf.Y0
        img[y0 + 10:y0 + 20, 1600:1790] = 255          # un graphique par-dessus la ligne
        self.assertIsNone(kf.ligne(img, 0))

    def test_autre_resolution(self):
        self.assertEqual(kf.Lecteur(apprendre=False).lire(np.zeros((1440, 2560, 3), np.uint8)), [])

    def test_petite_arme_pas_une_icone(self):
        img = image()
        dessiner(img, case=0, arme=21, icones=())
        l = kf.ligne(img, 0)
        self.assertEqual(l["arme_forme"][0], 21)
        self.assertFalse(l["headshot"])


class Agents(unittest.TestCase):
    def test_portraits_de_depart(self):
        img = image()
        dessiner(img, case=0, tueur="ennemi", victime="allie",
                 p_tueur=portrait_modele("jett_ennemi"), p_victime=portrait_modele("sage_allie"))
        l = kf.Lecteur(apprendre=False).lire(img, agents=(["sage", "viper", "omen", "sova", "kay-o"],
                                                         ["jett", "raze", "cypher", "breach", "neon"]), now=0)[0]
        self.assertEqual((l["agent_tueur"], l["agent_victime"]), ("jett", "sage"))

    def test_sans_liste_du_client(self):
        img = image()
        dessiner(img, case=0, p_tueur=portrait_modele("viper_allie"), p_victime=portrait_modele("chamber_ennemi"))
        l = kf.Lecteur(apprendre=False).lire(img, now=0)[0]
        self.assertEqual((l["agent_tueur"], l["agent_victime"]), ("viper", "chamber"))

    def test_apprend_le_seul_agent_sans_modele(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for n in ("jett", "raze", "cypher", "breach"):
                shutil.copy(kf.PORTRAITS / f"{n}_ennemi.png", tmp)
            lect = kf.Lecteur(modeles=kf.Modeles(tmp, tmp / "icones"))
            inconnu = (np.indices((34, 64)).sum(0)[..., None] * [7, 3, 5] % 256).astype(np.uint8)
            agents = (["sage", "viper", "omen", "sova", "kay-o"], ["jett", "raze", "cypher", "breach", "hush"])
            for case in (0, 1):
                img = image()
                dessiner(img, case=case, tueur="ennemi", victime="allie", p_tueur=inconnu)
                l = lect.lire(img, agents=agents, now=case)[0]
                self.assertEqual(l["agent_tueur"], "hush")
            appris = sorted(p.name for p in (tmp / "appris").iterdir())
            self.assertEqual(len(appris), 1)
            self.assertTrue(appris[0].startswith("hush_ennemi_") and appris[0].endswith("_ok.png"))
            # Confirmé : le portrait sert maintenant de modèle, même sans la liste du client
            lect2 = kf.Lecteur(modeles=kf.Modeles(tmp, tmp / "icones"), apprendre=False)
            img = image()
            dessiner(img, case=2, tueur="ennemi", victime="allie", p_tueur=inconnu)
            self.assertEqual(lect2.lire(img, now=0)[0]["agent_tueur"], "hush")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_ton_agent_sur_tes_lignes(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            lect = kf.Lecteur(modeles=kf.Modeles(tmp, tmp / "icones"))
            img = image()
            dessiner(img, case=0, moi="tueur", p_tueur=portrait_modele("neon_allie"))
            self.assertEqual(lect.lire(img, moi="reyna", now=0)[0]["agent_tueur"], "reyna")
            self.assertTrue(any(p.name.startswith("reyna_allie_") for p in (tmp / "appris").iterdir()))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class Armes(unittest.TestCase):
    def test_icone_la_plus_proche(self):
        vandal = np.zeros((40, 140), bool)
        vandal[5:35, 0:140] = True
        vandal[20:40, 30:60] = False
        sheriff = np.zeros((44, 90), bool)
        sheriff[0:20, :] = True
        sheriff[20:44, 0:30] = True
        armes = [("Vandal", vandal), ("Sheriff", sheriff)]
        lu = kf._redim(sheriff, 45, 22)
        self.assertEqual(kf.arme(lu, armes), "Sheriff")
        self.assertIsNone(kf.arme(np.ones((10, 80), bool), armes))
        self.assertIsNone(kf.arme(lu, []))


def L(case, tueur="allie", victime="ennemi", moi=None, hs=False, nt=0, nv=1, x=1780, at=None, av=None):
    """Une ligne lue, sans image : les noms sont des formes différentes selon nt / nv."""
    def nom(n):
        m = np.zeros((11, 30), bool)
        m[:, (n * 7) % 30:(n * 7) % 30 + 5] = True
        m[0, :] = True
        return m
    return {"case": case, "x": x, "gauche": 1500, "tueur": tueur, "victime": victime, "moi": moi, "aide": False,
            "headshot": hs, "mur": False, "icones": 0, "arme_forme": [60, 20], "arme": "Vandal",
            "agent_tueur": at, "agent_victime": av, "_nom_t": nom(nt), "_nom_v": nom(nv)}


class SuiviPartie(unittest.TestCase):
    def test_confirmee_apres_deux_lectures(self):
        s = kf.Suivi()
        l = L(0)
        self.assertEqual(s.maj([l], 10.0, 1, "m"), [])
        ev = s.maj([l], 10.5, 1, "m")
        self.assertEqual(len(ev), 1)
        self.assertEqual(s.maj([l], 11.0, 1, "m"), [])           # déjà comptée
        self.assertTrue(ev[0]["premier"])
        self.assertEqual((ev[0]["j_tueur"], ev[0]["j_victime"]), ("a1", "e1"))

    def test_une_lecture_isolee_ne_compte_pas(self):
        s = kf.Suivi()
        self.assertEqual(s.maj([L(0)], 10.0, 1, "m"), [])
        self.assertEqual(s.maj([], 10.5, 1, "m"), [])
        self.assertEqual(s.maj([L(0)], 15.0, 1, "m"), [])          # trop tard pour la confirmer

    def test_meme_joueur_par_son_nom(self):
        s = kf.Suivi()
        a = s.joueur("allie", L(0, nt=3)["_nom_t"])
        self.assertIs(s.joueur("allie", L(0, nt=3)["_nom_t"]), a)
        self.assertIsNot(s.joueur("allie", L(0, nt=4)["_nom_t"]), a)
        self.assertIsNot(s.joueur("ennemi", L(0, nt=3)["_nom_t"]), a)   # même nom, autre équipe

    def _deux(self, s, lignes, t, manche=1):
        s.maj(lignes, t, manche, "m")
        return s.maj(lignes, t + 0.5, manche, "m")

    def test_serie_et_hs(self):
        s = kf.Suivi()
        evs = []
        for i in range(5):
            evs += self._deux(s, [L(i, moi="tueur", hs=True, nt=0, nv=i + 1)], 10.0 + 2 * i)
        self.assertEqual([e["serie"] for e in evs], [1, 2, 3, 4, 5])
        self.assertEqual([e["hs_serie"] for e in evs], [1, 2, 3, 4, 5])
        ev = self._deux(s, [L(5, moi="tueur", nv=1, x=1700)], 30.0, manche=2)[0]
        self.assertEqual((ev["serie"], ev["hs_serie"], ev["fois"], ev["premier"]), (1, 0, 2, True))

    def test_venge_par_un_allie(self):
        s = kf.Suivi()
        self._deux(s, [L(0, tueur="ennemi", victime="allie", moi="victime", nt=5, nv=0)], 10.0)
        ev = self._deux(s, [L(1, tueur="allie", victime="ennemi", nt=2, nv=5, at="sage")], 12.0)[0]
        self.assertEqual(ev["me_venge"], {"agent": "sage", "s": 2.0})
        ev = self._deux(s, [L(2, tueur="ennemi", victime="allie", moi="victime", nt=5, nv=0)], 30.0, manche=2)[0]
        self.assertEqual(ev["fois"], 2)                          # le même t'a tué deux fois
        ev = self._deux(s, [L(3, tueur="allie", victime="ennemi", nt=2, nv=5)], 40.0, manche=2)[0]
        self.assertNotIn("me_venge", ev)                         # 10 s après : trop tard

    def test_tu_venges_un_allie(self):
        s = kf.Suivi()
        self._deux(s, [L(0, tueur="ennemi", victime="allie", nt=7, nv=3, av="omen")], 10.0)
        ev = self._deux(s, [L(1, moi="tueur", nt=0, nv=7)], 11.5)[0]
        self.assertEqual(ev["venge"], {"agent": "omen", "s": 1.5})

    def test_nouvelle_partie(self):
        s = kf.Suivi()
        self._deux(s, [L(0, moi="tueur")], 10.0)
        ev = self._deux(s, [L(0, moi="tueur")], 11.0)
        self.assertEqual(ev, [])                                 # la même ligne
        s.maj([L(0, moi="tueur")], 20.0, 1, "m2")
        ev = s.maj([L(0, moi="tueur")], 20.5, 1, "m2")
        self.assertEqual((len(ev), ev[0]["serie"], ev[0]["j_tueur"]), (1, 1, "a1"))


if __name__ == "__main__":
    unittest.main()
