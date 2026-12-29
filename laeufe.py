# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Compare two completed local analyses, preserving separate L and R curves."""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

import messkette as mic
from archiv import _hash, _objekt, _schreiben
from importkurven import interpolate_to_grid, r160_grid
from importnachweis import LIMITS
from laufblatt import render_compare_html
from lokalpfad import lokal

DEFAULT_ALIGN_BAND_HZ = (400.0, 2000.0)


MODE_BAND_HZ = (20.0, 200.0)
MODE_MATCH_TOLERANCE_HZ = 3.0


@dataclass
class CurveDelta:
    freq_hz: np.ndarray
    delta_db: np.ndarray  # (nachher, angeglichen) - vorher
    alignment_shift_db: float  # auf die "nachher"-Kurve angewandte Verschiebung


@dataclass
class ModeComparison:
    freq_hz: float
    classification_before: str | None
    classification_after: str | None
    decay_confirmed_before: bool | None
    decay_confirmed_after: bool | None
    freq_after_hz: float | None = None


@dataclass
class CompareReport:
    generated_at: str
    before_dir: str
    after_dir: str
    delta_l: CurveDelta | None
    delta_r: CurveDelta | None
    spread_before_l_db: float | None
    spread_after_l_db: float | None
    spread_before_r_db: float | None
    spread_after_r_db: float | None
    mode_comparisons: list[ModeComparison] = field(default_factory=list)
    eq_proposal_count_before_l: int = 0
    eq_proposal_count_after_l: int = 0
    eq_proposal_count_before_r: int = 0
    eq_proposal_count_after_r: int = 0
    notes: list[str] = field(default_factory=list)
    align_band_hz: tuple[float, float] | None = DEFAULT_ALIGN_BAND_HZ

    mode_comparisons_r: list[ModeComparison] = field(default_factory=list)

    quellen: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def mode_comparisons_l(self) -> list[ModeComparison]:
        return self.mode_comparisons  # bisheriger Name bezeichnet ausschließlich L

    def _delta_summary(self, delta: CurveDelta | None) -> dict[str, Any] | None:
        if delta is None:
            return None
        band_mask = (delta.freq_hz >= MODE_BAND_HZ[0]) & (delta.freq_hz <= MODE_BAND_HZ[1])
        return {
            "alignment_shift_db": delta.alignment_shift_db,
            "mean_delta_db": float(np.nanmean(delta.delta_db)),
            "max_delta_db": float(np.nanmax(delta.delta_db)),
            "min_delta_db": float(np.nanmin(delta.delta_db)),
            "mean_delta_db_mode_band_20_200hz": (
                float(np.nanmean(delta.delta_db[band_mask])) if band_mask.any() else None
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "vorher_verzeichnis": self.before_dir,
            "nachher_verzeichnis": self.after_dir,
            "messwerte": {
                "spread_db_mean_l": {"vorher": self.spread_before_l_db, "nachher": self.spread_after_l_db},
                "spread_db_mean_r": {"vorher": self.spread_before_r_db, "nachher": self.spread_after_r_db},
            },
            "align_band_hz": list(self.align_band_hz) if self.align_band_hz is not None else None,
            "delta_kurven": {
                "l": self._delta_summary(self.delta_l),
                "r": self._delta_summary(self.delta_r),
                "hinweis": "Nur für verglichene Kanäle gibt es eine CSV mit der vollen Delta-Kurve.",
            },
            "modellannahmen": {
                "mode_comparisons": [asdict(m) for m in self.mode_comparisons_l],
                "mode_comparisons_l": [asdict(m) for m in self.mode_comparisons_l],
                "mode_comparisons_r": [asdict(m) for m in self.mode_comparisons_r],
            },
            "empfehlungen": {
                "eq_proposal_count_l": {
                    "vorher": self.eq_proposal_count_before_l, "nachher": self.eq_proposal_count_after_l
                },
                "eq_proposal_count_r": {
                    "vorher": self.eq_proposal_count_before_r, "nachher": self.eq_proposal_count_after_r
                },
            },
            "notes": self.notes,
            "quellen": self.quellen,
        }


def energetic_mean_db(values_db: np.ndarray, axis: int = 0) -> np.ndarray:
    """L_avg = 10*log10(mean(10**(L/10))) entlang `axis`, NaN-sicher.

    Eigene Definition: Leistungsmittel je Frequenzpunkt der uebergebenen Kurven
    (inkohaerent, keine Phaseninformation). Aehnlich REWs "RMS Average", aber nicht
    identisch: Die Zweitrechnung gegen REW 5.40 b154 (12.12.2026, #174) ergab bei
    Auto-Messungen Unterschiede bis ca. 0,9 dB im Mittel.
    """
    values_db = np.asarray(values_db, dtype=np.float64)
    # Festlegung Opus 18.12. (Befund Astra): +Inf ist kein Pegel -> Fehler. -Inf bedeutet
    # Leistung 0 und geht als 0 in das Leistungsmittel ein (mathematisch exakt).
    if np.any(np.isposinf(values_db)):
        raise ValueError("values_db enthaelt +Inf; kein gueltiger Pegel")
    # Stabil gegen Ueberlauf (10**(L/10) bei sehr grossen L): vor dem Potenzieren den
    # Maximalwert je Mittelungsachse abziehen (log-sum-exp). Ergebnis unveraendert.
    with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
        finite_or_nan = np.where(np.isfinite(values_db), values_db, np.nan)
        all_missing = np.all(np.isnan(finite_or_nan), axis=axis, keepdims=True)
        ref = np.where(all_missing, 0.0, np.nanmax(np.where(all_missing, 0.0, finite_or_nan), axis=axis, keepdims=True))
        linear_power = 10.0 ** ((values_db - ref) / 10.0)  # -Inf -> 0, NaN bleibt NaN
        mean_power = np.nanmean(linear_power, axis=axis)
        return 10.0 * np.log10(mean_power) + np.squeeze(ref, axis=axis)


def comparison_key(report: dict[str, Any]) -> tuple[Any, ...] | None:
    prov = report.get("provenance")
    source = prov.get("input_provenance") if isinstance(prov, dict) else None
    record = source.get("mic_calibration") if isinstance(source, dict) else None
    try:
        mic.validate(record)
    except ValueError:
        return None
    if not record or record["mode"] != "file":
        return None
    return record["orientation_deg"], record["file"], record["sha256"]


def _csv(freq_hz, columns):
    freq_hz = np.asarray(freq_hz, dtype=np.float64)
    for name, values in columns.items():
        values = np.asarray(values)
        if values.shape != freq_hz.shape:
            raise ValueError(f"Spalte {name!r} hat eine andere Laenge als freq_hz")

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(["freq_hz", *columns.keys()])
    for i, f in enumerate(freq_hz):
        row = [f"{f:.4f}"]
        for values in columns.values():
            v = values[i]
            row.append("" if (isinstance(v, float) and np.isnan(v)) else f"{v:.4f}")
        writer.writerow(row)
    return buffer.getvalue().encode()


NAMES = ("report.json", "frequency_table_l.csv", "frequency_table_r.csv")


def _snapshot(folder: Path) -> dict[str, bytes]:
    if not lokal(folder).is_dir():
        raise ValueError("Quellordner fehlt / Input directory missing")
    data = {}
    for name in NAMES:
        path = lokal(folder / name)
        if path.exists():
            if not path.is_file():
                raise ValueError(f"{name} ist keine Datei / Not a file")
            data[name] = path.read_bytes()
    if "report.json" not in data:
        raise FileNotFoundError("report.json fehlt / Missing report.json")
    return data


def _identity(data):
    files = {name: _hash(raw) for name, raw in data.items()}
    return _hash(json.dumps(files, sort_keys=True).encode()), files


def _check_report(data):
    # Only known numeric values and short category codes may enter the result.
    def number(x):
        return type(x) in (int, float) and math.isfinite(x)

    def check(valid):
        if not valid:
            raise ValueError("report.json prüfen / Malformed report.json")

    try:
        obj = _objekt(data["report.json"])
        check(all(isinstance(obj.get(k), dict) for k in ("messwerte", "modellannahmen")))
        advice = obj.get("empfehlungen", {})
        check(isinstance(advice, dict))
        model = obj["modellannahmen"]
        for channel in ("l", "r"):
            value = obj["messwerte"].get(f"{channel}_spread_db_mean")
            check(value is None or (number(value) and value >= 0))
            check(isinstance(advice.get("eq_proposals_" + channel, []), list))
        for key in ("mode_confirmations", "mode_confirmations_l", "mode_confirmations_r"):
            modes = model.get(key)
            if modes is None:
                continue
            check(isinstance(modes, list))
            for row in modes:
                check(isinstance(row, dict) and number(row.get("freq_hz")) and row["freq_hz"] > 0)
                check(isinstance(row.get("classification"), str) and
                      re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,63}", row["classification"]))
                check("decay_confirmed" in row and
                      (row["decay_confirmed"] is None or type(row["decay_confirmed"]) is bool))
        sub = model.get("sub_optimizer")
        if sub is not None:
            check(isinstance(sub, dict) and all(number(sub.get(k)) for k in
                  ("best_gain_db", "best_delay_ms", "best_polarity_deg")))
        return obj
    except (ValueError, OverflowError, RecursionError) as exc:
        raise ValueError("report.json prüfen / Malformed report.json") from exc


def _table(name, raw):
    try:
        parsed = _parse_csv(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    except (csv.Error, ValueError, OverflowError) as exc:
        raise ValueError(f"Tabelle {name} nicht lesbar") from exc
    if parsed is None:
        raise ValueError(f"Tabelle {name} braucht steigende Frequenzen und gültige Pegel")
    return parsed


def _read_frequency_table(path: Path):
    return _table(path.name, lokal(path.absolute()).read_bytes())


def _parse_csv(fh):
    reader = csv.reader(fh, strict=True)
    header = next(reader, [])
    if (len(header) != len(set(header)) or "" in header
            or not {"freq_hz", "averaged_spl_db"}.issubset(header)):
        raise ValueError("Spalten fehlen oder sind doppelt")
    columns: dict[str, list[float]] = {name: [] for name in header}
    for row in reader:
        if len(row) != len(header):
            raise ValueError(f"Zeile {reader.line_num} hat die falsche Spaltenzahl")
        for name, value in zip(header, row):
            columns[name].append(float("nan") if value == "" else float(value))
    data = {name: np.array(values, dtype=np.float64) for name, values in columns.items()}
    freq = data["freq_hz"]
    if (len(freq) < 2 or not np.all(np.isfinite(freq)) or np.any(freq <= 0)
            or np.any(np.diff(freq) <= 0) or not np.all(np.isfinite(data["averaged_spl_db"]))):
        return None
    return data


def _compute_curve_delta(
    before_table: dict[str, np.ndarray], after_table: dict[str, np.ndarray],
    align_band_hz: tuple[float, float] | None = DEFAULT_ALIGN_BAND_HZ,
) -> CurveDelta:
    before_freq = before_table["freq_hz"]
    after_freq = after_table["freq_hz"]
    common_start = max(before_freq.min(), after_freq.min())
    common_end = min(before_freq.max(), after_freq.max())
    target_grid = r160_grid(common_start, common_end)

    before_on_grid = interpolate_to_grid(before_freq, before_table["averaged_spl_db"], target_grid)
    after_on_grid = interpolate_to_grid(after_freq, after_table["averaged_spl_db"], target_grid)

    if align_band_hz is None:
        shift = 0.0
    else:
        if len(align_band_hz) != 2 or align_band_hz[0] >= align_band_hz[1]:
            raise ValueError(f"Ungueltiges Referenzband {align_band_hz!r} Hz")
        band_mask = (target_grid >= align_band_hz[0]) & (target_grid <= align_band_hz[1])
        if not band_mask.any():
            raise ValueError(f"Referenzband {align_band_hz} Hz liegt ausserhalb des gemeinsamen Frequenzbereichs")
        ref_before = float(energetic_mean_db(before_on_grid[band_mask]))
        ref_after = float(energetic_mean_db(after_on_grid[band_mask]))
        shift = ref_before - ref_after

    delta_db = (after_on_grid + shift) - before_on_grid
    if not np.isfinite(shift) or not np.all(np.isfinite(delta_db)):
        raise ValueError("Ungültige Pegeldifferenz")
    return CurveDelta(freq_hz=target_grid, delta_db=delta_db, alignment_shift_db=shift)


def _match_mode_comparisons(
    before_modes: list[dict[str, Any]], after_modes: list[dict[str, Any]]
) -> list[ModeComparison]:
    comparisons: list[ModeComparison] = []
    # Beide Seiten konkurrieren um dieselben Partner. Erst das engste
    # verfügbare Paar binden, bei Gleichstand die tieferen Frequenzen.
    candidates = sorted(
        (abs(b["freq_hz"] - a["freq_hz"]), b["freq_hz"], a["freq_hz"], i, j)
        for i, b in enumerate(before_modes)
        for j, a in enumerate(after_modes)
        if abs(b["freq_hz"] - a["freq_hz"]) <= MODE_MATCH_TOLERANCE_HZ
    )
    pairs: dict[int, int] = {}
    used_after: set[int] = set()
    for _, _, _, i, j in candidates:
        if i not in pairs and j not in used_after:
            pairs[i] = j
            used_after.add(j)

    for i, b in enumerate(before_modes):
        if i in pairs:
            a = after_modes[pairs[i]]
            comparisons.append(
                ModeComparison(
                    freq_hz=b["freq_hz"],
                    classification_before=b["classification"],
                    classification_after=a["classification"],
                    decay_confirmed_before=b["decay_confirmed"],
                    decay_confirmed_after=a["decay_confirmed"],
                    freq_after_hz=a["freq_hz"],
                )
            )
        else:
            comparisons.append(
                ModeComparison(
                    freq_hz=b["freq_hz"],
                    classification_before=b["classification"],
                    classification_after=None,
                    decay_confirmed_before=b["decay_confirmed"],
                    decay_confirmed_after=None,
                )
            )

    for i, a in enumerate(after_modes):
        if i not in used_after:
            comparisons.append(
                ModeComparison(
                    freq_hz=a["freq_hz"],
                    classification_before=None,
                    classification_after=a["classification"],
                    decay_confirmed_before=None,
                    decay_confirmed_after=a["decay_confirmed"],
                    freq_after_hz=a["freq_hz"],
                )
            )

    return comparisons


def _channel_modes(report: dict[str, Any], channel: str) -> list[dict[str, Any]] | None:
    model = report.get("modellannahmen", {})
    modes = model.get(f"mode_confirmations_{channel}")
    if modes is None and channel == "l":
        modes = model.get("mode_confirmations")
    return modes if isinstance(modes, list) else None


def _window_settings(report: dict[str, Any], channel: str, positions: list[str]) -> dict[str, tuple] | None:
    from messmanifest import _window_signature

    prov = report.get("provenance")
    source = prov.get("input_provenance") if isinstance(prov, dict) else None
    rows = source.get("measurements") if isinstance(source, dict) else None
    if not isinstance(rows, list):
        return None
    result = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("channel") != channel or row.get("position_id") not in positions:
            continue
        key = row["position_id"]
        signature = _window_signature({"raw": row.get("ir_windows")})
        if signature is None or None in signature or key in result:
            return None
        result[key] = signature
    return result if result.keys() == set(positions) else None


def _positions_match(
    before: dict[str, Any], after: dict[str, Any], channel: str, notes: list[str]
) -> bool:
    label = f"Kanal {channel.upper()}"
    key = f"positions_eq_{channel}"
    old, new = (r.get("messwerte", {}).get(key) for r in (before, after))
    for ids in (old, new):
        if ids is not None and (
            not isinstance(ids, list) or not ids or not all(isinstance(p, str) and p.strip() for p in ids)
            or len(ids) != len(set(ids))
        ):
            notes.append(f"{label} – ungültige Messpositionen. Kein Vergleich möglich.")
            return False
    if old is None or new is None:
        notes.append(f"{label} – Messpositionen nicht geprüft. Positionsangaben fehlen.")
        return True
    if set(old) != set(new):
        notes.append(
            f"{label} – unterschiedliche Messpositionen. Nur vorher {len(set(old) - set(new))}, "
            f"nur nachher {len(set(new) - set(old))}. Keine Delta-Kurve, Streuung oder Modenzuordnung."
        )
        return False
    previous = _window_settings(before, channel, old)
    current = _window_settings(after, channel, new)
    if previous is None or current is None:
        notes.append(f"{label} – IR-Fenster nicht vollständig belegt.")
    elif previous != current:
        notes.append(f"{label} – IR-Fenster unterscheiden sich. Das kann den Frequenzgang verändern.")
    return True


def _store(output, files, before, after, sources):
    # Validate again after rendering. No previous results are replaced or removed.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "Vergleich"
        stage.mkdir()
        for name, raw in files.items():
            _schreiben(stage / name, raw)
        if (_snapshot(before), _snapshot(after)) != sources:
            raise ValueError("Quelle geändert / Input changed")
        if lokal(output).exists():
            raise FileExistsError("Neues Ziel erforderlich / Choose a new folder")
        stage.rename(output)


def _prepare(before_dir, after_dir, output_dir):
    before, after, output = (lokal(Path(p).absolute()) for p in
                             (before_dir, after_dir, output_dir))
    if output.exists():
        raise FileExistsError("Neues Ziel erforderlich / Choose a new folder")
    if not output.parent.is_dir():
        raise ValueError("Zielpfad fehlt / Missing parent directory")
    # samefile also detects short 8.3 names referring to an input directory.
    for folder in (before, after):
        if any(folder.samefile(parent) for parent in output.parents):
            raise ValueError("Ziel außerhalb der Quellen wählen / Keep output outside both inputs")
    return before, after, output


def run_compare(
    before_dir: str | Path,
    after_dir: str | Path,
    output_dir: str | Path,
    align_band_hz: tuple[float, float] | None = DEFAULT_ALIGN_BAND_HZ,
    *, en: bool = False,
) -> CompareReport:
    before_dir, after_dir, output_dir = _prepare(before_dir, after_dir, output_dir)
    old_data, new_data = _snapshot(before_dir), _snapshot(after_dir)
    old_id, old_files = _identity(old_data)
    new_id, new_files = _identity(new_data)
    before_report, after_report = _check_report(old_data), _check_report(new_data)
    if align_band_hz is not None and (len(align_band_hz) != 2 or
            not all(type(x) in (int, float) and math.isfinite(x) for x in align_band_hz) or
            not 0 < align_band_hz[0] < align_band_hz[1]):
        raise ValueError("Ungültiges Referenzband / Invalid reference band")

    notes: list[str] = []
    for label, original in (("Vorher", before_report), ("Nachher", after_report)):
        original_notes = original.get("notes")
        if isinstance(original_notes, list) and LIMITS in original_notes:
            notes.append(f"{label}: {LIMITS}")
    before_mic = comparison_key(before_report)
    after_mic = comparison_key(after_report)
    if before_mic is None or before_mic != after_mic:
        notes.append("Mikrofonausrichtung oder Kalibrierdatei verschieden oder nicht belegt. "
                     "Unterschiede in den Höhen können vom Mikrofon kommen.")

    deltas: dict[str, CurveDelta | None] = {"l": None, "r": None}
    modes: dict[str, list[ModeComparison]] = {"l": [], "r": []}
    spreads: dict[str, tuple[float | None, float | None]] = {}
    for channel in ("l", "r"):
        spreads[channel] = (None, None)
        if not _positions_match(before_report, after_report, channel, notes):
            continue
        key = f"{channel}_spread_db_mean"
        spreads[channel] = (before_report.get("messwerte", {}).get(key), after_report.get("messwerte", {}).get(key))
        before_modes = _channel_modes(before_report, channel)
        after_modes = _channel_modes(after_report, channel)
        if before_modes is None or after_modes is None:
            notes.append(f"Kanal {channel.upper()} – Modenvergleich entfällt. Mindestens ein Bericht enthält keine Kanaldaten dafür.")
        else:
            modes[channel] = _match_mode_comparisons(before_modes, after_modes)
        name = f"frequency_table_{channel}.csv"
        if name not in old_data or name not in new_data:
            notes.append(
                f"Kanal '{channel}': frequency_table_{channel}.csv fehlt in mindestens einem der "
                "beiden Verzeichnisse - Delta-Kurve wird uebersprungen."
            )
            continue
        try:
            deltas[channel] = _compute_curve_delta(
                _table(name, old_data[name]),
                _table(name, new_data[name]),
                align_band_hz=align_band_hz,
            )
        except ValueError as exc:
            notes.append(f"Kanal '{channel}': Delta-Kurve uebersprungen ({exc}).")

    before_eq_l = before_report.get("empfehlungen", {}).get("eq_proposals_l", [])
    after_eq_l = after_report.get("empfehlungen", {}).get("eq_proposals_l", [])
    before_eq_r = before_report.get("empfehlungen", {}).get("eq_proposals_r", [])
    after_eq_r = after_report.get("empfehlungen", {}).get("eq_proposals_r", [])

    sub_before = before_report.get("modellannahmen", {}).get("sub_optimizer")
    sub_after = after_report.get("modellannahmen", {}).get("sub_optimizer")
    if sub_before and sub_after:
        notes.append(
            f"Subwoofer-Optimierung: Gain {sub_before['best_gain_db']:+.1f} dB -> "
            f"{sub_after['best_gain_db']:+.1f} dB, Delay {sub_before['best_delay_ms']:.1f} ms -> "
            f"{sub_after['best_delay_ms']:.1f} ms, Polaritaet {sub_before['best_polarity_deg']:.0f} Grad "
            f"-> {sub_after['best_polarity_deg']:.0f} Grad."
        )
    elif sub_before or sub_after:
        notes.append(
            "Subwoofer-Optimierungsergebnis ist nur in einem der beiden Durchlaeufe vorhanden - "
            "kein direkter Vergleich moeglich."
        )

    report = CompareReport(
        generated_at=datetime.now(UTC).isoformat(),
        before_dir=old_id,
        after_dir=new_id,
        delta_l=deltas["l"],
        delta_r=deltas["r"],
        spread_before_l_db=spreads["l"][0],
        spread_after_l_db=spreads["l"][1],
        spread_before_r_db=spreads["r"][0],
        spread_after_r_db=spreads["r"][1],
        mode_comparisons=modes["l"],
        mode_comparisons_r=modes["r"],
        eq_proposal_count_before_l=len(before_eq_l),
        eq_proposal_count_after_l=len(after_eq_l),
        eq_proposal_count_before_r=len(before_eq_r),
        eq_proposal_count_after_r=len(after_eq_r),
        notes=notes,
        align_band_hz=align_band_hz,
    )

    report.quellen = {"vorher": old_files, "nachher": new_files}
    files = {
        "compare_report.json": json.dumps(report.to_dict(), indent=2, ensure_ascii=False,
                                           allow_nan=False).encode(),
        "compare_report.html": render_compare_html(report, en=en).encode(),
    }
    for channel, delta in deltas.items():
        if delta is not None:
            files[f"compare_delta_{channel}.csv"] = _csv(delta.freq_hz, {"delta_db": delta.delta_db})
    _store(output_dir, files, before_dir, after_dir, (old_data, new_data))
    return report


def main(argv):
    p = argparse.ArgumentParser(description="Zwei lokale Auswertungen vergleichen / Compare two local runs")
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--en", action="store_true", help="English HTML")
    a = p.parse_args(argv)
    try:
        report = run_compare(a.before, a.after, a.output, en=a.en)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError,
            OverflowError, RecursionError, RuntimeError) as exc:
        reason = str(exc) if isinstance(exc, (ValueError, FileExistsError, FileNotFoundError)) else ""
        if reason in ("link", "local"):
            reason = "Lokaler Pfad ohne Links erforderlich / Local path without links required"
        p.exit(2, "Kein Ergebnis / No result · " + (reason or "Dateien prüfen / Check files") + "\n")
    channels = [k.upper() for k in ("l", "r") if getattr(report, "delta_" + k) is not None]
    print("compare_report.html · Δ", ", ".join(channels) or "keine Kurve / no curve",
          "·", len(report.notes), "Hinweise / notes")
    return 0
