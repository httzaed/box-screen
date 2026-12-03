"""Phospho autonome (phospho_solo) et son branchement dans phospho_mirror, sans page ni matériel."""
import io
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import phospho_mirror
import phospho_solo


def _png(color):
    im = Image.new("RGBA", phospho_solo.SIZE, (0, 0, 0, 0))
    for y in range(20, 370):
        for x in range(60, 240, 4):
            im.putpixel((x, y), color)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class SoloTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = patch.object(phospho_solo, "KIT_DIR", Path(self.tmp.name))
        self.p.start()
        phospho_solo._kit.clear()
        phospho_solo._missing.clear()
        phospho_solo._cache.update(key=None, img=None, at=0.0, outfit=None)
        self.mods = {}
        self.enterContext(patch.object(phospho_solo.phospho_humeur, "snapshot", return_value={"niveau": "normal"}))
        self.enterContext(patch.object(phospho_solo.phospho_gouts, "update", return_value={}))
        self.enterContext(patch.object(phospho_solo, "_dance", {"since": None, "frame_at": None, "next": 0.0}))

    def test_dance_mood_requires_thirty_seconds_of_continuous_animation(self):
        with patch.object(phospho_solo.phospho_humeur, "record") as record:
            for now in range(25):
                phospho_solo._update_dance_mood(True, now, now + 100)
            phospho_solo._update_dance_mood(False, 25, 125)
            for now in range(40, 70):
                phospho_solo._update_dance_mood(True, now, now + 100)
            record.assert_not_called()
            for now in range(70, 971):
                phospho_solo._update_dance_mood(True, now, now + 100)
            self.assertEqual([call.args for call in record.call_args_list], [("danse", 170), ("danse", 1070)])

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()
        for name, old in self.mods.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old

    def fake(self, name, **attrs):
        self.mods.setdefault(name, sys.modules.get(name))
        sys.modules[name] = types.SimpleNamespace(**attrs)

    def quiet_world(self):
        self.fake("bpm_source", get_beat_event=lambda: (0.0, 0), get_bpm=lambda: None)
        self.fake("lyrics_source", get_state=lambda: None)
        self.fake("panel_alerts", _tick=lambda now: None)
        self.fake("valorant_source", screen_snapshot=lambda: {"fresh": False})

    def test_no_kit_no_frame(self):
        self.quiet_world()
        self.assertIsNone(phospho_solo.frame())

    def test_bad_name_refused(self):
        with self.assertRaises(ValueError):
            phospho_solo.save("../../x", _png((1, 2, 3, 255)))

    def test_kit_saved_and_reloaded_from_disk(self):
        self.quiet_world()
        phospho_solo.save("normal-neutre", _png((0, 255, 0, 255)))
        phospho_solo._kit.clear()                                  # comme après un redémarrage
        im = phospho_solo.frame()
        self.assertEqual(im.size, phospho_solo.SIZE)
        self.assertIs(phospho_solo.frame(), im)                     # rien n'a changé : même objet

    def test_faces(self):
        self.quiet_world()
        for f in ("neutre", "etoiles", "ko", "triste", "chante", "chante2", "concentre", "stress", "supporter"):
            phospho_solo.save("normal-" + f, _png((0, 255, 0, 255)))
            phospho_solo.save("valo-" + f, _png((255, 0, 0, 255)))
        pn = patch.object(phospho_solo, "_night", lambda t: False)
        pn.start()
        self.addCleanup(pn.stop)
        choose = lambda outfit="normal": phospho_solo._choose(outfit, time.monotonic(), time.time())
        self.assertEqual(choose()[0], "neutre")
        # alerte dorée : il saute
        start = time.time() - 0.3
        self.fake("panel_alerts", _tick=lambda now: {"kind": "epic", "start": start})
        face, lift, _rot, _sq = choose()
        self.assertEqual(face, "etoiles")
        self.assertGreater(lift, 10)
        # alerte rouge : il s'effondre
        start2 = time.time() - 0.5
        self.fake("panel_alerts", _tick=lambda now: {"kind": "bad", "start": start2})
        face, lift, rot, sq = choose()
        self.assertEqual(face, "ko")
        self.assertGreater(sq, 0.3)
        self.fake("panel_alerts", _tick=lambda now: None)
        # en partie : spike posée, puis mort
        self.fake("valorant_source", screen_snapshot=lambda: {"fresh": True, "hud": {"spike": True, "spectating": False}})
        self.assertEqual(choose("valo")[0], "stress")
        self.fake("valorant_source", screen_snapshot=lambda: {"fresh": True, "hud": {"spectating": True}})
        self.assertEqual(choose("valo")[0], "ko")

    def test_speech_takes_priority_over_singing_and_can_animate_without_music(self):
        self.quiet_world()
        now = time.monotonic()
        with patch.object(phospho_solo, "_spoken", return_value=0.76), \
                patch.object(phospho_solo, "_night", return_value=False), \
                patch.object(phospho_solo.time, "monotonic", return_value=now), \
                patch.object(phospho_solo, "_compose", side_effect=lambda image, *_: image):
            base = _png((30, 60, 90, 255))
            phospho_solo.save("normal-neutre", base)
            phospho_solo.save("normal-muetneutre", base)
            frame = phospho_solo.frame()
            self.assertEqual(frame.getpixel((150, 159)), (43, 255, 136, 255))
            self.assertEqual(frame.getpixel((80, 110)), (30, 60, 90, 255))
            self.fake("bpm_source", get_beat_event=lambda: (now - 0.05, 12), get_bpm=lambda: 100.0)
            self.fake("lyrics_source", get_state=lambda: {
                "playing": True, "position": 10.11, "karaoke": {"words": [[0, 4, 10.0, 10.22]]}
            })
            phospho_solo.save("normal-muetchante", _png((90, 60, 30, 255)))
            phospho_solo._cache["at"] = 0
            frame = phospho_solo.frame()
            self.assertEqual(frame.getpixel((150, 159)), (43, 255, 136, 255))
            self.assertEqual(frame.getpixel((80, 110)), (90, 60, 30, 255))

    def test_humeur_visible_uniquement_hors_partie(self):
        self.quiet_world()
        with patch.object(phospho_solo.phospho_humeur, "snapshot", return_value={"niveau": "ronchon"}), \
                patch.object(phospho_solo.phospho_humeur, "in_game", return_value=False) as game, \
                patch.object(phospho_solo, "_night", return_value=False):
            self.assertEqual(phospho_solo._choose("normal", time.monotonic(), time.time())[0], "boude")
            game.return_value = True
            self.assertEqual(phospho_solo._choose("normal", time.monotonic(), time.time())[0], "neutre")

    def test_grimace_et_haussement_en_mode_autonome(self):
        self.quiet_world()
        with patch.object(phospho_solo.phospho_gouts, "update",
                          return_value={"reaction": {"elapsed_ms": 400}}) as taste:
            self.assertEqual(phospho_solo._choose("normal", time.monotonic(), time.time())[0], "grimace")
            taste.return_value["reaction"]["elapsed_ms"] = 2200
            self.assertEqual(phospho_solo._choose("normal", time.monotonic(), time.time())[0], "ouf")

    def test_sings_on_words(self):
        self.quiet_world()
        now = time.monotonic()
        self.fake("bpm_source", get_beat_event=lambda: (now - 0.05, 12), get_bpm=lambda: 100.0)
        state = {"playing": True, "position": 10.11, "karaoke": {"words": [[0, 4, 10.0, 10.22], [5, 9, 10.5, 10.8]]}}
        self.fake("lyrics_source", get_state=lambda: state)
        phospho_solo._lyr.update(pos=None, seen=0.0)
        face = phospho_solo._choose("normal", now, time.time())[0]
        self.assertEqual(face, "chante2")                           # en plein mot : bouche ouverte
        state["position"] = 30.0                                    # loin après la ligne : instrumental
        self.assertEqual(phospho_solo._choose("normal", now, time.time())[0], "kiffe")


class MirrorFallbackTests(unittest.TestCase):
    def test_page_frame_wins_then_solo_then_hidden(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(phospho_solo, "KIT_DIR", Path(tmp)), \
                patch.object(phospho_solo.phospho_humeur, "snapshot", return_value={"niveau": "normal"}):
            phospho_solo._kit.clear(); phospho_solo._missing.clear()
            phospho_solo._cache.update(key=None, img=None, at=0.0, outfit=None)
            phospho_solo.save("normal-neutre", _png((0, 255, 0, 255)))
            phospho_mirror._off = False
            page = Image.new("RGBA", phospho_mirror.SIZE, (9, 9, 9, 255))
            phospho_mirror.receive(page.tobytes())
            self.assertTrue(phospho_mirror.from_page())
            phospho_mirror._seen -= phospho_mirror.MAX_AGE + 1      # la page dort
            solo = phospho_mirror.current()
            self.assertIsNotNone(solo)
            self.assertFalse(phospho_mirror.from_page())
            phospho_mirror.receive(b"off")                          # touche B
            self.assertIsNone(phospho_mirror.current())
            self.assertTrue((Path(tmp) / "hidden").exists())
            phospho_mirror.receive(page.tobytes())                  # remontré
            self.assertFalse((Path(tmp) / "hidden").exists())
            phospho_mirror._off = False


if __name__ == "__main__":
    unittest.main()
