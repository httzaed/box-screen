import json
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_potes as potes

T0 = 1797250000.0


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dossier = tmp / "potes"
        self.dossier.mkdir()
        self.enterContext(patch.multiple(potes, FICHIER=tmp / "potes.json", DOSSIER=self.dossier))
        potes.remise_a_zero()
        self.dits = []
        self.enterContext(patch.object(potes, "_dire", side_effect=lambda t, humeur="calme", voix=True:
                                       self.dits.append((t, voix))))
        self.enterContext(patch.object(potes, "_au_calme", return_value=True))
        self.enterContext(patch.object(potes, "_morceau", return_value=None))
        self.enterContext(patch.object(potes, "record_blindtest", return_value=0))

    def textes(self):
        return [t for t, _ in self.dits]

    def presenter(self, t=T0):
        """Un inconnu reste 20 s avec Hedi : Phospho se présente."""
        potes.vus(True, 1, [], t)
        potes.vus(True, 1, [], t + potes.INCONNU_AVANT)

    def retenir(self, prenom="Sam", t=T0):
        self.presenter(t)
        rep = potes.entendu(f"Phospho, je m'appelle {prenom}.", t + 25)
        n = potes.consigne(t + 26)["retenir"]
        (self.dossier / f"{n}.npy").write_bytes(b"x")
        self.assertTrue(potes.pote_recu({"n": n, "images": 10}, t + 30))
        return n, rep


class Prenoms(Base):
    def test_prenoms_des_numeros(self):
        n, _ = self.retenir("Sam")
        self.assertEqual(["Sam"], potes.prenoms([n, n, "99"]))
        self.assertEqual([], potes.prenoms([]))


class Presentation(Base):
    def test_il_se_presente_une_fois(self):
        potes.vus(True, 1, [], T0)
        self.assertEqual(self.dits, [])
        potes.vus(True, 1, [], T0 + 19)
        self.assertEqual(self.dits, [])
        potes.vus(True, 1, [], T0 + 20)
        self.assertEqual(len(self.dits), 1)
        self.assertIn("je m'appelle", self.textes()[0])
        potes.vus(True, 1, [], T0 + 60)
        self.assertEqual(len(self.dits), 1)                                    # pas deux fois

    def test_pas_sans_hedi_ni_a_plusieurs(self):
        potes.vus(False, 1, [], T0)
        potes.vus(False, 1, [], T0 + 30)
        potes.vus(True, 2, [], T0 + 40)
        potes.vus(True, 2, [], T0 + 80)
        self.assertEqual(self.dits, [])

    def test_retenir_avec_son_accord(self):
        n, rep = self.retenir()
        self.assertIn("Sam", rep)
        data = potes.charger()
        self.assertEqual(data["potes"][n]["prenom"], "Sam")
        self.assertTrue(any("souviendrai" in t or "reconnaîtrai" in t for t in self.textes()))
        self.assertEqual(potes.consigne(T0 + 31), {})

    def test_sans_presentation_ni_inconnu_rien(self):
        self.assertIsNone(potes.entendu("je m'appelle Sam", T0))            # personne d'inconnu devant
        self.assertEqual(potes.consigne(T0), {})

    def test_plusieurs_inconnus_personne_n_est_retenu(self):
        self.presenter()
        potes.vus(True, 2, [], T0 + 22)
        self.assertIn("plusieurs", potes.entendu("Phospho, je m'appelle Sam", T0 + 23))
        self.assertEqual(potes.consigne(T0 + 24), {})

    def test_non_merci(self):
        self.presenter()
        self.assertIn(potes.entendu("Phospho, non merci", T0 + 25),
                      ("Pas de souci, je ne retiens rien.", "D'accord, je t'oublie déjà."))
        self.assertIsNone(potes.entendu("je m'appelle Sam", T0 + 200))

    def test_retiens_moi_de_lui_meme(self):
        potes.vus(True, 1, [], T0)
        self.assertIn("je m'appelle", potes.entendu("Phospho, retiens-moi", T0 + 2))
        self.assertIn("Sam", potes.entendu("Phospho, moi c'est Sam", T0 + 4))

    def test_l_atelier_rate(self):
        self.presenter()
        potes.entendu("Phospho, je m'appelle Sam", T0 + 25)
        n = potes.consigne(T0 + 26)["retenir"]
        potes.pote_recu({"n": n, "erreur": "pas assez bien vu"}, T0 + 40)
        self.assertEqual(potes.charger()["potes"], {})
        self.assertIn("réessaie", self.textes()[-1])


class Potes(Base):
    def test_salut_quand_il_revient(self):
        n, _ = self.retenir()
        self.dits.clear()
        potes.vus(True, 1, [n], T0 + 60)
        self.assertEqual(self.dits, [])                                        # il vient d'arriver
        potes.vus(True, 1, [n], T0 + 4 * 3600)
        self.assertIn("Sam", self.textes()[-1])

    def test_le_morceau_de_sa_derniere_visite(self):
        n, _ = self.retenir()
        with patch.object(potes, "_morceau", return_value={"artiste": "Theodora", "titre": "Zou Bisou"}):
            potes.vus(True, 1, [n], T0 + 100)
        self.dits.clear()
        with patch.object(potes.random, "random", return_value=0.1):
            potes.vus(True, 1, [n], T0 + 5 * 3600)
        self.assertIn("Zou Bisou", self.textes()[-1])

    def test_tu_me_reconnais(self):
        n, _ = self.retenir()
        potes.vus(True, 1, [n], T0 + 50)
        self.assertIn("Sam", potes.entendu("Phospho, tu me reconnais ?", T0 + 51))

    def test_oublie_moi(self):
        n, _ = self.retenir()
        potes.vus(True, 1, [n], T0 + 50)
        self.assertIn("Sam", potes.entendu("Phospho, oublie-moi", T0 + 51))
        self.assertEqual(potes.charger()["potes"], {})
        self.assertFalse((self.dossier / f"{n}.npy").exists())

    def test_oublie_un_prenom(self):
        n, _ = self.retenir("Alex")
        self.assertIn("Alex", potes.entendu("Phospho, oublie Alex", T0 + 9999))
        self.assertEqual(potes.liste(), [])
        self.assertIsNone(potes.entendu("Phospho, oublie ce que j'ai dit", T0 + 9999))

    def test_des_nouvelles_d_un_pote_qui_ne_vient_plus(self):
        n, _ = self.retenir()
        potes.vus(True, 1, [n], T0 + 5 * 3600)                                # deuxième visite
        self.dits.clear()
        plus_tard = T0 + 40 * 86400
        potes.vus(True, 0, [], plus_tard)
        self.assertIn("Sam", self.textes()[-1])
        self.assertIn("39 jours", self.textes()[-1])                       # depuis sa 2e visite
        potes.vus(True, 0, [], plus_tard + 10)
        self.assertEqual(len(self.dits), 1)                                    # une fois


class Pudeur(Base):
    def test_invite_et_prompt(self):
        self.assertFalse(potes.invite(T0))
        self.assertEqual(potes.pour_prompt(T0), "")
        n, _ = self.retenir()
        potes.vus(True, 1, [n], T0 + 50)
        self.assertTrue(potes.invite(T0 + 60))
        self.assertIn("Sam", potes.pour_prompt(T0 + 60))
        self.assertFalse(potes.invite(T0 + 200))

    def test_rien_dit_une_fois_seul(self):
        potes.vus(True, 1, [], T0)
        potes.retenir("menage")
        potes.vus(True, 1, [], T0 + 10)
        self.assertEqual(self.dits, [])                                        # l'invité est encore là
        potes.vus(True, 0, [], T0 + 100)
        self.assertEqual(len(self.dits), 1)
        texte, voix = self.dits[0]
        self.assertIn("ton invité", texte)
        self.assertFalse(voix)                                                  # dans sa bulle seulement
        potes.vus(True, 0, [], T0 + 200)
        self.assertEqual(len(self.dits), 1)


class Visage(unittest.TestCase):
    def test_potes_et_retenue(self):
        import numpy as np
        import vue_visage as vv
        with tempfile.TemporaryDirectory() as d:
            rng = np.random.default_rng(0)
            lucho = vv.normer(rng.normal(size=128))
            vv.ajouter([lucho + 0.01 * rng.normal(size=128) for _ in range(3)], Path(d) / "7.npy")
            p = vv.Potes(d)
            p.relire(0)
            self.assertEqual(p.qui(vv.normer(lucho)), "7")
            self.assertIsNone(p.qui(vv.normer(rng.normal(size=128))))
        pistes = vv.Pistes()
        visage = {"cx": 0.5, "cy": 0.5, "taille": 0.2, "points": None}
        vv.juger(pistes, [visage], 0.0, lambda v: 0.1, identifier=lambda v: None)
        for i in range(1, 4):
            vv.juger(pistes, [visage], i * 0.4, lambda v: 0.1, identifier=lambda v: None)
        self.assertEqual(pistes.liste[0].nom, "inconnu")
        r = vv.Retenue("7", 0.0)
        for i in range(12):
            t = 2 + i * 0.3
            pistes.suivre([visage], t)
            r.voir(pistes, t, lambda piste: [1.0] * 128)
        self.assertEqual(len(r.fini(10)[0]), vv.IMAGES)
        vv.juger(pistes, [visage], 20.0, lambda v: 0.1, identifier=lambda v: "7")
        self.assertEqual(vv.potes_vus(pistes), ["7"])
        self.assertEqual(vv.inconnus(pistes, 20.0), [])


if __name__ == "__main__":
    unittest.main()
