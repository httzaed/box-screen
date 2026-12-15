import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_genesis as client
import phospho_voice as voice


class Genesis(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(client, "FILE", Path(tmp) / "reading.json"))
        self.branch = "A"
        self.calls = []
        self.enterContext(patch.object(client, "get", self.get))

    def get(self, resource, **params):
        self.calls.append((resource, params))
        data = {"population":200, "last_event_id":8, "paused":True}
        if resource == "events":
            data = {"counts":{"don":8} if not params["after_id"] else {}, "through_id":8}
        if resource == "people":
            data = {"items":[dict(id=i,age=20,village_id=1) for i in [46,96]]}
        if resource == "people/94":
            data = dict(id=94,age=42,name="Rémi",health=100,hunger=0,children=[],village_id=1,death=None)
        if resource == "dialogue":
            data = {"text":"Je ne sais pas."}
        return dict(world_id="test",branch_id=self.branch,day=122,data=data)

    def test_repere(self):
        self.assertIn("8 dons",client.answer("Genesis, bilan"))
        self.assertIn("Aucun nouvel",client.answer("Genesis, cette nuit"))
        self.branch = "B"
        self.assertIn("8 dons",client.answer("Genesis, bilan"))
        self.assertEqual(len(client.load()),2)

    def test_voix(self):
        with patch.object(voice,"_in_game",return_value=False), patch.object(voice,"free_answer") as free:
            meta = {}
            self.assertIn("8 dons",voice.answer("Genesis, bilan",lambda:{},metadata=meta))
            self.assertEqual(client.load(),{})
            client.commit(meta["genesis_change"])
            self.assertIn("Aucun nouvel",voice.answer("Genesis, bilan",lambda:{}))
            self.assertIn("2 personnes",voice.answer("Genesis elle est devenue quoi Elia ?",lambda:{}))
            self.assertIn("Je ne sais pas",voice.answer("Genesis demande au numéro quatre-vingt-quatorze qui a faim",lambda:{}))
            free.assert_not_called()

    def test_suivi(self):
        self.assertIn("activé",client.answer("Genesis suis le numéro 94"))
        self.assertIn("Rémi",client.answer("Genesis bilan"))
        self.assertIn("arrêté",client.answer("Genesis arrête le suivi"))
        self.assertNotIn("Rémi",client.answer("Genesis bilan"))

    def test_indisponible(self):
        self.assertIsNone(client.answer("Quelle heure est-il ?"))
        self.assertFalse(self.calls)
        self.assertIn("pause",client.answer("Genesis"))
        with patch.object(client,"get",side_effect=TimeoutError):
            self.assertEqual(client.answer("Genesis bilan"),client.UNAVAILABLE)
        self.assertFalse(client.FILE.exists())
