"""Internet (phospho_internet.py) et les fenêtres ouvertes (phospho_fenetres.py), sans réseau ni Windows."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import phospho_fenetres as fenetres
import phospho_internet as net
import phospho_llm as llm
import phospho_outils as outils
import phospho_reponses as rep

T = 1_797_000_000.0


def reponse(texte="L'album sort le 3 janvier.", url="https://www.lemonde.fr/a", n=1, stop="end_turn", **plus):
    return {"stop_reason": stop, "usage": {"input_tokens": 10000, "output_tokens": 200,
                                           "server_tool_use": {"web_search_requests": n}},
            "content": [{"type": "server_tool_use", "name": "web_search", "input": {"query": "x"}},
                        {"type": "web_search_tool_result", "content": [
                            {"type": "web_search_result", "url": "https://autre.fr/b", "title": "B"}]},
                        {"type": "text", "text": texte, "citations": [{"url": url, "title": "A"}] if url else None}], **plus}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(net, "FILE", tmp / "net.json"))
        self.enterContext(patch.object(net, "LOG", tmp / "net.jsonl"))
        self.s = {**llm.DEFAULTS, "claude_key": "sk-ant-test"}
        self.enterContext(patch.object(llm, "settings", side_effect=lambda: dict(self.s)))
        self.reponses, self.demandes = [reponse()], []
        self.enterContext(patch.object(net.urllib.request, "urlopen", side_effect=self.api))

    def api(self, demande, timeout):
        self.demandes.append(json.loads(demande.data))
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(json.dumps(r).encode())


class Chercher(Base):
    def test_recherche(self):
        r = net.chercher("Quand sort l'album ?", T)
        self.assertEqual((r["trouvé"], r["sources"]), ("L'album sort le 3 janvier.", ["lemonde.fr"]))
        self.assertIn("décembre 2026", r["aujourd'hui"])
        corps = self.demandes[0]
        self.assertEqual((corps["tools"][0]["type"], corps["tools"][0]["max_uses"]), (net.OUTIL, 2))
        self.assertNotIn("output_config", corps)                           # refusé par l'API avec les citations
        self.assertEqual(corps["messages"], [{"role": "user", "content": "Quand sort l'album ?"}])
        c = net.compte(T)
        self.assertEqual(c["recherches"], 1)
        self.assertAlmostEqual(c["cout"], 0.01 + 0.001 + 0.0001)
        self.assertEqual(net.compte(T + 86400)["recherches"], 0)

    def test_limites(self):
        self.s["internet_max"] = 1
        net.chercher("a", T)
        self.assertEqual(self.demandes[0]["tools"][0]["max_uses"], 1)
        self.assertIn("limite", net.chercher("b", T)["erreur"])
        self.s["internet"] = False
        self.assertIn("coupé", net.chercher("b", T + 86400)["erreur"])
        self.s.update(internet=True, claude_key="")
        self.assertIn("clé", net.chercher("b", T + 86400)["erreur"])
        self.assertEqual(len(self.demandes), 1)

    def test_pause_puis_suite(self):
        self.reponses = [reponse("Début. ", stop="pause_turn"), reponse("Fin.", n=0)]
        self.assertEqual(net.chercher("a", T)["trouvé"], "Début. Fin.")
        self.assertEqual(self.demandes[1]["messages"][1]["role"], "assistant")

    def test_pannes(self):
        def erreur(code, texte):
            return HTTPError("http://x", code, "x", None, io.BytesIO(json.dumps({"error": {"message": texte}}).encode()))
        self.reponses = [erreur(400, "Web search is not enabled"), erreur(529, "Overloaded"), OSError("coupé"),
                         {"content": [{"type": "web_search_tool_result", "content": {"error_code": "unavailable"}}]}]
        self.assertIn("console", net.chercher("a", T)["erreur"])
        self.assertIn("529", net.chercher("a", T)["erreur"])
        self.assertIn("pas de réponse", net.chercher("a", T)["erreur"])
        self.assertIn("unavailable", net.chercher("a", T)["erreur"])

    def test_reponse_sans_recherche_refusee(self):
        self.reponses = [{"content": [{"type": "text", "text": "De mémoire, je dirais lundi."}], "usage": {}}]
        self.assertIn("erreur", net.chercher("a", T))

    def test_ouvrir_la_source(self):
        with patch("webbrowser.open") as ouvrir:
            self.assertFalse(net.ouvrir_source()[0])
            self.reponses = [reponse(url="file:///C:/Windows"), reponse()]
            net.chercher("a", T)
            self.assertFalse(net.ouvrir_source()[0])                       # jamais autre chose qu'une page web
            ouvrir.assert_not_called()
            net.chercher("a", T)
            self.assertEqual(net.ouvrir_source(), (True, "Voilà, c'est lemonde.fr."))
            ouvrir.assert_called_once_with("https://www.lemonde.fr/a")

    def test_l_outil(self):
        self.assertIn("3 janvier", outils.run("internet", {"question": "Quand sort l'album ?"}))
        self.assertIn("internet", [t["name"] for t in outils.outils()])
        self.s["internet"] = False
        self.assertNotIn("internet", [t["name"] for t in outils.outils()])


class Fenetres(unittest.TestCase):
    def test_phrases(self):
        for q in ("Quelles fenêtres sont ouvertes sur mon PC ?", "J'ai quoi d'ouvert ?", "Quelles applis sont ouvertes ?",
                  "Combien de fenêtres j'ai d'ouvertes ?"):
            self.assertEqual((rep.match(q) or {}).get("nom"), "fenetres", q)
        self.assertEqual(rep.match("Ouvre la source")["nom"], "ouvrir_source")
        self.assertEqual(rep.match("Ouvre Discord")["nom"], "ouvrir")

    def test_jamais_les_titres(self):
        dit = fenetres.phrase([("chrome.exe", "Ma banque"), ("chrome.exe", "YouTube"), ("Discord.exe", "Théo"),
                               ("chrome.exe", "Hedji’s Dashboard"), ("TextInputHost.exe", "x"), ("mintty.exe", "UCRT64")])
        self.assertEqual(dit, "Tu as 2 fenêtres de Chrome, Discord et un terminal.")
        self.assertIn("Rien", fenetres.phrase([("chrome.exe", "Phospho")]))


if __name__ == "__main__":
    unittest.main()
