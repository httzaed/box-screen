import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import coach_fiches as coach

# Joueurs : 0 = moi, 1 et 2 = alliés, 3 à 5 = adversaires
PLAYERS = ([{"team": "ally", "agent": "Hush", "self": True, "acs": 200}]
           + [{"team": "ally", "agent": a, "self": False, "acs": 150} for a in ("Sage", "Omen")]
           + [{"team": "enemy", "agent": a, "self": False, "acs": 180} for a in ("Reyna", "Clove", "Jett")])


def kill(t, killer, victim, weapon="Vandal"):
    return {"t": t * 1000, "k": killer, "v": victim, "w": weapon, "a": [], "tk": False}


def rnd(n, win, kf, kind="elim", plant=None, eco=(20000, 20000), mine=None):
    pl = [{"w": "Vandal", "ar": "Heavy Armor", "val": 3900, "rem": 500, "dmg": 100, "k": 0, "dead": False}
          for _ in PLAYERS]
    if mine:
        pl[0] = {**pl[0], **mine}
    return {"n": n, "win": win, "kind": kind, "ceremony": "", "my_kills": 0, "weapon": "Vandal",
            "eco_ally": eco[0], "eco_enemy": eco[1], "kf": kf, "pl": pl, "plant": plant, "defuse": None}


def recap(rounds, mid="m1", at="2026-12-05T13:18:35Z", mode="Compétition", result="loss", **extra):
    won = sum(r["win"] for r in rounds)
    return {"match_id": mid, "started_at": at, "map": "Haven", "mode": mode, "duration_s": 1800, "agent": "Hush",
            "result": result, "rounds_won": won, "rounds_lost": len(rounds) - won,
            "me": {"kills": 16, "deaths": 19, "assists": 4, "acs": 192, "adr": 128, "hs": 22, "kast": 74, "perf": 439,
                   "grade": "C", "perf_rank": 7, "lobby": 6, "fb": 3, "fd": 4, "plants": 0, "defuses": 1,
                   "perf_parts": {"combat": 48, "degats": 47}, "weapons": [["Phantom", 8]]},
            "players": PLAYERS, "rounds": rounds, **extra}


def kinds(analysis, key="missed"):
    return [(item["n"], item["kind"]) for item in analysis[key]]


class Analyse(unittest.TestCase):
    def test_clutch_perdu_et_clutch_gagne(self):
        lost = rnd(1, False, [kill(10, 3, 1), kill(20, 4, 2), kill(30, 0, 3), kill(40, 4, 0)])
        won = rnd(2, True, [kill(10, 3, 1), kill(20, 4, 2), kill(30, 0, 3), kill(40, 0, 4), kill(50, 0, 5)])
        a = coach.analyse(recap([lost, won]))
        self.assertEqual(kinds(a), [(1, "clutch perdu")])
        self.assertIn("seul contre 3 à 0:20, 1 kill ensuite, mort à 0:40", a["missed"][0]["text"])
        self.assertIn((2, "clutch gagné"), kinds(a, "good"))
        self.assertIn((2, "multi-kill"), kinds(a, "good"))
        self.assertEqual(a["rounds"][0]["steps"], ["2v3", "1v3", "1v2+", "0v2x"])

    def test_premiere_mort_vengee_ou_pas(self):
        alone = rnd(1, True, [kill(8, 3, 0), kill(30, 1, 3), kill(31, 1, 4), kill(32, 1, 5)])
        traded = rnd(2, True, [kill(8, 3, 0), kill(11, 1, 3), kill(31, 1, 4), kill(32, 1, 5)])
        a = coach.analyse(recap([alone, traded], result="win"))
        self.assertEqual(kinds(a), [(1, "première mort")])
        self.assertIn("à 0:08, pas vengée (tué par Reyna, Vandal)", a["missed"][0]["text"])
        self.assertTrue(a["rounds"][1]["death"]["traded"])

    def test_avantage_perdu_seulement_si_j_etais_vivant(self):
        alive = rnd(1, False, [kill(10, 1, 3), kill(12, 2, 4), kill(20, 5, 1), kill(25, 5, 2), kill(30, 5, 0)])
        dead = rnd(2, False, [kill(5, 3, 0), kill(6, 1, 3), kill(10, 1, 4), kill(12, 2, 3), kill(20, 5, 1), kill(25, 5, 2)])
        a = coach.analyse(recap([alive, dead]))
        self.assertIn((1, "avantage perdu"), kinds(a))
        self.assertNotIn((2, "avantage perdu"), kinds(a))
        text = next(i["text"] for i in a["missed"] if i["kind"] == "avantage perdu")
        self.assertIn("3 contre 1 à 0:12, manche perdue (je meurs à 0:30)", text)

    def test_apres_pose_perdue(self):
        plant = {"p": 1, "t": 20000, "site": "C"}
        r = rnd(1, False, [kill(10, 1, 3), kill(30, 4, 1), kill(35, 4, 2)], kind="defuse", plant=plant)
        a = coach.analyse(recap([r]))
        self.assertIn((1, "après-pose perdue"), kinds(a))
        self.assertIn("Spike posée à 3 contre 2 (0:20, site C), puis manche perdue (spike désamorcée)",
                      next(i["text"] for i in a["missed"] if i["kind"] == "après-pose perdue"))
        self.assertEqual(a["rounds"][0]["side"], "atk")              # nous posons : nous attaquons

    def test_economie(self):
        lost = rnd(1, False, [kill(10, 3, 1)], eco=(22000, 3000))
        won = rnd(2, True, [kill(10, 1, 3)], eco=(3000, 22000))
        alone = rnd(3, False, [kill(10, 3, 1)], eco=(9000, 22000), mine={"val": 4350})
        for p in alone["pl"][1:3]:
            p["val"] = 800
        a = coach.analyse(recap([lost, won, alone]))
        self.assertIn((1, "perdu contre une éco"), kinds(a))
        self.assertIn((2, "éco gagnée"), kinds(a, "good"))
        self.assertIn((3, "achat à contretemps"), kinds(a))

    def test_mort_sans_degats_avec_un_achat_complet(self):
        r = rnd(1, False, [kill(5, 3, 1), kill(9, 3, 0)], mine={"dmg": 0, "val": 4350, "w": "Phantom"})
        a = coach.analyse(recap([r]))
        self.assertIn((1, "mort sans dégâts"), kinds(a))

    def test_joueur_reanime_le_compte_ne_devient_jamais_negatif(self):
        r = rnd(1, True, [kill(5, 0, 4), kill(9, 1, 3), kill(12, 1, 5), kill(20, 1, 4)])
        a = coach.analyse(recap([r], result="win"))
        self.assertEqual(a["rounds"][0]["steps"], ["3v2+", "3v1", "3v0", "3v0r"])
        self.assertTrue(a["rounds"][0]["revived"])

    def test_cotes_mi_temps_et_avance_perdue(self):
        plant_us = {"p": 0, "t": 20000, "site": "A"}
        rounds = [rnd(n, n <= 6, [kill(10, 1, 3)], plant=plant_us if n == 2 else None) for n in range(1, 21)]
        a = coach.analyse(recap(rounds))
        self.assertEqual([r["side"] for r in a["rounds"]][:13], ["atk"] * 12 + ["def"])
        self.assertEqual([(h["name"], h["side"], h["won"], h["lost"]) for h in a["halves"]],
                         [("1re mi-temps", "atk", 6, 6), ("2e mi-temps", "def", 0, 8)])
        self.assertEqual(a["lead_lost"], (6, 0))
        self.assertEqual([r["side"] for r in coach.analyse(recap(rounds), start="def")["rounds"]][:2], ["def", "def"])

    def test_recap_incomplet(self):
        self.assertEqual(coach.analyse({"players": [], "rounds": []})["rounds"], [])
        self.assertEqual(coach.analyse(recap([]))["missed"], [])


class Fiche(unittest.TestCase):
    def test_contenu_de_la_fiche(self):
        r = rnd(1, False, [kill(10, 3, 1), kill(20, 4, 2), kill(30, 0, 3), kill(40, 4, 0)])
        text, a = coach.sheet(recap([r]), earned=-17, session="Session 1 du samedi 5 décembre 2026, match 1 sur 1")
        for wanted in ("# Haven · Défaite 0-1 · Hush", "Compétition · -17 RR", "## En bref", "## Mon match",
                       "Kills / morts / assists : 16 / 19 / 4", "## Instants manqués (1)", "## Bons moments (0)",
                       "## Manche par manche", "| 1 |", "2v3 1v3 1v2+ 0v2x", "dégâts 47", "1. Manche 1 (0-0"):
            self.assertIn(wanted, text)
        self.assertEqual(len(a["missed"]), 1)
        self.assertNotIn("Où je meurs", text)                       # récap sans position : aucune zone inventée

    def test_zone_de_chaque_mort(self):
        import valorant_maps as vm
        plan = {"uuid": "h", "xm": 7.5e-05, "ym": -7.5e-05, "xa": 1.09345, "ya": 0.642728, "icon": "",
                "zones": [["C Long", 1000, -9000], ["A Site", 6000, -4000], ["Garage", 3000, -6500]]}
        d1 = {**kill(40, 4, 0), "at": [1100, -8900], "from": [5900, -4100]}
        d2 = {**kill(15, 5, 0, "Operator"), "at": [900, -9100], "from": [3100, -6400]}
        spike = {"t": 60000, "k": None, "v": 0, "w": "Spike", "a": [], "tk": False, "at": [6100, -3900]}
        rounds = [rnd(1, False, [kill(10, 3, 1), d1]), rnd(2, False, [d2]), rnd(3, True, [spike]),
                  rnd(4, True, [kill(5, 0, 3)])]
        with patch.dict(vm._maps, {"Haven": plan}), patch.dict(vm._state, {"loaded": True}):
            text, a = coach.sheet(recap(rounds))
            session = coach._session_text(dt.date(2026, 12, 5), 1, [(recap(rounds), a, "fiche.md", None)])
        self.assertEqual(a["rounds"][0]["death"]["at"], [1100, -8900])
        self.assertIn("- Où je meurs : C Long (2), A Site (1)", text)
        self.assertIn("- Où sont les tueurs : A Site (1), Garage (1)", text)
        self.assertIn("0:40 par Clove · C Long, tué depuis A Site |", text)
        self.assertIn("0:15 par Jett · C Long, tué depuis Garage |", text)
        self.assertIn("1:00 par la spike · A Site |", text)
        self.assertIn("la zone est le repère de la map le plus proche", text)
        self.assertIn("`_deathmap.md`", session)
        # Plan de la map absent du disque : la fiche s'écrit quand même, sans zone
        with patch.dict(vm._maps, {}, clear=True), patch.dict(vm._state, {"loaded": True}):
            text, _ = coach.sheet(recap(rounds))
        self.assertNotIn("Où je meurs", text)
        self.assertIn("0:40 par Clove |", text)


class Sessions(unittest.TestCase):
    def test_session_coupee_apres_deux_heures_et_journee_de_8h_a_8h(self):
        def at(day, hour, minute=0):
            local = dt.datetime(2026, 12, day, hour, minute).astimezone()
            return local.astimezone(dt.timezone.utc).isoformat()
        a = recap([], "a", at(4, 21))
        b = recap([], "b", at(4, 21, 45))                      # 15 min après la fin de a
        c = recap([], "c", at(5, 1))                           # 2 h 45 après la fin de b : nouvelle session, même journée
        d = recap([], "d", at(5, 14))                          # après 8 h : journée suivante
        dm = recap([], "dm", at(5, 14, 40), mode="Deathmatch")
        where = coach.sessions([d, c, b, a, dm])
        day4, day5 = dt.date(2026, 12, 4), dt.date(2026, 12, 5)
        self.assertEqual(where, {"a": (day4, 1, 1), "b": (day4, 1, 2), "c": (day4, 2, 1), "d": (day5, 1, 1)})


class Fichiers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(coach, FOLDER=self.tmp / "coaching", INDEX=self.tmp / "coaching" / "index.json",
                                         RECAPS=self.tmp / "recaps.json", HISTORY=self.tmp / "history.json",
                                         SCREEN_LOG=self.tmp / "screen.jsonl"))
        self.round = rnd(1, False, [kill(10, 3, 1), kill(20, 4, 2), kill(30, 0, 3), kill(40, 4, 0)])

    def at(self, hour, minute=0):
        local = dt.datetime(2026, 12, 5, hour, minute).astimezone()
        return local.astimezone(dt.timezone.utc).isoformat()

    def test_dossier_de_session_fiche_et_bilan(self):
        coach.HISTORY.write_text(json.dumps({"rows": {"m1": {"id": "m1", "detail": {"start": "def"}}},
                                             "elo": {"m1": {"elo": 1020, "earned": -17}}}), encoding="utf-8")
        files = coach.write_all([recap([self.round], "m1", self.at(14, 18))])
        folder = coach.FOLDER / "2026-12-05_session-1"
        self.assertEqual([f.name for f in files], ["14h18_Haven_Hush_defaite_0-1.md", "_session.md"])
        sheet = (folder / "14h18_Haven_Hush_defaite_0-1.md").read_text(encoding="utf-8")
        self.assertIn("-17 RR", sheet)
        self.assertIn("| 1 | défense |", sheet)                # côté lu dans l'historique
        session = (folder / "_session.md").read_text(encoding="utf-8")
        self.assertIn("1 match : 0 victoire, 1 défaite · -17 RR", session)
        self.assertIn("fiche : 14h18_Haven_Hush_defaite_0-1.md", session)
        self.assertEqual(json.loads(coach.INDEX.read_text(encoding="utf-8")),
                         {"m1": "2026-12-05_session-1/14h18_Haven_Hush_defaite_0-1.md"})

    def test_une_fiche_qui_change_de_session_ne_reste_pas_en_double(self):
        late = recap([self.round], "m2", self.at(18))
        coach.write_all([late])
        self.assertTrue((coach.FOLDER / "2026-12-05_session-1" / "18h00_Haven_Hush_defaite_0-1.md").exists())
        coach.write_all([recap([self.round], "m1", self.at(14, 18)), late])        # un match plus tôt est retrouvé
        self.assertFalse((coach.FOLDER / "2026-12-05_session-1" / "18h00_Haven_Hush_defaite_0-1.md").exists())
        self.assertTrue((coach.FOLDER / "2026-12-05_session-2" / "18h00_Haven_Hush_defaite_0-1.md").exists())

    def test_nouveau_recap_reecrit_la_session_du_jour(self):
        first = recap([self.round], "m1", self.at(14, 18))
        second = recap([self.round], "m2", self.at(15), rr={"earned": 21, "tier": "OR 2", "before": 37, "after": 58})
        coach.on_recap(first, [first])
        files = coach.on_recap(second, [first, {**second, "rr": None}])
        self.assertEqual(len(files), 3)                                                # 2 fiches et le bilan
        session = (coach.FOLDER / "2026-12-05_session-1" / "_session.md").read_text(encoding="utf-8")
        self.assertIn("2 matchs", session)
        self.assertIn("+21 RR", (coach.FOLDER / "2026-12-05_session-1" / "15h00_Haven_Hush_defaite_0-1.md")
                      .read_text(encoding="utf-8"))

    def test_jamais_d_exception_vers_valorant_source(self):
        with patch("builtins.print") as printed:
            self.assertEqual(coach.on_recap({"started_at": self.at(14), "match_id": "x", "rounds": "pas une liste",
                                             "players": 3}, []), [])
            self.assertEqual(coach.on_recap({}, []), [])
            with patch.object(coach, "write_all", side_effect=OSError("disque plein")):
                self.assertEqual(coach.on_recap(recap([self.round], "m1", self.at(14)), []), [])
        self.assertIn("[COACH] fiche non écrite", printed.call_args.args[0])
        self.assertEqual(coach.on_recap(recap([self.round], "dm", self.at(14), mode="Deathmatch"), []), [])

    def test_dossier_choisi_par_l_appelant(self):
        other = self.tmp / "ailleurs"
        files = coach.on_recap(recap([self.round], "m1", self.at(14, 18)), [], other)
        self.assertTrue(all(other in f.parents for f in files))
        self.assertTrue((other / "index.json").exists())
        self.assertFalse(coach.FOLDER.exists())

    def test_rattrapage_depuis_les_recaps_gardes(self):
        items = {"m1": {"puuid": "p", "saved": 1, "recap": recap([self.round], "m1", self.at(14, 18))}}
        coach.RECAPS.write_text(json.dumps({"items": items}), encoding="utf-8")
        self.assertEqual(len(coach.rebuild()), 2)
        coach.RECAPS.unlink()
        self.assertEqual(coach.rebuild(), [])


class AvantMatch(unittest.TestCase):
    def setUp(self):
        self.first = rnd(1, True, [kill(8, 3, 0), kill(30, 1, 3), kill(31, 1, 4), kill(32, 1, 5)])      # 1re mort

    def game(self, mid, day, map_="Haven", mode="Compétition", n=2):
        r = recap([dict(self.first, n=i + 1) for i in range(n)], mid, f"2026-12-0{day}T13:00:00Z", mode=mode)
        return {**r, "map": map_}

    def test_conseil_sur_l_instant_manque_qui_revient_le_plus(self):
        games = [self.game("a", 1), self.game("b", 2), self.game("c", 3, map_="Lotus")]
        self.assertEqual(coach.conseil("haven", games), "Sur Haven, tu es mort en premier 4 fois sans être vengé dans "
                         "tes 2 derniers matchs. Laisse entrer un coéquipier avant toi.")
        self.assertIn("dans ton dernier match", coach.conseil("Lotus", games))

    def test_pas_de_conseil_sans_matiere(self):
        games = [self.game("a", 1, n=1), self.game("b", 2, mode="Skirmish2v2")]
        self.assertIsNone(coach.conseil("Haven", games))                 # un seul instant manqué : pas une tendance
        self.assertIsNone(coach.conseil("Bind", games))                  # map jamais jouée
        self.assertIsNone(coach.conseil("", games))
        with patch("builtins.print"):
            self.assertIsNone(coach.conseil("Haven", [{"map": "Haven", "mode": "Compétition", "rounds": [1], "players": 3}]))

    def test_seuls_les_trois_derniers_matchs_comptent(self):
        games = [self.game(str(d), d) for d in range(1, 6)]
        self.assertIn("6 fois", coach.conseil("Haven", games))
        self.assertIn("tes 3 derniers matchs", coach.conseil("Haven", games))

    def test_bete_noire_de_la_semaine(self):
        now = dt.datetime(2026, 12, 5, 18, tzinfo=dt.timezone.utc).timestamp()
        by_reyna = rnd(1, False, [kill(8, 3, 0)])
        by_clove = rnd(2, False, [kill(8, 4, 0)])
        games = [recap([by_reyna, dict(by_reyna, n=2), by_clove], "a", "2026-12-04T13:00:00Z"),
                 recap([by_reyna], "b", "2026-12-05T13:00:00Z"),
                 recap([by_clove] * 9, "vieux", "2026-11-20T13:00:00Z")]                        # plus de 7 jours
        self.assertEqual(coach.bete_noire(games, now), {"agent": "Reyna", "kills": 3, "matchs": 2})
        self.assertEqual(coach.bete_noire(games, now, days=30)["agent"], "Clove")
        self.assertIsNone(coach.bete_noire([], now))
        ally_or_spike = rnd(1, False, [kill(8, 1, 0), {"t": 9000, "k": None, "v": 0, "w": "Spike", "a": [], "tk": False}])
        self.assertIsNone(coach.bete_noire([recap([ally_or_spike], "c", "2026-12-05T13:00:00Z")], now))


class Crochet(unittest.TestCase):
    """valorant_source écrit la fiche quand il garde un récap, à côté du fichier des récaps."""

    def setUp(self):
        import valorant_source as vs
        self.vs = vs
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(vs, "RECAPS_PATH", self.tmp / "recaps.json"))
        self.enterContext(patch.object(vs, "_recaps", {}))
        self.enterContext(patch.object(vs, "_recaps_loaded", True))
        self.enterContext(patch.object(coach, "HISTORY", self.tmp / "history.json"))
        self.enterContext(patch.object(coach, "SCREEN_LOG", self.tmp / "screen.jsonl"))
        local = dt.datetime(2026, 12, 5, 14, 18).astimezone()
        r = rnd(1, False, [kill(10, 3, 1), kill(20, 4, 2), kill(30, 0, 3), kill(40, 4, 0)])
        self.recap = recap([r], "m1", local.astimezone(dt.timezone.utc).isoformat(),
                           rr={"earned": -17, "tier": "OR 2", "before": 54, "after": 37})

    def test_fiche_ecrite_avec_le_rr_du_recap(self):
        self.vs._recap_store("m1", "p", self.recap)
        sheet = self.tmp / "coaching" / "2026-12-05_session-1" / "14h18_Haven_Hush_defaite_0-1.md"
        self.assertIn("-17 RR (OR 2, 54 → 37)", sheet.read_text(encoding="utf-8"))
        self.assertNotIn("rr", json.loads(self.vs.RECAPS_PATH.read_text(encoding="utf-8"))["items"]["m1"]["recap"])

    def test_une_panne_des_fiches_ne_touche_pas_au_recap(self):
        with patch.object(coach, "on_recap", side_effect=RuntimeError("boum")), patch("builtins.print") as printed:
            self.vs._recap_store("m1", "p", self.recap)
        self.assertIn("[COACH] fiche non écrite", printed.call_args.args[0])
        self.assertTrue(self.vs.RECAPS_PATH.exists())


# ── Sorts lus sur l'écran ──

T0 = dt.datetime(2026, 12, 7, 21, 10, 0)


def hud(sec, rnd_n=1, timer=None, ab="QEC", spike=False, health=100, mid="m1", shop=False, charges=None):
    """Une ligne « hud » du journal de l'écran, sec secondes après T0. ab : cases allumées (noms de valo_hud).
    Sur Miks : Q = M-pulse (1re case), E = Harmonize (2e), C = smokes (3e), X = ulti."""
    row = {"t": (T0 + dt.timedelta(seconds=sec)).isoformat(timespec="milliseconds"), "match": mid,
           "round": rnd_n, "type": "hud", "timer": timer, "spike": spike, "health": health,
           "spectating": False, "shop": shop, "abilities": {k: k in ab for k in "QECX"}}
    if charges is not None:
        row["charges"] = {k: charges.get(k, 0) for k in "QECX"}
    return row


class Sorts(unittest.TestCase):
    def setUp(self):
        # Manche perdue : on pose à 0:40, je meurs à 0:50 (l'action commence à T0 + 30 s).
        self.round = rnd(1, False, [kill(20, 3, 1), kill(50, 4, 0), kill(55, 4, 2)],
                         kind="defuse", plant={"p": 0, "t": 40000, "site": "A"})
        self.rows = [hud(20, timer=10, ab="QEC"),                 # fin de l'achat
                     hud(32, timer=98, ab="QEC"),                 # l'action a commencé il y a 2 s
                     hud(40, timer=90, ab="EC"),                  # M-pulse lancé à 0:10
                     hud(45, timer=85, ab="E"),                   # lecture ratée : les smokes reviennent tout de suite
                     hud(45.4, timer=85, ab="EC"),
                     hud(50, timer=80, ab=""),                    # HUD caché (Tab) : trois sorts d'un coup
                     hud(50.5, timer=80, ab="EC"),
                     hud(55, timer=75, ab="C"),                   # Harmonize lancé à 0:25
                     hud(71, spike=True, ab="C"),                 # pose à 0:40, smokes encore prêtes
                     hud(80, spike=True, ab="", health=None)]     # mort
        self.recap = recap([self.round], agent="Miks")

    def test_sorts_lances_et_prets_a_la_pose_et_a_ma_mort(self):
        a = coach.analyse(self.recap)
        by = coach.sorts(self.rows, a["rounds"])
        self.assertEqual(by[1]["start"], {"Q": 1, "E": 1, "C": 1, "X": 0})
        self.assertEqual(by[1]["uses"], [("Q", 10000, 1), ("E", 25000, 1)])
        self.assertEqual(by[1]["plant"]["C"], 1)
        self.assertEqual(by[1]["death"], {"Q": 0, "E": 0, "C": 1, "X": 0})

    def test_charges_lues(self):
        rows = [hud(20, timer=10, charges={"Q": 2, "E": 1, "C": 2}),
                hud(32, timer=98, charges={"Q": 2, "E": 1, "C": 2}),
                hud(36, timer=94, charges={"Q": 2, "E": 1, "C": 1}),      # une smoke à 0:06
                hud(40, timer=90, charges={"Q": 0, "E": 1, "C": 1}),      # les deux M-pulse d'un coup à 0:10
                hud(71, spike=True, charges={"Q": 0, "E": 1, "C": 1})]
        a = coach.analyse(self.recap)
        by = coach.sorts(rows, a["rounds"])
        self.assertEqual(by[1]["uses"], [("C", 6000, 1), ("Q", 10000, 2)])
        text, _ = coach.sheet(self.recap, screen=rows)
        self.assertIn("prêts au début : M-pulse ×2, Harmonize, smokes ×2 · lancés : smokes 0:06, M-pulse ×2 0:10 "
                      "· à la pose : Harmonize, smokes", text)
        self.assertNotIn("Match lu avant", text)
        self.assertIn("Smokes lancées dans les 15 premières secondes : en attaque 1 manches sur 1 (1)", text)

    def test_smokes_tot_separees_par_cote(self):
        # Manche 1 : nous posons (attaque), smoke à 0:06. Manche 13 : on change de côté (défense), smoke à 0:03.
        r2 = rnd(13, True, [kill(20, 3, 1)], kind="defuse", plant={"p": 3, "t": 40000, "site": "B"})
        rows = [hud(20, timer=10, charges={"C": 2}), hud(32, timer=98, charges={"C": 2}),
                hud(36, timer=94, charges={"C": 1}), hud(71, spike=True, charges={"C": 1}),
                hud(20, 13, timer=10, charges={"C": 2}), hud(32, 13, timer=98, charges={"C": 2}),
                hud(33, 13, timer=97, charges={"C": 1}), hud(60, 13, timer=70, charges={"C": 1})]
        text, _ = coach.sheet(recap([self.round, r2], agent="Miks"), screen=rows)
        self.assertIn("Smokes lancées dans les 15 premières secondes : en attaque 1 manches sur 1 (1) "
                      "· en défense 1 manches sur 1 (13)", text)

    def test_section_de_la_fiche(self):
        text, _ = coach.sheet(self.recap, screen=self.rows)
        for wanted in ("## Mes sorts", "Match lu avant le 7 décembre au soir",
                       "Smokes encore prêtes quand on pose (moi vivant) : 1 poses sur 1",
                       "Mort avec des smokes encore prêtes : 1 fois (manches 1)",
                       "- Manche 1 (perdue) · prêts au début : M-pulse, Harmonize, smokes · lancés : M-pulse 0:10, "
                       "Harmonize 0:25 · à la pose : smokes · à ma mort : smokes"):
            self.assertIn(wanted, text)
        self.assertLess(text.index("## Mes sorts"), text.index("## Manche par manche"))

    def test_pose_sans_smoke_perdue(self):
        rows = self.rows[:8] + [hud(65, timer=65, ab=""),          # smokes lancées à 0:35, avant la pose
                                hud(71, spike=True, ab=""), hud(80, spike=True, ab="", health=None)]
        text, _ = coach.sheet(self.recap, screen=rows)
        self.assertIn("0 poses sur 1 · manches perdues sans smoke à la pose : 1", text)

    def test_sans_journal_pas_de_section(self):
        text, _ = coach.sheet(self.recap)
        self.assertNotIn("## Mes sorts", text)
        text, _ = coach.sheet(self.recap, screen=[{"t": "pas une date", "round": 1, "abilities": None}])
        self.assertNotIn("## Mes sorts", text)

    def test_agent_sans_smokes_connues(self):
        text, _ = coach.sheet(recap([self.round], agent="Jett"), screen=self.rows)   # agent hors de KITS
        self.assertIn("## Mes sorts", text)
        self.assertIn("prêts au début : sort 1, sort 2, signature", text)
        self.assertNotIn("Smokes", text)

    def test_hush_avec_ses_noms_et_sans_smokes(self):
        text, _ = coach.sheet(recap([self.round], agent="Hush"), screen=self.rows)
        self.assertIn("prêts au début : Flow, Flashbulb, Displacement", text)
        self.assertIn("lancés : Flow", text)
        self.assertNotIn("Smokes", text)
        self.assertNotIn("smokes", text)
        self.assertIn("Mort avec au moins deux charges encore prêtes", text)

    def test_journal_lu_avec_son_ancien(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "screen.jsonl"
            old = log.with_suffix(".jsonl.1")
            old.write_text(json.dumps(hud(1)) + "\n" + "pas du json m1 hud\n", encoding="utf-8")
            log.write_text("\n".join(json.dumps(x) for x in (hud(2), hud(3, mid="m2"), {**hud(4), "type": "tab"}))
                           + "\n", encoding="utf-8")
            got = coach.screen_rows(["m1"], log)
        self.assertEqual([r["t"][-6:] for r in got["m1"]], ["01.000", "02.000"])
        self.assertNotIn("m2", got)

    def test_fiche_ecrite_avec_les_sorts(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            with patch.multiple(coach, FOLDER=tmp / "coaching", INDEX=tmp / "coaching" / "index.json",
                                HISTORY=tmp / "history.json", SCREEN_LOG=tmp / "screen.jsonl"):
                coach.SCREEN_LOG.write_text("\n".join(json.dumps(x) for x in self.rows) + "\n", encoding="utf-8")
                files = coach.write_all([self.recap])
                self.assertIn("## Mes sorts", files[0].read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
