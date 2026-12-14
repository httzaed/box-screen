"""Classement du dimanche soir (phospho_classement.py). Lancer : python3 -m unittest test_phospho_classement"""
from datetime import datetime, timedelta
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_classement as cl

DIMANCHE_SOIR = datetime(2026, 12, 13, 20, 0)      # dimanche 13 décembre, 20 h
LUNDI = datetime(2026, 12, 7)                      # lundi de cette semaine


def ecoutes(cle, n, jour):
    artiste, titre = cle.split("|")
    return [{"tk": cle, "a": artiste.capitalize(), "ti": titre.capitalize(), "t": (jour + timedelta(hours=k)).timestamp(),
             "listened": 180, "vid": "aaaaaaaaaaa"} for k in range(n)]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(cl, "FILE", tmp / "classement.json"))
        self.enterContext(patch.object(cl, "_emission", None))
        import wrapped
        self.enterContext(patch.object(wrapped, "load_history", return_value=[]))
        self.enterContext(patch.object(cl, "_numero_extrait", return_value="123456"))
        self.rng = random.Random(0)


class Semaine(Base):
    def test_quelle_semaine(self):
        self.assertEqual(cl.offset_a_presenter(DIMANCHE_SOIR), 0)
        self.assertEqual(cl.offset_a_presenter(DIMANCHE_SOIR.replace(hour=18)), -1)
        self.assertEqual(cl.offset_a_presenter(DIMANCHE_SOIR + timedelta(days=1)), -1)     # lundi : la semaine finie
        self.assertEqual(cl.lundi(DIMANCHE_SOIR), "2026-12-07")
        self.assertEqual(cl.lundi(DIMANCHE_SOIR + timedelta(days=1), -1), "2026-12-07")

    def test_top_10_de_la_semaine(self):
        rows = []
        for k in range(12):
            rows += ecoutes(f"a{k}|t{k}", 12 - k, LUNDI)
        rows += ecoutes("vieux|son", 30, LUNDI - timedelta(days=10))                     # semaine d'avant
        t = cl.top(DIMANCHE_SOIR, 0, rows)
        self.assertEqual(len(t), 10)
        self.assertEqual([x["cle"] for x in t[:2]], ["a0|t0", "a1|t1"])
        self.assertEqual((t[0]["rang"], t[0]["plays"], t[0]["minutes"]), (1, 12, 36))


class Mouvements(unittest.TestCase):
    avant = [{"cle": "a", "rang": 1}, {"cle": "b", "rang": 2}, {"cle": "c", "rang": 9}]

    def test_montee_chute_stable(self):
        self.assertEqual(cl.mouvement("c", 3, self.avant, []), {"type": "monte", "de": 6})
        self.assertEqual(cl.mouvement("a", 4, self.avant, []), {"type": "descend", "de": 3})
        self.assertEqual(cl.mouvement("b", 2, self.avant, []), {"type": "stable"})

    def test_nouvelle_entree_ou_retour(self):
        self.assertEqual(cl.mouvement("z", 5, self.avant, []), {"type": "nouvelle"})
        self.assertEqual(cl.mouvement("z", 5, self.avant, [[{"cle": "z", "rang": 3}]]), {"type": "retour"})

    def test_semaines_au_sommet(self):
        tops = [[{"cle": "a"}], [{"cle": "a"}], [{"cle": "b"}], [{"cle": "a"}]]
        self.assertEqual(cl.semaines_au_sommet("a", tops), 2)
        self.assertEqual(cl.semaines_au_sommet("b", tops), 0)


class Emission(Base):
    def rows(self):
        rows = ecoutes("rosalia|malamente", 9, LUNDI) + ecoutes("angele|bruxelles", 7, LUNDI) + ecoutes("simz|flood", 5, LUNDI)
        rows += ecoutes("angele|bruxelles", 8, LUNDI - timedelta(days=7)) + ecoutes("simz|flood", 2, LUNDI - timedelta(days=7))
        return rows

    def test_du_10_au_1_avec_mouvements_et_phrases(self):
        e = cl.emission(DIMANCHE_SOIR, self.rng, rows=self.rows())
        self.assertTrue(e["ok"])
        self.assertEqual([p["rang"] for p in e["places"]], [3, 2, 1])
        self.assertEqual([p["mouvement"]["type"] for p in e["places"]], ["descend", "descend", "nouvelle"])
        un = e["places"][-1]
        self.assertEqual((un["artist"], un["n"]), ("Rosalia", "123456"))
        self.assertIn("Angele", un["phrase"], "le numéro 1 d'avant est détrôné")
        for p in e["places"]:
            self.assertNotIn("{", p["phrase"])
        self.assertIn("semaine", e["semaine"].lower())

    def test_numero_1_qui_tient(self):
        rows = self.rows() + ecoutes("rosalia|malamente", 20, LUNDI - timedelta(days=7))
        e = cl.emission(DIMANCHE_SOIR, self.rng, rows=rows)
        self.assertEqual(e["places"][-1]["semaines_n1"], 2)
        self.assertIn("deuxième", e["places"][-1]["phrase"])

    def test_pas_assez_de_musique(self):
        e = cl.emission(DIMANCHE_SOIR, self.rng, rows=ecoutes("a|b", 3, LUNDI))
        self.assertFalse(e["ok"])
        self.assertTrue(e["message"])

    def test_phospho_dit_les_phrases_dans_l_ordre(self):
        e = cl.emission(DIMANCHE_SOIR, self.rng, rows=self.rows())
        voice = Mock()
        voice.announce.return_value = True
        with patch.dict(sys.modules, phospho_voice=voice):
            self.assertEqual(cl.parler(0)["texte"], e["intro"])
            self.assertEqual(cl.parler(3)["texte"], e["places"][-1]["phrase"])
            self.assertEqual(cl.parler(4)["texte"], e["fin"])
            self.assertFalse(cl.parler(5)["ok"])
            self.assertFalse(cl.parler("1")["ok"])
        voice.announce.assert_called_with(e["fin"], humeur="calme")

    def test_le_ton_de_la_voix_suit_le_cas(self):
        e = cl.emission(DIMANCHE_SOIR, self.rng, rows=self.rows())
        voice = Mock()
        voice.announce.return_value = True
        with patch.dict(sys.modules, phospho_voice=voice):
            cl.parler(0)
            self.assertEqual(voice.announce.call_args.kwargs["humeur"], "excite")        # l'intro
            cl.parler(len(e["places"]))
            self.assertEqual(voice.announce.call_args.kwargs["humeur"], "excite")        # le numéro 1
        self.assertEqual(cl.humeur("descend"), "calme")
        self.assertEqual(cl.humeur("manquee"), "agace")
        self.assertIsNone(cl.humeur("cas_inconnu"))

    def test_les_humeurs_du_fichier_sont_connues(self):
        table = cl.phrases().get("humeurs") or {}
        self.assertTrue(table)
        for cas, ton in table.items():
            with self.subTest(cas=cas):
                self.assertIn(cas, cl.phrases())
                self.assertIn(ton, cl.HUMEURS_VOIX)

    def test_vu_ajoute_un_disque_d_or_une_fois(self):
        cl.emission(DIMANCHE_SOIR, self.rng, rows=self.rows())
        self.assertTrue(cl.vu()["ok"])
        self.assertTrue(cl.vu()["ok"])
        d = cl.disques_or()
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["semaine"], d[0]["title"]), ("2026-12-07", "Malamente"))

    def test_semaine_proposee_jamais_vue_puis_remarquee_une_fois(self):
        cl.propose(DIMANCHE_SOIR)
        suivant = DIMANCHE_SOIR + timedelta(days=7)
        rows = self.rows() + ecoutes("rosalia|malamente", 9, LUNDI + timedelta(days=7)) \
            + ecoutes("angele|bruxelles", 7, LUNDI + timedelta(days=7)) + ecoutes("simz|flood", 5, LUNDI + timedelta(days=7))
        manquee = cl.phrases()["manquee"]
        e = cl.emission(suivant, self.rng, rows=rows)
        self.assertTrue(any(e["intro"].startswith(m) for m in manquee))
        e = cl.emission(suivant, self.rng, rows=rows)
        self.assertFalse(any(e["intro"].startswith(m) for m in manquee))


class Proposition(Base):
    def test_dimanche_apres_19_h_sans_musique_une_fois(self):
        self.assertTrue(cl.a_proposer(DIMANCHE_SOIR, music_on=False))
        self.assertTrue(cl.a_proposer(DIMANCHE_SOIR, music_on=None))
        self.assertFalse(cl.a_proposer(DIMANCHE_SOIR, music_on=True))
        self.assertFalse(cl.a_proposer(DIMANCHE_SOIR.replace(hour=18), music_on=False))
        self.assertFalse(cl.a_proposer(DIMANCHE_SOIR - timedelta(days=1), music_on=False))
        self.assertTrue(cl.propose(DIMANCHE_SOIR))
        self.assertFalse(cl.a_proposer(DIMANCHE_SOIR, music_on=False))


class Phrases(unittest.TestCase):
    def test_toutes_les_phrases_se_remplissent(self):
        v = {"artiste": "Angèle", "titre": "Bruxelles je t'aime", "ecoutes": 12, "rang": 4, "minutes": 40, "de": 3,
             "fois": "deuxième", "ancien": "Rosalía", "n": 10}
        data = cl.phrases()
        for cas in ("propose", "intro", "manquee", "nouvelle", "retour", "monte", "grosse_montee", "descend", "stable",
                    "numero1", "numero1_detrone", "numero1_garde", "fin", "pas_assez"):
            with self.subTest(cas=cas):
                self.assertTrue(data.get(cas))
                for texte in data[cas]:
                    texte.format(**v)
                    self.assertNotIn("—", texte)
                    self.assertLessEqual(len(texte.format(**v)), 200, "announce coupe au-delà de 200 caractères")


class Led(unittest.TestCase):
    def test_flash_et_or_qui_s_eteignent(self):
        stubs = {name: Mock() for name in ("openrgb", "openrgb.utils", "led_colors", "rhythm_dsp")}
        stubs["led_colors"].COLORS = {}
        with patch.dict(sys.modules, stubs):
            sys.modules.pop("led_fans", None)
            import led_fans
            self.assertEqual(led_fans.effet_couleur("place", 0, 0)[:3], (255, 255, 255))
            self.assertIsNone(led_fans.effet_couleur("place", 1.0, 0))
            r, g, b, level = led_fans.effet_couleur("or", 2.0, 3)
            self.assertEqual((r, b), (255, 20))
            self.assertTrue(150 <= g <= 210 and 0 < level <= 1)
            self.assertIsNone(led_fans.effet_couleur("or", 7.0, 0))
            self.assertFalse(led_fans.effet("rien"))
            self.assertTrue(led_fans.effet("or", now=5.0))
            colors = [None] * 300
            led_fans._effet_leds(colors, [0, 1], 6.0, lambda r, g, b, i=1.0: (r, g, b))
            self.assertEqual(colors[led_fans.ZONE_OFFSET][0], 255)
            led_fans._effet_leds(colors, [0, 1], 20.0, lambda r, g, b, i=1.0: (r, g, b))
            self.assertIsNone(led_fans._effet["kind"])
            sys.modules.pop("led_fans", None)


if __name__ == "__main__":
    unittest.main()
