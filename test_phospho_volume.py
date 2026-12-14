"""Le volume de chaque appli (phospho_volume.py)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_volume as vol


class Session:
    """Un faux ISimpleAudioVolume."""
    def __init__(self, volume=0.8, muet=False):
        self.volume, self.muet = volume, muet

    def GetMasterVolume(self):
        return self.volume

    def GetMute(self):
        return int(self.muet)

    def SetMasterVolume(self, v, _ctx):
        self.volume = v

    def SetMute(self, m, _ctx):
        self.muet = bool(m)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(vol, "LOG", tmp / "log.jsonl"))
        self.enterContext(patch.object(vol, "_com", side_effect=lambda work, timeout=5: work()))
        self.sessions = {"discord.exe": [Session(0.8), Session(0.8)], "chrome.exe": [Session(1.0)]}
        self.enterContext(patch.object(vol, "_sessions", side_effect=lambda procs: [
            s for p in procs for s in self.sessions.get(p.lower(), [])]))

    def dis(self, phrase):
        return vol.regler(phrase, texte=phrase)


class Ordre(unittest.TestCase):
    def test_lecture_de_la_phrase(self):
        cases = {"Baisse Discord": ("baisser", None), "Monte Valo": ("monter", None),
                 "Baisse Discord de 10": ("baisser", 0.1), "Coupe Discord": ("couper", None),
                 "Remets le son de Discord": ("remettre", None), "Mets Chrome à 30 %": ("regler", 0.3),
                 "Discord à trente pour cent": ("regler", 0.3), "Discord à fond": ("regler", 1.0),
                 "Mute Discord": ("couper", None), "Discord": (None, None)}
        for phrase, want in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(vol.ordre(phrase), want)

    def test_bornes(self):
        self.assertEqual(vol.nouveau("baisser", None, 0.1, False), (vol.PLANCHER, False))
        self.assertEqual(vol.nouveau("monter", None, 0.9, False), (1.0, False))
        self.assertEqual(vol.nouveau("remettre", None, 0.0, True), (vol.REMIS, False))
        self.assertEqual(vol.nouveau("regler", 0.0, 0.5, False), (0.0, True))


class Regler(Base):
    def test_baisse_toutes_les_sessions_de_l_appli(self):
        self.assertEqual(self.dis("Phospho, baisse Discord"),
                         {"appli": "Discord", "fait": "est à 60 %", "volume": 60, "muet": False})
        self.assertEqual([s.volume for s in self.sessions["discord.exe"]], [0.6, 0.6])
        self.assertEqual(self.sessions["chrome.exe"][0].volume, 1.0)        # les autres ne bougent pas

    def test_couper_puis_remettre(self):
        self.assertEqual(self.dis("Coupe Discord")["fait"], "est coupé")
        self.assertTrue(self.sessions["discord.exe"][0].muet)
        self.assertEqual(self.dis("Remets le son de Discord")["fait"], "est à 80 %")

    def test_youtube_c_est_chrome(self):
        self.assertEqual(self.dis("YouTube à 40")["fait"], "est à 40 %")
        self.assertEqual(self.sessions["chrome.exe"][0].volume, 0.4)

    def test_appli_sans_son(self):
        r = self.dis("Baisse Valo")
        self.assertIn("ne fait pas de son", r["pourquoi"])

    def test_appli_qu_on_ne_regle_pas(self):
        self.assertIn("régler le son", self.dis("Baisse l'explorateur")["pourquoi"])
        self.assertIn("de quelle appli", self.dis("Baisse la calculatrice")["pourquoi"])

    def test_pycaw_manquant(self):
        with patch.object(vol, "_sessions", side_effect=ImportError("pycaw")):
            self.assertIn("pycaw", self.dis("Baisse Discord")["pourquoi"])

    def test_par_claude(self):
        r = vol.regler("discord", action="regler", niveau=25, source="claude")
        self.assertEqual(r["volume"], 25)
        r = vol.regler("discord", action="monter", niveau=10, source="claude")
        self.assertEqual(r["volume"], 35)
        self.assertIn("baisse ou que je monte", vol.regler("discord")["pourquoi"])
        rows = [json.loads(l) for l in vol.LOG.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows[0]["source"], "claude")


if __name__ == "__main__":
    unittest.main()
