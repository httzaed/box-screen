"""Qui parle (phospho_qui.py) et la signature d'une voix (voix_empreinte.py), sans micro ni modèle."""
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import phospho_llm as llm
import phospho_potes as potes
import phospho_qui as qui
import phospho_voice as voice
import voix_empreinte as ve

T = 1_797_000_000.0


def voix(graine):
    r = random.Random(graine)
    return qui._normer([r.gauss(0, 1) for _ in range(qui.TAILLE)])


def proche(v, score, graine=99):
    """Une voix dont la ressemblance avec v est exactement score."""
    b = voix(graine)
    p = sum(x * y for x, y in zip(v, b))
    b = qui._normer([x - p * y for x, y in zip(b, v)])
    return [score * x + math.sqrt(1 - score * score) * y for x, y in zip(v, b)]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for nom, chemin in (("HEDI", tmp / "voix" / "hedi.json"), ("POTES", tmp / "voix" / "potes")):
            self.enterContext(patch.object(qui, nom, chemin))
        self.enterContext(patch.object(potes, "FICHIER", tmp / "vue" / "potes.json"))
        self.enterContext(patch.object(potes, "DOSSIER", tmp / "vue" / "potes"))
        potes.remise_a_zero()
        qui.remise_a_zero()
        self.addCleanup(potes.remise_a_zero)
        self.addCleanup(qui.remise_a_zero)
        potes._ecrire({"potes": {"2": {"prenom": "Cass", "visites": []}}, "suivant": 3})
        self.hedi, self.cass = voix(1), voix(2)
        qui.garder_hedi(self.hedi, 10)

    def dit(self, texte, v, t, s=2.5):
        qui.phrase(v, s, t)
        return qui.entendu(texte, t)

    def retenir_cass(self):
        self.assertIn("journée", self.dit("Phospho, retiens ma voix, c'est Cass.", proche(self.cass, .8, 3), T))
        self.assertIn("encore", self.dit("J'ai bossé toute la journée.", proche(self.cass, .8, 4), T + 10))
        self.assertIn("C'est bon Cass", self.dit("Et après on a mangé.", proche(self.cass, .8, 5), T + 20))


class Juger(Base):
    def test_hedi_autre_pas_sur(self):
        for score, duree, attendu in ((.7, 1.2, "hedi"), (.4, 3, None), (.1, 3, "autre"), (.1, 1.2, "autre"),
                                        (.26, 1.2, None), (.1, .9, None), (.33, 2, None), (.32, 4.8, "autre"), (.46, 5.9, None)):
            with self.subTest(score=score, duree=duree):
                self.assertEqual(qui.juger(proche(self.hedi, score), duree)["qui"], attendu)

    def test_rien_sans_la_voix_de_hedi_ni_sans_signature(self):
        self.assertIsNone(qui.juger(None, 2)["qui"])
        self.assertIsNone(qui.juger([0.0] * 192, 2)["qui"])
        self.assertIsNone(qui.juger(["x"] * 192, 2)["qui"])
        qui.HEDI.unlink()
        self.assertIsNone(qui.juger(voix(5), 2)["qui"])
        self.assertFalse(qui.invite(T))

    def test_une_phrase_ne_vaut_que_pour_elle(self):
        qui.phrase(self.hedi, 2, T)
        self.assertEqual(qui.nom(T + 1), "Hedi")
        qui.phrase(None, None, T + 2)
        self.assertIsNone(qui.nom(T + 3))


class Discret(Base):
    def test_une_autre_voix_rend_discret_camera_eteinte(self):
        self.assertFalse(potes.invite(T))
        qui.phrase(proche(self.hedi, .7), 2, T)
        self.assertFalse(potes.invite(T))
        qui.phrase(proche(self.hedi, .05), 2, T)
        self.assertTrue(potes.invite(T + 60))
        self.assertIn("quelqu'un d'autre", potes.pour_prompt(T + 60))
        self.assertFalse(potes.invite(T + 200))

    def test_le_prompt_dit_qui_parle(self):
        self.assertIn("Tu ne reconnais pas les voix", llm._regle_pudeur("X.", None))
        regle = llm._regle_pudeur("X.", "Cass")
        self.assertIn("c'est Cass qui vient de parler", regle)
        self.assertNotIn("Tu ne reconnais pas les voix", regle)
        self.assertIn("pas son prénom", llm._regle_pudeur("X.", "un invité"))
        with patch.object(potes, "liste", return_value=[{"prenom": "Cass"}]):
            self.assertEqual(llm._prenom_devine("Salut Cass !", "ça va ? None"), "Cass")
            self.assertEqual(llm._prenom_devine("Salut Cass !", "ça va ? Cass"), "")


class Potes(Base):
    def test_retenir_reconnaitre_oublier(self):
        self.retenir_cass()
        r = qui.phrase(proche(self.cass, .8, 6), 2, T + 30)
        self.assertEqual((r["qui"], r["prenom"]), ("pote", "Cass"))
        self.assertIn("Cass", potes.pour_prompt(T + 31))
        self.assertIn("effacée", qui.entendu("Phospho, oublie ma voix", T + 32))
        self.assertIsNone(qui._lire(qui.POTES / "2.json"))

    def test_oublier_le_pote_efface_sa_voix(self):
        self.retenir_cass()
        potes.oublier("2")
        self.assertFalse((qui.POTES / "2.json").exists())

    def test_hedi_ne_dit_pas_oui_a_sa_place(self):
        self.assertIn("lui-même", self.dit("Retiens ma voix, c'est Cass", proche(self.hedi, .7), T))
        self.assertIsNone(qui._e["apprend"])

    def test_un_inconnu_rien_n_est_garde(self):
        self.assertIn("connaît pas", self.dit("Retiens ma voix, c'est Marie", voix(7), T))
        self.assertIn("prénom", self.dit("Retiens ma voix", voix(7), T))
        self.assertFalse(qui.POTES.exists())

    def test_les_phrases_des_autres_ne_comptent_pas(self):
        self.dit("retiens ma voix, c'est Cass", self.cass, T)
        self.assertIsNone(self.dit("Ouvre Valo", proche(self.hedi, .8), T + 5))          # Hedi : sa demande passe
        self.assertIn("mal entendu", self.dit("Coucou", voix(8), T + 8))
        self.assertEqual(len(qui._e["apprend"]["vs"]), 1)
        self.assertIn("ne retiens rien", self.dit("Laisse tomber", self.cass, T + 10))
        self.dit("retiens ma voix, c'est Cass", self.cass, T + 20)
        self.assertIsNone(self.dit("Il fait quel temps ?", self.cass, T + 20 + qui.APPRENDRE_MAX + 1))

    def test_phrases_ordinaires(self):
        for texte in ("Oublie Cass", "Monte la voix", "Retiens que j'aime le jazz", "Ma voix est bizarre"):
            self.assertIsNone(self.dit(texte, self.hedi, T), texte)


class Serveur(Base):
    def test_le_journal_dit_qui(self):
        self.assertEqual(voice._qui_parle({"empreinte": proche(self.hedi, .7), "parole": 2}), "hedi 0.7")
        self.assertEqual(voice._qui_parle({"empreinte": proche(self.hedi, .4), "parole": 2}), "pas sûr 0.4")
        self.assertIsNone(voice._qui_parle({}))


class Signature(unittest.TestCase):
    def test_parole_sans_les_silences(self):
        t = np.arange(16000) / 16000
        son = np.concatenate([np.zeros(16000), 0.2 * np.sin(2 * np.pi * 200 * t), np.zeros(16000)]).astype(np.float32)
        self.assertAlmostEqual(len(ve.parole(son)) / 16000, 1.2, delta=.05)
        self.assertEqual(ve.traits(son[:16000 + 400]).shape, (101, 80))

    def test_trop_court_ou_sans_modele(self):
        s = ve.Signature()
        self.assertIsNone(s.empreinte(np.zeros(16000, np.float32))[0])
        with patch.object(ve, "MODELE", Path("/nulle/part")):
            self.assertIsNone(s.empreinte(np.random.default_rng(0).normal(0, .1, 48000).astype(np.float32))[0])


if __name__ == "__main__":
    unittest.main()
