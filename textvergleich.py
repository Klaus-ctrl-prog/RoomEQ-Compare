"""Offline REW text reader. No strict result, manifest or approval."""
from __future__ import annotations

import hashlib
import math
import re
import tempfile
import uuid
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from lokalpfad import lokal
from schleife import aktiv

MAX_BYTES = 16 * 1024 * 1024
MAX_ROWS = 300_000
NUMBER = re.compile(r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[Ee][+-]?\d+)?", re.ASCII)
BAD = "Kein eindeutiger REW-Einzelexport / Expected one REW text export"
CHANGED = "Datei geändert. Erneut wählen / Input changed. Select again"
KEYS = {"channel": "channel", "kanal": "channel", "position": "seat", "seat": "seat",
        "platz": "seat", "measurement": "title", "messung": "title",
        "smoothing": "smooth", "glättung": "smooth", "spl reference": "ref",
        "spl-referenz": "ref", "spl offset": "offset", "spl-offset": "offset",
        "c-weighting compensation": "weight", "target level": "target_level"}
CHANNELS = {"l": "L", "left": "L", "links": "L", "r": "R", "right": "R",
            "rechts": "R", "l+r": "LR", "r+l": "LR", "lr": "LR"}


@dataclass(frozen=True)
class Curve:
    x: tuple[float, ...]
    y: tuple[float, ...]
    meta: dict[str, str]
    digest: str


@dataclass(frozen=True)
class Pair:
    before: Curve
    after: Curve
    delta: tuple[float, ...] | None
    reason: tuple[str, str] | None
    mean: float | None
    band: tuple[float, float] | None

    @property
    def hint(self) -> bool:
        return self.mean is not None and abs(self.mean) >= 1.0 - 1e-9  # dB, floating-point tolerance


def reader_status(en: bool) -> str:
    """Scope of the reader check, independent of the selected inputs."""
    if en:
        return "Text reader tested with one pair of exports from REW 5.40 Beta 156."
    return "Textleser geprüft an einem Exportpaar aus REW 5.40 Beta 156."


def _read(path, stop):
    aktiv(stop)
    try:
        f = lokal(Path(path).absolute())
    except ValueError as exc:
        raise ValueError("Lokale Datei ohne Verknüpfung wählen / Select a local file without links") from exc
    if f.suffix.lower() not in (".txt", ".frd") or not f.is_file():
        raise ValueError(BAD)
    st = f.stat()
    if not 0 < st.st_size <= MAX_BYTES:
        raise ValueError("Text leer oder größer als 16 MiB / Empty or larger than 16 MiB")
    with f.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) != st.st_size or st.st_mtime_ns != lokal(f).stat().st_mtime_ns:
        raise ValueError(CHANGED)
    return raw, hashlib.sha256(raw).hexdigest()


def _fields(header):
    flat = re.sub(r"\s+", "", header.casefold())
    for sep in (";", ",", " ", "\t"):
        if sep in header:
            parts = header.split(sep) if sep != " " else header.split()
            cols = [s.strip().lower() for s in parts]
            if cols in (["freq(hz)", "spl(db)"], ["freq(hz)", "spl(db)", "phase(degrees)"]):
                if sep == " " and "\t" in header:
                    continue
                return sep, len(cols)
    if "freq" in flat or "spl" in flat:
        raise ValueError("Spalten Hz und SPL(dB) prüfen / Check Hz and SPL(dB) columns")
    raise ValueError(BAD)


def _meta(meta, line):
    key, colon, value = line.partition(":")
    name = KEYS.get(key.strip().lower())
    if key.strip().lower() == "note" and value.strip().upper().startswith("SYNTHETIC"):
        meta["synthetic"] = "yes"
    if colon and name:
        if name in meta or not value.strip():
            raise ValueError("Leeres oder doppeltes Feld / Empty or repeated field")
        meta[name] = " ".join(value.casefold().split())
        if name == "smooth" and meta[name] == "variable":
            meta[name] = "var"


def _roles(meta: dict[str, str]) -> None:
    title = meta.get("title", "")
    tokens = re.findall(r"(?<![a-z0-9])(?:[lr]\+[lr]|left|right|links|rechts|lr|l|r|p\d{1,4})(?![a-z0-9])", title)
    channels = {CHANNELS[t] for t in tokens if t in CHANNELS}
    if "channel" in meta:
        channel = meta["channel"].replace(" ", "")
        if channel not in CHANNELS:
            raise ValueError("Kanalangabe unklar / Unclear channel")
        channels.add(CHANNELS[channel])
    seats = {t for t in tokens if t.startswith("p")}
    if "seat" in meta:
        seats.add(meta["seat"])
    if len(channels) > 1 or len(seats) > 1 or "LR" in channels:
        raise ValueError("Ein Kanal und ein Platz nötig / One channel and one seat required")
    if channels:
        meta["channel"] = channels.pop()
    if seats:
        meta["seat"] = seats.pop()


def _curve(path, stop):
    raw, digest = _read(path, stop)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Parse only the ASCII fields of a possible older Windows export.
        text = raw.decode("cp1252", errors="replace")
    if "\x00" in text:
        raise ValueError(BAD)
    meta: dict[str, str] = {}
    xs: list[float] = []
    ys: list[float] = []
    sep = decimal = ""
    count = 0
    signature = False
    for i, line in enumerate(text.splitlines()):
        if i % 1024 == 0:
            aktiv(stop)
        line = line.strip()
        if not line:
            continue
        if len(line) > 4096 or i > MAX_ROWS + 2048:
            raise ValueError(BAD)
        if line.startswith("*"):
            if sep:
                raise ValueError(BAD)
            field = line[1:].strip()
            if re.fullmatch(r"Measurement data measured by REW V\d+[.,]\d+.*", field, re.IGNORECASE):
                if signature:
                    raise ValueError(BAD)
                signature = True
            elif field.casefold().startswith("freq("):
                sep, count = _fields(field)
            else:
                _meta(meta, field)
            continue
        if not signature or not sep or len(xs) >= MAX_ROWS:
            raise ValueError(BAD)
        cols = line.split() if sep == " " else line.split(sep, count)
        if len(cols) != count:
            raise ValueError(BAD)
        values = []
        for c in cols:
            token = c.strip()
            if len(token) > 48 or not NUMBER.fullmatch(token):
                raise ValueError("Ungültige Zahl / Invalid number")
            mark = "," if "," in token else "." if "." in token else ""
            if mark and decimal and mark != decimal:
                raise ValueError("Uneindeutige Dezimalzeichen / Ambiguous decimal marks")
            decimal = mark or decimal
            v = float(token.replace(",", "."))
            if not math.isfinite(v):
                raise ValueError(BAD)
            values.append(v)
        x, y = values[:2]
        if not .001 <= x <= 1_000_000 or (xs and x <= xs[-1]) or abs(y) > 1000:
            raise ValueError("Frequenzfolge oder Wertebereich prüfen / Check frequency order or range")
        xs.append(x)
        ys.append(y)
    if len(xs) < 2:
        raise ValueError(BAD)
    _roles(meta)
    return Curve(tuple(xs), tuple(ys), meta, digest)


def _reason(a, b):
    if a.x != b.x:
        return "Frequenzraster verschieden", "Different frequency grids"
    smooth = a.meta.get("smooth", "")
    if (not re.fullmatch(r"none|keine|var|psy|erb|1/\d+ octave", smooth)
            or smooth != b.meta.get("smooth")):
        return "Glättung fehlt oder weicht ab", "Missing or different smoothing"
    weight = a.meta.get("weight")
    if weight not in (None, "off", "on") or weight != b.meta.get("weight"):
        return "C-Bewertung unklar oder verschieden", "Unknown or different C-weighting"
    offset = a.meta.get("offset")
    if offset is not None and not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?(?: db)?", offset):
        return "Pegelkorrektur unklar", "Unclear level offset"
    ref = a.meta.get("ref")
    if (ref != b.meta.get("ref") or ref not in {None, "absolute", "none", "off", "aus", "absolut"}
            or offset != b.meta.get("offset")):
        return "Pegelbezug unklar oder verschieden", "Unclear or different level reference"
    return None


def _average(x, delta):
    if x[0] > 500 or x[-1] < 2000:
        return None, None
    values = [(f, v) for f, v in zip(x, delta, strict=True) if 500 <= f <= 2000]
    if len(values) < 2:
        return None, None
    edges = [500, *(v[0] for v in values), 2000]
    if any(math.log2(b/a) > 1/6 + 1e-9 for a, b in pairwise(edges)):
        return None, None
    areas = []
    weights = []
    for (f0, v0), (f1, v1) in pairwise(values):
        w = math.log2(f1/f0)
        weights.append(w)
        areas.append((v0+v1)*.5*w)
    return math.fsum(areas) / math.fsum(weights), (values[0][0], values[-1][0])


def paar(before, after, stop):
    a, b = _curve(before, stop), _curve(after, stop)
    for key in ("channel", "seat"):
        if key in a.meta and key in b.meta and a.meta[key] != b.meta[key]:
            raise ValueError("Kanal oder Platz widersprüchlich / Channel or seat conflict")
    if a.digest == b.digest or (a.x == b.x and a.y == b.y):
        raise ValueError("Doppelte Kurve / Duplicate curve")
    if _read(before, stop)[1] != a.digest or _read(after, stop)[1] != b.digest:
        raise ValueError(CHANGED)
    return differenz(a, b)


def differenz(a, b):
    """Use only after checking identity, assignment and duplicates."""
    reason = _reason(a, b)
    if reason:
        return Pair(a, b, None, reason, None, None)
    delta = tuple(y-x for x, y in zip(a.y, b.y, strict=True))
    mean, band = _average(a.x, delta)
    return Pair(a, b, delta, None, mean, band)


def schreiben(before, after, folder, en, stop):
    from textblatt import render

    pair = paar(before, after, stop)
    html = render(pair, en).encode("utf8")
    aktiv(stop)
    base = lokal(Path(folder).absolute())
    base.mkdir(exist_ok=True, parents=True)
    final = lokal(base / ("Vorschau-" + uuid.uuid4().hex))
    name = "RoomEQ-Compare.html"
    digest = hashlib.sha256(html).hexdigest()
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        stage = lokal(Path(tmp) / "Report")
        stage.mkdir()
        with (stage / name).open("xb") as f:
            f.write(html)
        if lokal(stage / name).read_bytes() != html:
            raise ValueError(CHANGED)
        for path, curve in ((before, pair.before), (after, pair.after)):
            if _read(path, stop)[1] != curve.digest:
                raise ValueError(CHANGED)
        aktiv(stop)
        stage.rename(final)
    return final / name, digest
