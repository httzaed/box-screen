"""Rythme prévu (rythme_prevu.py) et la lumière des parties (led_fans.lumiere_structure).
Lancer : python3 -m unittest test_rythme_prevu"""
import random
import sys
import types
import unittest
from unittest.mock import patch

import rythme_prevu
from rythme_prevu import Calage, LATENCE

T0 = 1000.0             # l'horloge monotonic quand le morceau commence
ERREUR = 0.2            # le lecteur annonce 200 ms de plus que la vérité


def analyse():
    # 120 BPM, kicks irréguliers dans la mesure (0, 0,75 et 1 s) : un seul calage possible
    kicks = sorted(b * 2 + d for b in range(60) for d in (0.0, 0.75, 1.0))
    return {"tempo": 120.0, "duree": 120.0, "kicks": kicks, "caisses": [b * 2 + 0.5 for b in range(60)],
            "charleys": [i * 0.25 for i in range(480)], "temps": [i * 0.5 for i in range(240)],
            "mesures": [b * 2.0 for b in range(60)], "energie": [0.5] * 120,
            "parties": [{"debut": 0.0, "fin": 16.0, "lettre": "A", "nom": "intro", "energie": 0.3},
                        {"debut": 16.0, "fin": 48.0, "lettre": "B", "nom": "refrain", "energie": 0.8},
                        {"debut": 48.0, "fin": 64.0, "lettre": "C", "nom": "couplet", "energie": 0.5},
                        {"debut": 64.0, "fin": 120.0, "lettre": "B", "nom": "refrain", "energie": 0.8}],
            "drops": [{"t": 64.0, "force": 0.3}], "montees": [[56.0, 64.0]], "coupures": [[40.0, 41.0]]}


def caler(cal, jusqu_a=20.0, seed=0):
    """Fait jouer le morceau de 0 à jusqu_a : le lecteur toutes les 0,5 s, chaque kick entendu."""
    r = random.Random(seed)
    for i in range(int(jusqu_a * 2)):
        s = i * 0.5
        cal.lecteur(s + ERREUR + r.uniform(-0.03, 0.03), T0 + s)
    for k in cal.kicks:
        if k > jusqu_a:
            break
        cal.kick_entendu(T0 + k + LATENCE + r.uniform(-0.01, 0.01))


class Horloge(unittest.TestCase):
    def test_cale_sur_les_kicks(self):
        cal = Calage(analyse())
        self.assertFalse(cal.cale())
        caler(cal)
        self.assertTrue(cal.cale())
        self.assertAlmostEqual(cal.morceau(T0 + 30.0), 30.0, delta=0.02)
        self.assertAlmostEqual(cal.instant(30.0), T0 + 30.0, delta=0.02)

    def test_pas_cale_trop_tot(self):
        cal = Calage(analyse())
        caler(cal, jusqu_a=2.0)
        self.assertFalse(cal.cale())

    def test_autre_version_jamais_calee(self):
        cal = Calage(analyse())
        r = random.Random(3)
        for i in range(40):
            cal.lecteur(i * 0.5, T0 + i * 0.5)
        for _ in range(40):
            cal.kick_entendu(T0 + r.uniform(0, 20))
        self.assertFalse(cal.cale())

    def test_saut_dans_la_lecture(self):
        cal = Calage(analyse())
        caler(cal)
        self.assertTrue(cal.cale())
        cal.lecteur(90.0, T0 + 21.0)               # Hedi avance le morceau
        self.assertFalse(cal.cale())
        self.assertAlmostEqual(cal.morceau(T0 + 21.0), 90.0, delta=0.01)

    def test_mesure_et_temps(self):
        cal = Calage(analyse())
        self.assertEqual(cal.temps_a(2.1), (4, 2.0))       # début de mesure : n % 4 == 0
        p, d = cal.phase(2.25)
        self.assertAlmostEqual(p, 0.5)
        self.assertAlmostEqual(d, 0.5)


class Moment(unittest.TestCase):
    def test_parties_montee_drop_coupure(self):
        cal = Calage(analyse())
        m = cal.moment(20.0)
        self.assertEqual((m["partie"], m["lettre"], m["rang"]), ("refrain", "B", 0))
        self.assertIsNone(m["montee"])
        self.assertEqual(m["drop_dans"], 44.0)
        self.assertEqual(cal.moment(70.0)["rang"], 1)               # deuxième refrain
        self.assertAlmostEqual(cal.moment(60.0)["montee"], 0.5)
        self.assertTrue(cal.moment(40.5)["coupure"])
        self.assertEqual(cal.moment(63.9)["drops_passes"], 0)
        self.assertEqual(cal.moment(64.0)["drops_passes"], 1)


class Fil(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(rythme_prevu._etat, {"cle": None, "calage": None, "kick_seq": None,
                                                          "cherche_a": 0.0}))
        self.a = analyse()
        self.t = [T0]
        self.kick = [None]
        self.enterContext(patch.object(rythme_prevu.time, "monotonic", lambda: self.t[0]))

    def jouer(self, jusqu_a):
        seq = 0
        kicks = iter(self.a["kicks"])
        prochain = next(kicks)
        s = 0.0
        while s < jusqu_a:
            self.t[0] = T0 + s
            if s >= prochain + LATENCE:
                seq += 1
                self.kick[0] = (T0 + prochain + LATENCE, seq, 1.0)
                prochain = next(kicks)
            rythme_prevu.tour(lire=lambda: ("a|b", None, self.t[0] - T0 + ERREUR, self.t[0]),
                              chercher=lambda cle, vid: self.a, kick=lambda: self.kick[0])
            s += 0.05

    def test_actif_puis_coups_et_temps(self):
        self.assertFalse(rythme_prevu.actif())
        self.jouer(20.0)
        self.assertTrue(rythme_prevu.actif())
        # Pile sur un kick prévu (en tenant compte de l'avance des LED) : niveau plein
        niv = rythme_prevu.niveaux(0.1, now=T0 + 20.75 - rythme_prevu.AVANCE_LED + 0.001)
        self.assertGreater(niv["kick"], 0.7)
        niv = rythme_prevu.niveaux(0.1, now=T0 + 21.5 - rythme_prevu.AVANCE_LED)   # loin d'un kick
        self.assertLess(niv["kick"], 0.05)
        ts, n = rythme_prevu.temps(now=T0 + 20.1)
        self.assertEqual(n, 40)
        self.assertAlmostEqual(ts, T0 + 20.0, delta=0.02)
        page = rythme_prevu.pour_la_page(now=T0 + 20.1)
        self.assertEqual((page["ok"], page["partie"], page["cle"]), (True, "refrain", "a|b"))

    def test_sans_analyse_rien(self):
        rythme_prevu.tour(lire=lambda: ("x|y", None, 10.0, T0), chercher=lambda c, v: None, kick=lambda: None)
        self.assertIsNone(rythme_prevu.niveaux(0.1))
        self.assertIsNone(rythme_prevu.temps())
        self.assertEqual(rythme_prevu.pour_la_page(), {"ok": False})

    def test_pause_remet_a_zero(self):
        self.jouer(20.0)
        rythme_prevu.tour(lire=lambda: None, chercher=lambda c, v: self.a, kick=lambda: None)
        self.assertFalse(rythme_prevu.actif())


class Lumiere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        faux = types.ModuleType("openrgb")
        faux.utils = types.ModuleType("openrgb.utils")
        faux.utils.RGBColor = lambda r, g, b: (r, g, b)
        with patch.dict(sys.modules, {"openrgb": faux, "openrgb.utils": faux.utils}):
            import led_fans
        cls.led = led_fans

    def test_parties(self):
        f = self.led.lumiere_structure
        self.assertEqual(f(None, None), (1.0, False))
        self.assertEqual(f({"coupure": True, "montee": None, "partie": "refrain"}, None), (0.0, False))
        self.assertEqual(f({"coupure": False, "montee": None, "partie": "refrain"}, None), (1.0, True))
        self.assertEqual(f({"coupure": False, "montee": None, "partie": "couplet"}, None), (0.75, False))

    def test_montee_clignote_de_plus_en_plus_vite(self):
        f = self.led.lumiere_structure
        debut = {"coupure": False, "montee": 0.2, "partie": "couplet"}
        fin = {"coupure": False, "montee": 0.9, "partie": "couplet"}
        self.assertGreater(f(debut, (0.0, 0.5))[0], f(debut, (0.5, 0.5))[0])      # flash sur le temps
        self.assertGreater(f(fin, (0.25, 0.5))[0], f(fin, (0.125, 0.5))[0])      # en fin de montée : par quart
        self.assertLess(f(debut, (0.0, 0.5))[0], f(fin, (0.0, 0.5))[0])           # et de plus en plus fort


if __name__ == "__main__":
    unittest.main()
