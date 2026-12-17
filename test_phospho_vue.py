import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import phospho_vue as vue


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.envois = []
        self.dit = []
        patches = [
            patch.object(vue, "CONFIG", root / "phospho_vue.json"),
            patch.object(vue, "LOG", root / "phospho_vue_log.jsonl"),
            patch.object(vue, "broadcast", lambda t, d: self.envois.append((t, d))),
            patch.object(vue, "_dire", self.dit.append),
            patch.object(vue, "_en_partie", lambda: self.partie),
            patch.object(vue, "_valorant_ouvert", lambda now=None: self.valo_ouvert),
            patch.object(vue, "EN_FOND", False),
            patch.object(vue, "_ecrire", lambda d, avant: self.claude),
            # Les potes (phospho_potes) : remplacés ici, testés dans test_phospho_potes
            patch("phospho_potes.vus"),
            patch("phospho_potes.consigne", return_value={}),
            patch("phospho_potes.prenoms", side_effect=lambda ids: [{"1": "Sam", "2": "Léa"}[n] for n in ids
                                                                    if n in ("1", "2")]),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        vue._cfg_cache[:] = [None, None]
        vue._remise_a_zero()
        self.partie = False
        self.valo_ouvert = False
        self.claude = None                                  # Claude pas prêt : la phrase des yeux locaux
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def types(self):
        return [t for t, _ in self.envois]

    def la(self, t, **k):
        return vue.etat({"present": True, "x": 0.1, "y": 0, "sourire": 0.2, "baille": 0, "yeux": 1, **k}, now=t)


class Accord(Base):
    def test_rien_sans_la_touche(self):
        self.assertFalse(vue.consigne(0)["regard"])
        self.assertFalse(self.la(10))                       # le worker envoie : ignoré
        self.assertEqual([], self.envois)

    def test_o_allume_puis_eteint(self):
        self.assertEqual("allume", vue.touche(0)["quoi"])
        self.assertTrue(vue.consigne(1)["regard"])
        self.assertEqual("eteint", vue.touche(2)["quoi"])
        self.assertFalse(vue.consigne(3)["regard"])

    def test_pause_en_partie_puis_reprise(self):
        vue.touche(0)
        self.partie = True
        self.assertFalse(vue.consigne(1)["regard"])
        self.partie = False
        self.assertTrue(vue.consigne(2)["regard"])

    def test_le_pouls_continue_en_partie_et_seulement_lui(self):
        self.assertFalse(vue.consigne(0)["pouls"])                # rien sans la touche O
        vue.touche(0)
        self.assertTrue(vue.consigne(1)["pouls"])
        self.partie = True
        c = vue.consigne(2)
        self.assertEqual((c["regard"], c["pouls"], c["photo"], c["tele"]), (False, True, False, False))
        (self.root / "phospho_vue.json").write_text('{"pouls": false}', encoding="utf-8")
        vue._cfg_cache[:] = [None, None]
        self.assertFalse(vue.consigne(3)["pouls"])                # coupé dans les réglages

    def test_s_eteint_quand_il_part_longtemps(self):
        vue.touche(0)
        self.la(1)
        vue.etat({"present": False}, now=2)
        vue.etat({"present": False}, now=2 + vue.ABSENT_FIN + 1)
        self.assertIn(("vue_info", {"regard": False, "quoi": "parti"}), self.envois)
        self.assertFalse(vue.consigne(3000)["regard"])

    def test_decor_transmis_au_worker(self):
        self.root.joinpath("phospho_vue.json").write_text(json.dumps({"decor": "lampes rouges"}), encoding="utf-8")
        self.assertEqual("lampes rouges", vue.consigne(0)["decor"])

    def test_valeurs_bornees(self):
        vue.touche(0)
        self.assertTrue(self.la(1, x=5, sourire="nan"))
        mesure = [d for t, d in self.envois if t == "vue"][-1]
        self.assertEqual(1, mesure["x"])
        self.assertIsNone(mesure["sourire"])
        self.assertFalse(vue.etat({"present": True, "x": None, "y": 0}, now=2))


class Photo(Base):
    def demander(self):
        vue.touche(0)
        self.la(1)
        self.la(1 + vue.PRESENT_AVANT + 1)
        return 1 + vue.PRESENT_AVANT + 1

    def test_demande_apres_une_minute_puis_oui(self):
        t = self.demander()
        self.assertIn("vue_demande", self.types())
        self.assertEqual(1, len(self.dit))
        self.assertFalse(vue.consigne(t)["photo"])
        self.assertEqual("photo_oui", vue.touche(t + 5)["quoi"])
        self.assertTrue(vue.consigne(t + 6)["photo"])
        self.assertFalse(vue.consigne(t + 7)["photo"])     # une seule photo par oui
        self.assertTrue(vue.consigne(t + 7)["regard"])     # le oui n'éteint pas le regard

    def test_pas_de_reponse_pas_de_photo(self):
        t = self.demander()
        self.la(t + vue.DEMANDE_S + 1)
        self.assertIn(("vue_info", {"regard": True, "quoi": "photo_non"}), self.envois)
        self.assertEqual("eteint", vue.touche(t + vue.DEMANDE_S + 2)["quoi"])   # O trop tard : il éteint
        self.assertFalse(vue.consigne(t + 30)["photo"])

    def test_moins_souvent_apres_un_refus(self):
        t = self.demander()
        self.la(t + vue.DEMANDE_S + 1)                    # sans réponse
        n = self.types().count("vue_demande")
        self.la(t + vue.ECART + 5)
        self.assertEqual(n, self.types().count("vue_demande"))
        self.la(t + 2 * vue.ECART + 5)
        self.assertEqual(n + 1, self.types().count("vue_demande"))

    def test_jamais_en_partie(self):
        vue.touche(0)
        self.la(1)
        self.partie = True
        self.la(200)
        self.assertNotIn("vue_demande", self.types())

    def test_jamais_valorant_ouvert_meme_dans_les_menus(self):
        vue.touche(0)
        self.la(1)
        self.valo_ouvert = True
        self.la(200)
        self.assertNotIn("vue_demande", self.types())
        self.valo_ouvert = False
        self.la(201)
        self.assertIn("vue_demande", self.types())

    def test_coupees_dans_les_reglages(self):
        self.root.joinpath("phospho_vue.json").write_text(json.dumps({"photos": False}), encoding="utf-8")
        vue.touche(0)
        self.la(1)
        self.la(200)
        self.assertNotIn("vue_demande", self.types())

    def test_remarque_et_souvenir(self):
        t = self.demander()
        vue.touche(t + 1)
        vue.consigne(t + 2)
        vue.photo({"personne": True, "tenue": "sweat gris", "tete": "sourire", "fait": "il code",
                   "phrase": "Hedi, encore ce sweat gris ?"}, now=t + 40)
        self.assertIn(("vue_remarque", {"texte": "Hedi, encore ce sweat gris ?"}), self.envois)
        self.assertEqual("Hedi, encore ce sweat gris ?", self.dit[-1])
        self.la(t + 41)
        texte = vue.for_prompt(t + 42)
        self.assertIn("sweat gris", texte)
        self.assertIn("tu le vois", texte)
        self.assertIn("sweat gris", vue.consigne(t + 43)["avant"])
        self.assertEqual("", vue.for_prompt(t + vue.SOUVENIR + 100))
        lignes = self.root.joinpath("phospho_vue_log.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertTrue(any(json.loads(l)["quoi"] == "photo" for l in lignes))

    def test_claude_ecrit_la_phrase(self):
        t = self.demander()
        vue.touche(t + 1)
        vue.consigne(t + 2)
        self.claude = "Hedi, ce sweat gris, c'est un uniforme ?"
        vue.photo({"personne": True, "tenue": "sweat gris", "details": ["tasse rouge"], "phrase": "fade"}, now=t + 40)
        self.assertIn(("vue_remarque", {"texte": self.claude}), self.envois)
        self.assertIn("tasse rouge", vue.for_prompt(t + 41))

    def test_phrase_sur_son_physique_jetee(self):
        t = self.demander()
        vue.touche(t + 1)
        vue.consigne(t + 2)
        self.claude = "T'es trop mignon, Hedi !"
        vue.photo({"personne": True, "tenue": "sweat", "phrase": "T'as déjà mangé ?"}, now=t + 40)
        self.assertNotIn("vue_remarque", self.types())
        self.assertEqual("", vue.status(t + 41)["derniere"]["phrase"])

    def test_photo_ratee(self):
        self.demander()
        vue.photo({"erreur": "Ollama absent"}, now=100)
        self.assertEqual("photo_ratee", [d for t, d in self.envois if t == "vue_info"][-1]["quoi"])
        self.assertIsNone(vue.status(100)["derniere"])


class Autres(Base):
    """Il te reconnaît (11 décembre) : le worker compte les visages qui ne sont pas toi."""

    def demander(self):
        vue.touche(0)
        self.la(1)
        self.la(1 + vue.PRESENT_AVANT + 1)
        self.assertIn("vue_demande", self.types())
        return 1 + vue.PRESENT_AVANT + 1

    def test_pas_de_demande_si_quelqu_un_d_autre_est_la(self):
        vue.touche(0)
        self.la(1, autres=1)
        self.la(1 + vue.PRESENT_AVANT + 1, autres=1)
        self.assertNotIn("vue_demande", self.types())
        self.la(1 + vue.PRESENT_AVANT + 2)                  # il est reparti : Phospho peut demander
        self.assertIn("vue_demande", self.types())

    def test_o_pendant_la_demande_avec_quelqu_un(self):
        t = self.demander()
        self.la(t + 1, autres=1)
        info = vue.touche(t + 2)
        self.assertEqual("photo_non", info["quoi"])
        self.assertTrue(info["regard"])                     # le regard reste allumé
        self.assertFalse(vue.consigne(t + 3)["photo"])
        self.assertTrue(vue.consigne(t + 3)["regard"])

    def test_arrive_entre_le_oui_et_la_photo(self):
        t = self.demander()
        self.assertEqual("photo_oui", vue.touche(t + 1)["quoi"])
        self.la(t + 1.5, autres=1)
        self.assertFalse(vue.consigne(t + 2)["photo"])
        self.assertIn(("vue_info", {"regard": True, "quoi": "photo_non"}), self.envois)
        self.assertFalse(vue.consigne(t + 3)["photo"])

    def test_quelqu_un_d_autre_seul(self):
        vue.touche(0)
        vue.etat({"present": False, "autres": 1}, now=1)
        self.assertFalse(vue.status(1)["present"])
        self.assertEqual(1, vue.status(1)["autres"])
        self.assertFalse([d for t, d in self.envois if t == "vue"][-1]["present"])
        self.assertNotIn("tu le vois", vue.for_prompt(1))

    def test_le_prenom_d_un_pote_dans_la_console(self):
        vue.touche(0)
        for present, autres, potes, ligne in (
                (True, 1, ["1"], "tu es là · Sam aussi"),
                (True, 1, [], "tu es là · quelqu'un d'autre aussi"),
                (True, 1, ["9"], "tu es là · quelqu'un d'autre aussi"),        # fiche effacée
                (True, 2, ["1", "2"], "tu es là · Sam et Léa aussi"),
                (True, 2, ["1"], "tu es là · Sam et quelqu'un d'autre aussi"),
                (True, 4, ["1", "2"], "tu es là · Sam, Léa et 2 autres visages aussi"),
                (False, 1, ["1"], "Sam devant la caméra, pas toi"),
                (True, 0, [], "tu es là")):
            vue.etat({"present": present, "x": 0, "y": 0, "autres": autres, "potes": potes}, now=1)
            self.assertEqual("allumée · " + ligne, vue._dit["VUE"])

    def test_le_prenom_quand_pas_de_photo(self):
        t = self.demander()
        self.la(t + 1, autres=1, potes=["1"])
        vue.touche(t + 2)
        self.assertEqual("pas de photo : Sam est devant la caméra", vue._dit["VUE PHOTO"])

    def test_le_prenom_entre_le_oui_et_la_photo(self):
        t = self.demander()
        vue.touche(t + 1)
        self.la(t + 1.5, autres=2, potes=["1"])
        self.assertFalse(vue.consigne(t + 2)["photo"])
        self.assertEqual("pas de photo : Sam et quelqu'un d'autre sont devant la caméra", vue._dit["VUE PHOTO"])

    def test_oublies_si_le_worker_se_tait(self):
        vue.touche(0)
        self.la(1, autres=2)
        self.assertEqual(2, vue.status(2)["autres"])
        self.assertEqual(0, vue.status(1 + vue.VU_EN_DIRECT + 1)["autres"])

    def test_valeurs_bornees(self):
        vue.touche(0)
        self.la(1, autres="beaucoup")
        self.assertEqual(0, vue.status(1)["autres"])
        self.la(2, autres=99)
        self.assertEqual(vue.NB_AUTRES, vue.status(2)["autres"])

    def test_seuil_transmis_et_borne(self):
        self.assertEqual(0.6, vue.consigne(0)["seuil"])
        self.root.joinpath("phospho_vue.json").write_text(json.dumps({"seuil": 0.2}), encoding="utf-8")
        self.assertEqual(0.4, vue.consigne(0)["seuil"])
        vue._cfg_cache[:] = [None, None]
        self.root.joinpath("phospho_vue.json").write_text(json.dumps({"seuil": "abc"}), encoding="utf-8")
        self.assertEqual(0.6, vue.consigne(0)["seuil"])


class Journal(Base):
    def test_rotation_sans_rien_effacer(self):
        with patch.object(vue, "LOG_MAX", 5):
            for i in range(4):
                vue._journal({"i": i})
        noms = sorted(p.name for p in self.root.iterdir())
        self.assertIn("phospho_vue_log.jsonl.1", noms)
        self.assertIn("phospho_vue_log.jsonl.2", noms)
        self.assertIn("phospho_vue_log.jsonl.3", noms)


class Tele(Base):
    """La télé de la chambre : Hedi en direct, en cases de luminosité, seulement avec son accord."""
    G = "5" * (vue.TELE_L * vue.TELE_H)

    def test_rien_sans_le_regard(self):
        self.assertFalse(vue.tele_recue({"g": self.G}, now=1))
        t = vue.tele(now=1)
        self.assertFalse(t["signal"])
        self.assertIsNone(t["g"])
        self.assertFalse(vue.consigne(2)["tele"])

    def test_la_page_demande_le_worker_envoie_la_page_recoit(self):
        vue.touche(0)
        self.assertFalse(vue.consigne(1)["tele"])           # chambre fermée : pas d'images
        vue.tele(now=1)                                      # la chambre regarde la télé
        self.assertTrue(vue.consigne(2)["tele"])
        self.la(2)
        self.assertTrue(vue.tele_recue({"g": self.G}, now=2))
        t = vue.tele(now=2.5)
        self.assertTrue(t["signal"])
        self.assertEqual(t["g"], self.G)
        self.assertEqual((t["l"], t["h"]), (96, 72))
        self.assertFalse(vue.consigne(6)["tele"])            # plus de demande depuis 3 s : le worker arrête

    def test_neige_si_hedi_part_si_l_image_est_vieille_ou_en_partie(self):
        vue.touche(0)
        self.la(1)
        vue.tele_recue({"g": self.G}, now=1)
        self.assertFalse(vue.tele(now=3)["signal"])          # image de plus de 1,5 s
        vue.tele_recue({"g": self.G}, now=3)
        self.partie = True
        self.assertFalse(vue.tele(now=3.2)["signal"])
        self.assertFalse(vue.consigne(3.2)["tele"])
        self.partie = False
        vue.etat({"present": False, "autres": 0}, now=4)
        vue.tele_recue({"g": self.G}, now=4)
        self.assertFalse(vue.tele(now=4.1)["signal"])        # parti : neige

    def test_images_abimees_refusees(self):
        vue.touche(0)
        for g in (None, 12, "5" * 10, "x" * (96 * 72), "5" * (96 * 72 - 1) + "a", "٥" * (96 * 72)):
            self.assertFalse(vue.tele_recue({"g": g}, now=1), repr(g)[:20])
        self.assertFalse(vue.tele_recue("pas un dict", now=1))

    def test_o_eteint_efface_l_image(self):
        vue.touche(0)
        self.la(1)
        vue.tele_recue({"g": self.G}, now=1)
        vue.touche(1.2)                                      # éteint
        self.assertIsNone(vue.tele(now=1.3)["g"])
        vue.touche(1.4)                                      # rallumé : l'ancienne image ne revient pas
        self.la(1.5)
        self.assertFalse(vue.tele(now=1.5)["signal"])


class Potes(Base):
    def test_ce_que_voit_le_worker_va_aux_potes(self):
        vue.touche(0)
        with patch("phospho_potes.vus") as vus:
            self.la(5, autres=2, potes=["3", "x", 7])
        vus.assert_called_once_with(True, 2, ["3", "7"], 5)

    def test_consigne_retenir(self):
        vue.touche(0)
        with patch("phospho_potes.consigne", return_value={"retenir": "4"}):
            self.assertEqual(vue.consigne(1)["retenir"], "4")
        with patch("phospho_potes.consigne", return_value={"retenir": "4"}):
            vue.touche(2)                                   # regard éteint : pas de retenue
            self.assertNotIn("retenir", vue.consigne(3))

    def test_reponse_du_worker(self):
        with patch("phospho_potes.pote_recu", return_value=True) as recu:
            self.assertTrue(vue.pote_recu({"n": "4", "images": 10}, 9))
        recu.assert_called_once_with({"n": "4", "images": 10}, 9)


if __name__ == "__main__":
    unittest.main()
