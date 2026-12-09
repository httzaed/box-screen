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


if __name__ == '__main__':
    unittest.main()
