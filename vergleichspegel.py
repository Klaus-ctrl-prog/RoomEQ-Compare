"""Headroom for digital comparison copies. The two peak estimates are not bounds."""

import math

import numpy as np
from scipy import signal

_FACTOR = 16
_BLOCK = 16384
_RADIUS = 10  # Input frames on each side for the symmetric 321-tap FIR.
_FIR = signal.firwin(2 * _RADIUS * _FACTOR + 1, 1 / _FACTOR, window=("kaiser", 5.0))
_FIR.flags.writeable = False


def maximum(samples: np.ndarray, original: float) -> float:
    """Combine an existing linear peak estimate with 16x interpolation per channel."""
    if not math.isfinite(original) or original < 0 or not len(samples):
        raise ValueError("Ungültiger Spitzenwert.")
    peak = float(original)
    for start in range(0, len(samples), _BLOCK):
        end = min(start + _BLOCK, len(samples))
        left = max(0, start - _RADIUS)
        block = np.asarray(samples[left : end + _RADIUS], dtype=np.float64)
        if block.ndim != 2 or block.shape[1] not in (1, 2) or not np.isfinite(block).all():
            raise ValueError("Endliche Mono- oder Stereodaten erforderlich.")
        # Trim the overlap only after interpolation. Only the file ends see zero padding.
        up = signal.resample_poly(block, _FACTOR, 1, axis=0, window=_FIR)
        part = up[(start - left) * _FACTOR : (end - left) * _FACTOR]
        value = float(np.abs(part).max())
        if not math.isfinite(value):
            raise ValueError("Ungültige Zwischenwerte.")
        peak = max(peak, value)
    return peak


def common_db(peaks, gains) -> float:
    """One extra cut for all versions after matching, including a margin for PCM rounding."""
    adjusted = [p + g for p, g in zip(peaks, gains, strict=True)]
    if not adjusted or not all(map(math.isfinite, adjusted)):
        raise ValueError("Ungültige Pegelwerte.")
    return min(0.0, -1.0 - 0.70 - 0.01 - max(adjusted))
