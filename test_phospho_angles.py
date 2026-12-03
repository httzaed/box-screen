import time
import unittest
from unittest.mock import patch

import phospho_angles as angles

NOW = time.mktime((2026, 12, 2, 14, 0, 0, 0, 0, -1))
DAY = 86400


def song(title="Gorilla", artist="Little Simz", at=NOW, listened=60):
    ak, tk = angles.identity(artist, title)
    return {"a": artist, "ti": title, "ak": ak, "tk": tk, "t": at, "listened": listened}


class Angles(unittest.TestCase):
    def test_decouverte_apres_trente_secondes_et_seulement_pour_artiste_inconnu(self):
        track = song(listened=29)
        self.assertEqual(angles.candidates(track, [], NOW), {})
        track["listened"] = 30
        self.assertEqual(angles.candidates(track, [], NOW), {
            "decouverte": {"titre": "Gorilla", "artiste": "Little Simz"}
        })
        self.assertNotIn("decouverte", angles.candidates(track, [song("Introvert", at=NOW - DAY)], NOW))

    def test_boucle_jour_troisieme_ecoute_et_uniquement_les_faits_du_jour(self):
        prior = [song(at=NOW - DAY), song(at=NOW - 3600), song(at=NOW - 1800)]
        options = angles.candidates(song(), prior, NOW)
        self.assertEqual(options["boucle_jour"], {
            "titre": "Gorilla", "artiste": "Little Simz", "écoutes de ce morceau aujourd'hui": 3
        })
        self.assertNotIn("boucle_jour", angles.candidates(song(), prior[1:] + [song(at=NOW - 600)], NOW))

    def test_retour_compte_depuis_la_derniere_ecoute(self):
        aged = song(at=NOW - 15 * DAY)
        recent = song(at=NOW - 2 * DAY)
        self.assertEqual(angles.candidates(song(), [aged], NOW)["retour"]["jours depuis la dernière écoute"], 15)
        self.assertNotIn("retour", angles.candidates(song(), [aged, recent], NOW))

    def test_serie_de_trois_titres_distincts_rapproches(self):
        a = song("Introvert", at=NOW - 400)
        b = song("Woman", at=NOW - 200)
        self.assertEqual(angles.candidates(song(), [a, b], NOW)["serie_artiste"], {
            "artiste": "Little Simz", "morceaux d'affilée": 3
        })
        self.assertNotIn("serie_artiste", angles.candidates(song(), [a, dict(b, tk=a["tk"])], NOW))
        self.assertNotIn("serie_artiste", angles.candidates(song(), [song("Introvert", at=NOW - DAY), b], NOW))

    def test_heure_ecoute_de_nuit_ou_tendance_et_pas_un_echantillon_unique(self):
        night = NOW - 12 * 3600
        self.assertIn("heure", angles.candidates(song(at=night), [], night))
        self.assertNotIn("heure", angles.candidates(song(), [song(at=night)], NOW))
        past = [song(at=night - 2 * DAY), song(at=night - DAY), song(at=night)]
        self.assertEqual(angles.candidates(song(), past, NOW)["heure"]["part des écoutes la nuit"], "100 %")

    def test_classement_doit_depasser_le_leader_hebdomadaire(self):
        previous = "Introvert"
        listens = [song(previous, at=NOW - 3600), song(at=NOW - 1800)]
        self.assertEqual(angles.candidates(song(), listens, NOW)["classement"]["morceau dépassé"], previous)
        self.assertNotIn("classement", angles.candidates(song(), listens[:1], NOW))

    def test_humeur_musique_reservee_aux_jours_ou_elle_est_marquee(self):
        track = song()
        self.assertNotIn("humeur", angles.candidates(track, [], NOW, mood="normal"))
        self.assertEqual(angles.candidates(track, [], NOW, mood="ronchon")["humeur"], {
            "titre": "Gorilla", "artiste": "Little Simz", "humeur de Phospho": "ronchon"
        })

    def test_palier_et_rotation(self):
        past = [song(at=NOW - i * DAY) for i in range(9, 0, -1)]
        self.assertEqual(angles.candidates(song(), past, NOW)["palier"]["nombre total d'écoutes"], 10)
        self.assertNotIn("palier", angles.candidates(song(), past[1:], NOW))
        self.assertEqual(angles.pick(["palier", "retour"], [], NOW), "retour")
        self.assertIsNone(angles.pick(["retour"], [[NOW - DAY, "retour"]], NOW))
        history = [[NOW - 90, "retour"], [NOW - 60, "retour"], [NOW - 30, "heure"]]
        self.assertEqual(angles.pick(["retour", "palier", "heure"], history, NOW), "palier")

    def test_prepare_exclut_un_podcast_et_ne_compte_pas_le_direct_deux_fois(self):
        now = {"artist": "Mediapart", "title": "Le podcast", "source": "LRCLIB",
               "duration": 120, "listened": 60, "started_at": NOW}
        history = [{"artist": "Little Simz", "title": "Gorilla (Official Audio)", "t": NOW - 60,
                    "duration": 180, "lyrics": "LRCLIB", "listened": 50}]
        with patch("wrapped.load_exclude", return_value={"include": [], "artists": ["mediapart"], "titles": []}):
            current, earlier = angles.prepare(now, history)
            self.assertIsNone(current)
            self.assertEqual(len(earlier), 1)
            current, earlier = angles.prepare(dict(now, artist="Little Simz", title="Gorilla"), history)
            self.assertEqual(earlier[0]["tk"], current["tk"])
            self.assertEqual(len(earlier), 1)


if __name__ == "__main__":
    unittest.main()
