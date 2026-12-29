# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Berechnung aus gespeicherten Antworten einer Kampagne."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from kampagne import BEREICHE, BEZUG_HZ, _strukturfehler, _messungen, _grundlage, _text
from messdaten import decode_frequency_response, require_spl, _require_unsmoothed

GRENZE_GLEICH_DB = 3.0  # Arbeitshypothese
GRENZE_ORTSABH_DB = 6.0  # Arbeitshypothese


@dataclass
class Auswertung:
    art: str  # "positionen" | "wiederholbarkeit"
    beurteilbar: bool
    grund: str = ""
    bereiche: list[dict[str, Any]] = field(default_factory=list)
    gesamtpegel_unterschied_db: float | None = None
    datengrundlage: list[dict[str, Any]] = field(default_factory=list)


def bandpegel(f: np.ndarray, spl: np.ndarray, lo: float, hi: float) -> float:
    """Energetischer Mittelwert der Kurve im Bereich [lo, hi)."""
    m = (f >= lo) & (f < hi)
    if not m.any():
        return float("nan")
    return float(10.0 * np.log10(np.mean(10.0 ** (spl[m] / 10.0))))


def lies_kurven(antworten: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Leseschnittstelle für bereits zugeordnete lokale Antworten je guter Messung."""
    if not isinstance(antworten, list):
        raise ValueError("Liste der Messungen fehlt")
    kurven = []
    for row in antworten:
        if not isinstance(row, dict) or not all(_text(row.get(key)) for key in ("uuid", "titel", "position")):
            raise ValueError("Messungsangaben unvollständig")
        roh = row.get("fr")
        if not isinstance(roh, dict):
            raise ValueError("Frequenzantwort fehlt")
        _require_unsmoothed(roh, "Frequenzgang")
        fr = decode_frequency_response(roh)
        require_spl(fr, row["titel"])
        kurven.append(
            dict(
                uuid=row["uuid"],
                titel=row["titel"],
                position=row["position"],
                f=np.asarray(fr["freq_hz"], dtype=np.float64),
                spl=np.asarray(fr["spl_db"], dtype=np.float64),
                glaettung=fr["smoothing"],
                freqStep=roh.get("freqStep"),
                ppo=roh.get("ppo"),
                startFreq=roh.get("startFreq"),
                ir_fenster=row.get("ir_fenster"),
            )
        )
    if kurven:
        error = _strukturfehler({"datengrundlage": kurven}) or _messungen(kurven)
        if error:
            raise ValueError(error)
    return kurven


def aus_antworten(antworten, gleiche_stelle):
    """Werte die explizit gewählte Messart aus. Positionen nicht aus der Kalibrierung raten."""
    if type(gleiche_stelle) is not bool:
        raise ValueError("Messart fehlt")
    kurven = lies_kurven(antworten)
    if not gleiche_stelle and len({k["position"] for k in kurven}) != len(kurven):
        raise ValueError("Messposition doppelt")
    if kurven and len(_grundlage({"auswertung": {"datengrundlage": kurven}})) != 1:
        raise ValueError("Raster, Glättung oder Fenster weichen ab")
    return als_json(auswerten(kurven, gleiche_stelle))


def urteil(streuung: float, art: str) -> str:
    if not np.isfinite(streuung):
        return "keine Daten"
    if streuung <= GRENZE_GLEICH_DB:
        return "stimmt überein" if art == "positionen" else "wiederholbar"
    if streuung <= GRENZE_ORTSABH_DB:
        return "teils abweichend" if art == "positionen" else "schwankt"
    return "ortsabhängig" if art == "positionen" else "schwankt stark"


def auswerten(kurven: list[dict[str, Any]], gleiche_stelle: bool) -> Auswertung:
    art = "wiederholbarkeit" if gleiche_stelle else "positionen"
    erg = Auswertung(
        art, False, datengrundlage=[{k: v for k, v in k_.items() if k not in ("f", "spl")} for k_ in kurven]
    )
    if len(kurven) < 2:
        erg.grund = "Weniger als zwei gute Messungen - nichts zu vergleichen."
        return erg
    f0 = kurven[0]["f"]
    if any(
        k["f"].ndim != 1
        or not k["f"].size
        or k["f"].shape != k["spl"].shape
        or not np.all(np.isfinite(k["f"]))
        or not np.all(np.isfinite(k["spl"]))
        or np.any(k["f"] <= 0)
        or np.any(np.diff(k["f"]) <= 0)
        for k in kurven
    ):
        erg.grund = "Ungültiges Frequenzraster oder ungültige Pegel."
        return erg
    if any(k["f"].shape != f0.shape or not np.array_equal(k["f"], f0) for k in kurven[1:]):
        erg.grund = "Die Messungen haben verschiedene Frequenzraster - nicht vergleichbar."
        return erg
    bezug = [bandpegel(k["f"], k["spl"], *BEZUG_HZ) for k in kurven]
    if not all(np.isfinite(bezug)):
        erg.grund = "Bezugsband ohne verwertbare Daten."
        return erg
    erg.gesamtpegel_unterschied_db = float(np.max(bezug) - np.min(bezug))
    for name, lo, hi in BEREICHE:
        rel = [bandpegel(k["f"], k["spl"], lo, hi) - b for k, b in zip(kurven, bezug)]
        s = float(np.max(rel) - np.min(rel)) if all(np.isfinite(rel)) else float("nan")
        erg.bereiche.append(
            {
                "bereich": name,
                "von_hz": lo,
                "bis_hz": hi,
                "streuung_db": s,
                "urteil": urteil(s, art),
                "relativpegel_db": rel,
            }
        )
    erg.beurteilbar = True
    return erg


def seite(a: Auswertung) -> list[str]:
    titel = (
        "AUSWERTUNG - Wiederholbarkeit (alle an derselben Stelle)"
        if a.art == "wiederholbarkeit"
        else "AUSWERTUNG - Streuung zwischen den Positionen"
    )
    if not a.beurteilbar:
        return [titel, f"   {a.grund}"]
    zeilen = [titel, f"   {'Bereich':<10}{'Hz':>12}{'Streuung':>10}   Urteil"]
    for b in a.bereiche:
        hz = f"{b['von_hz']:g}-{b['bis_hz']:g}"
        s = "-" if not np.isfinite(b["streuung_db"]) else f"{b['streuung_db']:.1f} dB"
        zeilen.append(f"   {b['bereich']:<10}{hz:>12}{s:>10}   {b['urteil']}")
    zeilen.append(f"   Gesamtpegel-Unterschied: {a.gesamtpegel_unterschied_db:.1f} dB")
    zeilen.append(
        f"   Grenzen {GRENZE_GLEICH_DB:g}/{GRENZE_ORTSABH_DB:g} dB sind Arbeitswerte. Keine Korrekturvorschläge."
    )
    return zeilen


def als_json(a: Auswertung) -> dict[str, Any]:
    def rein(x: Any) -> Any:
        if isinstance(x, float) and not np.isfinite(x):
            return None
        if isinstance(x, (np.floating,)):
            return rein(float(x))
        if isinstance(x, list):
            return [rein(v) for v in x]
        if isinstance(x, dict):
            return {k: rein(v) for k, v in x.items()}
        return x

    return rein(
        {
            "art": a.art,
            "beurteilbar": a.beurteilbar,
            "grund": a.grund,
            "bezug_hz": list(BEZUG_HZ),
            "bereiche": a.bereiche,
            "gesamtpegel_unterschied_db": a.gesamtpegel_unterschied_db,
            "datengrundlage": a.datengrundlage,
        }
    )
