"""Seat comparison. Text files never confer archive or measurement approval."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import endergebnis as rule
import platzdaten as pd
import platzraster as gridlib
import textvergleich as tv
from kontrollplatz import vergleichen
from schleife import aktiv


@dataclass
class Seat:
    channel: str
    name: str
    pair: tv.Pair | None = None
    reason: str = ""
    repeat: tv.Curve | None = None
    error: dict | None = None
    direction: str = ""


@dataclass
class Side:
    channel: str
    seats: list[Seat] = field(default_factory=list)
    verdict: str = rule.OFFEN
    reason: str = ""
    threshold: float | None = None
    means: dict = field(default_factory=dict)
    worst: list[str] = field(default_factory=list)
    loss: float | None = None
    band: tuple = ()
    points: int = 0


@dataclass
class Result:
    sides: list[Side]
    unknown: list
    skipped: list
    synthetic: bool
    confirmed: bool
    labels: dict
    assignments: tuple
    implicit: bool
    mode: str
    level: float | None
    relative: bool


def issue(a, b):
    a, b = map(gridlib.measured, (a, b))
    if a.x != b.x:
        common = gridlib.band((a, b))
        if len(common) < 2:
            return "grid"
        a, b = gridlib.project(a, common), gridlib.project(b, common)
    if any(c.meta.get("ref") != "absolute" for c in (a, b)):
        return "ref"
    reason = tv._reason(a, b)
    if reason:
        return (
            "smooth"
            if "Glättung" in reason[0]
            else "weight"
            if "C-Bewertung" in reason[0]
            else "ref"
        )
    return ""


def _seat(ch, name, group, repeated, target, grid, mode, level):
    row = Seat(ch, name)
    if any(len(v) != 1 for v in group.values()):
        row.reason = "ambiguous"
        return row
    if not all(k in group for k in ("before", "after")):
        row.reason = "missing"
        return row
    a, b = group["before"][0], group["after"][0]
    row.reason = issue(a, b)
    if row.reason:
        return row
    if (a.x, a.y) in repeated or (b.x, b.y) in repeated:
        row.reason = "copy"
        return row
    a, b = (gridlib.project(gridlib.measured(c), grid) for c in (a, b))
    row.pair = tv.differenz(a, b)
    if not target:
        row.reason = "target"
    elif not target.curve:
        row.reason = "badtarget"
    elif any(v[0].digest == target.curve.digest for v in group.values()):
        row.reason = "copy"
    elif problem := gridlib.target_issue(target.curve, a, mode, level):
        row.reason = problem
    elif "repeat" not in group:
        row.reason = "repeat"
    else:
        r = group["repeat"][0]
        row.reason = issue(a, r)
        if (r.x, r.y) in repeated:
            row.reason = "copy"
        if not row.reason:
            row.repeat = gridlib.project(gridlib.measured(r), grid)
    return row


def _summary(side, target, labels, confirmed, block):
    rows = side.seats
    if any(row.reason for row in rows):
        side.reason = "partial"
        return
    if block:
        side.reason = block
        return
    base = rows[0].pair.before
    for row in rows:
        problem = issue(base, row.pair.before)
        if problem:
            side.reason = problem
            return
    if not confirmed:
        side.reason = "setup"
        return
    hz, goal = list(base.x), list(target.y)
    before = {s.name: list(s.pair.before.y) for s in rows}
    after = {s.name: list(s.pair.after.y) for s in rows}
    repeat = {s.name: list(s.repeat.y) for s in rows}
    try:
        result = vergleichen(hz, goal, before, after)
        t, _ = rule.wiederholgrenze(
            {"kurven": before}, {"hz": hz, "ziel": goal, "kurven": repeat}
        )
    except ValueError:
        side.reason = "log"
        return
    side.threshold = t
    side.worst, side.loss = result["unguenstigste"], result["groesste_aenderung"]
    for row, values in zip(rows, result["plaetze"], strict=True):
        row.error = {k: values[k] for k in ("vorher", "nachher", "delta")}
        row.direction = rule.richtung(values["delta"], t)
    groups = {key: [] for key in rule.GRUPPEN}
    for row in rows:
        role = labels.get(row.name)
        if role not in groups:
            side.reason = "roles"
            return
        groups[role].append(row.error["delta"])
    if len(groups["Hauptplatz"]) != 1 or not groups["nah"]:
        side.reason = "roles"
        return
    side.means = {k: math.fsum(v) / len(v) for k, v in groups.items() if v}
    side.verdict, side.reason = rule.gruppenurteil(
        True,
        side.means["Hauptplatz"],
        side.means["nah"],
        side.means.get("fern"),
        side.loss,
        t,
    )


def evaluate(batch, assignments, labels, confirmed, stop, mode=""):
    pd.verify(batch, stop)
    groups, unknown, skipped = pd.grouped(batch, assignments)
    repeated = pd.duplicates(groups)
    curves = [c for g in groups.values() for part in g.values() for c in part]
    modes = {c.meta.get("synthetic") == "yes" for c in curves}
    target = batch.target.curve if batch.target else None
    if target and "house" not in target.meta:
        modes.add(target.meta.get("synthetic") == "yes")
    level = gridlib.anchor(curves)
    if mode not in ("", "offset", "absolute"):
        raise ValueError("target mode")
    shift = level if mode == "offset" and level is not None else 0.0
    block = "mix" if len(modes) > 1 else "unknown" if unknown else ""
    remaining = pd.MAX_POINTS
    sides = []
    for channel in sorted({ch for ch, _ in groups}):
        aktiv(stop)
        side = Side(channel)
        sides.append(side)
        members = {name: g for (ch, name), g in sorted(groups.items()) if ch == channel}
        series = [
            c for group in members.values() for part in group.values() for c in part
        ]
        grid = gridlib.band(series + ([target] if target else []))
        remaining -= len(grid) * len(series)
        if remaining < 0:
            raise ValueError(
                "Zu viele Kanäle oder Plätze. Kleinere Auswahl verwenden. / Choose fewer channels or seats."
            )
        if len(grid) < 2:
            side.reason = "grid"
            side.seats = [Seat(channel, name, reason="grid") for name in members]
            continue
        side.band = (grid[0], grid[-1])
        side.points = len(grid)
        projected = gridlib.project(target, grid, shift) if target else None
        for name, group in members.items():
            aktiv(stop)
            side.seats.append(
                _seat(channel, name, group, repeated, batch.target, grid, mode, level)
            )
        _summary(side, projected, labels, confirmed is True, block)
    pd.verify(batch, stop)
    return Result(
        sides,
        unknown,
        skipped,
        True in modes,
        confirmed is True,
        dict(labels),
        tuple(assignments),
        any("ref" not in c.meta for c in curves),
        mode,
        level,
        bool(target and gridlib.relative(target)),
    )
