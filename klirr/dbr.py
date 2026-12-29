"""Offline dBr cross-check from RoomEQ-Distortion. See LICENSE-Distortion."""

from __future__ import annotations

import math
from collections.abc import Mapping

from .exceptions import InvalidValueError, UnitMismatchError
from .models import DistortionCurve
from .numeric import is_finite_number
from .parsers.distortion import DistortionTable

DEFAULT_DBR_TOLERANCE_DB = 0.05
REW_THD_DBR_INCONSISTENT = "REW_THD_DBR_INCONSISTENT"
REW_HARMONIC_DBR_INCONSISTENT = "REW_HARMONIC_DBR_INCONSISTENT"
REW_NOISE_DBR_INCONSISTENT = "REW_NOISE_DBR_INCONSISTENT"


def _own_relative_thd_db(harmonics_dbfs: Mapping[int, float], fund_dbfs: float) -> float:
    """Leistungssumme im Log-Bereich (kein Über- oder Unterlauf bei extremen dB-Werten)."""
    top = max(harmonics_dbfs.values())
    return (
        top
        + 10 * math.log10(sum(10 ** ((h - top) / 10) for h in harmonics_dbfs.values()))
        - fund_dbfs
    )


def dbr_crosscheck(
    curve: DistortionCurve, dbr: DistortionTable, *, tolerance_db: float = DEFAULT_DBR_TOLERANCE_DB
) -> dict:
    """Vergleicht die REW-dBr-Werte mit den eigenen relativen Werten aus den dBFS-Harmonischen.

    Frequenzen und Zeilenlängen müssen exakt zur Kurve passen (sonst UNIT_MISMATCH).
    Zeilen ohne Harmonische werden gezählt, aber nicht verglichen.
    """
    if not (is_finite_number(tolerance_db) and tolerance_db > 0):
        raise InvalidValueError("Toleranz muss endlich und > 0 sein")
    if dbr.unit != "dBr":
        raise ValueError("dbr_crosscheck erwartet eine dBr-Tabelle")
    if len(dbr.rows) != len(curve.points):
        raise UnitMismatchError()
    points = []
    thd_devs: list[float] = []
    harm_devs: list[float] = []
    noise_devs: list[float] = []
    for p, row in zip(curve.points, dbr.rows, strict=False):
        n_harm = 0 if len(row) == 3 else len(row) - 4
        # Spalte 4 + (n − 2) gehört zu Hn; verlangt wird die lückenlose Menge {2..k} (§4 Regel 3).
        if row[0] != p.freq_hz or set(p.harmonics_dbfs) != set(range(2, 2 + n_harm)):
            raise UnitMismatchError()
        # Noise steht bei dBr ohne Harmonische an Position 2, sonst an Position 3.
        noise_dev = row[2 if len(row) == 3 else 3] - (p.noise_dbfs - p.fund_dbfs)
        noise_devs.append(noise_dev)
        flags = [] if abs(noise_dev) <= tolerance_db else [REW_NOISE_DBR_INCONSISTENT]
        if not p.harmonics_dbfs:
            points.append(
                {
                    "freq_hz": p.freq_hz,
                    "compared": False,
                    "noise_dev_db": round(noise_dev, 4),
                    "flags": flags,
                }
            )
            continue
        own = _own_relative_thd_db(p.harmonics_dbfs, p.fund_dbfs)
        thd_dev = row[2] - own
        thd_devs.append(thd_dev)
        if not abs(thd_dev) <= tolerance_db:
            flags.append(REW_THD_DBR_INCONSISTENT)
        worst = 0.0
        for n in sorted(p.harmonics_dbfs):
            dev = row[4 + n - 2] - (p.harmonics_dbfs[n] - p.fund_dbfs)
            harm_devs.append(dev)
            worst = max(worst, abs(dev))
        if not worst <= tolerance_db:
            flags.append(REW_HARMONIC_DBR_INCONSISTENT)
        points.append({
            "freq_hz": p.freq_hz,
            "compared": True,
            "thd_dbr_rew": row[2],
            "thd_dbr_own": round(own, 4),
            "thd_dev_db": round(thd_dev, 4),
            "harmonic_max_abs_dev_db": round(worst, 4),
            "noise_dev_db": round(noise_dev, 4),
            "flags": flags,
        })

    def _range(values: list[float]):
        return [round(min(values), 4), round(max(values), 4)] if values else None

    return {
        "uuid": curve.ref.uuid,
        "tolerance_db": tolerance_db,
        "points_total": len(points),
        "points_compared": sum(pt["compared"] for pt in points),
        "thd_dev_range_db": _range(thd_devs),
        "harmonic_dev_range_db": _range(harm_devs),
        "noise_dev_range_db": _range(noise_devs),
        "inconsistent_points": sum(bool(pt["flags"]) for pt in points),
        "points": points,
    }
