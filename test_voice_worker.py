import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from voice_worker import RATE, capture


class Micro(unittest.TestCase):
    def test_fin_apres_silence(self):
        sd = MagicMock()
        stream = sd.InputStream.return_value.__enter__.return_value
        stream.read.side_effect = [(np.full((RATE // 10, 1), level, np.float32), False)
                                   for level in [0.2] + [0] * 8]
        with patch.dict(sys.modules, sounddevice=sd):
            self.assertEqual(len(capture(lambda: True)), RATE * 9 // 10)

    def test_coupure_jette_le_tampon(self):
        sd = MagicMock()
        samples = np.ones((RATE // 10, 1), np.float32)
        sd.InputStream.return_value.__enter__.return_value.read.return_value = (samples, False)
        allowed = iter([True, False])
        with patch.dict(sys.modules, sounddevice=sd):
            self.assertIsNone(capture(lambda: next(allowed)))
