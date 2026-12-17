"""Tests de skip_langue.py. Hedi lit peut-être ce fichier : aucun mot de leur langue ici, seulement des places dans la liste."""
import json
import random
import tempfile
import time
import unittest
from pathlib import Path

import skip_langue as L

T = time.mktime((2026, 12, 17, 15, 0, 0, 0, 0, -1))


def photo(t=T, **k):
    s = {"t": t, "idle": 5, "musique": False, "titre": None, "valo": False, "partie": False, "match": None, "resultat": None,
         "match_texte": None, "serie": 1, "ami": False, "bazar": 0, "garde": "calme", "garde_fin": None, "garde_objet": None, "garde_n": 0}
    s.update(k)
    return s


class Base(unittest.TestCase):
    def setUp(self):
        self.dossier = tempfile.TemporaryDirectory()
        self.ancien, L.FILE = L.FILE, Path(self.dossier.name) / "skip_langue.json"
        L._etat.update(n=0, avant=None, attente=None, dernier=0.0, bavarde=0.0, jouee={}, offert=None)
        self.recu = []
        L._diffuser, L._pages = (lambda t, m: self.recu.append((t, m))), None
        self.ordre = L.secret()["ordre"]

    def tearDown(self):
        L.FILE, L._diffuser, L._pages = self.ancien, None, None
        self.dossier.cleanup()

    def jouer(self, now=T):
        self.assertTrue(L.envoyer("bavardage", photo(now), None, random.Random(1), now))
        m = self.recu[-1][1]
        self.assertTrue(L.vu(m["n"], "chambre", now))
        return m


class Dictionnaire(Base):
    def test_le_fichier_secret_tient_debout(self):
        s = L.secret()
        mots = s["mots"].values()
        self.assertTrue(len({m["rythme"] for m in mots}) == len({m["trait"] for m in mots}) == len(s["ordre"]), "deux signes pareils")
        self.assertFalse({m["trait"] for m in mots} & set(s["reserve"]))
        for nom, echanges in s["scenes"].items():
            for e in echanges:
                for ligne in e:
                    self.assertTrue(ligne[:2] in ("s:", "p:") and all(m in s["mots"] for m in ligne[2:].split()), f"scène {nom}")

    def test_chaque_reponse_acceptee_est_juste(self):
        for mot, m in L.secret()["mots"].items():
            self.assertTrue(all(L.juger(mot, d) == "juste" for d in m["dit"]), "une réponse du fichier est refusée")
            self.assertFalse(any(L.juger(mot, d) == "juste" for d in ("banane", "", "x")), "n'importe quoi est accepté")

    def test_un_signe_ne_prend_pas_la_reponse_d_un_autre(self):
        s = L.secret()["mots"]
        for mot in s:
            for autre, m in s.items():
                commun = set(s[mot]["dit"])
                if autre != mot and m["sens"].lower() not in commun:
                    self.assertTrue(L.juger(mot, m["sens"]) != "juste", "deux signes se confondent")

    def test_accents_petits_mots_et_fautes(self):
        mot = self.ordre[2]
        d = L.secret()["mots"][mot]["dit"][0]
        self.assertTrue(L.juger(mot, "  Le " + d.upper() + " ! ") == "juste")
        self.assertTrue(L.juger(mot, d[:-2] + d[-1]) == "juste")
        self.assertTrue(L.juger(mot, "banane " + d + " chaise") == "proche", "une liste de mots ne passe pas")


class Scenes(Base):
    def test_rien_ne_change_rien_a_dire(self):
        self.assertIsNone(L.scene(None, photo()))
        self.assertIsNone(L.scene(photo(), photo(T + 4)))

    def test_ce_qui_change(self):
        for avant, la, nom in (
                ({}, {"match": "a", "resultat": "win"}, "victoire"), ({}, {"match": "a", "resultat": "loss", "serie": 3}, "defaite_serie"),
                ({"garde": "menace"}, {}, "danger_fini"), ({"garde": "analyse", "garde_objet": "zip"}, {"garde_fin": "propre"}, "fichier_sain"),
                ({}, {"ami": True}, "ami_arrive"), ({"ami": True}, {}, "ami_part"), ({"idle": 3000}, {"idle": 1}, "retour"),
                ({}, {"bazar": 2}, "bazar"), ({"bazar": 2}, {}, "range"), ({}, {"valo": True}, "valo_ouvert"), ({"valo": True}, {}, "valo_ferme"),
                ({}, {"musique": True}, "musique_debut"), ({"musique": True}, {}, "musique_fin"),
                ({"musique": True, "titre": "x", "position": 180}, {"musique": True, "titre": "x", "position": 1}, "meme_morceau")):
            self.assertEqual(L.scene(photo(**avant), photo(T + 4, **la))[0], nom)

    def test_une_source_en_panne_n_invente_rien(self):
        for cle in ("ami", "bazar", "valo", "musique", "idle"):
            self.assertIsNone(L.scene(photo(**{cle: None}), photo(T + 4, musique=None if cle == "musique" else False)), cle)

    def test_un_match_une_seule_fois(self):
        self.assertIsNone(L.scene(photo(), photo(match="a", resultat="win"), ["a"]))

    def test_composer_seulement_avec_les_mots_inventes(self):
        data = L.lire(T)
        for nom in L.secret()["scenes"]:
            for _ in range(20):
                e = L.composer(nom, data)
                self.assertTrue(e is None or all(m in data["mots"] for _, l in e for m in l))


class Boucle(Base):
    def tour(self, now, calme=True, **k):
        return L.tour(now, lambda t: photo(t, **k), lambda: calme, random.Random(2))

    def test_jamais_en_partie_et_la_scene_attend_le_calme(self):
        self.tour(T)
        self.assertIsNone(self.tour(T + 4, match="a", resultat="loss", partie=True))
        self.assertIsNone(self.tour(T + 8, calme=False, match="a", resultat="loss"))
        self.assertEqual(self.tour(T + 12, match="a", resultat="loss"), "defaite")
        self.assertIsNone(self.tour(T + 16, match="a", resultat="loss"))
        self.assertEqual(len(self.recu), 1)

    def test_une_scene_trop_vieille_est_oubliee(self):
        self.tour(T)
        self.tour(T + 4, calme=False, match="a", resultat="loss")
        self.assertIsNone(self.tour(T + 4 + L.ATTEND + 1, match="a", resultat="loss"))

    def test_le_match_deja_la_au_demarrage_n_est_pas_une_nouvelle(self):
        self.tour(T, match="a", resultat="loss")
        self.assertIsNone(self.tour(T + 4, match="a", resultat="loss"))

    def test_bavardage_et_chambre_qui_s_ouvre(self):
        self.tour(T)
        self.assertIsNone(self.tour(T + 60))
        L.recevoir("chambre", {}, T + 60)
        self.assertIsNotNone(self.tour(T + 60 + L.ENTREE[1] + 1))
        self.assertIsNone(self.tour(T + 200))
        self.assertIsNotNone(self.tour(T + 60 + L.ENTREE[1] + 2 + L.BAVARDE[1]))

    def test_personne_devant_le_pc(self):
        self.tour(T)
        self.assertIsNone(self.tour(T + L.BAVARDE[1] + 1, idle=900))


class Carnet(Base):
    def test_rien_au_carnet_tant_que_la_page_n_a_pas_joue(self):
        L.envoyer("bavardage", photo(), now=T)
        self.assertEqual(L.vue()["signes"], [])
        self.assertFalse(L.vu(999))
        self.assertTrue(L.vu(self.recu[0][1]["n"], now=T))
        self.assertTrue(L.vue()["signes"])

    def test_chambre_fermee_les_signes_de_skip_ne_comptent_pas(self):
        for k in range(30):
            L.envoyer("bavardage", photo(), None, random.Random(k), T)
            m = self.recu[-1][1]
            L.vu(m["n"], "dashboard", T)
        self.assertEqual({l["qui"] for s in L.vue()["signes"] for sc in s["scenes"] for l in sc["lignes"]}, {"phospho"})

    def test_le_sens_ne_sort_jamais_avant_d_etre_perce(self):
        m = self.jouer()
        self.assertTrue(all(s["sens"] is None for l in m["lignes"] for s in l["signes"]))
        v = L.vue()
        self.assertEqual(v["sens"], {})
        self.assertTrue(all(s["sens"] is None for s in v["signes"]))
        self.assertNotIn('"id"', json.dumps([m, v]))

    def test_un_essai_puis_il_faut_revoir_le_signe(self):
        self.jouer()
        s = L.vue()["signes"][0]["s"]
        self.assertEqual(L.essayer(s, "banane")["verdict"], "faux")
        self.assertEqual(L.essayer(s, "banane")["verdict"], "attendre")
        mot = next(k for k, v in L.lire()["mots"].items() if v["s"] == s)
        data = L.lire()
        data["mots"][mot]["vu"] += 1
        L.ecrire(data)
        r = L.essayer(s, L.secret()["mots"][mot]["dit"][0], T)
        self.assertTrue(r["ok"] and r["phrase"])
        self.assertTrue(next(x for x in L.vue()["signes"] if x["s"] == s)["sens"])

    def test_messages_tordus(self):
        for corps in (None, [], {}, {"s": "x", "mot": 3}, {"s": 1, "mot": ""}, {"n": None}):
            for a in ("vu", "deviner", "rien"):
                self.assertFalse(L.recevoir(a, corps)["ok"])

    def test_la_langue_grandit_sans_deborder(self):
        data = L.lire(T)
        self.assertEqual(len(data["mots"]), L.DEBUT)
        self.assertFalse(L.grandir(data, T + 60))
        n = T
        for _ in range(20):
            n += L.PAS_MOT + 1
            L.grandir(data, n)
        self.assertEqual(len(data["mots"]), L.ENCOURS)

    def test_ils_changent_deux_signes_quand_il_en_sait_trop(self):
        data = L.lire(T)
        for mot in self.ordre:
            if mot not in data["mots"]:
                L._inventer(data, mot, T)
        for v in list(data["mots"].values())[:L.CHANGE_DES]:
            v["trouve"], v["vu"] = T, 3
        self.assertTrue(L.changer(data, T, random.Random(1)))
        self.assertFalse(L.changer(data, T + 60))
        self.assertEqual(len(data["anciens"]), 2)
        self.assertEqual(sum(bool(v["trouve"]) for v in data["mots"].values()), L.CHANGE_DES - 2)
        L.ecrire(data)
        self.assertEqual(len(L.vue()["anciens"]), 2)

    def test_un_carnet_abime_est_mis_de_cote(self):
        L.FILE.write_text("{ coupé", encoding="utf-8")
        self.assertEqual(len(L.lire(T)["mots"]), L.DEBUT)
        self.assertEqual(len(list(Path(self.dossier.name).glob("*abime*"))), 1)


if __name__ == "__main__":
    unittest.main()
