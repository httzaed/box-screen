import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import karaoke
import lyrics_calibrator as lc

SR = 44100


def fake_song(lag, seconds=60, seed=0, speed=1.0):
    """Batterie + accord tenu tout le long, et une « voix » (sons harmoniques) pendant les mots, décalée de lag."""
    r = np.random.default_rng(seed)
    words = ["open", "arms", "letting", "you", "in", "even", "when", "hard", "begin"]
    lines, t = [], 6.0
    while t < seconds - 5:
        lines.append((round(t, 2), " ".join(r.choice(words, r.integers(3, 7)))))
        t += r.uniform(2.0, 4.5)
    n = int((seconds * speed + abs(lag) + 5) * SR)
    tt = np.arange(n) / SR
    x = 0.05 * (np.sin(2 * np.pi * 220 * tt) + np.sin(2 * np.pi * 330 * tt))
    for b in np.arange(0, n / SR, 0.5):
        i = int(b * SR)
        m = min(3000, n - i)
        x[i:i + m] += 0.6 * np.exp(-np.arange(m) / 400) * np.sin(2 * np.pi * 60 * np.arange(m) / SR)
    for i in range(len(lines)):
        info = karaoke.for_line(lines, i)
        for _, _, t0, t1 in (info or {}).get("words", []):
            a, b = int((speed * t0 + lag) * SR), int((speed * t1 + lag) * SR)
            if a < 0 or b > n:
                continue
            k = np.arange(b - a) / SR
            f0 = r.uniform(180, 320)
            x[a:b] += 0.12 * sum(np.sin(2 * np.pi * f0 * h * k) / h for h in range(1, 7))
    return lines, x.astype(np.float32)


def measure(lag, listen=30, speed=1.0, song_out=None):
    lines, x = fake_song(lag, seconds=90 if speed != 1.0 else 60, speed=speed)
    song = lc._Song("k", "a", "t", lines, False, None)
    start = max(0.0, lag) + 5
    for c in np.arange(start, start + listen, 2.0):
        a, b = int(c * SR), int((c + 2) * SR)
        ft, en = lc.voice_energy(x[a:b], np.arange(a, b) / SR)
        song.add(ft, en)
    mask = song.cnt > 0
    measured = np.divide(song.sum, song.cnt, out=np.zeros_like(song.sum), where=mask)
    if song_out is not None:
        song_out.update(measured=measured, mask=mask, song=song)
    return lc.best_lag(measured, mask, song.expected)


class CalibratorTests(unittest.TestCase):
    def test_finds_small_and_large_offsets(self):
        for lag in (0.0, 1.3, -2.0, 14.5):
            found, score, margin = measure(lag)
            self.assertAlmostEqual(found, lag, delta=0.1)
            self.assertGreater(score, lc.MIN_SCORE)
            self.assertGreater(margin, lc.MIN_MARGIN)

    def test_finds_sped_up_version(self):
        out = {}
        normal = measure(4.0, listen=60, speed=0.8, song_out=out)
        fast = lc.best_speed(out["measured"], out["mask"], out["song"].expected, normal[1] if normal else 0.0)
        self.assertIsNotNone(fast)
        lag, speed, score, margin = fast
        self.assertAlmostEqual(speed, 0.8, delta=0.01)
        self.assertAlmostEqual(lag, 4.0, delta=0.15)

    def test_manual_corrections_teach_a_bias(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lc, "STATE_FILE", Path(tmp) / "c.json"):
            self.assertEqual(lc.bias_for("Casque"), 0.0)
            for manual, auto in ((2.3, 2.0), (5.8, 5.5), (-0.7, -1.0)):
                lc.record_bias("Casque", manual, auto)
            self.assertIsNone(lc.record_bias("Casque", 14.0, 0.0))   # trop loin : pas un exemple
            self.assertAlmostEqual(lc.bias_for("Casque"), 0.3, places=2)
            self.assertAlmostEqual(lc.bias_for("Enceintes"), 0.3, places=2)  # pas d'exemple : toutes sorties


if __name__ == "__main__":
    unittest.main()
