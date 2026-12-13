import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import gpu_led


def mode(nom, color_mode="NONE", cmin=None, cmax=None, speed=None, brightness=None):
    return NS(name=nom, color_mode=NS(name=color_mode), colors_min=cmin, colors_max=cmax,
              speed=speed, speed_min=0, speed_max=4, brightness=brightness,
              brightness_min=0, brightness_max=255, colors=[])


class TestGpuLed(unittest.TestCase):
    def setUp(self):
        self._dossier = tempfile.TemporaryDirectory()
        self._vrai = gpu_led.JOURNAL
        gpu_led.JOURNAL = Path(self._dossier.name) / "gpu_led_log.jsonl"

    def tearDown(self):
        gpu_led.JOURNAL = self._vrai
        self._dossier.cleanup()

    def lignes(self):
        return [json.loads(l) for l in gpu_led.JOURNAL.read_text(encoding="utf-8").splitlines()]

    def test_trouve_la_carte_par_le_nom(self):
        devs = [NS(name="Logitech G915", type=5), NS(name="MSI GeForce RTX 4090 Suprim 24G", type=99)]
        self.assertEqual(gpu_led.trouver_carte(devs).name, "MSI GeForce RTX 4090 Suprim 24G")

    def test_pas_de_carte(self):
        self.assertIsNone(gpu_led.trouver_carte([NS(name="TUF B550", type=0)]))

    def test_mode_fixe(self):
        carte = NS(modes=[mode("Off"), mode("Static", "MODE_SPECIFIC", 1, 1)])
        self.assertEqual(gpu_led.mode_fixe(carte).name, "Static")
        carte = NS(modes=[mode("Direct", "PER_LED"), mode("Static")])
        self.assertEqual(gpu_led.mode_fixe(carte).name, "Direct")

    def test_mode_proche(self):
        # les vrais modes de la 4090 Suprim de Hedi (13 décembre)
        noms = ["Off", "Direct", "Rainbow Wave", "Magic", "Color Cycle", "Wave", "Fade In",
                "Breathing", "Flashing", "Double Flashing"]
        carte = NS(modes=[mode(n) for n in noms])
        self.assertEqual(gpu_led.mode_proche(carte, "rainbow").name, "Rainbow Wave")
        self.assertEqual(gpu_led.mode_proche(carte, "wave").name, "Wave")
        self.assertEqual(gpu_led.mode_proche(carte, "flash").name, "Flashing")
        self.assertEqual(gpu_led.mode_proche(carte, "double").name, "Double Flashing")
        self.assertIsNone(gpu_led.mode_proche(carte, "a"))      # plusieurs : rien
        self.assertEqual(gpu_led.mode_fixe(carte).name, "Direct")

    def test_echelle(self):
        self.assertEqual(gpu_led.echelle(0, 0, 4), 0)
        self.assertEqual(gpu_led.echelle(100, 0, 4), 4)
        self.assertEqual(gpu_led.echelle(50, 4, 0), 2)     # bornes inversées
        self.assertEqual(gpu_led.echelle(150, 0, 255), 255)
        self.assertIsNone(gpu_led.echelle(50, None, 4))

    def test_lire_couleur(self):
        self.assertEqual(gpu_led.lire_couleur("red"), (255, 0, 0))
        self.assertEqual(gpu_led.lire_couleur("#00ff14"), (0, 255, 20))
        with self.assertRaises(ValueError):
            gpu_led.lire_couleur("rouge vif")

    def test_couleurs_du_mode(self):
        # Breathing de la vraie carte : 1 à 2 couleurs. Toujours les deux cases remplies (le jaune du 13 décembre)
        m = mode("Breathing", "MODE_SPECIFIC", 1, 2)
        self.assertEqual(gpu_led.couleurs_du_mode(m, ["a"]), ["a", "a"])
        self.assertEqual(gpu_led.couleurs_du_mode(m, ["a", "b", "c"]), ["a", "b"])
        wave = mode("Wave", "MODE_SPECIFIC", 1, 3)
        self.assertEqual(gpu_led.couleurs_du_mode(wave, ["a", "b"]), ["a", "b", "a"])

    def test_sorte_couleur(self):
        self.assertEqual(gpu_led.sorte_couleur(mode("x", "PER_LED")), "led")
        self.assertEqual(gpu_led.sorte_couleur(mode("x", "MODE_SPECIFIC")), "mode")
        self.assertEqual(gpu_led.sorte_couleur(mode("x", "RANDOM")), "aucune")

    def test_appliquer_couleurs_du_mode(self):
        poses = []
        carte = NS(set_mode=lambda m, save=False: poses.append((m.name, save)),
                   set_color=lambda c: poses.append("led"), save_mode=lambda: None)
        m = mode("Breathing", "MODE_SPECIFIC", 1, 1, speed=1, brightness=100)
        gpu_led.appliquer(carte, m, [(255, 0, 0)], vitesse=100, lumiere=0, garder=True)
        self.assertEqual(poses, [("Breathing", True)])
        self.assertEqual(m.speed, 4)
        self.assertEqual(m.brightness, 0)
        self.assertEqual(len(m.colors), 1)

    def test_appliquer_couleur_par_led(self):
        poses = []
        carte = NS(set_mode=lambda m, save=False: poses.append("mode"),
                   set_color=lambda c: poses.append("led"), save_mode=lambda: poses.append("garde"))
        gpu_led.appliquer(carte, mode("Direct", "PER_LED"), [(0, 255, 20)])
        self.assertEqual(poses, ["mode", "led"])

    def test_pour_cent(self):
        self.assertEqual(gpu_led.pour_cent(2, 0, 4), 50)
        self.assertEqual(gpu_led.pour_cent(4, 4, 0), 0)
        self.assertIsNone(gpu_led.pour_cent(None, 0, 4))
        self.assertIsNone(gpu_led.pour_cent(1, 3, 3))

    def test_decrire(self):
        from openrgb.utils import RGBColor
        m = mode("Breathing", "MODE_SPECIFIC", 1, 2, speed=2, brightness=255)
        m.colors = [RGBColor(255, 0, 0)]
        carte = NS(name="MSI 4090", active_mode=1, colors=[],
                   modes=[mode("Off"), m, mode("Direct", "PER_LED")])
        d = gpu_led.decrire(carte)
        self.assertEqual(d["nom"], "MSI 4090")
        self.assertEqual([x["couleurs"] for x in d["modes"]], [0, 2, 1])
        self.assertEqual(d["modes"][1]["crans_vitesse"], 5)        # mode() de test : vitesse 0 à 4
        self.assertEqual(d["modes"][0]["crans_lumiere"], 256)
        self.assertEqual(d["actif"], {"nom": "Breathing", "couleurs": ["#ff0000"], "vitesse": 50, "lumiere": 100})

    def test_lire_commande(self):
        modes = [{"nom": "Static"}, {"nom": "Rainbow"}]
        c = gpu_led.lire_commande({"mode": "static", "couleurs": ["#00ff14"], "vitesse": 40}, modes)
        self.assertEqual(c, {"mode": "static", "couleurs": [(0, 255, 20)], "garder": False,
                             "vitesse": 40, "lumiere": None})
        for mauvais in ({"mode": "Feu"}, {"mode": "Static", "vitesse": 140},
                        {"mode": "Static", "lumiere": True}, {"mode": "Static", "couleurs": ["rouge"]},
                        {"mode": "Static", "couleurs": "red"}, []):
            with self.assertRaises(ValueError):
                gpu_led.lire_commande(mauvais, modes)

    def test_regler_refuse_sans_carte(self):
        gpu_led._fil = object()            # pas de vrai fil pendant le test
        gpu_led._etat.update(etat="absente", message="pas vue")
        with self.assertRaises(ValueError):
            gpu_led.regler({"mode": "Static"})

    def test_regler_garde_le_dernier(self):
        gpu_led._fil = object()
        gpu_led._etat.update(etat="prete", message="", modes=[{"nom": "Static"}], occupe=False)
        gpu_led.regler({"mode": "Static", "couleurs": ["red"]})
        r = gpu_led.regler({"mode": "Static", "couleurs": ["blue"]})
        self.assertTrue(r["occupe"])
        self.assertEqual(gpu_led._commande["couleurs"], [(0, 80, 255)])
        gpu_led._commande = None

    def test_journal_envoi_et_reponse(self):
        from openrgb.utils import RGBColor
        m = mode("Breathing", "MODE_SPECIFIC", 1, 1, speed=1, brightness=100)
        carte = NS(modes=[m], active_mode=0, colors=[RGBColor(255, 200, 0)] * 3, zones=[NS(name="GPU")],
                   set_mode=lambda m, save=False: None, set_color=lambda c: None, save_mode=lambda: None,
                   update=lambda: None)
        gpu_led.appliquer(carte, m, [(180, 0, 255)], origine="dashboard")
        quoi = [l["quoi"] for l in self.lignes()]
        self.assertEqual(quoi, ["envoi", "apres", "apres_05s"])
        envoi, apres = self.lignes()[0], self.lignes()[1]
        self.assertEqual(envoi["couleurs"], ["#b400ff"])
        self.assertEqual(envoi["envoye"]["couleurs"], ["#b400ff"])
        self.assertEqual(envoi["origine"], "dashboard")
        self.assertEqual(apres["leds"], ["#ffc800"])        # la carte dit jaune : ça se voit
        self.assertEqual(apres["actif"]["nom"], "Breathing")

    def test_journal_page_refus(self):
        gpu_led._fil = object()
        gpu_led._etat.update(etat="prete", message="", modes=[{"nom": "Static"}], occupe=False)
        with self.assertRaises(ValueError):
            gpu_led.regler({"mode": "Feu"})
        self.assertEqual(self.lignes()[0]["quoi"], "page_refus")

    def test_journal_tourne(self):
        gpu_led.JOURNAL.write_text("x" * 20, encoding="utf-8")
        vieux, gpu_led.JOURNAL_MAX = gpu_led.JOURNAL_MAX, 10
        try:
            gpu_led.journal("essai")
        finally:
            gpu_led.JOURNAL_MAX = vieux
        self.assertTrue(gpu_led.JOURNAL.with_name("gpu_led_log.jsonl.1").exists())
        self.assertEqual(self.lignes()[0]["quoi"], "essai")

    def test_tester(self):
        envois = []
        modes = [mode("Direct", "PER_LED"), mode("Breathing", "MODE_SPECIFIC", 1, 2, speed=1, brightness=5)]
        carte = NS(name="MSI", modes=modes, active_mode=0, colors=[], zones=[],
                   set_mode=lambda m, save=False: envois.append(m.name), set_color=lambda c: envois.append("led"),
                   save_mode=lambda: None, update=lambda: None)
        vrai_sleep, gpu_led.time.sleep = gpu_led.time.sleep, lambda s: None
        try:
            gpu_led.tester(carte, pause=0)
        finally:
            gpu_led.time.sleep = vrai_sleep
        self.assertEqual(envois, ["Direct", "led"] * 4 + ["Breathing"] * 2)
        etapes = [l for l in self.lignes() if l["quoi"] == "test_etape"]
        self.assertEqual([e["n"] for e in etapes], [1, 2, 3, 4, 5, 6])   # Flashing et Meteor absents : sautés

    def test_mauvaise_couleur_sans_connexion(self):
        self.assertEqual(gpu_led.main(["couleur", "pas-une-couleur"]), 1)


if __name__ == "__main__":
    unittest.main()
