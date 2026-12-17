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

import phospho_conversation
import phospho_llm as llm
import phospho_vie


class FakeOllama:
    """Réponses HTTP simulées au niveau de urlopen, sans port réseau."""
    models = ["qwen3.5:9b"]
    content = ""
    refuse_think = False
    bodies = []
    charges = []          # modèles en mémoire (/api/ps)

    @classmethod
    def open(cls, request, *, timeout):
        url = urlsplit(request.full_url)
        if url.netloc != "127.0.0.1:11434":
            raise URLError("Ollama indisponible")
        if url.path == "/api/tags" and request.get_method() == "GET":
            payload = {"models": [{"name": m} for m in cls.models]}
        elif url.path == "/api/ps" and request.get_method() == "GET":
            payload = {"models": [{"name": m} for m in cls.charges]}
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


class FakeClaude:
    """Fausse API de Claude au niveau de urlopen, sans réseau. Les autres adresses vont au faux Ollama."""
    content = ""          # texte renvoyé par Claude
    errors = []           # à lever d'abord, dans l'ordre : (code HTTP, message) ou une exception
    refuse = ()           # champs de la demande refusés par une erreur 400
    turns = []            # réponses complètes à renvoyer d'abord, dans l'ordre (appels d'outils)
    requests = []

    @classmethod
    def open(cls, request, *, timeout):
        if urlsplit(request.full_url).netloc != "api.anthropic.com":
            return FakeOllama.open(request, timeout=timeout)
        body = json.loads(request.data)
        cls.requests.append({"url": request.full_url, "headers": {k.lower(): v for k, v in request.header_items()},
                             "body": body, "timeout": timeout})
        error = cls.errors.pop(0) if cls.errors else None
        if error is None:
            error = next(((400, f"{field}: Extra inputs are not permitted") for field in cls.refuse if field in body), None)
        if isinstance(error, Exception):
            raise error
        if error:
            payload = {"type": "error", "error": {"type": "invalid_request_error", "message": error[1]}}
            raise HTTPError(request.full_url, error[0], "erreur", None, io.BytesIO(json.dumps(payload).encode()))
        payload = {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": cls.content}],
                   "stop_reason": "end_turn", "usage": {"input_tokens": 500, "output_tokens": 40}}
        if cls.turns:
            payload = {**payload, **cls.turns.pop(0)}
        return io.BytesIO(json.dumps(payload).encode())


def FakeClaude_turn(case):
    """Le contenu de la réponse « appel d'outil » du test, tel que la fausse API l'a renvoyé."""
    return case._tool_call("musique", {"jours": 30, "artiste": "Theodora"})["content"]


MATCH = {"match_id": "m2", "map": "Ascent", "agent": "Jett", "mode": "Compétition", "result": "loss",
         "rounds_won": 9, "rounds_lost": 13, "kills": 18, "deaths": 16, "assists": 4, "hs_pct": 22}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        FakeOllama.models, FakeOllama.content, FakeOllama.refuse_think, FakeOllama.bodies = ["qwen3.5:9b"], "", False, []
        self.enterContext(patch.object(llm.urllib.request, "urlopen", FakeOllama.open))
        self.enterContext(patch.multiple(llm, CONFIG=tmp / "llm.json", LINES=tmp / "lines.json", LOG=tmp / "log.jsonl",
                                         CULTURE=tmp / "culture.txt",
                                         API="http://127.0.0.1:11434", _state=dict(llm._state)))
        # Le journal de Phospho des tests ne touche jamais le vrai (phospho_journal.jsonl, phospho_vie.json)
        self.enterContext(patch.multiple(phospho_vie, JOURNAL=tmp / "journal.jsonl", STATE=tmp / "vie.json"))
        self.enterContext(patch("phospho_carnet.FILE", tmp / "carnet.json"))
        # Ni la tenue du jour, ni le thérémine, ni les inventions : leurs vrais fichiers changeraient le prompt
        self.enterContext(patch.multiple(phospho_vie, _dressing_prompt=Mock(return_value=""),
                                         _inventions_prompt=Mock(return_value=""), _theremine=Mock(return_value="")))
        self.live = {"state": "MENUS"}
        self.valo = Mock(_lock=threading.Lock(), _state={"live": self.live, "matches": []})
        self.memory = Mock()
        self.alerts = Mock()
        self.enterContext(patch("phospho_humeur.observe"))
        self.enterContext(patch("phospho_gouts.update", return_value={}))
        self.enterContext(patch("phospho_gouts.relation", return_value=None))
        self.enterContext(patch("phospho_humeur.record"))
        self.enterContext(patch("phospho_humeur.snapshot", return_value={"niveau": "normal", "raisons": [], "victoires": 0}))
        self.enterContext(patch("karaoke_align.user_idle", return_value=0))
        self.enterContext(patch.object(llm, "find_souvenir", return_value=None))
        self.enterContext(patch.dict(sys.modules, valorant_source=self.valo, phospho_memory=self.memory,
                                     panel_alerts=self.alerts))
        llm._state.update(available=None, checked=0.0, model=None, last="", last_at=0.0, error="",
                          last_gen=0.0, match=None, day=None, day_retry_at=0.0, track=None,
                          # le cerveau local : jamais l'état d'un test d'avant (ni du vrai Ollama, sur le PC de Hedi)
                          local_ok=None, local_checked=0.0, local_loaded=False, local_rendu=None, humeur=None,
                          brain=None, used=None, claude_retry_at=0.0, claude_error="", claude_refused=())

    def answer(self, *phrases):
        FakeOllama.content = json.dumps({"phrases": [{"texte": t, "humeur": "taquin"} for t in phrases]})


class Garde(Base):
    def test_evening_reply_uses_current_facts_even_if_a_summary_was_announced(self):
        now = time.mktime((2026, 12, 4, 0, 30, 0, 0, 0, -1))
        llm.LOG.write_text(json.dumps({"t": "2026-12-03T22:03:12", "moment": "soir",
                                       "dite": "Bind sous la ceinture ? Tu as fini par trouver le bon angle."}), encoding="utf-8")
        facts = {"humeur de Phospho": "rayonnant", "victoires du jour": 5,
                 "ce qui a marqué Phospho": "une victoire sur Bind / un compliment"}
        with patch.object(llm, "_evening_facts", return_value=facts) as gather:
            self.assertEqual(llm.evening_reply(now), "Aujourd'hui, je me sens rayonnant. "
                             "Je retiens une victoire sur Bind et un compliment. Tu as gagné 5 matchs aujourd'hui.")
        gather.assert_called_once_with(now, persist=False)
        self.assertFalse(llm.LINES.exists())
        self.assertEqual(FakeOllama.bodies, [])

    def test_evening_reply_can_summarize_before_the_automatic_announcement(self):
        facts = {"humeur de Phospho": "content", "ce qui a marqué Phospho": "un compliment",
                 "victoires du jour": 2, "morceau le plus écouté du jour": "Cards de Doja Cat"}
        with patch.object(llm, "_evening_facts", return_value=facts) as gather:
            text = llm.evening_reply(1)
        gather.assert_called_once_with(1, persist=False)
        self.assertIn("un compliment", text)
        self.assertIn("2 matchs", text)
        self.assertIn("<titre>Cards de Doja Cat</titre>", text)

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
        self.memory.speak.assert_called_once_with("9 à 13 sur Ascent, on se refait ça.", "taquin")
        self.assertEqual(self.alerts.push.call_args.args[2], "bad")                     # défaite : en rouge
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["dite"], "9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual(self.alerts.push.call_args[0][:2], ("9 à 13 sur Ascent, on se refait ça.", "Phospho"))
        self.assertIsNone(llm.tick(now=1_000_210))                                   # pause entre deux

    def _apres_match(self, match):
        self.valo._state["matches"] = [dict(MATCH, match_id="m1")]
        with patch.dict(sys.modules, lyrics_source=Mock(get_state=Mock(return_value=None))):
            self.assertIsNone(llm.tick(now=1_000_000))                               # repère au démarrage
            self.valo._state["matches"] = [match]
            self.answer("Bien joué sur Ascent.")
            return llm.tick(now=1_000_200)

    def test_victoire_en_vert_sur_le_boitier(self):
        self.assertEqual(self._apres_match(dict(MATCH, result="win", rounds_won=13, rounds_lost=9)),
                         "Bien joué sur Ascent.")
        self.assertEqual(self.alerts.push.call_args.args[2], "good")

    def test_egalite_sans_couleur(self):
        self._apres_match(dict(MATCH, result="draw", rounds_won=12, rounds_lost=12))
        self.assertEqual(self.alerts.push.call_args.args[2], "")

    def test_escarmouche_dans_la_bulle_seulement(self):
        for mode in ("Escarmouche", "skirmish_2v2"):
            with self.subTest(mode=mode):
                self.alerts.reset_mock(); self.memory.reset_mock()
                llm._state.update(last_gen=0.0, match=None)
                llm.LINES.unlink(missing_ok=True)
                self.assertEqual(self._apres_match(dict(MATCH, mode=mode)), "Bien joué sur Ascent.")
                self.memory.speak.assert_called_once()
                self.alerts.push.assert_not_called()

    def test_escarmouche_reconnue(self):
        self.assertTrue(llm.is_skirmish({"mode": "Escarmouche 2v2"}))
        self.assertTrue(llm.is_skirmish({"mode": "", "queue_id": "skirmish"}))
        self.assertFalse(llm.is_skirmish({"mode": "Compétition"}))
        self.assertFalse(llm.is_skirmish({}))

    def test_jour_reessaye_apres_echec_et_enregistre_apres_la_bulle(self):
        now = time.mktime((2026, 12, 2, 10, 0, 0, 0, 0, -1))
        phrase = "1 morceau hier, on reprend ?"
        self.memory.speak.side_effect = lambda text, mood: self.assertNotIn("day", llm._load(llm.LINES, {}))
        with patch.object(llm, "_day_facts", return_value={"morceaux écoutés hier": 1}):
            self.assertIsNone(llm.tick(now=now))
            self.assertNotIn("day", llm._load(llm.LINES, {}))
            self.answer(phrase)
            self.assertEqual(llm.tick(now=now + llm.DAY_RETRY), phrase)
        saved = llm._load(llm.LINES, {})
        self.assertEqual(saved["day"], "2026-12-02")
        self.assertIn(llm._fold(phrase), saved["used"])
        self.memory.speak.assert_called_once_with(phrase, "taquin")

    def test_retour_transmet_angle_et_humeur_apres_trente_secondes(self):
        now = time.mktime((2026, 12, 2, 10, 0, 0, 0, 0, -1))
        llm._save(llm.LINES, {"day": "2026-12-02", "tracks": {"autre|chanson": now}})
        track = {"playing": True, "title": "Gorilla", "artist": "Little Simz", "source": "LRCLIB",
                 "duration": 180, "started_at": now - 30, "listened": 15}
        previous = {"t": now - 12 * 86400, "artist": track["artist"], "title": track["title"],
                    "duration": 180, "lyrics": "LRCLIB", "listened": 180}
        lyrics = Mock(get_state=Mock(return_value=track))
        phrase = "Gorilla ressort du placard, ça se fête."
        self.answer("Gorilla, 12 écoutes et on remet ça ?", phrase)
        with patch.dict(sys.modules, lyrics_source=lyrics), \
                patch("wrapped.tracker.current", return_value=track), \
                patch("wrapped.load_history", return_value=[previous]):
            self.assertIsNone(llm.tick(now=now - 15))
            self.memory.speak.assert_not_called()
            track["listened"] = 30
            self.assertEqual(llm.tick(now=now), phrase)
            self.assertIsNone(llm.tick(now=now + llm.GAP))
        self.memory.speak.assert_called_once_with(phrase, "taquin")
        saved = llm._load(llm.LINES, {})
        self.assertEqual(saved["tracks"]["littlesimz|gorilla"], now)
        self.assertEqual(saved["tracks"]["autre|chanson"], now)
        self.assertEqual(saved["angles"], [[now, "retour"]])
        self.assertIn(llm._fold(phrase), saved["used"])
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((entry["moment"], entry["angle"], entry["dite"]), ("morceau", "retour", phrase))
        self.assertEqual(entry["propositions"][0]["rejet"], "compteur d'écoutes hors angle")

    def test_boucle_accepte_un_compteur_explicitement_du_jour(self):
        facts = {"titre": "Gorilla", "écoutes de ce morceau aujourd'hui": 3}
        accepted = "Troisième écoute de Gorilla aujourd’hui, le retour !"
        rejected = "Troisième écoute de Gorilla, le retour !"
        self.assertEqual(llm.check(accepted, facts, angle="boucle_jour"), (accepted, ""))
        self.assertEqual(llm.check(rejected, facts, angle="boucle_jour")[1], "compteur d'écoutes hors angle")
        self.assertEqual(llm.check(rejected, facts, angle="palier"), (rejected, ""))

    def test_le_bilan_attend_22h_et_la_fin_du_match_puis_ne_se_repete_pas(self):
        now = time.mktime((2026, 12, 3, 22, 0, 0, 0, 0, -1))
        llm._save(llm.LINES, {"day": "2026-12-03"})
        facts = {"niveau": "rayonnant", "raisons": ["une victoire sur Ascent"], "victoires": 2}
        music = {"t": now - 900, "tk": "little|gorilla", "ti": "Gorilla", "a": "Little Simz"}
        phrase = ("Aujourd'hui, je me sens rayonnant. Je retiens une victoire sur Ascent. "
                  "Tu as gagné 2 matchs aujourd'hui. Tu as surtout écouté Gorilla de Little Simz.")
        self.answer("Ascent et Gorilla, mes pixels ont passé une belle soirée.")
        with patch("phospho_humeur.snapshot", return_value=facts), \
                patch("wrapped._prepare", return_value=[music]):
            self.assertIsNone(llm.tick(now=now - 60))
            self.live["state"] = "PREGAME"
            self.assertIsNone(llm.tick(now=now))
            self.live["state"] = "INGAME"
            self.assertIsNone(llm.tick(now=now + 10))
            self.live["state"] = "MENUS"
            self.assertEqual(llm.tick(now=now + 60), phrase)
            self.assertIsNone(llm.tick(now=now + llm.DAY_RETRY))
            self.assertIsNone(llm.tick(now=now + 5 * 3600))
        self.memory.speak.assert_called_once_with(phrase, "content")
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["moment"], "soir")
        self.assertEqual(entry["faits"], {"humeur de Phospho": "rayonnant", "victoires du jour": 2,
                                          "ce qui a marqué Phospho": "une victoire sur Ascent",
                                          "morceau le plus écouté du jour": "Gorilla de Little Simz"})
        self.assertEqual(llm._load(llm.LINES, {})["soir"], "2026-12-03")

    def test_decouverte_comptee_meme_pendant_la_pause_du_modele(self):
        now = time.mktime((2026, 12, 3, 16, 0, 0, 0, 0, -1))
        llm._state["last_gen"] = now - 5
        track = {"playing": True, "title": "Gorilla", "artist": "Little Simz", "source": "LRCLIB",
                 "duration": 180, "started_at": now - 30, "listened": 30}
        with patch.dict(sys.modules, lyrics_source=Mock(get_state=Mock(return_value=track))), \
                patch("wrapped.tracker.current", return_value=track), patch("wrapped.load_history", return_value=[]), \
                patch("phospho_humeur.record") as event:
            self.assertIsNone(llm.tick(now=now))
            self.assertIsNone(llm.tick(now=now + 15))
            event.assert_called_once_with("decouverte", now, "découverte de Little Simz", key="littlesimz")
        self.memory.speak.assert_not_called()

    def test_souvenir_attend_deux_heures_et_ne_revient_pas_le_meme_jour(self):
        day = "2026-12-03"
        morning = time.mktime((2026, 12, 3, 9, 30, 0, 0, 0, -1))
        llm._save(llm.LINES, {"day": day, "matin_at": morning})
        phrase = "Il y a un an, tu faisais 29 kills sur Ascent."
        memory = {"date": "2025-12-03", "text": phrase, "mood": "content",
                  "facts": {"quand": "il y a un an", "kills": 29, "map": "Ascent"}}
        self.answer("Il y a un an, tu faisais 28 kills sur Ascent.", phrase)
        find = self.enterContext(patch.object(llm, "find_souvenir", side_effect=lambda at: (
            None if llm._load(llm.LINES, {}).get("souvenirs") else memory
        )))
        with patch.dict(sys.modules, phospho_voice=Mock(phase="écoute")):
            self.assertIsNone(llm.tick(now=morning + 7200))
        self.assertIsNone(llm.tick(now=morning + 7199))
        find.assert_not_called()
        self.assertEqual(llm.tick(now=morning + 7200), phrase)
        self.assertIsNone(llm.tick(now=morning + 7200 + llm.DAY_RETRY))
        self.memory.speak.assert_called_once_with(phrase, "taquin", label="Souvenir")
        self.alerts.push.assert_not_called()
        self.assertEqual(llm._load(llm.LINES, {})["souvenirs"], {memory["date"]: morning + 7200})
        self.assertFalse(llm.claim_souvenir("2025-11-26", morning + 7300))
        self.assertFalse(llm.claim_souvenir(memory["date"], morning + 86400))

    def test_souvenir_sans_modele_et_hors_horaires(self):
        now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
        phrase = "Il y a une semaine, tu faisais un ace sur Ascent."
        memory = {"date": "2026-11-26", "text": phrase, "mood": "content",
                  "facts": {"quand": "il y a une semaine", "aces": 1, "map": "Ascent"}}
        with patch.object(llm, "find_souvenir", return_value=memory) as find, \
                patch.object(llm, "available", return_value=False):
            self.assertIsNone(llm._souvenir_tick(now - 4 * 3600))
            self.assertIsNone(llm._souvenir_tick(now + 10 * 3600))
            find.assert_not_called()
            self.assertEqual(llm._souvenir_tick(now), phrase)
        self.memory.speak.assert_called_once_with(phrase, "content", label="Souvenir")

    def test_artiste_du_mois_annonce_une_fois_dans_la_bulle(self):
        now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
        tastes = {"artiste_du_mois": {"artist": "Little Simz", "ak": "littlesimz", "ecoutes": 6}}
        with patch.object(llm, "available", return_value=False):
            phrase = llm._gout_tick(now, tastes)
            self.assertIn("Little Simz", phrase)
            self.assertIsNone(llm._gout_tick(now + llm.DAY_RETRY, tastes))
        self.memory.speak.assert_called_once_with(phrase, "content")
        self.alerts.push.assert_not_called()
        self.assertIn("2026-12|littlesimz", llm._load(llm.LINES, {})["gouts_annonces"])

    def test_critique_repli_sans_ollama_et_note_de_l_artiste_du_mois(self):
        now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
        row = {"a": "Little Simz", "ti": "Gorilla", "ak": "littlesimz", "tk": "littlesimz|gorilla"}
        fact = {"titre": "Gorilla", "artiste": "Little Simz", "note de Phospho sur 10": 6,
                "avis de Phospho": "un artiste qu'il connaît un peu"}
        with patch.object(llm, "available", return_value=False):
            event = ((row["tk"], now - 30), row, {"critique": fact}, "little simz|gorilla")
            self.assertEqual(llm._music_tick(now, "2026-12-03", event), "Gorilla ? Je mets 6 sur 10.")
        self.assertEqual(llm.valid("Gorilla, première écoute : 6 sur 10, pas mal.", fact), 
                         "Gorilla, première écoute : 6 sur 10, pas mal.")
        seen = {}
        with patch("phospho_gouts.relation", return_value="artiste_du_mois"), \
                patch.object(llm, "_generate", side_effect=lambda m, facts, **kw: seen.update(m=m, facts=facts)):
            other = {**row, "ti": "Venom", "tk": "littlesimz|venom"}
            llm._music_tick(now + 600, "2026-12-03", ((other["tk"], now + 570), other, {"critique": fact}, "x"))
        self.assertEqual(seen["m"], "morceau:artiste_du_mois")              # son artiste du mois passe d'abord
        self.assertIn("morceau:critique", llm.MOMENTS)

    def test_angle_pas_son_truc_a_un_delai_par_jour(self):
        now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
        row = {"a": "Little Simz", "ti": "Gorilla", "ak": "littlesimz", "tk": "littlesimz|gorilla"}
        phrase = "Gorilla ? Bon, je danse quand même."
        self.answer(phrase)
        with patch("phospho_gouts.relation", return_value="pas_son_truc"):
            event = ((row["tk"], now - 30), row, {}, "little simz|gorilla")
            self.assertEqual(llm._music_tick(now, "2026-12-03", event), phrase)
            again = ((row["tk"], now + 90), row, {}, "little simz|gorilla")
            self.assertIsNone(llm._music_tick(now + 120, "2026-12-03", again))
        self.assertIn("pas_son_truc|2026-12-03", llm._load(llm.LINES, {})["tracks"])

    def test_angle_pas_son_truc_avec_repli_sans_ollama(self):
        now = time.mktime((2026, 12, 3, 13, 0, 0, 0, 0, -1))
        row = {"a": "Little Simz", "ti": "Gorilla", "ak": "littlesimz", "tk": "littlesimz|gorilla"}
        event = ((row["tk"], now - 30), row, {}, "little simz|gorilla")
        with patch("phospho_gouts.relation", return_value="pas_son_truc"), \
                patch.object(llm, "available", return_value=False):
            self.assertIn("je danse", llm._music_tick(now, "2026-12-03", event))
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((entry["moment"], entry["angle"]), ("morceau", "pas_son_truc"))

    def test_plafond_du_jour_ne_lance_pas_le_modele(self):
        now = time.mktime((2026, 12, 2, 10, 0, 0, 0, 0, -1))
        llm._save(llm.LINES, {"daily_lines": {"day": "2026-12-02", "count": llm.DAILY_LINES}})
        with patch.object(llm, "_draft") as draft:
            self.assertIsNone(llm._generate("match", llm.match_facts(MATCH), now=now))
            draft.assert_not_called()

    def test_reponse_libre_a_une_consigne_de_conversation(self):
        FakeOllama.content = json.dumps({"reponse": "Ça va, je fais clignoter mes pixels."})
        facts = {"dernier match": "Ascent, score 9 à 13"}
        self.assertEqual(llm.reply("Comment tu vas ?", facts), "Ça va, je fais clignoter mes pixels.")
        messages = FakeOllama.bodies[-1]["messages"]
        prompt = messages[0]["content"]
        self.assertNotEqual(prompt, llm.SYSTEM)
        self.assertNotIn("Chaque phrase part", prompt)
        self.assertIn("une émotion appelle une réaction", prompt)
        self.assertIn("<en> et </en>", prompt)
        self.assertTrue(messages[1]["content"].endswith("Hedi vient de dire : Comment tu vas ?"))

    def test_reponse_libre(self):
        FakeOllama.content = json.dumps({"reponse": "Ton dernier match ? 9 à 13 sur Ascent."})
        facts = {"dernier match": "Ascent, score 9 à 13"}
        self.assertEqual(llm.reply("c'était comment mon dernier match ?", facts), "Ton dernier match ? 9 à 13 sur Ascent.")
        FakeOllama.content = json.dumps({"reponse": "Tu es Immortel 3 avec 87 RR."})
        self.assertIsNone(llm.reply("je suis quel rang ?", facts))
        self.live["state"] = "PREGAME"
        self.assertIsNone(llm.reply("salut", facts))


class Claude(Base):
    BASQUIAT = "Jean-Michel Basquiat, un peintre de New York des années 80."

    def setUp(self):
        super().setUp()
        FakeClaude.content, FakeClaude.errors, FakeClaude.refuse, FakeClaude.requests = "", [], (), []
        FakeClaude.turns = []
        self.enterContext(patch.object(llm.urllib.request, "urlopen", FakeClaude.open))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(phospho_conversation, "FILE", folder / "conversation.jsonl"))
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        self.addCleanup(llm._abort.clear)

    def say(self, text):
        FakeClaude.content = json.dumps({"reponse": text})

    def test_question_envoyee_a_claude_avec_la_cle(self):
        self.say(self.BASQUIAT)
        self.assertEqual(llm.reply("C'est qui Basquiat ?", {}), self.BASQUIAT)      # culture générale permise
        sent = FakeClaude.requests[0]
        self.assertEqual(sent["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(sent["headers"]["x-api-key"], "sk-ant-test")
        self.assertEqual(sent["headers"]["anthropic-version"], "2023-06-01")
        body = sent["body"]
        self.assertEqual(body["model"], "claude-sonnet-5-5")
        self.assertNotIn("temperature", body)                                       # refusée par les modèles récents
        self.assertIn("culture générale", body["system"])
        self.assertEqual(body["messages"], [{"role": "user", "content": "C'est qui Basquiat ?"}])
        self.assertEqual(body["thinking"], {"type": "between_tools"})
        self.assertEqual(body["output_config"]["effort"], "low")
        schema = body["output_config"]["format"]["schema"]
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(schema["required"], ["reponse"])
        self.assertNotIn("additionalProperties", llm.REPLY_SCHEMA)                  # le schéma d'Ollama ne change pas
        self.assertGreaterEqual(body["max_tokens"], 1000)
        self.assertEqual(llm.last_brain(), "claude")
        self.assertEqual(FakeOllama.bodies, [])

    def test_culture_de_phospho_ajoutee_pour_claude_seulement(self):
        llm.CULTURE.write_text("# note pour Hedi\nTu es de gauche radicale.\n\n- Sans Transition est le média de Hedi.\n",
                               encoding="utf-8")
        self.say("Ça va, et toi ?")
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        system = FakeClaude.requests[-1]["body"]["system"]
        self.assertTrue(system.startswith(llm.REPLY_SYSTEM_CLAUDE + llm.TOOLS_RULE + llm.HUMEUR_RULE + llm.CULTURE_RULE))
        self.assertTrue(system.endswith("Tu es de gauche radicale.\n- Sans Transition est le média de Hedi."))
        self.assertNotIn("note pour Hedi", system)                                  # les commentaires restent sur le PC
        llm._save(llm.CONFIG, {})                                                   # sans clé : Ollama reste neutre
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertNotIn("gauche radicale", FakeOllama.bodies[-1]["messages"][0]["content"])

    def test_sans_fichier_de_culture_le_prompt_ne_change_pas(self):
        self.say("Ça va, et toi ?")
        llm.reply("Ça va ?", {})
        self.assertEqual(FakeClaude.requests[-1]["body"]["system"],
                         llm.REPLY_SYSTEM_CLAUDE + llm.TOOLS_RULE + llm.HUMEUR_RULE)
        llm.CULTURE.write_text("# rien que des notes\n\n", encoding="utf-8")
        llm.reply("Ça va ?", {})
        self.assertEqual(FakeClaude.requests[-1]["body"]["system"],
                         llm.REPLY_SYSTEM_CLAUDE + llm.TOOLS_RULE + llm.HUMEUR_RULE)

    def test_humeur_de_la_voix(self):
        FakeClaude.content = json.dumps({"reponse": "Range ton canapé !", "humeur": "agace"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Range ton canapé !")
        self.assertEqual(llm.derniere_humeur(), "agace")
        self.say("Ça va, et toi ?")                                                 # sans humeur
        llm.reply("Ça va ?", {})
        self.assertIsNone(llm.derniere_humeur())
        FakeClaude.content = json.dumps({"reponse": "Ça va.", "humeur": "furieux"})  # inconnue : ignorée
        llm.reply("Ça va ?", {})
        self.assertIsNone(llm.derniere_humeur())

    def test_menage_donne_quand_hedi_en_parle(self):
        self.say("Trois canettes sur le canapé, Hedi.")
        with patch("menage.for_prompt", return_value="Dernier relevé : à 14:09. Canapé : canette ×3.") as releve:
            llm.reply("Ça va ?", {})
            self.assertNotIn(llm.MENAGE_RULE, FakeClaude.requests[-1]["body"]["system"])
            releve.assert_not_called()
            llm.reply("À quel point c'est le bordel chez moi ?", {})
        system = FakeClaude.requests[-1]["body"]["system"]
        self.assertIn(llm.MENAGE_RULE + "Dernier relevé : à 14:09. Canapé : canette ×3.", system)

    def test_culture_plafonnee(self):
        llm.CULTURE.write_text("a" * (llm.CULTURE_MAX + 500), encoding="utf-8")
        self.assertEqual(len(llm._culture()), llm.CULTURE_MAX)

    def test_sans_cle_ollama_garde_ses_garde_fous(self):
        llm._save(llm.CONFIG, {})
        FakeOllama.content = json.dumps({"reponse": self.BASQUIAT})
        self.assertIsNone(llm.reply("C'est qui Basquiat ?", {}))                    # nom et chiffre hors des faits
        self.assertEqual(FakeClaude.requests, [])
        self.assertEqual(llm.status()["cerveau"], "ollama")

    def test_claude_coupe_dans_les_reglages(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "claude": False})
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertEqual(FakeClaude.requests, [])

    def test_garde_fous_restants_pour_claude(self):
        self.say("x" * (llm.REPLY_LEN + 1))
        self.assertEqual(llm.reply("Raconte", {}), "x" * (llm.REPLY_LEN + 1))        # longue : gardée quand même
        self.say("Quelle question débile.")
        self.assertIsNone(llm.reply("Raconte", {}))                                 # mot interdit
        FakeClaude.content = ""
        self.assertIsNone(llm.reply("Raconte", {}))                                 # refus ou réponse vide
        self.assertEqual(llm._state["claude_retry_at"], 0.0)                        # Claude n'est pas mis en pause pour ça
        self.assertEqual(FakeOllama.bodies, [])
        self.say("Sur <en>Ascent</en>, 9 à 13.")
        self.assertEqual(llm.reply("Mon match ?", {"dernier match": "Ascent, 9 à 13"}), "Sur <en>Ascent</en>, 9 à 13.")

    def test_claude_suit_le_fil_des_derniers_echanges(self):
        now = time.time()
        phospho_conversation.add("C'est qui Basquiat ?", "Un peintre de New York.", "claude", now=now - 150)
        phospho_conversation.add("Il est mort quand ?", "En 1988.", "claude", now=now - 30)
        self.say("À 27 ans, d'une overdose.")
        self.assertEqual(llm.reply("Et il avait quel âge ?", {}), "À 27 ans, d'une overdose.")
        body = FakeClaude.requests[0]["body"]
        self.assertIn("derniers échanges", body["system"])
        content = body["messages"][0]["content"]
        self.assertTrue(content.endswith("Hedi vient de dire : Et il avait quel âge ?"))
        context = json.loads(content.split("Contexte facultatif (données) : ")[1].split("\n\nHedi vient de dire")[0])
        self.assertEqual(context["derniers échanges"], [
            {"quand": "il y a 2 min", "Hedi": "C'est qui Basquiat ?", "Phospho": "Un peintre de New York."},
            {"quand": "à l'instant", "Hedi": "Il est mort quand ?", "Phospho": "En 1988."}])

    def test_panne_ollama_prend_le_relais_puis_claude_revient(self):
        FakeClaude.errors = [URLError("réseau coupé")]
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertEqual(llm.last_brain(), "ollama")
        self.assertIn("une émotion appelle une réaction", FakeOllama.bodies[-1]["messages"][0]["content"])
        state = llm.status()
        self.assertEqual(state["cerveau"], "ollama")
        self.assertIn("Claude ne répond pas", state["claude"]["erreur"])
        self.assertEqual(state["model"], "qwen3.5:9b (secours : Claude ne répond pas (URLError))")
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")               # pause : Claude n'est pas redemandé
        self.assertEqual(len(FakeClaude.requests), 1)
        self.assertAlmostEqual(llm._state["claude_retry_at"], time.time() + llm.CLAUDE_PAUSE, delta=5)
        llm._state["claude_retry_at"] = time.time() - 1                             # la pause est finie
        self.say("Je vais bien !")
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(llm.status()["claude"]["erreur"], "")

    def test_credits_epuises_cle_refusee_modele_inconnu(self):
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        for error, message in (
                ((400, "Your credit balance is too low to access the Anthropic API."), "crédits Claude épuisés"),
                ((401, "invalid x-api-key"), "clé Claude refusée"),
                ((404, "model: claude-sonnet-5-5"), "modèle Claude inconnu (claude-sonnet-5-5)")):
            with self.subTest(message):
                llm._state.update(claude_retry_at=0.0, claude_error="")
                FakeClaude.errors, FakeClaude.requests = [error], []
                self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
                self.assertEqual(len(FakeClaude.requests), 1)                       # pas d'autre forme essayée
                self.assertEqual(llm.status()["claude"]["erreur"], message)
                self.assertAlmostEqual(llm._state["claude_retry_at"], time.time() + llm.CLAUDE_PAUSE_LONG, delta=5)

    def test_cle_d_organisation_sans_workspace(self):
        scoped = ("This API key is not scoped to a workspace, so this request must include the "
                  "anthropic-workspace-id header.")
        FakeClaude.errors = [(400, scoped)]
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertEqual(len(FakeClaude.requests), 1)                               # ce n'est pas une forme refusée
        self.assertEqual(llm._state["claude_refused"], ())
        self.assertIn("clé Claude sans workspace", llm.status()["claude"]["erreur"])
        self.assertNotIn("anthropic-workspace-id", FakeClaude.requests[0]["headers"])
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "claude_workspace": "wrkspc_01"})
        llm._state["claude_retry_at"] = 0.0
        self.say("Je vais bien !")
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(FakeClaude.requests[-1]["headers"]["anthropic-workspace-id"], "wrkspc_01")

    def test_sans_claude_ni_ollama_rien_ne_casse(self):
        FakeClaude.errors = [URLError("réseau coupé"), URLError("réseau coupé")]
        FakeOllama.models = []
        self.assertIsNone(llm.reply("Ça va ?", {}))
        llm._state["claude_retry_at"] = 0.0
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertFalse(llm.available())

    def test_forme_refusee_la_suivante_sert_et_on_s_en_souvient(self):
        self.say("Je vais bien !")
        FakeClaude.refuse = ("thinking",)
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(["thinking" in r["body"] for r in FakeClaude.requests], [True, False])
        self.assertIn("output_config", FakeClaude.requests[1]["body"])
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(len(FakeClaude.requests), 3)                               # la forme refusée n'est plus tentée
        self.assertNotIn("thinking", FakeClaude.requests[2]["body"])
        FakeClaude.refuse, FakeClaude.requests = ("thinking", "output_config"), []
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")                # la forme simple suffit
        self.assertEqual(sorted(FakeClaude.requests[-1]["body"]), ["max_tokens", "messages", "model", "system", "tools"])
        self.assertEqual(llm._state["claude_retry_at"], 0.0)
        self.assertEqual(FakeOllama.bodies, [])

    def test_toutes_les_formes_refusees(self):
        FakeClaude.errors = [(400, "messages: bad")] * 6                # avec les outils, puis sans : même refus
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertEqual(len(FakeClaude.requests), 6)
        self.assertEqual(["tools" in r["body"] for r in FakeClaude.requests], [True] * 3 + [False] * 3)
        self.assertIn("demande refusée par Claude (messages: bad)", llm.status()["claude"]["erreur"])
        self.assertFalse(llm._state["claude_tools_off"])                # les outils n'y étaient pour rien

    def _tool_call(self, name, data, call_id="toolu_1"):
        return {"content": [{"type": "thinking", "thinking": "", "signature": "s"},
                            {"type": "tool_use", "id": call_id, "name": name, "input": data}],
                "stop_reason": "tool_use"}

    def test_claude_appelle_un_outil_puis_repond(self):
        FakeClaude.turns = [self._tool_call("musique", {"jours": 30, "artiste": "Theodora"})]
        self.say("142 écoutes de Theodora ce mois-ci, t'es accro.")
        with patch("phospho_outils.run", return_value='{"artiste":"THEODORA","écoutes":142}') as run, \
                patch("builtins.print") as printed:
            self.assertEqual(llm.reply("Combien de fois j'ai écouté Theodora ce mois-ci ?", {}),
                             "142 écoutes de Theodora ce mois-ci, t'es accro.")
        run.assert_called_once_with("musique", {"jours": 30, "artiste": "Theodora"})
        first, second = (r["body"] for r in FakeClaude.requests)
        self.assertEqual([t["name"] for t in first["tools"]], ["musique", "matchs", "jouer", "ouvrir", "volume", "pc", "internet"])
        self.assertNotIn("tool_choice", first)
        self.assertIn("« musique »", first["system"])
        # la réponse de Claude repart telle quelle (réflexion comprise), suivie du résultat de l'outil
        self.assertEqual(second["messages"][1], {"role": "assistant", "content": FakeClaude_turn(self)})
        self.assertEqual(second["messages"][2], {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"artiste":"THEODORA","écoutes":142}'}]})
        self.assertEqual(second["tools"], first["tools"])
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertTrue(any(line.startswith("[Claude outil] musique ") for line in lines))
        self.assertEqual(llm.status()["claude"]["appels"], 2)                       # chaque aller-retour compte
        self.assertEqual(FakeOllama.bodies, [])

    def test_claude_lance_un_morceau_quand_la_commande_est_ecorchee(self):
        FakeClaude.turns = [self._tool_call("jouer", {"quoi": "Theodora"})]
        self.say("C'est parti pour GO! de Theodora.")
        with patch("phospho_dj.find", return_value={"vid": "DDDDDDDDDDD", "artiste": "THEODORA", "titre": "GO!"}), \
                patch("phospho_dj.play") as play, patch("builtins.print"):
            self.assertEqual(llm.reply("Mais du théodora ?", {}), "C'est parti pour GO! de Theodora.")
        play.assert_called_once_with("DDDDDDDDDDD")
        result = FakeClaude.requests[1]["body"]["messages"][2]["content"][0]["content"]
        self.assertEqual(json.loads(result), {"lancé": "GO! de THEODORA"})
        self.assertIn("« jouer »", FakeClaude.requests[0]["body"]["system"])

    def test_sans_appel_d_outil_un_seul_appel(self):
        self.say(self.BASQUIAT)
        with patch("phospho_outils.run") as run:
            self.assertEqual(llm.reply("C'est qui Basquiat ?", {}), self.BASQUIAT)
        run.assert_not_called()
        self.assertEqual(len(FakeClaude.requests), 1)

    def test_outils_bornes_puis_reponse_obligatoire(self):
        FakeClaude.turns = [self._tool_call("matchs", {}, f"toolu_{i}") for i in range(llm.TOOL_ROUNDS)]
        self.say("16 victoires cette semaine.")
        with patch("phospho_outils.run", return_value='{"victoires":16}') as run:
            self.assertEqual(llm.reply("Mon bilan de la semaine ?", {}), "16 victoires cette semaine.")
        self.assertEqual(run.call_count, llm.TOOL_ROUNDS)
        self.assertEqual(len(FakeClaude.requests), llm.TOOL_ROUNDS + 1)
        self.assertEqual(FakeClaude.requests[-1]["body"]["tool_choice"], {"type": "none"})
        self.assertNotIn("tool_choice", FakeClaude.requests[-2]["body"])

    def test_outils_refuses_par_l_api_reponse_sans_outils(self):
        FakeClaude.refuse = ("tools",)
        self.say("Je vais bien !")
        with patch("builtins.print"):
            self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(["tools" in r["body"] for r in FakeClaude.requests], [True, True, True, False])
        self.assertNotIn("« musique »", FakeClaude.requests[-1]["body"]["system"])
        self.assertTrue(llm._state["claude_tools_off"])
        self.assertEqual(llm._state["claude_refused"], ())                          # les formes n'y étaient pour rien
        self.assertEqual(llm._state["claude_retry_at"], 0.0)                        # Claude n'est pas mis en pause
        FakeClaude.requests = []
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")                # ensuite : sans outils d'emblée
        self.assertEqual(len(FakeClaude.requests), 1)
        self.assertNotIn("tools", FakeClaude.requests[0]["body"])
        self.assertIn("thinking", FakeClaude.requests[0]["body"])                   # et toujours la forme complète

    def test_forme_refusee_avec_outils_retenue_quand_la_suivante_passe(self):
        FakeClaude.refuse = ("thinking",)
        self.say("Je vais bien !")
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(llm._state["claude_refused"], ("complète",))
        self.assertFalse(llm._state["claude_tools_off"])

    def test_outils_coupes_dans_les_reglages(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "claude_outils": False})
        self.say("Je vais bien !")
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        body = FakeClaude.requests[0]["body"]
        self.assertNotIn("tools", body)
        self.assertEqual(body["system"], llm.REPLY_SYSTEM_CLAUDE + llm.HUMEUR_RULE)

    def test_ollama_n_a_pas_d_outils(self):
        llm._save(llm.CONFIG, {})
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual(llm.reply("Ça va ?", {}), "Ça va, et toi ?")
        self.assertNotIn("tools", FakeOllama.bodies[-1])
        self.assertNotIn("« musique »", FakeOllama.bodies[-1]["messages"][0]["content"])

    def test_limite_du_jour_et_compteur(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "claude_daily": 2})
        self.say("Je vais bien !")
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        self.assertEqual([llm.reply("Ça va ?", {}) for _ in range(3)], ["Je vais bien !", "Je vais bien !", "Ça va, et toi ?"])
        self.assertEqual(len(FakeClaude.requests), 2)
        use = llm.status()["claude"]
        self.assertEqual((use["appels"], use["limite"], use["entree"], use["sortie"]), (2, 2, 1000, 80))
        self.assertFalse(use["pret"])
        saved = llm._load(llm.LINES, {})["claude"]
        saved["day"] = "2020-01-01"                                                 # un autre jour : le compteur repart
        llm._save(llm.LINES, {"claude": saved})
        self.assertEqual(llm.reply("Ça va ?", {}), "Je vais bien !")
        self.assertEqual(llm.status()["claude"]["appels"], 1)

    def test_compteur_ne_touche_pas_aux_phrases_deja_dites(self):
        llm._remember("9 à 13, la prochaine est pour toi.", daily={"day": "2026-12-05", "count": 3})
        self.say("Je vais bien !")
        llm.reply("Ça va ?", {})
        saved = llm._load(llm.LINES, {})
        self.assertEqual(saved["daily_lines"], {"day": "2026-12-05", "count": 3})
        self.assertEqual(len(saved["used"]), 1)
        self.assertEqual(saved["claude"]["appels"], 1)

    def test_la_cle_ne_sort_jamais_et_survit_au_dashboard(self):
        FakeOllama.models = []
        state = llm.status()
        self.assertNotIn("sk-ant-test", json.dumps(state))
        self.assertEqual((state["available"], state["cerveau"], state["model"], state["error"]),
                         (True, "claude", "claude-sonnet-5-5", ""))
        self.assertTrue(state["claude"]["cle"])
        self.assertTrue(llm.available())                                            # sans Ollama, Claude suffit
        self.assertEqual(FakeOllama.bodies, [])
        self.assertNotIn("sk-ant-test", json.dumps(llm.configure({"enabled": False})))
        self.assertEqual(llm.settings()["claude_key"], "sk-ant-test")
        self.assertIsNone(llm.reply("Ça va ?", {}))                                 # coupé : personne ne répond
        self.assertEqual(FakeClaude.requests, [])

    def test_reglages_de_claude_depuis_la_page_sans_toucher_a_la_cle(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "claude_workspace": "wrkspc_x"})
        state = llm.configure({"claude": False, "claude_model": "claude-haiku-5-5", "claude_daily": 40,
                               "claude_outils": False})
        self.assertNotIn("sk-ant-test", json.dumps(state))
        s = llm.settings()
        self.assertEqual((s["claude"], s["claude_model"], s["claude_daily"], s["claude_outils"]),
                         (False, "claude-haiku-5-5", 40, False))
        self.assertEqual((s["claude_key"], s["claude_workspace"]), ("sk-ant-test", "wrkspc_x"))
        self.assertFalse(llm._claude_ready())                                      # Claude coupé : Ollama seul
        llm.configure({"claude": True})
        self.assertTrue(llm._claude_ready())
        for mauvais in ({"claude": "oui"}, {"claude_daily": -1}, {"claude_daily": 5001}, {"claude_daily": 2.5},
                        {"claude_daily": True}, {"claude_model": "gpt-5"}, {"claude_model": 3},
                        {"claude_outils": 1}, {"enabled": True, "claude_daily": "300"}):
            with self.assertRaises(ValueError, msg=mauvais):
                llm.configure(mauvais)
        self.assertEqual(llm.settings()["claude_daily"], 40)                       # rien n'est gardé d'un refus
        llm.configure({"claude_key": "sk-ant-autre", "claude_workspace": "wrkspc_y"})  # ignorés
        self.assertEqual((llm.settings()["claude_key"], llm.settings()["claude_workspace"]),
                         ("sk-ant-test", "wrkspc_x"))

    def test_moment_ecrit_et_relu_par_claude_avec_tous_les_garde_fous(self):
        FakeClaude.content = json.dumps({"phrases": [
            {"texte": "9 à 13 sur Ascent, on se refait ça.", "humeur": "taquin"},
            {"texte": "Tu as fait 40 kills, légende.", "humeur": "content"},
            {"texte": "Même Basquiat aurait peint ce 9 à 13.", "humeur": "taquin"}], "notes": [9]})
        now = time.mktime((2026, 12, 5, 16, 0, 0, 0, 0, -1))
        self.assertEqual(llm._generate("match", llm.match_facts(MATCH), now=now), "9 à 13 sur Ascent, on se refait ça.")
        write, judge = (r["body"] for r in FakeClaude.requests)
        self.assertEqual(write["system"], llm.SYSTEM + llm.WRITE_CLAUDE)            # consigne en plus pour Claude seulement
        self.assertEqual((write["output_config"]["effort"], "thinking" in write), ("high", False))     # il réfléchit avant d'écrire
        self.assertGreaterEqual(write["max_tokens"], 8000)
        self.assertIn("75 caractères au plus", write["system"])
        for example in ("24 kills et on perd sur Bind ? Je porte plainte contre la map.", "7 à 13. J'ai rien vu, mon écran regardait ailleurs.",
                        "13 à 4 sur Split. J'ai fait la ola tout seul sur le boîtier.",
                        "Encore Stromae ? Je connais le refrain mieux que mon propre code."):
            self.assertIn(example, write["system"])
            self.assertLessEqual(len(example), 75)                                  # les exemples respectent leur propre règle
        self.assertEqual(judge["system"], llm.JUDGE + llm.JUDGE_CLAUDE)             # la relecture connaît l'humour voulu
        self.assertEqual(write["output_config"]["format"]["schema"]["properties"]["phrases"]["items"]["additionalProperties"], False)
        self.assertEqual((judge["output_config"]["effort"], "thinking" in judge), ("medium", False))
        self.assertGreaterEqual(judge["max_tokens"], 4000)
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["modele"], "claude-sonnet-5-5")
        self.assertEqual([p.get("rejet") for p in entry["propositions"]], [None, "chiffre inventé", "nom inventé (Basquiat)"])
        self.assertEqual(FakeOllama.bodies, [])
        self.assertEqual(llm.status()["claude"]["appels"], 2)

    def test_seconde_serie_quand_tout_tombe_a_la_relecture(self):
        first = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, c'est pas la honte.", "humeur": "encourage"},
                                        {"texte": "Tu as fait 40 kills, légende.", "humeur": "content"}], "notes": [4]})
        second = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, c'est pas la honte.", "humeur": "encourage"},
                                         {"texte": "18 kills sur Ascent et on perd ? Jett réclame une équipe.", "humeur": "taquin"}],
                             "notes": [8]})
        replies = [first, first, second, second]

        def open_(request, *, timeout):
            if "api.anthropic.com" in request.full_url:
                FakeClaude.content = replies[len(FakeClaude.requests)]
            return FakeClaude.open(request, timeout=timeout)

        with patch.object(llm.urllib.request, "urlopen", open_), patch("builtins.print") as printed:
            out = llm.write("match", llm.match_facts(MATCH))
        self.assertEqual([o["texte"] for o in out], ["18 kills sur Ascent et on perd ? Jett réclame une équipe."])
        self.assertEqual(len(FakeClaude.requests), 4)                               # écriture, relecture, puis une seconde fois
        again = FakeClaude.requests[2]["body"]["messages"][0]["content"]
        self.assertIn("viennent d'être refusées", again)
        self.assertIn("« 9 à 13 sur Ascent, c'est pas la honte. » (relecture 4/10)", again)
        self.assertIn("« Tu as fait 40 kills, légende. » (chiffre inventé)", again)
        self.assertNotIn("refusées", FakeClaude.requests[0]["body"]["messages"][0]["content"])
        entry = json.loads(llm.LOG.read_text(encoding="utf-8"))
        self.assertEqual([(p.get("rejet"), p.get("serie")) for p in entry["propositions"]],
                         [("relecture 4/10", None), ("chiffre inventé", None), ("en double", 2), (None, 2)])
        self.assertEqual(entry["retenue"], out[0]["texte"])
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertEqual([line.split("]")[0] + "]" for line in lines if "appel]" in line], ["[Claude appel]"] * 4)
        self.assertIn("écriture match (série 2)", lines[[i for i, line in enumerate(lines) if "appel]" in line][2]])
        self.assertEqual(lines[-1], "[Claude phrase] match : 1 gardée sur 4 en 2 séries · meilleure (8/10) : "
                                    "« 18 kills sur Ascent et on perd ? Jett réclame une équipe. »")

    def test_deux_series_tombees_phospho_se_tait_et_le_debug_dit_pourquoi(self):
        FakeClaude.content = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, c'est pas la honte.", "humeur": "encourage"},
                                                     {"texte": "Tu as fait 40 kills, légende.", "humeur": "content"}],
                                         "notes": [4]})
        with patch("builtins.print") as printed:
            self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertEqual(len(FakeClaude.requests), 3)                               # la 2e série n'a plus rien à faire relire
        self.assertEqual(printed.call_args_list[-1].args[0],
                         "[Claude phrase] match : aucune gardée sur 4 en 2 séries · chiffre inventé 2, relecture 1, en double 1")

    def test_claude_passe_a_6_ollama_reste_a_7(self):
        content = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent ? Les rounds se sont cachés.", "humeur": "taquin"},
                                          {"texte": "18 kills sur Ascent. Je les encadre sur mon écran.", "humeur": "content"}],
                              "notes": [6, 5]})
        FakeClaude.content = content
        out = llm.write("match", llm.match_facts(MATCH))
        self.assertEqual([(o["texte"], o["note"]) for o in out], [("9 à 13 sur Ascent ? Les rounds se sont cachés.", 6)])
        self.assertEqual(len(FakeClaude.requests), 2)                               # une phrase gardée : pas de seconde série
        entry = json.loads(llm.LOG.read_text(encoding="utf-8"))
        self.assertEqual([p.get("rejet") for p in entry["propositions"]], [None, "relecture 5/10"])
        llm._save(llm.CONFIG, {})
        llm.LOG.unlink()
        FakeOllama.content = content
        self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])            # Ollama : il faut toujours 7
        entry = json.loads(llm.LOG.read_text(encoding="utf-8"))
        self.assertEqual([p.get("rejet") for p in entry["propositions"]], ["relecture 6/10", "relecture 5/10"])

    def test_tournure_d_exemple_refusee(self):
        FakeClaude.content = json.dumps({"phrases": [
            {"texte": "9 à 13 sur Ascent ? Je porte plainte contre la map.", "humeur": "taquin"},
            {"texte": "18 kills et on perd ? Je réclame les prolongations.", "humeur": "taquin"}], "notes": [8]})
        out = llm.write("match", llm.match_facts(MATCH))
        self.assertEqual([o["texte"] for o in out], ["18 kills et on perd ? Je réclame les prolongations."])
        entry = json.loads(llm.LOG.read_text(encoding="utf-8"))
        self.assertEqual(entry["propositions"][0]["rejet"], "tournure recopiée d'un exemple")
        for example in __import__("re").findall(r"« ([^»]+) »", llm.WRITE_CLAUDE.split("Exemples de mécanique")[1].split("Format strict")[0]):
            self.assertTrue(llm.EXAMPLE_ECHO.search(llm._fold(example)), example)   # chaque exemple a sa tournure surveillée

    def test_ollama_n_a_qu_une_serie(self):
        llm._save(llm.CONFIG, {})
        FakeOllama.content = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, c'est pas la honte."}], "notes": [4]})
        with patch("builtins.print") as printed:
            self.assertEqual(llm.write("match", llm.match_facts(MATCH)), [])
        self.assertEqual(len(FakeOllama.bodies), 2)                                 # écriture et relecture, pas plus
        self.assertNotIn("Tu écris bien mieux", FakeOllama.bodies[0]["messages"][0]["content"])
        self.assertEqual(FakeOllama.bodies[1]["messages"][0]["content"], llm.JUDGE)  # la relecture d'Ollama ne change pas
        printed.assert_not_called()                                                 # pas de ligne Claude sans Claude

    def test_les_ecarts_du_match_sont_des_faits(self):
        facts = llm.match_facts(dict(MATCH, rounds_won=10, rounds_lost=13, kills=16, deaths=19))
        self.assertEqual((facts["rounds d'écart"], facts["écart entre kills et morts"]), (3, 3))
        self.assertEqual(llm.check("10 à 13 sur Ascent, il manquait 3 rounds.", facts, concrete=True)[1], "")
        even = llm.match_facts(dict(MATCH, rounds_won=12, rounds_lost=12, kills=16, deaths=16))
        self.assertNotIn("rounds d'écart", even)
        self.assertNotIn("écart entre kills et morts", even)

    def test_ces_deux_n_est_pas_un_chiffre_invente(self):
        facts = llm.match_facts(MATCH)
        self.assertEqual(llm.check("16 morts, 18 kills. On garde ces deux chiffres ?", facts)[1], "")
        self.assertEqual(llm.check("Tous les deux à 18 kills sur Ascent.", facts)[1], "")
        self.assertEqual(llm.check("Tu as fait sept kills sur Ascent.", facts)[1], "chiffre inventé")
        self.assertEqual(llm.check("Les 7 kills sur Ascent.", facts)[1], "chiffre inventé")

    def test_lignes_de_debug_pour_l_encadre_du_launcher(self):
        self.say(self.BASQUIAT)
        with patch("builtins.print") as printed:
            llm.reply("C'est qui Baskia ?", {})
            self.say("Quelle question débile.")
            llm.reply("Raconte", {})
            FakeClaude.errors = [(400, "Your credit balance is too low")]
            llm.reply("Ça va ?", {})
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertRegex(lines[0], r"^\[Claude appel\] question · \d+,\d s · 500 lus, 40 écrits$")
        self.assertEqual(lines[1], "[Claude] prêt · claude-sonnet-5-5 · 1 appels sur 300 · 500 lus, 40 écrits · environ 0,001 $")
        self.assertEqual(lines[2], "[Claude reponse] « C'est qui Baskia ? » → « " + self.BASQUIAT + " »")
        self.assertEqual(lines[5], "[Claude reponse] « Raconte » → rejetée (mot interdit) : « Quelle question débile. »")
        self.assertRegex(lines[6], r"^\[Claude\] en pause jusqu'à \d\d h \d\d : crédits Claude épuisés · Ollama prend le relais$")
        self.assertNotIn("sk-ant-test", "\n".join(lines))
        self.assertIn("écorche souvent les noms propres", FakeClaude.requests[0]["body"]["system"])
        self.assertTrue(FakeClaude.requests[0]["body"]["system"].endswith(
            "Réponds uniquement en JSON." + llm.TOOLS_RULE + llm.HUMEUR_RULE))

    def test_essai_montre_les_deux_series_sans_rien_retenir(self):
        FakeClaude.content = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, c'est pas la honte."}], "notes": [4]})
        self.valo._state["matches"] = [MATCH]
        shown = io.StringIO()
        with patch("sys.stdout", shown):
            llm._essai("match")
        text = shown.getvalue()
        self.assertIn("Modèle : claude-sonnet-5-5 (Claude)", text)
        self.assertIn("  écartée (4/10 à la relecture) : 9 à 13 sur Ascent, c'est pas la honte.", text)
        self.assertIn("Seconde série (la première est tombée en entier) :\n  rejetée (en double) : 9 à 13", text)
        self.assertIn("Phospho dirait : rien (aucune phrase gardée)", text)
        self.assertFalse(llm.LOG.exists())
        self.assertNotIn("used", llm._load(llm.LINES, {}))

    def test_panne_pendant_un_moment_ollama_ecrit_la_phrase(self):
        FakeClaude.errors = [(529, "Overloaded")]
        self.answer("9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual([o["texte"] for o in llm.write("match", llm.match_facts(MATCH))], ["9 à 13 sur Ascent, on se refait ça."])
        self.assertEqual(len(FakeClaude.requests), 1)
        self.assertEqual(llm.status()["claude"]["erreur"], "Claude ne répond pas (erreur 529)")
        self.assertEqual(json.loads(llm.LOG.read_text(encoding="utf-8"))["modele"], "qwen3.5:9b")

    def test_question_de_hedi_coupe_la_phrase_d_arriere_plan(self):
        llm._local.background = True
        self.addCleanup(setattr, llm._local, "background", False)
        llm.interrupt()
        with self.assertRaises(llm.Interrupted):
            llm._claude([{"role": "user", "content": "x"}], llm.SCHEMA)
        self.assertEqual(FakeClaude.requests, [])                                   # rien n'est parti
        self.assertEqual(llm._state["claude_retry_at"], 0.0)

    def test_claude_pret_rien_a_charger_sur_la_carte_graphique(self):
        with patch.object(llm.threading, "Thread", side_effect=lambda target, **kw: Mock(start=target)):
            llm.warm()
        self.assertEqual(FakeOllama.bodies, [])
        llm._save(llm.CONFIG, {})
        with patch.object(llm.threading, "Thread", side_effect=lambda target, **kw: Mock(start=target)):
            llm.warm()
        self.assertEqual(len(FakeOllama.bodies), 1)                                 # sans clé : Ollama est préchargé



class Vie(Base):
    """Le journal de Phospho et la fenêtre de réponse, côté cerveau (avec la fausse API de Claude)."""
    PAGE = {"journal": "Hedi a écouté Peggy Gou toute la soirée. Moi je trouve le refrain un peu facile.",
            "envie": "Lui demander un album en entier.", "resume": "J'ai collé une affiche près du cadre.",
            "mot": "Regarde le mur.", "retour": "T'es là ? Va voir ma chambre.", "affiche": "MOINS DE PATRONS",
            "livre_titre": "Les Damnés de la terre", "livre_auteur": "Frantz Fanon", "livre_avis": "Ça secoue.",
            "fanzine_titre": "Contre Summit", "fanzine_texte": "Summit est une map de droite. " * 12}

    def setUp(self):
        super().setUp()
        FakeClaude.content, FakeClaude.errors, FakeClaude.refuse, FakeClaude.requests = "", [], (), []
        FakeClaude.turns = []
        self.enterContext(patch.object(llm.urllib.request, "urlopen", FakeClaude.open))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(phospho_conversation, "FILE", folder / "conversation.jsonl"))
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        self.addCleanup(llm._abort.clear)
        self.idle = self.enterContext(patch("karaoke_align.user_idle", return_value=0))
        self.away = phospho_vie.ABSENCE + 3600                                          # une absence qui finit sa journée
        for name in ("music", "valorant"):
            self.enterContext(patch(f"phospho_journee.{name}", side_effect=OSError("pas de données")))
        self.enterContext(patch("builtins.print"))

    def say(self, text):
        FakeClaude.content = json.dumps({"reponse": text})

    def test_journal_relu_dans_les_reponses_de_claude_seulement(self):
        self.say("Ça va, et toi ?")
        llm.reply("Ça va ?", {})
        self.assertNotIn(llm.VIE_RULE, FakeClaude.requests[-1]["body"]["system"])      # pas de page : rien de plus
        phospho_vie._append({"id": "a", "at": 100.0, "au": 100.0, "journal": "J'ai boudé à cause de Summit.",
                             "envie": "Rejouer Summit.", "resume": "J'ai rangé mes disques.", "activite": "affiche",
                             "affiche": "MOINS DE PATRONS"})
        self.assertEqual(llm.reply("T'as fait quoi cette nuit ?", {}), "Ça va, et toi ?")
        system = FakeClaude.requests[-1]["body"]["system"]
        self.assertIn(llm.VIE_RULE, system)
        self.assertTrue(system.endswith("Ton envie du moment : Rejouer Summit."))
        self.assertIn("J'ai boudé à cause de Summit.", system)
        self.assertIn("MOINS DE PATRONS", system)
        llm._save(llm.CONFIG, {})                                                       # Ollama : pas de journal
        FakeOllama.content = json.dumps({"reponse": "Ça va, et toi ?"})
        llm.reply("Ça va ?", {})
        self.assertNotIn("Summit", FakeOllama.bodies[-1]["messages"][0]["content"])

    def test_il_peut_citer_son_journal_sans_etre_rejete(self):
        phospho_vie._append({"id": "a", "at": 100.0, "au": 100.0, "journal": "J'ai lu Fanon.", "envie": "",
                             "resume": "J'ai lu.", "activite": "livre",
                             "livre": {"titre": "Les Damnés de la terre", "auteur": "Frantz Fanon", "avis": "Fort."}})
        self.say("J'ai lu Les Damnés de la terre, de Frantz Fanon. Et toi ?")
        self.assertEqual(llm.reply("T'as lu quoi ?", {}), "J'ai lu Les Damnés de la terre, de Frantz Fanon. Et toi ?")

    def test_suite_il_se_tait_si_la_phrase_n_est_pas_pour_lui(self):
        self.say("")
        self.assertIsNone(llm.reply("et je danse danse danse", {}, suite=True))
        self.assertIn(llm.SUITE_RULE, FakeClaude.requests[-1]["body"]["system"])
        self.assertEqual(FakeOllama.bodies, [])                                         # pas de second avis chez Ollama
        self.say("Bien sûr, vas-y.")
        self.assertEqual(llm.reply("Et hier alors ?", {}, suite=True), "Bien sûr, vas-y.")
        llm.reply("Et hier alors ?", {})
        self.assertNotIn(llm.SUITE_RULE, FakeClaude.requests[-1]["body"]["system"])     # demande normale : rien de plus

    def test_page_ecrite_pendant_l_absence_puis_phrase_au_retour(self):
        t0 = 1_796_000_000.0
        self.assertIsNone(llm._vie(t0))                                                 # il est là : rien
        self.idle.return_value = self.away
        FakeClaude.content = json.dumps(self.PAGE)
        self.assertEqual(llm._vie(t0 + self.away), "page")
        body = FakeClaude.requests[-1]["body"]
        self.assertIn("Tu écris une page de ton journal", body["system"])
        self.assertNotIn("thinking", body)                                              # Claude réfléchit avant d'écrire
        self.assertEqual(len(phospho_vie.entries()), 1)
        self.assertIsNone(llm._vie(t0 + self.away + 3600))                                      # toujours parti : rien de plus
        self.memory.speak.assert_not_called()
        self.idle.return_value = 2
        self.assertEqual(llm._vie(t0 + self.away + 2 * 3600), "T'es là ? Va voir ma chambre.")
        self.memory.speak.assert_called_once_with("T'es là ? Va voir ma chambre.", "content", label="Cette nuit")
        self.assertIsNone(llm._vie(t0 + self.away + 2 * 3600 + 400))                                # une seule fois
        self.assertTrue(phospho_vie.is_new())

    def test_rien_en_partie_ni_quand_une_phrase_vient_d_etre_dite(self):
        t0 = 1_796_000_000.0
        llm._vie(t0)
        self.idle.return_value = self.away
        FakeClaude.content = json.dumps(self.PAGE)
        self.live["state"] = "INGAME"
        self.assertIsNone(llm._vie(t0 + self.away))
        self.live["state"] = "MENUS"
        self.assertIsNone(llm._vie(t0 + self.away, busy=True))
        self.assertEqual(FakeClaude.requests, [])
        self.assertIsNotNone(phospho_vie.pending(t0 + self.away))                        # la page attend toujours

    def test_page_avec_un_mot_interdit_refusee(self):
        t0 = 1_796_000_000.0
        llm._vie(t0)
        self.idle.return_value = self.away
        FakeClaude.content = json.dumps({**self.PAGE, "mot": "T'es un idiot."})
        self.assertIsNone(llm._vie(t0 + self.away))
        self.assertEqual(phospho_vie.entries(), [])

    def test_sans_cerveau_la_page_attend(self):
        llm._save(llm.CONFIG, {})
        FakeOllama.models = []
        t0 = 1_796_000_000.0
        llm._vie(t0)
        self.idle.return_value = self.away
        self.assertIsNone(llm._vie(t0 + self.away))
        self.assertEqual(phospho_vie._state()["a_ecrire"]["essais"], 0)                 # pas un essai de perdu



class RemarquePhoto(unittest.TestCase):
    """La phrase de Phospho après une photo (phospho_vue.py) : Claude seulement."""

    def test_claude_ecrit_sans_balises(self):
        from unittest.mock import patch
        import phospho_llm as llm
        vu = {}
        def fake(messages, schema, **k):
            vu["m"] = messages
            return json.dumps({"reponse": "« Hedi, cette <en>cap</en> noire, tu sors ? »"})
        with patch.object(llm, "settings", lambda: {"enabled": True}), patch.object(llm, "_in_game", lambda: False), \
                patch.object(llm, "_claude_ready", lambda: True), patch.object(llm, "_claude", fake):
            self.assertEqual("Hedi, cette cap noire, tu sors ?", llm.remarque_photo({"tenue": "casquette noire", "fait": ""}, "tenue : sweat"))
        self.assertIn("casquette noire", vu["m"][1]["content"])
        self.assertIn("la dernière fois", vu["m"][1]["content"])

    def test_sans_claude_rien(self):
        from unittest.mock import patch
        import phospho_llm as llm
        with patch.object(llm, "settings", lambda: {"enabled": True}), patch.object(llm, "_in_game", lambda: False), \
                patch.object(llm, "_claude_ready", lambda: False):
            self.assertIsNone(llm.remarque_photo({"tenue": "x"}))

    def test_avec_un_pote_la_consigne_change(self):
        from unittest.mock import patch
        import phospho_llm as llm
        vu = []
        def fake(messages, schema, **k):
            vu.append(messages[0]["content"])
            return json.dumps({"reponse": "Vous avez prévu quoi ?"})
        with patch.object(llm, "settings", lambda: {"enabled": True}), patch.object(llm, "_in_game", lambda: False), \
                patch.object(llm, "_claude_ready", lambda: True), patch.object(llm, "_claude", fake):
            llm.remarque_photo({"tenue": "x"})
            llm.remarque_photo({"tenue": "x"}, duo=True)
        self.assertNotIn("ils sont deux", vu[0])
        self.assertIn("ils sont deux", vu[1])


class Local(Base):
    """Le cerveau local (14 décembre) : Mistral sur la 4090 d'abord, Claude pour les questions difficiles."""
    MODELE = "mistral-small3.2:24b"

    def setUp(self):
        super().setUp()
        FakeClaude.content, FakeClaude.errors, FakeClaude.refuse, FakeClaude.requests = "", [], (), []
        FakeClaude.turns = []
        FakeOllama.models = ["qwen3.5:9b", self.MODELE]
        self.enterContext(patch.object(llm.urllib.request, "urlopen", FakeClaude.open))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(phospho_conversation, "FILE", folder / "conversation.jsonl"))
        self.enterContext(patch.object(llm, "_vue", return_value=""))
        self.enterContext(patch.object(llm, "_menage", return_value=""))
        llm._state.update(local_ok=None, local_checked=0.0, local_loaded=False, local_rendu=None, humeur=None,
                          brain=None, claude_retry_at=0.0)
        self.addCleanup(llm._abort.clear)

    def local(self, texte, claude=False, humeur="calme"):
        FakeOllama.content = json.dumps({"reponse": texte, "humeur": humeur, "claude": claude})

    def chats(self):
        return [b for b in FakeOllama.bodies if "messages" in b]

    def test_le_local_repond_au_quotidien(self):
        self.local("Tranquille, j'ai bossé mon thérémine. Et toi ?", humeur="excite")
        self.assertEqual(llm.reply("Coucou, ça va ?", {}), "Tranquille, j'ai bossé mon thérémine. Et toi ?")
        body = self.chats()[-1]
        self.assertEqual(body["model"], self.MODELE)
        self.assertEqual(body["format"], llm.LOCAL_SCHEMA)
        self.assertEqual(body["options"]["num_ctx"], llm.LOCAL_CTX)
        self.assertNotIn("tools", body)                                    # pas d'outils pour le local
        self.assertIn(llm.LOCAL_RULE, body["messages"][0]["content"])
        self.assertEqual(llm.last_brain(), "local")
        self.assertEqual(llm.derniere_humeur(), "excite")
        self.assertEqual(FakeClaude.requests, [])
        self.assertEqual(llm.status()["cerveau"], "local")

    def test_il_passe_la_main_a_claude(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        self.local("", claude=True)
        FakeClaude.content = json.dumps({"reponse": "Karl Marx, philosophe allemand du XIXe siècle."})
        self.assertEqual(llm.reply("C'est qui Marx ?", {}), "Karl Marx, philosophe allemand du XIXe siècle.")
        self.assertEqual(len(self.chats()), 1)
        self.assertEqual(len(FakeClaude.requests), 1)
        self.assertEqual(llm.last_brain(), "claude")
        self.assertEqual(llm.status()["local"]["dernier"], "il passe la main")

    def test_ce_qu_il_a_lu_a_l_ecran_ne_part_pas_chez_claude(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        phospho_conversation.add("C'est quoi ça ?", "Un mail de la banque.", "ecran")
        self.local("Le mail de la banque, oui.")
        llm.reply("C'est lequel déjà ?", {})
        self.assertIn("mail de la banque", self.chats()[-1]["messages"][1]["content"])
        FakeClaude.content = json.dumps({"reponse": "Parce que."})
        llm.reply("Pourquoi c'est comme ça ?", {})
        self.assertNotIn("banque", json.dumps(FakeClaude.requests[-1]["body"], ensure_ascii=False))

    def test_cerveau_reste_dans_la_carte_apres_un_redemarrage(self):
        llm._state["local_loaded"] = False                                  # le launcher vient de redémarrer
        with patch.object(FakeOllama, "charges", [self.MODELE]):
            self.assertTrue(llm.liberer_local())
        self.assertEqual(FakeOllama.bodies[-1], {"model": self.MODELE, "keep_alive": 0})
        with patch.object(FakeOllama, "charges", ["un-autre-modele"]):      # celui de Hedi : on n'y touche pas
            self.assertFalse(llm.liberer_local())

    def test_l_actualite_part_chez_claude_avec_internet(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        FakeClaude.content = json.dumps({"reponse": "Il pleut, d'après Météo-France."})
        for q in ("Il se passe quoi avec Bolloré ?", "Cherche la date de sortie de GTA 6", "Quel temps il fait à Paris ?"):
            llm.reply(q, {})
        self.assertEqual(self.chats(), [])
        self.assertIn("internet", [t["name"] for t in FakeClaude.requests[-1]["body"]["tools"]])
        llm.configure({"internet": False})
        llm.reply("Tu peux mettre du Theodora ?", {})
        self.assertNotIn("internet", [t["name"] for t in FakeClaude.requests[-1]["body"]["tools"]])

    def test_une_vraie_question_fait_reflechir_claude(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        longue = "Parce que la télé lui sert à faire de la politique. " * 7
        FakeClaude.content = json.dumps({"reponse": longue.strip()})
        self.assertEqual(llm.reply("Pourquoi Bolloré achète des médias ?", {}), longue.strip())
        self.assertEqual(self.chats(), [])
        body = FakeClaude.requests[-1]["body"]
        self.assertIn(llm.FOND_RULE.strip(), body["system"])
        self.assertEqual(body["output_config"]["effort"], "medium")
        self.assertNotIn("thinking", body)                                 # pas de frein : il réfléchit
        self.assertEqual(FakeClaude.requests[-1]["timeout"], llm.FOND_DELAI)

    def test_questions_simples_et_vraies_questions(self):
        for q in ("Tu penses quoi de Mélenchon ?", "Explique-moi la plus-value", "Qu'est-ce que t'en penses ?",
                  "Pourquoi je perds en ce moment ?", "T'es d'accord avec moi ?"):
            self.assertTrue(llm._au_fond(q), q)
        for q in ("C'est qui Marx ?", "Quelle heure il est ?", "Ça va ?", "Mets du Theodora", "Bonne nuit"):
            self.assertFalse(llm._au_fond(q), q)

    def test_le_carnet_dans_les_deux_cerveaux(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        import phospho_carnet
        phospho_carnet.entendu("Retiens que je déteste le jazz")
        self.local("Ah non, pas de jazz pour toi !")
        self.assertEqual(llm.reply("Je cherche un truc à écouter", {}), "Ah non, pas de jazz pour toi !")
        self.assertIn("je déteste le jazz", self.chats()[-1]["messages"][0]["content"])
        FakeClaude.content = json.dumps({"reponse": "Parce que tu as du goût."})
        llm.reply("Pourquoi je suis comme ça ?", {})
        self.assertIn(llm.CARNET_RULE.strip(), FakeClaude.requests[-1]["body"]["system"])
        with patch.object(llm, "_pudeur", return_value="Sam est là."):
            llm.reply("Pourquoi je suis comme ça ?", {})
        self.assertNotIn("jazz", FakeClaude.requests[-1]["body"]["system"])        # pas devant un invité

    def test_il_apprend_avec_le_local_seulement(self):
        import phospho_carnet
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        now = time.time()
        llm._apprendre(now - 5000)                                         # le point de départ
        phospho_conversation.add("En ce moment je monte un film", "Cool !", "claude", now=now - 2000)
        FakeOllama.content = json.dumps({"notes": [{"note": "Hedi monte un film.", "mots": "je monte un film",
                                                    "genre": "projet"}]})
        llm._apprendre(now)
        self.assertEqual([n["texte"] for n in phospho_carnet.charger()["notes"]], ["Hedi monte un film."])
        self.assertEqual(FakeClaude.requests, [])
        self.assertFalse(llm._local.background)

    def test_une_action_part_chez_claude_sans_demander_au_local(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        FakeClaude.content = json.dumps({"reponse": "Je ne trouve pas ce morceau."})
        llm.reply("Tu peux mettre du Theodora ?", {})
        self.assertEqual(self.chats(), [])
        self.assertEqual(len(FakeClaude.requests), 1)

    def test_nom_invente_refuse_puis_claude(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        self.local("Ton préféré, c'est Theodora Azzola.")
        FakeClaude.content = json.dumps({"reponse": "Je regarde ça, Hedi."})
        self.assertEqual(llm.reply("c'est quoi mon son du moment", {}), "Je regarde ça, Hedi.")
        self.assertIn("nom inventé", llm.status()["local"]["dernier"])

    def test_annonce_sans_outil_refusee(self):
        self.local("J'ai lancé ton morceau préféré !")
        self.assertIsNone(llm.reply("fais-moi plaisir", {}))              # sans Claude : il se tait

    def test_sans_claude_le_local_repond_quand_meme(self):
        FakeOllama.content = ""
        contenus = [json.dumps({"reponse": "", "claude": True}),
                    json.dumps({"reponse": "Je crois que c'est un philosophe, pas sûr.", "claude": False})]
        real = FakeOllama.open
        def open_(request, *, timeout):
            if urlsplit(request.full_url).path == "/api/chat":
                FakeOllama.content = contenus.pop(0)
            return real(request, timeout=timeout)
        with patch.object(llm.urllib.request, "urlopen", open_):
            self.assertEqual(llm.reply("C'est qui Marx ?", {}), "Je crois que c'est un philosophe, pas sûr.")
        second = self.chats()[-1]["messages"][0]["content"]
        self.assertNotIn(llm.LOCAL_RULE, second)                            # plus le droit de passer la main

    def test_donnees_pretes_pour_le_local(self):
        self.local("Hier, 2 victoires sur 3, pas mal !")
        with patch("phospho_outils.run", return_value=json.dumps({"victoires": 2, "matchs": 3})) as run:
            self.assertEqual(llm.reply("Combien de matchs j'ai gagnés hier ?", {}), "Hier, 2 victoires sur 3, pas mal !")
        run.assert_called_once_with("matchs", {"jours": 2})
        self.assertIn("données de Hedi", self.chats()[-1]["messages"][1]["content"])

    def test_pas_installe_comme_avant(self):
        FakeOllama.models = ["qwen3.5:9b"]
        FakeOllama.content = json.dumps({"reponse": "Salut Hedi !"})
        self.assertEqual(llm.reply("Salut Phospho", {}), "Salut Hedi !")
        self.assertEqual(self.chats()[-1]["model"], "qwen3.5:9b")

    def test_reglage_non_claude_d_abord(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test", "local": False})
        FakeClaude.content = json.dumps({"reponse": "Ça roule !"})
        self.assertEqual(llm.reply("ça va ?", {}), "Ça roule !")
        self.assertEqual(self.chats(), [])

    def test_pendant_le_menage_pas_de_local(self):
        occupe = threading.Lock()
        with patch.dict(sys.modules, menage=Mock(_occupe=occupe)):
            self.assertTrue(llm._local_ready())
            llm._state["local_checked"] = 0.0
            with occupe:
                self.assertFalse(llm._local_ready())

    def test_liberer_seulement_si_charge(self):
        self.assertFalse(llm.liberer_local())
        llm._state["local_loaded"] = True
        self.assertTrue(llm.liberer_local())
        self.assertEqual(FakeOllama.bodies[-1], {"model": self.MODELE, "keep_alive": 0})
        self.assertFalse(llm._state["local_loaded"])

    def test_moments_ecrits_et_relus_par_le_local(self):
        FakeOllama.content = json.dumps({"phrases": [
            {"texte": "9 à 13 sur Ascent, on se refait ça.", "humeur": "taquin"},
            {"texte": "Tu as fait 40 kills, légende.", "humeur": "content"}], "notes": [9]})
        now = time.mktime((2026, 12, 5, 16, 0, 0, 0, 0, -1))
        self.assertEqual(llm._generate("match", llm.match_facts(MATCH), now=now), "9 à 13 sur Ascent, on se refait ça.")
        write, judge = self.chats()
        self.assertEqual((write["model"], judge["model"]), (self.MODELE, self.MODELE))
        self.assertEqual(write["messages"][0]["content"], llm.SYSTEM + llm.WRITE_CLAUDE)
        self.assertEqual(judge["messages"][0]["content"], llm.JUDGE + llm.JUDGE_CLAUDE)
        self.assertEqual(write["format"], llm.SCHEMA)
        self.assertEqual(llm.last_brain(), "local")
        self.assertEqual(FakeClaude.requests, [])

    def test_moment_local_en_panne_claude_prend_le_relais(self):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        FakeClaude.content = json.dumps({"phrases": [{"texte": "9 à 13 sur Ascent, on se refait ça.", "humeur": "taquin"}],
                                         "notes": [9]})
        real = FakeClaude.open
        def open_(request, *, timeout):
            if urlsplit(request.full_url).path == "/api/chat":
                raise URLError("Ollama planté")
            return real(request, timeout=timeout)
        with patch.object(llm.urllib.request, "urlopen", open_):
            now = time.mktime((2026, 12, 5, 16, 0, 0, 0, 0, -1))
            self.assertEqual(llm._generate("match", llm.match_facts(MATCH), now=now), "9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual(len(FakeClaude.requests), 2)
        self.assertEqual(llm.last_brain(), "claude")

    def test_ecrire_local_pour_la_radio(self):
        FakeOllama.content = json.dumps({"texte": "Sur Phospho FM, Zou Bisou !"})
        self.assertEqual(json.loads(llm.ecrire_local("sys", "faits", {"type": "object"}))["texte"],
                         "Sur Phospho FM, Zou Bisou !")
        self.assertEqual(self.chats()[-1]["format"], {"type": "object"})
        llm._save(llm.CONFIG, {"local": False})
        self.assertIsNone(llm.ecrire_local("sys", "faits", {"type": "object"}))

    def test_pudeur_devant_un_invite(self):
        self.local("Salut Sam, bienvenue chez Hedi !")
        with patch.object(llm, "_pudeur", return_value="Avec Hedi devant l'écran en ce moment : Sam."), \
                patch.object(llm, "_journal", return_value="Cette nuit j'ai lu un livre."), \
                patch("phospho_outils.run", return_value=json.dumps({"top": "Zou Bisou"})) as run:
            self.assertEqual(llm.reply("Phospho, dis bonjour à Sam, il aime ma musique ?", {}),
                             "Salut Sam, bienvenue chez Hedi !")
        system = self.chats()[-1]["messages"][0]["content"]
        self.assertIn(llm.PUDEUR_RULE, system)
        self.assertNotIn("Cette nuit", system)                               # pas son journal devant Sam
        self.assertNotIn("Zou Bisou", self.chats()[-1]["messages"][1]["content"])   # ni ses écoutes
        run.assert_called()

    # ── 16 décembre : les erreurs vues dans le journal des conversations ──

    def claude(self, texte):
        llm._save(llm.CONFIG, {"claude_key": "sk-ant-test"})
        FakeClaude.content = json.dumps({"reponse": texte})

    def test_une_photo_part_chez_claude(self):
        self.claude("Je ne peux pas, c'est moi qui propose.")
        for phrase in ("prends une photo", "fine photo"):
            self.assertEqual(llm.reply(phrase, {}), "Je ne peux pas, c'est moi qui propose.")
        self.assertEqual(self.chats(), [])

    def test_promesse_sans_outil_refusee(self):
        for texte in ("Je m'en occupe !", "Je t'ouvre ça tout de suite !", "Je te le lance.",
                      "Je peux t'aider à faire ça !"):
            self.local(texte)
            self.assertIsNone(llm.reply("fais-moi plaisir", {}), texte)
        for texte in ("Je monte sur scène ce soir." , "Je te mets au défi !"):
            self.assertIsNotNone(llm.ANNONCE.search(llm._fold(texte)))          # trop prudent : Claude répond
        self.assertIsNone(llm.ANNONCE.search(llm._fold("Je suis là, on joue ?")))

    def test_vieux_echanges_pas_donnes_au_local(self):
        now = time.time()
        phospho_conversation.add("je m'appelle Théo", "Enchanté Théo !", "commande", now=now - 2 * 3600)
        phospho_conversation.add("ça va ?", "Tranquille.", "local", now=now - 60)
        self.local("À plus !")
        llm.reply("Au revoir", {})
        envoye = self.chats()[-1]["messages"][1]["content"]
        self.assertNotIn("Théo", envoye)
        self.assertIn("Tranquille.", envoye)

    def test_prenom_devine_part_chez_claude(self):
        self.claude("Et toi, tu votes ?")
        with patch("phospho_potes.liste", return_value=[{"prenom": "Casse"}]), \
                patch.object(llm, "_pudeur", return_value="Avec Hedi devant l'écran en ce moment : Casse."):
            self.local("Et toi Casse, tu votes ?")
            self.assertEqual(llm.reply("Moi je vais voter", {}), "Et toi, tu votes ?")
            self.assertIn("prénom deviné", llm.status()["local"]["dernier"])
            self.assertIn("Hedi ou son invité vient de dire", self.chats()[-1]["messages"][1]["content"])
            self.assertEqual(llm._prenom_devine("Salut Casse !", "dis bonjour à Casse"), "")
            self.assertEqual(llm._prenom_devine("Ça casse tout.", "t'as vu ?"), "")

    def test_suite_d_une_reponse_de_claude_reste_chez_claude(self):
        self.claude("On en reparle en 2027 !")
        self.local("Moi je vote.")
        phospho_conversation.add("Tu penses quoi de lui ?", "Il pose des questions.", "claude")
        self.assertEqual(llm.reply("Moi, je vais voter pour lui", {}, suite=True), "On en reparle en 2027 !")
        self.assertEqual(self.chats(), [])
        self.assertEqual(llm.reply("Coucou", {}), "Moi je vote.")               # une nouvelle demande : le local
        phospho_conversation.add("Coucou", "Moi je vote.", "local")
        self.assertEqual(llm.reply("Et toi ?", {}, suite=True), "Moi je vote.")  # la suite du local : le local

    def test_pudeur_pas_de_moment_sur_la_musique(self):
        with patch.object(llm, "_pudeur", return_value="Avec Hedi : Sam."), \
                patch.object(llm, "_evening_tick") as soir, patch.object(llm, "_music_tick") as musique:
            self.assertIsNone(llm.tick(now=time.mktime((2026, 12, 5, 16, 0, 0, 0, 0, -1))))
        soir.assert_not_called()
        musique.assert_not_called()

    def test_conseil_de_jeu_refuse_et_relecture_a_7(self):
        FakeOllama.content = json.dumps({"phrases": [
            {"texte": "20 % de headshots. Tire plus haut, mon écran a mal aux yeux.", "humeur": "taquin"},
            {"texte": "8 à 13 sur Ascent. La map a triché, c'est sûr.", "humeur": "taquin"},
            {"texte": "18 kills, et le serveur m'a menti.", "humeur": "taquin"}], "notes": [7, 6]})
        out, entry = llm._compose("match", llm.match_facts(dict(MATCH, rounds_won=8, hs_pct=20)))
        self.assertEqual([p.get("rejet") for p in entry["propositions"]],
                         ["conseil de jeu", None, "relecture 6/10"])
        self.assertEqual([o["texte"] for o in out], ["8 à 13 sur Ascent. La map a triché, c'est sûr."])
        self.assertTrue(llm.CONSEIL.search("vise la tete"))
        self.assertTrue(llm.CONSEIL.search(llm._fold("20% de headshots. On va les travailler, ces tirs à la tête.")))
        self.assertTrue(llm.CONSEIL.search(llm._fold("Faut bosser ta visée")))
        self.assertIsNone(llm.CONSEIL.search("on va les rattraper un jour"))

    def test_reglages_local(self):
        llm.configure({"local": False, "local_model": "gemma3:27b"})
        self.assertEqual((llm.settings()["local"], llm.settings()["local_model"]), (False, "gemma3:27b"))
        with self.assertRaises(ValueError):
            llm.configure({"local": "oui"})


if __name__ == "__main__":
    unittest.main()
