"""Analyse de la structure sonore, le calcul (analyse_calcul.py). Il faut numpy, scipy et librosa
(atelier IA : .phospho-ia/Scripts/python.exe -m unittest test_analyse_calcul). Sans librosa, les tests sont sautés.

Le morceau d'essai est fabriqué ici : 120 BPM, do majeur, des parties connues (intro, couplet, refrain,
une coupure d'une mesure, une montée de 4 mesures puis un drop, une fin)."""
import unittest

try:
    import numpy as np
    import librosa  # noqa: F401
    from scipy.signal import butter, sosfilt
    PRET = True
except ImportError:
    PRET = False

SR = 22050
ACC = {"C": [261.6, 329.6, 392.0], "Am": [220, 261.6, 329.6], "F": [174.6, 220, 261.6],
       "G": [196, 246.9, 293.7], "Em": [164.8, 196, 246.9]}
PLAN = [("intro", 8, ["C", "Am"], {"amp": .06}),
        ("couplet", 8, ["C", "Am", "Em", "Am"], {"kick": 1, "snare": 1, "hats": 2, "bass": 1, "amp": .12}),
        ("refrain", 8, ["F", "G", "C", "C"], {"kick": 1, "snare": 1, "hats": 4, "bass": 1, "amp": .3}),
        ("coupure", 1, ["C"], {"silence": 1}),
        ("couplet", 8, ["C", "Am", "Em", "Am"], {"kick": 1, "snare": 1, "hats": 2, "bass": 1, "amp": .12}),
        ("montee", 4, ["G"], {"rise": 1, "amp": .08}),
        ("refrain", 8, ["F", "G", "C", "C"], {"kick": 1, "snare": 1, "hats": 4, "bass": 1, "amp": .3}),
        ("fin", 4, ["C"], {"amp": .05})]


def fabriquer(plan=PLAN, bpm=120, seed=0):
    r = np.random.default_rng(seed)
    sn = butter(2, [180, 8000], btype="bandpass", fs=SR, output="sos")
    hh = butter(4, 6000, btype="highpass", fs=SR, output="sos")

    def note(f, d, amp):
        t = np.arange(int(d * SR)) / SR
        return amp * np.minimum(1, t * 50) * np.exp(-t * 1.5) * (np.sin(2 * np.pi * f * t) + .4 * np.sin(4 * np.pi * f * t))

    def kick():
        t = np.arange(int(.25 * SR)) / SR
        return .9 * np.sin(2 * np.pi * np.cumsum(120 * np.exp(-t * 20) + 45) / SR) * np.exp(-t * 12)

    def snare():
        t = np.arange(int(.2 * SR)) / SR
        return (.5 * sosfilt(sn, r.standard_normal(len(t))) + .3 * np.sin(2 * np.pi * 200 * t)) * np.exp(-t * 25)

    def hat():
        t = np.arange(int(.05 * SR)) / SR
        return .3 * sosfilt(hh, r.standard_normal(len(t))) * np.exp(-t * 80)

    b = 60 / bpm
    bar = 4 * b
    total = sum(p[1] for p in plan) * bar + 1
    pistes = {k: np.zeros(int(total * SR)) for k in ("drums", "bass", "other", "vocals")}

    def add(nom, x, t, g=1.0):
        buf = pistes[nom]
        i = int(round(t * SR))
        j = min(len(buf), i + len(x))
        buf[i:j] += g * x[:j - i]

    t = 0.0
    for _, bars, chords, o in plan:
        for k in range(bars):
            if o.get("silence"):
                t += bar
                continue
            c = ACC[chords[k % len(chords)]]
            for f in c:
                add("other", note(f, bar, o.get("amp", .15)), t)
            if o.get("bass"):
                add("bass", note(c[0] / 2, bar, .35), t)
            for q in range(4):
                tb = t + q * b
                if o.get("kick") and q in (0, 2):
                    add("drums", kick(), tb)
                if o.get("snare") and q in (1, 3):
                    add("drums", snare(), tb)
                for h in range(o.get("hats", 0)):
                    add("drums", hat(), tb + h * b / o["hats"])
                if o.get("rise"):
                    g = .3 + .7 * k / bars
                    add("drums", snare(), tb, g)
                    add("drums", snare(), tb + b / 2, g)
            t += bar
    mix = sum(pistes.values())
    m = np.abs(mix).max()
    return (mix / m).astype(np.float32), {k: (v / m).astype(np.float32) for k, v in pistes.items()}


@unittest.skipUnless(PRET, "numpy, scipy et librosa sont dans l'atelier IA")
class MorceauEssai(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import analyse_calcul
        cls.a = analyse_calcul
        mix, pistes = fabriquer()
        cls.r = analyse_calcul.analyser_audio(mix, pistes)

    def ecart_ms(self, heures, pas, lo, hi):
        x = np.array([h for h in heures if lo < h < hi])
        return 1000 * np.abs(x - np.round(x / pas) * pas).max(), len(x)

    def test_tempo_et_tonalite(self):
        self.assertAlmostEqual(self.r["tempo"], 120, delta=1)
        self.assertEqual(self.r["tonalite"], "do majeur")
        self.assertEqual(self.r["mode"], "majeur")

    def test_temps_a_la_milliseconde(self):
        ecart, n = self.ecart_ms(self.r["temps"], 0.5, 16, 32)
        self.assertLess(ecart, 10)
        self.assertEqual(n, 31)                              # de 16,5 à 31,5

    def test_mesures_sur_le_premier_temps(self):
        ecart, _ = self.ecart_ms(self.r["mesures"], 2.0, 16, 48)
        self.assertLess(ecart, 10)
        self.assertGreater(self.r["mesures_confiance"], 0.5)

    def test_batterie(self):
        ecart, n = self.ecart_ms(self.r["kicks"], 1.0, 15.9, 31.9)
        self.assertLess(ecart, 10)
        self.assertEqual(n, 16)                              # 2 kicks par mesure, 8 mesures
        caisses = [h for h in self.r["caisses"] if 15.9 < h < 31.9]
        self.assertEqual(len(caisses), 16)
        self.assertTrue(all(abs(h % 1 - 0.5) < 0.01 for h in caisses))
        ecart, n = self.ecart_ms(self.r["charleys"], 0.25, 15.9, 31.9)
        self.assertLess(ecart, 10)
        self.assertGreaterEqual(n, 63)

    def test_intro_et_fin(self):
        parties = self.r["parties"]
        self.assertEqual(parties[0]["nom"], "intro")
        self.assertAlmostEqual(parties[0]["fin"], 16.0, delta=0.1)
        self.assertEqual(parties[-1]["nom"], "fin")
        self.assertAlmostEqual(parties[-1]["debut"], 90.0, delta=0.1)
        self.assertEqual(parties[0]["lettre"], parties[-1]["lettre"])      # même accords, même son
        self.assertIn("refrain", [p["nom"] for p in parties])
        for p, q in zip(parties, parties[1:]):
            self.assertEqual(p["fin"], q["debut"])

    def test_montee_drop_coupure(self):
        self.assertEqual([round(d["t"]) for d in self.r["drops"]], [74])
        self.assertEqual(len(self.r["montees"]), 1)
        debut, fin = self.r["montees"][0]
        self.assertAlmostEqual(fin, 74.0, delta=0.1)
        self.assertLessEqual(debut, 70.0)
        self.assertEqual(len(self.r["coupures"]), 1)
        self.assertAlmostEqual(self.r["coupures"][0][0], 48.0, delta=0.1)

    def test_energie_et_son(self):
        self.assertEqual(len(self.r["energie"]), 99)
        self.assertLess(max(self.r["energie"][:15]), max(self.r["energie"][36:46]))
        self.assertEqual(self.r["son"]["part"]["vocals"], 0.0)
        self.assertTrue(self.r["separation"])

    def test_resume_lisible(self):
        texte = self.a.resume(self.r)
        self.assertIn("120 BPM", texte)
        self.assertIn("do majeur", texte)
        self.assertNotIn("—", texte)


@unittest.skipUnless(PRET, "numpy, scipy et librosa sont dans l'atelier IA")
class SansPistes(unittest.TestCase):
    def test_mix_seul(self):
        import analyse_calcul
        mix, _ = fabriquer()
        r = analyse_calcul.analyser_audio(mix, None)
        self.assertFalse(r["separation"])
        self.assertAlmostEqual(r["tempo"], 120, delta=1.5)
        self.assertEqual(r["tonalite"], "do majeur")
        self.assertNotIn("part", r["son"])


@unittest.skipUnless(PRET, "numpy, scipy et librosa sont dans l'atelier IA")
class Morceaux(unittest.TestCase):
    def test_nommer(self):
        from analyse_calcul import nommer
        self.assertEqual(nommer(["A", "B", "C", "B", "C", "D"], [.2, .5, .8, .5, .8, .2]),
                         ["intro", "couplet", "refrain", "couplet", "refrain", "fin"])
        self.assertEqual(nommer(["A"], [.5]), ["morceau"])
        self.assertEqual(nommer(["A", "B", "C", "B", "D", "B"], [.3, .8, .5, .8, .6, .8])[4], "pont")

    def test_decoupe_fusionne_les_bouts(self):
        from analyse_calcul import decoupe
        ids = [0] * 32 + [1] * 2 + [0] * 30 + [2] * 32       # 2 temps de 1 : trop court, rejoint sa voisine
        blocs = decoupe(ids, list(range(0, len(ids), 4)))
        self.assertEqual([(a, b, g) for a, b, g in blocs], [(0, 64, 0), (64, 96, 2)])

    def test_temps_sans_doublon_ni_sur_la_fin(self):
        from analyse_calcul import HOP, temps_distincts
        for temps, attendu in (([1.0, 2.0, 3.0, 3.999], [1.0, 2.0, 3.0]), ([1.0, 2.0, 2.001, 3.0], [1.0, 2.0, 3.0]),
                               ([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), ([], [])):
            out = temps_distincts(np.array(temps, dtype=float), 4.0)
            self.assertEqual(list(out), attendu)
            if attendu:
                cadres = librosa.time_to_frames(np.r_[out, 4.0], sr=SR, hop_length=HOP)
                m = np.zeros((2, 1 + int(4.0 * SR) // HOP))
                self.assertEqual(librosa.util.sync(m, cadres, pad=False).shape[1], len(out))

    def test_un_temps_sur_la_fin_ne_plante_plus(self):
        import analyse_calcul
        from unittest.mock import patch
        mix, pistes = fabriquer()
        vrai = analyse_calcul.caler
        fin = len(mix) / SR - 0.001
        with patch.object(analyse_calcul, "caler", lambda t, r: np.r_[vrai(t, r), fin]):
            r = analyse_calcul.analyser_audio(mix, pistes)
        self.assertTrue(r["parties"])

    def test_caler(self):
        from analyse_calcul import caler
        temps = np.array([1.02, 1.52, 2.02, 2.52, 3.02, 3.52])
        out = caler(temps, [1.0, 1.5, 2.0, 2.5, 3.0])
        self.assertTrue(np.allclose(out, [1.0, 1.5, 2.0, 2.5, 3.0, 3.5]))


if __name__ == "__main__":
    unittest.main()
