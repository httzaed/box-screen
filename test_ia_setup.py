import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ia_setup


# install() exige Python 3.12 (celui de l'atelier) : les tests font comme si, quel que soit le Python qui les lance.
class Installation(unittest.TestCase):
    def test_validation_avant_activation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            python.touch()
            with patch.object(ia_setup, "PYTHON", python), patch.object(ia_setup, "ENV", root), patch.object(ia_setup.subprocess, "run") as run, \
                    patch.object(ia_setup.sys, "version_info", (3, 12, 0)):
                ia_setup.install("karaoke")
                ready = root / "karaoke.ready"
                self.assertTrue(ready.exists())
                run.side_effect = subprocess.CalledProcessError(1, "pip")
                with self.assertRaises(subprocess.CalledProcessError):
                    ia_setup.install("karaoke")
                self.assertFalse(ready.exists())

    def test_gros_whisper_apres_l_atelier_voix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(ia_setup, "ENV", root), patch.object(ia_setup.subprocess, "run") as run:
                with self.assertRaises(RuntimeError):
                    ia_setup.whisper()
                run.assert_not_called()
                (root / "voix.ready").touch()
                ia_setup.whisper()
                self.assertIn(ia_setup.BIG_WHISPER, run.call_args.args[0][2])

    def test_atelier_vue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            python.touch()
            with patch.object(ia_setup, "PYTHON", python), patch.object(ia_setup, "ENV", root), patch.object(ia_setup.subprocess, "run") as run, \
                    patch.object(ia_setup.sys, "version_info", (3, 12, 0)):
                ia_setup.install("vue")
                self.assertTrue((root / "vue.ready").exists())
                self.assertIn("mediapipe", run.call_args_list[0].args[0])
                check = run.call_args_list[1].args[0][2]
                compile(check, "check", "exec")
                self.assertIn("face_landmarker.task", check)
