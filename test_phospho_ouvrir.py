"""Phospho ouvre tes applis (phospho_ouvrir.py + phospho_ouvrir.toml)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_ouvrir as ouv


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(ouv, "LOG", self.tmp / "log.jsonl"))
        self.enterContext(patch.dict(ouv._state, last={}, menu=[], menu_at=1e18))
        self.start = self.enterContext(patch.object(ouv, "_start"))

    def journal(self):
        return [json.loads(l) for l in ouv.LOG.read_text(encoding="utf-8").splitlines()]


class Liste(Base):
    def test_le_vrai_fichier_n_a_aucun_probleme(self):
        apps, problems = ouv.load(ouv.FILE)
        self.assertEqual(problems, [])
        self.assertEqual(set(apps), {"valo", "chrome", "youtube", "davinci", "explorateur", "gestionnaire",
                                     "claude", "chatgpt", "discord"})

    def test_problemes_signales(self):
        f = self.tmp / "a.toml"
        f.write_text('[x]\nnom = "X"\nnoms = ["truc"]\nessais = [{ bidule = 1 }]\n'
                     '[y]\nnom = "Y"\nnoms = ["truc"]\nessais = [{ url = "https://y" }]\n', encoding="utf-8")
        problems = ouv.load(f)[1]
        self.assertTrue(any("incompris" in p for p in problems))
        self.assertTrue(any("à la fois" in p for p in problems))

    def test_trouver(self):
        cases = {"Phospho, lance Valo": "valo", "Ouvre-moi le gestionnaire des tâches": "gestionnaire",
                 "ouvre youtube sur chrome": "youtube", "lance chat gpt": "chatgpt", "valo": "valo",
                 "ouvre discor": "discord", "ouvre la calculatrice": None, "": None}
        for text, key in cases.items():
            with self.subTest(text=text):
                self.assertEqual(ouv.trouver(text), key)


class Lancer(Base):
    def test_premier_essai_qui_marche(self):
        exe = self.tmp / "Update.exe"
        exe.write_text("")
        app = {"nom": "Discord", "noms": ["discord"], "essais": [
            {"exe": str(self.tmp / "absent.exe")}, {"exe": str(exe), "args": "--processStart Discord.exe"}]}
        with patch.object(ouv, "applis", return_value={"discord": app}):
            self.assertEqual(ouv.ouvrir("ouvre discord", now=100), {"ouvert": "Discord", "appli": "discord"})
        self.start.assert_called_once_with(str(exe), "--processStart Discord.exe", str(self.tmp))
        row = self.journal()[-1]
        self.assertTrue(row["ok"])
        self.assertEqual(row["rates"], ["exe absent"])

    def test_pas_deux_fois_de_suite(self):
        app = {"nom": "Chrome", "noms": ["chrome"], "essais": [{"systeme": "chrome.exe"}]}
        with patch.object(ouv, "applis", return_value={"chrome": app}):
            ouv.ouvrir("chrome", now=100)
            ouv.ouvrir("chrome", now=105)
            ouv.ouvrir("chrome", now=120)
        self.assertEqual(self.start.call_count, 2)

    def test_rien_hors_de_la_liste(self):
        self.assertIn("erreur", ouv.ouvrir("cmd.exe /c del *"))
        self.assertIn("applis possibles", ouv.ouvrir("powershell"))
        self.start.assert_not_called()
        self.assertFalse(self.journal()[-1]["ok"])

    def test_introuvable(self):
        app = {"nom": "DaVinci Resolve", "noms": ["davinci"], "essais": [{"exe": str(self.tmp / "Resolve.exe")}]}
        with patch.object(ouv, "applis", return_value={"davinci": app}):
            self.assertEqual(ouv.ouvrir("davinci")["nom"], "DaVinci Resolve")
        self.start.assert_not_called()

    def test_windows_refuse_on_passe_au_suivant(self):
        app = {"nom": "Claude", "noms": ["claude"], "essais": [{"systeme": "claude.exe"}, {"url": "https://claude.ai"}]}
        self.start.side_effect = [OSError("refusé"), None]
        with patch.object(ouv, "applis", return_value={"claude": app}), patch.object(ouv, "_chrome", return_value="chrome.exe"):
            self.assertEqual(ouv.ouvrir("claude")["ouvert"], "Claude")
        self.start.assert_called_with("chrome.exe", "https://claude.ai")

    def test_menu_demarrer(self):
        ouv._state["menu"] = [("ChatGPT Atlas", "OpenAI.Atlas!App"), ("ChatGPT", "OpenAI.ChatGPT-Desktop_x!ChatGPT")]
        self.assertEqual(ouv._essayer({"menu": "ChatGPT"}), "menu ChatGPT")
        self.start.assert_called_once_with("shell:AppsFolder\\OpenAI.ChatGPT-Desktop_x!ChatGPT")
        self.assertIsNone(ouv._essayer({"menu": "Discord"}))

    def test_client_riot(self):
        exe = self.tmp / "RiotClientServices.exe"
        exe.write_text("")
        installs = self.tmp / "RiotClientInstalls.json"
        installs.write_text(json.dumps({"rc_default": str(exe)}), encoding="utf-8")
        with patch.object(ouv, "RIOT_INSTALLS", str(installs)):
            self.assertEqual(ouv._essayer({"riot": "valorant"}), "riot valorant")
        self.start.assert_called_once_with(str(exe), "--launch-product=valorant --launch-patchline=live", str(self.tmp))
        with patch.object(ouv, "RIOT_INSTALLS", str(self.tmp / "absent.json")):
            self.assertIsNone(ouv._essayer({"riot": "valorant"}))


if __name__ == "__main__":
    unittest.main()
