from datetime import datetime
import unittest
from unittest.mock import patch

import phospho_angles as angles
import phospho_souvenirs as memories


def ts(date):
    return datetime.fromisoformat(date + "T13:00:00").timestamp()


def play(day, title="Gorilla", artist="Little Simz", extra=0):
    ak, tk = angles.identity(artist, title)
    return {"a": artist, "ti": title, "ak": ak, "tk": tk, "t": ts(day) + extra}


def match(day, **updates):
    return {"at": day + "T12:00:00", "mode": "competitive", "map": "Ascent",
            "agent": "Jett", "k": 29, "d": 13, "rw": 13, "rl": 9, **updates}


class Souvenirs(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("wrapped.tracker.current", return_value=None))

    def test_jour_exact_et_plus_ancien_a_note_egale(self):
        rows = [match("2026-11-26"), match("2025-12-03"), match("2025-12-02", k=50, detail={"mvp": True})]
        hit = memories.best(ts("2026-12-03"), music=[], matches=rows)
        self.assertEqual(hit["date"], "2025-12-03")
        self.assertEqual(hit["facts"]["quand"], "il y a un an")
        self.assertEqual(hit["text"], "Il y a un an, tu faisais 29 kills sur Ascent avec Jett.")
        next_hit = memories.best(ts("2026-12-03"), seen={hit["date"]}, music=[], matches=rows)
        self.assertEqual(next_hit["date"], "2026-11-26")

    def test_defaite_banale_ignoree_mais_ace_remarquable_retenu(self):
        day = "2026-11-26"
        loss = match(day, k=15, d=20, rw=9, rl=13)
        self.assertIsNone(memories.best(ts("2026-12-03"), music=[], matches=[loss]))
        loss["detail"] = {"multis": {"ACE": 1}}
        hit = memories.best(ts("2026-12-03"), music=[], matches=[loss])
        self.assertEqual(hit["facts"]["résultat du match"], "défaite")
        self.assertEqual(hit["mood"], "encourage")
        self.assertIn("tu faisais un ace sur Ascent", hit["text"])
        self.assertNotIn("distinction", hit["facts"])

    def test_musique_avant_le_29_octobre_ignoree(self):
        rows = [play("2026-10-28", extra=i) for i in range(3)]
        self.assertIsNone(memories.best(ts("2026-11-04"), music=rows, matches=[]))
        rows = [play("2026-10-29", extra=i) for i in range(3)]
        self.assertEqual(memories.best(ts("2026-11-05"), music=rows, matches=[])["date"], "2026-10-29")

    def test_morceau_oublie_ou_reecoute(self):
        old = [play("2026-11-26", extra=i) for i in range(3)]
        self.assertIsNone(memories.best(ts("2026-12-03"), music=old[:2], matches=[]))
        hit = memories.best(ts("2026-12-03"), music=old, matches=[])
        self.assertEqual(hit["facts"]["réécouté depuis"], "non")
        self.assertEqual(hit["facts"]["écoutes du morceau"], 3)
        new = [*old, play("2026-11-30")]
        hit = memories.best(ts("2026-12-03"), music=new, matches=[])
        self.assertEqual(hit["facts"]["réécouté depuis"], "oui")

    def test_un_artiste_sur_trois_titres_distincts(self):
        rows = [play("2026-11-26", title=title, extra=i)
                for i, title in enumerate(("Gorilla", "Introvert", "Woman"))]
        hit = memories.best(ts("2026-12-03"), music=rows, matches=[])
        self.assertEqual(hit["facts"]["artiste le plus écouté"], "Little Simz")
        self.assertNotIn("titre en boucle", hit["facts"])


if __name__ == "__main__":
    unittest.main()
