# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Importauswahl und Qualitätsentscheidungen für ein geprüftes lokales Archiv."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping, Protocol

import numpy as np

import messkette as mic
from messkette import _role_error, _CHAIN_COMPARE_KEYS, KEF_EXPECTED_KEYS, chain_field_status
from messdaten import RewApiError, require_spl
from messmanifest import (
    INTEGRITY_UNCHANGED,
    RewImportError,
    SUPPORTED_PROFILE,
    SUPPORTED_MANIFEST_VERSION,
    _is_session_timestamp,
    _WINDOW_SIGNATURE_KEYS,
    manifest_integrity,
    _window_signature,
    _require_plain_windows,
    _check_identity,
)
from importnachweis import Kopien, LIMITS, measurement_provenance, serial_from_name, check_measurement
from importkurven import _ir_start_time_s, _resample_channel, _windowed_ir, valid_position_m


@dataclass(frozen=True)
class QcThresholds:
    """Arbeitshypothesen für die Sofort-QC (keine Messwerte, siehe Modul-
    Docstring). `aba_band_hz` folgt raum_akustik.md Abschnitt 15.5
    ('Drift-Check... Band 20-120 Hz')."""

    clip_margin_dbfs: float = 1.0
    min_pretrigger_snr_db: float = 20.0
    aba_drift_max_db: float = 1.0
    aba_band_hz: tuple[float, float] = (20.0, 120.0)
    pretrigger_fraction: float = 0.1  # Anteil der IR-Länge, der als Pre-Trigger gilt


@dataclass
class QcFinding:
    severity: str  # "ok" | "warning"
    check: str
    message: str

    def __str__(self) -> str:
        label = "OK" if self.severity == "ok" else "WARNUNG"
        return f"[{label}] {self.check}: {self.message}"


PRETRIGGER_GUARD_S = 0.1


def check_pretrigger_noise(
    ir_samples: np.ndarray, thresholds: QcThresholds, pretrigger_end: int | None = None
) -> QcFinding:
    """SNR zwischen Pre-Trigger-Segment (Rauschboden) und Peak (Messregel 5:
    'Stoergeraeusche beachten, verrauschte Messungen wiederholen').

    `pretrigger_end` (optional) begrenzt das Pre-Trigger-Segment zusaetzlich
    hart auf Samples vor diesem Index (z. B. t=0 der REW-IR abzueglich
    Sicherheitsabstand), damit der Peak nie im Rauschsegment liegt."""
    samples = np.asarray(ir_samples, dtype=np.float64)
    pretrigger_n = int(samples.size * thresholds.pretrigger_fraction)
    if pretrigger_end is not None:
        pretrigger_n = min(pretrigger_n, max(int(pretrigger_end), 0))
    if samples.size < 4 or pretrigger_n < 2:
        return QcFinding("warning", "noise_floor", "zu wenige Samples fuer Pre-Trigger-Rauschanalyse")
    pre = samples[:pretrigger_n]
    peak = float(np.max(np.abs(samples)))
    noise_rms = float(np.sqrt(np.mean(pre**2)))
    if peak <= 0.0 or noise_rms <= 0.0:
        # Ein exakt stiller Vorlauf ist bei einer echten Messung nicht plausibel
        # (abgeschnitten oder Null-Signal): SNR unpruefbar ist kein OK.
        return QcFinding(
            "warning",
            "noise_floor",
            "Rauschboden exakt 0 (Vorlauf fehlt oder Null-Signal) - SNR nicht pruefbar",
        )
    snr_db = 20.0 * np.log10(peak / noise_rms)
    if not np.isfinite(snr_db):
        return QcFinding("warning", "noise_floor", "SNR nicht endlich - Rauschabstand nicht pruefbar")
    if snr_db < thresholds.min_pretrigger_snr_db:
        return QcFinding(
            "warning",
            "noise_floor",
            f"SNR {snr_db:.1f} dB unter Schwelle {thresholds.min_pretrigger_snr_db} dB - "
            "Stoergeraeusche wahrscheinlich, Wiederholung empfohlen",
        )
    return QcFinding("ok", "noise_floor", f"SNR {snr_db:.1f} dB, kein Rausch-Verdacht")


EXPECTED_REW_SAMPLE_RATE = 48000.0


REQUIRED_COVERAGE_HZ = (20.0, 2000.0)


@dataclass(frozen=True)
class MetadataFinding:
    field: str
    problem: str  # "fehlend" | "ungueltig" | "widerspruechlich"
    message: str


def check_rew_metadata(raw: dict[str, Any] | None, *, confirmed_mic: bool = False) -> list[MetadataFinding]:
    """Prueft die Samplerate (48 kHz). Ohne bestätigte Kette gilt der alte
    Dateinamen-Hinweis (UMIK-1 90°). Mit Bestätigung prüft mic.check_measurement.
    Meldet nur: fehlende oder widerspruechliche Angaben werden NIE ergaenzt.
    Der Timing-Status wird durch diese Pruefung nicht veraendert.
    Eingabe: Mapping (Dict) oder None. Jeder andere Typ wird mit TypeError abgewiesen."""
    if raw is None:
        raw = {}
    elif not isinstance(raw, Mapping):
        raise TypeError(f"REW-Metadaten muessen ein Mapping/Dict sein, nicht {type(raw).__name__}")
    findings: list[MetadataFinding] = []

    sample_rate = raw.get("sampleRate")
    if sample_rate is None:
        findings.append(MetadataFinding("sampleRate", "fehlend", "sampleRate fehlt in den REW-Metadaten"))
    elif (
        isinstance(sample_rate, bool)
        or not isinstance(sample_rate, (int, float))
        or (isinstance(sample_rate, int) and abs(sample_rate) > 10**15)  # float() liefe sonst in OverflowError
    ):
        findings.append(MetadataFinding("sampleRate", "ungueltig", "sampleRate ist keine Zahl"))
    elif float(sample_rate) != EXPECTED_REW_SAMPLE_RATE:
        findings.append(
            MetadataFinding(
                "sampleRate", "widerspruechlich", f"sampleRate {float(sample_rate):g} Hz statt 48000 Hz"
            )
        )

    if confirmed_mic:  # mic.check_measurement hat Datei und Ausrichtung geprüft.
        return findings
    cal = raw.get("micCalPath")
    # REW 5.40 b156 liefert ohne Kalibrierung den Platzhalter aus #279.
    if cal is None or (isinstance(cal, str) and cal.strip() in ("", mic.NO_CAL)):
        findings.append(
            MetadataFinding(
                "micCalPath", "fehlend", "micCalPath fehlt - keine Mikrofonkalibrierung dokumentiert"
            )
        )
    elif not isinstance(cal, str):
        findings.append(MetadataFinding("micCalPath", "ungueltig", "micCalPath ist kein Text"))
    else:
        # Nur der Dateiname wird geprueft und ausgegeben (kein Pfad im Manifest/Log).
        # Erkannt wird UMIK-1 (nicht UMIK-2, nicht UMIK-10) oder der von
        # miniDSP vergebene Dateiname aus der Seriennummer (z. B.
        # "7000000_90deg.txt"). Das Modell ist aus der Seriennummer allein nicht
        # ableitbar (auch andere miniDSP-Modelle haben 7-stellige
        # Seriennummern); ein ausdruecklich anderes UMIK-Modell im Namen
        # wird als widerspruechlich gemeldet.
        file_name = re.split(r"[\\/]", cal)[-1].lower()
        other_umik = re.search(r"umik[-_ ]?(?!1(?!\d))\d+", file_name)
        is_umik1 = re.search(r"umik[-_ ]?1(?!\d)", file_name)
        is_serial_name = re.match(r"\d{3}-?\d{4}(?!\d)", file_name)
        if other_umik or not (is_umik1 or is_serial_name):
            findings.append(
                MetadataFinding("micCalPath", "widerspruechlich", "Kalibrierdatei nicht als UMIK-1 erkennbar")
            )
        # 90-Grad-Kennung nur hinter der Seriennummer suchen: sonst gaelte die
        # 0-Grad-Datei "7090123.txt" wegen der Ziffern der Seriennummer als 90 Grad.
        elif "90" not in (file_name[is_serial_name.end() :] if is_serial_name else file_name):
            findings.append(
                MetadataFinding(
                    "micCalPath", "widerspruechlich", "UMIK-1 Kalibrierdatei nicht als 90-Grad-Datei erkennbar"
                )
            )
    return findings


def check_frequency_coverage(raw: Mapping[str, Any] | None) -> list[MetadataFinding]:
    """Deckt die Messung den benoetigten Frequenzbereich ab? Nur Hinweis, sperrt nicht.

    REW liefert startFreq/endFreq in jedem MeasurementSummary (live belegt); fehlen
    sie, gibt es keinen Befund (nicht pruefbar ist hier kein Messfehler)."""
    if not isinstance(raw, Mapping):
        return []
    low, high = REQUIRED_COVERAGE_HZ
    values = [raw.get("startFreq"), raw.get("endFreq")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        return []
    start, end = float(values[0]), float(values[1])  # type: ignore[arg-type]  # oben geprueft
    if start > low or end < high:
        return [
            MetadataFinding(
                "Frequenzbereich",
                "widerspruechlich",
                f"Messung deckt {start:g}-{end:g} Hz ab, benoetigt {low:g}-{high:g} Hz - Sweep-Bereich in REW pruefen",
            )
        ]
    return []


NOT_AUTOMATICALLY_VERIFIED: tuple[str, ...] = (
    "KEF-Feinparameter (dB-/Hz-Werte zu Desk/Wall/Hoehen, Hochpass- und Sub-Frequenz, Sub-Pegel): "
    "aiokef liefert laut Doku nur Schalterstellungen (unverifiziert)",
    "Saxx-Zustand: nur dokumentarische Angabe, kein ausgelesener Hardware-Nachweis",
    "Mikrofonposition: nicht automatisch verifizierbar",
    "L/R-Kanalzuordnung: eine Vertauschung bleibt in der symmetrischen Summenpruefung unentdeckt",
)


REFERENCE_SOURCE_POSITION = "P01"
REFERENCE_POSITION_ID = "sofa_mitte"
CHANNEL_MAP = {"L": "l", "R": "r", "SAXX": "sub", "SUB": "sub"}
# Rev. 49 (raum_akustik.md 16.5): Block 3 im Zustand B -> B_L/B_R als l/r, B_LR (nur P01)
# als lr; lr geht nicht in Mittelung/EQ, nur in die Summenpruefung (pipeline).
ABA_IMPORT_STATES = ("B",)
ABA_CHANNEL_MAP = {"L": "l", "R": "r", "LR": "lr"}


class _RewClient(Protocol):
    def get_frequency_response(self, uuid: str) -> dict[str, Any]: ...

    def get_impulse_response(self, uuid: str) -> dict[str, Any]: ...

    def get_ir_windows(self, uuid: str) -> dict[str, Any]: ...

    def get_measurement_meta(self, uuid: str) -> dict[str, Any]: ...


def _uses_entry(entry: dict[str, Any], aba_state: str | None) -> bool:
    if entry.get("status", "completed") != "completed":
        return False
    return entry.get("aba_state") == aba_state


def _select_entries(
    manifest: dict[str, Any], aba_state: str | None = None
) -> dict[str, dict[str, dict[str, Any]]]:
    """Gibt {position_id: {kanal: eintrag}} der verwertbaren Messungen zurueck.

    `aba_state=None`: nur Positionsmessungen (ohne A-B-A-Zustand). `aba_state="B"`
    (Rev. 49): nur Messungen im Zustand B; Kanal LR (B_LR) nur an der
    Referenzposition und als `lr`."""
    if aba_state is not None and aba_state not in ABA_IMPORT_STATES:
        raise RewImportError(
            f"A-B-A-Zustand {aba_state!r} nicht importierbar (erlaubt: {', '.join(ABA_IMPORT_STATES)})"
        )
    channel_map = CHANNEL_MAP if aba_state is None else ABA_CHANNEL_MAP
    if (
        type(manifest.get("manifest_version")) is not int
        or manifest["manifest_version"] != SUPPORTED_MANIFEST_VERSION
    ):
        raise RewImportError(
            f"manifest_version {manifest.get('manifest_version')!r} nicht unterstuetzt "
            f"(erwartet {SUPPORTED_MANIFEST_VERSION}; Legacy-Manifeste haben keine Timing-QC)"
        )
    if manifest.get("profile") != SUPPORTED_PROFILE:
        raise RewImportError(
            f"Profil {manifest.get('profile')!r} nicht unterstuetzt (nur {SUPPORTED_PROFILE!r})"
        )
    if manifest.get("dry_run"):
        raise RewImportError("Dry-Run-Manifest enthaelt keine echten Messungen")

    selected: dict[str, dict[str, dict[str, Any]]] = {}
    seen_uuids: dict[Any, Any] = {}
    for entry in manifest.get("entries", []):
        if not _uses_entry(entry, aba_state):
            continue
        channel = channel_map.get(str(entry.get("channel", "")).upper())
        if channel is None:
            raise RewImportError(
                f"{entry.get('measurement_name')!r}: Kanal {entry.get('channel')!r} unbekannt "
                f"(erlaubt: {', '.join(channel_map)})"
            )
        if channel == "lr" and str(entry.get("position_id", "")) != REFERENCE_SOURCE_POSITION:
            raise RewImportError(
                f"{entry.get('measurement_name')!r}: L+R-Kontrollsweep nur an {REFERENCE_SOURCE_POSITION} vorgesehen"
            )
        if not entry.get("uuid"):
            raise RewImportError(f"{entry.get('measurement_name')!r}: abgeschlossen, aber ohne REW-UUID")
        if entry["uuid"] in seen_uuids:
            raise RewImportError(
                f"{entry.get('measurement_name')!r}: REW-UUID bereits fuer {seen_uuids[entry['uuid']]!r} verwendet "
                "- Zuordnung nicht eindeutig"
            )
        seen_uuids[entry["uuid"]] = entry.get("measurement_name")
        position = str(entry.get("position_id", ""))
        if not position:
            raise RewImportError(f"{entry.get('measurement_name')!r}: position_id fehlt")
        slot = selected.setdefault(position, {})
        if channel in slot:
            raise RewImportError(
                f"Position {position}: Kanal {channel} doppelt "
                f"({slot[channel].get('measurement_name')!r} und {entry.get('measurement_name')!r})"
            )
        slot[channel] = entry

    if not selected:
        if aba_state is not None:
            raise RewImportError(f"Manifest enthaelt keine abgeschlossenen Messungen im Zustand {aba_state}")
        if any(e.get("aba_state") is not None for e in manifest.get("entries", [])):
            raise RewImportError(
                "Manifest enthaelt nur A-B-A-Messungen (Vergleichsfolge) - keine Positionsmessungen"
            )
        raise RewImportError("Manifest enthaelt keine abgeschlossenen Messungen")
    if REFERENCE_SOURCE_POSITION not in selected:
        raise RewImportError(f"Referenzposition {REFERENCE_SOURCE_POSITION} (Couchmitte) fehlt")
    for position, channels in sorted(selected.items()):
        missing = [c for c in ("l", "r") if c not in channels]
        if missing:
            raise RewImportError(f"Position {position}: Kanal/Kanaele {', '.join(missing)} fehlen")
    with_sub = [p for p, ch in selected.items() if "sub" in ch]
    if with_sub and len(with_sub) != len(selected):
        without = sorted(set(selected) - set(with_sub))
        raise RewImportError(
            f"Sub nur an einem Teil der Positionen gemessen (fehlt an {', '.join(without)}); "
            "die Pipeline nutzt den Sub nur, wenn er ueberall vorliegt"
        )
    return selected


def _state_differences(name: str, values: list[Any]) -> list[str]:
    """Gleichheit eines Zustandswerts ueber das Tripel: alle fehlend = nicht abrufbar
    (zulaessig, z. B. ASIO-Felder beim Java-Treiber); teilweise fehlend oder
    verschieden = Zustand nicht belegt."""
    present = [v is not None for v in values]
    if not any(present):
        return []
    if not all(present):
        return [f"{name}: nicht bei allen Messungen belegt"]
    if any(v != values[0] for v in values[1:]):
        return [f"{name}: verschieden"]
    return []


def lr_state_gate(
    manifest: dict[str, Any],
    selected: dict[str, dict[str, dict[str, Any]]],
    manifest_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Zustandsnachweis fuer die L+R-Pruefung (#147, Rev. 49): B_L, B_R und B_LR an P01
    muessen in einem belegten, gleichen Zustand entstanden sein. Nur die L+R-Pruefung
    haengt daran; L und R bleiben einzeln verwendbar. None = kein B_LR vorhanden."""

    ref = selected.get(REFERENCE_SOURCE_POSITION, {})
    if "lr" not in ref:
        return None
    named = [(n, ref.get(c)) for n, c in (("B_L", "l"), ("B_R", "r"), ("B_LR", "lr"))]
    reasons: list[str] = []
    if any(e is None for _, e in named):
        reasons.append("B_L, B_R oder B_LR fehlt an P01")
        named = [(n, e) for n, e in named if e is not None]
    triple: list[dict[str, Any]] = [e for _, e in named if isinstance(e, dict)]

    not_applicable: list[str] = []
    unverified: set[str] = set()
    raw_chains = [e.get("rew_chain") for e in triple]
    chains: list[dict[str, Any]] = [c for c in raw_chains if isinstance(c, dict)]
    if len(chains) != len(raw_chains):
        reasons.append("REW-Messkette nicht bei allen drei Messungen gespeichert")
    else:
        channel_errors = [
            f"{name}: {error}"
            for name, entry in named
            if entry is not None
            and (error := _role_error(entry, name.removeprefix("B_"), manifest.get("block")))
        ]
        reasons.extend(channel_errors)
        statuses = [chain_field_status(c) for c in chains]
        for (name, _), st in zip(named, statuses):
            # Erwartete Angabe fehlt: nie als Uebereinstimmung werten, auch nicht wenn sie ueberall fehlt.
            if st["fehlend"]:
                reasons.append(f"REW-Messkette {name}: erwartete Angaben fehlen ({', '.join(st['fehlend'])})")
            unverified.update(st["ungeprueft"])
        na_sets = [set(st["nicht_anwendbar"]) for st in statuses]
        not_applicable = sorted(set.intersection(*na_sets)) if na_sets else []
        for key in _CHAIN_COMPARE_KEYS:
            if key in not_applicable:
                continue
            if key == "java_output_channel" and not channel_errors and len(triple) == 3:
                continue
            reasons += _state_differences(f"REW {key}", [c.get(key) for c in chains])

    raw_kefs = [e.get("kef_snapshot") for e in triple]
    kefs: list[dict[str, Any]] = [k for k in raw_kefs if isinstance(k, dict)]
    if len(kefs) != len(raw_kefs):
        reasons.append("KEF-Zustand nicht bei allen drei Messungen gespeichert")
    else:
        if any(k.get("volume") is None for k in kefs):
            reasons.append("KEF-Lautstaerke nicht bei allen drei Messungen belegt")
        missing_kef = sorted(
            k for k in KEF_EXPECTED_KEYS if k != "volume" and any(s.get(k) is None for s in kefs)
        )
        if missing_kef:
            reasons.append(f"KEF-Zustand nicht bei allen drei Messungen belegt ({', '.join(missing_kef)})")
        for key in sorted(set().union(*kefs)):
            reasons += _state_differences(f"KEF {key}", [k.get(key) for k in kefs])

    stamps = sorted(str(e.get("timestamp") or "") for e in triple)
    if not all(stamps):
        reasons.append("Zeitstempel fehlt")
    else:
        events = manifest.get("resume_events")
        if events is None:
            events = []
        if not isinstance(events, list):
            reasons.append("Fortsetzungsprotokoll (resume_events) ungueltig - Fortsetzungen nicht nachweisbar")
            events = []
        for event in events:
            # Nur Zeitpunkte im Format der Session (_now_iso) sind vergleichbar; alles andere
            # (Handbearbeitung, Altbestand vor #147) macht Fortsetzungen nicht nachweisbar.
            if not _is_session_timestamp(event):
                reasons.append(f"Fortsetzungsprotokoll enthaelt keinen gueltigen Zeitpunkt ({event!r})")
            elif stamps[0] < event <= stamps[-1]:
                reasons.append(f"Fortsetzung der Session zwischen B_L und B_LR ({event})")

    integrity = manifest_integrity(manifest_path, manifest)
    if integrity["status"] != INTEGRITY_UNCHANGED:
        reasons.append(f"Manifest-Integritaet {integrity['status']}: {integrity['grund']}")
    return {
        "zulaessig": not reasons,
        "gruende": reasons,
        "manifest_integritaet": integrity,
        # Transparenz (#147): nicht anwendbar != fehlend; ungeprueft = weder belegt noch uebereinstimmend.
        "nicht_anwendbar": not_applicable,
        "ungeprueft": sorted(f"REW {k}" for k in unverified) + list(NOT_AUTOMATICALLY_VERIFIED),
        "geltung": "positionsbezogen (P01); belegt keine physikalische Gleichheit des Geraeteverhaltens",
    }


def timing_ok(manifest: dict[str, Any]) -> bool:
    timing = manifest.get("timing_qc")
    return isinstance(timing, dict) and timing.get("status") == "OK"


def _measurement_meta(client: _RewClient, uuid: str) -> dict[str, Any] | None:
    """REW-Metadaten fuer Herkunftsangaben und `_check_metadata`. Ist der
    Abruf nicht moeglich, kommt None zurueck; `_check_metadata` sperrt dann."""
    try:
        meta = client.get_measurement_meta(uuid)
    except (RewApiError, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return meta if isinstance(meta, dict) else None


# Metadaten-Befunde (guided_session.check_rew_metadata), die den Import
# sperren: ohne Mikrofonkalibrierung ist der Frequenzgang um den Mikrofon-
# Frequenzgang verfaelscht; ohne gueltige Samplerate ist nichts vergleichbar.
# Alle anderen Befunde (z. B. 44,1 kHz statt 48 kHz, Kalibrierdatei nicht als
# 90-Grad-Datei erkennbar) sind Hinweise.
BLOCKING_METADATA_FINDINGS = {
    ("micCalPath", "fehlend"),
    ("micCalPath", "ungueltig"),
    ("sampleRate", "fehlend"),
    ("sampleRate", "ungueltig"),
}


def _check_metadata(
    meta: dict[str, Any] | None,
    name: str,
    sample_rates: dict[float, str],
    warnings: list[str],
    *,
    confirmed_mic: bool = False,
) -> None:
    """Prueft Kalibrierung und Samplerate einer Messung beim Import erneut
    (gegen den aktuellen REW-Stand, nicht nur das Manifest). Sperrt bei
    fehlender Kalibrierung, fehlender Samplerate und bei unterschiedlichen
    Sampleraten zwischen den Messungen. Ist die Metadaten-Abfrage selbst nicht
    moeglich, sperrt der Import ebenfalls (fail-closed, seit 09.12.2026): Sonst
    wuerde ein kurzer API-Fehler die Kalibrierpruefung stillschweigend umgehen."""

    if meta is None:
        raise RewImportError(
            f"{name}: REW-Metadaten nicht abrufbar - Kalibrierung und Samplerate nicht pruefbar; "
            "REW pruefen und Import wiederholen"
        )
    for finding in check_rew_metadata(meta, confirmed_mic=confirmed_mic):
        if (finding.field, finding.problem) in BLOCKING_METADATA_FINDINGS:
            raise RewImportError(f"{name}: {finding.message}")
        warnings.append(f"{name}: Metadaten {finding.field}: {finding.message}")
    for finding in check_frequency_coverage(meta):
        warnings.append(f"{name}: {finding.field}: {finding.message}")
    rate = float(meta["sampleRate"])
    if not np.isfinite(rate) or rate <= 0:
        raise RewImportError(f"{name}: sampleRate {rate!r} ist keine gueltige Samplerate")
    sample_rates.setdefault(rate, name)
    if len(sample_rates) > 1:
        listed = ", ".join(f"{r:g} Hz ({n})" for r, n in sorted(sample_rates.items()))
        raise RewImportError(f"Messungen mit unterschiedlicher Samplerate: {listed}")


# #153 (Fehlerinjektion Durchlauf 1, 11.12.2026): Pruefungen fuer JEDE importierte
# Messung, nicht nur fuer das L+R-Tripel. Schwellen aus bestehenden Projektregeln.
# Relative Abweichung IR-Abtastrate gegen sampleRate, ab der die Daten nicht zu den Angaben passen.
SAMPLE_RATE_REL_TOL = 1e-3


def normalize_mic_serial(value: str | None) -> str | None:
    if value is None:
        return None
    digits = re.sub(r"[\s-]", "", str(value))
    if not re.fullmatch(r"\d{7}", digits):
        raise RewImportError(f"Mikrofon-Seriennummer {value!r} ungueltig (erwartet 7 Ziffern)")
    return digits


def _check_calibration_identity(
    meta: dict[str, Any], name: str, expected: str | None, warnings: list[str], kopien: Kopien
) -> dict[str, Any]:
    """R4 (#153): Kalibrierdatei muss nachweislich zum verwendeten Mikrofon gehoeren.
    BESTAETIGT nur ueber die Seriennummer im Dateiinhalt. Widerspruch (Inhalt oder Name)
    sperrt. Nur der Dateiname passt, Inhalt nicht lesbar: NICHT_VERIFIZIERBAR (Hinweis).
    Ohne erwartete Seriennummer: NICHT_GEPRUEFT (Hinweis einmal je Import)."""
    path = meta.get("micCalPath")
    content_serial, digest = kopien.seriennummer, kopien.mikro_hash(path)
    name_serial = serial_from_name(path)
    info: dict[str, Any] = {
        "cal_serial_inhalt": content_serial,
        "cal_serial_name": name_serial,
        "cal_sha256": digest,
    }
    if expected is None:
        info["cal_identitaet"] = "NICHT_GEPRUEFT"
        return info
    for label, found in (("Dateiinhalt", content_serial), ("Dateiname", name_serial)):
        if found is not None and found != expected:
            raise RewImportError(
                f"{name}: Kalibrierdatei gehoert nicht zum erwarteten Mikrofon ({label}: Seriennummer {found}, "
                f"erwartet {expected}) - richtige Kalibrierdatei in REW laden"
            )
    if content_serial == expected:
        info["cal_identitaet"] = "BESTAETIGT"
    elif name_serial == expected:
        info["cal_identitaet"] = "NICHT_VERIFIZIERBAR"
        warnings.append(
            f"{name}: Kalibrierdatei nur per Dateiname dem Mikrofon {expected} zugeordnet "
            "(Inhalt nicht lesbar oder ohne SERNO) - Identitaet nicht verifizierbar"
        )
    else:
        raise RewImportError(
            f"{name}: Seriennummer der Kalibrierdatei weder aus Inhalt noch aus Namen lesbar - "
            f"Zuordnung zum Mikrofon {expected} nicht moeglich"
        )
    return info


def _check_assignment(meta: dict[str, Any], entry: dict[str, Any], name: str, warnings: list[str]) -> str:
    """Herkunft (#153): Gehoert die REW-Messung hinter der UUID zu diesem Manifest-Eintrag?
    Die Session setzt den REW-Namen auf den Messungsnamen (`rew_write == "ok"`). Ein
    Pruefsummen-Nachweis des Manifests belegt das nicht."""
    returned = meta.get("uuid")
    missing = returned is None or (isinstance(returned, str) and not returned.strip())
    if not missing and returned != entry["uuid"]:
        raise RewImportError(f"{name}: UUID der REW-Metadaten widerspricht der angefragten Messung")

    title = meta.get("title")
    if isinstance(title, str) and title and title != name and entry.get("rew_write") == "ok":
        raise RewImportError(
            f"{name}: REW-Messung hinter der UUID heisst {title!r} - Zuordnung zum Manifest widerspruechlich"
        )
    if missing:
        warnings.append(f"{name}: UUID der REW-Metadaten fehlt - Zuordnung nicht verifizierbar")
    if not isinstance(title, str) or title != name:
        warnings.append(f"{name}: Zuordnung REW-Messung/Manifest nicht verifizierbar (REW-Name {title!r})")
    elif not missing:
        return "BESTAETIGT"
    return "NICHT_VERIFIZIERBAR"


def _check_ir_quality(ir: dict[str, Any], meta: dict[str, Any], name: str, warnings: list[str]) -> None:
    """R5 (Sperre): IR-Abtastrate passt zu sampleRate. R6 (Hinweis): Pre-Trigger-SNR wie
    in der Session-QC und REW-`signalToNoisedB` gegen dieselbe Schwelle."""

    dt = float(ir["sample_interval_s"])
    rate = float(meta["sampleRate"])
    if not (np.isfinite(dt) and dt > 0) or abs(1.0 / dt - rate) > SAMPLE_RATE_REL_TOL * rate:
        raise RewImportError(
            f"{name}: Abtastrate der Impulsantwort ({1.0 / dt if dt > 0 else float('nan'):g} Hz) passt nicht zu "
            f"sampleRate {rate:g} Hz - Messung veraltet oder falsch zugeordnet"
        )
    thresholds = QcThresholds()
    samples = np.asarray(ir["samples"], dtype=np.float64)
    t0 = int(round(-_ir_start_time_s(ir, name) / dt))
    finding = check_pretrigger_noise(
        samples, thresholds, pretrigger_end=t0 - int(round(PRETRIGGER_GUARD_S / dt))
    )
    if finding.severity != "ok":
        # Peak gegen RMS des gesamten Vorlaufs: breitbandiges Rauschen und schmalbandige
        # Stoerer (Brummen) fliessen gemeinsam ein und werden NICHT getrennt bewertet.
        warnings.append(f"{name}: Pre-Trigger-SNR (nicht nach schmal-/breitbandig getrennt) {finding.message}")
    snr = meta.get("signalToNoisedB")
    if isinstance(snr, (int, float)) and not isinstance(snr, bool) and snr < thresholds.min_pretrigger_snr_db:
        warnings.append(
            f"{name}: REW signalToNoisedB {snr:g} dB unter {thresholds.min_pretrigger_snr_db:g} dB "
            "(Schwelle der Session-QC; Definition von REW nicht belegt)"
        )


def _check_data_coverage(fr: dict[str, Any], name: str, warnings: list[str]) -> None:
    """R7: Abdeckung aus den gelieferten Daten, nicht nur aus den Metadaten."""

    freq = np.asarray(fr["freq_hz"], dtype=np.float64)
    low, high = REQUIRED_COVERAGE_HZ
    if freq.size == 0 or not np.all(np.isfinite(freq)) or freq[0] > low or freq[-1] < high:
        span = f"{freq[0]:g}-{freq[-1]:g} Hz" if freq.size else "leer"
        warnings.append(f"{name}: Frequenzgang deckt {low:g} Hz-{high:g} Hz nicht ab (Daten: {span})")


def _state_warnings(used: list[tuple[str, dict[str, Any]]], block: int | None) -> list[str]:
    """R1/R2: Zustand je Messung belegt und zwischen den Messungen gleich (#147-Logik
    fuer alle Messungen: fehlend ist nie Uebereinstimmung)."""

    warnings: list[str] = []
    chains: list[tuple[str, dict[str, Any]]] = []
    kefs: list[tuple[str, dict[str, Any]]] = []
    roles_proven = True
    for name, entry in used:
        channel = entry.get("channel")
        if isinstance(channel, str) and channel.upper() in ("L", "R", "LR"):
            error = _role_error(entry, channel.upper(), block)
            if error:
                roles_proven = False
                warnings.append(f"{name}: {error}")
        else:
            # Separate Subwoofer-Einträge haben keine belegte Java-Rolle.
            roles_proven = False
        chain = entry.get("rew_chain")
        status = chain_field_status(chain if isinstance(chain, dict) else None)
        if status["fehlend"]:
            warnings.append(f"{name}: Zustand nicht belegt (REW-Messkette: {', '.join(status['fehlend'])})")
        if isinstance(chain, dict):
            chains.append((name, chain))
        kef = entry.get("kef_snapshot")
        missing = [k for k in KEF_EXPECTED_KEYS if not isinstance(kef, dict) or kef.get(k) is None]
        if missing:
            warnings.append(f"{name}: Zustand nicht belegt (KEF: {', '.join(missing)})")
        if isinstance(kef, dict):
            kefs.append((name, kef))

    def differing(label: str, rows: list[tuple[str, dict[str, Any]]], keys: tuple[str, ...]) -> None:
        for key in keys:
            values = {
                json.dumps(r.get(key), sort_keys=True, default=str) for _, r in rows if r.get(key) is not None
            }
            if len(values) > 1:
                warnings.append(f"Zustand zwischen den Messungen verschieden: {label} {key}")

    compared = tuple(k for k in _CHAIN_COMPARE_KEYS if k != "java_output_channel" or not roles_proven)
    differing("REW", chains, compared)
    differing("KEF", kefs, tuple(sorted({k for _, r in kefs for k in r})))
    return warnings


def build_pipeline_input(
    manifest: dict[str, Any],
    client: _RewClient,
    room_dimensions_m: tuple[float, float, float] | None = None,
    aba_state: str | None = None,
    manifest_path: str | Path | None = None,
    expected_mic_serial: str | None = None,
    *,
    kopien: Kopien,
) -> dict[str, Any]:
    """Baut das Pipeline-Eingabe-Dict (Format siehe `pipeline.py`).

    `aba_state="B"`: Block 3 nach Rev. 49 (siehe `_select_entries`).
    `expected_mic_serial`: Seriennummer des verwendeten Mikrofons (7 Ziffern); ohne
    Angabe wird die Kalibrierdatei nicht dem Mikrofon zugeordnet (Hinweis, #153)."""
    expected_mic_serial = normalize_mic_serial(expected_mic_serial)
    calibration = manifest.get("mic_calibration")
    if "mic_calibration" in manifest:
        try:
            mic.validate(calibration)
        except ValueError as exc:
            raise RewImportError(str(exc)) from exc
    without_cal = calibration is not None and calibration["mode"] == "uncalibrated"
    if without_cal and expected_mic_serial is not None:
        raise RewImportError("Seriennummer erwartet, aber Messreihe ohne Mikrofonkalibrierung")
    selected = _select_entries(manifest, aba_state)
    with_phase = timing_ok(manifest)
    positions: list[dict[str, Any]] = []
    known_angles: set[int] = set()
    provenance_rows: list[dict[str, Any]] = []
    metadata_warnings: list[str] = []
    if expected_mic_serial is None and not without_cal:
        metadata_warnings.append(
            "Kalibrierdatei nicht gegen die Mikrofon-Seriennummer geprueft (--mic-seriennummer fehlt)"
        )
    used_entries: list[tuple[str, dict[str, Any]]] = []
    sample_rates: dict[float, str] = {}
    window_signatures: dict[tuple[Any, ...], str] = {}
    # Referenzposition zuerst, dann P02.. in fester Reihenfolge.
    order = [REFERENCE_SOURCE_POSITION] + sorted(p for p in selected if p != REFERENCE_SOURCE_POSITION)
    for source_id in order:
        is_reference = source_id == REFERENCE_SOURCE_POSITION
        position: dict[str, Any] = {"id": REFERENCE_POSITION_ID if is_reference else source_id}
        for channel, entry in sorted(selected[source_id].items()):
            name = str(entry.get("measurement_name") or f"{source_id}_{channel}")
            n_before = len(metadata_warnings)
            meta = _measurement_meta(client, entry["uuid"])
            if calibration is not None:
                try:
                    recorded = entry.get("rew_provenance")
                    angle = recorded.get("mic_orientation_deg") if isinstance(recorded, dict) else None
                    if type(angle) is not int or angle != calibration["orientation_deg"]:
                        raise ValueError("Mikrofonausrichtung fehlt oder wechselt innerhalb der Reihe")
                    check_measurement(
                        calibration,
                        entry.get("rew_chain"),
                        meta,
                        kopien.mikro_hash(meta.get("micCalPath") if meta else None),
                    )
                except ValueError as exc:
                    raise RewImportError(f"{name}: {exc}") from exc
            _check_metadata(meta, name, sample_rates, metadata_warnings, confirmed_mic=calibration is not None)
            assert meta is not None  # _check_metadata sperrt sonst
            if calibration is None:
                angle = mic.file_orientation(meta["micCalPath"])
                if angle is not None:
                    known_angles.add(angle)
                if len(known_angles) > 1:
                    raise RewImportError("Kalibrierdateien für 0° und 90° in derselben Messreihe")
            if without_cal:
                metadata_warnings.append(f"{name}: {LIMITS}")
                cal_info = {"cal_identitaet": "OHNE_KALIBRIERUNG"}
            else:
                cal_info = _check_calibration_identity(
                    meta, name, expected_mic_serial, metadata_warnings, kopien
                )
            assignment = _check_assignment(meta, entry, name, metadata_warnings)
            used_entries.append((name, entry))
            try:
                windows = client.get_ir_windows(entry["uuid"])
                _require_plain_windows(windows, name)
                signature = _window_signature(windows)
                if signature is None:
                    raise RewImportError(
                        f"{name}: REW-IR-Fensterung unvollstaendig (erwartet "
                        f"{', '.join(_WINDOW_SIGNATURE_KEYS)}) - Vergleichbarkeit der "
                        "Frequenzgaenge nicht nachweisbar"
                    )
                window_signatures.setdefault(signature, name)
                if len(window_signatures) > 1:
                    listed = "; ".join(
                        f"{n}: " + ", ".join(f"{k}={v}" for k, v in zip(_WINDOW_SIGNATURE_KEYS, s))
                        for s, n in window_signatures.items()
                    )
                    raise RewImportError(
                        "Messungen mit unterschiedlicher REW-IR-Fensterung (Frequenzgaenge nicht vergleichbar): "
                        + listed
                    )
                fr = client.get_frequency_response(entry["uuid"])
                try:
                    require_spl(fr, name)
                except RewApiError as exc:
                    raise RewImportError(str(exc)) from exc
                _check_data_coverage(fr, name, metadata_warnings)
                data = _resample_channel(fr, name, with_phase)
                ir_normalised = None
                # #153: IR jeder Messung pruefen (Abtastrate gegen Angaben, Rauschabstand).
                ir = client.get_impulse_response(entry["uuid"])
                identity = _check_identity(meta, ir, entry, name, metadata_warnings)
                _check_ir_quality(ir, meta, name, metadata_warnings)
                if is_reference and channel in ("l", "r"):
                    data["impulse_response"] = _windowed_ir(ir, name, metadata_warnings)
                    # REW normiert ohne ausdrueckliche Angabe auf Peak 1,0 (belegt 09.12.2026).
                    ir_normalised = ir.get("normalised")
            except RewImportError:
                raise
            except (KeyError, TypeError, ValueError, IndexError, ArithmeticError) as exc:
                raise RewImportError(f"{name}: REW-Daten nicht verwertbar ({exc})") from exc
            notes = entry.get("notes_text")
            if notes:
                data["notes"] = str(notes)
            position[channel] = data
            provenance_rows.append(
                {
                    "position_id": position["id"],
                    "channel": channel,
                    "uuid": entry["uuid"],
                    "measurement_name": name,
                    **measurement_provenance(meta, windows.get("raw"), kopien),
                    **cal_info,
                    "zuordnung": assignment,
                    "identitaet": identity,
                    "_n_warn": (n_before, len(metadata_warnings)),
                    **({"ir_normalised": ir_normalised} if ir_normalised is not None else {}),
                }
            )
        if source_id == REFERENCE_POSITION_ID:
            raise RewImportError("P01 doppelt angegeben / Duplicate reference position")
        positions.append(position)

    state_warnings = _state_warnings(used_entries, manifest.get("block"))
    metadata_warnings += state_warnings
    integrity = manifest_integrity(manifest_path, manifest)
    global_reasons: list[str] = []
    if integrity["status"] != INTEGRITY_UNCHANGED:
        global_reasons.append(f"Manifest-Integritaet {integrity['status']}: {integrity['grund']}")
    if expected_mic_serial is None and not without_cal:
        global_reasons.append("Kalibrierdatei nicht gegen die Mikrofon-Seriennummer geprueft")
    global_reasons += [w for w in state_warnings if w.startswith("Zustand zwischen")]
    metadata_warnings += [r for r in global_reasons if r.startswith("Manifest-Integritaet")]
    # Statusfortpflanzung (#153): jede Messung traegt ihren eigenen Status; Gruende des
    # ganzen Imports gelten fuer alle Messungen. Der Gesamtstatus ist der schlechteste.
    for row in provenance_rows:
        lo, hi = row.pop("_n_warn")
        own = metadata_warnings[lo:hi] + [
            w for w in state_warnings if w.startswith(f"{row['measurement_name']}:")
        ]
        reasons = own + global_reasons
        row["import_status"] = "EINGESCHRAENKT" if reasons else "GUELTIG"
        row["import_gruende"] = reasons
    import_status = (
        "EINGESCHRAENKT" if any(r["import_status"] != "GUELTIG" for r in provenance_rows) else "GUELTIG"
    )

    result: dict[str, Any] = {
        "positions": positions,
        "provenance": {
            # Nur die Paketversion, kein Git-Commit/Python: derselbe REW-Stand
            # ergibt beim erneuten Import dieselben Bytes (run_id stabil).
            # Commit und Python stehen in report.json (pipeline.py).
            "tool": "RoomEQ-Compare import-rew",
            "analyzer_version": "0.3.0",
            "manifest_run_id": manifest.get("run_id"),
            "aba_state": aba_state,
            "timing_qc": manifest.get("timing_qc"),
            "rew_versions": manifest.get("rew_versions"),
            "rew_settings": manifest.get("rew_settings"),
            "phase_imported": with_phase,
            "measurements": provenance_rows,
            "metadata_warnings": metadata_warnings,
            "manifest_integritaet": integrity,
            "import_status": import_status,
            "mic_serial_expected": expected_mic_serial,
            **({"mic_calibration": calibration} if calibration else {}),
        },
    }
    if room_dimensions_m is not None:
        result["room_dimensions_m"] = [float(v) for v in room_dimensions_m]
    gate = lr_state_gate(manifest, selected, manifest_path)
    if gate is not None:
        result["lr_check_gate"] = gate
    return result


def import_warnings(manifest: dict[str, Any], aba_state: str | None = None) -> list[str]:
    """Hinweise, die der Import nicht in die Pipeline-JSON uebernimmt:
    fehlende Timing-Freigabe (Phase verworfen) und QC-/Metadaten-Warnungen
    der verwendeten Messungen aus der guided session."""
    warnings: list[str] = []
    if not timing_ok(manifest):
        timing = manifest.get("timing_qc") or {}
        reason = timing.get("reason", "kein Timing-QC im Manifest") if isinstance(timing, dict) else "ungueltig"
        warnings.append(
            f"Phase nicht uebernommen (Timing-QC nicht OK: {reason}) - Do-No-Harm-Gate wird INCONCLUSIVE, "
            "Exporte bleiben gesperrt"
        )
    for entry in manifest.get("entries", []):
        if not _uses_entry(entry, aba_state):
            continue
        name = entry.get("measurement_name")
        for finding in entry.get("qc_findings") or []:
            if isinstance(finding, dict) and finding.get("severity") != "ok":
                warnings.append(f"{name}: QC {finding.get('check')}: {finding.get('message')}")
        for finding in entry.get("metadata_findings") or []:
            if isinstance(finding, dict):
                warnings.append(
                    f"{name}: Metadaten {finding.get('field', '')}: {finding.get('message', finding)}"
                )
    return warnings


def apply_coordinates(result: dict[str, Any], coordinates: dict[str, Any]) -> None:
    """Uebertraegt Koordinaten (#155). Unbekannte IDs oder ungueltige Werte sperren den Import."""

    if not isinstance(coordinates, dict):
        raise RewImportError("Koordinaten: Wurzel muss ein Objekt {Positions-ID: [x, y, z]} sein")
    if REFERENCE_SOURCE_POSITION in coordinates and REFERENCE_POSITION_ID in coordinates:
        raise RewImportError("P01 doppelt angegeben / Duplicate reference position")
    alias = {REFERENCE_SOURCE_POSITION: REFERENCE_POSITION_ID}
    by_id = {p["id"]: p for p in result["positions"]}
    for key, value in coordinates.items():
        pid = alias.get(key, key)
        if pid not in by_id:
            raise RewImportError(f"Koordinaten: Position {key!r} ist nicht im Import enthalten")
        if not valid_position_m(value):
            raise RewImportError(f"Koordinaten: {key!r} ist nicht [x, y, z] mit endlichen Zahlen in m")
        by_id[pid]["position_m"] = [float(v) for v in value]
    missing = sorted(pid for pid, p in by_id.items() if "position_m" not in p)
    result["provenance"]["koordinaten_fehlen"] = missing
