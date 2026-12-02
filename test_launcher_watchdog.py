from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch
import io
import subprocess
import os

from launcher_watchdog import WatchdogLog, stalled, stop_child, mirror_output, listening_pids, remove_stale_tmp_dirs


class LauncherWatchdogTests(unittest.TestCase):
    def test_stale_launcher_dirs_are_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.launcher-abc').mkdir()
            (root / '.launcher-abc' / 'frame-heartbeat').touch()
            (root / '.phosphor-deps').mkdir()
            with patch('launcher_watchdog.ROOT', root):
                remove_stale_tmp_dirs()
            self.assertFalse((root / '.launcher-abc').exists())
            self.assertTrue((root / '.phosphor-deps').exists())

    def test_child_output_is_visible_and_logged(self):
        stream = io.StringIO('Panel connecte\nErreur USB\n')
        log = io.StringIO()
        console = io.StringIO()
        with patch('sys.stdout', console):
            mirror_output(stream, log)
        self.assertEqual(console.getvalue(), 'Panel connecte\nErreur USB\n')
        self.assertEqual(log.getvalue(), console.getvalue())

    def test_background_output_without_terminal(self):
        log = io.StringIO()
        with patch('sys.stdout', None):
            mirror_output(io.StringIO('Demarrage\n'), log)
        self.assertEqual(log.getvalue(), 'Demarrage\n')

    def test_large_existing_log_is_rotated_on_the_first_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'launcher-watchdog.log'
            previous = b'x' * 40
            path.write_bytes(previous)
            with closing(WatchdogLog(path, maxBytes=32, backupCount=1, encoding='utf-8')) as log:
                log.write('Demarrage\n')
            self.assertEqual(path.read_text(encoding='utf-8'), 'Demarrage\n')
            self.assertEqual(path.with_suffix('.log.1').read_bytes(), previous)

    def test_rotation_during_child_output_keeps_only_one_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'launcher-watchdog.log'
            backup = path.with_suffix('.log.1')
            backup.write_text('vieux journal', encoding='utf-8')
            first = 'première ligne\n'
            second = 'deuxième ligne\n'
            with patch('sys.stdout', None), closing(
                    WatchdogLog(path, maxBytes=25, backupCount=1, encoding='utf-8')) as log:
                mirror_output(io.StringIO(first + second), log)
            self.assertEqual(backup.read_text(encoding='utf-8'), first)
            self.assertEqual(path.read_text(encoding='utf-8'), second)
            self.assertFalse(path.with_suffix('.log.2').exists())

    def test_startup_grace(self):
        self.assertFalse(stalled(Path('missing-heartbeat'), 100, 159))

    def test_missing_frame_after_startup(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            self.assertTrue(stalled(Path(tmp) / 'missing', 100, 161))

    def test_frame_timeout_and_recovery(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            heartbeat = Path(tmp) / 'frame'
            heartbeat.touch()
            os.utime(heartbeat, (150, 150))
            self.assertFalse(stalled(heartbeat, 100, 179))
            self.assertTrue(stalled(heartbeat, 100, 181))
            os.utime(heartbeat, (181, 181))
            self.assertFalse(stalled(heartbeat, 100, 182))

    def test_blocked_process_is_killed(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired('launcher', 5), 1]
        stop_child(child)
        child.terminate.assert_called_once()
        child.kill.assert_called_once()

    def test_graceful_stop_first(self):
        # Le launcher reçoit la demande d'arrêt, finit son image et sort : pas de terminate
        with tempfile.TemporaryDirectory() as tmp:
            req = Path(tmp) / 'stop-request'
            child = Mock()
            child.poll.side_effect = [None, 75]
            child.wait.return_value = 75
            stop_child(child, req)
            self.assertTrue(req.exists())
            child.terminate.assert_not_called()

    def test_graceful_stop_ignored_then_forced(self):
        with tempfile.TemporaryDirectory() as tmp:
            child = Mock()
            child.poll.return_value = None
            child.wait.side_effect = [subprocess.TimeoutExpired('launcher', 5), 0]
            stop_child(child, Path(tmp) / 'stop-request')
            child.terminate.assert_called_once()

    def test_old_launcher_found_by_port(self):
        out = """
Connexions actives

  Proto  Adresse locale         Adresse distante       Etat
  TCP    0.0.0.0:135            0.0.0.0:0              LISTENING       1100
  TCP    0.0.0.0:7420           0.0.0.0:0              LISTENING       5120
  TCP    127.0.0.1:7422         0.0.0.0:0              ECOUTE          5004
  TCP    127.0.0.1:7420         127.0.0.1:53211        ESTABLISHED     5120
  TCP    127.0.0.1:53211        127.0.0.1:7420         ESTABLISHED     9999
  TCP    [::]:7420              [::]:0                 LISTENING       5120
  TCP    0.0.0.0:17420          0.0.0.0:0              LISTENING       7777
"""
        self.assertEqual(listening_pids(out, (7422, 7420)), {5120, 5004})


if __name__ == '__main__':
    unittest.main()

