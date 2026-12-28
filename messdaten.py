# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Linear, unglättet und lokal. Zahlen aus den gespeicherten REW-Antworten."""
from __future__ import annotations

from array import array
import base64
import binascii
import hashlib
import math
import re
import sys
from typing import Any


IR_ROH = "/impulse-response?normalised=false"
IR_NORMIERT = "/impulse-response?normalised=true"
IR_EINHEIT = "percent"


UNGEGLAETTET = "None"
FR_LINEAR = f"/frequency-response?smoothing={UNGEGLAETTET}"


class RewApiError(RuntimeError):
    """Fehler bei der Kommunikation mit der REW-API."""


def _http_uuid(value: str) -> None:
    # REW verwendet UUIDs in Standardform. Insbesondere sind reservierte
    # Routen wie /measurements/selected-uuid keine Messungsziele.
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
        raise RewApiError("REW-HTTP erfordert eine vollstaendige UUID")


def decode_base64_float32(text: Any, field_name: str) -> array:
    """Dekodiert ein Base64-Feld der REW-API zu Big-Endian-Float32-Werten."""
    if not isinstance(text, str) or not text:
        raise RewApiError(f"REW-Feld {field_name!r} fehlt oder ist leer")
    try:
        raw_bytes = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RewApiError(f"REW-Feld {field_name!r} ist kein gueltiges Base64") from exc
    return decode_big_endian_float32(raw_bytes)


def _require_number(data: dict[str, Any], key: str) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise RewApiError(f"REW-Feld {key!r} fehlt oder ist keine endliche Zahl")
    return float(value)


def require_spl(fr: dict[str, Any], name: str) -> None:
    """Nur Pegel als SPL auswerten. Die Einheit belegt keine Kalibrierung."""
    if fr.get("unit") != "SPL":
        raise RewApiError(f"{name}: Frequenzgang meldet Einheit {fr.get('unit')!r}, erwartet SPL")


def _require_unsmoothed(data: Any, was: str) -> None:
    """Glaettung immer pruefen: angefordert ist smoothing=None.

    REW muss `smoothing` == "None" melden und ein lineares Raster (`freqStep`)
    liefern. Ein `ppo`-Raster ist an b154 das Zeichen einer Glaettung (belegt
    19.12.2026); geglaettete Daten werden nie still weitergereicht.
    """
    if not isinstance(data, dict):
        raise RewApiError(f"{was}-Antwort ist kein JSON-Objekt")
    if data.get("smoothing") != UNGEGLAETTET:
        raise RewApiError(f"{was}: REW meldet Glaettung {data.get('smoothing')!r} statt 'None'")
    if data.get("ppo") is not None or data.get("freqStep") is None:
        raise RewApiError(f"{was}: kein lineares Raster (ppo={data.get('ppo')!r}) - ungeglaettet erwartet")


def decode_frequency_response(data: Any, *, null_hz_linear: bool = False) -> dict[str, Any]:
    """Dekodiert die `/frequency-response`-Antwort (Format siehe Client).

    `null_hz_linear` nur fuer Fingerabdruecke: REW b156 liefert importierte lineare
    Frequenzgaenge mit startFreq 0 (live 19.12.2026). Analysen bleiben bei start > 0.
    """
    if not isinstance(data, dict):
        raise RewApiError("Frequenzgang-Antwort ist kein JSON-Objekt")
    spl = decode_base64_float32(data.get("magnitude"), "magnitude")
    if not all(map(math.isfinite, spl)):
        raise RewApiError("REW-Feld 'magnitude' enthaelt NaN/Inf")
    phase = None
    if data.get("phase") is not None:
        phase = decode_base64_float32(data.get("phase"), "phase")
        if not all(map(math.isfinite, phase)):
            raise RewApiError("REW-Feld 'phase' enthaelt NaN/Inf")
        if len(phase) != len(spl):
            raise RewApiError(
                f"phase ({len(phase)}) und magnitude ({len(spl)}) sind unterschiedlich lang"
            )
    start = _require_number(data, "startFreq")
    if start < 0 or (start == 0 and not (null_hz_linear and data.get("ppo") is None)):
        raise RewApiError("startFreq muss positiv sein")
    index = range(len(spl))
    if data.get("ppo") is not None:
        ppo = _require_number(data, "ppo")
        if ppo <= 0:
            raise RewApiError("ppo muss positiv sein")
        raise RewApiError("Archiv erfordert ein lineares Raster")
    elif data.get("freqStep") is not None:
        step = _require_number(data, "freqStep")
        if step <= 0:
            raise RewApiError("freqStep muss positiv sein")
        freq = array("d", (start + i * step for i in index))
    else:
        raise RewApiError("Frequenzgang-Antwort ohne ppo und ohne freqStep")
    return {
        "freq_hz": freq,
        "spl_db": spl,
        "phase_deg": phase,
        "smoothing": data.get("smoothing"),
        "unit": data.get("unit"),
    }


def decode_impulse_response(data: Any) -> dict[str, Any]:
    """Dekodiert die `/impulse-response`-Antwort (Format siehe Client)."""
    if not isinstance(data, dict):
        raise RewApiError("Impulsantwort-Antwort ist kein JSON-Objekt")
    samples = decode_base64_float32(data.get("data"), "data")
    if not all(map(math.isfinite, samples)):
        raise RewApiError("REW-Feld 'data' (Impulsantwort) enthaelt NaN/Inf")
    interval = _require_number(data, "sampleInterval")
    if interval <= 0:
        raise RewApiError("sampleInterval muss positiv sein")
    sample_rate = _require_number(data, "sampleRate") if data.get("sampleRate") is not None else None
    if sample_rate is not None and sample_rate <= 0:
        raise RewApiError("sampleRate muss positiv sein")
    # Zeitbasis: beide Angaben muessen zueinander passen, sonst ist unklar,
    # welche fuer Fensterung und t=0 gilt (Toleranz 1 ppm fuer Float32-Rundung).
    if sample_rate is not None and abs(sample_rate * interval - 1.0) > 1e-6:
        raise RewApiError(
            f"sampleRate ({sample_rate:g} Hz) und sampleInterval ({interval:g} s) passen nicht zusammen"
        )
    return {
        "samples": samples,
        "sample_interval_s": interval,
        "start_time_s": _require_number(data, "startTime"),
        "sample_rate_hz": sample_rate,
        "timing_reference": data.get("timingReference"),
        "unit": data.get("unit"),
    }


def decode_ir_windows(data: Any) -> dict[str, Any]:
    """Dekodiert die `/ir-windows`-Antwort. Nur echte bools werden als Flag
    uebernommen; alles andere wird None (unbelegt)."""
    if not isinstance(data, dict):
        raise RewApiError("IR-Fenster-Antwort ist kein Objekt")
    add_fdw = data.get("addFDW")
    add_mtw = data.get("addMTW")
    return {
        "add_fdw": add_fdw if isinstance(add_fdw, bool) else None,
        "add_mtw": add_mtw if isinstance(add_mtw, bool) else None,
        "raw": dict(data),
    }


def decode_big_endian_float32(raw_bytes: bytes) -> array:
    """Dekodiert einen Big-Endian-Float32-Byte-Stream (REW-API-Binaerformat).

    Wirft RewApiError, wenn die Laenge kein Vielfaches von 4 Bytes ist.
    """
    if len(raw_bytes) % 4 != 0:
        raise RewApiError(
            f"Byte-Stream-Laenge {len(raw_bytes)} ist kein Vielfaches von 4 "
            "(kein gueltiger Float32-Stream)"
        )
    values = array("f")
    values.frombytes(raw_bytes)
    if sys.byteorder == "little":
        values.byteswap()
    return array("d", values)


def ir_fingerprint(ir: dict[str, Any]) -> str:
    """SHA-256 der Impulsantwort, wie `RewClient.get_impulse_response` sie liefert
    (Samples float64, Startzeit, Abtastintervall, Normierungsflag)."""
    samples = array("d", ir["samples"])
    if sys.byteorder != "little":
        samples.byteswap()
    head = f"{float(ir['start_time_s'])!r}|{float(ir['sample_interval_s'])!r}|{bool(ir.get('normalised', True))}|"
    return hashlib.sha256(head.encode("ascii") + samples.tobytes()).hexdigest()
