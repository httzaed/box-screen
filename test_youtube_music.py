"""YouTube Music côté paroles (lyrics_source.py) : même morceau sous un autre nom, et clip / version audio."""
import unittest
from unittest.mock import patch

import lyrics_source as ls

LINES = [[10.0, "first line"], [20.0, "second line"]]


class Base(unittest.TestCase):
    def setUp(self):
        self.cache, self.ecoutes = {}, []
        for patcher in (patch.object(ls, "_get_disk_cache", return_value=self.cache),
                        patch.object(ls, "_mark_cache_dirty"), patch.object(ls, "_flush_cache_if_dirty"),
                        patch("wrapped.load_history", side_effect=lambda: self.ecoutes)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def entry(self, artist, title, **more):
        e = self.cache[ls._cache_key(artist, title)] = {"artist": artist, "title": title, "synced": LINES, **more}
        return e


class Jumeau(Base):
    def test_paroles_choisies_reprises_sans_le_decalage_du_clip(self):
        self.entry("Lin Lin", "D GA (Clip officiel)")
        self.entry("Lin Lin", "D GA (ft. Theodora)", chosen=True, chosen_source="LRCLIB", offset=4.0,
                   offset_source="manual", duree=182)
        self.assertTrue(ls._reprendre_jumeau("Lin Lin", "D GA (feat. Theodora)", 180))
        new = self.cache[ls._cache_key("Lin Lin", "D GA (feat. Theodora)")]
        self.assertTrue(new["chosen"])
        self.assertNotIn("offset", new)
        self.assertTrue(ls._reprendre_jumeau("LinLin et Theodora", "D GA"))      # le nom donné par Windows
        self.assertFalse(ls._reprendre_jumeau("LinLin et Theodora", "D GA"))     # déjà là

    def test_meme_son_le_decalage_suit(self):
        self.entry("A", "B ft. C", offset=2.0, offset_source="manual", duree=200)
        ls._reprendre_jumeau("A", "B (feat. C)", 201)
        self.assertEqual(self.cache[ls._cache_key("A", "B (feat. C)")]["offset"], 2.0)

    def test_autre_version_ou_autre_morceau(self):
        self.entry("A", "B (Remix)")
        self.entry("A", "Bb")
        self.entry("Z", "B")
        self.assertFalse(ls._reprendre_jumeau("A", "B", 200))


class Versions(Base):
    def test_le_clip_garde_son_decalage_et_la_version_audio_a_le_sien(self):
        e = self.entry("Slayyyter", "BEAT UP CHANEL$", offset=10.0, offset_source="manual")
        self.ecoutes = [{"artist": "Slayyyter", "title": "BEAT UP CHANEL$", "vid": "hhvW8qB-W3M", "duration": 217.0}]
        name = ("Slayyyter", "BEAT UP CHANEL$")
        self.assertTrue(ls._choisir_version(*name, True, 199, "UyJG_OWxjMc"))
        self.assertEqual(ls._load_offset(*name), (None, False))
        self.assertFalse(ls._choisir_version(*name, True, 199, "UyJG_OWxjMc"))
        e.update(offset=-1.0, offset_source="manual")
        self.assertTrue(ls._choisir_version(*name, False, 217, "hhvW8qB-W3M"))
        self.assertEqual(ls._load_offset(*name), (10.0, True))
        self.assertTrue(ls._choisir_version(*name, True, 199, "UyJG_OWxjMc"))
        self.assertEqual(ls._load_offset(*name), (-1.0, True))
        self.assertEqual(e["synced"], LINES)

    def test_meme_duree_memes_reglages(self):
        self.entry("A", "B", offset=3.0, offset_source="manual", duree=200)
        self.assertFalse(ls._choisir_version("A", "B", True, 200.6, "x"))
        self.assertEqual(ls._load_offset("A", "B"), (3.0, True))

    def test_youtube_seul_ne_change_rien(self):
        self.entry("A", "B", offset=3.0, offset_source="manual")
        self.assertFalse(ls._choisir_version("A", "B", False, 200, "x"))
        self.assertFalse(ls._choisir_version("A", "Inconnu", False, 200, "x"))
        self.assertEqual(len(self.cache), 1)


class Windows(unittest.TestCase):
    def test_windows_donne_tous_les_artistes(self):
        self.assertTrue(ls._same_playback_track("LinLin", "D GA (feat. Theodora)", "LinLin et Theodora", "D GA"))
        self.assertTrue(ls._same_playback_track("Tyler, The Creator", "X", "Tyler, The Creator & Y", "X"))
        self.assertFalse(ls._same_playback_track("LinLin", "D GA", "Theodora", "D GA"))


if __name__ == "__main__":
    unittest.main()
