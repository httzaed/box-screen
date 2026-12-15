"""La musique baisse quand Phospho parle (phospho_sourdine.py). Jamais le vrai mixeur de Windows ici."""
import unittest
from unittest import mock

import phospho_sourdine as ps


class FauxMixeur:
    def __init__(self, volumes):
        self.volumes = dict(volumes)
        self.reglages = []

    def lister(self):
        return dict(self.volumes)

    def regler(self, cle, volume):
        self.volumes[cle] = volume
        self.reglages.append((cle, volume))


class Sourdine(unittest.TestCase):
    def test_baisse_pendant_qu_il_parle_puis_remet(self):
        m = FauxMixeur({"chrome.exe:10": 0.8, "spotify.exe:22": 0.5})
        s = ps.Sourdine(m)
        self.assertTrue(s.maj(True, True, 0.0))
        self.assertEqual(m.volumes, {"chrome.exe:10": 0.24, "spotify.exe:22": 0.15})
        self.assertFalse(s.maj(True, True, 0.2))                    # déjà baissé : rien de plus
        self.assertFalse(s.maj(False, True, 1.0))                   # fin : on attend un peu
        self.assertFalse(s.maj(True, True, 1.3))                    # la fenêtre de réponse : toujours bas
        self.assertFalse(s.maj(False, True, 2.0))
        self.assertTrue(s.maj(False, True, 2.0 + ps.RETOUR + 0.01))
        self.assertEqual(m.volumes, {"chrome.exe:10": 0.8, "spotify.exe:22": 0.5})
        self.assertEqual(s.baisse, {})

    def test_rien_sans_musique(self):
        m = FauxMixeur({"chrome.exe:10": 0.8})
        s = ps.Sourdine(m)
        self.assertFalse(s.maj(True, False, 0.0))
        self.assertEqual(m.reglages, [])

    def test_si_hedi_touche_au_volume_on_ne_le_remet_pas(self):
        m = FauxMixeur({"chrome.exe:10": 0.8, "msedge.exe:4": 0.6})
        s = ps.Sourdine(m)
        s.maj(True, True, 0.0)
        m.volumes["chrome.exe:10"] = 0.5                            # Hedi remonte pendant qu'il parle
        del m.volumes["msedge.exe:4"]                               # Edge fermé entre-temps
        s.maj(False, True, 1.0)
        s.maj(False, True, 1.0 + ps.RETOUR + 0.01)
        self.assertEqual(m.volumes, {"chrome.exe:10": 0.5})

    def test_un_lecteur_deja_tres_bas_n_est_pas_touche(self):
        m = FauxMixeur({"chrome.exe:10": 0.01})
        s = ps.Sourdine(m)
        self.assertFalse(s.maj(True, True, 0.0))
        self.assertEqual(m.reglages, [])

    def test_niveau_reglable(self):
        m = FauxMixeur({"chrome.exe:10": 1.0})
        ps.Sourdine(m, niveau=0.5).maj(True, True, 0.0)
        self.assertEqual(m.volumes["chrome.exe:10"], 0.5)

    def test_reprise_apres_un_plantage(self):
        m = FauxMixeur({"chrome.exe:10": 0.24})
        s = ps.Sourdine(m, {"chrome.exe:10": [0.8, 0.24]})
        s.remettre()
        self.assertEqual(m.volumes["chrome.exe:10"], 0.8)


class Dashboard(unittest.TestCase):
    def test_le_chrome_du_dashboard_n_est_jamais_baisse(self):
        parent = mock.Mock()
        parent.cmdline.return_value = ["chrome.exe", r"--user-data-dir=C:\Users\tour\box-screen\.phosphor-profile"]
        audio = mock.Mock()
        audio.cmdline.return_value = ["chrome.exe", "--type=utility"]
        audio.parent.return_value = parent
        self.assertTrue(ps._du_dashboard(audio))
        autre = mock.Mock()
        autre.cmdline.return_value = ["chrome.exe", "--type=utility"]
        autre.parent.return_value = None
        self.assertFalse(ps._du_dashboard(autre))


class Voix(unittest.TestCase):
    def test_occupe_pendant_une_annonce(self):
        import phospho_voice as voice
        with mock.patch.object(voice, "ticket", None), mock.patch.dict(voice.annonce, jusqua=0.0):
            self.assertFalse(voice.occupe())
            voice.command("annonce", {"etat": "debut"}, lambda: {})
            self.assertTrue(voice.occupe())
            voice.command("annonce", {"etat": "fin"}, lambda: {})
            self.assertFalse(voice.occupe())
        with mock.patch.object(voice, "ticket", "abc"), mock.patch.object(voice, "phase", "réponse"), \
                mock.patch.object(voice, "deadline", voice.time.monotonic() + 30):
            self.assertTrue(voice.occupe())

    def test_reglages_de_la_voix(self):
        import phospho_voice as voice
        self.assertTrue(voice.defaults["sourdine"])
        with mock.patch.object(voice, "FILE", mock.Mock()), mock.patch.dict(voice.settings, dict(voice.settings)):
            with self.assertRaises(ValueError):
                voice.configure({"sourdine_niveau": 0.99})


if __name__ == "__main__":
    unittest.main()
