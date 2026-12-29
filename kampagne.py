# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Zwei gespeicherte Kampagnen und optional zwei Reihen ohne Änderung."""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import sys
from hashlib import sha256
from archiv import _objekt
from lokalpfad import lokal
from import_rew import schreiben

BEREICHE = (
    ("Tiefbass", 20.0, 60.0),
    ("Bass", 60.0, 200.0),
    ("Grundton", 200.0, 800.0),
    ("Mitten", 800.0, 3000.0),
    ("Höhen", 3000.0, 10000.0),
    ("Brillanz", 10000.0, 20000.0),
)
BEZUG_HZ = (500.0, 2000.0)
MINDEST_AENDERUNG_DB = 1.0  # Arbeitshypothese
_GRUNDLAGE_FELDER = ("glaettung", "freqStep", "ppo", "startFreq")
_FENSTER_FELDER = (
    "leftWindowType",
    "rightWindowType",
    "leftWindowWidthms",
    "rightWindowWidthms",
    "addFDW",
    "addMTW",
)


@dataclass
class Vergleich:
    vorher: str
    nachher: str
    vergleichbar: bool
    gruende: list[str] = field(default_factory=list)
    hinweise: list[str] = field(default_factory=list)
    bereiche: list[dict[str, Any]] = field(default_factory=list)
    nullvergleich: str | None = None  # "A -> B" der Kampagnen ohne Aenderung, sonst vorlaeufig


def _zahl(wert, positiv=False):
    try:
        return type(wert) in (int, float) and math.isfinite(wert) and (not positiv or wert > 0)
    except OverflowError:
        return False


def _text(wert):
    return isinstance(wert, str) and wert.isprintable() and wert.strip() == wert and bool(wert)


def _messungen(dg):
    seen = set()
    for d in dg:
        uid = d.get("uuid")
        if not _text(uid) or uid in seen:
            return "Messungskennung fehlt oder ist doppelt"
        seen.add(uid)
        step, ppo = d.get("freqStep"), d.get("ppo")
        if (
            not _zahl(d.get("startFreq"), True)
            or (step is None) == (ppo is None)
            or not _zahl(step if ppo is None else ppo, True)
        ):
            return "Frequenzraster unvollständig"
        if not _text(d.get("glaettung")):
            return "Glättung unklar"
        if d["glaettung"] != "None" or ppo is not None:
            return "Kein linearer ungeglätteter Frequenzgang"
        if "position" in d and not _text(d["position"]):
            return "Messposition unklar"
    return None


def _bandfehler(aw):
    dg = aw["datengrundlage"]
    if aw.get("art") not in ("wiederholbarkeit", "positionen") or len(dg) < 2:
        return "Art oder Messanzahl unklar"
    failure = _messungen(dg)
    if failure:
        return failure
    ref = aw.get("bezug_hz", list(BEZUG_HZ))
    if not isinstance(ref, list) or not all(_zahl(x, True) for x in ref) or tuple(ref) != BEZUG_HZ:
        return "Frequenzbereiche oder Bezugsband ungültig"
    bands = aw.get("bereiche")
    if not isinstance(bands, list) or len(bands) != len(BEREICHE):
        return "Frequenzbereiche unvollständig"
    for b, (name, lo, hi) in zip(bands, BEREICHE):
        if (
            not isinstance(b, dict)
            or b.get("bereich") != name
            or b.get("von_hz") != lo
            or b.get("bis_hz") != hi
        ):
            return "Frequenzbereiche ungültig oder vertauscht"
        row = b.get("relativpegel_db")
        if not isinstance(row, list) or len(row) != len(dg) or not all(v is None or _zahl(v) for v in row):
            return "Relativpegel fehlen oder sind ungültig"
        spread = b.get("streuung_db")
        if None in row:
            if spread is not None:
                return "Streuung trotz fehlender Messwerte"
        elif (
            not _zahl(spread)
            or spread < 0
            or not math.isclose(spread, max(row) - min(row), rel_tol=1e-12, abs_tol=1e-12)
            or not math.isfinite(sum(row))
        ):
            return "Streuung passt nicht zu den Relativpegeln"
    return None


def _berichtfehler(bericht):
    if not isinstance(bericht, dict) or not isinstance(bericht.get("auswertung"), dict):
        return "Kampagnenbericht unvollständig"
    if type(bericht.get("synthetisch", False)) is not bool or bericht.get("dry_run", False) is not False:
        return "Unklarer Modus oder Trockenplan"
    if bericht.get("auswertung_fehler") or bericht.get("bestaetigt", True) is not True:
        return "Kampagne nicht bestätigt oder Auswertung fehlgeschlagen"
    if "kalibrierdatei" not in bericht or (
        bericht["kalibrierdatei"] is not None and not _text(bericht["kalibrierdatei"])
    ):
        return "Angabe zur Kalibrierdatei fehlt"
    if bericht.get("geraete") is not None and (
        not isinstance(bericht["geraete"], dict) or not bericht["geraete"]
    ):
        return "Geräteangaben unklar"
    return None


def _strukturfehler(aw: dict[str, Any]) -> str | None:
    """Befund Astra 19.12.: Eine nicht auswertbare Datengrundlage (keine Liste, leer, Eintraege ohne
    dict, ir_fenster kein dict) liess _grundlage mit AttributeError/TypeError abbrechen, bevor
    _positionen sperren konnte. Deshalb vor allen Auswertungen pruefen; None = Struktur in Ordnung."""
    dg = aw.get("datengrundlage")
    if not isinstance(dg, list) or not dg:
        return "keine Datengrundlage"
    if not all(isinstance(d, dict) for d in dg):
        return "Eintraege der Datengrundlage sind keine Messungsangaben"
    # Befund Astra 19.12. (2): "or {}" machte aus False/[]/None/0/"" ein leeres Fenster; zwei
    # ungueltige Berichte galten dann als gleich gefenstert. Rohwert muss ein dict mit allen
    # Vergleichsfeldern sein (alle echten Berichte seit #206 fuehren sie).
    for d in dg:
        fenster = d.get("ir_fenster")
        if not isinstance(fenster, dict):
            return "IR-Fenster fehlt oder ist nicht lesbar"
        for feld in _FENSTER_FELDER:
            wert = fenster.get(feld)
            if feld.endswith("Type"):
                ok = isinstance(wert, str) and bool(wert.strip())
            elif feld.endswith("Widthms"):
                try:
                    ok = (
                        isinstance(wert, (int, float))
                        and not isinstance(wert, bool)
                        and math.isfinite(wert)
                        and wert > 0
                    )
                except OverflowError:
                    ok = False
            else:  # addFDW, addMTW
                ok = isinstance(wert, bool)
            if not ok:
                return f"IR-Fenster: {feld} fehlt oder ist ungueltig"
    return None


def _grundlage(bericht: dict[str, Any]) -> set[str]:
    aus = bericht.get("auswertung") or {}
    werte = set()
    for d in aus.get("datengrundlage", []):
        fenster = d["ir_fenster"]  # von _strukturfehler als vollstaendiges dict geprueft
        werte.add(
            json.dumps(
                {**{k: d.get(k) for k in _GRUNDLAGE_FELDER}, **{k: fenster.get(k) for k in _FENSTER_FELDER}},
                sort_keys=True,
            )
        )
    return werte


_POS_IM_TITEL = re.compile(r"\]\s*(Pos\d+)\b")


def _positionen(aw: dict[str, Any]) -> tuple[list[str] | None, str]:
    """Messplan-Positionen der guten Messungen (#251). Gleiche Anzahl reicht nicht: Faellt in einer
    Kampagne Pos2, in der anderen Pos3 aus, waeren sonst verschiedene Orte verglichen worden.
    Berichte vor 18.12.2026 fuehren kein Feld "position"; dann aus dem REW-Titel
    "[SPATIAL ...] PosN ..." (von messkampagne vergeben). Doppelte oder fehlende -> None.
    Befund Astra 19.12.: Leere oder gemischte Grundlage (einige Eintraege mit "position", andere
    ohne) wird gesperrt; der Titel gilt nur fuer vollstaendig alte Berichte ganz ohne Feld."""
    dg = aw.get("datengrundlage", [])
    if not isinstance(dg, list) or not dg or not all(isinstance(d, dict) for d in dg):
        return None, "Keine auswertbare Datengrundlage."
    mit_feld = sum("position" in d for d in dg)
    if mit_feld == len(dg):
        pos, hinweis = [d.get("position") for d in dg], ""
    elif mit_feld == 0:
        pos = []
        for d in dg:
            title = d.get("titel")
            found = _POS_IM_TITEL.findall(title) if _text(title) else []
            pos.append(found[0] if len(found) == 1 else None)
        hinweis = "Position bei aelteren Berichten aus dem REW-Titel gelesen."
    else:
        return None, "Datengrundlage gemischt: Position nur bei einem Teil der Messungen angegeben."
    gueltig = [p for p in pos if isinstance(p, str) and p]
    if len(gueltig) != len(pos) or len(set(gueltig)) != len(gueltig):
        return None, hinweis
    return gueltig, hinweis


def _bereichsraster(aw: dict[str, Any]) -> tuple[Any, ...]:
    """Bereiche mit Grenzen plus Bezugsband; Berichte vor 14.12.2026 fuehren kein Bezugsband
    (Stufe 3 hatte seit Beginn nur 500 Hz-2 kHz), dafuer gilt BEZUG_HZ."""
    return (
        tuple((x.get("bereich"), x.get("von_hz"), x.get("bis_hz")) for x in aw.get("bereiche", [])),
        tuple(aw.get("bezug_hz") or BEZUG_HZ),
    )


def _mittel(werte: list[Any]) -> float:
    zahlen = [float(w) for w in werte if w is not None and math.isfinite(float(w))]
    return sum(zahlen) / len(zahlen) if zahlen and len(zahlen) == len(werte) else float("nan")


def pruefe_vergleichbarkeit(a: dict[str, Any], b: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(Gruende gegen den Vergleich, Hinweise). Leere Gruende = vergleichbar."""
    gruende: list[str] = []
    hinweise: list[str] = []
    for label, doc in (("vorher", a), ("nachher", b)):
        if error := _berichtfehler(doc):
            gruende.append(f"Kampagne {label} · {error}")
    if gruende:
        return gruende, hinweise
    aa, ab = a.get("auswertung") or {}, b.get("auswertung") or {}
    for name, aw in (("vorher", aa), ("nachher", ab)):
        if aw.get("beurteilbar") is not True:
            gruende.append(
                f"Kampagne {name} hat keine beurteilbare Auswertung"
                + (f": {aw.get('grund')}" if aw.get("grund") else ".")
            )
    if gruende:
        return gruende, hinweise
    for name, aw in (("vorher", aa), ("nachher", ab)):
        if (fehler := _strukturfehler(aw) or _bandfehler(aw)) is not None:
            gruende.append(f"Kampagne {name}: Datengrundlage nicht auswertbar ({fehler}).")
    if gruende:
        return gruende, hinweise
    if a.get("synthetisch", False) != b.get("synthetisch", False):
        gruende.append("Übung und andere Kampagne gemischt.")
    elif a.get("synthetisch"):
        hinweise.append("SYNTHETISCH · Übungsdaten.")
    if aa.get("art") != ab.get("art"):
        gruende.append(f"Verschiedene Art: {aa.get('art')} gegen {ab.get('art')}.")
    if _bereichsraster(aa) != _bereichsraster(ab):
        gruende.append(
            "Frequenzbereiche oder Bezugsband unterscheiden sich - Auswertungen verschieden definiert."
        )
    if a.get("kalibrierdatei") != b.get("kalibrierdatei"):
        gruende.append("Verschiedene Kalibrierdatei - Mikrofon oder Kalibrierung gewechselt.")
    if not a["kalibrierdatei"] or not b["kalibrierdatei"]:
        hinweise.append("Ohne Kalibrierdatei nur Funktionstest. Kein akustischer Befund.")
    ga, gb = _grundlage(a), _grundlage(b)
    if len(ga) != 1 or len(gb) != 1:
        gruende.append("Innerhalb einer Kampagne unterscheiden sich Raster, Glättung oder IR-Fenster.")
    elif ga != gb:
        gruende.append("Raster, Glättung oder IR-Fenster unterscheiden sich zwischen den Kampagnen.")
    if aa.get("art") == "positionen":
        pa, ha = _positionen(aa)
        pb, hb = _positionen(ab)
        hinweise += sorted({h for h in (ha, hb) if h})
        if pa is None or pb is None:
            gruende.append("Messplan-Position nicht fuer jede gute Messung belegt - Zuordnung ungeprueft.")
        elif len(pa) != len(pb):
            gruende.append(f"Verschieden viele gute Positionen ({len(pa)} gegen {len(pb)}).")
        elif sorted(pa) != sorted(pb):
            gruende.append(f"Verschiedene Positionen: {', '.join(sorted(pa))} gegen {', '.join(sorted(pb))}.")
    gera, gerb = a.get("geraete"), b.get("geraete")
    if gera is None or gerb is None:
        hinweise.append("Geräte stehen nicht in beiden Berichten - Gleichheit nicht geprüft.")
    elif json.dumps(gera, sort_keys=True, allow_nan=False) != json.dumps(gerb, sort_keys=True, allow_nan=False):
        gruende.append("Verschiedene Geräte oder Einstellungen.")
    return gruende, hinweise


def _deltas(a: dict[str, Any], b: dict[str, Any]) -> dict[str, float]:
    bb = {x["bereich"]: x for x in b["auswertung"]["bereiche"]}
    return {
        x["bereich"]: _mittel(bb[x["bereich"]]["relativpegel_db"]) - _mittel(x["relativpegel_db"])
        for x in a["auswertung"]["bereiche"]
        if x["bereich"] in bb
    }


def vergleiche(
    a: dict[str, Any],
    b: dict[str, Any],
    name_a: str = "vorher",
    name_b: str = "nachher",
    null: tuple[dict[str, Any], dict[str, Any], str] | None = None,
) -> Vergleich:
    """Vergleicht Kampagne a (vorher) mit b (nachher); `null` = (A, B, Name) zweier Kampagnen ohne Aenderung."""
    gruende, hinweise = pruefe_vergleichbarkeit(a, b)
    erg = Vergleich(name_a, name_b, not gruende, gruende, hinweise)
    null_delta: dict[str, float] = {}
    if null is not None:
        ng, infos = pruefe_vergleichbarkeit(null[0], null[1])
        erg.hinweise.extend(x for x in infos if x not in erg.hinweise)
        if not _text(null[2]):
            ng.append("Bezeichnung fehlt")
        if not ng and not gruende:
            for n in null[:2]:
                for other in (a, b):
                    if n is null[0] and other is a:
                        continue
                    for note in pruefe_vergleichbarkeit(n, other)[0]:
                        if note not in ng:
                            ng.append(note)
        ng += [f"Nullvergleich passt nicht zum Vergleich: {g}" for g in pruefe_vergleichbarkeit(null[0], a)[0]]
        if ng:
            erg.gruende += [f"Nullvergleich unbrauchbar: {g}" for g in dict.fromkeys(ng)]
            erg.vergleichbar = False
        else:
            null_delta = _deltas(null[0], null[1])
            erg.nullvergleich = null[2]
    if not erg.vergleichbar:
        return erg
    bb = {x["bereich"]: x for x in b["auswertung"]["bereiche"]}
    for ba in a["auswertung"]["bereiche"]:
        bn = bb[ba["bereich"]]  # gleiche Bereiche geprueft
        delta = _mittel(bn["relativpegel_db"]) - _mittel(ba["relativpegel_db"])
        sa, sb = ba.get("streuung_db"), bn.get("streuung_db")
        nd = abs(null_delta.get(ba["bereich"], float("nan"))) if erg.nullvergleich else 0.0
        if not math.isfinite(delta) or sa is None or sb is None or not math.isfinite(nd):
            schwelle, urteil = float("nan"), "keine Daten"  # auch: Nullvergleich ohne Wert (fail-closed)
        else:
            schwelle = max(float(sa), float(sb), MINDEST_AENDERUNG_DB, nd)
            if abs(delta) <= schwelle:
                urteil = "keine belegte Änderung"
            else:
                urteil = "lauter" if delta > 0 else "leiser"
        erg.bereiche.append(
            {
                "bereich": ba["bereich"],
                "von_hz": ba["von_hz"],
                "bis_hz": ba["bis_hz"],
                "aenderung_db": delta,
                "schwelle_db": schwelle,
                "urteil": urteil,
            }
        )
    return erg


def seite(v: Vergleich) -> list[str]:
    zeilen = [
        "VERGLEICH vorher/nachher (Wirkungskontrolle)"
        + ("" if v.nullvergleich or not v.vergleichbar else " - VORLÄUFIG, ohne Nullvergleich"),
        f"   vorher:  {v.vorher}",
        f"   nachher: {v.nachher}",
    ]
    if v.nullvergleich:
        zeilen.append(f"   Nullvergleich (ohne Änderung): {v.nullvergleich}")
    if not v.vergleichbar:
        zeilen.append("   NICHT vergleichbar:")
        zeilen += [f"   - {g}" for g in v.gruende]
        return zeilen + [f"   Hinweis · {h}" for h in v.hinweise]
    zeilen.append(f"   {'Bereich':<10}{'Hz':>12}{'Änderung':>10}{'Schwelle':>10}   Urteil")
    for b in v.bereiche:
        hz = f"{b['von_hz']:g}-{b['bis_hz']:g}"
        d = "-" if not math.isfinite(b["aenderung_db"]) else f"{b['aenderung_db']:+.1f} dB"
        s = "-" if not math.isfinite(b["schwelle_db"]) else f"{b['schwelle_db']:.1f} dB"
        zeilen.append(f"   {b['bereich']:<10}{hz:>12}{d:>10}{s:>10}   {b['urteil']}")
    zeilen.append(
        f"   Bezug {BEZUG_HZ[0]:g}–{BEZUG_HZ[1]:g} Hz. Gesamtpegel und Änderungen dort sind nicht enthalten."
    )
    zeilen.append(
        f"   Belegt nur über der Streuung beider Kampagnen (mind. {MINDEST_AENDERUNG_DB:g} dB, Arbeitswert)."
        " Keine Wertung, keine Korrekturvorschläge."
    )
    if not v.nullvergleich:
        zeilen.append("   Ohne Nullvergleich bleibt offen, welcher Anteil auf den erneuten Aufbau entfällt.")
    zeilen += [f"   Hinweis: {h}" for h in v.hinweise]
    return zeilen


def als_json(v: Vergleich) -> dict[str, Any]:
    def rein(x: Any) -> Any:
        if isinstance(x, float) and not math.isfinite(x):
            return None
        if isinstance(x, list):
            return [rein(e) for e in x]
        if isinstance(x, dict):
            return {k: rein(e) for k, e in x.items()}
        return x

    return rein(
        {
            "vorher": v.vorher,
            "nachher": v.nachher,
            "vergleichbar": v.vergleichbar,
            "nullvergleich": v.nullvergleich,
            "gruende": v.gruende,
            "hinweise": v.hinweise,
            "bereiche": v.bereiche,
        }
    )


def _english(v):
    def reason(text):
        labels = (
            ("Nullvergleich", "Invalid no-change comparison"),
            ("Kampagne vorher", "Check the before report"),
            ("Kampagne nachher", "Check the after report"),
            ("Position bei", "Position read from the title of a legacy report"),
            ("gemischt", "Inconsistent position labels"),
            ("Geräte stehen", "Device match unverified because device data are missing"),
            ("Geräte", "Device settings differ"),
            ("Position", "Check measurement positions"),
            ("Funktionstest", "Function test only. No calibrated acoustic finding"),
            ("SYNTHETISCH", "SYNTHETIC · Practice data"),
            ("Übung", "Mixed practice and other campaign data"),
            ("Kalibrier", "Check microphone calibration"),
            ("Frequenz", "Check frequency bands and reference range"),
            ("Raster", "Check grid, smoothing and impulse windows"),
            ("Art", "Incompatible campaign types"),
        )
        return next((msg for key, msg in labels if key in text), "Check campaign evidence")

    lines = [
        "BEFORE AND AFTER"
        + (" · PRELIMINARY, baseline missing" if v.vergleichbar and not v.nullvergleich else ""),
        f"Before   {v.vorher}",
        f"After    {v.nachher}",
    ]
    if v.nullvergleich:
        lines.append("No-change comparison   " + v.nullvergleich)
    if not v.vergleichbar:
        lines.append("Not comparable")
        lines.extend(f"- {reason(t)} ({t})" for t in v.gruende)
    else:
        lines.append("Band (Hz)       Change (dB)   Threshold (dB)   Result")
        words = {
            "lauter": "louder",
            "leiser": "quieter",
            "keine Daten": "no data",
            "keine belegte Änderung": "no demonstrated change",
        }
        for b in v.bereiche:
            freq = f"{b['von_hz']:g}–{b['bis_hz']:g}"

            def number(x, fmt):
                return format(x, fmt) if math.isfinite(x) else "—"

            lines.append(
                f"{freq:<15}{number(b['aenderung_db'], '+.1f'):>10}{number(b['schwelle_db'], '.1f'):>17}     {words[b['urteil']]}"
            )
        lines.append(
            "Reference 500–2000 Hz. Overall level is separate. The 1 dB minimum is a working assumption."
        )
        if not v.nullvergleich:
            lines.append("Changes may reflect setup variability. No rating or filter recommendation.")
    lines.extend("Note · " + reason(t) for t in v.hinweise)
    return lines


def letzte_berichte(ordner):
    root = lokal(ordner.absolute())
    if not root.is_dir():
        raise ValueError("Ordner fehlt / Folder missing")
    return sorted(p for p in root.glob("kampagne_*.json") if lokal(p).is_file())[-2:]


def main(argv):
    p = argparse.ArgumentParser(prog="compare.py kampagne", allow_abbrev=False)
    p.add_argument("berichte", type=Path, nargs="*")
    p.add_argument("--ordner", "--folder", type=Path)
    p.add_argument("--null", "--baseline", type=Path, nargs=2)
    p.add_argument("--json", type=Path)
    p.add_argument("--en", action="store_true")
    a = p.parse_args(argv)
    if a.ordner is not None:
        if a.berichte or a.null or a.json:
            p.error("Ordner nur zur Vorschau / Folder for preview only")
    elif len(a.berichte) != 2:
        p.error("Zwei Berichte wählen / Select two reports")
    try:
        if a.ordner is not None:
            pair = letzte_berichte(a.ordner)
            if len(pair) != 2:
                raise ValueError("Weniger als zwei Berichte / Fewer than two reports")
            print(
                "Suggestion only. Select before and after."
                if a.en
                else "Vorschlag · Vorher und Nachher selbst zuordnen."
            )
            for f in pair:
                print(f.name)
            return 0
        files = [lokal(f.absolute()) for f in a.berichte + (a.null or [])]
        if len(set(files)) != len(files):
            raise ValueError("Bericht doppelt / Reused report")
        docs = []
        hashes = []
        for f in files:
            if f.suffix.lower() != ".json" or not f.is_file() or f.stat().st_size > 32 * 1024 * 1024:
                raise ValueError("Bericht prüfen / Check report")
            raw = f.read_bytes()
            doc = _objekt(raw)
            if not _text(doc.get("lauf")) or not isinstance(doc.get("auswertung"), dict):
                raise ValueError("Kein Kampagnenbericht / Invalid campaign report")
            docs.append(doc)
            hashes.append(sha256(raw).hexdigest())
        if len(set(hashes)) != len(hashes) or len({doc["lauf"] for doc in docs}) != len(docs):
            raise ValueError("Lauf mehrfach belegt / Reused run")
        null = (docs[2], docs[3], files[2].name + " -> " + files[3].name) if a.null else None
        v = vergleiche(docs[0], docs[1], files[0].name, files[1].name, null)
        result = als_json(v)
        result.update(
            synthetisch=any(d.get("synthetisch") is True for d in docs),
            vorlaeufig=v.vergleichbar and not v.nullvergleich,
            eingaben=[dict(lauf=d["lauf"], sha256=h) for d, h in zip(docs, hashes)],
        )
        lines = _english(v) if a.en else seite(v)
        for f, h in zip(files, hashes):
            if sha256(lokal(f).read_bytes()).hexdigest() != h:
                raise ValueError("Bericht verändert / Report changed")
        if a.json:
            out = lokal(a.json.absolute())
            if out.suffix.lower() != ".json" or out.exists() or not out.parent.is_dir():
                raise ValueError("Neue JSON-Datei wählen / Choose a new JSON file")
            schreiben(out, result)
        print("\n".join(lines))
        return 0 if v.vergleichbar else 2
    except (ValueError, OSError, RuntimeError, LookupError, TypeError, ArithmeticError) as exc:
        print(f"Offen / No result · {exc}", file=sys.stderr)
        return 2
