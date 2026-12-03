"""Écoute sur demande ou au mot « Phospho », transcription et réponse orale dans le venv IA.

Mot de réveil : si models/phospho_wake.npz existe (train_wakeword.py) et que le réglage est actif,
le micro est écouté en continu, en mémoire seulement, pour repérer « Phospho » (phospho_wake.py).
Chaque réveil est d'abord vérifié en silence : Whisper relit les 1,5 s d'avant et doit y entendre
« Phospho » (ou « Hé Phospho »). Sinon c'est un faux réveil : Phospho ne bouge pas, le serveur le compte.
Micro coupé : partie compétitive, réglage coupé, ou pendant qu'il parle. Phospho caché n'écoute que
« Phospho, reviens » (le reste est ignoré par le serveur).
Annonces sans question (fin de minuteur) : le serveur les donne par la même file que le raccourci.

Enregistrer ta voix pour mieux reconnaître « Phospho » : python voice_worker.py --exemples
Voir en direct ce que le détecteur entend (launcher arrêté) : python voice_worker.py --test-reveil
"""
from collections import deque
from functools import lru_cache
from http.client import HTTPException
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
import uuid
import wave
from urllib.request import Request, urlopen

# Une seule tâche de calcul pour OpenBLAS : lancé par le launcher, le chargement de deux OpenBLAS (numpy
# et scipy) qui démarrent chacun tous leurs fils se bloquait (2 décembre). Ce service n'en a pas besoin.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

from phospho_text import TAG, strip_tags

ROOT = Path(__file__).resolve().parent
RATE = 16000
EN_VOICE = "en_GB-northern_english_male-medium"
API_ERRORS = (OSError, ValueError, HTTPException)


def api(action, timeout=6, **body):
    request = Request("http://127.0.0.1:7420/api/voice/" + action, json.dumps(body).encode(),
                      {"Content-Type": "application/json", "X-Phospho-Worker": os.environ["PHOSPHO_VOICE_KEY"]})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


WAKE = re.compile(r"(?:e|ei|ep|dis|o|alo|ok|et|a)?fo?s?fo[a-z]{0,3}")   # formes après sound() : hé → e, hey → ei
# Autres façons dont Whisper écrit ton « Phospho » (journal du 2 décembre, sans indice) :
# Fausse fausse, Fausseful, Fausse-faire, Fous-t-vo, Fousso, Fosso, Pousse-faux, Passe-faux, Pousse-vo.
# La fin du 2e morceau reste courte et sans t : « Fausse photo » reste refusé.
WAKE_WIDE = re.compile(r"(?:e|ei|ep|dis|o|alo|ok|et|a)?(?:f[aeio]?s+[aeio]?t?[fv][aeio]+[sxlrie]{0,3}|fos+o|"
                       r"p[aeio]s+e?[fv]ox?)")

WAKE_VERIFIED = re.compile(r"(?:etil)?fot(?:se(?:voir|fotre)?|soit|sovent)")
WAKE_RECOVERY_FORMS = {"fotsenvoir", "fostil"}  # graphies observées à 23 h 02 le 3 décembre
WAKE_CONFIRMED_PREFIXES = WAKE_RECOVERY_FORMS | {"foxsoir", "fosois"}
WAKE_RECOVERY_SCORE = 0.98
# Réveil déjà confirmé : un ou deux mots en f ou p, puis une ponctuation (« Fausse foi ? J'écoute quoi ? »)
WAKE_LOOSE = re.compile(r"[fp][aeio]{1,2}[st][a-z]{0,6}")


def sound(text):
    """Écriture « à l'oreille » : Phospho, Fosfo, Fous fous, Phos pho, Fus-Fo → fosfo / fosfos."""
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z]", "", t)
    for a, b in (("ph", "f"), ("eau", "o"), ("au", "o"), ("ou", "o"), ("u", "o"), ("h", ""), ("z", "s"), ("y", "i")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t)                  # lettres doublées : ss → s


def _rest(tokens, k):
    return " ".join(tokens[k:]).lstrip(" ,.!?…").strip()


def _strip_once(text, verified):
    """(True, la suite) si un nom reconnu ouvre la phrase, sinon (False, text)."""
    tokens = text.split()
    if verified:
        for k in range(min(5, len(tokens)), 0, -1):
            prefix = sound("".join(tokens[:k]))
            if prefix in WAKE_CONFIRMED_PREFIXES or (k > 1 and WAKE_VERIFIED.fullmatch(prefix)):
                return True, _rest(tokens, k)
    for k in range(1, min(3, len(tokens)) + 1):
        joined = sound("".join(tokens[:k]))
        if WAKE.fullmatch(joined) or WAKE_WIDE.fullmatch(joined):
            return True, _rest(tokens, k)
    return False, text


def split_wake(text, *, verified=False):
    """Retire le nom en tête. Les formes ambiguës exigent un réveil déjà confirmé.

    Après un réveil confirmé, on retire aussi un nom répété (« Faut se... Faut se... ») et, en dernier
    recours, un ou deux mots en f ou p suivis d'une ponctuation (« Fausse foi ? »)."""
    found, rest = _strip_once(text, verified)
    if not verified:
        return found, rest
    if found:
        again, after = _strip_once(rest, True)
        return True, after if again else rest
    head = re.match(r"\s*(\S+(?:\s+\S+)?)\s*[?!,…]|\s*(\S+(?:\s+\S+)?)\.{2,}", text)
    if head:
        words = head.group(1) or head.group(2)
        if WAKE_LOOSE.fullmatch(sound(words)) and text[head.end():].strip():
            return True, text[head.end():].lstrip(" ,.!?…").strip()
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


def cuda_dlls():
    """Rend visibles les bibliothèques CUDA 12 installées par pip (nvidia-cublas-cu12, nvidia-cudnn-cu12) :
    Whisper (CTranslate2) les cherche par leur nom, et pip les range dans site-packages/nvidia/*/bin."""
    import importlib.util
    spec = importlib.util.find_spec("nvidia")
    for base in (spec.submodule_search_locations or []) if spec else []:
        for folder in sorted(Path(base).glob("*/bin")):
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(str(folder))
            if str(folder) not in os.environ.get("PATH", ""):
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


def _english_terms():
    words = {"Ascent", "Bind", "Haven", "Split", "Icebox", "Breeze", "Fracture", "Pearl", "Lotus",
             "Sunset", "Abyss", "Corrode", "ace", "clutch", "ranked", "spike"}
    try:
        agents = json.loads((ROOT / "valorant_agents.json").read_text(encoding="utf-8"))["agents"]
        if isinstance(agents, dict):
            words.update(name for name in agents.values() if isinstance(name, str) and name.strip())
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(word) for word in sorted(words, key=lambda x: (-len(x), x)))
                      + r")(?!\w)", re.IGNORECASE)


ENGLISH_TERMS = _english_terms()


@lru_cache(maxsize=1)
def _title_detector():
    from lingua import Language, LanguageDetectorBuilder

    return LanguageDetectorBuilder.from_languages(Language.FRENCH, Language.ENGLISH).build()


def split_lang(text: str) -> list[tuple[str, str]]:
    """Découpe le texte à lire. Une balise cassée force la lecture en français."""
    tags = list(TAG.finditer(text))
    pairs = list(zip(tags[::2], tags[1::2]))
    if len(tags) % 2 or any(
        opening.group().lower() not in ("<en>", "<titre>")
        or closing.group().lower() != "</" + opening.group()[1:].lower()
        for opening, closing in pairs
    ):
        plain = strip_tags(text)
        return [("fr", plain)] if plain.strip() else []

    parts = []

    def add(language, piece):
        piece = strip_tags(piece)
        if not piece:
            return
        if parts and (parts[-1][0] == language or not piece.strip()):
            previous, last = parts[-1]
            parts[-1] = (previous, last + piece)
        elif piece.strip():
            parts.append((language, piece))

    def add_default(piece):
        cursor = 0
        for match in ENGLISH_TERMS.finditer(piece):
            add("fr", piece[cursor:match.start()])
            add("en", match.group())
            cursor = match.end()
        add("fr", piece[cursor:])

    cursor = 0
    for opening, closing in pairs:
        add_default(text[cursor:opening.start()])
        piece = strip_tags(text[opening.end():closing.start()])
        if opening.group().lower() == "<en>":
            language = "en"
        else:
            detected = _title_detector().detect_language_of(piece)
            language = "en" if detected is not None and detected.name == "ENGLISH" else "fr"
        add(language, piece)
        cursor = closing.end()
    add_default(text[cursor:])
    return [(language, strip_tags(piece)) for language, piece in parts]


class Speech:
    def __init__(self):
        self.whisper = None
        self.gpu = False
        self.voices = {}
        self.english_unavailable = False

    def load(self, gpu=True):
        if self.whisper is not None:
            return
        if gpu:
            cuda_dlls()
        from faster_whisper import WhisperModel
        if gpu:
            try:                                      # carte graphique : bien plus rapide
                model = WhisperModel("small", device="cuda", compute_type="int8_float16", local_files_only=True)
                # transcribe() ne calcule rien tant qu'on ne lit pas les segments : on les lit pour tester vraiment
                list(model.transcribe(np.random.default_rng(0).normal(0, 0.05, RATE).astype(np.float32),
                                      language="fr", beam_size=1)[0])
                self.whisper, self.gpu = model, True
                print("[Voix] Whisper chargé sur la carte graphique", flush=True)
                return
            except Exception as exc:
                print(f"[Voix] Whisper : carte graphique indisponible ({type(exc).__name__}: {str(exc)[:120]})",
                      flush=True)
        threads = max(4, (os.cpu_count() or 4) // 2)
        self.whisper = WhisperModel("small", device="cpu", compute_type="int8",
                                    cpu_threads=threads, local_files_only=True)
        self.gpu = False
        print(f"[Voix] Whisper chargé sur le processeur ({threads} cœurs)", flush=True)

    def transcribe(self, audio, hint=None, words=None):
        """words : nombre de mots-clés au plus à écrire (la vérification n'a besoin que des premiers mots)."""
        if not len(audio):
            return ""
        self.load()
        try:
            return self._transcribe(audio, hint, words)
        except RuntimeError as exc:
            if not getattr(self, "gpu", False):
                raise
            print(f"[Voix] Whisper en panne sur la carte graphique ({str(exc)[:120]}), passage au processeur",
                  flush=True)
            self.whisper = None
            self.load(gpu=False)
            return self._transcribe(audio, hint, words)

    def _transcribe(self, audio, hint, words=None):
        # Vérification : un seul essai (sans les reprises à température plus haute que Whisper tente sur du
        # bruit ou de la musique, jusqu'à 6 fois : c'est ce qui faisait durer certains faux réveils 2,4 s)
        options = {"max_new_tokens": words, "temperature": 0.0} if words else {}
        parts, _ = self.whisper.transcribe(audio, language="fr", beam_size=1, initial_prompt=hint,
                                           condition_on_previous_text=False, without_timestamps=True, **options)
        return " ".join(p.text.strip() for p in parts)

    def load_voice(self, name):
        """Charge une voix Piper une fois par service."""
        if name == EN_VOICE and self.english_unavailable:
            return None
        if name not in self.voices:
            from piper import PiperVoice

            try:
                self.voices[name] = PiperVoice.load(ROOT / "models" / "piper" / (name + ".onnx"))
            except Exception:
                if name != EN_VOICE:
                    raise
                self.english_unavailable = True
                print("[Voix] voix anglaise indisponible", flush=True)
                return None
        return self.voices[name]

    def synth(self, text, settings):
        french = self.load_voice(settings["voice"])
        parts = split_lang(text)
        english = self.load_voice(EN_VOICE) if any(language == "en" for language, _ in parts) else None
        if english is None:
            parts = [("fr", strip_tags(text))]
        rate = french.config.sample_rate
        sounds = []
        options = {}
        speed = settings.get("length_scale", 1.0)
        if speed != 1.0:
            try:
                from piper import SynthesisConfig
                options["syn_config"] = SynthesisConfig(length_scale=speed)
            except (ImportError, TypeError):
                pass  # Les versions plus anciennes gardent la vitesse normale.
        for language, part in parts:
            if not any(char.isalnum() for char in part):
                continue
            voice = english if language == "en" else french
            chunks = list(voice.synthesize(part.strip(), **options))
            if not chunks:
                continue
            audio = np.concatenate([chunk.audio_float_array for chunk in chunks])
            if not audio.size:
                continue
            chunk_rate = chunks[0].sample_rate
            if chunk_rate != rate:
                length = max(1, round(len(audio) * rate / chunk_rate))
                audio = np.interp(np.arange(length) * chunk_rate / rate, np.arange(len(audio)), audio)
            sounds.append(audio)
        if not sounds:
            raise RuntimeError("Réponse sonore vide")
        audio = np.concatenate(sounds)
        if settings["radio"]:
            audio = radio_band(audio, rate)
            audio *= 0.88 + 0.12 * np.cos(2 * np.pi * 42 * np.arange(len(audio)) / rate)
        return np.asarray(audio * settings["volume"], dtype=np.float32), rate


def radio_band(audio, rate, low=300, high=3400):
    """Son « radio » : on garde 300–3 400 Hz, avec des bords adoucis (numpy seul, sans scipy)."""
    spectrum = np.fft.rfft(audio)
    freqs = np.fft.rfftfreq(len(audio), 1 / rate)
    gain = np.clip((freqs - low * 0.7) / (low * 0.3), 0, 1) * np.clip((high * 1.3 - freqs) / (high * 0.3), 0, 1)
    return np.fft.irfft(spectrum * gain, len(audio))


def to_wav(sound, rate):
    if not len(sound) or not np.any(sound):
        raise RuntimeError("Signal vocal vide")
    wav = io.BytesIO()
    with wave.open(wav, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    return wav.getvalue()


LEVEL_STEP = 40


def envelope(audio, rate, step_ms=LEVEL_STEP):
    """Niveau vocal par tranche, codé sur un chiffre de 0 à 9."""
    width = max(1, round(rate * step_ms / 1000))
    audio = np.asarray(audio, dtype=np.float32)
    rms = np.array([np.sqrt(np.mean(audio[i:i + width] ** 2))
                    for i in range(0, len(audio), width)])
    if not len(rms):
        return ""
    peak = np.percentile(rms, 95) or rms.max() or 1
    return "".join(str(int(level)) for level in np.rint(9 * np.clip(rms / peak, 0, 1)))


def _voice_levels(playback_id, **body):
    try:
        api("levels", timeout=0.15, id=playback_id, **body)
    except (*API_ERRORS, KeyError):
        pass  # Une panne d'affichage ne coupe pas la voix.


def _prepare_playback(data, playback_id):
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            samples = np.frombuffer(wav.readframes(wav.getnframes()), "<i2").astype(np.float32)
            levels = envelope(samples, wav.getframerate())
    except (EOFError, wave.Error):
        levels = ""
    if levels:
        _voice_levels(playback_id, step=LEVEL_STEP, levels=levels, start=False)
    return [sys.executable, str(Path(__file__).resolve()), "--jouer", *([playback_id] if levels else [])]


def play_wav(data, playback_id=None):
    """Sous-processus : joue un WAV reçu tel quel (rien à charger, la voix est déjà fabriquée)."""
    import winsound
    if playback_id:
        _voice_levels(playback_id, start=True)
    try:
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    finally:
        if playback_id:
            _voice_levels(playback_id, stop=True)


def play_native(response):
    """Lit le WAV en mémoire sur la sortie Windows par défaut."""
    import winsound
    sound, rate = Speech().synth(response.get("speech_text", response["text"]), response)
    if not len(sound) or not np.any(sound):
        raise RuntimeError("Signal vocal vide")
    wav = io.BytesIO()
    with wave.open(wav, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    winsound.PlaySound(wav.getvalue(), winsound.SND_MEMORY | winsound.SND_NODEFAULT)


def speak_response(response, token, stop, speech=None, data=None):
    for attempt in range(3):
        if stop.is_set():
            return
        try:
            if not api("check", timeout=1, id=token).get("spoken"):
                return
            break
        except API_ERRORS:
            if attempt == 2:
                raise
            if stop.wait(0.25):
                return
    if not data:
        text = response.get("speech_text", response["text"])
        data = to_wav(*(speech or Speech()).synth(text, response))
    args = _prepare_playback(data, token)
    child = None
    try:
        child = subprocess.Popen(args, stdin=subprocess.PIPE,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        child.stdin.write(data)
        child.stdin.close()
        limit = time.monotonic() + 40
        failures = 0
        while child.poll() is None:
            if stop.wait(0.25):
                return
            if time.monotonic() > limit:
                raise TimeoutError("Lecture Windows")
            try:
                allowed = api("check", timeout=1, id=token).get("spoken")
            except API_ERRORS:
                failures += 1
                if failures >= 3 and child.poll() is None:
                    raise
                continue
            if not allowed:
                return
            failures = 0
        if child.returncode:
            raise RuntimeError(f"Lecture Windows interrompue (code {child.returncode})")
    finally:
        try:
            if child is not None:
                if child.poll() is None:
                    child.terminate()
                child.wait()
                if not child.stdin.closed:
                    child.stdin.close()
        finally:
            if args[-1] == token:
                _voice_levels(token, stop=True)


SMOOTH = 3                  # blocs de 80 ms pour lisser le niveau du son (fin de phrase)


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
    # Avec de la musique, le micro n'est jamais sous 0,008. Chaque coup de basse dépassait l'ancien seuil
    # (2,5 × le quart le plus calme) : Phospho croyait que tu parlais encore et attendait 8 s.
    # Le niveau est donc lissé sur 3 blocs (240 ms) et comparé à 2 × le niveau médian d'avant le réveil.
    # Réglage choisi sur 78 essais (tes extraits de musique + tes enregistrements) : jamais coupé avant la fin,
    # jamais 8 s, arrêt environ 0,8 s après la dernière syllabe.
    chunk = phospho_wake.CHUNK
    levels = [np.sqrt(np.mean(preroll[i:i + chunk] ** 2)) for i in range(0, len(preroll) - chunk + 1, chunk)]
    smooth = [float(np.mean(levels[max(0, j - SMOOTH + 1):j + 1])) for j in range(len(levels))]
    floor = float(np.median(smooth)) if smooth else 0.0
    loud = max(0.008, floor * 2.0)
    recent = deque(levels[-(SMOOTH - 1):], maxlen=SMOOTH)
    for i in range(blocks):
        if pending:
            samples = pending.pop(0)
        else:
            if i % 4 == 0 and not allowed():
                return None
            data, _ = stream.read(phospho_wake.CHUNK)
            samples = data[:, 0].copy()
        frames.append(samples)
        recent.append(float(np.sqrt(np.mean(samples ** 2))))
        if i < 4:                                     # la fin du mot « Phospho » ne compte pas
            continue
        if np.mean(recent) >= loud:
            heard, silent = True, 0
        else:
            silent += 1
        if heard and silent >= 8 or not heard and i >= 44:
            break
    return np.concatenate(frames)


LOG = ROOT / "phospho_voice_log.jsonl"
LOG_MAX = 5 * 1024 * 1024


def journal(entry):
    """Journal complet temporaire (activé côté serveur pour 7 jours) : une ligne par demande ou faux réveil."""
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            LOG.replace(LOG.with_name(LOG.name + ".1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), **entry}, ensure_ascii=False) + "\n")
    except OSError:
        pass


AUTO_NEGATIVES = 300


def keep_false_wake(clip):
    """Garde le son d'un faux réveil où Whisper n'a entendu aucune parole (musique, bruit) comme contre-exemple
    pour train_wakeword.py. Seulement pendant le journal temporaire, 300 au plus. Renvoie le nom du fichier."""
    folder = ROOT / "models" / "phospho_exemples"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if len(list(folder.glob("non_auto_*.wav"))) >= AUTO_NEGATIVES:
            return ""
        path = folder / f"non_auto_{time.strftime('%Y%m%d_%H%M%S')}.wav"
        with wave.open(str(path), "wb") as out:
            out.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(clip, -1, 1) * 32767).astype("<i2").tobytes())
        return path.name
    except OSError:
        return ""


def interact(token, speech, stop, wake=None, woke_at=None, info=None):
    """Une demande. wake = (flux du micro, son d'avant le réveil, blocs déjà lus) quand c'est le mot « Phospho »
    qui l'a lancée (réveil déjà vérifié). woke_at : l'heure du réveil, pour le relevé des temps.
    info : ce que le réveil sait déjà (note, texte de la vérification, journal actif), pour le journal."""
    import sounddevice as sd
    entry = {"type": "demande", "source": "réveil" if wake is not None else "raccourci", **(info or {})}
    log_on = entry.pop("journal", False)
    times = [("vérification", woke_at)] if woke_at else []
    times.append(("écoute", time.monotonic()))
    def allowed():
        return not stop.is_set() and api("check", id=token).get("ok")
    note = ""
    stage = "micro"
    try:
        if not allowed():
            return
        audio = capture(allowed) if wake is None else capture_after_wake(wake[0], wake[1], allowed, wake[2])
        if audio is None or not api("thinking", id=token).get("ok"):
            return
        stage = "transcription"
        times.append(("transcription", time.monotonic()))
        text = speech.transcribe(audio)
        entry["transcription"] = text
        entry["durée son"] = round(len(audio) / RATE, 1)
        times.append(("réponse", time.monotonic()))
        if wake is not None:
            text = split_wake(text, verified=True)[1]
        entry["demande"] = text
        if not text.strip() and wake is None:
            note = "Aucune parole reconnue sur " + sd.query_devices(kind="input")["name"]
        # La réponse peut passer par Ollama (quelques secondes, plus s'il doit recharger le modèle)
        stage = "réponse"
        response = api("heard", timeout=95, id=token, text=text)
        reply = response.get("text")
        entry.update(réponse=strip_tags(reply) if reply is not None else None, voie=response.get("voie"))
        log_on = log_on or bool(response.get("journal"))
        if response.get("spoken"):
            stage = "voix"
            times.append(("voix", time.monotonic()))
            data = to_wav(*speech.synth(response.get("speech_text", response["text"]), response))
            times.append(("lecture", time.monotonic()))
            stage = "lecture Windows"
            speak_response(response, token, stop, speech, data)
    except Exception as exc:
        note = f"Erreur {stage} ({type(exc).__name__})"
        if isinstance(exc, sd.PortAudioError):
            note += f" : {exc}"
        print(f"[Voix] {note}", flush=True)
    finally:
        times.append(("fin", time.monotonic()))
        steps = " · ".join(f"{a} {b - t:.1f} s" for (a, t), (_, b) in zip(times, times[1:])
                           if a != "lecture")          # la lecture dure le temps de la phrase : pas utile
        if len(times) > 2:
            print(f"[Voix] temps : {steps}", flush=True)
        if log_on:
            entry["temps"] = {a: round(b - t, 2) for (a, t), (_, b) in zip(times, times[1:]) if a != "lecture"}
            if note:
                entry["erreur"] = note
            journal(entry)
        try:
            api("done", id=token, note=note)
        except API_ERRORS as exc:
            print(f"[Voix] fin de demande non transmise ({type(exc).__name__})", flush=True)


class Wake:
    """Écoute continue du mot « Phospho » quand le serveur l'autorise (vérifié chaque seconde)."""

    def __init__(self):
        self.detector = None
        self.error = ""
        self.retry_at = 0.0
        self.checked = -10.0
        self.ok = False
        self.threshold = 0.0
        self.announced = False
        self.voice_name = "fr_FR-tom-medium"
        self.journal = False

    def ready(self):
        import phospho_wake
        if self.error:
            if time.monotonic() < self.retry_at:
                return False
            self.error = ""
        return phospho_wake.MODEL.is_file()

    def allowed(self):
        now = time.monotonic()
        if now - self.checked >= 1:
            self.checked = now
            try:
                answer = api("wake_ok", model=self.ready(), error=self.error)
            except API_ERRORS:
                answer = {}
            self.ok = bool(answer.get("ok"))
            self.threshold = float(answer.get("seuil") or 0)
            self.voice_name = answer.get("voix") or self.voice_name
            self.journal = bool(answer.get("journal"))
        return self.ok

    def listen(self, orders, stop, speech):
        """Écoute jusqu'à un réveil, une demande au raccourci, ou une coupure."""
        import faulthandler
        first = not self.announced
        def say(step):
            if first:
                print(f"[Voix] réveil : {step}…", flush=True)
        # Si la mise en route dure plus de 45 s, on écrit où chaque fil est bloqué (diagnostic)
        if first:
            faulthandler.dump_traceback_later(45, exit=False)
        step = "chargement du micro (sounddevice)"
        try:
            say(step)
            import sounddevice as sd
            step = "chargement du détecteur"
            say(step)
            import phospho_wake
            if self.detector is None:
                self.detector = phospho_wake.Detector()
            self.detector.threshold = self.threshold or self.detector.head.threshold
            self.detector.reset()
            step = "chargement de Whisper"
            say(step)
            speech.load()                             # Whisper prêt avant d'ouvrir le micro : vérification rapide
            step = "écoute du micro"
            step = "chargement de la voix"
            say(step)
            try:
                speech.load_voice(self.voice_name)
                speech.load_voice(EN_VOICE)
            except Exception as exc:                 # la voix française se chargera à la première réponse
                print(f"[Voix] voix Piper pas préchargée ({type(exc).__name__})", flush=True)
            step = "écoute du micro"
            say("ouverture du micro")
            self._listen(orders, stop, speech, sd, phospho_wake)
        except Exception as exc:
            faulthandler.cancel_dump_traceback_later()
            self.detector = None
            self.error = f"{step} : {type(exc).__name__}: {exc}"[:160]
            self.retry_at = time.monotonic() + 30
            print(f"[Voix] mot de réveil en panne ({self.error})", flush=True)

    def _listen(self, orders, stop, speech, sd, phospho_wake):
        before = deque(maxlen=int(1.5 * RATE / phospho_wake.CHUNK) + 1)
        with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=phospho_wake.CHUNK) as stream:
            if not self.announced:
                self.announced = True
                import faulthandler
                faulthandler.cancel_dump_traceback_later()
                print(f"[Voix] mot de réveil prêt : micro « {sd.query_devices(kind='input')['name']} », "
                      f"seuil {self.detector.threshold:.2f}", flush=True)
            while not stop.is_set() and orders.empty() and self.allowed():
                started = time.monotonic()
                data, _ = stream.read(phospho_wake.CHUNK)
                if time.monotonic() - started > 2:
                    print("[Voix] le micro ne renvoie plus de son (plus de 2 s d'attente)", flush=True)
                block = data[:, 0].copy()
                before.append(block)
                if not self.detector.process(block):
                    continue
                woke_at = time.monotonic()
                said, after, heard, clip = self.verify(stream, np.concatenate(before), speech)
                checked = round(time.monotonic() - woke_at, 2)
                try:
                    order = api("wake" if said else "wake_faux", score=round(self.detector.score, 3))
                except API_ERRORS as exc:
                    self.checked = -10.0
                    print(f"[Voix] serveur vocal indisponible ({type(exc).__name__})", flush=True)
                    return
                if not said:
                    if self.journal:
                        saved = keep_false_wake(clip) if not heard.strip() else ""
                        journal({"type": "faux réveil", "note réveil": round(self.detector.score, 3),
                                 "vérification": heard, "durée vérification": checked, "gardé": saved})
                    # Les blocs lus pendant Whisper font partie du même flux micro.
                    for captured in after:
                        before.append(captured)
                        self.detector.process(captured, allow_wake=False)
                    continue                          # Phospho ne bouge pas, on continue d'écouter
                if order.get("id"):
                    interact(order["id"], speech, stop, wake=(stream, np.concatenate(before), after), woke_at=woke_at,
                             info={"note réveil": round(self.detector.score, 3), "vérification": heard,
                                   "journal": self.journal})
                self.checked = -10.0
                return

    def verify(self, stream, heard, speech):
        """Whisper relit le son du réveil pendant qu'on continue de lire le micro (rien n'est perdu).
        Renvoie (« Phospho » entendu ?, blocs lus pendant ce temps)."""
        import phospho_wake
        # Le détecteur se déclenche parfois avant la fin du mot : 0,3 s de plus pour que Whisper l'entende en entier
        after = [stream.read(phospho_wake.CHUNK)[0][:, 0].copy() for _ in range(4)]
        padding = np.zeros(RATE // 4, np.float32)
        clip = np.concatenate([heard, *after, padding])
        strong = self.detector is not None and self.detector.score >= WAKE_RECOVERY_SCORE
        result = {}
        def run():
            try:
                text = speech.transcribe(clip, words=8)
                result.update(text=text, said=split_wake(text)[0])
                if strong and not result["said"] and text.strip():
                    if sound(text) in WAKE_RECOVERY_FORMS:
                        result["said"] = True
                    elif len(heard) > RATE:
                        # Un contexte plus court peut retrouver le nom que Whisper a sauté.
                        # On exige toujours le nom dans cette seconde transcription.
                        focus = np.concatenate([heard[-RATE:], *after[:4], padding])
                        retry = speech.transcribe(focus, words=8)
                        if split_wake(retry)[0]:
                            result.update(text=retry, said=True)
            except Exception as exc:
                result["text"] = ""
                print(f"[Voix] vérification impossible ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        while worker.is_alive() and len(after) < 60:
            data, _ = stream.read(phospho_wake.CHUNK)
            after.append(data[:, 0].copy())
        worker.join(5)
        text = result.get("text", "")
        return result.get("said", False), after, text, clip


def say_aloud(order, speech):
    """Synthèse et lecture d’une annonce spontanée, micro fermé."""
    try:
        expires_at = order.get("expires_at", float("inf"))
        if time.time() >= expires_at:
            return
        data = to_wav(*speech.synth(order["say"], order))
        if time.time() >= expires_at:
            return
        playback_id = "annonce-" + uuid.uuid4().hex
        args = _prepare_playback(data, playback_id)
        child = None
        try:
            child = subprocess.Popen(args, stdin=subprocess.PIPE,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            child.stdin.write(data)
            child.stdin.close()
            child.wait(timeout=40)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait()
        finally:
            _voice_levels(playback_id, stop=True)
    except Exception as exc:
        print(f"[Voix] annonce impossible ({type(exc).__name__}: {exc})", flush=True)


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
    print("[Voix] service vocal démarré", flush=True)
    orders = queue.Queue()
    threading.Thread(target=poll_orders, args=(orders, stop), daemon=True).start()
    speech = Speech()
    try:
        settings = api("settings")
        if settings.get("spoken") and settings.get("voice"):
            speech.load_voice(settings["voice"])
    except Exception as exc:
        print(f"[Voix] voix Piper pas préchargée ({type(exc).__name__})", flush=True)
    wake = Wake()
    while not stop.is_set():
        try:
            try:
                order = orders.get(timeout=0.5)
            except queue.Empty:
                order = None
            if order and not stop.is_set() and order.get("say"):
                say_aloud(order, speech)
            elif order and not stop.is_set():
                interact(order["id"], speech, stop)
            elif wake.allowed():
                wake.listen(orders, stop, speech)
        except Exception as exc:
            print(f"[Voix] {type(exc).__name__}: {exc}", flush=True)
            stop.wait(1)


def test_wake(seconds=60):
    """Diagnostic : micro utilisé, niveau du son, note du détecteur, et ce que Whisper entend à chaque réveil."""
    import sounddevice as sd
    import phospho_wake
    det = phospho_wake.Detector()
    print("Micro :", sd.query_devices(kind="input")["name"])
    print(f"Seuil du modèle : {det.threshold:.2f}. Dis « Phospho » plusieurs fois ({seconds} s, Ctrl+C pour arrêter).")
    speech = Speech()
    speech.load()
    before = deque(maxlen=int(1.5 * RATE / phospho_wake.CHUNK) + 1)
    peak, level, last = 0.0, 0.0, time.monotonic()
    end = time.monotonic() + seconds
    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=phospho_wake.CHUNK) as stream:
        while time.monotonic() < end:
            data, _ = stream.read(phospho_wake.CHUNK)
            block = data[:, 0].copy()
            before.append(block)
            level = max(level, float(np.abs(block).max()))
            woke = det.process(block)
            peak = max(peak, det.score)
            if woke:
                extra = [stream.read(phospho_wake.CHUNK)[0][:, 0].copy() for _ in range(4)]
                clip = np.concatenate([*before, *extra, np.zeros(RATE // 4, np.float32)])
                text = speech.transcribe(clip, words=8)
                print(f"  RÉVEIL (note {det.score:.2f}) : Whisper entend « {text} » -> "
                      + ("accepté" if split_wake(text)[0] else "refusé"), flush=True)
            if time.monotonic() - last >= 1:
                db = 20 * np.log10(level + 1e-9)
                print(f"  niveau max {db:6.1f} dB   note max {peak:.2f}", flush=True)
                peak, level, last = 0.0, 0.0, time.monotonic()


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
    elif sys.argv[1:2] == ["--jouer"]:
        play_wav(sys.stdin.buffer.read(), sys.argv[2] if len(sys.argv) > 2 else None)
    elif sys.argv[1:] == ["--exemples"]:
        record_examples()
    elif sys.argv[1:] == ["--test-reveil"]:
        test_wake()
    else:
        main()
