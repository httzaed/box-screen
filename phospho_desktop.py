"""Visite de Phospho dans une fenêtre Windows transparente sur le moniteur principal."""
import base64
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_child = None
_DESKTOP_ALPHA = [0] * 128 + [255] * 128


def active():
    with _lock:
        return _child is not None and _child.poll() is None


def visit(on, read_music):
    global _child
    import phospho_mirror
    with _lock:
        if _child is not None and _child.poll() is None:
            if not on:
                _child.terminate()
                _child.wait(timeout=3)
            return
        if not on:
            return
        first = phospho_mirror.current()
        if first is None:
            raise ValueError("Affiche Phospho sur le dashboard puis réessaie.")
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve())],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if child.stdout.readline().strip() != b"ready":
            child.stdin.close()
            child.stdout.close()
            child.wait()
            raise ValueError("La fenêtre Windows de Phospho n’a pas pu démarrer.")
        _child = child
        feedback = queue.SimpleQueue()
        threading.Thread(target=_receive_clicks, args=(child.stdout, feedback), daemon=True).start()
        threading.Thread(target=_stream, args=(child, first, read_music, feedback), daemon=True).start()


def _receive_clicks(pipe, feedback):
    import phospho_memory
    with pipe:
        for line in pipe:
            try:
                reply_id = json.loads(line).get("like")
                feedback.put(phospho_memory.like(reply_id))
            except (ValueError, AttributeError, OSError):
                feedback.put(False)


def _stream(child, first, read_music, feedback):
    import phospho_memory
    import phospho_mirror
    previous = None
    checked = 0
    accent = None
    lyric = None
    try:
        while child.poll() is None:
            frame = phospho_mirror.current() or first
            packet = {}
            if frame is not previous:
                buf = io.BytesIO()
                # Image entière (300 × 386) : la fenêtre la réduit elle-même à la taille voulue.
                # Avant, on envoyait du 144 × 185 et le zoom à la molette l'agrandissait : flou.
                frame.save(buf, "PNG", compress_level=1)
                packet["image"] = base64.b64encode(buf.getvalue()).decode("ascii")
                previous = first = frame
            if time.monotonic() - checked >= 1:
                checked = time.monotonic()
                said = phospho_memory.state(read_music, allow_mirror=True)
                packet["speech"] = {key: said.get(key) for key in ("id", "text", "label", "voice_ms")}
                packet["like_id"] = said["like_id"]
            current_lyric = phospho_memory.saved_lyric()
            if current_lyric != lyric:
                packet["lyric"] = lyric = current_lyric
            if not feedback.empty():
                packet["liked"] = feedback.get()
            color = phospho_mirror.accent()
            if color != accent:
                packet["accent"] = accent = color
            if packet:
                child.stdin.write(json.dumps(packet).encode() + b"\n")
                child.stdin.flush()
            time.sleep(.12)
    except (BrokenPipeError, OSError):
        pass
    finally:
        child.stdin.close()


def window():
    import ctypes
    from ctypes import wintypes
    import math
    import tkinter as tk
    sys.path.insert(0, str(Path(__file__).parent / ".phosphor-deps"))
    from PIL import Image, ImageTk
    try:
        import phospho_bulle
        bubble = phospho_bulle.Bubble()
    except Exception as exc:                       # pas de bulle plutôt que pas de Phospho
        print(f"[PHOSPHO] bulle indisponible : {exc}", file=sys.stderr, flush=True)
        bubble = None

    root = tk.Tk()
    root.withdraw()
    root.title("Phospho")
    root.overrideredirect(True)
    clear = "#fe01fe"
    root.configure(bg=clear)
    root.attributes("-transparentcolor", clear, "-topmost", True)
    work = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(work), 0)
    width, height = 254, 260
    root.geometry(f"{width}x{height}+{max(0, work.right-width-18)}+{max(0, work.bottom-height-8)}")
    canvas = tk.Canvas(root, bg=clear, highlightthickness=0, cursor="hand2")
    canvas.pack(fill="both", expand=True)
    sprite = canvas.create_image(width//2, height-4, anchor="s")
    inbox = queue.SimpleQueue()
    image = rendered = None
    scaled = (None, 0, None)   # (image reçue, largeur, image réduite) : on ne réduit qu'une fois
    last_angle = None
    lean = 0.0
    jump_at = float("-inf")
    jump_height = 0
    speech, speech_id, speech_label, speech_until, accent = "", None, None, 0, "#2bff88"
    speech_voiced = False
    lyric = None
    greeting_until = 0
    liked_until = 0
    like_id = None
    press = None
    dragging = False
    sprite_width = 144
    def read():
        try:
            with open(os.dup(sys.stdin.fileno()), 'rb') as pipe:
                for line in pipe:
                    inbox.put(json.loads(line))
        finally:
            inbox.put(None)

    def update():
        nonlocal image, rendered, last_angle, lean, speech, scaled, speech_id, speech_label, speech_until, accent
        nonlocal like_id, liked_until, greeting_until, speech_voiced, lyric
        while not inbox.empty():
            packet = inbox.get()
            if packet is None:
                root.destroy()
                return
            if "image" in packet:
                with Image.open(io.BytesIO(base64.b64decode(packet["image"]))) as png:
                    image = png.convert("RGBA")
                if root.state() == 'withdrawn':
                    root.deiconify()
            if "speech" in packet:
                said = packet["speech"]
                if speech_voiced and not said["voice_ms"]:
                    speech_until = 0
                speech_voiced = bool(said["voice_ms"])
                if said["text"] and (speech_voiced or said["id"] != speech_id):
                    speech_id, speech, speech_label = said["id"], said["text"], said.get("label")
                    speech_until = time.monotonic() + (said["voice_ms"] / 1000 if speech_voiced else 6)
            if "lyric" in packet:
                lyric = packet["lyric"]
            if "accent" in packet:
                accent = packet["accent"]
            if "like_id" in packet:
                like_id = packet["like_id"]
            if "liked" in packet:
                if packet["liked"]:
                    liked_until = time.monotonic() + 1.8
                else:
                    greeting_until = time.monotonic() + 1.8
        now = time.monotonic()
        show_speech = now < speech_until and (speech_voiced or now >= max(greeting_until, liked_until))
        show_lyric = lyric is not None and not (show_speech and speech_voiced)
        if show_lyric:
            text = lyric["text"]
        elif show_speech:
            text = speech
        elif now < liked_until:
            text = "Je garde ça."
        elif now < greeting_until:
            text = "Coucou !"
        else:
            text = ""
        if bubble is not None:
            # Comme placeBulle() du dashboard : bord gauche à 32 % de Phospho, 8 px au-dessus de sa tête
            ratio = image.height / image.width if image is not None else 386 / 300
            label = speech_label if show_speech and not show_lyric else None
            bubble.show(text if image is not None else "", accent, label)
            bubble.place(root.winfo_rootx() + width/2 - sprite_width*.18,
                         root.winfo_rooty() + height - 5 - sprite_width*ratio)
            bubble.step(now)
        if image is not None:
            px, py = root.winfo_pointerxy()
            dx = px - (canvas.winfo_rootx() + width/2)
            dy = py - (canvas.winfo_rooty() + height-5 - sprite_width*.65)
            proximity = max(0, 1 - math.hypot(dx, dy)/(sprite_width+116))
            target = max(-1, min(1, dx/64)) * proximity
            lean += (target - lean) * .28
            angle = round(-12 * lean)
            if image is not rendered or angle != last_angle:
                if scaled[0] is not image or scaled[1] != sprite_width:
                    size = (sprite_width, round(sprite_width*image.height/image.width))
                    scaled = (image, sprite_width, image if size == image.size
                              else image.resize(size, Image.Resampling.LANCZOS))
                pose = scaled[2]
                pose = pose.rotate(angle, Image.Resampling.BICUBIC, expand=True) if angle else pose.copy()
                # La transparence par couleur de Tk sous Windows est binaire : on découpe
                # après réduction et rotation, sinon les bords se mélangent au fond rose.
                pose.putalpha(pose.getchannel("A").point(_DESKTOP_ALPHA))
                canvas.photo = ImageTk.PhotoImage(pose)
                canvas.itemconfigure(sprite, image=canvas.photo)
                rendered, last_angle = image, angle
            progress = min(1, (now-jump_at)/.45)
            lift = jump_height * math.sin(math.pi * progress)
            canvas.coords(sprite, width/2 + 8*lean, height-5 + 2*math.sin(now*2) - lift)
        root.after(32, update)

    def grab(e):
        nonlocal press, dragging
        press = (e.x_root, e.y_root, root.winfo_x(), root.winfo_y())
        dragging = False
        canvas.grab_set()

    def drag(e):
        nonlocal dragging
        if press is None:
            return
        dx, dy = e.x_root-press[0], e.y_root-press[1]
        if not dragging and math.hypot(dx, dy) < 4:
            return
        dragging = True
        root.geometry(f"+{press[2]+dx}+{press[3]+dy}")

    def release(e):
        nonlocal press, dragging, jump_at, jump_height, greeting_until, like_id
        if press is None:
            return
        canvas.grab_release()
        jump_at = time.monotonic()
        jump_height = 12 if dragging else 22
        if not dragging:
            if like_id:
                print(json.dumps({"like": like_id}), flush=True)
                like_id = None
            else:
                greeting_until = jump_at + 1.8
        press = None
        dragging = False

    def zoom(e):
        nonlocal sprite_width, width, height, rendered
        if not e.delta or press is not None:
            return
        steps = max(-8, min(8, e.delta / 120))
        # 300 = taille de l'image envoyée par la page : au-delà, il faudrait l'agrandir (flou)
        size = max(60, min(300, round(sprite_width * 1.1**steps)))
        if size == sprite_width:
            return
        foot_x, foot_y = root.winfo_x() + width//2, root.winfo_y() + height
        sprite_width = size
        width = max(254, round(size*1.35))
        height = round(size*185/144) + 75
        root.geometry(f"{width}x{height}+{foot_x-width//2}+{foot_y-height}")
        rendered = None

    canvas.bind("<Button-1>", grab)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", release)
    root.bind("<MouseWheel>", zoom)
    canvas.bind("<Double-Button-1>", lambda e: root.destroy())
    menu = tk.Menu(root, tearoff=False)
    menu.add_command(label="Rentrer dans le dashboard", command=root.destroy)
    canvas.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
    threading.Thread(target=read, daemon=True).start()
    print("ready", flush=True)
    update()
    root.mainloop()


if __name__ == "__main__":
    window()

