import sys
import threading
import unittest
from unittest.mock import Mock, patch

import phospho_voice as voice


class Dialogue(unittest.TestCase):
    def setUp(self):
        self.live = {"state": "MENUS", "queue_id": ""}
        self.memory = Mock()
        valo = Mock(_lock=threading.Lock(), _state={"live": self.live})
        self.enterContext(patch.dict(sys.modules, valorant_source=valo, phospho_memory=self.memory))
        self.enterContext(patch.object(voice, "settings", dict(voice.defaults)))
        self.enterContext(patch("ia_workers.workers.status", return_value={"voix": "en marche"}))
        self.reply = self.enterContext(patch("phospho_llm.reply", return_value=None))
        voice.reset()
        self.addCleanup(voice.reset)

    def command(self, action, **data):
        return voice.command(action, data, lambda: {"artist": "Doja Cat", "title": "Cards"})

    def test_raccourci_reponse_et_bulle(self):
        self.assertTrue(voice.listen())
        self.assertFalse(voice.listen())
        token = self.command("cmd")["id"]
        self.assertEqual(voice.status()["phase"], "écoute")
        self.assertFalse(self.command("heard", id="ancien", text="bonjour"))
        self.command("thinking", id=token)
        answer = self.command("heard", id=token, text="C’est quoi ce son ?")
        self.assertEqual(answer["text"], "Cards de Doja Cat")
        self.memory.speak.assert_called_once_with(answer["text"])
        self.command("done", id=token)
        self.assertEqual(voice.status()["phase"], "repos")

    def test_coupure_en_competition_et_masque(self):
        voice.listen()
        token = self.command("cmd")["id"]
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertFalse(self.command("check", id=token))
        self.assertFalse(voice.listen())
        self.live.update(state="MENUS")
        voice.settings["hidden"] = True
        self.assertFalse(voice.listen())
        self.assertFalse(self.command("heard", id=token, text="heure"))

    def test_commande_inconnue_et_traduction(self):
        trans = Mock()
        with patch.dict(sys.modules, lyrics_translate=trans):
            self.assertIn("activée", voice.answer("Traduis les paroles", lambda: {}))
            trans.set_enabled.assert_called_once_with(True)
        self.assertIn("Tu peux", voice.answer("ouvre un navigateur", lambda: {}))

    def test_question_libre_par_le_modele_local(self):
        self.reply.return_value = "Cards de Doja Cat, encore elle."
        self.assertEqual(voice.answer("tu me conseilles quoi pour ce soir", lambda: {"artist": "Doja Cat", "title": "Cards"}),
                         "Cards de Doja Cat, encore elle.")
        facts = self.reply.call_args[0][1]
        self.assertEqual(facts["morceau en cours"], "Cards de Doja Cat")
        self.assertIn("heure", facts)


class MotDeReveil(Dialogue):
    def test_reveil_puis_reponse_et_compteurs(self):
        self.assertFalse(self.command("wake_ok", model=False)["ok"])                 # pas de modèle : pas d'écoute
        self.assertTrue(self.command("wake_ok", model=True)["ok"])
        self.assertTrue(voice.status()["wake_listening"])
        token = self.command("wake", score=0.8)["id"]
        self.assertEqual(voice.status()["phase"], "écoute")
        self.assertFalse(self.command("wake_ok", model=True)["ok"])                  # micro au worker, pas au réveil
        self.command("thinking", id=token)
        self.assertEqual(self.command("heard", id=token, text="c'est quoi ce son")["text"], "Cards de Doja Cat")
        self.command("done", id=token)
        self.command("wake_faux", score=0.6)                                       # refusé par Whisper : invisible
        s = voice.status()
        self.assertEqual((s["wakes_today"], s["false_wakes_today"], s["phase"]), (1, 1, "repos"))

    def test_pas_de_reveil_en_competition_cache_ou_coupe(self):
        self.live.update(state="INGAME", queue_id="competitive")
        self.assertFalse(self.command("wake_ok", model=True)["ok"])
        self.assertEqual(self.command("wake"), {})
        self.live.update(state="MENUS")
        voice.settings["hidden"] = True
        self.assertFalse(self.command("wake_ok", model=True)["ok"])
        voice.settings.update(hidden=False, wake=False)
        self.assertFalse(self.command("wake_ok", model=True)["ok"])
        self.assertEqual(self.command("wake"), {})
