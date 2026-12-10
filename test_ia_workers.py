import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import ia_workers as ia


class Surveillance(unittest.TestCase):
    def test_installation_et_limite_de_relance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = root / "python.exe"
            manager = ia.Workers()
            with patch.object(ia, "ROOT", root), patch.object(ia, "ENV", root), patch.object(ia, "PYTHON", python), patch.object(ia.subprocess, "Popen") as launch:
                manager._tick(0)
                launch.assert_not_called()
                for file in [python, root / "karaoke.ready", root / "align_worker.py"]:
                    file.touch()
                launch.return_value = Mock()
                for now in range(0, 100, 10):
                    manager._tick(now)
                self.assertEqual(4, launch.call_count)
                manager._tick(3601)
                self.assertEqual(5, launch.call_count)
                launch.return_value.poll.return_value = None
                manager._tick(3620)
                self.assertEqual("en marche", manager.status()["karaoke"])
                self.assertEqual("absent", manager.status()["voix"])
                self.assertEqual("absent", manager.status()["vue"])
                manager.stop()
                launch.return_value.stdin.close.assert_called_once()
