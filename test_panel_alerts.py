"""Alertes du boîtier, sans lancer le dashboard ni Valorant."""
import io
import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

import control_server
import panel_alerts as alerts
import phospho_mirror
import valorant_source


class PanelAlertTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.log = Path(temp) / "alerts.jsonl"
        self.enterContext(patch.multiple(alerts, _current=None, _pending=[], _last_seen={}, _keys={}, LOG_PATH=self.log))
        self.clock = self.enterContext(patch.object(alerts.time, "monotonic", return_value=0))
        self.context = self.enterContext(patch.object(valorant_source, "alert_context", return_value={}))

    def entries(self):
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def test_queue_does_not_interrupt_and_logs_only_cards_that_start(self):
        frame = Image.new("RGB", (alerts.W, alerts.H))
        alerts.push("Carte en cours", life_ms=3000)
        self.assertIsNone(ImageChops.difference(alerts.overlay(frame, now=10), frame).getbbox())
        self.assertIsNotNone(ImageChops.difference(alerts.overlay(frame, now=10.4), frame).getbbox())
        alerts.push("Carte suivante", life_ms=3000)
        self.assertEqual(alerts._tick(12.99)["text"], "Carte en cours")
        self.assertEqual([item["text"] for item in self.entries()], ["Carte en cours"])
        self.assertEqual(alerts._tick(13)["start"], 13)
        self.assertEqual(alerts._tick(15.99)["text"], "Carte suivante")
        self.assertIsNone(alerts._tick(16))
        self.assertEqual([item["text"] for item in self.entries()], ["Carte en cours", "Carte suivante"])

    def test_partie_personnalisee_affichee_mais_pas_journalisee(self):
        self.context.return_value = {"match": "c1", "round": 2, "custom": True}
        alerts.push("Alerte en custom", life_ms=3000)
        self.assertEqual(alerts._tick(10)["text"], "Alerte en custom")
        self.assertFalse(self.log.exists() and self.log.read_text(encoding="utf-8").strip())

    def test_queue_drops_the_oldest_waiting_alert_even_if_urgent(self):
        alerts.push("Carte en cours", life_ms=3000)
        alerts._tick(10)
        self.context.return_value = {"match": "m1", "round": 3}
        alerts.push("Urgente mais ancienne", kind="epic", life_ms=3000)
        for i in range(5):
            alerts.push(f"Carte {i}", life_ms=3000)
        self.assertEqual([alerts._tick(now)["text"] for now in range(13, 26, 3)],
                         [f"Carte {i}" for i in range(5)])
        self.assertIsNone(alerts._tick(28))
        self.assertEqual(len(self.entries()), 6)

    def test_round_alerts_go_first_in_arrival_order_and_keep_their_context(self):
        alerts.push("Carte en cours", life_ms=3000)
        alerts._tick(10)
        alerts.push("Alerte normale", life_ms=3000)
        alerts.push("Rang au menu", kind="bad", life_ms=3000)
        self.context.return_value = {"match": "m1", "round": 3}
        alerts.push("Manche perdue", kind="bad", life_ms=3000)
        alerts.push("Clutch", kind="epic", life_ms=3000)
        self.context.return_value = {"match": "m1", "round": 4}
        self.assertEqual(alerts._tick(12.99)["text"], "Carte en cours")
        self.assertEqual([alerts._tick(now)["text"] for now in range(13, 23, 3)],
                         ["Manche perdue", "Clutch", "Alerte normale", "Rang au menu"])
        self.assertEqual([item.get("round") for item in self.entries()], [None, 3, 3, None, None])

    def test_duplicate_is_neither_queued_nor_logged_within_60_seconds(self):
        alerts.push("Même alerte", label="Page 1", life_ms=3000)
        self.clock.return_value = 59
        alerts.push("Même alerte", label="Page 2", kind="epic", life_ms=3000)
        self.assertEqual(alerts._tick(70)["label"], "Page 1")
        self.assertIsNone(alerts._tick(73))
        self.assertEqual(len(self.entries()), 1)

        self.clock.return_value = 119
        alerts.push("Même alerte", label="Page 2", life_ms=3000)
        self.assertEqual(alerts._tick(129)["label"], "Page 2")
        self.assertEqual(len(self.entries()), 2)

    def test_meme_evenement_de_deux_pages_affiche_une_fois(self):
        alerts.push("Pistolet gagné. Le Classic a choisi son camp.", label="Pistolet", key="pistolm1|13", cooldown_ms=600000)
        self.clock.return_value = 70                          # page cachée, en retard d'une minute, autre phrase
        alerts.push("Pistolet dans la poche.", label="Pistolet", key="pistolm1|13", cooldown_ms=600000)
        alerts.push("Série de 3.", label="Série de 3", key="streakm1|15", cooldown_ms=600000)
        self.assertEqual([a["text"] for a in alerts._pending], ["Pistolet gagné. Le Classic a choisi son camp.", "Série de 3."])

    def test_cle_reutilisable_apres_sa_pause(self):
        alerts.push("CPU à 100 %.", label="Le PC", kind="pc", key="cpumax", cooldown_ms=900000)
        self.clock.return_value = 899
        alerts.push("CPU au taquet (100 %).", label="Le PC", kind="pc", key="cpumax", cooldown_ms=900000)
        self.assertEqual(len(alerts._pending), 1)
        self.clock.return_value = 901
        alerts.push("CPU au taquet (100 %).", label="Le PC", kind="pc", key="cpumax", cooldown_ms=900000)
        self.assertEqual(len(alerts._pending), 2)

    def test_alerte_refusee_ne_bloque_pas_sa_cle(self):
        alerts.push("Fun fact 1", label="Fun fact", key="fact1")
        alerts.push("Fun fact 2", label="Fun fact", key="fact2")             # refusé : un fun fact toutes les 10 min
        self.clock.return_value = alerts.FACT_GAP_SECONDS + 1
        alerts.push("Fun fact 2", label="Fun fact", key="fact2")
        self.assertEqual([a["text"] for a in alerts._pending], ["Fun fact 1", "Fun fact 2"])

    def test_clutch_expires_before_display_and_while_visible(self):
        self.context.return_value = {"match": "m1", "round": 21}
        screens = {"match": "m1", "round": 21, "updated": 10.0, "active": True, "hud": {}}
        live = {"state": "INGAME", "score_ally": 12, "score_enemy": 8}
        with patch.dict(valorant_source._state, screen=screens, live=live):
            alerts.push("Carte en cours", life_ms=3000)
            alerts._tick(10)
            alerts.push("1 contre 4", label="Clutch en cours", kind="epic")
            screens.update(post_round=True, updated=12.8)
            self.assertIsNone(alerts._tick(13))
            self.assertEqual(len(self.entries()), 1)

            screens.update(post_round=False, updated=14.0)
            alerts.push("1 contre 3", label="Clutch en cours", kind="epic")
            self.assertEqual(alerts._tick(14)["label"], "Clutch en cours")
            screens.update(post_round=True, updated=15.0)
            self.assertIsNone(alerts._tick(15))

    def test_round_summary_keeps_original_round(self):
        self.context.return_value = {"match": "m1", "round": 22}
        alerts.push("Ils ont désamorcé", label="Post-plant", round_event={"match": "m1", "round": 21})
        self.assertEqual(alerts._tick(10)["context"]["round"], 21)
        self.assertEqual(self.entries()[0]["round_source"], "alert")


class PanelPostTests(unittest.TestCase):
    def setUp(self):
        self.push = self.enterContext(patch.object(alerts, "push"))
        self.receive = self.enterContext(patch.object(phospho_mirror, "receive"))

    def post(self, path, *, peer="127.0.0.1", origin=None, content_type=None, body=b""):
        handler = object.__new__(control_server._Handler)
        handler.path = path
        handler.client_address = (peer, 12345)
        handler.headers = Message()
        handler.headers["Host"] = "localhost:7420"
        handler.headers["Content-Length"] = str(len(body))
        if origin is not None:
            handler.headers["Origin"] = origin
        if content_type is not None:
            handler.headers["Content-Type"] = content_type
        handler.rfile = io.BytesIO(body)
        handler._send = Mock()
        handler.do_POST()
        handler._send.assert_called_once()
        return handler._send.call_args.args[0]

    def test_both_routes_reject_lan_and_wrong_origin(self):
        for path in ("/api/valorant/alert", "/api/phospho/frame"):
            for peer, origin in (("192.168.1.40", None), ("192.168.1.40", "http://localhost:7420"),
                                 ("127.0.0.1", "http://other.example"), ("127.0.0.1", "http://localhost:7421"),
                                 ("127.0.0.1", "null"), ("127.0.0.1", "http://[")):
                with self.subTest(path=path, peer=peer, origin=origin):
                    self.assertEqual(self.post(path, peer=peer, origin=origin, content_type="application/json"), 403)
        self.push.assert_not_called()
        self.receive.assert_not_called()

    def test_alert_requires_json_and_accepts_local_requests(self):
        path = "/api/valorant/alert"
        body = b'{"text":"Une alerte","life_ms":3000}'
        with self.subTest("missing content type"):
            self.assertEqual(self.post(path, body=body), 403)
        with self.subTest("plain text"):
            self.assertEqual(self.post(path, body=body, content_type="text/plain"), 403)
        self.push.assert_not_called()
        for origin in (None, "http://localhost:7420"):
            with self.subTest(origin=origin):
                self.assertEqual(self.post(path, origin=origin, body=body,
                                           content_type="application/json; charset=utf-8"), 200)
                self.push.assert_called_with("Une alerte", "Commentaire", "", 3000)
        self.assertEqual(self.push.call_count, 2)

    def test_alert_route_passes_its_original_round_to_the_panel(self):
        body = b'{"text":"1 contre 4","label":"Clutch en cours","round_event":{"match":"m1","round":21}}'
        self.assertEqual(self.post("/api/valorant/alert", body=body, content_type="application/json"), 200)
        self.push.assert_called_once_with("1 contre 4", "Clutch en cours", "", 6000,
                                          round_event={"match": "m1", "round": 21})

    def test_alert_route_passes_event_key_and_cooldown(self):
        body = b'{"text":"Pistolet gagn\\u00e9.","label":"Pistolet","key":"pistolm1|13","cooldown_ms":600000}'
        self.assertEqual(self.post("/api/valorant/alert", body=body, content_type="application/json"), 200)
        self.push.assert_called_once_with("Pistolet gagné.", "Pistolet", "", 6000, key="pistolm1|13", cooldown_ms=600000)

    def test_frame_accepts_binary_from_local_page(self):
        path = "/api/phospho/frame"
        for origin in (None, "http://localhost:7420"):
            with self.subTest(origin=origin):
                self.assertEqual(self.post(path, origin=origin, body=b"\x00\xff",
                                           content_type="application/octet-stream"), 200)
                self.receive.assert_called_with(b"\x00\xff", None)
        self.assertEqual(self.receive.call_count, 2)


class AlertContextTests(unittest.TestCase):
    def test_match_and_round_only_when_ingame(self):
        state = {"screen": {"match": "m1", "round": 3}, "live": {"map": "Ascent", "agent": "Jett"}}
        with patch.object(valorant_source, "_state", state):
            for mode in ("MENUS", "PREGAME", None, "INGAME"):
                with self.subTest(state=mode):
                    state["live"]["state"] = mode
                    match, round_number = ("m1", 3) if mode == "INGAME" else (None, None)
                    self.assertEqual(valorant_source.alert_context(),
                                     {"match": match, "round": round_number, "map": "Ascent", "agent": "Jett"})
            state["live"]["custom"] = True
            self.assertTrue(valorant_source.alert_context()["custom"])


if __name__ == "__main__":
    unittest.main()
