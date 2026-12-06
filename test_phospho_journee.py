import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import phospho_journee as journee


def at(day, hour, minute=0):
    return datetime.datetime.fromisoformat(day).replace(hour=hour, minute=minute).timestamp()


def play(artist, title, t, listened=180):
    key = lambda text: "".join(c for c in text.lower() if c.isalnum())
    return {"a": artist, "ti": title, "ak": key(artist), "tk": key(artist) + "|" + key(title), "t": t,
            "listened": listened}


def match(day, hour, rw, rl, mode="competitive", agent="Hush", map_name="Haven"):
    stamp = datetime.datetime.fromisoformat(day).replace(hour=hour).astimezone(datetime.timezone.utc)
    return {"id": f"{day}-{hour}", "at": stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "mode": mode, "agent": agent,
            "map": map_name, "rw": rw, "rl": rl}


def elo(day, hour, earned):
    stamp = datetime.datetime.fromisoformat(day).replace(hour=hour).astimezone(datetime.timezone.utc)
    return {"at": stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "elo": 1000, "earned": earned}


NOW = at("2026-12-06", 14)                                   # dimanche 6 décembre, 14 h
PLAYS = [
    play("THEODORA", "GO!", at("2026-12-05", 15)), play("THEODORA", "GO!", at("2026-12-05", 16)),
    play("THEODORA", "GO!", at("2026-12-06", 2)),            # 2 h du matin : encore la journée du 5
    play("Peggy Gou", "Lobster Telephone", at("2026-12-05", 17), listened=600),
    play("Ronisia", "Cuenta", at("2026-12-06", 10)),          # aujourd'hui
    play("Mahalia", "Sober", at("2026-12-04", 12)),           # avant-hier
]
HISTORY = ([match("2026-12-05", 18, 13, 7), match("2026-12-05", 19, 5, 13), match("2026-12-06", 3, 13, 11, agent="Sova"),
            match("2026-12-05", 20, 40, 12, mode="deathmatch"), match("2026-12-06", 11, 13, 2),
            match("2026-12-04", 20, 13, 0)],
           {"a": elo("2026-12-05", 18, 18), "b": elo("2026-12-05", 19, -17), "c": elo("2026-12-06", 11, 20)})


class Jour(unittest.TestCase):
    def test_la_journee_va_de_5_h_a_5_h(self):
        start, end = journee.bounds("2026-12-05")
        self.assertEqual((start, end), (at("2026-12-05", 5), at("2026-12-06", 5)))
        self.assertEqual(journee.today(at("2026-12-06", 2)), "2026-12-05")
        self.assertEqual(journee.yesterday(NOW), "2026-12-05")


class Donnees(unittest.TestCase):
    def test_musique_d_une_journee(self):
        music = journee.music(*journee.bounds("2026-12-05"), PLAYS)
        self.assertEqual((music["ecoutes"], music["morceaux"], music["minutes"]), (4, 2, 19))
        self.assertEqual(music["artistes"], [{"artiste": "Peggy Gou", "minutes": 10}, {"artiste": "THEODORA", "minutes": 9}])
        self.assertEqual(music["top"], {"titre": "GO!", "artiste": "THEODORA", "fois": 3})

    def test_valorant_d_une_journee_sans_les_modes_sans_manches(self):
        valo = journee.valorant(*journee.bounds("2026-12-05"), HISTORY)
        self.assertEqual((valo["parties"], valo["victoires"], valo["defaites"], valo["nuls"]), (3, 2, 1, 0))
        self.assertEqual(valo["agent"], {"nom": "Hush", "parties": 2})
        self.assertEqual(valo["rr"], 1)

    def test_fichier_absent_ou_abime(self):
        with TemporaryDirectory() as folder, patch("phospho_outils.MATCHES", Path(folder) / "rien.json"):
            self.assertEqual(journee.valorant(0, 10)["parties"], 0)
            Path(folder, "rien.json").write_text("{pas du json", encoding="utf-8")
            self.assertEqual(journee.valorant(0, 10)["parties"], 0)
            Path(folder, "rien.json").write_text(json.dumps({"rows": {"x": HISTORY[0][0]}, "elo": HISTORY[1]}),
                                                 encoding="utf-8")
            self.assertEqual(journee.valorant(*journee.bounds("2026-12-05"))["rr"], 1)


class Briefing(unittest.TestCase):
    def test_hier_en_une_phrase(self):
        self.assertEqual(
            journee.briefing(NOW, plays=PLAYS, history=HISTORY, level="content"),
            "Salut Hedi. Hier : 3 parties, 2 victoires et 1 défaite, 1 RR gagné. "
            "Ton morceau : « GO! » de THEODORA, 3 fois. Moi, ça va bien.")

    def test_sans_partie_ou_sans_morceau_repete(self):
        self.assertEqual(journee.briefing(NOW, plays=PLAYS, history=([], {}), level="ronchon"),
                         "Salut Hedi. Hier, ton morceau : « GO! » de THEODORA, 3 fois. Moi, je boude un peu.")
        once = [play("Peggy Gou", "Lobster Telephone", at("2026-12-05", 17), listened=600)]
        self.assertEqual(journee.briefing(NOW, plays=once, history=HISTORY, level="normal"),
                         "Salut Hedi. Hier : 3 parties, 2 victoires et 1 défaite, 1 RR gagné. "
                         "Tu as surtout écouté Peggy Gou, 10 min. Moi, ça va.")
        self.assertEqual(journee.briefing(NOW, plays=once, history=([], {}), level="normal"),
                         "Salut Hedi. Hier, tu as surtout écouté Peggy Gou, 10 min. Moi, ça va.")

    def test_rr_perdus_et_sans_rr(self):
        lost = (HISTORY[0], {"a": elo("2026-12-05", 18, -20)})
        self.assertIn("20 RR perdus.", journee.briefing(NOW, plays=[], history=lost, level="normal"))
        self.assertIn("1 défaite.", journee.briefing(NOW, plays=[], history=(HISTORY[0], {}), level="normal"))

    def test_rien_hier_pas_de_briefing(self):
        self.assertIsNone(journee.briefing(at("2026-12-03", 14), plays=PLAYS, history=HISTORY, level="normal"))


class Generique(unittest.TestCase):
    def roll(self, now=at("2026-12-06", 4), **kw):
        base = dict(plays=PLAYS, history=HISTORY, mood={"niveau": "content", "raisons": ["une victoire sur Haven"]},
                    exchanges=4)
        return journee.generique(now, **{**base, **kw})

    def test_a_4_h_du_matin_c_est_encore_la_journee_d_hier(self):
        roll = self.roll()
        self.assertEqual((roll["jour"], roll["calme"], roll["fin"]), ("samedi 5 décembre", False, "Réalisé par Hedi"))
        sections = {s["titre"]: s["lignes"] for s in roll["sections"]}
        self.assertEqual(sections["Avec"], [["Peggy Gou", "10 min"], ["THEODORA", "9 min"]])
        self.assertEqual(sections["Le morceau du jour"], [["GO!", "THEODORA · 3 fois"]])
        self.assertEqual(sections["Sur le terrain"], [["Hush", "2 parties"], ["Bilan", "2 victoires et 1 défaite"],
                                                      ["RR", "+1"], ["Décor principal", "Haven"]])
        self.assertEqual(sections["En chiffres"], [["Musique", "19 min"], ["Morceaux différents", "2"],
                                                   ["Questions à Phospho", "4"]])
        self.assertEqual(sections["Phospho, ce soir"], [["content", ""], ["une victoire sur Haven", ""]])

    def test_journee_calme(self):
        roll = self.roll(at("2026-12-01", 22), exchanges=0, mood={"niveau": "normal", "raisons": []})
        self.assertTrue(roll["calme"])
        self.assertEqual([s["titre"] for s in roll["sections"]], ["Phospho, ce soir"])

    def test_les_questions_du_jour_sont_comptees_dans_le_journal(self):
        with TemporaryDirectory() as folder, patch("phospho_conversation.FILE", Path(folder) / "c.jsonl"):
            self.assertEqual(journee._exchanges(0, 100), 0)
            Path(folder, "c.jsonl").write_text('{"at": 10}\n{"at": 50.5}\npas du json\n{"at": 500}\n', encoding="utf-8")
            self.assertEqual(journee._exchanges(0, 100), 2)


if __name__ == "__main__":
    unittest.main()
