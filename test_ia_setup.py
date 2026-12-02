import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ia_setup


class Installation(unittest.TestCase):
    def test_validation_avant_activation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            python.touch()
            with patch.object(ia_setup, "PYTHON", python), patch.object(ia_setup, "ENV", root), patch.object(ia_setup.subprocess, "run") as run:
                ia_setup.install("karaoke")
                ready = root / "karaoke.ready"
                self.assertTrue(ready.exists())
                run.side_effect = subprocess.CalledProcessError(1, "pip")
                with self.assertRaises(subprocess.CalledProcessError):
                    ia_setup.install("karaoke")
                self.assertFalse(ready.exists())
