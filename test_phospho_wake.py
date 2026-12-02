import tempfile
import unittest
from pathlib import Path

import numpy as np

try:
    import phospho_wake as pw
    FEATURES = pw.Features()
except Exception:                       # onnxruntime ou modèles openWakeWord absents (hors atelier IA)
    FEATURES = None


@unittest.skipIf(FEATURES is None, "atelier IA absent : lance ce test avec .phospho-ia\\Scripts\\python.exe")
class Reveil(unittest.TestCase):
    def test_flux_identique_au_lot(self):
        t = np.arange(16000 * 4) / 16000
        noise = np.random.default_rng(1).normal(0, 0.01, len(t))          # un vrai micro a toujours un souffle
        audio = (0.3 * np.sin(2 * np.pi * (200 + 300 * np.sin(2 * np.pi * 0.7 * t)) * t) + noise).astype(np.float32)
        stream = pw.Stream(FEATURES)
        for i in range(0, len(audio), pw.CHUNK):
            stream.push(audio[i:i + pw.CHUNK])
        batch = FEATURES.clips([audio[-int(pw.CLIP * pw.RATE):]])[0]
        self.assertLess(np.abs(stream.window()[0] - batch).mean(), 1e-3)

    def test_detecteur_et_pause(self):
        rng = np.random.default_rng(0)
        path = Path(tempfile.mkdtemp()) / "tete.npz"
        np.savez(path, mean=np.zeros(1536, np.float32), std=np.ones(1536, np.float32),
                 W1=np.zeros((1536, 4), np.float32), b1=np.zeros(4, np.float32),
                 W2=np.zeros((4, 2), np.float32), b2=np.zeros(2, np.float32),
                 W3=np.zeros((2, 1), np.float32), b3=np.full(1, 5, np.float32), threshold=np.float32(0.5))
        det = pw.Detector(path, features=FEATURES)
        hits = [det.process(rng.normal(0, 0.01, pw.CHUNK).astype(np.float32)) for _ in range(40)]
        self.assertEqual(sum(hits), 2)                  # toujours « oui », mais 2 s de pause après chaque réveil


if __name__ == "__main__":
    unittest.main()
