import io
import json
import sys
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_llm as llm


class FakeOllama:
    """Réponses HTTP simulées au niveau de urlopen, sans port réseau."""
    models = ["qwen3.5:9b"]
    content = ""
    refuse_think = False
    bodies = []

    @classmethod
    def open(cls, request, *, timeout):
        url = urlsplit(request.full_url)
        if url.netloc != "127.0.0.1:11434":
            raise URLError("Ollama indisponible")
        if url.path == "/api/tags" and request.get_method() == "GET":
            payload = {"models": [{"name": m} for m in cls.models]}
        elif url.path == "/api/chat" and request.get_method() == "POST":
            body = json.loads(request.data)
            cls.bodies.append(body)
            if cls.refuse_think and "think" in body:
                raise HTTPError(request.full_url, 400, "think not supported", None, io.BytesIO())
            payload = {"message": {"role": "assistant", "content": cls.content}}
        elif url.path == "/api/generate" and request.get_method() == "POST":
            cls.bodies.append(json.loads(request.data))
            payload = {"done": True}
        else:
            raise AssertionError(f"Requête inattendue : {request.full_url}")
        return io.BytesIO(json.dumps(payload).encode())


MATCH = {"match_id": "m2", "map": "Ascent", "agent": "Jett", "mode": "Compétition", "result": "loss",
         "rounds_won": 9, "rounds_lost": 13, "kills": 18, "deaths": 16, "assists": 4, "hs_pct": 22}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        FakeOllama.models, FakeOllama.content, FakeOllama.refuse_think, FakeOllama.bodies = ["qwen3.5:9b"], "", False, []
        self.enterContext(patch.object(llm.urllib.request, "urlopen", FakeOllama.open))
        self.enterContext(patch.multiple(llm, CONFIG=tmp / "llm.json", LINES=tmp / "lines.json", LOG=tmp / "log.jsonl",
                                         API="http://127.0.0.1:11434", _state=dict(llm._state)))
        self.live = {"state": "MENUS"}
        self.valo = Mock(_lock=threading.Lock(), _state={"live": self.live, "matches": []})
        self.memory = Mock()
        self.alerts = Mock()
        self.enterContext(patch.dict(sys.modules, valorant_source=self.valo, phospho_memory=self.memory,
                                     panel_alerts=self.alerts))
        llm._state.update(available=None, checked=0.0, model=None, last="", last_at=0.0, error="",
                          last_gen=0.0, match=None, day=None, day_retry_at=0.0, track=None)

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

    def test_neuf_et_seconde_ne_declenchent_pas_le_filtre(self):
        for phrase in ("Du neuf sur Ascent.", "Ascent, donne-moi une seconde.", "Un second regard sur Ascent."):
            with self.subTest(phrase=phrase):
                self.assertEqual(llm.valid(phrase, {"map": "Ascent"}), phrase)
        self.assertIsNone(llm.valid("9 kills sur Ascent.", {"map": "Ascent"}))
        self.assertIsNone(llm.valid("Dix kills sur Ascent.", {"map": "Ascent"}))

    def test_json_entoure_de_texte(self):
        self.assertEqual(llm._parse('Voilà :\n```json\n{"phrases": ["a"]}\n```', "phrases"), ["a"])
        self.assertEqual(llm._parse('<think>hmm</think>{"reponse": "ok"}', "reponse"), "ok")
        self.assertIsNone(llm._parse("pas de json", "phrases"))


class Creuses(Base):
    def test_phrase_creuse_rejetee_et_meilleure_en_premier(self):
        facts = llm.match_facts(MATCH)
        self.assertEqual(llm.check("Allez, la prochaine est pour toi !", facts, concrete=True)[1],
                         "creuse (aucun fait précis)")
        self.assertEqual(llm.check("Bonjour Hedi, 13h42 déjà !", {"jour": "mercredi"}, concrete=True)[1],
                         "chiffre inventé")
        self.assertEqual(llm.check("Mercredi, on commence bien la journée.", {"jour": "mercredi"}, concrete=True)[1],
                         "creuse (aucun fait précis)")
        self.answer("C'est parti, Jett va se refaire.", "18 kills et pas MVP ? Le serveur te doit des excuses.",
                    "Allez, on lâche rien !")
        out = [o["texte"] for o in llm.write("match", facts)]
        self.assertEqual(out, ["18 kills et pas MVP ? Le serveur te doit des excuses.", "C'est parti, Jett va se refaire."])

    def test_nombres_en_lettres_et_sens_du_match(self):
        facts = {"morceau en boucle hier": "D GA de LinLin", "écoutes de ce morceau hier": 7}
        self.assertEqual(llm.check("D GA en boucle sept fois, carrément.", facts, concrete=True)[1], "")
        self.assertEqual(llm.check("Vingt fois D GA, carrément.", facts, concrete=True)[1], "chiffre inventé")
        m = llm.match_facts(dict(MATCH, result="win", rounds_won=13, rounds_lost=1, kills=12, deaths=5))
        self.assertEqual((m["lecture du score"], m["bilan perso"]), ("victoire écrasante", "deux fois plus de kills que de morts"))

    def test_relecture_ecarte_le_non_sens(self):
        facts = llm.match_facts(MATCH)
        FakeOllama.content = json.dumps({"phrases": [{"texte": t, "humeur": "taquin"} for t in (
            "Ascent t'a pas réussi, le bus est parti sans toi.", "9 à 13, la revanche est pour ce soir ?",
            "18 kills sur Ascent, Jett était en forme.")], "notes": [2, 8, 7]})
        out = [o["texte"] for o in llm.write("match", facts)]
        self.assertEqual(out, ["9 à 13, la revanche est pour ce soir ?", "18 kills sur Ascent, Jett était en forme."])
        self.assertEqual(FakeOllama.bodies[-1]["options"]["temperature"], 0)        # relecture sans hasard
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["moment"], "match")
        self.assertEqual(entry["retenue"], "9 à 13, la revanche est pour ce soir ?")
        self.assertIsNone(entry["dite"])
        self.assertEqual([p.get("rejet") for p in entry["propositions"]], ["relecture 2/10", None, None])
        self.assertEqual(entry["faits"]["map"], "Ascent")

    def test_une_phrase_est_relue_et_peut_etre_rejetee(self):
        phrase = "18 kills sur Ascent, Jett était en forme."
        FakeOllama.content = json.dumps({"phrases": [{"texte": phrase}], "notes": [3]})
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertEqual(FakeOllama.bodies[-1]["format"], llm.JUDGE_SCHEMA)
        entry = json.loads(llm.LOG.read_text(encoding="utf-8"))
        self.assertEqual(entry["propositions"][0]["rejet"], "relecture 3/10")
        self.assertIsNone(entry["dite"])

    def test_faits_du_jour_sans_heure(self):
        plays = [{"t": 1_000_000 - 86400 + i * 60, "artist": "Theodora", "title": "GO!"} for i in range(3)]
        with patch.dict(sys.modules, wrapped=Mock(load_history=Mock(return_value=plays))):
            facts = llm._day_facts(1_000_000)
        self.assertNotIn("heure", facts)
        self.assertEqual(facts["artiste le plus écouté hier"], "Theodora")
        self.assertEqual(facts["morceau en boucle hier"], "GO! de Theodora")
        self.assertIn(facts["moment"], ("matin", "après-midi", "soir"))
        self.assertEqual(llm.valid("3 fois GO! hier, Theodora te verse un salaire ?", facts, concrete=True),
                         "3 fois GO! hier, Theodora te verse un salaire ?")
        with patch.dict(sys.modules, wrapped=Mock(load_history=Mock(return_value=[]))):
            self.assertEqual(llm._day_facts(1_000_000)["musique hier"], "aucune")


class Ecriture(Base):
    def test_phrases_validees_et_pas_de_repetition(self):
        self.answer("9 à 13, la prochaine est pour toi.", "Tu as fait 40 kills, légende.", "9 à 13, la prochaine est pour toi.")
        out = llm.write("match", llm.match_facts(MATCH))
        self.assertEqual([o["texte"] for o in out], ["9 à 13, la prochaine est pour toi."])
        body = FakeOllama.bodies[0]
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

    def test_etat_illisible_bloque_ollama_valorant_ferme_autorise(self):
        for live in ({}, {"running": True, "state": None}, None, {"state": "INCONNU"}):
            with self.subTest(live=live):
                self.valo._state["live"] = live
                self.assertTrue(llm._in_game())
                self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
                self.assertIsNone(llm.reply("Comment tu vas ?", {}))
        self.assertEqual(FakeOllama.bodies, [])
        self.valo._state["live"] = {"running": False, "state": None}
        self.assertFalse(llm._in_game())

    def test_partie_qui_commence_avant_la_relecture(self):
        def generate(*args):
            self.live["state"] = "INGAME"
            return ["18 kills sur Ascent, Jett était en forme."]
        with patch.object(llm, "_ask", side_effect=generate), patch.object(llm, "judge") as judge:
            self.assertIsNone(llm._generate("match", llm.match_facts(MATCH), panel=True))
            judge.assert_not_called()
        self.memory.speak.assert_not_called()

    def test_partie_qui_commence_pendant_la_relecture(self):
        self.answer("18 kills sur Ascent, Jett était en forme.")
        def review(*args):
            self.live["state"] = "PREGAME"
            return [9]
        with patch.object(llm, "judge", side_effect=review):
            self.assertIsNone(llm._generate("match", llm.match_facts(MATCH), panel=True))
        self.memory.speak.assert_not_called()

    def test_desactive(self):
        llm.configure({"enabled": False})
        self.answer("Ascent t'a pas réussi ce soir.")
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertEqual(FakeOllama.bodies, [])
        with self.assertRaises(ValueError):
            llm.configure({"enabled": "oui"})


class PrioriteALaVoix(Base):
    """Une phrase d'arrière-plan (morceau, match) ne doit jamais faire attendre une question à Phospho."""

    def test_phrase_coupee_quand_hedi_parle_et_match_retente(self):
        self.valo._state["matches"] = [dict(MATCH, match_id="m1")]
        llm._state["day"] = time.strftime("%Y-%m-%d", time.localtime(1_000_000))
        lines = [json.dumps({"message": {"content": c}}).encode() + b"\n" for c in ('{"phrases": [', '{"texte": "x"')]

        class Stream:
            def __init__(self):
                self.closed = False
            def __enter__(self):
                return self
            def __exit__(self, *a):
                self.closed = True
            def __iter__(self):
                yield lines[0]
                llm.interrupt()                                                  # Hedi dit « Phospho » ici
                yield lines[1]

        def open_(request, *, timeout):
            url = urlsplit(request.full_url)
            if url.path == "/api/chat":
                self.assertTrue(json.loads(request.data)["stream"])               # arrière-plan : en flux
                return Stream()
            return FakeOllama.open(request, timeout=timeout)

        with patch.dict(sys.modules, lyrics_source=Mock(get_state=Mock(return_value=None))), \
                patch.object(llm.urllib.request, "urlopen", open_):
            self.assertIsNone(llm.tick(now=1_000_000))                           # repère
            self.valo._state["matches"] = [MATCH]
            self.assertIsNone(llm.tick(now=1_000_200))                           # coupée
        self.memory.speak.assert_not_called()
        self.assertEqual(llm._state["match"], "m1")                              # le match sera retenté
        self.assertEqual(llm._state["error"], "")                                # pas une panne

    def test_rien_ne_demarre_pendant_une_question(self):
        self.valo._state["matches"] = [dict(MATCH, match_id="m1")]
        with patch.dict(sys.modules, phospho_voice=Mock(phase="écoute")):
            self.assertIsNone(llm.tick(now=1_000_000))
        self.assertIsNone(llm._state["match"])                                   # même pas regardé

    def test_question_directe_jamais_en_flux(self):
        FakeOllama.content = json.dumps({"reponse": "Il est 18 h 50."})
        self.assertEqual(llm.reply("Quelle heure il est ?", {"heure": "18 h 50"}), "Il est 18 h 50.")
        self.assertFalse(FakeOllama.bodies[-1]["stream"])


class GardeDuModele(Base):
    def test_garde_10_min_hors_partie_puis_decharge_en_partie(self):
        FakeOllama.content = json.dumps({"reponse": "Il est 18 h 50."})
        self.assertEqual(llm.reply("Quelle heure il est ?", {"heure": "18 h 50"}), "Il est 18 h 50.")
        self.assertEqual(FakeOllama.bodies[-1]["keep_alive"], "10m")
        self.assertTrue(llm._state["loaded"])
        llm._state["day"] = time.strftime("%Y-%m-%d", time.localtime(1_000_000))
        with patch.dict(sys.modules, lyrics_source=Mock(get_state=Mock(return_value=None))):
            sent = len(FakeOllama.bodies)
            self.assertIsNone(llm.tick(now=1_000_000))                               # menus : il reste chargé
            self.assertEqual(len(FakeOllama.bodies), sent)
            self.live["state"] = "PREGAME"                                           # sélection d'agent
            self.assertIsNone(llm.tick(now=1_000_015))
            self.assertEqual(FakeOllama.bodies[-1], {"model": "qwen3.5:9b", "keep_alive": 0})
            self.assertFalse(llm._state["loaded"])
            sent = len(FakeOllama.bodies)
            llm.tick(now=1_000_030)                                                  # une seule fois
            self.assertEqual(len(FakeOllama.bodies), sent)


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
        self.assertEqual(self.alerts.push.call_args.args[2], "good")
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["dite"], "9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual(self.alerts.push.call_args[0][:2], ("9 à 13 sur Ascent, on se refait ça.", "Phospho"))
        self.assertIsNone(llm.tick(now=1_000_210))                                   # pause entre deux

    def test_jour_reessaye_apres_echec_et_enregistre_apres_la_bulle(self):
        now = time.mktime((2026, 12, 2, 10, 0, 0, 0, 0, -1))
        phrase = "1 morceau hier, on reprend ?"
        self.memory.speak.side_effect = lambda text: self.assertNotIn("day", llm._load(llm.LINES, {}))
        with patch.object(llm, "_day_facts", return_value={"morceaux écoutés hier": 1}):
            self.assertIsNone(llm.tick(now=now))
            self.assertNotIn("day", llm._load(llm.LINES, {}))
            self.answer(phrase)
            self.assertEqual(llm.tick(now=now + llm.DAY_RETRY), phrase)
        saved = llm._load(llm.LINES, {})
        self.assertEqual(saved["day"], "2026-12-02")
        self.assertIn(llm._fold(phrase), saved["used"])
        self.memory.speak.assert_called_once_with(phrase)

    def test_morceau_reessaye_a_la_prochaine_ecoute_apres_echec(self):
        now = time.mktime((2026, 12, 2, 10, 0, 0, 0, 0, -1))
        llm._save(llm.LINES, {"day": "2026-12-02", "tracks": {"autre|chanson": now}})
        first_track = {"playing": True, "title": "Gorilla", "artist": "Little Simz"}
        lyrics = Mock(get_state=Mock(return_value=first_track))
        facts = {"titre": "Gorilla", "artiste": "Little Simz"}
        phrase = "Encore Gorilla, Little Simz connaît la route."
        self.memory.speak.side_effect = lambda text: self.assertNotIn("little simz|gorilla", llm._load(llm.LINES, {})["tracks"])
        with patch.dict(sys.modules, lyrics_source=lyrics), patch.object(
                llm, "_track_facts", side_effect=lambda artist, title: facts if title == "Gorilla" else None):
            self.assertIsNone(llm.tick(now=now))
            self.assertNotIn("little simz|gorilla", llm._load(llm.LINES, {})["tracks"])
            lyrics.get_state.return_value = dict(first_track, title="Autre titre")
            self.assertIsNone(llm.tick(now=now + llm.GAP))
            lyrics.get_state.return_value = first_track
            self.answer(phrase)
            self.assertEqual(llm.tick(now=now + llm.GAP + 1), phrase)
        saved = llm._load(llm.LINES, {})
        self.assertEqual(saved["tracks"]["little simz|gorilla"], now + llm.GAP + 1)
        self.assertEqual(saved["tracks"]["autre|chanson"], now)
        self.assertIn(llm._fold(phrase), saved["used"])

    def test_reponse_libre_a_une_consigne_de_conversation(self):
        FakeOllama.content = json.dumps({"reponse": "Ça va, je fais clignoter mes pixels."})
        facts = {"dernier match": "Ascent, score 9 à 13"}
        self.assertEqual(llm.reply("Comment tu vas ?", facts), "Ça va, je fais clignoter mes pixels.")
        messages = FakeOllama.bodies[-1]["messages"]
        prompt = messages[0]["content"]
        self.assertNotEqual(prompt, llm.SYSTEM)
        self.assertNotIn("Chaque phrase part", prompt)
        self.assertIn("sans parler de ses statistiques", prompt)
        self.assertIn("<en> et </en>", prompt)
        self.assertIn("Faits facultatifs", messages[1]["content"])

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
