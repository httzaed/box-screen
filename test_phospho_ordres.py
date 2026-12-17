"""Les ordres appris (phospho_ordres.py) et les LED à la voix (phospho_leds.py)."""
import json
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import couleurs
import phospho_leds as leds
import phospho_ordres as ordres
import phospho_reponses as rep

T = 1_797_000_000.0


class FaussesLed:
    def __init__(self):
        self.cfg = {"case_color": "magenta", "case_color2": "magenta", "fan_color": "ice", "fan_color2": "violet",
                    "keyboard_color": "red", "keyboard_color2": "violet", "brightness": 0.8,
                    "keyboard_min_brightness": 0.3, "fan_mode": "beat_pulse"}
        self.depart = dict(self.cfg)

    def get_cfg(self):
        return dict(self.cfg)

    def set_cfg(self, **kw):
        self.cfg.update(kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(ordres, "FILE", self.tmp / "ordres.json"))
        self.enterContext(patch.object(leds, "FILE", self.tmp / "leds.json"))
        self.invite = self.enterContext(patch.object(ordres, "_invite", return_value=False))
        ordres.remise_a_zero()
        self.fait = []
        actions = {nom: (lambda ctx, nom=nom: self.fait.append((nom, ctx.text)), champs)
                   for nom, (_, champs) in rep.ACTIONS.items()}
        self.enterContext(patch.object(rep, "ACTIONS", actions))

    def dire(self, texte, t=0, **plus):
        return ordres.entendu(texte, dict, now=T + t, **plus)

    def apprendre(self, phrase="Quand je dis mode montage, ouvre DaVinci et coupe Discord"):
        self.assertIn("Je le garde ?", self.dire(phrase))
        self.assertIn("retenu", self.dire("Oui", 5))


class Apprendre(Base):
    def test_rien_avant_le_oui(self):
        dit = self.dire("Phospho, quand je dis mode montage, ouvre DaVinci et coupe Discord.")
        self.assertIn("« mode montage »", dit)
        self.assertIn("« ouvre DaVinci » et « coupe Discord »", dit)
        self.assertEqual(ordres.charger(), [])
        self.assertIsNone(self.dire("Mode montage", 2))
        self.assertIn("retenu", self.dire("Ouais, vas-y", 5))
        self.assertEqual(ordres.charger()[0]["etapes"], ["ouvre DaVinci", "coupe Discord"])
        self.assertEqual(self.fait, [])

    def test_facons_de_le_dire(self):
        for phrase, nom, faites in (
                ("Quand je dis mode montage tu ouvres DaVinci et tu coupes Discord", "mode montage",
                 ["ouvre DaVinci", "coupe Discord"]),
                ("Apprends ça : quand je te dis soirée chill, mets du Theodora, puis baisse le son", "soirée chill",
                 ["mets du Theodora", "baisse le son"]),
                ("Si je dis au boulot, ouvre Chrome, DaVinci et Discord", "au boulot",
                 ["ouvre Chrome", "ouvre DaVinci", "ouvre Discord"]),
                ("Quand je dis ambiance rouge, mets les LED en rouge et bleu et ouvre Discord", "ambiance rouge",
                 ["mets les LED en rouge et bleu", "ouvre Discord"])):
            with self.subTest(phrase):
                m = ordres.APPRENDS.match(phrase)
                self.assertEqual(ordres.decouper(m.group(1)), (nom, faites, None))

    def test_phrase_coupee_puis_ajout(self):
        self.assertIn("je fais quoi", self.dire("Quand je dis mode montage"))
        self.assertIn("Je le garde ?", self.dire("Ouvre DaVinci", 10))
        self.assertIn("LED", self.dire("Et mets les LED en bleu", 20))
        self.dire("ok", 30)
        self.assertEqual(ordres.charger()[0]["etapes"], ["ouvre DaVinci", "mets les LED en bleu"])

    def test_non_et_trop_tard(self):
        self.dire("Quand je dis mode montage, ouvre DaVinci")
        self.assertIn("rien", self.dire("Non laisse tomber", 5))
        self.assertIsNone(self.dire("Oui", 6))
        self.dire("Quand je dis mode montage, ouvre DaVinci", 10)
        self.assertIsNone(self.dire("Oui", 10 + ordres.ATTENTE + 1))
        self.assertEqual(ordres.charger(), [])

    def test_seulement_ce_qu_il_sait_faire(self):
        for phrase in ("Quand je dis grand ménage, supprime mes fichiers et ouvre DaVinci",
                       "Quand je dis mode hacker, lance le terminal", "Quand je dis mode nuit, ferme Chrome",
                       "Quand je dis le soir venu, ouvre DaVinci et éteins le PC"):
            with self.subTest(phrase):
                ordres.remise_a_zero()
                dit = self.dire(phrase) or ""
                self.assertNotIn("Je le garde ?", dit)
        self.assertEqual(ordres.charger(), [])

    def test_une_condition_n_est_pas_faite_tout_de_suite(self):
        dit = self.dire("Quand il pleut, mets les LED en rose.")
        self.assertIn("rien changé", dit)
        for phrase in ("Si tu peux, mets les LED en rose", "Quand est-ce que Basquiat est mort ?"):
            self.assertIsNone(self.dire(phrase), phrase)
        self.assertEqual(self.fait, [])

    def test_noms_refuses(self):
        for phrase in ("Quand je dis pause, ouvre DaVinci", "Quand je dis bonne nuit, coupe Discord"):
            self.assertIn("déjà", self.dire(phrase))

    def test_une_vraie_phrase_part_au_cerveau(self):
        for phrase in ("Quand je dis que Bolloré est dangereux, tu en penses quoi ?", "Mode avion",
                       "Quand je dis ça les gens rigolent", "Quand je dis Bolo, tu comprends quoi ?", "Oublie le passé", "Oui", "Mets du Theodora"):
            self.assertIsNone(self.dire(phrase), phrase)

    def test_devant_un_invite(self):
        self.apprendre()
        self.invite.return_value = True
        self.assertIn("seul", self.dire("Quand je dis mode fête, coupe Discord", 10))
        self.assertIn("seul", self.dire("Oublie l'ordre mode montage", 10))
        self.assertIn("c'est parti", self.dire("Mode montage", 20))


class Executer(Base):
    def test_lance_dans_l_ordre(self):
        self.apprendre()
        for phrase in ("Mode montage", "Phospho, mode montage s'il te plaît", "Lance le mode montage", "Mode montages."):
            self.fait.clear()
            self.assertEqual(self.dire(phrase, 10), "Mode montage, c'est parti.", phrase)
            self.assertEqual(self.fait, [("ouvrir", "ouvre DaVinci"), ("volume_appli", "coupe Discord")])
        self.assertEqual(ordres.charger()[0]["fois"], 4)
        self.assertIsNone(self.dire("C'est quoi le mode montage de DaVinci ?", 20))

    def test_une_etape_ratee_n_arrete_pas_les_autres(self):
        self.apprendre()
        rep.ACTIONS["ouvrir"] = (lambda ctx: 1 / 0, set())
        dit = self.dire("Mode montage", 10)
        self.assertIn("sauf : « ouvre DaVinci »", dit)
        self.assertEqual(self.fait, [("volume_appli", "coupe Discord")])

    def test_en_partie(self):
        self.apprendre()
        self.assertIn("pas pendant une partie", self.dire("Mode montage", 10, en_partie=True))
        self.assertEqual(self.fait, [("volume_appli", "coupe Discord")])

    def test_fichier_trafique_rien_d_interdit(self):
        ordres.FILE.write_text(json.dumps({"ordres": [{"nom": "mode nuit", "etapes": ["bonne nuit", "cache-toi",
                                                                                      "del C:"]}]}), encoding="utf-8")
        self.assertIn("Raté", self.dire("Mode nuit"))
        self.assertEqual(self.fait, [])

    def test_liste_remplace_oublie(self):
        self.assertIn("Aucun", self.dire("Tu connais quels ordres ?"))
        self.apprendre()
        self.assertIn("remplace", self.dire("Quand je dis mode montage, ouvre Chrome", 10))
        self.dire("oui", 11)
        self.assertEqual(len(ordres.charger()), 1)
        self.assertIn("« mode montage »", self.dire("Quels ordres tu connais ?", 12))
        self.assertIn("ne connais pas", self.dire("Oublie l'ordre mode plage", 13))
        self.assertIn("Oublié", self.dire("Oublie le mode montage", 14))
        self.assertEqual(ordres.charger(), [])


class Automatique(Base):
    def setUp(self):
        super().setUp()
        self.enterContext(patch("phospho_potes.liste", return_value=[{"prenom": "Casse"}, {"prenom": "Théo"}]))
        self.ici, self.regarde, self.recap = [], True, {"match_id": "m0"}
        self.enterContext(patch.object(ordres, "_potes_vus", side_effect=lambda now: (list(self.ici), self.regarde)))
        self.enterContext(patch("phospho_match._lire_valorant", side_effect=lambda: (self.recap, [], "MENUS")))
        self.enterContext(patch("phospho_voice._in_game", return_value=False))
        self.bulle = self.enterContext(patch("phospho_memory.speak"))
        self.minuit = time.mktime((2026, 12, 17, 0, 0, 0, 0, 0, -1))

    def garder(self, phrase, now):
        dit = ordres.entendu(phrase, dict, now=now)
        self.assertIn("Je le garde ?", dit or "", phrase)
        self.assertIn("retenu", ordres.entendu("oui", dict, now=now + 3))
        return dit

    def tours(self, now):
        return [o["nom"] for o in ordres.tour(now)]

    def test_la_phrase_de_hedi(self):
        dit = self.garder("Quand CAS est là, mets les LED et le dashboard en rose.", T)
        self.assertIn("Quand Casse est là", dit)
        self.assertEqual(ordres.charger()[0]["etapes"], ["mets les LED et le dashboard en rose"])
        self.assertEqual(self.tours(T + 10), [])
        self.ici = ["Casse"]
        self.assertEqual(self.tours(T + 20), ["quand Casse est là"])
        self.assertEqual(self.fait, [("leds", "mets les LED et le dashboard en rose")])
        self.bulle.assert_not_called()
        self.assertEqual(self.tours(T + 25), [])
        self.ici = []
        self.tours(T + 200)                                                 # parti aux toilettes
        self.ici = ["Casse"]
        self.assertEqual(self.tours(T + 400), [])

    def test_il_s_en_va(self):
        self.garder("Quand Casse s'en va, remets tout comme avant", T)
        self.ici = ["Casse"]
        self.tours(T + 10)
        self.ici = []
        self.assertEqual(self.tours(T + 10 + ordres.PARTI - 5), [])
        self.assertEqual(self.tours(T + 10 + ordres.PARTI), ["quand Casse s'en va"])
        self.ici = ["Casse"]
        self.tours(T + 5000)
        self.ici, self.regarde = [], False                                  # caméra éteinte : on ne sait pas
        self.assertEqual(self.tours(T + 9000), [])
        self.regarde = True
        self.assertEqual(self.tours(T + 9005), [])

    def test_pote_inconnu(self):
        self.assertIn("connais pas Manon", ordres.entendu("Quand Manon arrive, mets les LED en bleu", dict, now=T))
        self.assertEqual(self.fait, [])

    def test_heures(self):
        for phrase, h, m, une in (("Tous les soirs à 23 heures, éteins les LED", 23, 0, False),
                                  ("À 23h30, éteins les LED", 23, 30, True),
                                  ("Quand il est minuit, éteins les LED", 0, 0, False),
                                  ("Chaque matin à 8 heures et demie, mets du Theodora", 8, 30, False),
                                  ("Ce soir à 11 heures du soir, éteins les LED", 23, 0, True),
                                  ("Tous les jours à 23 heures 15 éteins les LED", 23, 15, False)):
            with self.subTest(phrase):
                nom, faites, rate = ordres.decouper(phrase, nom_max=11)
                moment, _ = ordres.comprendre_moment(nom, self.minuit + 3600)
                self.assertTrue(faites)
                self.assertEqual((moment["h"], moment["m"], "le" in moment), (h, m, une))

    def test_tous_les_soirs(self):
        self.garder("Tous les soirs à 23 heures, éteins les LED", self.minuit + 3600)
        h23 = self.minuit + 23 * 3600
        self.assertEqual(self.tours(h23 - 5), [])
        self.assertEqual(len(self.tours(h23 + 2)), 1)
        self.assertEqual(self.tours(h23 + 7), [])
        self.assertEqual(len(self.tours(h23 + 86400 + 300)), 1)             # launcher relancé à 23 h 05
        self.assertEqual(self.tours(h23 + 2 * 86400 + 3600), [])            # minuit : trop tard
        self.bulle.assert_called()

    def test_appris_apres_l_heure_pas_tout_de_suite(self):
        h23 = self.minuit + 23 * 3600
        self.garder("Tous les soirs à 23 heures, éteins les LED", h23 + 60)
        self.assertEqual(self.tours(h23 + 120), [])

    def test_une_seule_fois(self):
        self.assertIn("une seule fois", self.garder("À 23 heures, éteins les LED", self.minuit + 3600).lower())
        self.assertEqual(len(self.tours(self.minuit + 23 * 3600)), 1)
        self.assertEqual(ordres.charger(), [])

    def test_match(self):
        self.garder("Quand je gagne, mets les LED en or", T)
        self.tours(T + 10)                                                  # m0 : déjà là au démarrage
        debut = datetime.fromtimestamp(T - 1800, timezone.utc).isoformat()
        self.recap = {"match_id": "m1", "result": "loss", "mode": "Compétition", "started_at": debut, "duration_s": 1800}
        self.assertEqual(self.tours(T + 20), [])
        self.recap = {**self.recap, "match_id": "m2", "result": "win"}
        self.assertEqual(self.tours(T + 30), ["quand tu gagnes"])
        self.assertEqual(self.tours(T + 35), [])
        self.recap = {**self.recap, "match_id": "m3"}
        self.assertEqual(self.tours(T + 7200), [])                          # vieux match

    def test_en_deux_fois_et_oublier(self):
        self.assertIn("je fais quoi", ordres.entendu("Quand Théo est là", dict, now=T))
        self.assertIn("Quand Théo est là", ordres.entendu("Mets les LED en bleu", dict, now=T + 5))
        ordres.entendu("oui", dict, now=T + 8)
        self.assertEqual(ordres.charger()[0]["moment"]["qui"], "Théo")
        self.assertIn("Théo", ordres.entendu("Tu connais quels ordres ?", dict, now=T + 9))
        self.assertIn("Oublié", ordres.entendu("Oublie l'ordre de Théo", dict, now=T + 10))
        self.assertEqual(ordres.charger(), [])

    def test_vraies_questions(self):
        for q in ("Quand je perds, tu penses quoi de mon jeu ?", "Quand est-ce que Théo arrive ?", "Si je gagne je suis content",
                  "Tous les soirs je joue à Valorant", "Demain je vais à Paris", "Quand Casse est là, on rigole bien"):
            self.assertIsNone(ordres.entendu(q, dict, now=T), q)


class Leds(Base):
    def setUp(self):
        super().setUp()
        self.led = FaussesLed()
        self.enterContext(patch.object(couleurs, "CONFIG", self.tmp / "dashboard.json"))

    def test_dashboard(self):
        self.assertEqual(self.regler("Mets le dashboard en rose"), (True, "Dashboard en rose."))
        self.assertEqual((couleurs.couleur(), self.led.cfg), ("rose", self.led.depart))
        self.assertEqual(self.regler("Mets les LED et le dashboard en bleu")[1], "LED en bleu. Dashboard en bleu.")
        self.assertEqual((couleurs.couleur(), self.led.cfg["fan_color"]), ("bleu", "blue"))
        self.assertEqual(self.regler("Remets les LED comme avant")[1], "LED comme avant.")
        self.assertEqual((couleurs.couleur(), self.led.cfg), ("bleu", self.led.depart))
        self.regler("Mets le dashboard et les LED en rouge")
        self.assertEqual(self.regler("Remets tout comme avant")[1], "LED comme avant. Dashboard comme avant.")
        self.assertEqual((couleurs.couleur(), self.led.cfg), ("vert", self.led.depart))
        self.assertFalse(self.regler("Remets tout comme avant")[0])
        for mot, (nom, _) in leds.COULEURS.items():
            self.assertIn(leds.PALETTES[nom], dict(couleurs.COULEURS), mot)

    def regler(self, texte):
        self.assertEqual((rep.match(texte) or {}).get("nom"), "leds", texte)
        return leds.regler(texte, self.led)

    def test_couleurs_et_retour(self):
        self.assertEqual(self.regler("Mets les LED en blanc"), (True, "LED en blanc."))
        self.assertEqual({self.led.cfg[k] for k in leds.CHAMPS[:6]}, {"white"})
        self.assertEqual(self.led.cfg["fan_mode"], "beat_pulse")
        self.assertEqual(self.regler("Mets les LED en rouge et bleu à 50 %")[1], "LED en rouge et bleu à 50 %.")
        self.assertEqual((self.led.cfg["case_color"], self.led.cfg["case_color2"], self.led.cfg["brightness"]),
                         ("red", "blue", 0.5))
        self.assertEqual(self.regler("Remets les LED comme avant")[1], "LED comme avant.")
        self.assertEqual(self.led.cfg, self.led.depart)
        self.assertFalse(self.regler("Remets les LED comme avant")[0])

    def test_eteindre_et_rallumer(self):
        self.regler("Éteins les LED")
        self.assertEqual((self.led.cfg["brightness"], self.led.cfg["keyboard_min_brightness"]), (0, 0))
        self.regler("Rallume les LED")
        self.assertEqual(self.led.cfg, self.led.depart)
        self.regler("Éteins les LED")
        self.regler("Mets les LED en blanc chaud")
        self.assertEqual((self.led.cfg["brightness"], self.led.cfg["fan_color"]), (0.8, "warm_white"))

    def test_couleur_inconnue(self):
        self.assertEqual(self.regler("Mets les LED en kaki"), (False, leds.AIDE))
        self.assertEqual(self.led.cfg, self.led.depart)


if __name__ == "__main__":
    unittest.main()
