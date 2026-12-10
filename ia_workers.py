"""Surveillance des processus IA facultatifs depuis le launcher."""
import os
from pathlib import Path
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".phospho-ia"
PYTHON = ENV / "Scripts" / "python.exe"
SCRIPTS = {"karaoke": "align_worker.py", "voix": "voice_worker.py", "vue": "vue_worker.py"}


def model_env():
    return {**os.environ, "HF_HOME": str(ENV / "models" / "hf"),
            "PATH": str(PYTHON.parent) + os.pathsep + os.environ.get("PATH", ""),
            "TORCH_HOME": str(ENV / "models" / "torch"),
            "XDG_CACHE_HOME": str(ENV / "models")}


class Workers:
    def __init__(self):
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None
        self.children = {}
        self.attempts = {name: [] for name in SCRIPTS}
        self.states = {name: "absent" for name in SCRIPTS}

    def status(self):
        with self.lock:
            return dict(self.states)

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True, name="atelier-ia")
        self.thread.start()

    def _tick(self, now):
        with self.lock:
            self._tick_locked(now)
            vue = self.states.get("vue")
        if vue != getattr(self, "_vue_dit", None):      # l'atelier des yeux, dans l'encadré YEUX de la console
            self._vue_dit = vue
            print(f"[VUE ATELIER] atelier : {vue}", flush=True)

    def _tick_locked(self, now):
        for name, script in SCRIPTS.items():
            child = self.children.get(name)
            if child and child.poll() is None:
                continue
            if child:
                del self.children[name]
                self.states[name] = f"arrêt inattendu (code {child.returncode})"
            if not PYTHON.is_file() or not (ENV / (name + ".ready")).is_file():
                self.states[name] = ("installation incomplète" if
                                     (ENV / (name + ".installing")).exists() else "absent")
                continue
            if not (ROOT / script).is_file():
                self.states[name] = "module absent"
                continue
            history = self.attempts[name]
            history[:] = [t for t in history if now - t < 3600]
            if len(history) >= 4 or (history and now - history[-1] < 10):
                continue
            history.append(now)
            try:
                env = model_env()
                if name == "voix":
                    from phospho_voice import SECRET
                    env["PHOSPHO_VOICE_KEY"] = SECRET
                elif name == "vue":
                    from phospho_vue import SECRET as VUE_SECRET
                    env["PHOSPHO_VUE_KEY"] = VUE_SECRET
                # Le karaoké est un rattrapage de fond : priorité basse. La voix garde la priorité normale.
                # Les yeux (vue) aussi : le jeu et la voix passent avant.
                priority = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if name in ("karaoke", "vue") else 0
                self.children[name] = subprocess.Popen(
                    [str(PYTHON), str(ROOT / script)], cwd=ROOT, env=env, stdin=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | priority)
                self.states[name] = "en marche"
            except OSError as exc:
                self.states[name] = f"erreur : {exc}"

    def _run(self):
        while not self.stop_event.is_set():
            self._tick(time.monotonic())
            self.stop_event.wait(2)

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join()
        for child in self.children.values():
            child.stdin.close()
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait()
        self.children.clear()


workers = Workers()
