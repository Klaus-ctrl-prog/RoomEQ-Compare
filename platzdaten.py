"""Local, non-recursive REW text inventory. Only explicit labels assign roles."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import platzraster
import textvergleich as tv
from lokalpfad import lokal
from schleife import aktiv

PHASES = ("before", "repeat", "after")
SKIP = "skip"
CHANNELS = ("L", "R")
LABELS = {
    "vorher": "before",
    "before": "before",
    "repeat": "repeat",
    "wiederholung": "repeat",
    "nachher": "after",
    "after": "after",
    **tv.CHANNELS,
}
WORD = re.compile(r"(?<![^\W_])(?:[lr]\s*\+\s*[lr]|[^\W_]+)(?![^\W_])")
CHANGED = "Ordner geändert. Neu einlesen. / Folder changed. Read it again."
# Bound the in-memory inventory, independently of any acoustic rule.
MAX_TOTAL = 64 * 1024 * 1024
MAX_POINTS = 2_000_000


@dataclass(frozen=True)
class Role:
    seat: str = ""
    channel: str = ""
    phase: str = ""


@dataclass(frozen=True)
class Source:
    path: Path
    curve: tv.Curve | None
    role: Role
    error: str = ""


@dataclass(frozen=True)
class Batch:
    folder: Path
    items: tuple[Source, ...]
    target: Source | None
    paths: tuple[Path, ...]


def _only(values):
    return next(iter(values)) if len(values) == 1 else ""


def guess(stem, meta):
    seats, channels, phases = set(), set(), set()
    for field in (stem, meta.get("title", "")):
        for raw in WORD.findall(field.casefold()):
            token = raw.replace(" ", "")
            key = LABELS.get(token)
            if re.fullmatch(r"p[0-9]{1,4}", token):
                seats.add(token)
            elif key in PHASES:
                phases.add(key)
            elif key in (*CHANNELS, "LR"):
                channels.add(key)
    if "seat" in meta:
        seats.add(meta["seat"])
    if "channel" in meta:
        channels.add(meta["channel"])
    ch = _only(channels)
    return Role(_only(seats), ch if ch in CHANNELS else "", _only(phases))


def conflict(source):
    if not source.curve:
        return False
    name = guess(source.path.stem, {})
    title = guess("", source.curve.meta)
    return any(
        a and b and a != b
        for a, b in (
            (name.seat, title.seat),
            (name.channel, title.channel),
            (name.phase, title.phase),
        )
    )


def paths(folder):
    root = lokal(Path(folder).absolute())
    if not root.is_dir():
        raise ValueError(CHANGED)
    files = [p for p in root.iterdir() if p.suffix.lower() in (".txt", ".frd")]
    return tuple(sorted(files, key=lambda p: (p.name.casefold(), p.name)))


def load(folder, target, stop):
    aktiv(stop)
    root = lokal(Path(folder).absolute())
    names = paths(root)
    goal = lokal(Path(target).absolute()) if target else None
    if goal and (not goal.is_file() or goal.suffix.lower() not in (".txt", ".frd")):
        raise ValueError(tv.BAD)
    todo = [p for p in names if p != goal]
    if not todo:
        raise ValueError("Keine Messdateien / No measurement files")
    rows = []
    size = points = 0
    for p in todo + ([goal] if goal else []):
        aktiv(stop)
        size += lokal(p).stat().st_size
        if size > MAX_TOTAL:
            raise ValueError("Kleineren Ordner wählen / Select a smaller folder")
        try:
            curve = platzraster.normalize(
                platzraster.read_target(p, stop) if p == goal else tv._curve(p, stop)
            )
            if not curve.meta.get("seat", "ok").isprintable():
                raise ValueError(tv.BAD)
            row = Source(p, curve, guess(p.stem, curve.meta))
            points += len(curve.x)
        except (OSError, ValueError):
            row = Source(p, None, Role(), tv.BAD)
        if points > MAX_POINTS:
            raise ValueError("Zu viele Messpunkte / Too many sample points")
        rows.append(row)
    selected = rows.pop() if goal else None
    rows.sort(
        key=lambda r: (
            r.role.seat,
            r.role.channel,
            PHASES.index(r.role.phase) if r.role.phase else -1,
        )
    )
    batch = Batch(root, tuple(rows), selected, names)
    verify(batch, stop)
    return batch


def verify(batch, stop):
    aktiv(stop)
    if paths(batch.folder) != batch.paths:
        raise ValueError(CHANGED)
    for item in (*batch.items, batch.target):
        if item and item.curve and tv._read(item.path, stop)[1] != item.curve.digest:
            raise ValueError(tv.CHANGED)


def grouped(batch, roles):
    if len(roles) != len(batch.items):
        raise ValueError(CHANGED)
    groups, unknown, skipped = {}, [], []
    for row, role in zip(batch.items, roles, strict=True):
        if role.phase == SKIP:
            skipped.append(row.path)
            continue
        meta = row.curve.meta if row.curve else {}
        if (
            row.error
            or not role.seat
            or not role.seat.isprintable()
            or role.seat.strip() != role.seat
            or role.channel not in CHANNELS
            or role.phase not in PHASES
            or role.seat != meta.get("seat", role.seat)
            or role.channel != meta.get("channel", role.channel)
        ):
            unknown.append(row.path)
            continue
        key = (role.channel, role.seat)
        groups.setdefault(key, {}).setdefault(role.phase, []).append(row.curve)
    return groups, unknown, skipped


def duplicates(groups):
    values = Counter((c.x, c.y) for g in groups.values() for v in g.values() for c in v)
    return {key for key, count in values.items() if count > 1}


def is_demo(batch, en):
    """Only the distributed synthetic series may preselect the example setup."""
    sources = (*batch.items, batch.target)
    if any(
        not r or not r.curve or r.curve.meta.get("synthetic") != "yes" for r in sources
    ):
        return False
    if batch.target.path.name != ("Target.txt" if en else "Ziel.txt"):
        return False
    expected = (
        "585baffcb0acdc768360d512879639b01ed995fc3a48e3c5c4f8cdf1b897134b"
        if en
        else "7cac36ba796d28360c62ea92091f6c72284f7a477fd949c4eba04ae688c1dc89"
    )
    digests = "".join(
        r.curve.digest for r in sorted(sources, key=lambda r: r.path.name)
    )
    return hashlib.sha256(digests.encode()).hexdigest() == expected and all(
        r.role.seat in ("p01", "p02", "p03") and r.role.phase and r.role.channel
        for r in batch.items
    )
