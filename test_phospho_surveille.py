"""Phospho guette pour toi (phospho_surveille.py)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import phospho_reponses as rep
import phospho_surveille as sv


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cfg = {"rendu": {"dossiers": [str(self.tmp)], "sauf": ["CacheClip"], "types": [".mp4"]},
                    "telechargement": {"dossiers": [str(self.tmp)]}}
        self.enterContext(patch.object(sv, "reglages", return_value=self.cfg))
        self.enterContext(patch.object(sv, "_lancer_fil"))
        self.dites = []
        self.enterContext(patch.object(sv, "_dire", side_effect=self.dites.append))
        self.partie = self.enterContext(patch.object(sv, "_en_partie", return_value=False))
        sv._gardes.clear()
        sv._pretes.clear()
        self.addCleanup(sv._gardes.clear)
        self.t = os.stat(self.tmp).st_mtime

    def ecrire(self, nom, taille):
        p = self.tmp / nom
        p.parent.mkdir(exist_ok=True)
        p.write_bytes(b"x" * taille)
        return p

    def tour(self, s):
        return sv.tour(self.t + s)


class Comprendre(unittest.TestCase):
    def test_les_phrases_arrivent_au_bon_endroit(self):
        for texte in ("Phospho, préviens-moi quand mon rendu est fini", "Préviens-moi dès que le téléchargement est terminé",
                      "Dis-moi quand la carte passe sous 60 degrés", "Surveille mon rendu",
                      "Préviens-moi quand Discord se ferme", "Fais-moi signe quand mon export est fini"):
            self.assertEqual((rep.match(texte) or {}).get("nom"), "surveiller", texte)
            self.assertIsNotNone(sv.comprendre(texte), texte)
        for texte, nom in (("Tu surveilles quoi ?", "surveiller_quoi"), ("Arrête de surveiller", "surveiller_stop"),
                           ("Préviens-moi dans 5 minutes", "minuteur"),
                           ("rappelle-moi dans 20 minutes de sortir le linge", "rappel")):
            self.assertEqual(rep.match(texte)["nom"], nom, texte)
        self.assertNotEqual((rep.match("Dis-moi quand Basquiat est mort") or {}).get("nom"), "surveiller")

    def test_seuils(self):
        g = sv.comprendre("Préviens-moi quand la 4090 passe sous 60 degrés")
        self.assertEqual((g["quoi"], g["seuil"], g["sens"]), (("carte", "degres"), 60, "bas"))
        g = sv.comprendre("Préviens-moi quand le processeur dépasse 90 %")
        self.assertEqual((g["quoi"], g["seuil"], g["sens"]), (("processeur", "%"), 90, "haut"))
        self.assertEqual(sv.comprendre("quand la carte passe sous cinquante-cinq degrés")["seuil"], 55)
        for flou in ("Préviens-moi quand la carte va bien", "Préviens-moi quand il fera beau",
                     "Préviens-moi quand Discord va bien"):
            self.assertIsNone(sv.comprendre(flou), flou)

    def test_phrase_inconnue_il_dit_ce_qu_il_sait_faire(self):
        self.assertEqual(rep.respond(rep.match("Préviens-moi quand il fera beau"), "Préviens-moi quand il fera beau",
                                     dict), sv.AIDE)


class Rendu(Base):
    def test_fini_quand_le_fichier_ne_grossit_plus(self):
        self.ecrire("vieux.mp4", 500)
        self.assertTrue(sv.ajouter("préviens-moi quand mon rendu est fini", self.t)[0])
        self.ecrire("film.mp4", 10)
        self.tour(0)
        self.ecrire("film.mp4", 50)
        self.tour(5)
        self.ecrire("film.mp4", 90)
        self.tour(10)
        self.tour(25)
        self.assertEqual(self.dites, [])
        self.assertFalse(self.tour(31))
        self.assertEqual(self.dites, ["Hedi, ton rendu est fini : film.mp4"])

    def test_il_attend_que_le_logiciel_lache_le_fichier(self):
        sv.ajouter("préviens-moi quand mon rendu est fini", self.t)
        self.tour(0)
        self.ecrire("film.mp4", 50)
        self.tour(5)
        with patch.object(sv, "_lache", return_value=False):
            self.tour(60)
        self.assertEqual(self.dites, [])
        self.tour(65)
        self.assertEqual(len(self.dites), 1)

    def test_plusieurs_rendus_et_cache_ignore(self):
        sv.ajouter("préviens-moi quand mes rendus sont finis", self.t)
        self.tour(0)
        self.ecrire("CacheClip/cache.mp4", 50)
        self.ecrire("a.mp4", 50)
        self.tour(5)
        self.ecrire("b.mp4", 50)
        self.tour(20)
        self.tour(30)
        self.assertEqual(self.dites, [])
        self.tour(41)
        self.assertEqual(self.dites, ["Hedi, tes 2 rendus sont finis !"])

    def test_rien_ne_demarre(self):
        sv.ajouter("préviens-moi quand mon rendu est fini", self.t)
        self.tour(0)
        self.tour(599)
        self.assertEqual(self.dites, [])
        self.tour(601)
        self.assertIn("aucun rendu", self.dites[0])


class Telechargement(Base):
    def test_fini(self):
        self.ecrire("ancien.zip", 5)
        p = self.ecrire("Non confirmé 12.crdownload", 5)
        self.assertEqual(sv.ajouter("préviens-moi quand le téléchargement est fini", self.t),
                         (True, "Je guette ton téléchargement."))
        self.tour(5)
        p.rename(self.tmp / "jeu.zip")
        self.tour(10)
        self.tour(15)
        self.assertEqual(self.dites, ["Hedi, ton téléchargement est fini : jeu.zip"])

    def test_annule_et_pas_encore_lance(self):
        p = self.ecrire("x.part", 5)
        sv.ajouter("préviens-moi quand le téléchargement est fini", self.t)
        p.unlink()
        for s in (5, 10, 15):
            self.tour(s)
        self.assertIn("s'est arrêté", self.dites[0])
        self.assertIn("lance-le", sv.ajouter("préviens-moi quand le téléchargement est fini", self.t)[1])


class Mesures(Base):
    def test_il_faut_que_ca_tienne(self):
        with patch.object(sv, "mesure", return_value=70) as m:
            self.assertIn("70 degrés", sv.ajouter("préviens-moi quand la carte passe sous 60 degrés", self.t)[1])
            for s, v in enumerate((58, 65, 58, 57)):
                m.return_value = v
                self.tour(s)
            self.assertEqual(self.dites, [])
            m.return_value = 55
            self.tour(9)
            self.assertEqual(self.dites, ["Hedi, la carte graphique est à 55 degrés."])
            self.assertIn("déjà le cas", sv.ajouter("préviens-moi quand la carte passe sous 60 degrés", self.t)[1])
            m.return_value = None
            self.assertFalse(sv.ajouter("préviens-moi quand le processeur passe sous 60 degrés", self.t)[0])

    def test_lecture_de_pc_health(self):
        faux = Mock(snapshot=Mock(return_value={"gpu": {"temp": 61, "util": 12}, "cpu": {"pct": 8, "temp": None},
                                                "ram": {"pct": 40}}))
        with patch.dict(sys.modules, pc_health=faux):
            self.assertEqual(sv.mesure(("carte", "degres")), 61)
            self.assertEqual(sv.mesure(("memoire", "%")), 40)
            self.assertIsNone(sv.mesure(("processeur", "degres")))


class Applis(Base):
    def test_discord_se_ferme_pendant_une_partie(self):
        with patch.object(sv, "_tourne", return_value=True) as ouvert:
            self.assertTrue(sv.ajouter("préviens-moi quand Discord se ferme", self.t)[0])
            self.assertIn("déjà ouvert", sv.ajouter("préviens-moi quand Discord s'ouvre", self.t)[1])
            ouvert.return_value = False
            self.partie.return_value = True
            self.assertTrue(self.tour(5))
            self.assertEqual(self.dites, [])                       # en partie : il attend
            self.partie.return_value = False
            self.assertFalse(self.tour(10))
            self.assertEqual(self.dites, ["Hedi, Discord s'est fermé."])


class Gestion(Base):
    def test_quoi_arreter_doublon_et_panne(self):
        self.assertIn("Rien", sv.quoi())
        sv.ajouter("surveille mon rendu", self.t)
        sv.ajouter("surveille mon rendu", self.t)
        sv.ajouter("surveille mon téléchargement", self.t)
        self.assertEqual(sv.quoi(), "Je guette ton rendu et ton téléchargement.")
        sv.arreter()
        self.assertFalse(self.tour(5))
        self.assertEqual(self.dites, [])
        sv.ajouter("surveille mon rendu", self.t)
        with patch.object(sv, "regarder", side_effect=OSError("disque")):
            for s in range(12):
                self.tour(s)
        self.assertIn("je n'arrive plus", self.dites[0])


if __name__ == "__main__":
    unittest.main()
