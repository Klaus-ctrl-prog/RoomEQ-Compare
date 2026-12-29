"""Optional numerical checks with RoomEQ-Player 0.6.0. Only synthetic arrays."""

import sys
import unittest
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


class Peaks(unittest.TestCase):
    def test_join_in_comparison(self):
        import numpy as np
        import soundfile as sf
        from kefplayer import dsp, true_peak
        from scipy.signal import resample_poly

        import hoerplayer

        x = np.random.default_rng(5).normal(0, 0.03, (480000, 2))
        x[[0, -1]] = 0
        x[16382:16386, 1] = [-0.35, 0.88, 0.88, -0.35]
        copies = hoerplayer.recordings((x, x * 0.96 + np.roll(x, 21, axis=0) * 0.01), 48000)
        for clip in copies:
            actual, rate = sf.read(BytesIO(clip.data), always_2d=True)
            self.assertEqual(rate, 48000)
            interpolated = max(np.max(np.abs(resample_poly(c, 16, 1))) for c in actual.T)
            peak = dsp.lin_to_db(max(true_peak.estimate(actual), interpolated))
            self.assertLessEqual(peak, -1.70)
            self.assertAlmostEqual(peak, clip.peak, places=9)

    def test_full_length_reference(self):
        import numpy as np
        from scipy.signal import resample_poly

        import vergleichspegel as meter

        for channels in (1, 2):
            for pos in (0, 16383, 16384, 32766):
                x = np.zeros((32769, channels))
                x[pos : pos + 2, -1] = 0.8
                expected = float(np.abs(resample_poly(x, 16, 1, axis=0)).max())
                self.assertAlmostEqual(meter.maximum(x, 0.8), expected, places=12)
                self.assertEqual(meter.maximum(x, 1.5), 1.5)
        self.assertEqual(meter.common_db([-9, -3], [0, -1]), 0)
        self.assertAlmostEqual(meter.common_db([-2, 2, 4], [0, -1, -5]), -2.71)
        for bad in (np.nan, np.inf):
            with self.assertRaises(ValueError):
                meter.maximum(np.array([[bad]]), 0)
            with self.assertRaises(ValueError):
                meter.maximum(np.zeros((2, 1)), bad)


if __name__ == "__main__":
    unittest.main()
