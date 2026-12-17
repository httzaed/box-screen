import json
import random
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_radio as radio

JOUR = 86400
NOW = 1797250000.0


def ecoute(artiste, titre, t, vid="abcdefghijk", duree=200):
    a, ti = artiste.lower(), titre.lower()
    return {"a": artiste, "ti": titre, "ak": a, "tk": f"{a}|{ti}", "t": t, "vid": vid, "duration": duree}


def rows():
    out = []
    for i in range(12):
        out.append(ecoute("Theodora", "Zou Bisou", NOW - 2 * JOUR - i * 3600, "theodora001"))
    for i in range(6):
        out.append(ecoute("Peggy Gou", "Wo, man", NOW - 4 * JOUR - i * 3600, "peggygou001"))
    for i in range(8):
        out.append(ecoute("Stromae", "Alors on danse", NOW - 90 * JOUR - i * 3600, "stromae0001"))
    out.append(ecoute("Doja Cat", "Paint The Town Red", NOW - 1800, "dojacat0001"))          # il y a 30 min
    out.append(ecoute("Sans Video", "Rien", NOW - 3 * JOUR, ""))
    out.append(ecoute("Trop Long", "Mix de 2 h", NOW - 3 * JOUR, "troplong001", duree=7200))
    return out


class Base(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(radio, DATA=tmp / "radio.json", LOG=tmp / "radio_log.jsonl"))
        radio._conf.update(mtime=None, data=None)
        radio._etat.update(allumee=False, derniere=False, coupee_par_match=False, courant=None, prochain=None,
                           lance=None, joues=[], artistes=[], n=0, dits=0, dernier_flash=-99, ordre=[],
                           remonte_a=None, vu=float("-inf"), suivant_parti=None, ecriture=None)
        self.cat = radio.catalogue(rows(), NOW)


class Programmation(Base):
    def test_catalogue(self):
        d = self.cat["theodora|zou bisou"]
        self.assertEqual((d["artiste"], d["titre"], d["ecoutes"], d["ecoutes_mois"], d["vid"]),
                         ("Theodora", "Zou Bisou", 12, 12, "theodora001"))

    def test_jamais_sans_video_trop_long_ni_ecoute_recemment(self):
        vus = {radio.choisir(self.cat, now=NOW, rng=random.Random(i))["cle"] for i in range(200)}
        self.assertNotIn("sans video|rien", vus)
        self.assertNotIn("trop long|mix de 2 h", vus)
        self.assertNotIn("doja cat|paint the town red", vus)                 # écouté il y a 30 min
        self.assertIn("stromae|alors on danse", vus)                          # un oublié passe aussi

    def test_pas_deux_fois_le_meme_artiste_ni_le_meme_morceau(self):
        for i in range(50):
            t = radio.choisir(self.cat, joues=["peggy gou|wo, man"], artistes=["theodora"], now=NOW,
                              rng=random.Random(i))
            self.assertEqual(t["cle"], "stromae|alors on danse")

    def test_oubli_et_artiste_du_mois(self):
        pours = {radio.choisir(self.cat, now=NOW, artiste_du_mois="peggy gou", rng=random.Random(i))["pour"]
                 for i in range(200)}
        self.assertEqual(pours, {"top", "oubli", "mois"})

    def test_plus_rien(self):
        self.assertIsNone(radio.choisir(self.cat, joues=list(self.cat), now=NOW))


class Textes(Base):
    def track(self):
        return radio.choisir(self.cat, artistes=["peggy gou", "stromae"], now=NOW, rng=random.Random(1))

    def test_le_local_ecrit(self):
        raw = json.dumps({"texte": "Sur Phospho FM, Theodora avec Zou Bisou : 12 écoutes, Hedi !", "humeur": "excite"})
        with patch("phospho_llm.ecrire_local", return_value=raw) as ecrit, patch("phospho_llm._claude") as claude:
            t = radio.ecrire(self.track(), "annonce", now=NOW)
        self.assertEqual((t["par"], t["humeur"]), ("local", "excite"))
        self.assertIn("Zou Bisou", t["texte"])
        self.assertIn("Theodora", ecrit.call_args.args[1])                    # les faits partent au local
        claude.assert_not_called()

    def test_nom_invente_phrase_toute_faite(self):
        raw = json.dumps({"texte": "Theodora, la reine de Marseille, avec Zou Bisou !"})
        with patch("phospho_llm.ecrire_local", return_value=raw):
            t = radio.ecrire(self.track(), "annonce", now=NOW)
        self.assertEqual(t["par"], "phrase toute faite")
        self.assertIn("nom inventé", t["refus"])
        self.assertIn("Zou Bisou", t["texte"])

    def test_sans_local_phrase_toute_faite(self):
        with patch("phospho_llm.ecrire_local", return_value=None):
            t = radio.ecrire(self.track(), "ouverture", now=NOW)
        self.assertEqual(t["par"], "phrase toute faite")
        self.assertIn("Phospho FM", t["texte"])

    def test_phrase_sans_champ_manquant(self):
        self.assertEqual(radio.phrase("oubli", {"artiste": "A", "titre": "T"}), "")
        self.assertIn("12 jours", radio.phrase("oubli", {"artiste": "A", "titre": "T", "jours": 12},
                                               rng=random.Random(0)))

    def test_longueur_selon_l_intro(self):
        with patch("analyse_son.lire", return_value={"parties": [{"nom": "intro", "debut": 0, "fin": 14},
                                                                 {"nom": "couplet", "debut": 14}]}):
            self.assertEqual(radio.intro("x"), 14)
        with patch("analyse_son.lire", return_value={"parties": [{"nom": "couplet", "debut": 0}]}):
            self.assertEqual(radio.intro("x"), radio.INTRO_DEFAUT)
        self.assertEqual(radio.mots_pour(2), 10)                              # jamais moins de mots_min
        self.assertEqual(radio.mots_pour(60), 32)                             # jamais plus de mots_max

    def test_sortes(self):
        self.assertEqual(radio.sorte_pour({"pour": "top"}, 0, -99), "ouverture")
        self.assertEqual(radio.sorte_pour({"pour": "oubli"}, 3, -99), "oubli")
        for i in range(50):                                                    # flash : au plus 1 sur 4
            self.assertNotEqual(radio.sorte_pour({"pour": "top"}, 5, 3, random.Random(i)), "flash")


class Antenne(Base):
    def setUp(self):
        super().setUp()
        self.play = self.enterContext(patch("phospho_dj.play"))
        self.dire = self.enterContext(patch.object(radio, "_dire", return_value=True))
        self.enterContext(patch.object(radio, "_rows", return_value=rows()))
        self.enterContext(patch.object(radio, "_artiste_du_mois", return_value=None))
        self.enterContext(patch.object(radio, "_competitive", return_value=False))
        self.enterContext(patch("phospho_llm.ecrire_local", return_value=None))
        self.enterContext(patch.object(radio.time, "time", return_value=NOW))

    def attendre(self):
        th = radio._etat["ecriture"]
        if th:
            th.join(5)

    def test_premier_morceau_puis_le_suivant_puis_il_parle(self):
        self.assertFalse(radio.allumer(now=100.0)["attend"])
        self.attendre()
        radio.tick(now=103.0)                                                  # rien ne joue : il lance
        first = self.play.call_args.args[0]
        radio.position({"videoId": first, "position": 0.5, "duration": 200}, now=106.0)
        self.dire.assert_called_once()                                         # l'ouverture sur l'intro
        self.assertEqual(radio.ordre_youtube("position", now=106.1), {"baisse": 0.3})
        self.assertEqual(radio.ordre_youtube("position", now=107.0), {})
        self.assertEqual(radio.ordre_youtube("position", now=130.0), {"remonte": True})
        self.attendre()
        self.assertIsNotNone(radio._etat["prochain"])                          # le suivant est déjà prêt
        radio.position({"videoId": first, "position": 199.0, "duration": 200}, now=300.0)
        self.assertEqual(self.play.call_count, 2)
        second = self.play.call_args.args[0]
        self.assertNotEqual(first, second)
        radio.position({"videoId": second, "position": 0.4, "duration": 200}, now=303.0)
        self.assertEqual(self.dire.call_count, 1)                              # un morceau sur 2 : il se tait

    def test_un_clic_le_fait_taire_le_son_remonte(self):
        radio._etat["remonte_a"] = 500.0
        self.assertEqual(radio.ordre_youtube("position", now=100.0), {})
        radio.voix_coupee()
        self.assertEqual(radio.ordre_youtube("position", now=100.0), {"remonte": True})
        radio.voix_coupee()                                                # rien à remonter : rien
        self.assertEqual(radio.ordre_youtube("position", now=101.0), {})

    def test_un_morceau_qui_joue_passe_avant(self):
        radio.position({"videoId": "autrevideo1", "position": 50, "duration": 200}, now=99.0)
        self.assertTrue(radio.allumer(now=100.0)["attend"])
        self.attendre()
        radio.tick(now=100.5)
        self.play.assert_not_called()
        radio.position({"videoId": "autrevideo1", "position": 198.6, "duration": 200}, now=250.0)
        self.play.assert_called_once()

    def test_pause_au_milieu_il_attend(self):
        radio.allumer(now=100.0)
        self.attendre()
        radio.tick(now=103.0)
        first = self.play.call_args.args[0]
        radio.position({"videoId": first, "position": 40, "duration": 200}, now=110.0)
        self.attendre()
        radio.tick(now=200.0)                                                  # plus de position : pause
        self.assertEqual(self.play.call_count, 1)

    def test_couper_finit_le_morceau_puis_pause(self):
        radio.allumer(now=100.0)
        self.attendre()
        radio.tick(now=103.0)
        first = self.play.call_args.args[0]
        radio.position({"videoId": first, "position": 1, "duration": 200}, now=104.0)
        radio.ordre_youtube("position", now=104.1)
        self.assertTrue(radio.couper()["ok"])
        self.assertFalse(radio.allumee())
        radio.position({"videoId": first, "position": 199.5, "duration": 200}, now=300.0)
        self.assertEqual(self.play.call_count, 1)                              # rien de plus
        self.assertTrue(radio.ordre_youtube("position", now=300.1).get("pause"))
        self.assertFalse(radio._etat["allumee"])
        self.assertFalse(radio.couper()["ok"])

    def test_competitive_coupe_puis_reprend(self):
        radio.allumer(now=100.0)
        self.attendre()
        with patch.object(radio, "_competitive", return_value=True):
            radio.tick(now=101.0)
        self.assertTrue(radio._etat["derniere"] and radio._etat["coupee_par_match"])
        radio._etat.update(allumee=False, derniere=False)                     # le morceau a fini
        radio.tick(now=500.0)
        self.assertTrue(radio.allumee())

    def test_suivant_pendant_la_radio(self):
        radio.allumer(now=100.0)
        self.attendre()
        self.assertTrue(radio.suivant(now=101.0))
        self.play.assert_called_once()

    def test_statut(self):
        radio.allumer(now=100.0)
        self.attendre()
        s = radio.statut()
        self.assertTrue(s["allumee"])
        self.assertEqual(s["nom"], "Phospho FM")
        self.assertIn(s["prochain"]["pour"], ("top", "oubli", "mois"))


class Commandes(unittest.TestCase):
    def test_phrases_reconnues(self):
        import phospho_reponses as r
        cfg, problemes = r.load(r.FILE)
        self.assertEqual(problemes, [])
        for texte, nom in (("Phospho, lance la radio", "radio_lancer"), ("mets la radio", "radio_lancer"),
                           ("Phospho coupe la radio", "radio_couper"), ("arrête la radio", "radio_couper"),
                           ("coupe la musique", "pause"), ("mets du Theodora", "dj")):
            self.assertEqual((r.match(texte, cfg) or {}).get("nom"), nom, texte)

    def test_suivant_pendant_la_radio(self):
        import phospho_reponses as r
        with patch("phospho_radio.allumee", return_value=True), patch("phospho_radio.suivant", return_value=True), \
                patch.object(r, "press") as press:
            r.ACTIONS["media_suivant"][0](None)
        press.assert_not_called()
        with patch("phospho_radio.allumee", return_value=False), patch.object(r, "press") as press:
            r.ACTIONS["media_suivant"][0](None)
        press.assert_called_once_with("suivant", 1)


if __name__ == "__main__":
    unittest.main()
