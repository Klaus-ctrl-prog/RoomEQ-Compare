"""Interpolate dB on log(f), limited to measured support. No extrapolation."""

import math
import re
from bisect import bisect_left
from dataclasses import replace

import textvergleich as tv
from schleife import aktiv

STEPS = 7680  # 48 subdivisions per project R160 interval
GRID = tuple(
    10.0 ** (i / STEPS)
    for i in range(
        math.ceil(STEPS * math.log10(20)), math.floor(STEPS * math.log10(20000)) + 1
    )
)


def band(curves):
    lo = max(c.x[0] for c in curves)
    hi = min(c.x[-1] for c in curves)
    return tuple(x for x in GRID if lo <= x <= hi)


def value(c, f):
    if not c.x[0] <= f <= c.x[-1]:
        raise ValueError("Outside curve")
    j = bisect_left(c.x, f)
    if c.x[j] == f:
        return c.y[j]
    left = c.x[j - 1]
    scale = math.log(f / left) / math.log(c.x[j] / left)
    return c.y[j - 1] + scale * (c.y[j] - c.y[j - 1])


def project(c, grid, shift=0):
    return replace(c, x=grid, y=tuple(value(c, x) + shift for x in grid))


def read_target(path, stop):
    """A target may also be a plain two-column REW house curve, never a measurement."""
    raw, digest = tv._read(path, stop)
    try:
        src = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        src = raw.decode("cp1252")
    lowered = src.casefold()
    if "measurement data measured by rew" in lowered:
        return tv._curve(path, stop)
    if "\x00" in src or any(
        k in lowered
        for k in (
            "dbfs",
            "spl(",
            "freq(",
            "phase(",
            "impulse response",
            "smoothing:",
            "spl reference:",
            "spl offset:",
        )
    ):
        raise ValueError(tv.BAD)
    xs, ys = [], []
    meta = {"house": "yes"}
    for i, line in enumerate(src.splitlines()):
        if i % 1024 == 0:
            aktiv(stop)
        if len(line) > 4096 or i > tv.MAX_ROWS + 2048:
            raise ValueError(tv.BAD)
        s = line.strip()
        if not s or s.startswith(("*", "#", ";", "//", "!")):
            if "synthetic" in s.casefold():
                meta["synthetic"] = "yes"
            continue
        parts = re.split(r",\s+|\s+", s)
        if len(parts) != 2 or any(
            not tv.NUMBER.fullmatch(k) or len(k) > 48 for k in parts
        ):
            raise ValueError(tv.BAD)
        x, y = (float(v.replace(",", ".")) for v in parts)
        if not 0.001 <= x <= 1e6 or not -1000 <= y <= 1000 or (xs and x <= xs[-1]):
            raise ValueError(tv.BAD)
        xs.append(x)
        ys.append(y)
    if len(xs) < 2 or len(xs) > tv.MAX_ROWS:
        raise ValueError(tv.BAD)
    return tv.Curve(tuple(xs), tuple(ys), meta, digest)


def relative(c):
    # A plain offset curve, a stated relative reference or a curve reaching zero
    # needs an explicit choice. Do not infer a missing absolute level in dB.
    return (
        "house" in c.meta
        or c.meta.get("ref") in ("relative", "relativ")
        or min(c.y) <= 0
    )


def anchor(curves):
    """A single documented REW target level, never derived from the After response."""
    levels = set()
    for c in curves:
        m = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)\s*db", c.meta.get("target_level", ""))
        if not m:
            return None
        n = float(m[1].replace(",", "."))
        if not math.isfinite(n) or abs(n) > 1000:
            return None
        levels.add(n)
    return next(iter(levels)) if len(levels) == 1 else None


def normalize(c):
    meta = dict(c.meta)
    if meta.get("smooth") == "variable":
        meta["smooth"] = "var"
    if meta.get("ref") == "absolut":
        meta["ref"] = "absolute"
    if meta.get("ref") in ("none", "off", "aus"):
        meta.pop("ref")
    return replace(c, meta=meta)


def measured(c):
    if "ref" in c.meta:
        return c
    return replace(c, meta=dict(c.meta, ref="absolute"))


def target_issue(c, measurement, mode, level):
    if c.meta.get("ref") not in (None, "absolute", "relative", "relativ"):
        return "ref"
    if relative(c) and mode not in ("absolute", "offset"):
        return "relative"
    if mode == "offset" and level is None:
        return "anchor"
    if mode == "absolute" and c.meta.get("ref") in ("relative", "relativ"):
        return "relative"
    if "house" in c.meta:
        return ""
    # The target is a definition, not another sweep. Its own smoothing can differ.
    if any(
        k in c.meta and c.meta[k] != measurement.meta.get(k)
        for k in ("offset", "weight")
    ):
        return "ref"
    return ""
