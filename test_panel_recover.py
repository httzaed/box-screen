"""Reconnexion de l'écran (launcher._run_mode / _panel_recover), sans matériel.

Les deux fonctions sont lues dans launcher.py et lancées avec un faux écran,
pour ne pas charger les bibliothèques USB et l'interface.
"""
import ast
import threading
import unittest
from pathlib import Path

SRC = (Path(__file__).parent / "launcher.py").read_text(encoding="utf-8")


def _load(panel, panel_mod):
    tree = ast.parse(SRC)
    keep = [n for n in tree.body
            if (isinstance(n, ast.FunctionDef) and n.name in ("_panel_recover", "_run_mode"))
            or (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "_PANEL_RETRY_S" for t in n.targets))]
    ns = {"_panel": panel, "_panel_mod": panel_mod, "print": lambda *a, **k: None}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "launcher.py", "exec"), ns)
    return ns


class FakePanelMod:
    def __init__(self):
        self.status = {"ok": False, "error": None, "reconnects": 0}
        self.alive = 0

    def mark_error(self, err):
        self.status.update(ok=False, error=str(err))

    def still_alive(self):
        self.alive += 1


class FakePanel:
    def __init__(self, fail_opens=0):
        self._initialized = True
        self.fail_opens = fail_opens
        self.opens = 0
        self.closes = 0

    def reopen(self):
        self.opens += 1
        if self.opens <= self.fail_opens:
            raise RuntimeError("Panel introuvable")
        self._initialized = True

    def close(self):
        self.closes += 1
        self._initialized = False


class FastStop(threading.Event):
    """stop.wait() ne dort pas : les essais s'enchaînent dans le test."""
    def wait(self, timeout=None):
        return self.is_set()


class PanelRecoverTests(unittest.TestCase):
    def test_usb_error_reopens_and_restarts_mode(self):
        panel, mod = FakePanel(), FakePanelMod()
        ns = _load(panel, mod)
        stop, runs = FastStop(), []

        def mode(s):
            runs.append(1)
            if len(runs) == 1:
                raise OSError("USBError: [Errno 5] Input/Output Error")
            s.set()

        ns["_run_mode"](mode, stop)
        self.assertEqual(len(runs), 2)          # le mode est relancé après la reconnexion
        self.assertEqual(panel.closes, 1)
        self.assertEqual(panel.opens, 1)
        self.assertEqual(mod.status["reconnects"], 1)

    def test_unplugged_screen_keeps_trying_and_stays_alive(self):
        panel, mod = FakePanel(fail_opens=5), FakePanelMod()
        panel._initialized = False               # écran absent au démarrage
        ns = _load(panel, mod)
        stop, runs = FastStop(), []

        def mode(s):
            runs.append(1)
            s.set()

        ns["_run_mode"](mode, stop)
        self.assertEqual(panel.opens, 6)        # 5 échecs, puis l'écran répond
        self.assertEqual(len(runs), 1)
        self.assertGreaterEqual(mod.alive, 6)   # le watchdog voit que le programme vit

    def test_stop_during_recovery(self):
        panel, mod = FakePanel(fail_opens=99), FakePanelMod()
        panel._initialized = False
        ns = _load(panel, mod)
        stop = FastStop()
        calls = {"n": 0}

        def reopen():
            calls["n"] += 1
            if calls["n"] == 4:
                stop.set()
            raise RuntimeError("Panel introuvable")

        panel.reopen = reopen
        ns["_run_mode"](lambda s: self.fail("le mode ne doit pas partir"), stop)
        self.assertEqual(calls["n"], 4)


if __name__ == "__main__":
    unittest.main()
