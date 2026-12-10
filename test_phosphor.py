"""Tests de phosphor.open_ui : le dashboard s'ouvre dans un Chrome à part."""
import sys
import unittest
from unittest import mock

import phosphor


class OpenUiTest(unittest.TestCase):
    def _open(self, focus=False):
        with mock.patch.object(phosphor, '_find_app_browser', return_value='chrome.exe'), \
             mock.patch.object(phosphor, '_focus_existing_window', return_value=focus), \
             mock.patch.object(phosphor, '_right_monitor', return_value=None), \
             mock.patch.object(phosphor, '_dashboard_puis_prompteur'), \
             mock.patch.object(phosphor, 'open_prompteur'), \
             mock.patch.object(phosphor.subprocess, 'Popen') as popen, \
             mock.patch.object(sys, 'argv', ['phosphor.py']):
            phosphor.open_ui('http://127.0.0.1:7420')
        return popen

    def test_profil_a_part(self):
        args = self._open().call_args[0][0]
        self.assertIn('--app=http://127.0.0.1:7420', args)
        self.assertIn(f'--user-data-dir={phosphor.PROFILE_DIR}', args)
        self.assertEqual(phosphor.PROFILE_DIR.name, '.phosphor-profile')
        self.assertIn('--no-first-run', args)
        self.assertIn('--autoplay-policy=no-user-gesture-required', args)

    def test_pas_de_doublon(self):
        self.assertFalse(self._open(focus=True).called)


class EcranPrompteur(unittest.TestCase):
    def test_ecran_le_plus_a_gauche(self):
        rects = [(0, 0, 2560, 1440), (2560, 0, 4480, 1080), (-1024, 400, 0, 1000)]
        self.assertEqual(phosphor.ecran_prompteur(rects), (-1024, 400, 0, 1000))

    def test_prompteur_debranche(self):
        # L'écran de gauche est l'écran principal : on n'ouvre rien par-dessus
        self.assertIsNone(phosphor.ecran_prompteur([(0, 0, 2560, 1440), (2560, 0, 4480, 1080)]))

    def test_un_seul_ecran(self):
        self.assertIsNone(phosphor.ecran_prompteur([(0, 0, 1920, 1080)]))
        self.assertIsNone(phosphor.ecran_prompteur([]))


class Titres(unittest.TestCase):
    def test_dashboard(self):
        self.assertTrue(phosphor.titre_va('Hedji’s Dashboard'))
        self.assertTrue(phosphor.titre_va('127.0.0.1:7420'))
        self.assertFalse(phosphor.titre_va('Phospho'))
        self.assertFalse(phosphor.titre_va('127.0.0.1:7420/phospho?vitre=1&holo=1'))

    def test_prompteur(self):
        self.assertTrue(phosphor.titre_va('Phospho', 'prompteur'))
        self.assertTrue(phosphor.titre_va('127.0.0.1:7420/phospho?vitre=1&holo=1', 'prompteur'))
        self.assertFalse(phosphor.titre_va('Hedji’s Dashboard', 'prompteur'))
        self.assertFalse(phosphor.titre_va('Phospho - Google Chrome', 'prompteur'))

    def test_adresse(self):
        self.assertIn('vitre=1', phosphor.PROMPTEUR_ADRESSE)
        self.assertIn('holo=1', phosphor.PROMPTEUR_ADRESSE)


class OpenPrompteur(unittest.TestCase):
    def _ouvre(self, rects, deja=False):
        with mock.patch.object(phosphor, '_find_app_browser', return_value='chrome.exe'), \
             mock.patch.object(phosphor, '_monitors', return_value=rects), \
             mock.patch.object(phosphor, '_find_phosphor_window', return_value=1 if deja else None), \
             mock.patch.object(phosphor, '_place_fullscreen') as place, \
             mock.patch.object(phosphor.subprocess, 'Popen') as popen, \
             mock.patch.object(sys, 'argv', ['launcher.py']):
            phosphor.open_prompteur('http://127.0.0.1:7420')
        return popen, place

    def test_ouvre_a_gauche_en_hologramme(self):
        popen, place = self._ouvre([(0, 0, 2560, 1440), (-1024, 400, 0, 1000)])
        args = popen.call_args[0][0]
        self.assertIn('--app=http://127.0.0.1:7420/phospho?vitre=1&holo=1', args)
        self.assertIn(f'--user-data-dir={phosphor.PROFILE_DIR}', args)
        self.assertIn('--window-position=-974,450', args)
        place.assert_called_once_with((-1024, 400, 0, 1000), 'prompteur')

    def test_rien_sans_prompteur(self):
        popen, _ = self._ouvre([(0, 0, 2560, 1440), (2560, 0, 4480, 1080)])
        self.assertFalse(popen.called)

    def test_pas_de_doublon(self):
        popen, _ = self._ouvre([(0, 0, 2560, 1440), (-1024, 400, 0, 1000)], deja=True)
        self.assertFalse(popen.called)


if __name__ == '__main__':
    unittest.main()
