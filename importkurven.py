# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""R160, Phaseninterpolation, Zeitfenster und geometrische Zusatzangaben."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from messmanifest import RewImportError


def require_finite_number(value: Any, name: str) -> float:
    """Endliche Zahl (int/float, kein bool, kein str) als float, sonst ValueError.

    Fuer Zeit- und Massangaben, die direkt in Rechnungen eingehen (z. B. `start_time_s`):
    `float(True)` = 1.0 und `float("0.1")` = 0.1 duerfen nicht still als Wert gelten.
    Ein Integer ausserhalb des float-Bereichs (z. B. 10**400 aus JSON) gilt als nicht
    endlich, statt mit OverflowError/TypeError abzubrechen.
    """
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} muss eine Zahl sein (war {value!r})")
    try:
        number = float(value)
    except OverflowError:
        raise ValueError(f"{name} muss endlich sein (ausserhalb des float-Bereichs)") from None
    if not np.isfinite(number):
        raise ValueError(f"{name} muss endlich sein, war {value}")
    return number


R160_STEPS_PER_DECADE = 160


def r160_grid(start_hz: float, end_hz: float) -> np.ndarray:
    """Erzeugt ein R160-Frequenzraster (log-aequidistant, 160 Stufen/Dekade)
    im Bereich [start_hz, end_hz] (inklusive Endpunkten, soweit sie exakt
    auf dem Raster liegen - sonst wird auf das naechstliegende Rasterintervall
    begrenzt).
    """
    # Haertung (Prioritaet 5): NaN/Inf muessen VOR dem "<= 0"-Vorzeichen-Check
    # explizit abgefangen werden - `float('nan') <= 0` ist `False`, ein NaN
    # wuerde diesen Check also stillschweigend passieren und erst viele
    # Zeilen spaeter bei `int(np.ceil(nan))` mit einem unklaren rohen
    # ValueError ("cannot convert float NaN to integer") abbrechen.
    if not (np.isfinite(start_hz) and np.isfinite(end_hz)):
        raise ValueError(
            f"start_hz ({start_hz}) und end_hz ({end_hz}) muessen endliche Zahlen sein (kein NaN/Inf)"
        )
    if start_hz <= 0 or end_hz <= 0:
        raise ValueError("start_hz und end_hz muessen positiv sein")
    if start_hz >= end_hz:
        raise ValueError("start_hz muss < end_hz sein")

    log_start = np.log10(start_hz)
    log_end = np.log10(end_hz)
    step = 1.0 / R160_STEPS_PER_DECADE

    # log10 kann eine exakte Mitte auf die falsche Seite der Grenze runden.
    # Je einen Nachbarn mitberechnen und auf den gemessenen Hz-Bereich begrenzen.
    first_index = int(np.ceil(log_start / step)) - 1
    last_index = int(np.floor(log_end / step)) + 1
    indices = np.arange(first_index, last_index + 1)
    with np.errstate(over="ignore", under="ignore"):
        candidates = np.power(10.0, indices * step)
    grid = candidates[(candidates >= start_hz) & (candidates <= end_hz)]
    if not grid.size:
        raise ValueError(f"Bereich [{start_hz}, {end_hz}] Hz enthaelt keinen R160-Gitterpunkt")
    # Bei subnormalen Frequenzen koennen mehrere Mitten auf denselben Float fallen.
    if grid[0] < np.finfo(float).tiny:
        return np.unique(grid)
    return grid


def interpolate_to_grid(
    source_freqs_hz: np.ndarray,
    source_values: np.ndarray,
    target_freqs_hz: np.ndarray,
    valid_start_hz: float | None = None,
    valid_end_hz: float | None = None,
) -> np.ndarray:
    """Interpoliert `source_values` (z. B. SPL in dB) linear im log10(f)-Raum
    auf `target_freqs_hz`.

    Keine Extrapolation: Zielpunkte ausserhalb von
    [source_freqs_hz.min(), source_freqs_hz.max()] oder ausserhalb von
    [valid_start_hz, valid_end_hz] (falls angegeben) werden als NaN markiert,
    nicht geraten.

    `source_freqs_hz`/`source_values` werden strikt geprueft (nicht leer,
    kein NaN/Inf, streng monoton steigend) und loesen bei Verstoss eine
    klare `ValueError` aus - ein fehlerhaftes Quellraster soll nicht
    stillschweigend in die Interpolation einfliessen. `target_freqs_hz`
    wird NICHT auf NaN/Inf geprueft: ein NaN-Zielpunkt erfuellt keine der
    Gueltigkeitsbedingungen (jeder Vergleich mit NaN ist `False`) und wird
    dadurch bereits automatisch als NaN im Ergebnis markiert - konsistent
    mit der "keine Extrapolation"-Regel, kein separater Fehlerfall.
    """
    source_freqs_hz = np.asarray(source_freqs_hz, dtype=np.float64)
    source_values = np.asarray(source_values, dtype=np.float64)
    target_freqs_hz = np.asarray(target_freqs_hz, dtype=np.float64)

    if source_freqs_hz.shape != source_values.shape:
        raise ValueError("source_freqs_hz und source_values muessen gleich lang sein")
    # Haertung (Prioritaet 5): explizit VOR der Monotonie-Pruefung, denn
    # `np.diff([...nan...]) <= 0` ist ueberall `False` (NaN-Vergleiche sind
    # nie wahr) - ein NaN im Quellraster wuerde die Monotonie-Pruefung
    # unbemerkt passieren und anschliessend stillschweigend in np.interp()
    # einfliessen (siehe reproduzierter Fall in tests/test_grid.py).
    if source_freqs_hz.size == 0:
        raise ValueError("source_freqs_hz/source_values duerfen nicht leer sein")
    if not np.all(np.isfinite(source_freqs_hz)):
        raise ValueError("source_freqs_hz darf kein NaN/Inf enthalten")
    if not np.all(np.isfinite(source_values)):
        raise ValueError("source_values darf kein NaN/Inf enthalten")
    if np.any(np.diff(source_freqs_hz) <= 0):
        raise ValueError("source_freqs_hz muss streng monoton steigend sein")

    log_source = np.log10(source_freqs_hz)
    log_target = np.log10(target_freqs_hz)

    # np.interp extrapoliert per Default konstant an den Raendern - das wird
    # hier bewusst unterbunden, indem alles ausserhalb des Quellbereichs
    # (und ausserhalb des gueltigen Bereichs) auf NaN gesetzt wird.
    with np.errstate(invalid="ignore"):
        interpolated = np.interp(log_target, log_source, source_values)

    in_source_range = (target_freqs_hz >= source_freqs_hz[0]) & (target_freqs_hz <= source_freqs_hz[-1])
    valid_mask = in_source_range
    if valid_start_hz is not None:
        valid_mask &= target_freqs_hz >= valid_start_hz
    if valid_end_hz is not None:
        valid_mask &= target_freqs_hz <= valid_end_hz

    result = np.where(valid_mask, interpolated, np.nan)
    return result


def is_log_equidistant(freq_hz: np.ndarray, rtol: float = 1e-6) -> bool:
    """True, wenn `freq_hz` (streng steigend, > 0) konstante Verhaeltnisse
    f[i+1]/f[i] hat (log-Raster wie REW `ppo`); lineare Raster -> False."""
    f = np.asarray(freq_hz, dtype=np.float64)
    if f.ndim != 1 or f.size < 2 or not np.all(np.isfinite(f)) or f[0] <= 0 or np.any(np.diff(f) <= 0):
        return False
    ratios = f[1:] / f[:-1]
    return bool(np.allclose(ratios, ratios[0], rtol=rtol, atol=0.0))


def coarse_phase_energy_fraction(
    spl_db: np.ndarray, phase_deg: np.ndarray, step_limit_deg: float = 45.0
) -> float:
    """Energieanteil der Rasterintervalle, in denen sich die (gewickelte) Phase
    zwischen Nachbarpunkten um mehr als `step_limit_deg` dreht (#175).

    Gewicht je Intervall = min(|H_i|^2, |H_i+1|^2): Schmale, tiefe Kammnull-
    stellen und Rauschen dort (Phasensprung ~180 Grad bei winzigem Betrag)
    tragen praktisch nichts bei; grobes Raster in Bereichen mit Energie
    (Aliasing beim Entpacken) dagegen voll. Ein Schritt von 360+x Grad
    erscheint als x - Unterabtastung sehr grosser Laufzeiten (Grenze bei
    45 Grad: tau ~ 45 / (360 * df), z. B. ~0,34 s bei df = 0,366 Hz) wird
    nicht erkannt."""
    a = np.asarray(spl_db, dtype=np.float64)
    ph = np.asarray(phase_deg, dtype=np.float64)
    if a.size < 2 or a.shape != ph.shape or not (np.all(np.isfinite(a)) and np.all(np.isfinite(ph))):
        return 1.0
    p = 10 ** ((a - np.max(a)) / 10)
    w = np.minimum(p[1:], p[:-1])
    step = np.abs(np.rad2deg(np.angle(np.exp(1j * np.deg2rad(np.diff(ph))))))
    total = float(np.sum(w))
    return float(np.sum(w[step > step_limit_deg]) / total) if total > 0 else 1.0


XYZ = ("width", "length", "height")
CHANNELS = ("l", "r", "sub")


def validate_geometry(geometry: Any, dimensions: Any) -> None:
    """Fehlende Angaben bleiben offen. Widersprüchliche Angaben sind Eingabefehler."""
    if not isinstance(geometry, dict) or geometry.keys() - {"source_positions_m", "dimension_ranges_m"}:
        raise ValueError("Objekt mit source_positions_m und/oder dimension_ranges_m erwartet")
    spans = geometry.get("dimension_ranges_m", {})
    sources = geometry.get("source_positions_m", {})
    if not isinstance(spans, dict) or spans.keys() - set(XYZ):
        raise ValueError("dimension_ranges_m erwartet length, width oder height")
    if not isinstance(sources, dict) or sources.keys() - set(CHANNELS):
        raise ValueError("source_positions_m erwartet l, r oder sub")
    limits = {}
    if dimensions is not None:
        if not isinstance(dimensions, list) or len(dimensions) != 3:
            raise ValueError("room_dimensions_m ungültig")
        for axis, value in zip(("length", "width", "height"), dimensions):
            limits[axis] = require_finite_number(value, axis)
    for axis, span in spans.items():
        if not isinstance(span, list) or len(span) != 2:
            raise ValueError(f"{axis}: [Minimum, Maximum] in Metern erwartet")
        lo, hi = (require_finite_number(v, axis) for v in span)
        if not 0 < lo <= hi or (axis in limits and not lo <= limits[axis] <= hi):
            raise ValueError(f"{axis}: ungültige Spanne oder Nennmaß außerhalb der Spanne")
        limits[axis] = lo
    for channel, coords in sources.items():
        if not isinstance(coords, list) or len(coords) != 3:
            raise ValueError(f"{channel}: [x, y, z] in Metern erwartet")
        for axis, value in zip(XYZ, coords):
            distance = require_finite_number(value, f"{channel}.{axis}")
            if distance < 0 or (axis in limits and distance > limits[axis]):
                raise ValueError(f"{channel}: Quelle außerhalb des Raums ({axis})")


def valid_position_m(value: Any) -> bool:
    """True, wenn `value` drei endliche Zahlen (x, y, z in m) sind."""
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return False
    return all(
        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v)) for v in value
    )


# Arbeitswerte: Fenster der Referenz-IR um t=0 (Bass-Abklingen < 3 s).
IR_WINDOW_BEFORE_S = 0.5
IR_WINDOW_AFTER_S = 3.0
# Phase: hoechstens 90 Grad zwischen gelieferten Punkten (Abstand zu den
# 180 Grad, ab denen np.unwrap in der Pipeline eingreift).
MAX_PHASE_STEP_DEG = 90.0
MAX_REFINE_ROUNDS = 30


def _ir_start_time_s(ir: dict[str, Any], name: str) -> float:
    """`start_time_s` streng pruefen (fehlt, bool, str, NaN/Inf -> RewImportError)."""
    try:
        return require_finite_number(ir.get("start_time_s"), "start_time_s")
    except ValueError as exc:
        raise RewImportError(f"{name}: Impulsantwort {exc}") from exc


def _resample_channel(fr: dict[str, Any], name: str, with_phase: bool) -> dict[str, Any]:
    freq = np.asarray(fr["freq_hz"], dtype=np.float64)
    spl = np.asarray(fr["spl_db"], dtype=np.float64)
    if fr.get("smoothing") not in (None, "None"):
        raise RewImportError(f"{name}: Frequenzgang ist geglaettet ({fr.get('smoothing')!r})")
    # Rohendpunkte mitliefern: so ergibt sich in der Pipeline derselbe
    # gemeinsame Bereich (common_start/end) wie aus den Rohdaten.
    grid = np.unique(np.concatenate([[freq[0]], r160_grid(float(freq[0]), float(freq[-1])), [freq[-1]]]))
    phase = None
    source_coarse = 0.0
    native_fr: dict[str, Any] | None = None
    if with_phase and fr.get("phase_deg") is not None:
        raw_phase = np.asarray(fr["phase_deg"], dtype=np.float64)
        if not np.all(np.isfinite(raw_phase)):
            raise RewImportError(f"{name}: Phase enthaelt NaN/Inf")
        unwrapped = np.rad2deg(np.unwrap(np.deg2rad(raw_phase)))
        grid, phase = _refine_for_phase(freq, unwrapped, grid, name)
        # #175: Energieanteil grober Rohphasenschritte - entscheidet, ob die R160-
        # Umrasterung vor der komplexen L+R-Summe verlaesslich ist (dichte Quelle,
        # z. B. lineares REW-Standardraster 0,37 Hz) oder nicht (grobes log-Raster).
        source_coarse = coarse_phase_energy_fraction(spl, raw_phase)
        # Natives Raster nur bei log-Raster mitliefern: dort ist die Summe an den
        # REW-Punkten exakt; lineare Raster (REW ohne ppo, ~60.000 Punkte) werden
        # nicht nativ genutzt (HF-lastige Mittel). Quellabstand separat prüfen.
        if is_log_equidistant(freq):
            native_fr = {"freq_hz": freq.tolist(), "spl_db": spl.tolist(), "phase_deg": raw_phase.tolist()}
    channel: dict[str, Any] = {
        "freq_hz": grid.tolist(),
        "spl_db": interpolate_to_grid(freq, spl, grid).tolist(),
    }
    if phase is not None:
        channel["phase_deg"] = phase.tolist()
        channel["source_coarse_phase_fraction"] = source_coarse
        # #183: Nur das ursprüngliche Frequenzraster belegt die Abtastung.
        if freq.size >= 2:
            channel["source_median_step_hz"] = float(np.median(np.diff(freq)))
    if native_fr is not None:
        channel["native_fr"] = native_fr
    return channel


def _refine_for_phase(
    freq: np.ndarray, unwrapped: np.ndarray, grid: np.ndarray, name: str
) -> tuple[np.ndarray, np.ndarray]:
    """Verdichtet das R160-Raster dort, wo sich die (entpackte) Phase
    zwischen Nachbarpunkten um >= MAX_PHASE_STEP_DEG dreht.

    Hintergrund: echte REW-Phasen enthalten eine Restlaufzeit (am echten REW
    bis ~200.000 Grad ueber 20 Hz-22 kHz). Die Pipeline entpackt jede
    gelieferte Phase erneut; bei Spruengen >= 180 Grad zwischen Punkten
    wuerde sie die Phase verfaelschen. Eingefuegt werden geometrische
    Mittelpunkte (Werte aus den Rohdaten, gleiche Interpolation wie die
    Pipeline). Alle R160-Gitterpunkte bleiben erhalten, die Pipeline trifft
    sie daher exakt."""
    phase = interpolate_to_grid(freq, unwrapped, grid)
    for _ in range(MAX_REFINE_ROUNDS):
        steps = np.abs(np.diff(phase))
        too_wide = np.nonzero(steps >= MAX_PHASE_STEP_DEG)[0]
        if too_wide.size == 0:
            return grid, phase
        mids = np.sqrt(grid[too_wide] * grid[too_wide + 1])
        grid = np.sort(np.concatenate([grid, mids]))
        phase = interpolate_to_grid(freq, unwrapped, grid)
    raise RewImportError(
        f"{name}: Phase laesst sich nicht eindeutig verdichten (Schritt >= {MAX_PHASE_STEP_DEG} Grad)"
    )


def _windowed_ir(ir: dict[str, Any], name: str, warnings: list[str] | None = None) -> dict[str, Any]:
    samples = np.asarray(ir["samples"], dtype=np.float64)
    dt = float(ir["sample_interval_s"])
    t0 = int(round(-_ir_start_time_s(ir, name) / dt))
    if not 0 <= t0 < samples.size:
        raise RewImportError(f"{name}: t=0 liegt ausserhalb der Impulsantwort")
    start = max(t0 - int(round(IR_WINDOW_BEFORE_S / dt)), 0)
    end = min(t0 + int(round(IR_WINDOW_AFTER_S / dt)), samples.size)
    # t=0 und Peak muessen zusammenpassen: liegt der Peak ausserhalb des
    # Importfensters, stimmt der Zeitbezug nicht (Timing-Referenz/Offset pruefen).
    peak = int(np.argmax(np.abs(samples)))
    if not start <= peak < end:
        raise RewImportError(
            f"{name}: Peak der Impulsantwort ({(peak - t0) * dt:+.3f} s) liegt ausserhalb des "
            f"Importfensters ({-IR_WINDOW_BEFORE_S:g} bis +{IR_WINDOW_AFTER_S:g} s um t=0) - Zeitbezug pruefen"
        )
    tail_s = (end - t0) * dt
    if warnings is not None and end - t0 < int(round(IR_WINDOW_AFTER_S / dt)):
        # Kein stilles Kuerzen: die Abklinganalyse hat dann weniger Nachlauf als geplant.
        warnings.append(f"{name}: Impulsantwort nach t=0 nur {tail_s:.2f} s statt {IR_WINDOW_AFTER_S:g} s")
    return {"samples": samples[start:end].tolist(), "sample_interval_s": dt}
