from datetime import datetime
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import phospho_angles
import phospho_gouts as tastes


def at(day):
    return datetime.fromisoformat(day + "T12:00:00").timestamp()


def play(artist, title, when, minutes=180):
    ak, tk = phospho_angles.identity(artist, title)
    return {"a": artist, "ti": title, "ak": ak, "tk": tk, "t": when, "listened": minutes}


def catalog(prefix="", when=None):
    when = at("2026-12-03") if when is None else when
    out = []
    for rank in range(1, 12):
        out.extend(play(f"Artiste {rank}", f"{prefix}Titre {rank}", when, 210 - 6 * rank)
                   for _ in range(15 - rank))
    return out


class Gouts(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = tastes.Gouts(tmp / "gouts.json")
        self.enterContext(patch.object(tastes.random, "choice", side_effect=lambda values: values[0]))

    def test_import_migre_le_chouchou_du_navigateur_une_fois(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        old = {"artist": "Pomme", "title": "On brûlera", "at": (now - 1000) * 1000}
        self.assertTrue(self.store.import_favorite(old, now))
        self.assertFalse(self.store.import_favorite({"artist": "Autre", "title": "Son"}, now))
        restarted = tastes.Gouts(self.store.path)
        restarted.refresh(now + tastes.WEEK - 10, catalog())
        self.assertEqual(restarted.data["chouchou"]["title"], "On brûlera")
        restarted.refresh(now + tastes.WEEK, catalog())
        self.assertEqual(restarted.data["chouchou"]["artist"], "Artiste 2")

    def test_import_ne_perd_pas_le_choix_si_le_disque_echoue(self):
        now = at("2026-12-03")
        legacy = {"artist": "Pomme", "title": "On brûlera"}
        with patch.object(self.store, "_save", side_effect=OSError("lecture seule")):
            with self.assertRaises(OSError):
                self.store.import_favorite(legacy, now)
        self.assertNotIn("favorite_imported", self.store.data)
        self.assertTrue(self.store.import_favorite(legacy, now))

    def test_selection_du_mois_rangs_et_exclusions(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        data = self.store.data
        self.assertEqual(data["artiste_du_mois"]["artist"], "Artiste 2")
        self.assertEqual(data["artiste_du_mois"]["ecoutes"], 13)
        self.assertEqual(data["pas_son_truc"]["artist"], "Artiste 4")
        self.assertNotEqual(data["pas_son_truc"]["tk"], data["chouchou"]["tk"])
        self.assertTrue(self.store.refresh(now, catalog(), reroll=True))
        self.assertEqual(data["artiste_du_mois"]["artist"], "Artiste 3")
        self.assertEqual(data["pas_son_truc"]["artist"], "Artiste 5")
        self.assertEqual(data["chouchou"]["artist"], "Artiste 2")

    def test_nouveau_mois_artiste_different_et_pas_de_retour_force(self):
        dec = at("2026-12-03")
        jan = at("2027-01-03")
        self.store.refresh(dec, catalog())
        self.store.refresh(jan, catalog(when=jan))
        self.assertEqual(self.store.data["previous_artist"], "artiste2")
        self.assertEqual(self.store.data["artiste_du_mois"]["artist"], "Artiste 3")
        self.store.refresh(jan, catalog(when=jan), reroll=True)
        self.assertEqual(self.store.data["artiste_du_mois"]["artist"], "Artiste 4")

    def test_raillerie_une_fois_par_jour_et_fini_apres_la_grimace(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        track = {**self.store.data["pas_son_truc"], "playing": True, "started_at": now}
        self.store.observe(now + 0.1, track)
        self.assertEqual(self.store.view(now + 0.1)["reaction"]["id"], str(now))
        self.assertIsNone(self.store.view(now + 3)["reaction"])
        self.store.observe(now + 120.5, {**track, "started_at": now + 120})
        self.assertIsNone(self.store.view(now + 120.5)["reaction"])
        tomorrow = now + 86400
        restarted = tastes.Gouts(self.store.path)
        restarted.observe(tomorrow, {**track, "started_at": tomorrow})
        self.assertIsNotNone(restarted.view(tomorrow)["reaction"])

    def test_chouchou_deja_en_cours_ne_compte_qu_une_fois(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        track = {**self.store.data["chouchou"], "playing": True, "started_at": now}
        with patch("phospho_humeur.record") as mood:
            self.store.observe(now, track)
            self.store.observe(now + 1, track)
            self.store.observe(now + 2, None)
            self.store.observe(now + 3, track)
        self.assertEqual(self.store.view(now + 3)["affinite"], "chouchou")
        mood.assert_called_once_with("chouchou", now, "mon morceau chouchou", key=str(now))

    def test_chouchou_importe_disqualifie_le_morceau_qui_le_fait_raler(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        dislike = self.store.data["pas_son_truc"]
        self.store.import_favorite(dislike, now)
        self.store.refresh(now, catalog())
        self.assertNotEqual(self.store.data["pas_son_truc"]["tk"], dislike["tk"])

    def test_top3_du_mois_protege_sur_tout_le_mois(self):
        now = at("2026-12-31") + 3600
        early = at("2026-12-01")
        rows = catalog(when=now) + [play("Artiste 4", "Titre 4", early, 600) for _ in range(20)]
        self.store.refresh(now, rows)
        self.assertNotEqual(self.store.data["pas_son_truc"]["artist"], "Artiste 4")


    def test_skip_danse_sur_le_plus_ecoute_de_hedi_et_sur_le_chouchou(self):
        now = at("2026-12-03")
        self.store.refresh(now, catalog())
        joue = lambda n: {"artist": f"Artiste {n}", "title": f"Titre {n}", "started_at": now, "playing": True}
        self.store.observe(now, joue(1))
        self.assertEqual(self.store.view(now)["skip"], "hedi")
        self.store.observe(now, joue(7))
        self.assertIsNone(self.store.view(now)["skip"])
        n = int(self.store.data["chouchou"]["title"].split()[1])
        self.store.observe(now, joue(n))
        self.assertEqual(self.store.view(now)["skip"], "phospho")
        self.store.observe(now, None)
        self.assertIsNone(self.store.view(now)["skip"])

    def test_skip_danse_sur_le_morceau_que_hedi_ecoute_en_boucle_cette_semaine(self):
        now = at("2026-12-17")
        boucle = [play("Slayyyter", "OLD TECHNOLOGY", at("2026-12-16")) for _ in range(tastes.SEMAINE_MIN)]
        joue = lambda a, t: {"artist": a, "title": t, "started_at": now, "playing": True}
        for rows, attendu in ((boucle[1:], None), (boucle, "hedi")):
            self.store.refresh(now, catalog() + rows)
            self.store.observe(now, joue("Slayyyter", "OLD TECHNOLOGY"))
            self.assertEqual(self.store.view(now)["skip"], attendu)
        self.store.observe(now, joue("Artiste 1", "Titre 1"))
        self.assertEqual(self.store.view(now)["skip"], "hedi", "celui de toujours compte encore")

    def test_chouchou_au_nom_abime_reconnu_a_nouveau(self):
        now = at("2026-12-03")
        self.store.import_favorite({"artist": "Ronisia", "title": "Cuenta , Shay"}, now)
        self.store.refresh(now, catalog() + [play("Ronisia", "Cuenta (Clip officiel) ft. Meryl, Shay", now)])
        self.assertEqual(self.store.data["chouchou"]["tk"], "ronisia|cuenta")
        self.assertEqual(self.store.data["chouchou"]["at"], now)
        self.assertEqual(self.store.relation("Ronisia", "Cuenta"), "chouchou")


if __name__ == "__main__":
    unittest.main()
