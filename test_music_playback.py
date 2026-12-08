"""Tests de music_playback : une musique joue-t-elle ?

Lancer : python3 -m unittest test_music_playback
"""
import sys
import types
import unittest
from unittest import mock

import music_playback


def _faux_modules(windows, youtube):
    """Remplace smtc et lyrics_source par deux faux modules.

    windows : True / False / None, ou une exception à lever.
    youtube : True / False, ou une exception à lever.
    """
    def _reponse(valeur):
        def lire():
            if isinstance(valeur, Exception):
                raise valeur
            return valeur
        return lire

    smtc = types.ModuleType("smtc")
    smtc.music_playing = _reponse(windows)
    lyrics_source = types.ModuleType("lyrics_source")
    lyrics_source.youtube_playing = _reponse(youtube)
    return mock.patch.dict(sys.modules, {"smtc": smtc, "lyrics_source": lyrics_source})


class MusicOnTest(unittest.TestCase):
    def test_windows_dit_que_ca_joue(self):
        with _faux_modules(True, False):
            self.assertIs(music_playback.music_on(), True)

    def test_youtube_seul_suffit(self):
        with _faux_modules(False, True):
            self.assertIs(music_playback.music_on(), True)

    def test_youtube_joue_meme_si_windows_ne_repond_pas(self):
        with _faux_modules(None, True):
            self.assertIs(music_playback.music_on(), True)

    def test_pause_ou_rien(self):
        with _faux_modules(False, False):
            self.assertIs(music_playback.music_on(), False)

    def test_windows_ne_repond_pas(self):
        with _faux_modules(None, False):
            self.assertIsNone(music_playback.music_on())

    def test_smtc_en_erreur(self):
        with _faux_modules(RuntimeError("winrt"), False):
            self.assertIsNone(music_playback.music_on())

    def test_youtube_en_erreur(self):
        with _faux_modules(False, RuntimeError("extension")):
            self.assertIs(music_playback.music_on(), False)


class IsPlayingTest(unittest.TestCase):
    """is_playing garde son ancien comportement : vrai quand on ne sait pas."""

    def test_inchange(self):
        for windows, attendu in ((True, True), (False, False), (None, True)):
            with _faux_modules(windows, False):
                self.assertIs(music_playback.is_playing(), attendu)
        with _faux_modules(RuntimeError("winrt"), False):
            self.assertIs(music_playback.is_playing(), True)


if __name__ == "__main__":
    unittest.main()
