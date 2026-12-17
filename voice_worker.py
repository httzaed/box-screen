"""Écoute sur demande ou au mot « Phospho », transcription et réponse orale dans le venv IA.

Mot de réveil : si models/phospho_wake.npz existe (train_wakeword.py) et que le réglage est actif,
le micro écoute « Phospho » en mémoire seulement pendant les 30 s suivant une activité clavier ou souris.
Chaque réveil est d'abord vérifié en silence : Whisper relit les 1,5 s d'avant et doit y entendre
« Phospho » (ou « Hé Phospho »). Sinon c'est un faux réveil : Phospho ne bouge pas, le serveur le compte.
Micro coupé : partie compétitive, réglage coupé, ou pendant qu'il parle. Phospho caché n'écoute que
« Phospho, reviens » (le reste est ignoré par le serveur).
Annonces sans question (fin de minuteur) : le serveur les donne par la même file que le raccourci.

Fenêtre de réponse (6 décembre) : après une réponse, le micro reste ouvert quelques secondes sans le mot
« Phospho » (durée donnée par le serveur). Si tu parles, c'est une nouvelle demande ; sinon il se rendort.
Garde-fous : seulement avec le micro Input 1 de la MiniFuse (l'entrée Windows par défaut reçoit aussi la musique),
0,5 s ignorée au début (fin de sa propre voix), il faut 240 ms de voix plus forte que le fond, les phrases que
Whisper invente sur du bruit sont jetées, et le serveur fait taire Phospho si la phrase n'est pas pour lui.
6 échanges à la suite au plus. Pour la couper : "suite": false dans phospho_voice.json.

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
import voix_holo
from windows_input import user_idle

ROOT = Path(__file__).resolve().parent
RATE = 16000
WAKE_IDLE_LIMIT = 30
PENDING_DELAY = 10
EN_VOICE = "en_GB-northern_english_male-medium"
API_ERRORS = (OSError, ValueError, HTTPException)
# Entrée physique du micro sur la MiniFuse, sans le loopback. L'entrée Windows par défaut recevait aussi
# la musique du PC (loopback) : Whisper entendait la chanson plus que toi et ratait « Phospho » (5 décembre).
MIC_NAME = "input 1 (minifuse"


def mic_device(sd):
    """Numéro du micro à ouvrir : « Input 1 (Minifuse 1) » si la carte est là, sinon l'entrée par défaut (None)."""
    return find_input(sd, MIC_NAME)


# Ce qui part vers les enceintes (branchées sur le Realtek de la carte mère) : le casque, sur la MiniFuse,
# ne fait pas d'écho, il n'y a rien à retirer pour lui.
SPEAKERS_NAMES = ("mixage stéréo", "stereo mix")
FRAME = RATE // 100                     # l'annuleur d'écho travaille par tranches de 10 ms


def find_input(sd, *names):
    """Numéro d'une entrée dont le nom contient un des names, en MME d'abord (il convertit tout seul en 16 kHz),
    sinon WASAPI. None si absente. WDM-KS est ignoré : il liste aussi les entrées désactivées dans Windows,
    qui refusent ensuite de s'ouvrir (« Invalid device », 5 décembre)."""
    try:
        devices = list(sd.query_devices())
        apis = list(sd.query_hostapis())
        found = [i for i, d in enumerate(devices)
                 if any(name in str(d["name"]).lower() for name in names) and d["max_input_channels"] > 0]
        for api in ("MME", "WASAPI"):
            for i in found:
                if api in apis[devices[i]["hostapi"]]["name"]:
                    return i
        return None
    except Exception:
        return None


def wasapi_16k(sd, device):
    """Réglage pour ouvrir une entrée WASAPI en 16 kHz (Windows convertit). None si ce n'est pas du WASAPI."""
    try:
        api = sd.query_hostapis(sd.query_devices(device)["hostapi"])["name"]
        return sd.WasapiSettings(auto_convert=True) if "WASAPI" in api else None
    except Exception:
        return None


class Mic:
    """Le micro, avec la musique des enceintes retirée (5 décembre).

    « Mixage stéréo » (Realtek) donne le son exact envoyé aux enceintes. L'annuleur d'écho de WebRTC
    (celui de Meet ou Discord, via le paquet livekit) s'en sert pour retirer du micro ce qui vient
    des enceintes. read() renvoie deux colonnes : 0 = micro nettoyé (Whisper, fin de phrase),
    1 = micro brut (le détecteur du mot « Phospho », entraîné sur le son brut).
    Sans « Mixage stéréo » ou sans livekit : une seule colonne, le micro brut, comme avant."""

    def __init__(self, sd, blocksize=0):
        self.stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=blocksize,
                                     device=mic_device(sd))
        self.ref = None
        self.apm = None
        self.music = 0.0                          # niveau de la musique des enceintes (dernier bloc)
        if mic_device(sd) is None:
            return
        ref_device = find_input(sd, *SPEAKERS_NAMES)
        if ref_device is None:
            print("[Voix] « Mixage stéréo » introuvable : active-le dans Windows (Son > Enregistrement) "
                  "pour retirer la musique des enceintes", flush=True)
            return
        try:
            from livekit.rtc import AudioFrame, AudioProcessingModule
            self.AudioFrame = AudioFrame
            self.apm = AudioProcessingModule(echo_cancellation=True, high_pass_filter=True)
            self.far = deque()
            self.far_lock = threading.Lock()
            self.ref = sd.InputStream(samplerate=RATE, channels=2, dtype="float32", device=ref_device,
                                      callback=self._far, extra_settings=wasapi_16k(sd, ref_device))
        except Exception as exc:
            self.apm = self.ref = None
            print(f"[Voix] annuleur d'écho indisponible ({type(exc).__name__}: {str(exc)[:100]})", flush=True)

    def _far(self, data, frames, when, status):
        with self.far_lock:
            self.far.extend(data.mean(axis=1).tolist())
            while len(self.far) > RATE:              # plus d'1 s de retard : on rattrape (rare)
                for _ in range(RATE - RATE // 5):
                    self.far.popleft()

    @property
    def cleaning(self):
        return self.apm is not None

    def __enter__(self):
        self.inner = self.stream.__enter__()
        if self.ref is not None:
            try:
                self.ref.__enter__()
            except Exception as exc:
                self.apm = self.ref = None
                print(f"[Voix] mixage stéréo illisible, micro brut ({type(exc).__name__}: {str(exc)[:100]})", flush=True)
        return self

    def __exit__(self, *exc):
        if self.ref is not None:
            try:
                self.ref.__exit__(*exc)
            except Exception:
                pass
        return self.stream.__exit__(*exc)

    def _frame(self, samples):
        frame = self.AudioFrame.create(RATE, 1, FRAME)
        np.frombuffer(frame.data, np.int16)[:] = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
        return frame

    def read(self, n):
        data, overflow = self.inner.read(n)
        if self.apm is None or n % FRAME:
            return data, overflow
        raw = data[:, 0].astype(np.float32)
        with self.far_lock:
            take = min(len(self.far), n)
            far = np.array([self.far.popleft() for _ in range(take)], np.float32)
        far = np.concatenate([far, np.zeros(n - take, np.float32)])
        self.music = float(np.sqrt(np.mean(far ** 2)))
        clean = np.empty(n, np.float32)
        try:
            for i in range(0, n, FRAME):
                self.apm.process_reverse_stream(self._frame(far[i:i + FRAME]))
                near = self._frame(raw[i:i + FRAME])
                self.apm.process_stream(near)
                clean[i:i + FRAME] = np.frombuffer(near.data, np.int16) / 32768
        except Exception as exc:
            self.apm = None
            print(f"[Voix] annuleur d'écho en panne, micro brut ({type(exc).__name__})", flush=True)
            return data, overflow
        return np.stack([clean, raw], axis=1), overflow


def mic_name(sd, device):
    try:
        return sd.query_devices(device)["name"] if device is not None else sd.query_devices(kind="input")["name"]
    except Exception:
        return "?"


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
# Squelette (consonnes seules, p et v comptés comme f) : « Pousseful », « Faut se voter », « Pousse-vous ? »
# donnent tous f-s-f. Accepté seulement si le détecteur est très sûr (journal du 3 au 5 décembre :
# 4 vrais appels rattrapés, 1 faux réveil de plus en 38 h).
WAKE_SKELETON = re.compile(r"ft?st?f")
WAKE_SKELETON_FULL = re.compile(r"ft?st?f[lrstx]{0,2}")
WAKE_SKELETON_SCORE = 0.98


def sound_plain(text):
    """Minuscules sans accents, pour comparer une phrase entière."""
    text = unicodedata.normalize("NFKD", str(text).lower().replace("’", "'"))
    return "".join(char for char in text if not unicodedata.combining(char))


def sound(text):
    """Écriture « à l'oreille » : Phospho, Fosfo, Fous fous, Phos pho, Fus-Fo → fosfo / fosfos."""
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"(?<=[a-z])4", "for", t)                # « Fus4 » : Whisper écrit « four » en chiffre (5/12)
    t = re.sub(r"[^a-z]", "", t)
    for a, b in (("ph", "f"), ("eau", "o"), ("au", "o"), ("ou", "o"), ("u", "o"), ("h", ""), ("z", "s"), ("y", "i")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t)                  # lettres doublées : ss → s


def skeleton(text):
    """Consonnes de sound(text), avec p, v et b ramenés à f : « Pousse-vous » → fsfs."""
    s = re.sub(r"[aeio]", "", sound(text)).translate(str.maketrans("pvb", "fff"))
    return re.sub(r"(.)\1+", r"\1", s)


def skeleton_wake(text):
    """Les trois premiers mots commencent par f-s-f."""
    return bool(WAKE_SKELETON.match(skeleton("".join(text.split()[:3]))))


def _rest(tokens, k):
    return " ".join(tokens[k:]).lstrip(" ,.!?…").strip()


def _skeleton_end(tokens, first):
    """Plus grand k (≤ 3, à partir de first) où les k premiers mots forment le squelette f-s-f du nom."""
    best = 0
    for k in range(first, min(3, len(tokens)) + 1):
        if WAKE_SKELETON_FULL.fullmatch(skeleton("".join(tokens[:k]))):
            best = k
    return best


def _strip_once(text, verified):
    """(True, la suite) si un nom reconnu ouvre la phrase, sinon (False, text)."""
    tokens = text.split()
    if verified:
        for k in range(min(5, len(tokens)), 0, -1):
            prefix = sound("".join(tokens[:k]))
            if prefix in WAKE_CONFIRMED_PREFIXES or (k > 1 and WAKE_VERIFIED.fullmatch(prefix)):
                # « Faut se voter. » : la forme connue s'arrête à « Faut se », le squelette va jusqu'au point.
                # Pas si la forme connue finit déjà sur une ponctuation (« Faut se... Faut se... »).
                if not re.search(r"[.,!?…]$", tokens[k - 1]):
                    k = max(k, _skeleton_end(tokens, k + 1))
                return True, _rest(tokens, k)
    for k in range(1, min(3, len(tokens)) + 1):
        joined = sound("".join(tokens[:k]))
        if WAKE.fullmatch(joined) or WAKE_WIDE.fullmatch(joined):
            return True, _rest(tokens, k)
    if verified:
        k = _skeleton_end(tokens, 1)                      # « Pousse-vous ? T'es gentil. »
        if k:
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
    with Mic(sd) as stream:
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


PRONONCIATIONS = (
    (re.compile(r"\bH[ée]di\b", re.I), "Édi"),   # Hedi se dit « édi », sans h
)


def prononcer(text: str) -> str:
    """Réécrit les mots que Piper prononce mal, juste avant la synthèse."""
    for motif, son in PRONONCIATIONS:
        text = motif.sub(son, text)
    return text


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


# Les demandes passent par un Whisper plus gros quand il est installé (py -3.12 ia_setup.py whisper) et que la
# carte graphique marche : « small » écrivait « Bouloré », « Baskia », « Tu m'en peux te boulonner »
# (5 décembre). La vérification du réveil reste sur « small », plus rapide.
# Mettre "" pour garder « small » partout.
BIG_MODEL = "large-v3"          # depuis la 4090 (13 décembre) ; avant : large-v3-turbo
# Réveil déjà confirmé : l'indice fait écrire « Phospho » correctement en tête, et split_wake le retire.
ASK_HINT = "Phospho ?"
EN_MIN = 0.75               # anglais seulement si le gros Whisper en est sûr, sinon français
WAKE_TAIL = 0.2             # s : le nom peut finir un peu après le déclenchement du détecteur


class Speech:
    def __init__(self):
        self.whisper = None
        self.big = None                       # le gros Whisper des demandes, ou None
        self.big_tried = False
        self.big_fini = False                 # vrai quand l'essai du gros Whisper est fini (chargé ou non)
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

    def load_big(self):
        """Charge le gros Whisper des demandes, sur la carte graphique seulement. Absent ou en panne : on garde
        « small » et rien d'autre ne change. Un seul essai par service."""
        if getattr(self, "big", None) is not None or getattr(self, "big_tried", False) or not BIG_MODEL:
            return
        self.load()
        self.big_tried = True
        if not self.gpu:
            self.big_fini = True
            return
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel(BIG_MODEL, device="cuda", compute_type="int8_float16", local_files_only=True)
            list(model.transcribe(np.random.default_rng(0).normal(0, 0.05, RATE).astype(np.float32),
                                  language="fr", beam_size=1)[0])
            self.big = model
            print(f"[Voix] Whisper {BIG_MODEL} chargé pour les demandes", flush=True)
        except Exception as exc:
            self.big = None
            print(f"[Voix] Whisper {BIG_MODEL} pas chargé, les demandes restent sur small "
                  f"({type(exc).__name__}: {str(exc)[:120]}). Pour l'installer : py -3.12 ia_setup.py whisper",
                  flush=True)
        finally:
            self.big_fini = True

    def language(self, audio):
        """(« en » si le gros Whisper est sûr d'entendre de l'anglais, sinon « fr » ; note de l'anglais)."""
        try:
            probs = dict(self.big.detect_language(audio)[2])
            english, french = float(probs.get("en", 0)), float(probs.get("fr", 0))
        except Exception:
            return "fr", None
        return ("en" if english >= EN_MIN and english > french else "fr"), round(english, 2)

    def ask(self, audio, wake_end=None):
        """Transcrit une demande. wake_end : la seconde où finit le mot « Phospho » dans audio (None au raccourci).
        Renvoie (texte, infos pour le journal : modèle, langue)."""
        if not len(audio):
            return "", {}
        self.load()
        self.load_big()
        hint = ASK_HINT if wake_end is not None else None
        names = None                                  # la liste des noms, si Hedi l'a allumée (phospho_noms.py)
        try:
            import phospho_noms
            if phospho_noms.actif():
                names = phospho_noms.indice(wake_end is not None)
        except Exception as exc:
            print(f"[Voix] liste des noms illisible ({type(exc).__name__})", flush=True)
        big = getattr(self, "big", None)
        if big is not None:
            try:
                # La langue se lit sur la demande, sans le nom devant (s'il reste au moins 1 s de son)
                start = int((wake_end or 0) * RATE)
                language, english = self.language(audio[start:] if len(audio) - start >= RATE else audio)
                text = self._transcribe(audio, names or hint, model=big, language=language, beam=5)
                if names and phospho_noms.recopie(text, names):      # il a recopié la liste : on relit sans elle
                    text = self._transcribe(audio, hint, model=big, language=language, beam=5)
                return text, {"whisper": BIG_MODEL, "langue": language, "anglais": english}
            except Exception as exc:
                print(f"[Voix] Whisper {BIG_MODEL} en panne ({type(exc).__name__}: {str(exc)[:120]}), "
                      "retour à small", flush=True)
                self.big = None
        return self.transcribe(audio, hint), {"whisper": "small", "langue": "fr"}

    def after_wake(self, audio, wake_end, language="fr"):
        """Dernier recours quand le nom n'a pas été reconnu en tête de la demande (« Faut que je fasse voir. Tu
        penses quoi de Bolloré ? ») : Whisper date chaque mot, et on ne garde que ceux dits après le réveil.
        None si aucun mot ne tombe pendant le réveil, ou si la datation échoue : la demande reste telle quelle."""
        model = getattr(self, "big", None) or self.whisper
        try:
            parts, _ = model.transcribe(audio, language=language, beam_size=1, word_timestamps=True,
                                        condition_on_previous_text=False)
            words = [w for part in parts for w in (part.words or [])]
        except Exception as exc:
            print(f"[Voix] mots non datés ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
            return None
        kept = [w.word for w in words if (w.start + w.end) / 2 >= wake_end]
        if not words or len(kept) == len(words):
            return None
        return "".join(kept).lstrip(" ,.!?…").strip()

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

    def _transcribe(self, audio, hint, words=None, *, model=None, language="fr", beam=1):
        # Vérification : un seul essai (sans les reprises à température plus haute que Whisper tente sur du
        # bruit ou de la musique, jusqu'à 6 fois : c'est ce qui faisait durer certains faux réveils 2,4 s)
        options = {"max_new_tokens": words, "temperature": 0.0} if words else {}
        parts, _ = (model or self.whisper).transcribe(audio, language=language, beam_size=beam, initial_prompt=hint,
                                                      condition_on_previous_text=False, without_timestamps=True,
                                                      **options)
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
        humeur, text = extraire_humeur(text)
        if settings.get("kyutai", True) and KYUTAI.pret():
            try:
                audio, rate = KYUTAI.dire(prononcer(strip_tags(text)), humeur)
                return self._finir(audio, rate, settings)
            except Exception as exc:          # Piper prend le relais
                print(f"[Voix] Kyutai en panne ({type(exc).__name__}: {str(exc)[:120]}), Piper prend la phrase",
                      flush=True)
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
            if language != "en":
                part = prononcer(part)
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
        return self._finir(np.concatenate(sounds), rate, settings)

    @staticmethod
    def _finir(audio, rate, settings):
        """L'effet (l'hologramme, réglage « radio »), puis le volume."""
        if settings["radio"]:
            audio = effet(audio, rate)
        return np.asarray(np.asarray(audio, dtype=np.float32) * settings["volume"], dtype=np.float32), rate


def effet(audio, rate):
    """La voix de Phospho en hologramme (13 décembre ; avant : l'effet radio, radio_band)."""
    return voix_holo.hologramme(audio, rate)


# ── Kyutai (Pocket TTS) : la voix de Phospho depuis le 13 décembre ──────────────────────────────────────────
# Pocket TTS copie la voix ET le ton d'un extrait de quelques secondes. Les extraits de Phospho sont dans
# models/voix_phospho/ (hors git), un par fichier : le début du nom donne l'humeur (calme1.wav, excite3.wav,
# agace2.wav). Pour chaque phrase, un extrait de l'humeur voulue est tiré au hasard (la voix varie un peu).
# Humeur : un mot entre crochets au tout début du texte, [calme], [excite] ou [agace] ; sans mot, calme.
# Kyutai tourne dans son propre processus (voix_serveur.py, environnement .phospho-voix/, port 7424), sur le
# processeur : la carte graphique reste au ménage et à Valorant. Sans .phospho-voix, sans extrait, ou en panne :
# Piper, comme avant. Installé par : .phospho-voix/Scripts/python.exe -m pip install pocket-tts (le modèle qui
# copie les voix demande un compte Hugging Face : hf auth login, avec .phospho-voix/Scripts/hf.exe).
VOIX_DOSSIER = ROOT / "models" / "voix_phospho"
HUMEURS = ("calme", "excite", "agace")
HUMEUR_DEFAUT = "calme"
VOIX_PYTHON = ROOT / ".phospho-voix" / "Scripts" / "python.exe"
VOIX_URL = "http://127.0.0.1:7424"
ATTENTE_KYUTAI = 240        # s : chargement de voix_serveur.py (le premier lancement télécharge le modèle)
ATTENTE_WHISPER = 180       # s : Kyutai se charge après Whisper (voir Kyutai.demarrer), au plus tard après ce délai
HUMEUR_TAG = re.compile(r"^\s*\[(calme|excite|excité|agace|agacé)\]\s*", re.IGNORECASE)


def extraire_humeur(text):
    """(humeur, texte sans le mot d'humeur). Sans mot : (None, texte)."""
    match = HUMEUR_TAG.match(text or "")
    if not match:
        return None, text
    mot = unicodedata.normalize("NFKD", match.group(1).lower()).encode("ascii", "ignore").decode()
    return mot, text[match.end():]


class Kyutai:
    """Le service vocal parle à voix_serveur.py, lancé avec l'environnement .phospho-voix/ (port 7424).
    Chargé ici même, pocket_tts restait bloqué à l'import de scipy (13 décembre) : il vit donc à part."""

    def __init__(self, dossier=VOIX_DOSSIER):
        self.dossier = Path(dossier)
        self.processus = None
        self.ok = False
        self.essai = False

    def pret(self):
        return self.ok and (self.processus is None or self.processus.poll() is None)

    def demarrer(self, attendre=None, delai=ATTENTE_WHISPER):
        """Lance voix_serveur.py une fois Whisper chargé (delai secondes au plus), dans un fil à part :
        Piper parle en attendant."""
        if self.essai:
            return
        self.essai = True
        threading.Thread(target=self._charger, args=(attendre, delai), daemon=True).start()

    def _charger(self, attendre=None, delai=ATTENTE_WHISPER):
        fin = time.monotonic() + delai
        while attendre is not None and not attendre() and time.monotonic() < fin:
            time.sleep(0.5)
        if not (self.dossier.is_dir() and any(self.dossier.glob("*.wav"))):
            print(f"[Voix] Kyutai : aucun extrait dans {self.dossier}, Piper garde la parole", flush=True)
            return
        if not VOIX_PYTHON.exists():
            print(f"[Voix] Kyutai : {VOIX_PYTHON} absent, Piper garde la parole", flush=True)
            return
        env = {k: v for k, v in os.environ.items()
               if k not in ("HF_HOME", "XDG_CACHE_HOME", "TORCH_HOME", "OPENBLAS_NUM_THREADS")}
        atelier = str(ROOT / ".phospho-ia").lower()       # pas les programmes de l'atelier IA dans son PATH
        env["PATH"] = os.pathsep.join(d for d in env.get("PATH", "").split(os.pathsep)
                                      if not d.lower().startswith(atelier))
        print("[Voix] Kyutai : lancement de voix_serveur.py…", flush=True)
        try:
            self.processus = subprocess.Popen([str(VOIX_PYTHON), str(ROOT / "voix_serveur.py"),
                                               "--parent", str(os.getpid())], cwd=ROOT, env=env,
                                              stdin=subprocess.DEVNULL,
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            print(f"[Voix] Kyutai pas lancé ({exc}), Piper garde la parole", flush=True)
            return
        fin = time.monotonic() + ATTENTE_KYUTAI
        while time.monotonic() < fin and self.processus.poll() is None:
            try:
                with urlopen(VOIX_URL + "/etat", timeout=2) as reponse:
                    if json.load(reponse).get("pret"):
                        self.ok = True
                        return
            except (OSError, ValueError):
                pass
            time.sleep(1)
        code = self.processus.poll()
        print(f"[Voix] Kyutai pas prêt à temps ({'arrêté, code ' + str(code) if code is not None else 'toujours en route'})"
              ", Piper garde la parole", flush=True)

    def dire(self, texte, humeur=None):
        if not any(c.isalnum() for c in texte):
            raise RuntimeError("Réponse sonore vide")
        return self._demander(texte, humeur)

    def _demander(self, texte, humeur):
        corps = json.dumps({"texte": texte, "humeur": humeur}).encode()
        demande = Request(VOIX_URL + "/dire", corps, {"Content-Type": "application/json"})
        with urlopen(demande, timeout=30) as reponse:
            donnees = reponse.read()
        with wave.open(io.BytesIO(donnees), "rb") as w:
            son = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32767
            return son, w.getframerate()


KYUTAI = Kyutai()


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


def _duree(data):
    """Secondes de son d'un WAV, 0 s'il est illisible."""
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            return w.getnframes() / w.getframerate()
    except (EOFError, wave.Error, ZeroDivisionError, TypeError):
        return 0


def speak_response(response, token, stop, speech=None, data=None):
    """Lit la réponse. Renvoie True si elle a été lue jusqu'au bout, False si elle a été coupée."""
    for attempt in range(3):
        if stop.is_set():
            return False
        try:
            if not api("check", timeout=1, id=token).get("spoken"):
                return False
            break
        except API_ERRORS:
            if attempt == 2:
                raise
            if stop.wait(0.25):
                return False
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
        limit = time.monotonic() + max(40, _duree(data) + 15)   # une longue réponse se lit en entier
        failures = 0
        while child.poll() is None:
            if stop.wait(0.1):
                return False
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
                return False
            failures = 0
        if child.returncode:
            raise RuntimeError(f"Lecture Windows interrompue (code {child.returncode})")
        return True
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


# Parler plus tôt (13 décembre) : avec Kyutai, la première phrase est fabriquée seule et lue tout de suite,
# pendant que le reste se fabrique. Avant, Phospho attendait toute la réponse (4 s pour 10 s de voix).
PREMIER_MIN = 25            # caractères au moins dans le premier morceau (« À quel point ? » seul serait trop court)
FIN_PHRASE = re.compile(r"(?<=[.!?…])\s+")


def deux_morceaux(texte):
    """(première phrase, le reste) ; le reste vaut "" s'il n'y a qu'une phrase."""
    phrases = [p for p in FIN_PHRASE.split(texte.strip()) if p]
    premier = []
    while phrases and (not premier or len(" ".join(premier)) < PREMIER_MIN):
        premier.append(phrases.pop(0))
    return " ".join(premier), " ".join(phrases)


def parler(response, token, stop, speech, times=None):
    """Fabrique la voix et la lit. Avec Kyutai et plusieurs phrases : la première d'abord (lue dès qu'elle est
    prête), le reste fabriqué pendant ce temps. times : on y ajoute ("lecture", heure) au début de la lecture."""
    texte = response.get("speech_text", response["text"])
    humeur, corps = extraire_humeur(texte)
    premier, reste = deux_morceaux(corps)
    if not reste or not (response.get("kyutai", True) and KYUTAI.pret()):
        data = to_wav(*speech.synth(texte, response))
        if times is not None:
            times.append(("lecture", time.monotonic()))
        return speak_response(response, token, stop, speech, data)
    mot = f"[{humeur}] " if humeur else ""
    suite = {}
    def fabriquer():
        try:
            suite["data"] = to_wav(*speech.synth(mot + reste, response))
        except Exception as exc:
            suite["erreur"] = exc
    fil = threading.Thread(target=fabriquer, daemon=True)
    data = to_wav(*speech.synth(mot + premier, response))
    fil.start()                                   # après le premier : le serveur de voix fait une phrase à la fois
    if times is not None:
        times.append(("lecture", time.monotonic()))
    if not speak_response(response, token, stop, speech, data):
        return False
    fil.join(timeout=60)
    if "data" not in suite:
        if "erreur" in suite:
            print(f"[Voix] fin de la réponse pas lue ({type(suite['erreur']).__name__})", flush=True)
        return False
    return speak_response(response, token, stop, speech, suite["data"])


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


BLOCK = RATE * 8 // 100     # 80 ms, comme les blocs du détecteur (un multiple des tranches de l'annuleur d'écho)
SUITE_MAX = 6               # échanges à la suite au plus sans redire « Phospho »
SUITE_WARMUP = 6            # blocs d'ouverture (0,5 s) qui mesurent le fond : fin de la voix de Phospho, annuleur d'écho qui se cale
SUITE_JETES = 2             # ceux-là seulement sont perdus. Avant le 17 décembre, les 6 l'étaient : « Tu sais quoi sur moi ? »
                            # arrivait « C'est quoi sur moi ? » quand Hedi enchaînait vite
SUITE_AVANT = 12            # blocs gardés devant les premiers mots (environ 1 s)
SUITE_START = 3             # blocs forts à la suite pour dire « Hedi parle » (240 ms)
SUITE_FLOOR_MAX = 0.03      # le fond mesuré à l'ouverture ne compte pas au-delà (Hedi a déjà commencé à parler)
# Phrases que Whisper écrit tout seul sur du bruit ou du silence (sous-titres de vidéos de son entraînement)
SUITE_GHOSTS = re.compile(r"sous[- ]?titr|amara\.org|merci d'avoir regarde|abonnez[- ]vous|a bientot pour une nouvelle video")


def _level(samples):
    return float(np.sqrt(np.mean(samples ** 2)))


def capture_follow(allowed, seconds):
    """Fenêtre de réponse : le micro reste ouvert `seconds` secondes après la réponse de Phospho.
    Si Hedi parle, renvoie sa phrase (jusqu'à 0,65 s de silence, 8 s au plus). Personne ne parle : tableau vide.
    Écoute coupée, ou pas de micro dédié : None."""
    import sounddevice as sd
    if mic_device(sd) is None:
        return None
    with Mic(sd, BLOCK) as stream:
        warm = [stream.read(BLOCK)[0][:, 0].copy() for _ in range(SUITE_WARMUP)]
        floor = min(float(np.median([_level(b) for b in warm])), SUITE_FLOOR_MAX)
        loud = max(0.008, floor * 2.0)                # même règle que capture_after_wake : 2 × le fond
        frames = deque(warm[SUITE_JETES:], maxlen=SUITE_AVANT)   # ce qui précède les premiers mots reste devant
        run = 0
        for i in range(int(seconds * RATE / BLOCK)):
            if i % 4 == 0 and not allowed():
                return None
            samples = stream.read(BLOCK)[0][:, 0].copy()
            frames.append(samples)
            run = run + 1 if _level(samples) >= loud else 0
            if run >= SUITE_START:
                break
        else:
            return np.empty(0, dtype=np.float32)
        frames = list(frames)
        recent = deque((_level(f) for f in frames[-SMOOTH:]), maxlen=SMOOTH)
        silent = 0
        for i in range(int(8 * RATE / BLOCK)):
            if i % 4 == 0 and not allowed():
                return None
            samples = stream.read(BLOCK)[0][:, 0].copy()
            frames.append(samples)
            recent.append(_level(samples))
            silent = 0 if np.mean(recent) >= loud else silent + 1
            if silent >= 8:
                break
    return np.concatenate(frames)


def follow_up(speech, stop, seconds):
    """Après une réponse : tant que Hedi enchaîne, chaque phrase est une nouvelle demande, sans le mot « Phospho ».
    seconds : la durée de la fenêtre donnée par le serveur (0 : pas de fenêtre)."""
    import sounddevice as sd
    turns = 0
    while seconds and turns < SUITE_MAX and not stop.is_set():
        if mic_device(sd) is None:                    # pas de micro dédié : l'entrée par défaut entend la musique
            return
        try:
            order = api("suite")
        except API_ERRORS:
            return
        if not order.get("id"):
            return
        seconds = interact(order["id"], speech, stop, suite=float(order.get("s") or seconds))
        turns += 1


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


_signature = {"modele": None}


def signature(audio):
    """La signature de la voix qui vient de parler (voix_empreinte.py), pour phospho_qui. {} si Hedi n'a pas appris sa
    voix à Phospho (voix/hedi.json), s'il y a trop peu de parole, ou en cas de panne : tout marche comme avant."""
    if not (ROOT / "voix" / "hedi.json").is_file():
        return {}
    try:
        import voix_empreinte
        if _signature["modele"] is None:
            _signature["modele"] = voix_empreinte.Signature()
        e, duree = _signature["modele"].empreinte(audio)
        return {} if e is None else {"empreinte": [round(float(x), 5) for x in e], "parole": round(duree, 2)}
    except Exception as exc:
        print(f"[Voix] signature impossible ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        return {}


def interact(token, speech, stop, wake=None, woke_at=None, info=None, suite=None):
    """Une demande. wake = (flux du micro, son d'avant le réveil, blocs déjà lus) quand c'est le mot « Phospho »
    qui l'a lancée (réveil déjà vérifié). woke_at : l'heure du réveil, pour le relevé des temps.
    info : ce que le réveil sait déjà (note, texte de la vérification, journal actif), pour le journal.
    suite : durée en secondes de la fenêtre de réponse quand la demande vient d'elle (sans le mot « Phospho »).
    Renvoie la durée de la fenêtre de réponse à ouvrir ensuite (0 ou None : aucune)."""
    import sounddevice as sd
    entry = {"type": "demande", "source": "suite" if suite else "réveil" if wake is not None else "raccourci",
             **(info or {})}
    log_on = entry.pop("journal", False)
    follow = 0
    quiet = False                                     # fenêtre de réponse restée vide : ni note ni journal
    times = [("vérification", woke_at)] if woke_at else []
    times.append(("écoute", time.monotonic()))
    def allowed():
        return not stop.is_set() and api("check", id=token).get("ok")
    note = ""
    stage = "micro"
    try:
        if not allowed():
            return
        if suite:
            audio = capture_follow(allowed, suite)
            if audio is None or not len(audio):       # personne n'a enchaîné : il se rendort sans rien dire
                quiet = True
                return
        else:
            audio = capture(allowed) if wake is None else capture_after_wake(wake[0], wake[1], allowed, wake[2])
        if audio is None or not api("thinking", id=token).get("ok"):
            return
        stage = "transcription"
        times.append(("transcription", time.monotonic()))
        # Le nom finit autour du déclenchement du détecteur, donc à la fin du son d'avant le réveil
        wake_end = None if wake is None else len(wake[1]) / RATE + WAKE_TAIL
        text, how = speech.ask(audio, wake_end)
        entry["transcription"] = text
        entry.update(how)
        entry["durée son"] = round(len(audio) / RATE, 1)
        if wake is not None:
            found, rest = split_wake(text, verified=True)
            if not found and text.strip():
                later = speech.after_wake(audio, wake_end, how.get("langue", "fr"))
                if later is not None:
                    rest = later
                    entry["nom retiré"] = "au temps"
            text = rest
        times.append(("réponse", time.monotonic()))
        entry["demande"] = text
        if suite and (not text.strip() or SUITE_GHOSTS.search(sound_plain(text))):
            entry["voie"] = "suite (bruit)"           # du bruit, ou une phrase inventée par Whisper : rien à dire
            return
        if not text.strip() and wake is None:
            note = "Aucune parole reconnue sur " + mic_name(sd, mic_device(sd))
        # La réponse peut passer par Ollama (quelques secondes, plus s'il doit recharger le modèle)
        stage = "réponse"
        response = api("heard", timeout=95, id=token, text=text, **signature(audio))
        reply = response.get("text")
        entry.update(réponse=strip_tags(reply) if reply is not None else None, voie=response.get("voie"))
        log_on = log_on or bool(response.get("journal"))
        if response.get("qui"):
            entry["qui"] = response["qui"]
        if response.get("spoken"):
            stage = "voix"
            times.append(("voix", time.monotonic()))
            stage = "lecture Windows"
            parler(response, token, stop, speech, times)
        follow = float(response.get("suite") or 0)    # la fenêtre de réponse, si le serveur en veut une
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
        if log_on and not quiet:
            entry["temps"] = {a: round(b - t, 2) for (a, t), (_, b) in zip(times, times[1:]) if a != "lecture"}
            if note:
                entry["erreur"] = note
            journal(entry)
        try:
            if api("done", id=token, note=note).get("coupe") is True:
                follow = 0                            # Hedi a cliqué sur Phospho : la conversation s'arrête là
        except API_ERRORS as exc:
            print(f"[Voix] fin de demande non transmise ({type(exc).__name__})", flush=True)
    return follow


def wake_input_recent():
    idle = user_idle()
    return idle is not None and idle < WAKE_IDLE_LIMIT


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
        self.via_hint = False                 # dernier réveil accepté grâce à l'indice (journal)
        self.after_raw = self.raw_clip = None
        self.voice_name = "fr_FR-tom-medium"
        self.journal = False
        self.pending = None                 # (heure, empreintes) d'un faux réveil pas encore gardé
        self.suite = 0                      # fenêtre de réponse à ouvrir après la dernière demande (secondes)

    def _window(self):
        """Les 16 empreintes que la tête vient de noter, ou None."""
        try:
            window = self.detector.stream.window()
        except Exception:
            return None
        return window.copy() if isinstance(window, np.ndarray) else None

    def _keep(self, kind, window):
        if window is None:
            return
        try:
            import phospho_wake
            phospho_wake.save_print(kind, window)
        except Exception as exc:
            print(f"[Voix] empreinte pas gardée ({type(exc).__name__})", flush=True)

    def _flush(self, force=False):
        """Un faux réveil devient contre-exemple après 10 s sans vrai réveil (sinon c'était sans doute toi
        qui t'y reprenais)."""
        if self.pending and (force or time.monotonic() - self.pending[0] > PENDING_DELAY):
            self._keep("non", self.pending[1])
            self.pending = None

    def ready(self):
        import phospho_wake
        if self.error:
            if time.monotonic() < self.retry_at:
                return False
            self.error = ""
        return phospho_wake.MODEL.is_file()

    def allowed(self):
        active = wake_input_recent()
        now = time.monotonic()
        if now - self.checked >= 1:
            self.checked = now
            try:
                answer = api("wake_ok", model=self.ready(), error=self.error, active=active)
            except API_ERRORS:
                answer = {}
            self.ok = bool(answer.get("ok"))
            self.threshold = float(answer.get("seuil") or 0)
            self.voice_name = answer.get("voix") or self.voice_name
            self.journal = bool(answer.get("journal"))
        return active and self.ok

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
            speech.load_big()                         # prêt avant la première demande ; ne lève jamais
            step = "écoute du micro"
            if wake_input_recent():
                say("ouverture du micro")
                self._listen(orders, stop, speech, sd, phospho_wake)
        except Exception as exc:
            self.detector = None
            self.error = f"{step} : {type(exc).__name__}: {exc}"[:160]
            self.retry_at = time.monotonic() + 30
            print(f"[Voix] mot de réveil en panne ({self.error})", flush=True)
        finally:
            if first:
                faulthandler.cancel_dump_traceback_later()

    def _listen(self, orders, stop, speech, sd, phospho_wake):
        before = deque(maxlen=int(1.5 * RATE / phospho_wake.CHUNK) + 1)
        device = mic_device(sd)
        before_raw = deque(maxlen=before.maxlen)
        with Mic(sd, phospho_wake.CHUNK) as stream:
            if not self.announced:
                self.announced = True
                import faulthandler
                faulthandler.cancel_dump_traceback_later()
                print(f"[Voix] mot de réveil prêt : micro « {mic_name(sd, device)} », "
                      f"seuil {self.detector.threshold:.2f}, musique des enceintes "
                      f"{'retirée' if stream.cleaning else 'pas retirée'}", flush=True)
            while not stop.is_set() and orders.empty() and self.allowed():
                started = time.monotonic()
                data, _ = stream.read(phospho_wake.CHUNK)
                if not wake_input_recent():
                    return
                if time.monotonic() - started > 2:
                    print("[Voix] le micro ne renvoie plus de son (plus de 2 s d'attente)", flush=True)
                block = data[:, 0].copy()                 # nettoyé (Whisper)
                before.append(block)
                before_raw.append(data[:, -1].copy())
                if self.pending:
                    self._flush()
                if not self.detector.process(data[:, -1].copy()):   # brut (détecteur)
                    continue
                woke_at = time.monotonic()
                window = self._window()
                self.after_raw = self.raw_clip = None
                said, after, heard, clip = self.verify(stream, np.concatenate(before), speech,
                                                       np.concatenate(before_raw) if stream.cleaning else None)
                if said:
                    self.pending = None                   # le faux réveil d'avant était sûrement toi
                    self._keep("oui", window)
                elif window is not None and not skeleton_wake(heard):
                    self._flush(force=True)
                    self.pending = (time.monotonic(), window)
                checked = round(time.monotonic() - woke_at, 2)
                try:
                    order = api("wake" if said else "wake_faux", score=round(self.detector.score, 3))
                except API_ERRORS as exc:
                    self.checked = -10.0
                    print(f"[Voix] serveur vocal indisponible ({type(exc).__name__})", flush=True)
                    return
                if not said:
                    if self.journal:
                        saved = keep_false_wake(self.raw_clip if self.raw_clip is not None else clip) \
                            if not heard.strip() else ""
                        journal({"type": "faux réveil", "note réveil": round(self.detector.score, 3),
                                 "vérification": heard, "durée vérification": checked, "gardé": saved,
                                 "musique": round(stream.music, 4)})
                    # Les blocs lus pendant Whisper font partie du même flux micro.
                    raws = self.after_raw if self.after_raw and len(self.after_raw) == len(after) else after
                    for captured, raw in zip(after, raws):
                        before.append(captured)
                        before_raw.append(raw)
                        self.detector.process(raw, allow_wake=False)
                    continue                          # Phospho ne bouge pas, on continue d'écouter
                if order.get("id"):
                    self.suite = interact(order["id"], speech, stop, wake=(stream, np.concatenate(before), after),
                                          woke_at=woke_at,
                                          info={"note réveil": round(self.detector.score, 3), "vérification": heard,
                                                "musique": round(stream.music, 4), "indice": self.via_hint,
                                                "journal": self.journal})
                self.checked = -10.0
                return

    def verify(self, stream, heard, speech, heard_raw=None):
        """Whisper relit le son du réveil pendant qu'on continue de lire le micro (rien n'est perdu).
        Renvoie (« Phospho » entendu ?, blocs lus pendant ce temps). heard_raw : le même son sans l'annuleur
        d'écho, relu si la version nettoyée ne donne pas le nom (l'annuleur abîme parfois la voix quand
        la musique des enceintes est forte : Whisper entendait alors « Merci » ou rien, 5 décembre)."""
        import phospho_wake
        self.via_hint = False
        # Le détecteur se déclenche parfois avant la fin du mot : 0,3 s de plus pour que Whisper l'entende en entier
        first = [stream.read(phospho_wake.CHUNK)[0] for _ in range(4)]
        after = [d[:, 0].copy() for d in first]
        self.after_raw = [d[:, -1].copy() for d in first]
        padding = np.zeros(RATE // 4, np.float32)
        clip = np.concatenate([heard, *after, padding])
        self.raw_clip = np.concatenate([heard_raw, *self.after_raw[:4], padding]) if heard_raw is not None else None
        strong = self.detector is not None and self.detector.score >= WAKE_RECOVERY_SCORE

        def accepted(text):
            if split_wake(text)[0]:
                return True
            if strong and text.strip():
                return sound(text) in WAKE_RECOVERY_FORMS or (
                    self.detector.score >= WAKE_SKELETON_SCORE and skeleton_wake(text))
            return False

        result = {}
        def run():
            try:
                text = speech.transcribe(clip, words=8)
                result.update(text=text, said=accepted(text))
                if not result["said"] and self.raw_clip is not None:
                    raw_text = speech.transcribe(self.raw_clip, words=8)
                    if accepted(raw_text) or not text.strip():
                        result.update(text=raw_text, said=accepted(raw_text))
                if strong and not result["said"] and result["text"].strip():
                    if len(heard) > RATE:
                        # Un contexte plus court peut retrouver le nom que Whisper a sauté.
                        # On exige toujours le nom dans cette seconde transcription.
                        focus = np.concatenate([heard[-RATE:], *after[:4], padding])
                        retry = speech.transcribe(focus, words=8)
                        if split_wake(retry)[0]:
                            result.update(text=retry, said=True)
                if not result["said"] and self.detector is not None and self.detector.score >= WAKE_HINT_SCORE:
                    hinted = speech.transcribe(clip, hint=WAKE_HINT, words=8)
                    if split_wake(hinted)[0]:
                        self.via_hint = True
                        result.update(text=hinted, said=True)
            except Exception as exc:
                result["text"] = ""
                print(f"[Voix] vérification impossible ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        while worker.is_alive() and len(after) < 60:
            data, _ = stream.read(phospho_wake.CHUNK)
            after.append(data[:, 0].copy())
            self.after_raw.append(data[:, -1].copy())
        worker.join(5)
        text = result.get("text", "")
        return result.get("said", False), after, text, clip


def say_aloud(order, speech):
    """Synthèse et lecture d’une annonce spontanée, micro fermé. Un clic sur Phospho la coupe (phospho_voice.couper)."""
    numero = order.get("annonce")
    try:
        if not _annonce("attente", numero):
            return                                     # coupée pendant qu'elle attendait son tour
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
            if not _annonce("debut", numero):          # la musique baisse pendant l'annonce (phospho_sourdine.py)
                return
            child = subprocess.Popen(args, stdin=subprocess.PIPE,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            child.stdin.write(data)
            child.stdin.close()
            limit = time.monotonic() + 40
            while numero and child.poll() is None:
                if not _annonce("lecture", numero) or time.monotonic() > limit:
                    child.terminate()
                    break
                time.sleep(0.1)
            child.wait(timeout=40)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait()
        finally:
            _voice_levels(playback_id, stop=True)
    except Exception as exc:
        print(f"[Voix] annonce impossible ({type(exc).__name__}: {exc})", flush=True)
    finally:
        _annonce("fin", numero)


def _annonce(etat, numero=None):
    """Prévient le serveur où en est une annonce. False seulement si Hedi l'a coupée d'un clic.
    Jamais bloquant pour la voix : sans réponse du serveur, l'annonce continue."""
    try:
        return api("annonce", timeout=1, etat=etat, id=numero).get("ok") is not False
    except Exception:
        return True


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
    KYUTAI.demarrer(lambda: speech.big_fini)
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
                follow_up(speech, stop, interact(order["id"], speech, stop))
            elif wake.allowed():
                wake.suite = 0
                wake.listen(orders, stop, speech)     # le micro du réveil est refermé au retour
                follow_up(speech, stop, wake.suite)
        except Exception as exc:
            print(f"[Voix] {type(exc).__name__}: {exc}", flush=True)
            stop.wait(1)


# Dernier recours : donner le mot à Whisper. Un indice avait été retiré le 2 décembre (risque : écrire
# « Phospho » alors que personne ne l'a dit). Test du 5 décembre, micro Input 1 et musique sur les enceintes :
# sans indice 12 appels sur 23 reconnus, avec indice 22 sur 23 ; 60 s de musique sans parler : un seul
# réveil (note 0,71), et l'indice n'a rien inventé. Il ne sert donc qu'après les deux relectures sans
# indice, et seulement si le détecteur est sûr de lui.
WAKE_HINT = "Phospho."
WAKE_HINT_SCORE = 0.85


def test_wake(seconds=60):
    """Diagnostic : micro utilisé, niveau du son, note du détecteur, et ce que Whisper entend à chaque réveil."""
    import sounddevice as sd
    import phospho_wake
    det = phospho_wake.Detector()
    device = mic_device(sd)
    print("Micro :", mic_name(sd, device))
    mic = Mic(sd, phospho_wake.CHUNK)
    print("Musique des enceintes :", "retirée (Mixage stéréo)" if mic.cleaning else "pas retirée")
    print(f"Seuil du modèle : {det.threshold:.2f}. Dis « Phospho » plusieurs fois ({seconds} s, Ctrl+C pour arrêter).")
    speech = Speech()
    speech.load()
    before = deque(maxlen=int(1.5 * RATE / phospho_wake.CHUNK) + 1)
    before_raw = deque(maxlen=before.maxlen)
    peak, level, music, last = 0.0, 0.0, 0.0, time.monotonic()
    end = time.monotonic() + seconds
    with mic as stream:
        while time.monotonic() < end:
            data, _ = stream.read(phospho_wake.CHUNK)
            block = data[:, 0].copy()
            before.append(block)
            before_raw.append(data[:, -1].copy())
            level = max(level, float(np.abs(block).max()))
            woke = det.process(data[:, -1].copy())
            music = max(music, stream.music)
            peak = max(peak, det.score)
            if woke:
                extra = [stream.read(phospho_wake.CHUNK)[0] for _ in range(4)]
                pad = np.zeros(RATE // 4, np.float32)
                clip = np.concatenate([*before, *[d[:, 0] for d in extra], pad])
                text = speech.transcribe(clip, words=8)
                # Même décision que le service : nom reconnu, ou squelette f-s-f si la note est très haute
                ok = lambda t: split_wake(t)[0] or det.score >= WAKE_SKELETON_SCORE and skeleton_wake(t)
                hinted = speech.transcribe(clip, hint=WAKE_HINT, words=8)
                line = f"  RÉVEIL (note {det.score:.2f}) : nettoyé « {text} », avec indice « {hinted} »"
                said = ok(text)
                if stream.cleaning:
                    raw = speech.transcribe(np.concatenate([*before_raw, *[d[:, -1] for d in extra], pad]), words=8)
                    line += f", brut « {raw} »"
                    said = said or ok(raw)
                how = ""
                if not said and det.score >= WAKE_HINT_SCORE and split_wake(hinted)[0]:
                    said, how = True, " grâce à l'indice"
                print(line + " -> " + ("accepté" + how if said else "refusé"), flush=True)
            if time.monotonic() - last >= 1:
                db = 20 * np.log10(level + 1e-9)
                print(f"  niveau max {db:6.1f} dB   note max {peak:.2f}   musique {music:.3f}", flush=True)
                peak, level, music, last = 0.0, 0.0, 0.0, time.monotonic()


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
