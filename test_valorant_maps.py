"""Tests de valorant_maps.py : plans des maps, zones et Deathmap. Aucun réseau.

Lancer : python3 -m unittest test_valorant_maps
"""
import datetime
import json
import tempfile
import unittest
from pathlib import Path

import valorant_maps as vm

# Vrais nombres d'Ascent chez valorant-api.com, et un vrai repère (« Tree », zone A)
API = {"data": [
    {"displayName": "Ascent", "uuid": "7EAECC1B-4337-BBF6-6AB9-04B8F06B3319",
     "displayIcon": "https://media.valorant-api.com/maps/7eaecc1b/displayicon.png",
     "xMultiplier": 7e-05, "yMultiplier": -7e-05, "xScalarToAdd": 0.813895, "yScalarToAdd": 0.573242,
     "callouts": [
         {"regionName": "Tree", "superRegionName": "A", "location": {"x": 3980.9062, "y": -5938.758, "z": 400}},
         {"regionName": "Site", "superRegionName": "B", "location": {"x": 4000, "y": -1000}},
         {"regionName": "Spawn", "superRegionName": "Attacker Side", "location": {"x": -4000, "y": -3000}},
         {"regionName": "Spawn", "superRegionName": "Defender Side", "location": {"x": 9000, "y": -3000}},
         {"regionName": "Mid", "superRegionName": "Mid", "location": {"x": 2000, "y": -3500}},
         {"regionName": "", "superRegionName": "A", "location": {"x": 1, "y": 1}},
         {"regionName": "Cassé", "superRegionName": "A", "location": None},
     ]},
    {"displayName": "The Range", "uuid": "x", "displayIcon": None, "xMultiplier": 0, "yMultiplier": 0,
     "xScalarToAdd": 0, "yScalarToAdd": 0, "callouts": None},
    {"displayName": "Piège", "uuid": "y", "displayIcon": "https://exemple.fr/a.png", "xMultiplier": 1e-4,
     "yMultiplier": -1e-4, "xScalarToAdd": 0.5, "yScalarToAdd": 0.5, "callouts": []},
]}


def _row(mid, map_name="Ascent", mode="competitive", season="e11a6", deaths=None, at="2026-12-01T20:00:00Z"):
    return {"id": mid, "at": at, "mode": mode, "map": map_name, "agent": "Hush", "season": season,
            "season_id": "S-" + season, "rw": 13, "rl": 9, "detail": {"v": 7, "deaths": deaths}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = (vm.CACHE_PATH, vm.ICONS_DIR, dict(vm._maps), dict(vm._state), vm._get)
        vm.CACHE_PATH = Path(self.tmp.name) / "valorant_maps.json"
        vm.ICONS_DIR = Path(self.tmp.name) / "maps_icons"
        vm._maps.clear()
        vm._maps.update(vm.parse_api(API))
        vm._state.update({"at": 1e12, "loaded": True, "running": False, "error": "", "next": 0.0})

    def tearDown(self):
        vm.CACHE_PATH, vm.ICONS_DIR, maps, state, vm._get = self.old
        vm._maps.clear()
        vm._maps.update(maps)
        vm._state.clear()
        vm._state.update(state)
        self.tmp.cleanup()


class TestPlans(Base):
    def test_parse_api(self):
        maps = vm.parse_api(API)
        self.assertEqual(sorted(maps), ["Ascent", "Piège"])              # le stand de tir n'a pas de repères
        a = maps["Ascent"]
        self.assertEqual(a["uuid"], "7eaecc1b-4337-bbf6-6ab9-04b8f06b3319")
        self.assertEqual([z[0] for z in a["zones"]],
                         ["A Tree", "B Site", "Spawn attaquants", "Spawn défenseurs", "Mid", "A"])
        self.assertTrue(a["icon"].startswith("https://media.valorant-api.com/"))
        self.assertEqual(maps["Piège"]["icon"], "")                      # image refusée : pas le bon serveur
        self.assertEqual(vm.parse_api(None), {})
        self.assertEqual(vm.parse_api({"data": ["x", {}]}), {})

    def test_to_uv_croise_x_et_y(self):
        u, v = vm.to_uv(vm.plan("Ascent"), 3980.9062, -5938.758)
        self.assertAlmostEqual(u, -5938.758 * 7e-05 + 0.813895)
        self.assertAlmostEqual(v, 3980.9062 * -7e-05 + 0.573242)
        self.assertTrue(0 < u < 1 and 0 < v < 1)

    def test_meme_sens_pour_toutes_les_maps(self):
        # Un point après k quarts de tour (sens des aiguilles) : le bord droit passe en bas
        self.assertEqual(vm.turn(1, 0.5, 1), (0.5, 1))
        self.assertEqual(vm.turn(0.2, 0.3, 0), (0.2, 0.3))
        self.assertEqual(tuple(round(c, 6) for c in vm.turn(0.2, 0.3, 4)), (0.2, 0.3))
        self.assertEqual(vm.turns(vm.plan("Ascent")), 0)                 # plan d'essai : attaquants déjà en bas
        base = {"xm": 1e-4, "ym": -1e-4, "xa": 0.5, "ya": 0.5}
        def plan_with(atk, dfn, extra=()):                                # atk, dfn : positions voulues sur l'image (u, v)
            inv = lambda u, v: [round((v - 0.5) / -1e-4), round((u - 0.5) / 1e-4)]
            zones = [["Spawn attaquants", *inv(*atk)], ["Spawn défenseurs", *inv(*dfn)]] + [[n, *inv(*uv)] for n, uv in extra]
            return dict(base, zones=zones)
        cases = {0: ((0.5, 0.9), (0.5, 0.1)), 1: ((0.9, 0.5), (0.1, 0.5)),      # en bas ; à droite (Haven, Abyss, Corrode)
                 2: ((0.5, 0.1), (0.5, 0.9)), 3: ((0.1, 0.5), (0.9, 0.5))}      # en haut ; à gauche (Icebox)
        for k, (atk, dfn) in cases.items():
            p = plan_with(atk, dfn)
            self.assertEqual(vm.turns(p), k)
            a = vm.turn(*vm.to_uv(p, *p["zones"][0][1:]), k)
            d = vm.turn(*vm.to_uv(p, *p["zones"][1][1:]), k)
            self.assertAlmostEqual(a[1], 0.9, places=3)                   # attaquants en bas
            self.assertAlmostEqual(d[1], 0.1, places=3)                   # défenseurs en haut
        # Le repère « Spawn » compte, pas les autres zones du même camp (« Cave attaquants » sur Bind)
        self.assertEqual(vm.turns(plan_with((0.5, 0.9), (0.5, 0.1), [("Cave attaquants", (0.95, 0.5))])), 0)
        # Spawns trop proches (Fracture) ou repères absents : on ne tourne rien
        self.assertEqual(vm.turns(plan_with((0.5, 0.55), (0.5, 0.45))), 0)
        self.assertEqual(vm.turns(dict(base, zones=[["A Site", 0, 0]])), 0)
        self.assertEqual(vm.turns(None), 0)

    def test_build_tourne_les_points(self):
        # Attaquants à droite sur l'image du jeu : tout tourne d'un quart de tour, morts, tueurs et repères
        vm._maps["Haven"] = {"uuid": "h", "xm": 1e-4, "ym": -1e-4, "xa": 0.5, "ya": 0.5, "icon": "",
                             "zones": [["Spawn attaquants", 0, 4000], ["Spawn défenseurs", 0, -4000], ["A Site", 3000, 0]]}
        row = _row("h1", map_name="Haven", deaths=[[1, 10, "atk", 3000, 0, 0, 4000, 1, "Vandal"]])   # mort sur A Site, tué depuis le spawn attaquants
        m = vm.build([row], ["Haven"], "e11a6")["maps"][0]
        self.assertEqual(m["rot"], 1)
        labels = {n: (u, v) for n, u, v in m["labels"]}
        self.assertEqual(labels["Spawn attaquants"], (0.5, 0.9))
        self.assertEqual(labels["Spawn défenseurs"], (0.5, 0.1))
        d = m["deaths"][0]
        self.assertEqual((d[0], d[1]), labels["A Site"])                  # la mort reste sur sa zone
        self.assertEqual((d[6], d[7]), labels["Spawn attaquants"])        # le tueur aussi
        self.assertEqual(m["zones"][d[8]], "A Site")                      # la zone ne dépend pas du sens

    def test_zone(self):
        self.assertEqual(vm.zone("Ascent", 3900, -5900), "A Tree")
        self.assertEqual(vm.zone("Ascent", -3500, -3100), "Spawn attaquants")
        self.assertEqual(vm.zone_at("Ascent", [4100, -900]), "B Site")
        self.assertEqual(vm.zone_at("Ascent", None), "")
        self.assertEqual(vm.zone("Inconnue", 0, 0), "")
        self.assertEqual(vm.zone("Ascent", "abc", 0), "")

    def test_slug_et_image(self):
        self.assertEqual(vm.slug("Lotus"), "lotus")
        self.assertEqual(vm.slug("../../Secret.json"), "secretjson")      # jamais de chemin
        self.assertIsNone(vm.icon_path("ascent"))
        vm.ICONS_DIR.mkdir()
        (vm.ICONS_DIR / "ascent.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        self.assertEqual(vm.icon_path("Ascent").name, "ascent.png")
        self.assertIsNone(vm.icon_path(""))

    def test_refresh_telecharge_et_garde(self):
        vm._maps.clear()
        vm._state.update({"at": 0.0})
        calls = []
        def fake(url, timeout=15):
            calls.append(url)
            return json.dumps(API).encode() if url == vm.API_URL else b"\x89PNG\r\n\x1a\n" + b"x" * 2000
        vm._get = fake
        self.assertTrue(vm.refresh(["Ascent"]))
        self.assertEqual(len(calls), 2)
        self.assertTrue((vm.ICONS_DIR / "ascent.png").is_file())
        saved = json.loads(vm.CACHE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(saved["v"], vm.CACHE_VERSION)
        self.assertIn("Ascent", saved["maps"])
        self.assertTrue(vm.refresh(["Ascent"]))                           # tout est là : aucun appel de plus
        self.assertEqual(len(calls), 2)
        self.assertEqual(vm.status()["error"], "")

    def test_refresh_sans_reseau(self):
        vm._maps.clear()
        vm._state.update({"at": 0.0})
        def boom(url, timeout=15):
            raise OSError("pas de réseau")
        vm._get = boom
        self.assertFalse(vm.refresh(["Ascent"]))
        self.assertIn("indisponibles", vm.status()["error"])
        self.assertEqual(vm.zone("Ascent", 0, 0), "")

    def test_image_qui_n_est_pas_un_png(self):
        vm._get = lambda url, timeout=15: b"<html>erreur</html>"
        self.assertFalse(vm.refresh(["Ascent"]))
        self.assertIsNone(vm.icon_path("Ascent"))
        self.assertIn("image de Ascent", vm.status()["error"])

    def test_verification_ratee_sans_rien_qui_manque(self):
        vm.ICONS_DIR.mkdir()
        (vm.ICONS_DIR / "ascent.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        vm._state.update({"at": 0.0})                                     # la vérification de la semaine est due
        def boom(url, timeout=15):
            raise OSError("pas de réseau")
        vm._get = boom
        self.assertFalse(vm.refresh(["Ascent"]))                          # nouvel essai plus tard…
        self.assertEqual(vm.status()["error"], "")                        # … mais rien ne manque : pas d'erreur à l'écran
        self.assertEqual(vm.zone("Ascent", 3900, -5900), "A Tree")

    def test_ensure_async_appelle_la_suite_une_fois_pret(self):
        import threading
        vm._maps.clear()
        vm._state.update({"at": 0.0})
        vm._get = lambda url, timeout=15: json.dumps(API).encode() if url == vm.API_URL else b"\x89PNG\r\n\x1a\n"
        done = threading.Event()
        vm.ensure_async(["Ascent"], then=done.set)
        self.assertTrue(done.wait(5))
        self.assertIsNotNone(vm.icon_path("Ascent"))
        calls = []
        vm._get = lambda url, timeout=15: calls.append(url) or b""
        vm.ensure_async(["Ascent"], then=lambda: calls.append("suite"))   # tout est là : ni réseau, ni suite
        self.assertEqual(calls, [])


class TestDeathmap(Base):
    def rows(self):
        d1 = [[1, 120, "atk", 3980, -5938, 4000, -1000, 1, "Vandal"],
              [2, 400, "atk", 4000, -1000, None, None, 0, "Spike"],
              [14, 90, "def", 3900, -5900, 4100, -900, 0, "Operator"]]
        return [_row("m1", deaths=d1),
                _row("m2", mode="unrated", season="e11a5", deaths=[[3, 50, "def", 2000, -3500, 2100, -3400, 1, "Ghost"]],
                     at="2026-10-01T20:00:00Z"),
                _row("m3", deaths=None),                                  # ancien match : pas de position
                _row("m4", map_name="Lotus", deaths=[[1, 10, "atk", 100, 100, None, None, 0, ""]]),
                _row("m5", map_name="Pearl", deaths=[[1, 10, "atk", 100, 100, None, None, 0, ""]])]

    def test_build(self):
        out = vm.build(self.rows(), ["Ascent", "Lotus"], "e11a6")
        self.assertTrue(out["ok"])
        self.assertEqual([m["name"] for m in out["maps"]], ["Ascent", "Lotus", "Pearl"])   # le pool, puis les autres maps jouées
        a, lotus, pearl = out["maps"]
        self.assertEqual((a["games"], a["located"], len(a["deaths"])), (3, 2, 4))
        self.assertTrue(a["ready"] and a["pool"] and not a["icon"])
        self.assertEqual(a["rot"], 0)
        first = a["deaths"][1]                                            # m1 vient après m2 (trié par date)
        u, v, side, fd, comp, cur, ku, kv, z, t, n, mi, w = first
        self.assertEqual((side, fd, comp, cur, t, n), (1, 1, 1, 1, 120, 1))
        self.assertEqual(a["zones"][z], "A Tree")
        self.assertEqual(a["weapons"][w], "Vandal")
        self.assertEqual(a["matches"][mi]["score"], "13-9")
        self.assertEqual(a["matches"][mi]["res"], "V")
        self.assertAlmostEqual(u, round(-5938 * 7e-05 + 0.813895, 4))
        self.assertIsNotNone(ku)
        spike = a["deaths"][2]
        self.assertIsNone(spike[6])                                       # mort à la spike : pas de tueur
        old = a["deaths"][0]
        self.assertEqual((old[2], old[4], old[5]), (2, 0, 0))             # défense, non classée, ancien acte
        self.assertIn(["A Tree", round(-5938.758 * 7e-05 + 0.813895, 4), round(3980.9062 * -7e-05 + 0.573242, 4)], a["labels"])
        self.assertFalse(lotus["ready"])                                  # plan pas encore sur le disque
        self.assertEqual((lotus["located"], lotus["deaths"]), (1, []))
        self.assertFalse(pearl["pool"])
        self.assertEqual((out["total"], out["located"], out["games"]), (4, 4, 5))
        json.dumps(out)                                                   # tout part en JSON

    def test_build_sans_donnees(self):
        out = vm.build([], ["Ascent"], "")
        self.assertEqual(out["total"], 0)
        self.assertEqual(out["maps"][0]["deaths"], [])
        out = vm.build([_row("m", deaths="pas une liste")], ["Ascent"], "")
        self.assertEqual(out["maps"][0]["located"], 0)

    def test_acte_en_cours_sans_nom(self):
        out = vm.build(self.rows(), ["Ascent"], "")                       # sans nom d'acte : celui du match le plus récent
        cur = [d[5] for d in out["maps"][0]["deaths"]]
        self.assertEqual(cur, [0, 1, 1, 1])

    def test_report_md(self):
        text = vm.report_md(self.rows(), ["Ascent", "Lotus"], now=datetime.date(2026, 12, 7))
        self.assertIn("# Deathmap : où je meurs", text)
        self.assertIn("Mis à jour le 7 décembre 2026", text)
        self.assertIn("## Ascent · 4 morts sur 2 matchs", text)
        self.assertIn("A Tree 2 (50 %)", text)
        self.assertIn("En attaque (2 morts)", text)
        self.assertIn("En défense (2 morts)", text)
        self.assertIn("Premières morts de la manche (2)", text)
        self.assertIn("A Tree depuis B Site 2", text)
        self.assertIn("20 premières secondes de la manche : 3 (75 %)", text)
        self.assertIn("## Lotus · 1 mort sur 1 match", text)
        self.assertIn("pas encore téléchargé", text)
        self.assertIn("## Pearl", text)
        self.assertNotIn("—", text)
        self.assertEqual(vm.report_md([_row("m3", deaths=None)], ["Ascent"]), "")


if __name__ == "__main__":
    unittest.main()
