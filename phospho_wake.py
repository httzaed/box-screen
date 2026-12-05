"""Mot de réveil « Phospho » : repère le mot dans le flux du micro.

Chaîne (la même qu'openWakeWord) :
  son 16 kHz → mel (melspectrogram.onnx) → une empreinte toutes les 80 ms (embedding_model.onnx,
  le modèle de parole de Google livré avec openWakeWord) → une petite tête (réseau numpy,
  models/phospho_wake.npz) qui regarde les 16 dernières empreintes (1,28 s) et donne une note de 0 à 1.

La tête est entraînée par train_wakeword.py. Les deux modèles .onnx viennent du paquet openwakeword
(installé dans .phospho-ia par « py -3.12 ia_setup.py voix »), ou d'un dossier models/wake/.
Ce détecteur traite le son en mémoire. Pendant le journal temporaire, le service vocal peut garder
des extraits WAV de faux réveils où Whisper n'a reconnu aucune parole. Ces contre-exemples sont
écrits dans models/phospho_exemples/ (300 au maximum).

Empreintes des réveils (5 décembre) : à chaque réveil, le service vocal garde les 16 empreintes que la tête
a vues (models/empreintes/oui.f16 si Whisper a confirmé, non.f16 sinon). Ce ne sont pas des sons : on ne peut
pas réécouter ce qui a été dit. train_wakeword.py s'en sert telles quelles comme vrais exemples.
"""
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "models" / "phospho_wake.npz"
RATE = 16000
CHUNK = 1280            # 80 ms : une empreinte par bloc
WINDOW = 76             # trames mel par empreinte
STEP = 8                # trames mel entre deux empreintes
FRAMES = 16             # empreintes vues par la tête
CLIP = 2.0              # s : durée des extraits d'entraînement (donne au moins 16 empreintes)
WAKE_SUPPORT_MARGIN = 0.05  # Le bloc voisin peut être légèrement sous le seuil.
PRINTS = ROOT / "models" / "empreintes"
PRINT_BYTES = FRAMES * 96 * 2                 # une fenêtre en float16 : 3 Ko
PRINT_MAX = {"oui": 5000, "non": 15000}       # au-delà, on garde la moitié la plus récente (46 Mo au plus)


def resources():
    """Dossier qui contient melspectrogram.onnx et embedding_model.onnx."""
    candidates = [ROOT / "models" / "wake"]
    # On cherche le dossier du paquet sans l'importer : son import charge scikit-learn et scipy, et ce
    # chargement se bloquait dans le service vocal lancé par le launcher (2 décembre).
    import importlib.util
    spec = importlib.util.find_spec("openwakeword")
    for folder in (spec.submodule_search_locations or []) if spec else []:
        candidates.append(Path(folder) / "resources" / "models")
    for folder in candidates:
        if (folder / "melspectrogram.onnx").is_file() and (folder / "embedding_model.onnx").is_file():
            return folder
    raise FileNotFoundError("Modèles openWakeWord introuvables (lance : py -3.12 ia_setup.py voix)")


def to_int16(audio):
    audio = np.asarray(audio)
    if audio.dtype == np.int16:
        return audio
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16)


def _starts(n):
    """Débuts des fenêtres mel, calées sur la fin (comme le flux : la dernière fenêtre finit sur la dernière trame)."""
    return sorted(range(n - WINDOW, -1, -STEP))


def save_print(kind, window):
    """Ajoute une fenêtre (16 × 96) au fichier models/empreintes/<kind>.f16."""
    data = np.asarray(window, np.float32).reshape(FRAMES, 96).astype("<f2").tobytes()
    PRINTS.mkdir(parents=True, exist_ok=True)
    path = PRINTS / f"{kind}.f16"
    with open(path, "ab") as f:
        f.write(data)
    limit = PRINT_MAX.get(kind, 5000) * PRINT_BYTES
    if path.stat().st_size > limit:
        raw = path.read_bytes()
        keep = (limit // 2) // PRINT_BYTES * PRINT_BYTES
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(raw[len(raw) // PRINT_BYTES * PRINT_BYTES - keep:len(raw) // PRINT_BYTES * PRINT_BYTES])
        tmp.replace(path)


def load_prints(kind, folder=None):
    """Fenêtres gardées, de la plus ancienne à la plus récente : (n, 16, 96) en float32."""
    path = Path(folder or PRINTS) / f"{kind}.f16"
    if not path.is_file():
        return np.zeros((0, FRAMES, 96), np.float32)
    raw = path.read_bytes()
    raw = raw[:len(raw) // PRINT_BYTES * PRINT_BYTES]
    return np.frombuffer(raw, "<f2").astype(np.float32).reshape(-1, FRAMES, 96)


class Features:
    """Mel et empreintes, en lot (entraînement) ou en flux (micro)."""

    def __init__(self, folder=None, threads=1):
        import onnxruntime as ort
        folder = Path(folder) if folder else resources()
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = opts.intra_op_num_threads = threads
        cpu = ["CPUExecutionProvider"]
        self.mel_model = ort.InferenceSession(str(folder / "melspectrogram.onnx"), sess_options=opts, providers=cpu)
        self.emb_model = ort.InferenceSession(str(folder / "embedding_model.onnx"), sess_options=opts, providers=cpu)

    def mel(self, audio):
        x = to_int16(audio).astype(np.float32)[None, :]
        spec = self.mel_model.run(None, {"input": x})[0]          # (1, 1, trames, 32)
        return (spec / 10 + 2).reshape(-1, 32).astype(np.float32)

    def embed(self, windows):
        """(n, 76, 32) → (n, 96)"""
        if not len(windows):
            return np.zeros((0, 96), np.float32)
        batch = np.asarray(windows, np.float32)[..., None]
        out = []
        for i in range(0, len(batch), 512):
            out.append(self.emb_model.run(None, {"input_1": batch[i:i + 512]})[0].reshape(-1, 96))
        return np.concatenate(out)

    def clip(self, audio):
        """Toutes les empreintes d'un extrait (une toutes les 80 ms)."""
        spec = self.mel(audio)
        return self.embed([spec[i:i + WINDOW] for i in _starts(len(spec))])

    def clips(self, audios):
        """Les 16 dernières empreintes de chaque extrait : (n, 16, 96). Mel extrait par extrait, empreintes en lot."""
        wins, counts = [], []
        for audio in audios:
            spec = self.mel(audio)
            starts = _starts(len(spec))[-FRAMES:]
            if len(starts) < FRAMES:
                raise ValueError("Extrait trop court pour 16 empreintes")
            wins.extend(spec[i:i + WINDOW] for i in starts)
        emb = self.embed(wins)
        return emb.reshape(-1, FRAMES, 96)


class Stream:
    """Empreintes en flux, bloc de 80 ms après bloc (même découpe qu'openWakeWord)."""

    def __init__(self, features):
        self.f = features
        self.reset()

    def reset(self):
        self.raw = deque(maxlen=RATE * 2)
        self.pending = 0
        self.spec = np.ones((WINDOW, 32), np.float32)
        self.feat = self.f.clip(np.zeros(int(RATE * CLIP), np.int16))[-FRAMES:]

    def push(self, chunk):
        """Ajoute un bloc de son ; renvoie le nombre de nouvelles empreintes."""
        chunk = to_int16(chunk)
        self.raw.extend(chunk.tolist())
        self.pending += len(chunk)
        if self.pending < CHUNK:
            return 0
        n = self.pending
        audio = np.fromiter(self.raw, np.int16, len(self.raw))[-(n + 160 * 3):]
        self.spec = np.vstack((self.spec, self.f.mel(audio)))[-10 * 97:]
        new = []
        for i in range(n // CHUNK - 1, -1, -1):
            end = len(self.spec) - STEP * i
            win = self.spec[end - WINDOW:end]
            if len(win) == WINDOW:
                new.append(win)
        if new:
            self.feat = np.vstack((self.feat, self.f.embed(new)))[-FRAMES * 4:]
        self.pending = 0
        return len(new)

    def window(self):
        return self.feat[-FRAMES:][None]


class Head:
    """Petit réseau : 16×96 → 64 → 32 → 1 (ReLU, sigmoïde). Poids dans un .npz."""

    def __init__(self, path=MODEL):
        data = np.load(path)
        self.mean, self.std = data["mean"], data["std"]
        self.layers = [(data[f"W{i}"], data[f"b{i}"]) for i in range(1, 4)]
        self.threshold = float(data["threshold"]) if "threshold" in data else 0.5

    def __call__(self, x):
        h = (np.asarray(x, np.float32).reshape(len(x), -1) - self.mean) / self.std
        for i, (w, b) in enumerate(self.layers):
            h = h @ w + b
            if i < len(self.layers) - 1:
                h = np.maximum(h, 0)
        return 1 / (1 + np.exp(-h[:, 0]))


class Detector:
    """Note du mot de réveil sur le flux du micro, avec une pause de 2 s après chaque réveil."""

    def __init__(self, model=MODEL, threshold=None, features=None, refractory=2.0):
        self.features = features or Features()
        self.head = Head(model)
        self.threshold = self.head.threshold if threshold is None else threshold
        self.stream = Stream(self.features)
        self.refractory = refractory
        self.quiet = 0.0                 # secondes de son à ignorer encore
        self.score = 0.0
        self._previous_score = 0.0

    def reset(self):
        self.stream.reset()
        self.quiet = 0.0
        self.score = 0.0
        self._previous_score = 0.0

    def process(self, chunk, *, allow_wake=True):
        """Ajoute un bloc ; True si le mot vient d'être reconnu."""
        added = self.stream.push(chunk)
        if not added:
            return False
        self.quiet = max(0.0, self.quiet - added * CHUNK / RATE)
        previous = self._previous_score
        self.score = float(self.head(self.stream.window())[0])
        self._previous_score = self.score
        if (allow_wake and self.quiet == 0
                and max(previous, self.score) >= self.threshold
                and min(previous, self.score) >= self.threshold - WAKE_SUPPORT_MARGIN):
            self.quiet = self.refractory
            self.score = max(previous, self.score)
            return True
        return False
