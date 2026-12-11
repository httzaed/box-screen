import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import vue_visage as vv

try:
    import numpy as np
except ImportError:                                  # le Python principal sans numpy : ces tests-là sont sautés
    np = None


def points(cx=0.5, cy=0.5, taille=0.2, n=478, iris_inverses=False):
    """Des repères de MediaPipe pour un visage centré en (cx, cy), large de `taille`."""
    pts = [(cx, cy)] * n
    pts[0] = (cx - taille / 2, cy)
    pts[2] = (cx + taille / 2, cy + taille)
    gauche, droite = (cx - taille / 5, cy - 0.02), (cx + taille / 5, cy - 0.03)
    if n > 473:
        pts[468], pts[473] = (droite, gauche) if iris_inverses else (gauche, droite)
    pts[33], pts[133] = (gauche[0] - 0.01, gauche[1]), (gauche[0] + 0.01, gauche[1])
    pts[362], pts[263] = (droite[0] - 0.01, droite[1]), (droite[0] + 0.01, droite[1])
    pts[1] = (cx, cy + 0.03)
    pts[61], pts[291] = (cx + taille / 6, cy + 0.08), (cx - taille / 6, cy + 0.07)   # dans le désordre
    return pts


def un_visage(cx=0.5, cy=0.5, taille=0.2, nom=None):
    v = vv.visage(points(cx, cy, taille), {"x": 0, "y": 0, "yeux": 1})
    v["qui"] = nom
    return v


class Alignement(unittest.TestCase):
    def test_ordre_de_gauche_a_droite(self):
        l = vv.ligne(points(iris_inverses=True), 960, 540)
        self.assertEqual(15, len(l))
        self.assertLess(l[4], l[6])                  # œil de gauche dans l'image d'abord
        self.assertLess(l[10], l[12])                # coin de bouche de gauche d'abord
        self.assertAlmostEqual(0.5 * 960, l[8])      # le nez
        self.assertAlmostEqual(0.53 * 540, l[9])
        self.assertAlmostEqual((0.5 - 0.1) * 960, l[0])   # le cadre en pixels
        self.assertAlmostEqual(0.2 * 960, l[2])

    def test_sans_iris_milieu_des_coins(self):
        l = vv.ligne(points(n=400), 1000, 1000)
        self.assertAlmostEqual((0.5 - 0.04) * 1000, l[4])

    def test_reperes_manquants(self):
        self.assertIsNone(vv.ligne([(0.5, 0.5)] * 100, 960, 540))

    def test_visage_centre_et_taille(self):
        v = vv.visage([(0.2, 0.4), (0.4, 0.6)], {})
        self.assertAlmostEqual(0.3, v["cx"])
        self.assertAlmostEqual(0.5, v["cy"])
        self.assertAlmostEqual(0.2, v["taille"])


class Reconnu(unittest.TestCase):
    """reconnaitre : un faux SFace qui lit le champ « qui » du visage."""

    def setUp(self):
        self.appels = []
        self.scores = {"hedi": 0.8, "autre": 0.2}

    def reconnaitre(self, v):
        self.appels.append(v["qui"])
        s = self.scores[v["qui"]]
        if isinstance(s, Exception):
            raise s
        return s

    def test_toi_tout_de_suite(self):
        pistes = vv.Pistes()
        hedi, autres = vv.choisir(pistes, [un_visage(nom="hedi")], 0, self.reconnaitre)
        self.assertEqual("hedi", hedi["qui"])
        self.assertEqual(0, autres)

    def test_inconnu_apres_trois_essais(self):
        pistes, t = vv.Pistes(), 0.0
        for _ in range(vv.ESSAIS - 1):
            hedi, autres = vv.choisir(pistes, [un_visage(nom="autre")], t, self.reconnaitre)
            self.assertIsNone(hedi)
            self.assertEqual(0, autres)              # on ne sait pas encore : pas compté
            t += vv.ECART_ATTENTE + 0.01
        hedi, autres = vv.choisir(pistes, [un_visage(nom="autre")], t, self.reconnaitre)
        self.assertIsNone(hedi)
        self.assertEqual(1, autres)

    def test_toi_et_quelquun(self):
        pistes, t = vv.Pistes(), 0.0
        visages = [un_visage(0.3, nom="hedi"), un_visage(0.7, nom="autre")]
        for _ in range(vv.ESSAIS):
            hedi, autres = vv.choisir(pistes, visages, t, self.reconnaitre)
            t += vv.ECART_ATTENTE + 0.01
        self.assertEqual("hedi", hedi["qui"])
        self.assertEqual(1, autres)

    def test_tete_tournee_ne_te_perd_pas_tout_de_suite(self):
        pistes, t = vv.Pistes(), 0.0
        vv.choisir(pistes, [un_visage(nom="hedi")], t, self.reconnaitre)
        self.scores["hedi"] = 0.3
        for _ in range(vv.BAS - 1):
            t += vv.ECART_RECO + 0.01
            hedi, _ = vv.choisir(pistes, [un_visage(nom="hedi")], t, self.reconnaitre)
            self.assertIsNotNone(hedi)
        t += vv.ECART_RECO + 0.01
        hedi, autres = vv.choisir(pistes, [un_visage(nom="hedi")], t, self.reconnaitre)
        self.assertIsNone(hedi)
        self.assertEqual(1, autres)
        self.scores["hedi"] = 0.9                    # il revient de face : reconnu de nouveau
        t += vv.ECART_RECO + 0.01
        self.assertIsNotNone(vv.choisir(pistes, [un_visage(nom="hedi")], t, self.reconnaitre)[0])

    def test_pas_reverifie_a_chaque_image(self):
        pistes = vv.Pistes()
        vv.choisir(pistes, [un_visage(nom="hedi")], 0, self.reconnaitre)
        vv.choisir(pistes, [un_visage(0.51, nom="hedi")], 0.1, self.reconnaitre)   # il a un peu bougé
        self.assertEqual(1, len(self.appels))
        self.assertEqual(1, len(pistes.liste))
        vv.choisir(pistes, [un_visage(0.51, nom="hedi")], vv.ECART_RECO + 0.1, self.reconnaitre)
        self.assertEqual(2, len(self.appels))

    def test_au_plus_deux_par_image(self):
        visages = [un_visage(x, nom="autre", taille=0.1) for x in (0.2, 0.5, 0.8)]
        vv.choisir(vv.Pistes(), visages, 0, self.reconnaitre)
        self.assertEqual(vv.RECOS_PAR_IMAGE, len(self.appels))

    def test_trop_loin_pas_juge_pas_compte(self):
        pistes = vv.Pistes()
        for t in range(5):
            hedi, autres = vv.choisir(pistes, [un_visage(taille=0.03, nom="autre")], t, self.reconnaitre)
        self.assertEqual([], self.appels)
        self.assertEqual((None, 0), (hedi, autres))

    def test_oublie_un_visage_parti(self):
        pistes = vv.Pistes()
        vv.choisir(pistes, [un_visage(nom="hedi")], 0, self.reconnaitre)
        vv.choisir(pistes, [], vv.OUBLI + 0.1, self.reconnaitre)
        self.assertEqual([], pistes.liste)
        vv.choisir(pistes, [un_visage(nom="hedi")], vv.OUBLI + 0.2, self.reconnaitre)
        self.assertEqual(2, len(self.appels))        # revenu : reconnu de nouveau

    def test_saut_loin_nouvelle_piste(self):
        pistes = vv.Pistes()
        vv.choisir(pistes, [un_visage(0.2, nom="hedi")], 0, self.reconnaitre)
        vv.choisir(pistes, [un_visage(0.8, nom="hedi")], 0.1, self.reconnaitre)
        self.assertEqual(2, len(self.appels))

    def test_erreur_de_sface_sans_planter(self):
        self.scores["hedi"] = RuntimeError("boum")
        hedi, autres = vv.choisir(vv.Pistes(), [un_visage(nom="hedi")], 0, self.reconnaitre)
        self.assertEqual((None, 0), (hedi, autres))


class SansReconnaissance(unittest.TestCase):
    def test_le_plus_grand_comme_avant(self):
        visages = [un_visage(0.2, taille=0.1), un_visage(0.6, taille=0.25), un_visage(0.9, taille=0.02)]
        hedi, autres = vv.choisir(vv.Pistes(), visages, 0)
        self.assertIs(visages[1], hedi)
        self.assertEqual(1, autres)                  # le tout petit, au fond, ne compte pas
        self.assertEqual((None, 0), vv.choisir(vv.Pistes(), [], 0))


class FauxSFace:
    def __init__(self, vecteur, erreur=None):
        self.vecteur, self.erreur, self.couleurs = vecteur, erreur, []

    def alignCrop(self, image, rang):
        if self.erreur:
            raise self.erreur
        assert rang.shape == (1, 15)
        return np.zeros((112, 112, 3), np.uint8) + np.array([1, 2, 3], np.uint8)

    def feature(self, crop):
        self.couleurs.append(tuple(crop[0, 0]))
        return np.array([self.vecteur], np.float32)


@unittest.skipIf(np is None, "numpy absent")
class Empreintes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fichier = Path(self.tmp.name) / "vue" / "mon_visage.npy"
        self.modele = Path(self.tmp.name) / "sface.onnx"

    def vecteurs(self, n, graine=0):
        return list(np.random.default_rng(graine).normal(size=(n, 128)))

    def test_ajouter_puis_charger(self):
        self.assertEqual(3, vv.ajouter(self.vecteurs(3), self.fichier))
        self.assertEqual(5, vv.ajouter(self.vecteurs(2, 1), self.fichier))
        e = vv.charger(self.fichier)
        self.assertEqual((5, 128), e.shape)
        self.assertTrue(np.allclose(1, np.linalg.norm(e, axis=1)))
        self.assertEqual(2, vv.ajouter(self.vecteurs(2), self.fichier, reset=True))
        self.assertEqual([], [p.name for p in self.fichier.parent.iterdir() if "tmp" in p.name])

    def test_garde_les_plus_recentes(self):
        vv.ajouter(self.vecteurs(vv.MAX_EMPREINTES), self.fichier)
        dernier = self.vecteurs(1, 7)
        self.assertEqual(vv.MAX_EMPREINTES, vv.ajouter(dernier, self.fichier))
        self.assertAlmostEqual(1.0, vv.meilleur(vv.charger(self.fichier), vv.normer(dernier[0])), places=5)

    def test_fichier_abime(self):
        self.fichier.parent.mkdir(parents=True)
        self.fichier.write_bytes(b"pas un tableau")
        self.assertIsNone(vv.charger(self.fichier))
        self.assertIsNone(vv.charger(self.fichier.with_name("absent.npy")))
        np.save(self.fichier, np.zeros((3, 10), np.float32))
        self.assertIsNone(vv.charger(self.fichier))

    def reconnaissance(self, sf):
        r = vv.Reconnaissance(self.modele, self.fichier)
        self.modele.write_bytes(b"x")
        r.sf = sf
        return r

    def test_pret_dit_pourquoi(self):
        r = vv.Reconnaissance(self.modele, self.fichier)
        self.assertFalse(r.pret(0))
        self.assertIn("modèle absent", r.raison)
        r = self.reconnaissance(FauxSFace([1] + [0] * 127))
        self.assertFalse(r.pret(0))
        self.assertIn("pas enregistré", r.raison)
        vv.ajouter(self.vecteurs(4), self.fichier)
        self.assertFalse(r.pret(1))                  # relu au plus toutes les RELIRE secondes
        self.assertTrue(r.pret(vv.RELIRE + 1))
        self.assertIn("4 images", r.raison)

    def test_score_et_couleurs(self):
        v = [1] + [0] * 127
        vv.ajouter([v], self.fichier)
        sf = FauxSFace(v)
        r = self.reconnaissance(sf)
        self.assertTrue(r.pret(0))
        image = np.frombuffer(bytes(540 * 960 * 3), np.uint8).reshape(540, 960, 3)   # lue d'un tampon
        self.assertAlmostEqual(1.0, r.score(image, points()), places=5)
        self.assertEqual((3, 2, 1), sf.couleurs[-1])  # RGB → BGR pour SFace
        self.assertIsNone(r.score(image, [(0.5, 0.5)] * 10))

    def test_panne_retour_a_l_ancien_comportement(self):
        vv.ajouter([[1] + [0] * 127], self.fichier)
        r = self.reconnaissance(FauxSFace([1] * 128, erreur=RuntimeError("boum")))
        self.assertTrue(r.pret(0))
        image = np.zeros((540, 960, 3), np.uint8)
        for _ in range(vv.PANNE):
            self.assertIsNone(r.score(image, points()))
        self.assertFalse(r.pret(1))
        self.assertIn("plante", r.raison)


class Telechargement(unittest.TestCase):
    def test_verifie_et_change_d_adresse(self):
        import hashlib
        bon = b"le vrai modele"
        with tempfile.TemporaryDirectory() as d:
            modele = Path(d) / "models" / "sface.onnx"

            def recuperer(adresse, chemin):
                Path(chemin).write_bytes(b"page d'erreur" if "github.com/" in adresse else bon)
            with patch.object(vv, "MODELE", modele), patch.object(vv, "MODELE_TAILLE", len(bon)), \
                    patch.object(vv, "MODELE_SHA256", hashlib.sha256(bon).hexdigest()), \
                    patch.object(vv.urllib.request, "urlretrieve", recuperer):
                self.assertEqual(modele, vv.telecharger_modele(lambda t: None))
                self.assertEqual(bon, modele.read_bytes())
                self.assertFalse(modele.with_name("sface.onnx.part").exists())

    def test_echec_clair(self):
        with tempfile.TemporaryDirectory() as d:
            def rate(adresse, chemin):
                raise OSError("pas de réseau")
            with patch.object(vv, "MODELE", Path(d) / "m.onnx"), patch.object(vv.urllib.request, "urlretrieve", rate):
                with self.assertRaises(RuntimeError):
                    vv.telecharger_modele(lambda t: None)


if __name__ == "__main__":
    unittest.main()
