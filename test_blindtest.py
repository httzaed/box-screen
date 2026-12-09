"""Blind test (blindtest.py). Lancer : python3 -m unittest test_blindtest"""
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import blindtest as bt


def prets(n=12):
    """n extraits prêts, deux morceaux par artiste."""
    return {f"art{k // 2}|titre{k}": {"n": f"{100000 + k}", "artist": f"Artiste {k // 2}", "title": f"Titre numéro {k}",
                                      "vid": "aaaaaaaaaaa"} for k in range(n)}


class Reconnaitre(unittest.TestCase):
    def test_nom_exact_ou_dans_une_phrase(self):
        self.assertTrue(bt.correspond("c'est Rosalía", "ROSALÍA"))
        self.assertTrue(bt.correspond("Malamente", "Malamente"))
        self.assertTrue(bt.correspond("euh je crois que c'est little simz non", "Little Simz"))

    def test_espaces_et_fautes_de_la_voix(self):
        self.assertTrue(bt.correspond("pink pantheress", "PinkPantheress"))
        self.assertTrue(bt.correspond("c'est tame impala", "Tame Impala"))
        self.assertTrue(bt.correspond("lil nas", "Lil Nas X"))                     # le X oublié passe
        self.assertTrue(bt.correspond("c'est slayter", "Slayyyter"))

    def test_lettres_repetees(self):
        """9 décembre : « Amen de Doja Cat » pour « AAAHH MEN! » n'avait donné que l'artiste."""
        self.assertTrue(bt.correspond("Amen de Doja Cat.", "AAAHH MEN!"))
        self.assertTrue(bt.correspond("fashion designer", "FASHION DESIGNA"))

    def test_mauvaise_reponse_refusee(self):
        self.assertFalse(bt.correspond("Beyoncé", "Rosalía"))
        self.assertFalse(bt.correspond("", "Rosalía"))
        self.assertFalse(bt.correspond("je sais pas", "Angèle"))

    def test_nom_court_dit_tel_quel(self):
        self.assertTrue(bt.correspond("GO", "GO!"))
        self.assertTrue(bt.correspond("c'est go de theodora", "GO!"))
        self.assertFalse(bt.correspond("gogo", "GO!"))
        self.assertFalse(bt.correspond("ago", "GO!"))

    def test_titre_nettoye(self):
        self.assertEqual(bt.nettoyer_titre("Wo, man (feat. Ayra Starr)"), "Wo, man")
        self.assertEqual(bt.nettoyer_titre("Jolie Go [Clip Officiel]"), "Jolie Go")
        self.assertEqual(bt.nettoyer_titre("Flood - Remix"), "Flood")
        self.assertEqual(bt.nettoyer_titre("SCOOP ft. Doja Cat"), "SCOOP")


class Choix(unittest.TestCase):
    def test_dix_morceaux_sans_doublon(self):
        cles = bt.choisir(prets(30), {}, set(), now=1000, rng=random.Random(1))
        self.assertEqual(len(cles), 10)
        self.assertEqual(len(set(cles)), 10)

    def test_rates_qui_reviennent(self):
        p = prets(30)
        rates = {"art0|titre0": {"depuis": 990}, "art1|titre2": {"depuis": 980}, "art14|titre28": {"depuis": 970}}
        cles = bt.choisir(p, rates, set(), now=1000, rng=random.Random(3))
        self.assertTrue(set(rates) <= set(cles))

    def test_pas_plus_de_3_rates_ni_3_oublies(self):
        p = prets(30)
        rates = {k: {"depuis": 1000} for k in list(p)[:6]}
        oublies = set(list(p)[10:20])
        r = Mock(random=lambda: 0.0, shuffle=lambda x: None)
        cles = bt.choisir(p, rates, oublies, now=1000, rng=r)
        self.assertEqual(len([c for c in cles if c in rates]), 3)
        self.assertGreaterEqual(len([c for c in cles if c in oublies]), 3)
        self.assertEqual(len(cles), 10)

    def test_vieux_rate_revient_moins_souvent(self):
        p = prets(30)
        cle = "art9|titre19"                                         # le dernier par ordre alphabétique
        r = Mock(random=lambda: 0.7, shuffle=lambda x: None)          # 0,7 : sous 0,9 (récent), pas sous 0,5 (vieux)
        self.assertEqual(bt.choisir(p, {cle: {"depuis": 100 * 86400}}, set(), now=100 * 86400 + 10, rng=r, total=1), [cle])
        self.assertNotEqual(bt.choisir(p, {cle: {"depuis": 0}}, set(), now=100 * 86400, rng=r, total=1), [cle])

    def test_pas_deux_fois_le_meme_artiste_a_la_suite(self):
        p = prets(10)
        cles = bt.choisir(p, {}, set(), now=0, rng=Mock(random=lambda: 1.0, shuffle=lambda x: x.sort()))
        artistes = [p[c]["artist"] for c in cles]
        self.assertFalse(any(a == b for a, b in zip(artistes, artistes[1:])))


class Partie(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(bt, "FILE", tmp / "blindtest.json"))
        self.enterContext(patch.object(bt, "_partie", None))
        self.enterContext(patch.object(bt, "_en_partie_valorant", return_value=False))
        self.enterContext(patch.object(bt, "_ecouter"))
        self.enterContext(patch.object(bt, "_oublies", return_value=set()))
        self.p = {"rosalia|malamente": {"n": "111111", "artist": "Rosalía", "title": "Malamente (Cap.1: Augurio)",
                                        "vid": "tJkPh2vluFQ"}}
        for k in range(6):
            self.p[f"a{k}|t{k}"] = {"n": f"20000{k}", "artist": f"Groupe {k}", "title": f"Chanson {k}", "vid": None}
        self.enterContext(patch.object(bt, "_prets", lambda: self.p))
        self.rng = random.Random(0)

    def partie(self):
        d = bt.nouvelle(now=1000, rng=self.rng)
        self.assertTrue(d["ok"])
        i = next(k for k, m in enumerate(bt._partie["manches"]) if m["cle"] == "rosalia|malamente")
        return d, i

    def test_numeros_seulement_jamais_les_titres(self):
        d, _ = self.partie()
        self.assertEqual(len(d["manches"]), 7)
        self.assertIn("111111", d["manches"])
        self.assertNotIn("Malamente", str({k: v for k, v in d.items() if k != "annonce"}))

    def test_pas_assez_d_extraits(self):
        self.p = dict(list(self.p.items())[:3])
        d = bt.nouvelle()
        self.assertFalse(d["ok"])
        self.assertIn("3", d["message"])

    def test_pas_en_partie_de_valorant(self):
        bt._en_partie_valorant.return_value = True
        self.assertFalse(bt.nouvelle()["ok"])

    def test_points_artiste_titre_et_bonus(self):
        d, i = self.partie()
        bt.manche(d["id"], i, now=50.0)
        r = bt.reponse(d["id"], i, "c'est Rosalía", now=53.0)           # en moins de 5 s : bonus
        self.assertEqual((r["artiste"], r["titre"], r["bonus"], r["points"], r["score"]), (True, False, True, 2, 2))
        self.assertFalse(r["termine"])
        r = bt.reponse(d["id"], i, "malamente", now=60.0)
        self.assertEqual((r["titre"], r["points"], r["score"], r["termine"]), (True, 4, 4, True))
        self.assertEqual(r["revele"]["title"], "Malamente (Cap.1: Augurio)")
        self.assertFalse(bt.reponse(d["id"], i, "malamente")["ok"])      # manche finie

    def test_tout_d_un_coup_et_lent(self):
        d, i = self.partie()
        bt.manche(d["id"], i, now=0.0)
        r = bt.reponse(d["id"], i, "Malamente de Rosalía", now=12.0)
        self.assertEqual((r["points"], r["bonus"], r["termine"]), (3, False, True))

    def test_mauvaise_reponse_ne_rapporte_rien(self):
        d, i = self.partie()
        bt.manche(d["id"], i, now=0.0)
        r = bt.reponse(d["id"], i, "Beyoncé", now=1.0)
        self.assertEqual((r["bon"], r["points"], r["score"]), (False, 0, 0))
        self.assertIsNone(r["reaction"])

    def test_reponse_dite_pendant_la_manche(self):
        d, i = self.partie()
        self.assertFalse(bt.ecoute())
        self.assertIsNone(bt.entendu("Rosalía"))                        # aucune manche ouverte
        bt.manche(d["id"], i, now=0.0)
        self.assertTrue(bt.ecoute())
        self.assertIsNone(bt.entendu("Beyoncé", now=1.0))               # faux : il se tait
        self.assertTrue(bt.entendu("Rosalía", now=2.0))
        e = bt.etat(d["id"], 0)["evenements"]
        self.assertEqual([x["source"] for x in e], ["voix", "voix"])
        self.assertEqual(bt.etat(d["id"], e[-1]["seq"])["evenements"], [])
        bt.entendu("malamente", now=3.0)
        self.assertFalse(bt.ecoute())                                   # tout trouvé : la manche est finie

    def test_fin_de_manche_devoile_le_morceau(self):
        d, i = self.partie()
        bt.manche(d["id"], i, now=0.0)
        f = bt.fin(d["id"], i, rng=self.rng)
        self.assertEqual(f["revele"], {"artist": "Rosalía", "title": "Malamente (Cap.1: Augurio)", "vid": "tJkPh2vluFQ"})
        self.assertIn("Rosalía", f["reaction"])
        self.assertFalse(bt.ecoute())

    def test_rates_notes_puis_effaces(self):
        d, i = self.partie()
        bt.manche(d["id"], i, now=0.0)
        bt.reponse(d["id"], i, "rosalia", now=1.0)                       # l'artiste seulement
        bt.fin(d["id"], i)
        t = bt.terminer(d["id"], now=5000.0, rng=self.rng)
        self.assertEqual(t["rates"], [{"artist": "Rosalía", "title": "Malamente (Cap.1: Augurio)"}])
        data = bt.lire()
        self.assertEqual(data["rates"]["rosalia|malamente"]["fois"], 1)
        self.assertEqual(len(data["rates"]), 1, "seules les manches jouées comptent")
        d, i = self.partie()
        bt.manche(d["id"], i, now=0.0)
        bt.reponse(d["id"], i, "malamente", now=1.0)
        bt.terminer(d["id"], now=6000.0)
        self.assertEqual(bt.lire()["rates"], {})

    def test_record_et_carnet(self):
        for score_voulu in ("malamente", "rosalia", "malamente rosalia"):
            d, i = self.partie()
            bt.manche(d["id"], i, now=0.0)
            bt.reponse(d["id"], i, score_voulu, now=10.0)
            t = bt.terminer(d["id"], now=1000.0, rng=self.rng)
        self.assertEqual((t["score"], t["record"], t["nouveau_record"], t["ancien_record"]), (3, 3, True, 2))
        c = bt.carnet()
        self.assertEqual([p["score"] for p in c["parties"]], [3, 1, 2])
        self.assertEqual(c["record"], 3)

    def test_abandon_n_ecrit_rien(self):
        d, i = self.partie()
        self.assertTrue(bt.abandon(d["id"])["ok"])
        self.assertFalse(bt.manche(d["id"], i)["ok"])
        self.assertEqual(bt.lire()["parties"], [])

    def test_ancienne_partie_ignoree(self):
        d, i = self.partie()
        self.assertFalse(bt.manche("autre", i)["ok"])
        self.assertFalse(bt.manche(d["id"], 99)["ok"])
        self.assertFalse(bt.etat("autre")["ok"])


class Phrases(unittest.TestCase):
    def test_toutes_les_phrases_se_remplissent(self):
        valeurs = {"n": 10, "prets": 3, "score": 12, "record": 9, "artiste": "Angèle", "titre": "Bruxelles je t'aime"}
        data = bt.phrases()
        for cas in ("annonce", "artiste", "titre", "tout", "rapide", "rate", "titre_rate", "fin_bas", "fin_moyen",
                    "fin_haut", "record", "pas_assez", "en_partie"):
            with self.subTest(cas=cas):
                self.assertTrue(data.get(cas))
                for texte in data[cas]:
                    texte.format(**valeurs)
                    self.assertNotIn("—", texte)


if __name__ == "__main__":
    unittest.main()
