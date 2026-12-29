"""Read local REW distortion responses. No live access, recording or permission to measure."""

from dataclasses import dataclass, field
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from lokalpfad import lokal

from .dbr import dbr_crosscheck
from .identity import data_fingerprint
from .models import DistortionCurve
from .numeric import is_finite_number
from .parsers.distortion import parse_distortion
from .provenance import RawResponse
from .sources.assemble import ROLES, assemble_measurement
from .sources.file_loader import (
    MANIFEST_NAME,
    MAX_FILE_BYTES,
    MAX_MANIFEST_BYTES,
    MAX_TOTAL_BYTES,
    _check_directory,
    _check_name_syntax,
    _endpoint_paths,
    _now_utc,
    _parse_manifest,
    _read_named,
)

DBR = "dBr.json"
# Diagnostic threshold from the synthetic H2/H3 exercise only.
TEST_MARGIN_DB = Decimal(20)


@dataclass(frozen=True, repr=False)
class Sweep:
    """Independent capture record or requested Compare slot, with level and sweep length."""

    uuid: str
    series: str
    seat: str
    channel: str
    run: str
    eq: str
    level_db_spl: float | None
    samples: int | None

    def complete(self):
        for item in (self.uuid, self.series, self.seat, self.run, self.eq):
            if type(item) is not str or not item.strip():
                raise ValueError("Missing reference")
        if self.channel not in ("L", "R"):
            raise ValueError("Channel")
        if self.level_db_spl is not None and not is_finite_number(self.level_db_spl):
            raise ValueError("Invalid level")
        if self.samples is not None and (type(self.samples) is not int or self.samples < 1):
            raise ValueError("Invalid sweep length")
        return self.level_db_spl is not None and self.samples is not None


@dataclass(frozen=True)
class Package:
    curve: DistortionCurve = field(repr=False)
    hashes: dict = field(repr=False)
    crosscheck: dict | None = field(repr=False)
    notes: tuple[tuple[str, ...], ...]
    bound: bool


def _stamp(path):
    info = lokal(path).lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _load(root, expected):
    # Preserve the five original roles. A separate sidecar is never guessed from the title.
    original = _stamp(root)
    _check_directory(str(root))
    states = {}
    hashes = {}
    total = 0

    def take(name, limit):
        nonlocal total
        path = root / name
        states[path] = _stamp(path)
        data = _read_named(str(root), name, limit)
        total += len(data)
        if total > MAX_TOTAL_BYTES or len(data) != states[path][2]:
            raise ValueError("Package size")
        hashes[name] = sha256(data).hexdigest()
        if expected is not None and expected.get(name) != hashes[name]:
            raise ValueError("Checksum mismatch")
        return data

    uid, names = _parse_manifest(take(MANIFEST_NAME, MAX_MANIFEST_BYTES))
    used = {MANIFEST_NAME.casefold(), DBR.casefold()}
    for name in names.values():
        _check_name_syntax(name)
        if name.casefold() in used:
            raise ValueError("Ambiguous response")
        used.add(name.casefold())
    paths = _endpoint_paths(uid)
    responses = {}
    for role in ROLES:
        data = take(names[role], MAX_FILE_BYTES)
        responses[role] = RawResponse.from_bytes(
            paths[role], None, _now_utc(), data, source_kind="file"
        )
    try:
        (root / DBR).lstat()
    except FileNotFoundError:
        extra = None
    else:
        extra = take(DBR, MAX_FILE_BYTES)
    if expected is not None and expected != hashes:
        raise ValueError("Missing or unexpected response")
    if original != _stamp(root) or any(_stamp(p) != st for p, st in states.items()):
        raise ValueError("Input changed")
    return assemble_measurement(responses, uuid=uid), hashes, extra


def _notes(point, row):
    reasons = []
    if not point.has_harmonics:
        reasons.append("NO_HARMONICS")
    if point.fund_dbfs - point.noise_dbfs <= 20:
        reasons.append("NOISE_LIMITED")
    for n, level in point.harmonics_dbfs.items():
        if level <= point.noise_dbfs:
            reasons.append(f"H{n}_IN_NOISE")
        elif Decimal(str(level)) - Decimal(str(point.noise_dbfs)) < TEST_MARGIN_DB:
            reasons.append(f"H{n}_LOW_MARGIN")
    if row is None:
        reasons.append("DBR_UNVERIFIED")
    else:
        reasons.extend(row["flags"])
    return tuple(reasons)


def read(directory, *, expected=None, archived=None, target=None):
    """Expected hashes and capture metadata must come from outside the untrusted package."""
    if expected is not None and type(expected) is not dict:
        raise ValueError("Missing checksums")
    curve, hashes, extra = _load(Path(directory), expected)
    verified = expected is not None
    for record in (archived, target):
        if record is not None:
            if type(record) is not Sweep or record.uuid != curve.uuid:
                raise ValueError("Wrong measurement")
            record.complete()
    bound = False
    if archived is not None and target is not None:
        if archived != target:
            raise ValueError("Wrong sweep")
        bound = verified and archived.complete() and extra is not None
    cross = None
    if extra is not None:
        table = parse_distortion(extra, "dBr")
        if verified and archived is not None:
            cross = dbr_crosscheck(curve, table)
    notes = tuple(_notes(p, cross["points"][i] if cross else None) for i, p in enumerate(curve.points))
    return Package(curve, hashes, cross, notes, bound)


def summary(package, en=False):
    """Raw, local values only. A binding never confers a comparison verdict."""
    title = (
        ("Raw values", "Linked", "Unlinked", "Not assessable")
        if en
        else ("Rohwerte", "Zugeordnet", "Nicht zugeordnet", "Nicht beurteilbar")
    )
    status = title[1] if package.bound else title[2]
    lines = [
        f"{title[0]} · {status} · {title[3]}",
        data_fingerprint(package.curve),
        "Hz | Fundamental dBFS | Noise dBFS | REW THD % | Hn % | Hinweise / Notes",
    ]
    for point, reasons in zip(package.curve.points, package.notes, strict=True):
        levels = " ".join(f"H{n}={x}" for n, x in point.rew_harmonics_pct.items())
        blocked = [
            f"H{n} {title[3].lower()}"
            for n in point.harmonics_dbfs
            if f"H{n}_IN_NOISE" in reasons or f"H{n}_LOW_MARGIN" in reasons
        ]
        notes = ", ".join([*reasons, *blocked])
        lines.append(
            f"{point.freq_hz} | {point.fund_dbfs} | {point.noise_dbfs} | "
            f"{point.rew_thd_pct} | {levels or '—'} | {notes or '—'}"
        )
    return "\n".join(lines)
