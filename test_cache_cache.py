"""Tests de cache_cache.py. Hedi lit peut-être ce fichier : aucune cachette n'est nommée ici."""
import json
import random
import tempfile
import time
import unittest
from pathlib import Path

import cache_cache as C

T = time.mktime((2026, 12, 18, 15, 0, 0, 0, 0, -1))


def photo(**k):
    return {"idle": 200, "partie": False, "valo": False, "garde": "calme", **k}


class Base(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.ancien, C.FILE = C.FILE, Path(self.dossier.name) / "cache_cache.json"
        self.recu = []
        C._diffuser, C._pages, C._partie = (lambda t, m: self.recu.append((t, m))), None, None

    def tearDown(self):
        C.FILE, C._diffuser, C._partie = self.ancien, None, None
        self.dossier.cleanup()

    def jouer(self, fin, now=T, demande=False):
        self.assertTrue(C.lancer(now, demande, random.Random(1)))
        n = self.recu[-1][1]["n"]
        self.assertTrue(C.recevoir("pris", {"n": n})["ok"])
        return C.recevoir("fin", {"n": n, "fin": fin}, now + 60)


class Fichier(Base):
    def test_le_fichier_secret_tient_debout(self):
        s = C.secret()
        self.assertGreaterEqual(len(s["cachettes"]), C.OUBLI + 5)
        for c in s["cachettes"].values():
            self.assertIn(c["niveau"], (1, 2, 3))
            self.assertIn(c["ecran"], ("tableau", "chambre", "labo", "ville", "dressing"))
            self.assertIn(c["cote"], ("haut", "bas", "gauche", "droite", "plafond", "dedans", "hublot", "skip"))
            self.assertTrue("ancre" in c or "zone" in c or c["cote"] == "skip")
            self.assertTrue("taille" in c or "part" in c or c["cote"] == "skip")
            self.assertFalse({"n", "t", "chut", "sors"} & set(c), "champ réservé à la partie")

    def test_les_phrases(self):
        p = C.secret()["phrases"]
        for sorte in (*C.FINS, "chut", "demande", "ou", "ici", "sors"):
            self.assertTrue(p[sorte])
        self.assertFalse(any("—" in t or "–" in t for l in p.values() for t in l))


class Partie(Base):
    def test_la_page_ne_sait_pas_si_elle_est_dure(self):
        C.lancer(T)
        self.assertFalse({"id", "niveau", "poids"} & set(self.recu[0][1]))

    def test_balance_puis_balance_encore(self):
        p = C.secret()["phrases"]
        self.assertIn(self.jouer("balance")["phrase"], p["balance"])
        self.assertIn(self.jouer("balance", T + 10)["phrase"], p["balance_encore"])
        self.assertEqual(C.mefiance(C.lire()["parties"]), 1)

    def test_une_seule_partie_a_la_fois_et_un_vieux_numero_ne_compte_pas(self):
        self.assertTrue(C.lancer(T))
        self.assertFalse(C.lancer(T))
        self.assertFalse(C.recevoir("fin", {"n": -1, "fin": "gagne"})["ok"])

    def test_une_ou_deux_fois_par_semaine(self):
        self.jouer("couvre")
        attente = C.lire()["prochaine"] - T
        self.assertTrue(2.9 * C.JOUR < attente < 6.1 * C.JOUR)

    def test_une_partie_demandee_ne_repousse_pas_la_surprise(self):
        avant = C.lire(T)["prochaine"]
        self.jouer("rendu", demande=True)
        self.assertEqual(C.lire()["prochaine"], avant)

    def test_une_partie_coupee_ne_compte_pas(self):
        C.lire(T)
        self.assertNotIn("phrase", self.jouer("stop"))
        data = C.lire()
        self.assertEqual(data["parties"], [])
        self.assertAlmostEqual(data["prochaine"], T + 60 + C.JOUR)

    def test_jamais_les_dernieres_cachettes(self):
        ids = list(C.secret()["cachettes"])
        data = {"dernieres": ids[:C.OUBLI], "parties": [{"fin": "gagne"}]}
        for i in range(200):
            self.assertNotIn(C.choisir(data, random.Random(i))["id"], ids[:C.OUBLI])

    def test_balance_il_se_cache_mieux_et_facile_la_premiere_fois(self):
        def dures(parties):
            return sum(C.choisir({"dernieres": [], "parties": parties}, random.Random(i))["niveau"] == 3 for i in range(600))
        self.assertGreater(dures([{"fin": "balance"}] * 3), 1.5 * dures([{"fin": "couvre"}] * 3))
        self.assertEqual(dures([]), 0)

    def test_la_page_se_recharge(self):
        self.assertIsNone(C.etat()["partie"])
        C.lancer(T)
        self.assertFalse(C.en_cours())
        C.recevoir("pris", {"n": self.recu[0][1]["n"]})
        self.assertTrue(C.en_cours())
        self.assertEqual(C.etat()["partie"]["n"], self.recu[0][1]["n"])


class Moment(Base):
    def pret(self):
        C.ecrire({**C.lire(T), "prochaine": T - 1})

    def test_il_attend_que_hedi_s_eloigne(self):
        self.pret()
        for la in (photo(idle=10), photo(idle=3 * 3600), photo(idle=None), photo(valo=True), photo(partie=True), photo(garde="menace")):
            self.assertIsNone(C.tour(T, lambda now: la, lambda: True))
        self.assertIsNone(C.tour(T, lambda now: photo(), lambda: False))
        self.assertIsNone(C.tour(T - 11 * 3600, lambda now: photo(), lambda: True), "pas la nuit")
        self.assertEqual(C.tour(T, lambda now: photo(), lambda: True), "lancee")

    def test_pas_avant_l_heure(self):
        C.ecrire({**C.lire(T), "prochaine": T + 100})
        self.assertIsNone(C.tour(T, lambda now: photo(), lambda: True))

    def test_la_page_ne_repond_pas(self):
        self.pret()
        C.tour(T, lambda now: photo(), lambda: True)
        self.assertEqual(C.tour(T + C.REPONSE + 1), "annulee")
        self.assertAlmostEqual(C.lire()["prochaine"], T + C.REPONSE + 1 + C.REESSAI)


class Voix(Base):
    def test_t_es_ou_et_j_abandonne(self):
        p = C.secret()["phrases"]
        self.assertIn(C.ou_es_tu()[1], p["ici"])
        self.assertFalse(C.abandonner()[0])
        C.lancer(T)
        C.recevoir("pris", {"n": self.recu[0][1]["n"]})
        self.assertIn(C.ou_es_tu()[1], p["ou"])
        self.assertTrue(C.abandonner()[0])
        self.assertTrue(self.recu[-1][1]["sors"])

    def test_les_phrases_de_hedi(self):
        import phospho_reponses as r
        for texte, nom in (("On joue à cache-cache ?", "cache_cache"), ("T'es où ?", "cache_ou"), ("Tu te caches où ?", "cache_ou"),
                           ("J'abandonne", "cache_fin"), ("Cache-toi", "cache_toi")):
            self.assertEqual(r.match(texte)["nom"], nom, texte)


if __name__ == "__main__":
    unittest.main()
