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
                          last_gen=0.0, match=None, day=None, day_retry_at=0.0, track=None)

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
        self.assertEqual(self.alerts.push.call_args.args[2], "good")
        entry = json.loads(llm.LOG.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["dite"], "9 à 13 sur Ascent, on se refait ça.")
        self.assertEqual(self.alerts.push.call_args[0][:2], ("9 à 13 sur Ascent, on se refait ça.", "Phospho"))
        self.assertIsNone(llm.tick(now=1_000_210))                                   # pause entre deux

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


if __name__ == "__main__":
    unittest.main()
