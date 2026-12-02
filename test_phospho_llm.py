import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_llm as llm


class FakeOllama(BaseHTTPRequestHandler):
    """Faux Ollama : /api/tags et /api/chat, réponse réglée par le test."""
    models = ["qwen3.5:9b"]
    content = ""
    refuse_think = False
    bodies = []

    def log_message(self, *a):
        pass

    def _json(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._json(200, {"models": [{"name": m} for m in self.models]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.bodies.append(body)
        if self.refuse_think and "think" in body:
            return self._json(400, {"error": "think not supported"})
        self._json(200, {"message": {"role": "assistant", "content": self.content}})


MATCH = {"match_id": "m2", "map": "Ascent", "agent": "Jett", "mode": "Compétition", "result": "loss",
         "rounds_won": 9, "rounds_lost": 13, "kills": 18, "deaths": 16, "assists": 4, "hs_pct": 22}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        FakeOllama.models, FakeOllama.content, FakeOllama.refuse_think, FakeOllama.bodies = ["qwen3.5:9b"], "", False, []
        self.enterContext(patch.multiple(llm, CONFIG=tmp / "llm.json", LINES=tmp / "lines.json",
                                         API=f"http://127.0.0.1:{self.server.server_port}"))
        self.live = {"state": "MENUS"}
        self.valo = Mock(_lock=threading.Lock(), _state={"live": self.live, "matches": []})
        self.memory = Mock()
        self.alerts = Mock()
        self.enterContext(patch.dict(sys.modules, valorant_source=self.valo, phospho_memory=self.memory,
                                     panel_alerts=self.alerts))
        llm._state.update(available=None, checked=0.0, model=None, last="", last_at=0.0, error="",
                          last_gen=0.0, match=None, day=None, track=None)

    def answer(self, *phrases):
        FakeOllama.content = json.dumps({"phrases": [{"texte": t, "humeur": "taquin"} for t in phrases]})


class Garde(Base):
    def test_chiffres_et_noms_inventes(self):
        facts = llm.match_facts(MATCH)
        self.assertEqual(llm.valid("18 kills sur Ascent, pas mal du tout.", facts), "18 kills sur Ascent, pas mal du tout.")
        self.assertIsNone(llm.valid("25 kills sur Ascent, pas mal.", facts))          # chiffre inventé
        self.assertIsNone(llm.valid("Tu joues comme Tenz sur Ascent.", facts))         # nom inventé
        self.assertEqual(llm.valid("Jett t'a lâché, Phospho est là.", facts), "Jett t'a lâché, Phospho est là.")
        self.assertIsNone(llm.valid("Bravo 🎉 vraiment", facts))
        self.assertIsNone(llm.valid("Quel idiot ce Jett", facts))
        self.assertIsNone(llm.valid("x" * 120, facts))

    def test_json_entoure_de_texte(self):
        self.assertEqual(llm._parse('Voilà :\n```json\n{"phrases": ["a"]}\n```', "phrases"), ["a"])
        self.assertEqual(llm._parse('<think>hmm</think>{"reponse": "ok"}', "reponse"), "ok")
        self.assertIsNone(llm._parse("pas de json", "phrases"))


class Ecriture(Base):
    def test_phrases_validees_et_pas_de_repetition(self):
        self.answer("9 à 13, la prochaine est pour toi.", "Tu as fait 40 kills, légende.", "9 à 13, la prochaine est pour toi.")
        out = llm.write("match", llm.match_facts(MATCH))
        self.assertEqual([o["texte"] for o in out], ["9 à 13, la prochaine est pour toi."])
        body = FakeOllama.bodies[-1]
        self.assertFalse(body["think"])
        self.assertIn("format", body)
        llm._remember(out[0]["texte"])
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])           # déjà dite

    def test_modele_sans_think_et_repli_de_modele(self):
        FakeOllama.models, FakeOllama.refuse_think = ["gemma3:4b"], True
        self.answer("Ascent t'a pas réussi ce soir.")
        self.assertEqual(len(llm.write("match", llm.match_facts(MATCH))), 1)
        self.assertEqual(llm.status()["model"], "gemma3:4b")
        self.assertNotIn("think", FakeOllama.bodies[-1])

    def test_sans_ollama_rien_ne_casse(self):
        with patch.object(llm, "API", "http://127.0.0.1:9"):
            self.assertEqual(llm.write("match", {"map": "Ascent"}), [])
            self.assertIn("Ollama", llm.status()["error"])
        FakeOllama.models = ["llama3:8b"]
        llm._state["checked"] = 0.0
        self.assertFalse(llm.available())

    def test_desactive(self):
        llm.configure({"enabled": False})
        self.answer("Ascent t'a pas réussi ce soir.")
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertEqual(FakeOllama.bodies, [])
        with self.assertRaises(ValueError):
            llm.configure({"enabled": "oui"})


class Moments(Base):
    def test_apres_un_match_puis_jamais_en_partie(self):
        self.valo._state["matches"] = [dict(MATCH, match_id="m1")]
        with patch.dict(sys.modules, lyrics_source=Mock(get_state=Mock(return_value=None))):
            self.assertIsNone(llm.tick(now=1_000_000))                               # repère au démarrage
            self.valo._state["matches"] = [MATCH]
            self.live["state"] = "INGAME"
            self.assertIsNone(llm.tick(now=1_000_100))                               # jamais en partie
            self.live["state"] = "MENUS"
            self.answer("9 à 13 sur Ascent, on se refait ça.")
            self.assertEqual(llm.tick(now=1_000_200), "9 à 13 sur Ascent, on se refait ça.")
        self.memory.speak.assert_called_once_with("9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual(self.alerts.push.call_args[0][:2], ("9 à 13 sur Ascent, on se refait ça.", "Phospho"))
        self.assertIsNone(llm.tick(now=1_000_210))                                   # pause entre deux

    def test_reponse_libre(self):
        FakeOllama.content = json.dumps({"reponse": "Ton dernier match ? 9 à 13 sur Ascent."})
        facts = {"dernier match": "Ascent, score 9 à 13"}
        self.assertEqual(llm.reply("c'était comment mon dernier match ?", facts), "Ton dernier match ? 9 à 13 sur Ascent.")
        FakeOllama.content = json.dumps({"reponse": "Tu es Immortel 3 avec 87 RR."})
        self.assertIsNone(llm.reply("je suis quel rang ?", facts))
        self.live["state"] = "PREGAME"
        self.assertIsNone(llm.reply("salut", facts))


if __name__ == "__main__":
    unittest.main()
