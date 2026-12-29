"""Checks for the isolated Player rehearsal. Never a release for hardware or live listening."""

from __future__ import annotations

import math
import re
import struct
from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256


def check(value, message):
    if not value:
        raise ValueError(message)


def _hash(value):
    check(type(value) is str and re.fullmatch("[a-f0-9]{64}", value), "Prüfsumme fehlt")


def header(rate, size):
    """Canonical stereo PCM24 RIFF. Reject tags, non-audio chunks and trailing bytes."""
    return struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        size + 36,
        b"WAVE",
        b"fmt ",
        16,
        1,
        2,
        rate,
        6 * rate,
        6,
        24,
        b"data",
        size,
    )


@dataclass(frozen=True, repr=False)
class Copy:
    data: bytes
    digest: str
    lufs: float
    peak: float
    gain: float

    def check(self, rate, frames):
        check(
            type(self.data) is bytes
            and len(self.data) == 44 + 6 * frames
            and self.data[:44] == header(rate, 6 * frames),
            "WAV-Format oder Metadaten",
        )
        check(sha256(self.data).hexdigest() == self.digest, "Kopie geändert")
        check(self.data[44:50] == self.data[-6:] == bytes(6), "Offene Schnittkante")
        check(
            all(
                type(v) in (int, float) and math.isfinite(v) for v in (self.lufs, self.peak, self.gain)
            ),
            "Pegelwert fehlt",
        )
        check(self.peak <= -1 and self.gain <= 0, "Spitze oder Anhebung")

    def meter(self):
        return {"sha256": self.digest, "lufs": self.lufs, "peak": self.peak, "gain": self.gain}


def matched(copies, rate, frames, *, identical=False):
    for clip in copies:
        clip.check(rate, frames)
    levels = [Decimal(str(c.lufs)) for c in copies]
    check(max(levels) - min(levels) <= Decimal("0.01"), "Lautheit weicht um mehr als 0,01 LU ab")
    check(
        len({c.digest for c in copies}) == (1 if identical else len(copies)),
        "Unerwartetes Gleichpaar oder falsche Quelle",
    )


@dataclass(frozen=True, repr=False)
class Render:
    source: str
    rate: int
    start: int
    frames: int
    profiles: tuple[str | None, ...]
    copies: tuple[Copy, ...]
    device: bool

    def check(self, size):
        _hash(self.source)
        check(
            type(size) is int and size in (2, 3) and len(self.profiles) == len(self.copies) == size,
            "Fassung fehlt",
        )
        check(type(self.device) is bool and self.profiles[0] is None, "Signalweg offen")
        for p in self.profiles[1:]:
            _hash(p)
        check(len(set(self.profiles)) == size, "Doppeltes Profil")
        check(
            type(self.rate) is int
            and self.rate in (44100, 48000, 96000)
            and type(self.start) is int
            and type(self.frames) is int
            and self.start == 42 * self.rate
            and self.frames == 10 * self.rate,
            "Musikstelle prüfen",
        )
        matched(self.copies, self.rate, self.frames, identical=self.device)


@dataclass(frozen=True)
class Control:
    """Two checks against the same unfiltered measurement, one for each active EQ."""

    version: str
    baseline: str
    setup: str
    after: str
    profile: str
    seat: str
    channels: str
    extra_eq: bool


@dataclass(frozen=True)
class Proof:
    """Synthetic stand-ins for the separate seat checks. Never infer them from LUFS."""

    version: str
    played: str
    source_eq: str | None
    device_eq: str | None
    captured: str
    umik: str
    level_ok: bool
    aligned: bool
    clean: bool


@dataclass(frozen=True, repr=False)
class Evidence:
    render: Render
    controls: tuple[Control, ...]
    recordings: tuple[Copy, ...]
    proofs: tuple[Proof, ...]

    def check(self, size):
        r = self.render
        r.check(size)
        check(
            len(self.controls) == size - 1 and len(self.recordings) == len(self.proofs) == size,
            "Kontrollmessung oder Aufnahme fehlt",
        )
        matched(self.recordings, r.rate, r.frames)
        check(
            not {c.digest for c in self.recordings}.intersection(c.digest for c in r.copies),
            "Aufnahme ist eine digitale Quelle",
        )
        base = self.controls[0]
        seen = {c.digest for c in (*self.recordings, *r.copies)}
        for value in (r.source, *r.profiles[1:], base.baseline, base.setup):
            check(value not in seen, "Doppelte Belegrolle")
            seen.add(value)
        for i, c in enumerate(self.controls, 1):
            for value in (c.baseline, c.setup, c.after):
                _hash(value)
            check(
                c.baseline == base.baseline
                and c.setup == base.setup
                and c.after not in seen
                and c.profile == r.profiles[i]
                and c.version == "0AB"[i]
                and c.extra_eq is False
                and (c.seat, c.channels) == ("P01", "LR"),
                "Kontrollmessung widerspricht der Vorgabe",
            )
            seen.add(c.after)
        for i, row in enumerate(self.proofs):
            _hash(row.umik)
            check(
                row.umik not in seen
                and row.level_ok is True
                and row.aligned is True
                and row.clean is True,
                "UMIK, Ausrichtung oder Störprüfung offen",
            )
            seen.add(row.umik)
            check(
                row.version == "0AB"[i]
                and row.played == r.copies[i].digest
                and row.captured == self.recordings[i].digest,
                "Aufnahme vertauscht",
            )
            eq = r.profiles[i]
            check(
                (row.source_eq, row.device_eq) == ((None, eq) if r.device else (eq, None)),
                "EQ fehlt, ist doppelt oder unklar",
            )

    def summary(self):
        r = self.render
        self.check(len(r.copies))
        return {
            "synthetic": True,
            "device": r.device,
            "source": r.source,
            "rate": r.rate,
            "start": r.start,
            "frames": r.frames,
            "profiles": list(r.profiles),
            "controls": [asdict(c) for c in self.controls],
            "proofs": [asdict(row) for row in self.proofs],
            "digital": [c.meter() for c in r.copies],
            "recordings": [c.meter() for c in self.recordings],
        }
