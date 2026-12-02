"""Écoute sur demande, transcription et réponse orale dans le venv IA."""
import json
import io
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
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

    def transcribe(self, audio):
        if not len(audio):
            return ""
        if self.whisper is None:
            from faster_whisper import WhisperModel
            self.whisper = WhisperModel("small", device="cpu", compute_type="int8",
                                        cpu_threads=4, local_files_only=True)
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


def interact(token, speech, stop):
    import sounddevice as sd
    def allowed():
        return not stop.is_set() and api("check", id=token).get("ok")
    note = ""
    stage = "micro"
    try:
        if not allowed():
            return
        audio = capture(allowed)
        if audio is None or not api("thinking", id=token).get("ok"):
            return
        stage = "transcription"
        text = speech.transcribe(audio)
        if not text.strip():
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


def main():
    stop = threading.Event()
    def parent_closed():
        os.read(sys.stdin.fileno(), 1)
        stop.set()
    threading.Thread(target=parent_closed, daemon=True).start()
    speech = Speech()
    while not stop.is_set():
        try:
            order = api("cmd")
            if order and not stop.is_set():
                interact(order["id"], speech, stop)
        except (OSError, ValueError):
            stop.wait(1)


if __name__ == "__main__":
    if sys.argv[1:] == ["--parler"]:
        play_native(json.load(sys.stdin.buffer))
    else:
        main()
