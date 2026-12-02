"""Écoute sur demande ou au mot « Phospho », transcription et réponse orale dans le venv IA.

Mot de réveil : si models/phospho_wake.npz existe (train_wakeword.py) et que le réglage est actif,
le micro est écouté en continu, en mémoire seulement, pour repérer « Phospho » (phospho_wake.py).
Chaque réveil est d'abord vérifié en silence : Whisper relit les 1,5 s d'avant et doit y entendre
« Phospho » (ou « Hé Phospho »). Sinon c'est un faux réveil : Phospho ne bouge pas, le serveur le compte.
Micro coupé : Phospho caché, partie compétitive, réglage coupé, ou pendant qu'il parle.

Enregistrer ta voix pour mieux reconnaître « Phospho » : python voice_worker.py --exemples
"""
from collections import deque
import json
import io
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
import unicodedata
import wave
from urllib.request import Request, urlopen

import numpy as np

ROOT = Path(__file__).resolve().parent
RATE = 16000


def api(action, **body):
    request = Request("http://127.0.0.1:7420/api/voice/" + action, json.dumps(body).encode(),
                      {"Content-Type": "application/json", "X-Phospho-Worker": os.environ["PHOSPHO_VOICE_KEY"]})
    with urlopen(request, timeout=6) as response:
        return json.load(response)


WAKE = re.compile(r"(?:he|eh|hey|hep|dis|oh|allo|ok|et|ah)?(?:ph|f)o(?:s|ss|z)(?:ph|f)?(?:o|os|oh|au|aux|eau|ot|or|ore|ort)")


def split_wake(text):
    """(True, la suite) si la phrase commence par « Phospho » (ou « Hé Phospho »…), sinon (False, text)."""
    tokens = text.split()
    for k in range(1, min(3, len(tokens)) + 1):
        joined = unicodedata.normalize("NFKD", "".join(tokens[:k]).lower()).encode("ascii", "ignore").decode()
        if WAKE.fullmatch(re.sub(r"[^a-z]", "", joined)):
            return True, " ".join(tokens[k:]).lstrip(" ,.!?…").strip()
    return False, text


def capture(allowed):
    import sounddevice as sd
    frames = []
    heard = False
    silent = 0
    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32") as stream:
        for i in range(80):
            if i % 3 == 0 and not allowed():
                return None
            data, _ = stream.read(RATE // 10)
            samples = data[:, 0].copy()
            frames.append(samples)
            if np.sqrt(np.mean(samples ** 2)) >= 0.008:
                heard, silent = True, 0
            else:
                silent += 1
            if heard and silent >= 8:
                break
    return np.concatenate(frames) if heard else np.empty(0, dtype=np.float32)


class Speech:
    def __init__(self):
        self.whisper = None
        self.voice = None
        self.name = None

    def load(self):
        if self.whisper is None:
            from faster_whisper import WhisperModel
            self.whisper = WhisperModel("small", device="cpu", compute_type="int8",
                                        cpu_threads=4, local_files_only=True)

    def transcribe(self, audio):
        if not len(audio):
            return ""
        self.load()
        parts, _ = self.whisper.transcribe(audio, language="fr", beam_size=1,
                                           condition_on_previous_text=False)
        return " ".join(p.text.strip() for p in parts)

    def synth(self, text, settings):
        from piper import PiperVoice
        name = settings["voice"]
        if name != self.name:
            self.voice = PiperVoice.load(ROOT / "models" / "piper" / (name + ".onnx"))
            self.name = name
        chunks = list(self.voice.synthesize(text))
        if not chunks:
            raise RuntimeError("Réponse sonore vide")
        rate = chunks[0].sample_rate
        audio = np.concatenate([c.audio_float_array for c in chunks])
        if settings["radio"]:
            from scipy.signal import butter, sosfilt
            band = butter(2, [300, 3400], fs=rate, btype="bandpass", output="sos")
            audio = sosfilt(band, audio)
            audio *= 0.88 + 0.12 * np.cos(2 * np.pi * 42 * np.arange(len(audio)) / rate)
        return np.asarray(audio * settings["volume"], dtype=np.float32), rate


def play_native(response):
    """Lit le WAV en mémoire sur la sortie Windows par défaut."""
    import winsound
    sound, rate = Speech().synth(response["text"], response)
    if not len(sound) or not np.any(sound):
        raise RuntimeError("Signal vocal vide")
    wav = io.BytesIO()
    with wave.open(wav, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    winsound.PlaySound(wav.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)


def speak_response(response, token, stop):
    if stop.is_set() or not api("check", id=token).get("spoken"):
        return
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--parler"],
                             stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        child.stdin.write(json.dumps(response).encode())
        child.stdin.close()
        limit = time.monotonic() + 40
        while child.poll() is None:
            if stop.wait(0.25) or not api("check", id=token).get("spoken"):
                return
            if time.monotonic() > limit:
                raise TimeoutError("Lecture Windows")
        if child.returncode:
            raise RuntimeError(f"Lecture Windows interrompue (code {child.returncode})")
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait()
        if not child.stdin.closed:
            child.stdin.close()


def capture_after_wake(stream, preroll, allowed, after=()):
    """Suite d'un réveil, sur le même flux : attend la demande (3,5 s au plus), puis 0,8 s de silence.
    Les 1,5 s d'avant le réveil (le mot lui-même) restent devant. after : les blocs déjà lus pendant
    la vérification, qui comptent comme la suite."""
    import phospho_wake
    frames = [preroll]
    heard = False
    silent = 0
    blocks = int(8 * RATE / phospho_wake.CHUNK)
    pending = list(after)
    for i in range(blocks):
        if pending:
            samples = pending.pop(0)
        else:
            if i % 4 == 0 and not allowed():
                return None
            data, _ = stream.read(phospho_wake.CHUNK)
            samples = data[:, 0].copy()
        frames.append(samples)
        if i < 4:                                     # la fin du mot « Phospho » ne compte pas
            continue
        if np.sqrt(np.mean(samples ** 2)) >= 0.008:
            heard, silent = True, 0
        else:
            silent += 1
        if heard and silent >= 10 or not heard and i >= 44:
            break
    return np.concatenate(frames)


def interact(token, speech, stop, wake=None):
    """Une demande. wake = (flux du micro, son d'avant le réveil, blocs déjà lus) quand c'est le mot « Phospho »
    qui l'a lancée (réveil déjà vérifié)."""
    import sounddevice as sd
    def allowed():
        return not stop.is_set() and api("check", id=token).get("ok")
    note = ""
    stage = "micro"
    try:
        if not allowed():
            return
        audio = capture(allowed) if wake is None else capture_after_wake(*wake, allowed)
        if audio is None or not api("thinking", id=token).get("ok"):
            return
        stage = "transcription"
        text = speech.transcribe(audio)
        if wake is not None:
            text = split_wake(text)[1]                # le réveil est déjà vérifié : on enlève juste « Phospho »
        if not text.strip() and wake is None:
            note = "Aucune parole reconnue sur " + sd.query_devices(kind="input")["name"]
        response = api("heard", id=token, text=text)
        if response.get("spoken"):
            stage = "lecture Windows"
            speak_response(response, token, stop)
    except Exception as exc:
        note = f"Erreur {stage} ({type(exc).__name__})"
        if isinstance(exc, sd.PortAudioError):
            note += f" : {exc}"
        print(f"[Voix] {note}", flush=True)
    finally:
        api("done", id=token, note=note)


class Wake:
    """Écoute continue du mot « Phospho » quand le serveur l'autorise (vérifié chaque seconde)."""

    def __init__(self):
        self.detector = None
        self.error = ""
        self.checked = -10.0
        self.ok = False
        self.threshold = 0.0

    def ready(self):
        import phospho_wake
        return not self.error and phospho_wake.MODEL.is_file()

    def allowed(self):
        now = time.monotonic()
        if now - self.checked >= 1:
            self.checked = now
            try:
                answer = api("wake_ok", model=self.ready(), error=self.error)
            except (OSError, ValueError):
                answer = {}
            self.ok = bool(answer.get("ok"))
            self.threshold = float(answer.get("seuil") or 0)
        return self.ok

    def listen(self, orders, stop, speech):
        """Écoute jusqu'à un réveil, une demande au raccourci, ou une coupure."""
        import sounddevice as sd
        import phospho_wake
        try:
            if self.detector is None:
                self.detector = phospho_wake.Detector()
        except Exception as exc:
            self.error = f"{type(exc).__name__}: {exc}"[:160]
            print(f"[Voix] mot de réveil indisponible : {self.error}", flush=True)
            return
        self.detector.threshold = self.threshold or self.detector.head.threshold
        self.detector.reset()
        speech.load()                                 # Whisper prêt avant d'ouvrir le micro : vérification rapide
        before = deque(maxlen=int(1.5 * RATE / phospho_wake.CHUNK) + 1)
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=phospho_wake.CHUNK) as stream:
            while not stop.is_set() and orders.empty() and self.allowed():
                data, _ = stream.read(phospho_wake.CHUNK)
                block = data[:, 0].copy()
                before.append(block)
                if not self.detector.process(block):
                    continue
                said, after = self.verify(stream, np.concatenate(before), speech)
                if not said:
                    api("wake_faux", score=round(self.detector.score, 3))
                    continue                          # Phospho ne bouge pas, on continue d'écouter
                order = api("wake", score=round(self.detector.score, 3))
                if order.get("id"):
                    interact(order["id"], speech, stop, wake=(stream, np.concatenate(before), after))
                self.checked = -10.0
                return

    def verify(self, stream, heard, speech):
        """Whisper relit le son du réveil pendant qu'on continue de lire le micro (rien n'est perdu).
        Renvoie (« Phospho » entendu ?, blocs lus pendant ce temps)."""
        import phospho_wake
        result = {}
        def run():
            try:
                result["text"] = speech.transcribe(heard)
            except Exception as exc:
                result["text"] = ""
                print(f"[Voix] vérification impossible ({type(exc).__name__})", flush=True)
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        after = []
        while worker.is_alive() and len(after) < 60:
            data, _ = stream.read(phospho_wake.CHUNK)
            after.append(data[:, 0].copy())
        worker.join(5)
        return split_wake(result.get("text", ""))[0], after


def poll_orders(orders, stop):
    """Demandes du raccourci clavier (appel long côté serveur)."""
    while not stop.is_set():
        try:
            order = api("cmd")
            if order:
                orders.put(order)
        except (OSError, ValueError):
            stop.wait(1)


def main():
    stop = threading.Event()
    def parent_closed():
        os.read(sys.stdin.fileno(), 1)
        stop.set()
    threading.Thread(target=parent_closed, daemon=True).start()
    orders = queue.Queue()
    threading.Thread(target=poll_orders, args=(orders, stop), daemon=True).start()
    speech = Speech()
    wake = Wake()
    while not stop.is_set():
        try:
            try:
                order = orders.get(timeout=0.5)
            except queue.Empty:
                order = None
            if order and not stop.is_set():
                interact(order["id"], speech, stop)
            elif wake.allowed():
                wake.listen(orders, stop, speech)
        except (OSError, ValueError) as exc:
            print(f"[Voix] {type(exc).__name__}: {exc}", flush=True)
            stop.wait(1)


EXAMPLES = ROOT / "models" / "phospho_exemples"
SAY_YES = ["Phospho"] * 4 + ["Phospho !", "Phospho ?", "Hé Phospho", "Hé Phospho", "Phospho (doucement)",
           "Phospho (fort)", "Phospho (en t'éloignant du micro)", "Phospho, c'est quoi ce son ?",
           "Phospho, cache-toi", "Phospho (vite)", "Phospho (lentement)"]
SAY_NO = ["C'est quoi ce son ?", "Envoie-moi la photo.", "La photo est floue.", "Phoenix flash mid.",
          "Mets les paroles.", "On fait une pause ?", "Sophie arrive.", "Allez, on se concentre."]


def record_examples():
    """Enregistre ta voix (avec ton accord, dans models/phospho_exemples) pour l'entraînement du mot de réveil."""
    EXAMPLES.mkdir(parents=True, exist_ok=True)
    plan = [("oui", t) for t in SAY_YES] + [("non", t) for t in SAY_NO]
    print(f"{len(plan)} enregistrements, dans {EXAMPLES}. Entrée pour chaque phrase, Ctrl+C pour arrêter.")
    start = len(list(EXAMPLES.glob("*.wav")))
    for n, (kind, text) in enumerate(plan, 1):
        input(f"\n[{n}/{len(plan)}] Appuie sur Entrée, puis dis : {text}")
        audio = capture(lambda: True)
        if audio is None or not len(audio):
            print("  Rien entendu, on passe.")
            continue
        path = EXAMPLES / f"{kind}_{start + n:03d}.wav"
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        print(f"  OK ({len(audio) / RATE:.1f} s)")
    print("\nFini. Relance l'entraînement : .phospho-ia\\Scripts\\python.exe train_wakeword.py")


if __name__ == "__main__":
    if sys.argv[1:] == ["--parler"]:
        play_native(json.load(sys.stdin.buffer))
    elif sys.argv[1:] == ["--exemples"]:
        record_examples()
    else:
        main()
