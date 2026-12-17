"""La page de réglages (reglages.py) : chaque réglage lu et changé par le module qui le possède.
Lancer : python3 -m unittest test_reglages
Les modules (voix, cerveau, LED) sont remplacés par des faux ; les yeux et le ménage gardent leur vrai code
de lecture, sur des fichiers temporaires."""
import json
import struct
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import menage
import phospho_vue
import reglages as rg


class FausseVoix:
    def __init__(self):
        self.settings = {"enabled": True, "spoken": True, "radio": True, "hidden": False, "volume": 0.65,
                         "voice": "fr_FR-tom-medium", "wake": True, "wake_seuil": 0.0, "lipsync_ms": 60,
                         "suite": True, "suite_s": 6}
        self.recu = []

    def configure(self, body):
        for k, v in body.items():                     # mêmes refus que phospho_voice.configure
            if k not in self.settings or (type(v) is not type(self.settings[k]) and k not in ("volume", "wake_seuil")):
                raise ValueError("Réglage vocal inconnu")
        self.recu.append(body)
        self.settings.update(body)

    def status(self):
        return {**self.settings, "wake_listening": True, "wake_model": True, "wake_error": "",
                "wakes_today": 3, "false_wakes_today": 1}


class FauxCerveau:
    CLAUDE_PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0),
                     "claude-opus-5-5": (4.0, 20.0)}

    def __init__(self):
        self.s = {"enabled": True, "models": ["qwen3.5:9b", "gemma3:4b"], "claude": True,
                  "claude_key": "sk-ant-secret", "claude_model": "claude-sonnet-5-5", "claude_daily": 300,
                  "claude_outils": True, "carnet": True, "internet": False, "internet_max": 20}
        self.recu = []

    def settings(self):
        return dict(self.s)

    def configure(self, body):
        self.recu.append(body)
        if "model" in body:
            self.s["models"] = [body["model"]] + [m for m in self.s["models"] if m != body["model"]]
        self.s.update({k: v for k, v in body.items() if k != "model"})

    def available(self):
        return True

    def status(self):
        return {"enabled": self.s["enabled"], "cerveau": "claude", "model": "claude-sonnet-5-5",
                "claude": {"cle": True, "pret": True, "modele": self.s["claude_model"], "appels": 12,
                           "limite": self.s["claude_daily"], "entree": 100_000, "sortie": 20_000, "erreur": ""}}


class FaussesLed:
    def __init__(self):
        self.cfg = {"keyboard_enabled": True, "win_flames": True, "case_length": 1.0}
        self.recu = []

    def get_cfg(self):
        return dict(self.cfg)

    def set_cfg(self, **kw):
        self.recu.append(kw)
        self.cfg.update(kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.voix, self.cerveau, self.led = FausseVoix(), FauxCerveau(), FaussesLed()
        self.enterContext(mock.patch.object(phospho_vue, "CONFIG", self.tmp / "phospho_vue.json"))
        phospho_vue._cfg_cache[:] = [None, dict(phospho_vue.DEFAUTS)]
        self.enterContext(mock.patch.object(menage, "REGLAGES", self.tmp / "menage_reglages.json"))
        self.enterContext(mock.patch.object(menage, "FILE", self.tmp / "menage.json"))
        menage._reglages["cle"] = None
        self.enterContext(mock.patch.object(rg, "VISAGE", self.tmp / "mon_visage.npy"))
        vrai = rg._module
        faux = {"voix": self.voix, "cerveau": self.cerveau, "led": self.led}
        self.enterContext(mock.patch.object(rg, "_module", side_effect=lambda n: faux.get(n) or vrai(n)))

    def valeur(self, cle, etat=None):
        etat = etat or rg.etat()
        return next(r for r in etat["reglages"] if r["cle"] == cle)


class Catalogue(unittest.TestCase):
    def test_chaque_reglage_a_sa_partie_et_ce_qu_il_faut(self):
        parties = {p[0] for p in rg.PARTIES}
        self.assertEqual(len(rg.PAR_CLE), len(rg.REGLAGES))
        for r in rg.REGLAGES:
            self.assertIn(r["partie"], parties, r["cle"])
            self.assertIn(r["sorte"], ("oui_non", "nombre", "choix", "texte"), r["cle"])
            self.assertNotIn("—", r["nom"] + r["aide"], r["cle"])
            if r["sorte"] == "nombre":
                self.assertLess(r["mini"], r["maxi"], r["cle"])
        self.assertEqual({r["partie"] for r in rg.REGLAGES}, parties)

    def test_aucune_cle_secrete_dans_le_catalogue(self):
        self.assertFalse([r for r in rg.REGLAGES if r["champ"].endswith("key") or "workspace" in r["champ"]])


class Lire(Base):
    def test_valeurs_lues_dans_chaque_module(self):
        e = rg.etat()
        self.assertEqual([p["id"] for p in e["parties"]], ["dashboard", "voix", "reveil", "cerveau", "led", "yeux", "menage"])
        self.assertEqual(self.valeur("voix.volume", e)["valeur"], 0.65)
        self.assertEqual(self.valeur("reveil.wake_seuil", e)["valeur"], 0.0)
        self.assertEqual(self.valeur("cerveau.ollama", e)["valeur"], "qwen3.5:9b")
        self.assertEqual(self.valeur("cerveau.claude_daily", e)["valeur"], 300)
        self.assertEqual(self.valeur("led.win_flames", e)["valeur"], True)
        self.assertEqual(self.valeur("yeux.seuil", e)["valeur"], 0.6)
        self.assertEqual(self.valeur("yeux.camera", e)["valeur"], "4K")
        self.assertEqual(self.valeur("menage.heures", e)["valeur"], 3)
        self.assertEqual(self.valeur("menage.camera", e)["valeur"], "2K")

    def test_la_cle_de_claude_ne_sort_jamais(self):
        texte = json.dumps(rg.etat(), ensure_ascii=False)
        self.assertNotIn("sk-ant-secret", texte)
        self.assertNotIn("claude_key", texte)
        self.assertNotIn("src", self.valeur("voix.volume"))          # le plan interne reste au serveur

    def test_choix(self):
        e = rg.etat()
        self.assertEqual(self.valeur("cerveau.claude_model", e)["choix"],
                         [["claude-haiku-5-5", "Haiku 5.5"], ["claude-sonnet-5-5", "Sonnet 5.5"],
                          ["claude-opus-5-5", "Opus 5.5"]])
        self.assertEqual(self.valeur("reveil.wake_seuil", e)["choix"][:3], [[0.0, "auto"], [0.4, "0,40"], [0.45, "0,45"]])
        self.voix.settings["wake_seuil"] = 0.37                     # réglé à la main : on ne le perd pas
        self.assertIn([0.37, "0.37"], self.valeur("reveil.wake_seuil")["choix"])

    def test_un_module_qui_plante_ne_casse_pas_la_page(self):
        self.led.get_cfg = mock.Mock(side_effect=OSError)
        e = rg.etat()
        self.assertEqual(self.valeur("led.win_flames", e)["indispo"], "OSError")
        self.assertEqual(self.valeur("voix.volume", e)["valeur"], 0.65)


class Changer(Base):
    def test_voix_par_son_module_avec_le_bon_type(self):
        rg.changer("voix.lipsync_ms", 120.0)
        rg.changer("reveil.suite_s", 9)
        rg.changer("voix.volume", 0.72)
        rg.changer("reveil.wake_seuil", 0.55)
        self.assertEqual(self.voix.recu, [{"lipsync_ms": 120}, {"suite_s": 9}, {"volume": 0.7}, {"wake_seuil": 0.55}])
        self.assertIs(type(self.voix.settings["lipsync_ms"]), int)

    def test_cerveau(self):
        rg.changer("cerveau.claude_model", "claude-haiku-5-5")
        rg.changer("cerveau.claude_daily", 110)
        rg.changer("cerveau.ollama", "gemma3:4b")
        self.assertEqual(self.cerveau.recu, [{"claude_model": "claude-haiku-5-5"}, {"claude_daily": 100},
                                             {"model": "gemma3:4b"}])
        with self.assertRaises(ValueError):
            rg.changer("cerveau.ollama", "llama-inconnu")

    def test_led(self):
        e = rg.changer("led.win_flames", False)
        self.assertEqual(self.led.recu, [{"win_flames": False}])
        self.assertFalse(self.valeur("led.win_flames", e)["valeur"])

    def test_yeux_dans_phospho_vue_json_sans_perdre_le_reste(self):
        phospho_vue.CONFIG.write_text(json.dumps({"decor": "des plantes", "camera": "4K"}), encoding="utf-8")
        rg.changer("yeux.seuil", 0.7)
        rg.changer("yeux.camera", " UGREEN 4K ")
        data = json.loads(phospho_vue.CONFIG.read_text(encoding="utf-8"))
        self.assertEqual(data, {"decor": "des plantes", "camera": "UGREEN 4K", "seuil": 0.7})
        phospho_vue._cfg_cache[0] = None                                # même mtime possible dans le test
        self.assertEqual(phospho_vue.reglages()["seuil"], 0.7)

    def test_menage_dans_son_fichier_relu_par_menage(self):
        rg.changer("menage.heures", 6)
        rg.changer("menage.actif", False)
        menage._reglages["cle"] = None
        self.assertEqual(menage.reglages(), {"actif": False, "heures": 6, "camera": "2K"})
        self.assertIn("Coupé : pas de photo du salon.", rg.etat()["infos"]["menage"])

    def test_refus(self):
        for cle, valeur in [("inconnu", 1), (None, 1), ("voix.spoken", "oui"), ("voix.volume", 2),
                            ("voix.volume", True), ("voix.volume", "0.5"), ("voix.volume", float("nan")),
                            ("voix.voice", "fr_FR-autre"), ("yeux.camera", ""), ("yeux.camera", "a/b"),
                            ("yeux.camera", "x" * 41), ("menage.heures", 13), ("menage.heures", 0)]:
            with self.assertRaises(ValueError, msg=(cle, valeur)):
                rg.changer(cle, valeur)
        self.assertEqual(self.voix.recu, [])
        self.assertFalse(phospho_vue.CONFIG.exists())
        self.assertFalse(menage.REGLAGES.exists())

    def test_nombre_arrondi_au_pas_et_borne(self):
        r = rg.PAR_CLE["yeux.decalage"]
        self.assertEqual(rg.valider(r, -0.33), -0.35)
        self.assertEqual(rg.valider(r, 1), 1.0)
        self.assertEqual(rg.valider(rg.PAR_CLE["led.case_length"], 0.12), 0.1)
        self.assertEqual(rg.valider(rg.PAR_CLE["menage.heures"], 4.4), 4)


class EssaiVoix(Base):
    def test_il_dit_une_phrase_avec_sa_voix(self):
        self.voix.announce = mock.Mock(return_value=True)
        d = rg.essayer_voix(rng=SimpleNamespace(choice=lambda x: x[0]))
        self.assertEqual(d, {"ok": True, "phrase": rg.ESSAIS_VOIX[0]})
        self.voix.announce.assert_called_once_with(rg.ESSAIS_VOIX[0])
        for phrase in rg.ESSAIS_VOIX:
            self.assertTrue(phrase.endswith("?") and "Hedi" in phrase)       # ses tics, voulus par Hedi

    def test_muet_ou_en_partie(self):
        self.voix.announce = mock.Mock(return_value=False)
        self.assertFalse(rg.essayer_voix()["ok"])
        self.voix.settings["spoken"] = False
        self.assertIn("coupée", rg.essayer_voix()["erreur"])


class Infos(Base):
    def test_lignes_du_moment(self):
        i = rg.etat()["infos"]
        self.assertEqual(i["reveil"], ["Micro ouvert, il attend « Phospho ».", "Aujourd'hui : 3 réveils, 1 faux."])
        self.assertIn("Il pense avec Claude.", i["cerveau"])
        self.assertIn("Claude aujourd'hui : 12 appels sur 300, environ 0,40 $.", i["cerveau"])
        self.assertIn("Regard éteint : touche O pour l'allumer.", i["yeux"])
        self.assertIn("Ton visage n'est pas enregistré (vue_visage.py).", i["yeux"])
        self.assertEqual(i["menage"][0], "Pas encore de relevé.")

    def test_images_du_visage_comptees_sans_numpy(self):
        tete = "{'descr': '<f4', 'fortran_order': False, 'shape': (42, 128), }"
        tete += " " * (64 - 10 - len(tete) - 1) + "\n"
        rg.VISAGE.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(tete)) + tete.encode() + b"\0" * 64)
        self.assertEqual(rg.visages(), 42)
        self.assertIn("Ton visage : 42 images enregistrées.", rg.etat()["infos"]["yeux"])
        rg.VISAGE.write_bytes(b"pas un npy")
        self.assertEqual(rg.visages(), 0)

    def test_carte_graphique_dans_la_partie_led(self):
        base = {"defaut": 480.0, "conseil": 384, "max_w": 199, "max_t": time.mktime((2026, 12, 14, 14, 32, 0, 0, 0, -1))}
        with mock.patch("pc_health.resume_carte", return_value={**base, "limite": 480.0, "limite_ok": False}):
            lignes = rg.etat()["infos"]["led"]
        self.assertIn("Carte graphique : limite à 480 W, trop haute. Baisse-la à 384 W (80 % de 480).", lignes)
        self.assertIn("Plus haut aujourd'hui : 199 W, à 14 h 32.", lignes)
        with mock.patch("pc_health.resume_carte", return_value={**base, "limite": 384.0, "limite_ok": True}):
            self.assertIn("Carte graphique : limite à 384 W, c'est bon (80 % de 480 : 384 W).",
                          rg.etat()["infos"]["led"])
        with mock.patch("pc_health.resume_carte", return_value=None):
            self.assertIn("Carte graphique : pas de mesure pour l'instant.", rg.etat()["infos"]["led"])
        for ligne in lignes:
            self.assertNotIn("—", ligne)

    def test_une_partie_qui_plante_n_a_pas_de_ligne(self):
        self.voix.status = mock.Mock(side_effect=RuntimeError)
        self.assertEqual(rg.etat()["infos"]["reveil"], [])


if __name__ == "__main__":
    unittest.main()
