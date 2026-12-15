"""Le ménage (menage.py) : relevé de l'appart par la caméra du salon, ce que Phospho en dit, sa chambre.
Lancer : python3 -m unittest test_menage
Jamais de vraie caméra ni de vrai modèle ici : la photo, le recalage et Ollama sont remplacés."""
import json
import random
import tempfile
import tomllib
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import menage as m

SOIR = datetime(2026, 12, 10, 20, 0).timestamp()     # jeudi 10 décembre, 20 h
JOUR = 86400


def releve(t, total, zones=None, objets=None):
    zones = zones if zones is not None else ({"table basse": total} if total else {})
    objets = objets if objets is not None else {z: [["canette de bière", n]] for z, n in zones.items() if n}
    return {"t": t, "total": total, "niveau": m.niveau(total), "zones": zones, "objets": objets}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(m, "FILE", self.tmp / "menage.json"))
        self.enterContext(mock.patch.object(m, "ZONES_FICHIER", self.tmp / "menage_zones.json"))
        self.enterContext(mock.patch.object(m, "REFERENCE_PHOTO", self.tmp / "reference.jpg"))
        self.enterContext(mock.patch.object(m, "DERNIERE_PHOTO", self.tmp / "menage_dernier.jpg"))
        self.enterContext(mock.patch.object(m, "REGLAGES", self.tmp / "menage_reglages.json"))
        self.enterContext(mock.patch.object(m, "liberer"))            # jamais d'appel à Ollama


class Niveaux(unittest.TestCase):
    def test_niveau_selon_les_objets_ajoutes(self):
        self.assertEqual([m.niveau(n) for n in (0, 1, 2, 3, 5, 6, 20)], [0, 1, 1, 2, 2, 3, 3])

    def test_ou_ca_traine(self):
        self.assertEqual(m.ou("table basse"), "sur la table basse")
        self.assertEqual(m.ou("sol"), "par terre")
        self.assertEqual(m.ou(" Canapé "), "sur le canapé")
        self.assertEqual(m.ou("fond"), "au fond")
        self.assertEqual(m.ou("coin musique"), "côté coin musique")

    def test_doublons_du_modele_comptes_une_fois(self):
        objets = [{"quoi": "canette", "nombre": 3, "type": "canettes"}, {"quoi": " Canette ", "nombre": 3, "type": "canettes"},
                  {"quoi": "sac", "nombre": "x", "type": "dechets"}, {"quoi": "", "nombre": 2}, "pas un objet",
                  {"quoi": "pull", "nombre": 0, "type": "inconnu"}]
        propres = m.dedoublonner(objets)
        self.assertEqual([(o["quoi"], o["nombre"]) for o in propres], [("canette", 3), ("sac", 1), ("pull", 1)])
        self.assertEqual(m.compter(objets)["canettes"], 3)
        self.assertEqual(sum(m.compter(objets).values()), 4)      # le pull n'a pas de type connu


class Empechements(unittest.TestCase):
    PC = {"gpu": {"util": 10, "vram_used_mb": 3000, "vram_total_mb": 24564}, "game": None}

    def test_valorant_ouvert_meme_dans_les_menus(self):
        self.assertIn("Valorant", m.empechement(self.PC, True, False))
        self.assertIn("Valorant", m.empechement({**self.PC, "game": {"cpu": 3}}, False, False))

    def test_carte_graphique(self):
        self.assertIsNone(m.empechement(self.PC, False, False))
        occupee = {"gpu": {**self.PC["gpu"], "util": 97}}
        self.assertIn("occupée", m.empechement(occupee, False, False))
        pleine = {"gpu": {**self.PC["gpu"], "vram_used_mb": 23300}}
        self.assertIn("place", m.empechement(pleine, False, False))
        # modèle déjà chargé : il ne faut que la place de lire les images
        presque = {"gpu": {**self.PC["gpu"], "vram_used_mb": 22500}}
        self.assertIsNone(m.empechement(presque, False, True))
        self.assertIn("place", m.empechement(pleine, False, True))

    def test_on_ne_sait_pas_on_essaie(self):
        self.assertIsNone(m.empechement({}, None, True))
        self.assertIsNone(m.empechement(None, None, False))


class Releve(Base):
    def setUp(self):
        super().setUp()
        from PIL import Image
        Image.new("RGB", (400, 200), (128, 128, 128)).save(self.tmp / "reference.jpg")
        (self.tmp / "menage_zones.json").write_text(json.dumps({"zones": [
            {"nom": "table basse", "precision": "", "points": [[0, 0], [0.5, 0], [0.5, 1]]},
            {"nom": "sol", "precision": "le tapis compte", "points": [[0.5, 0], [1, 0], [1, 1], [0.5, 1]]},
            {"nom": "trop court", "points": [[0, 0], [1, 1]]}]}), encoding="utf-8")
        self.lum = 128
        self.enterContext(mock.patch.object(m, "prendre_photo", side_effect=self._photo))
        self.enterContext(mock.patch.object(m, "recaler", side_effect=lambda image, ref: (image, image.convert("L"), "recalée : test")))
        self.enterContext(mock.patch.object(m, "_pc", return_value={}))
        self.enterContext(mock.patch.object(m, "_valorant_ouvert", return_value=False))
        self.enterContext(mock.patch.object(m, "modele_charge", return_value=True))
        self.consignes = []

    def _photo(self, fichier):
        from PIL import Image
        Image.new("RGB", (400, 200), (self.lum,) * 3).save(fichier)
        return fichier

    def _noter(self, morceaux, consigne):
        self.consignes.append((len(morceaux), consigne))
        if "« sol »" in consigne:
            return [{"quoi": "bouteille verte", "nombre": 1, "type": "bouteilles"},
                    {"quoi": "bouteille verte", "nombre": 1, "type": "bouteilles"},
                    {"quoi": "chaussettes", "nombre": 2, "type": "vetements"}], 1.0
        return [], 1.0

    def test_un_releve_compare_chaque_zone_et_libere_le_modele(self):
        with mock.patch.object(m, "noter", side_effect=self._noter):
            r = m.releve(now=SOIR)
        self.assertEqual((r["total"], r["niveau"]), (3, 2))
        self.assertEqual(r["zones"], {"table basse": 0, "sol": 3})
        self.assertEqual(r["objets"]["sol"], [["bouteille verte", 1], ["chaussettes", 2]])
        self.assertEqual(len(self.consignes), 2)                       # la zone de 2 points est ignorée
        self.assertTrue(all(n == 2 for n, _ in self.consignes))        # la zone rangée, puis la zone maintenant
        self.assertIn("le tapis compte", self.consignes[1][1])         # la précision de Hedi va au modèle
        m.liberer.assert_called_once()

    def test_pas_de_releve_quand_valorant_est_ouvert_sauf_a_la_main(self):
        with mock.patch.object(m, "_valorant_ouvert", return_value=True), \
                mock.patch.object(m, "noter", side_effect=self._noter):
            r = m.releve(now=SOIR)
            self.assertIn("Valorant", r["raison"])
            self.assertEqual(r["attente"], m.REESSAI)
            self.assertIn("total", m.releve(now=SOIR, force=True))

    def test_le_cerveau_local_sort_de_la_carte_avant_le_releve(self):
        import sys
        llm = mock.Mock()
        llm.liberer_local.return_value = True
        with mock.patch.object(m, "modele_charge", return_value=False), \
                mock.patch.dict(sys.modules, phospho_llm=llm), mock.patch.object(m.time, "sleep") as dort, \
                mock.patch.object(m, "noter", side_effect=self._noter):
            m.releve(now=SOIR)
        llm.liberer_local.assert_called_once()
        dort.assert_called_once_with(3)
        llm.reset_mock()
        with mock.patch.dict(sys.modules, phospho_llm=llm), mock.patch.object(m, "noter", side_effect=self._noter):
            m.releve(now=SOIR)                                         # modèle des images déjà chargé : rien
        llm.liberer_local.assert_not_called()

    def test_piece_dans_le_noir(self):
        self.lum = 10
        with mock.patch.object(m, "noter", side_effect=self._noter):
            r = m.releve(now=SOIR)
        self.assertIn("noir", r["raison"])
        self.assertEqual(self.consignes, [])

    def test_pas_encore_regle(self):
        (self.tmp / "menage_zones.json").unlink()
        self.assertIn("pas encore réglé", m.releve(now=SOIR)["raison"])

    def test_photo_pas_recalee(self):
        with mock.patch.object(m, "recaler", return_value=(None, None, "pas recalée : test")):
            r = m.releve(now=SOIR)
        self.assertTrue(r["pas_recalee"])
        data = m.ranger({"releves": []}, r, SOIR)
        self.assertEqual(data["rates"], 1)

    def test_le_modele_ne_repond_pas(self):
        with mock.patch.object(m, "noter", side_effect=OSError("refusé")):
            r = m.releve(now=SOIR)
        self.assertIn("modèle", r["raison"])
        m.liberer.assert_called_once()


class Ranger(unittest.TestCase):
    def test_depuis_quand_ca_traine(self):
        data = {"releves": []}
        m.ranger(data, releve(SOIR, 4), SOIR)
        m.ranger(data, releve(SOIR + 3 * 3600, 5), SOIR + 3 * 3600)
        self.assertEqual(data["depuis"], SOIR)
        m.ranger(data, releve(SOIR + 6 * 3600, 0), SOIR + 6 * 3600)
        self.assertIsNone(data["depuis"])
        self.assertEqual(len(data["releves"]), 3)

    def test_un_essai_rate_ne_compte_pas_comme_un_releve(self):
        data = {"releves": [], "rates": 2}
        m.ranger(data, {"raison": "Valorant est ouvert", "attente": 1}, SOIR)
        self.assertEqual((data["releves"], data["rates"], data["essai"]["raison"]), ([], 2, "Valorant est ouvert"))
        m.ranger(data, releve(SOIR, 0), SOIR)
        self.assertEqual((data["rates"], data["essai"]), (0, None))

    def test_on_garde_les_derniers(self):
        data = {"releves": []}
        for k in range(m.GARDER + 5):
            m.ranger(data, releve(SOIR + k, 0), SOIR + k)
        self.assertEqual(len(data["releves"]), m.GARDER)
        self.assertEqual(data["releves"][0]["t"], SOIR + 5)


class CeQuIlDit(unittest.TestCase):
    def suite(self, *etapes):
        """Rejoue des relevés ; à chaque étape, ce que Phospho dirait (puis on le note comme dit)."""
        data, dits = {"releves": []}, []
        for t, total in etapes:
            m.ranger(data, releve(t, total), t)
            info = m.a_dire(data, t + 60)
            dits.append(info["cas"] if info else None)
            if info:
                m.marquer(data, info, t + 60)
        return dits, data

    def test_ca_empire_puis_on_range(self):
        dits, _ = self.suite((SOIR, 4), (SOIR + 3 * 3600, 7), (SOIR + 6 * 3600, 0))
        self.assertEqual(dits, ["bazar", "gros", "range_gros"])

    def test_un_objet_pose_deux_minutes_ne_compte_pas(self):
        dits, _ = self.suite((SOIR, 1), (SOIR + 3 * 3600, 0), (SOIR + 6 * 3600, 2), (SOIR + 9 * 3600, 2), (SOIR + 12 * 3600, 0))
        self.assertEqual(dits, [None, None, None, "leger", "range"])

    def test_une_fois_par_jour_si_ca_dure_puis_il_boude(self):
        etapes = [(SOIR, 4)] + [(SOIR + h * 3600, 4) for h in (3, 6, 9, 24, 27, 48, 72, 75)]
        dits, _ = self.suite(*etapes)
        self.assertEqual(dits, ["bazar", None, None, None, "ca_dure", None, "ca_dure", "boude", None])

    def test_ca_va_mieux(self):
        dits, _ = self.suite((SOIR, 8), (SOIR + 3 * 3600, 2))
        self.assertEqual(dits, ["gros", "mieux"])

    def test_rien_a_dire_sur_un_vieux_releve(self):
        data = {"releves": [releve(SOIR, 5)], "depuis": SOIR}
        self.assertIsNone(m.a_dire(data, SOIR + m.FRAIS + 1))
        self.assertIsNone(m.a_dire({"releves": []}, SOIR))

    def test_rien_quand_tout_est_range_depuis_le_debut(self):
        dits, _ = self.suite((SOIR, 0), (SOIR + 3 * 3600, 0))
        self.assertEqual(dits, [None, None])

    def test_la_camera_a_bouge_une_seule_fois(self):
        data = {"releves": [], "rates": m.RATES_CAMERA}
        info = m.a_dire(data, SOIR)
        self.assertEqual(info["cas"], "camera")
        m.marquer(data, info, SOIR)
        self.assertIsNone(m.a_dire(data, SOIR + 60))
        m.ranger(data, releve(SOIR + 3600, 0), SOIR + 3600)            # elle voit de nouveau
        self.assertNotIn("camera", data["dit"])

    def test_les_valeurs_des_phrases(self):
        data = {"releves": [releve(SOIR, 3, {"sol": 2, "bureau": 1}, {"sol": [["bouteille verte", 2]], "bureau": [["stylo", 1]]})],
                "depuis": SOIR - 3 * JOUR}
        v = m.a_dire(data, SOIR)["valeurs"]
        self.assertEqual((v["objets"], v["ou"], v["quoi"], v["Quoi"], v["jours"]),
                         ("3 objets", "par terre", "bouteille verte", "Bouteille verte", "3 jours"))


class Parler(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch("builtins.print"))           # la ligne [MENAGE DIT] est pour la console, pas pour les tests

    def test_phospho_le_dit_une_fois_avec_son_humeur(self):
        m.ecrire({"releves": [releve(SOIR, 7)], "depuis": SOIR})
        texte, humeur, lumieres = m.parler(SOIR + 60, rng=random.Random(1))
        self.assertTrue(texte and "{" not in texte)
        self.assertEqual((humeur, lumieres), ("fatigue", False))
        self.assertIsNone(m.parler(SOIR + 120))
        self.assertFalse(m.a_dire_maintenant(SOIR + 120))

    def test_les_lumieres_en_or_quand_un_vrai_bazar_est_range(self):
        m.ecrire({"releves": [releve(SOIR, 4), releve(SOIR + 3 * 3600, 0)],
                  "dit": {"releve": SOIR, "niveau": 2, "jour": "2026-12-10"}})
        texte, humeur, lumieres = m.parler(SOIR + 3 * 3600 + 60)
        self.assertEqual((humeur, lumieres), ("content", True))

    def test_toutes_les_phrases_existent_et_se_remplissent(self):
        phrases = tomllib.loads((Path(m.__file__).parent / "phospho_menage.toml").read_text(encoding="utf-8"))
        self.assertEqual(set(phrases), set(m.HUMEURS) | set(m.DEMANDE_HUMEURS))
        valeurs = {"n": 3, "objets": "3 objets", "ou": "par terre", "zone": "sol", "quoi": "bouteille",
                   "Quoi": "Bouteille", "jours": "3 jours", "raison": "Valorant est ouvert"}
        for cas, liste in phrases.items():
            self.assertTrue(liste, cas)
            for texte in liste:
                self.assertNotIn("{", texte.format(**valeurs), cas)
                self.assertNotIn("—", texte, cas)                         # pas de tiret long (choix de Hedi)


class Demande(Base):
    """« Phospho, c'est rangé ? » : un relevé tout de suite, la réponse avec son ton."""
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch("builtins.print"))

    def test_la_reponse_selon_le_releve(self):
        bazar = {"releves": [releve(SOIR, 4)], "dit": {"niveau": 2}}
        self.assertEqual(m.reponse_demande(bazar, releve(SOIR + 60, 0), SOIR)[0::2], ("demande_range_gros", True))
        self.assertEqual(m.reponse_demande({"releves": []}, releve(SOIR, 0), SOIR)[0], "demande_range")
        self.assertEqual(m.reponse_demande(bazar, releve(SOIR, 1), SOIR)[0], "demande_mieux")
        self.assertEqual(m.reponse_demande({}, releve(SOIR, 1), SOIR)[0], "demande_leger")
        self.assertEqual(m.reponse_demande({}, releve(SOIR, 4), SOIR)[0], "demande_bazar")
        self.assertEqual(m.reponse_demande({}, releve(SOIR, 7), SOIR)[0], "demande_gros")
        cas, valeurs, _ = m.reponse_demande({}, {"raison": "Valorant est ouvert"}, SOIR)
        self.assertEqual((cas, valeurs["raison"]), ("demande_rate", "Valorant est ouvert"))
        for cas in m.DEMANDE_HUMEURS:
            self.assertIn(m.DEMANDE_HUMEURS[cas][0], ("calme", "excite", "agace"))

    def test_il_regarde_puis_le_dit_avec_son_ton_et_ne_le_redit_pas(self):
        m.ecrire({"releves": [releve(SOIR, 4)], "dit": {"releve": SOIR, "niveau": 2, "jour": "2026-12-10"}})
        dits = []
        with mock.patch.object(m, "releve", return_value=releve(SOIR + 600, 0)), \
                mock.patch.object(m, "_dire_demande", side_effect=lambda *a: dits.append(a)), \
                mock.patch.object(m.time, "time", return_value=SOIR + 600):
            m._demande_fil(random.Random(1))
        texte, cas, lumieres = dits[0]
        self.assertEqual((cas, lumieres), ("demande_range_gros", True))
        self.assertTrue(texte and "{" not in texte)
        self.assertIsNone(m.a_dire(m.lire(), SOIR + 660))                 # la bulle du calme ne le redit pas

    def test_coupe_pas_regle_ou_deja_en_train(self):
        m.REGLAGES.write_text('{"actif": false}', encoding="utf-8")
        m._reglages["cle"] = None
        self.assertEqual(m.demande(), "coupe")
        m.REGLAGES.write_text('{"actif": true}', encoding="utf-8")
        m._reglages["cle"] = None
        self.assertEqual(m.demande(), "pas_regle")
        with mock.patch.object(m, "charger_zones", return_value=[("sol", "le sol", [])]):
            m.REFERENCE_PHOTO.write_bytes(b"x")
            with m._occupe:
                self.assertEqual(m.demande(), "deja")
            with mock.patch.object(m.threading, "Thread") as fil:
                self.assertEqual(m.demande(), "lance")
            fil.return_value.start.assert_called_once()
        m._reglages["cle"] = None


class Voix(Base):
    def test_le_ton_de_sa_voix_suit_le_cas(self):
        self.enterContext(mock.patch("builtins.print"))
        m.ecrire({"releves": [releve(SOIR, 7)], "depuis": SOIR})
        m.parler(SOIR + 60, rng=random.Random(1))
        self.assertEqual(m.voix_du_dernier(), "agace")                 # un gros bazar
        self.assertEqual(set(m.VOIX), set(m.HUMEURS))
        for ton in m.VOIX.values():
            self.assertIn(ton, ("calme", "excite", "agace"))


class Encadre(Base):
    R = {"t": SOIR, "total": 3, "niveau": 2, "duree": 29, "zones": {"sol": 1, "chaise": 1, "canapé": 1, "bureau": 0},
         "objets": {"sol": [["bouteille en verre", 1]], "chaise": [["canettes", 2]], "canapé": [["couverture grise", 1]],
                    "bureau": []}}

    def test_les_lignes_de_l_encadre_menage(self):
        self.assertEqual(m.ligne_releve(self.R), "20:00 · 3 objets en plus · niveau 2 (bazar) · 29 s")
        detail = m.ligne_detail(self.R)
        self.assertEqual(detail.replace("\u00a0", " "), "sol : bouteille en verre · chaise : canettes ×2 · canapé : couverture grise")
        self.assertNotIn(" :", detail)                                # « canapé » et « : » ne sont jamais séparés
        self.assertNotIn(" ×", detail)
        self.assertEqual(m.ligne_detail({"objets": {"sol": []}}), "rien de plus que la photo rangée")
        self.assertEqual(m.ligne_prochain(SOIR + 3 * 3600), "prochain relevé vers 23:00")
        self.assertEqual(m.ligne_prochain(SOIR + 900, "Valorant est ouvert"), "Valorant est ouvert\u00a0: nouvel essai vers 20:15")

    def test_jamais_un_signe_tout_seul_en_debut_de_ligne(self):
        self.assertEqual(m.ligne_dit(SOIR, "Rangé ! On est quittes ? Bon : à demain"),
                         "[MENAGE DIT] 20:00 «\u00a0Rangé\u00a0! On est quittes\u00a0? Bon\u00a0: à demain\u00a0»")

    def test_etiquettes_lues_par_la_console_du_launcher(self):
        import launcher_console
        groupes = {titre: etiquettes for bande in launcher_console._BOX_GROUPS for titre, etiquettes in bande}
        self.assertEqual(groupes["MÉNAGE"], ("MENAGE", "MENAGE DETAIL", "MENAGE PROCHAIN", "MENAGE DIT"))
        self.assertIn("MÉNAGE", launcher_console._STACK_ORDER)
        for ligne in ("[MENAGE] x", "[MENAGE DETAIL] x", "[MENAGE PROCHAIN] x", m.ligne_dit(SOIR, "x")):
            self.assertIn(launcher_console._TAG.match(ligne)[1].upper(), groupes["MÉNAGE"])

    def test_le_cadre_du_terminal_est_droit(self):
        for lignes in (["a"], ["une ligne", "une ligne bien plus longue"], ["x" * 300]):
            largeurs = {len(ligne) for ligne in m.cadre("MÉNAGE", lignes).split("\n")}
            self.assertEqual(len(largeurs), 1, lignes)
        self.assertTrue(m.cadre("MÉNAGE", ["a"]).startswith("┌─ MÉNAGE "))

    def test_ce_que_phospho_dit_va_dans_l_encadre_et_reste_apres_un_redemarrage(self):
        m.ecrire({"releves": [releve(SOIR, 7)], "depuis": SOIR})
        with mock.patch("builtins.print") as ecrit:
            texte, _, _ = m.parler(SOIR + 60, rng=random.Random(1))
        self.assertEqual(ecrit.call_args.args[0], m.ligne_dit(SOIR + 60, texte))
        self.assertEqual(ecrit.call_args.args[0].replace("\u00a0", " "), f"[MENAGE DIT] 20:01 « {texte} »")
        self.assertEqual(m.lire()["dit"]["texte"], texte)


class Chambre(Base):
    def test_le_bazar_de_sa_chambre(self):
        self.assertEqual(m.niveau_chambre(SOIR), 0)
        m.ecrire({"releves": [releve(SOIR, 7)]})
        self.assertEqual(m.niveau_chambre(SOIR + 3600), 3)
        self.assertEqual(m.niveau_chambre(SOIR + m.CHAMBRE_OUBLI + 1), 0)  # sans relevé depuis 2 jours : rangée

    def test_le_fichier_abime_ne_casse_rien(self):
        m.FILE.write_text("{pas du json", encoding="utf-8")
        self.assertEqual(m.niveau_chambre(SOIR), 0)
        self.assertIsNone(m.parler(SOIR))


class Zones(Base):
    def test_zones_de_hedi(self):
        self.assertEqual(m.charger_zones(), [])
        m.ZONES_FICHIER.write_text(json.dumps({"zones": [
            {"nom": "canapé", "precision": "les coussins ne comptent pas", "points": [[0, 0], [1, 0], [1, 1]]},
            {"nom": "x", "points": [[0, 0]]}]}), encoding="utf-8")
        zones = m.charger_zones()
        self.assertEqual(len(zones), 1)
        nom, description, points = zones[0]
        self.assertEqual((nom, points), ("canapé", [(0, 0), (1, 0), (1, 1)]))
        self.assertIn("« canapé »", description)
        self.assertIn("les coussins ne comptent pas", description)


class Reglages(Base):
    """La page de réglages (touche U) : menage_reglages.json, relu quand il change."""

    def regler(self, **valeurs):
        m.REGLAGES.write_text(json.dumps(valeurs), encoding="utf-8")
        m._reglages["cle"] = None                      # le même mtime d'un test à l'autre ne doit pas tromper

    def test_sans_fichier_les_valeurs_de_base(self):
        self.assertEqual(m.reglages(), {"actif": True, "heures": 3, "camera": "2K"})
        self.assertEqual(m.intervalle(), 3 * 3600)

    def test_valeurs_fausses_ou_hors_bornes(self):
        self.regler(actif="non", heures=40, camera="  ")
        self.assertEqual(m.reglages(), {"actif": True, "heures": 12, "camera": "2K"})
        self.regler(heures=0, camera=" UGREEN 2K ")
        self.assertEqual(m.reglages()["heures"], 1)
        self.assertEqual(m.reglages()["camera"], "UGREEN 2K")
        m.REGLAGES.write_text("{pas du json", encoding="utf-8")
        m._reglages["cle"] = None
        self.assertEqual(m.reglages(), m.REGLAGES_DEFAUT)

    def test_intervalle_suit_le_reglage(self):
        self.regler(heures=5)
        self.assertEqual(m.intervalle(), 5 * 3600)
        self.assertEqual(m._prochain(SOIR, SOIR + 60), SOIR + 5 * 3600)
        self.assertEqual(m._prochain(SOIR - 10 * 3600, SOIR), SOIR + 60)       # en retard : tout de suite
        self.assertEqual(m._prochain(0, SOIR, m.PREMIER), SOIR + m.PREMIER)

    def test_coupe_il_ne_dit_rien_et_sa_chambre_est_rangee(self):
        m.ecrire({"releves": [releve(SOIR, 7)]})
        self.regler(actif=False)
        self.assertFalse(m.a_dire_maintenant(SOIR + 60))
        self.assertIsNone(m.parler(SOIR + 60))
        self.assertEqual(m.niveau_chambre(SOIR + 60), 0)
        self.regler(actif=True)
        self.assertTrue(m.a_dire_maintenant(SOIR + 60))
        self.assertEqual(m.niveau_chambre(SOIR + 60), 3)

    def test_la_photo_prend_la_camera_reglee(self):
        self.regler(camera="Salon")
        with mock.patch.object(m.list_cameras, "lister", return_value=[("UGREEN 2K", "id-2k")]):
            with self.assertRaisesRegex(RuntimeError, "« Salon » introuvable"):
                m.prendre_photo(str(self.tmp / "x.jpg"))

    def test_annonce_du_prochain(self):
        with mock.patch("builtins.print") as dit:
            m._annoncer_prochain(SOIR, None, {"actif": False})
            self.assertEqual(m.boucle_etat(), {"prochain": None, "raison": None})
            self.assertIn("coupé dans les réglages", dit.call_args[0][0])
            m._annoncer_prochain(SOIR, "Valorant est ouvert", {"actif": True})
        self.assertEqual(m.boucle_etat(), {"prochain": SOIR, "raison": "Valorant est ouvert"})


class PourClaude(Base):
    """Ce que Claude reçoit quand Hedi parle du ménage (for_prompt)."""
    def test_dernier_releve_en_clair(self):
        data = {"releves": [releve(SOIR - 6 * 3600, 2),
                            releve(SOIR - 3600, 7, {"canapé": 4, "sol": 3},
                                   {"canapé": [["canette de bière", 4]], "sol": [["chaussette", 3]]})],
                "depuis": SOIR - 3 * JOUR}
        m.ecrire(data)
        texte = m.for_prompt(SOIR)
        self.assertIn("à 19:00 (il y a 1 h)", texte)
        self.assertIn("Niveau 3 sur 3 (gros bazar), 7 objets en plus", texte)
        self.assertIn("canapé : canette de bière ×4 · sol : chaussette ×3", texte)
        self.assertIn("depuis 3 jours", texte)
        self.assertIn("il y avait 2 objets : il y en a plus maintenant", texte)
        self.assertNotIn("vieux", texte)
        self.assertIn("vieux", m.for_prompt(SOIR + 2 * JOUR))

    def test_sans_releve_ou_coupe(self):
        self.assertEqual(m.for_prompt(SOIR), "Pas encore de relevé du salon.")
        m.REGLAGES.write_text(json.dumps({"actif": False}), encoding="utf-8")
        self.assertEqual(m.for_prompt(SOIR), "")



class CouchesSurLaCarte(unittest.TestCase):
    """Le modèle du ménage quand la carte n'a pas la place pour tout (14 décembre)."""
    def test_nb_couches(self):
        self.assertIsNone(m.nb_couches(22000))                    # tout tient : Ollama choisit
        self.assertEqual(m.nb_couches(17818), 38)                  # 17,4 Go libres
        self.assertEqual(m.nb_couches(1000), 0)

    def test_decide_au_chargement_puis_garde(self):
        pc = {"gpu": {"vram_used_mb": 6746, "vram_total_mb": 24564}}
        with mock.patch.object(m, "modele_charge", return_value=False), mock.patch.object(m, "_carte", return_value=pc["gpu"]), \
                mock.patch("builtins.print"):
            self.assertEqual(m.couches_gpu(), 38)
        with mock.patch.object(m, "modele_charge", return_value=True), \
                mock.patch.object(m, "_carte", return_value={"vram_used_mb": 24000, "vram_total_mb": 24564}):
            self.assertEqual(m.couches_gpu(), 38)                  # chargé : on ne change rien


if __name__ == "__main__":
    unittest.main()
