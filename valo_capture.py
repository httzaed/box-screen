"""Captures d'écran automatiques pendant les parties de Valorant (Box Screen).

Sert à collecter des exemples du HUD pour régler valo_hud.py. Ne capture que
quand la fenêtre de Valorant est au premier plan.

Moments capturés :
    tab        Tab tenu plus de 0,25 s (tableau des scores)
    achat      0,7 s après un appui sur B (menu d'achat)
    manche     le score vient de changer (fin de manche)
    spike      la spike vient d'être posée
    elim       le nombre de joueurs en vie vient de changer (au plus 1 toutes les 4 s)
    auto       toutes les 10 s
    manuel     touche F9
F10 met en pause ou relance. Ctrl+C pour arrêter.

Les images vont dans captures_valo/, avec journal.jsonl qui garde ce que
valo_hud a lu sur chaque image. Le dossier est limité (400 images, 2 Go) :
les plus vieilles captures « auto » partent en premier.

Utilisation :
    python valo_capture.py
    python valo_capture.py --auto 5          capture auto toutes les 5 s
    python valo_capture.py --tab 0x09 --achat 0x42   autres touches (codes Windows)
"""
from __future__ import annotations

import argparse
import ctypes
import json
import queue
import sys
import threading
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "captures_valo"
MAX_FILES = 400
MAX_BYTES = 2_000_000_000

VK_F9, VK_F10 = 0x78, 0x79

try:
    import valo_hud
except Exception as e:                                    # noqa: BLE001
    valo_hud = None
    print(f"[capture] valo_hud indisponible ({e}) : captures sans lecture du HUD")


# ---------------------------------------------------------------- Windows

def _user32():
    if not hasattr(ctypes, "windll"):
        sys.exit("Ce programme ne marche que sous Windows.")
    return ctypes.windll.user32


U32 = None


def key_down(vk):
    return bool(U32.GetAsyncKeyState(vk) & 0x8000)


def valorant_au_premier_plan():
    """Titre de la fenêtre active. On ne touche pas au processus du jeu (Vanguard)."""
    hwnd = U32.GetForegroundWindow()
    if not hwnd:
        return False
    buf = ctypes.create_unicode_buffer(128)
    U32.GetWindowTextW(hwnd, buf, 128)
    return buf.value.strip().upper() == "VALORANT"


# ---------------------------------------------------------------- disque

class Saver(threading.Thread):
    """Enregistre les images en arrière-plan pour ne pas bloquer la boucle."""

    def __init__(self):
        super().__init__(daemon=True, name="valo-capture-save")
        self.q = queue.Queue(maxsize=20)
        OUT.mkdir(exist_ok=True)

    def put(self, frame, reason, reading):
        try:
            self.q.put_nowait((frame.copy(), reason, reading, time.time()))
            return True
        except queue.Full:
            print("[capture] disque trop lent, image sautée")
            return False

    def run(self):
        while True:
            frame, reason, reading, ts = self.q.get()
            if frame is None:
                break
            stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(ts)) + f"_{int(ts * 1000) % 1000:03d}"
            path = OUT / f"{stamp}_{reason}.png"
            try:
                Image.fromarray(frame).save(path, compress_level=1)
                with open(OUT / "journal.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"fichier": path.name, "raison": reason, "lecture": reading},
                                       ensure_ascii=False) + "\n")
                print(f"[capture] {path.name}")
            except Exception as e:                        # noqa: BLE001
                print(f"[capture] échec d'écriture {path.name} : {e}")
            self._trim()

    def stop(self):
        self.q.put((None, None, None, None))
        self.join(timeout=10)

    @staticmethod
    def _trim():
        files = sorted(OUT.glob("*.png"))
        total = sum(f.stat().st_size for f in files)
        if len(files) <= MAX_FILES and total <= MAX_BYTES:
            return
        # les « auto » partent d'abord, puis les plus anciennes
        order = [f for f in files if f.stem.endswith("_auto")] + [f for f in files if not f.stem.endswith("_auto")]
        for f in order:
            if len(files) <= MAX_FILES and total <= MAX_BYTES:
                break
            try:
                size = f.stat().st_size
                f.unlink()
                files.remove(f)
                total -= size
            except OSError:
                pass


# ---------------------------------------------------------------- capture

def make_capturer():
    if valo_hud is not None:
        return valo_hud.Capturer()

    class PilCap:
        name = "pil"

        def grab(self):
            import numpy as np
            from PIL import ImageGrab
            return np.asarray(ImageGrab.grab().convert("RGB"))

        def close(self):
            pass
    return PilCap()


def main(argv):
    global U32
    ap = argparse.ArgumentParser(description="Captures automatiques pendant Valorant")
    ap.add_argument("--auto", type=float, default=10.0, help="secondes entre deux captures auto (0 = jamais)")
    ap.add_argument("--tab", type=lambda v: int(v, 0), default=0x09, help="touche du tableau des scores")
    ap.add_argument("--achat", type=lambda v: int(v, 0), default=0x42, help="touche du menu d'achat")
    ap.add_argument("--sans-lecture", action="store_true", help="ne pas lire le HUD")
    a = ap.parse_args(argv)
    U32 = _user32()

    cap = make_capturer()
    saver = Saver()
    saver.start()
    lire = valo_hud is not None and not a.sans_lecture
    print(f"Capture : {cap.name}. Dossier : {OUT}")
    print("F9 = capture manuelle, F10 = pause, Ctrl+C = arrêter. En attente de Valorant…")

    last_frame = None
    last_read = None
    tab_since = None
    tab_done = False
    b_was = f9_was = f10_was = False
    achat_at = None
    last_achat = 0.0
    last_auto = time.monotonic()
    last_tick = 0.0
    last_elim = 0.0
    paused = False
    in_game_prev = False
    black_warned = False

    def grab():
        nonlocal last_frame
        try:
            f = cap.grab()
        except Exception as e:                            # noqa: BLE001
            print(f"[capture] erreur de capture : {e}")
            return last_frame
        if f is not None:
            last_frame = f
        return last_frame

    def save(reason, frame=None, reading=None):
        nonlocal black_warned
        frame = frame if frame is not None else grab()
        if frame is None:
            return
        if float(frame[::32, ::32].mean()) < 3 and not black_warned:
            black_warned = True
            print("[capture] image noire : passe Valorant en « Plein écran fenêtré »")
        if reading is None and lire:
            try:
                reading = valo_hud.read_frame(frame)
            except Exception as e:                        # noqa: BLE001
                reading = {"ok": False, "error": str(e)}
        saver.put(frame, reason, reading)

    try:
        while True:
            time.sleep(0.05)
            now = time.monotonic()

            f10 = key_down(VK_F10)
            if f10 and not f10_was:
                paused = not paused
                print("[capture] pause" if paused else "[capture] reprise")
            f10_was = f10
            if paused:
                continue

            in_game = valorant_au_premier_plan()
            if in_game != in_game_prev:
                print("[capture] Valorant au premier plan" if in_game else "[capture] Valorant en arrière-plan")
                in_game_prev = in_game
                last_read = None
            if not in_game:
                tab_since, achat_at = None, None
                continue

            # Tab tenu
            if key_down(a.tab):
                tab_since = tab_since or now
                if not tab_done and now - tab_since >= 0.25:
                    save("tab")
                    tab_done = True
            else:
                tab_since, tab_done = None, False

            # Menu d'achat
            b = key_down(a.achat)
            if b and not b_was and now - last_achat > 15:
                achat_at = now + 0.7
            b_was = b
            if achat_at and now >= achat_at:
                save("achat")
                last_achat, achat_at = now, None

            # Manuel
            f9 = key_down(VK_F9)
            if f9 and not f9_was:
                save("manuel")
            f9_was = f9

            # Une lecture par seconde : fin de manche, chrono disparu, auto
            if now - last_tick >= 1.0:
                last_tick = now
                frame = grab()
                if frame is None:
                    continue
                reading = None
                if lire:
                    try:
                        reading = valo_hud.read_frame(frame)
                    except Exception as e:                # noqa: BLE001
                        reading = {"ok": False, "error": str(e)}
                    prev = last_read
                    if prev and prev.get("ok") and reading.get("ok"):
                        s0, s1 = prev.get("score"), reading.get("score")
                        a0, a1 = prev.get("alive"), reading.get("alive")
                        if None not in s0 and None not in s1 and s0 != s1:
                            save("manche", frame, reading)
                        if reading.get("spike") and not prev.get("spike"):
                            save("spike", frame, reading)
                        if a0 and a1 and a0 != a1 and now - last_elim >= 4:
                            last_elim = now
                            save("elim", frame, reading)
                    last_read = reading
                if a.auto and now - last_auto >= a.auto:
                    last_auto = now
                    save("auto", frame, reading)
    except KeyboardInterrupt:
        print("\nArrêt.")
    finally:
        saver.stop()
        cap.close()


if __name__ == "__main__":
    main(sys.argv[1:])
