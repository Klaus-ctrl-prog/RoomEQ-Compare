# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Ein REW-Archiv-1 offline in eine neue lokale Eingabedatei überführen."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

import archiv
import messdaten as rc
from importnachweis import Kopien
from lokalpfad import lokal


def argumente(argv):
    p = argparse.ArgumentParser(prog="compare.py import-rew", description=__doc__, allow_abbrev=False)
    p.add_argument("archiv", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--archiv-sha256", required=True)
    p.add_argument("--room", nargs=3, type=float)
    p.add_argument("--mic-seriennummer")
    p.add_argument("--koordinaten", type=Path)
    p.add_argument("--modengeometrie", type=Path)
    p.add_argument("--aba-zustand", choices=["B"])
    p.add_argument("--t-e0", type=float)
    p.add_argument("--mikrofon", type=Path)
    p.add_argument("--mikrofon-sha256")
    p.add_argument("--soundkarte", type=Path)
    p.add_argument("--soundkarte-sha256")
    p.add_argument("--uebung", "--practice", action="store_true")
    return p.parse_args(argv)


def zusatz(path):
    if path is None:
        return None
    datei = lokal(path.absolute())
    if not datei.is_file() or datei.stat().st_size > 1048576:
        raise ValueError("Ungültige Zusatzdatei / Invalid side input")
    return archiv._objekt(datei.read_bytes())


def schreiben(pfad, daten):
    """Erst die vollständige Datei unter dem neuen Namen sichtbar machen."""
    raw = json.dumps(daten, allow_nan=False).encode("utf8")
    ziel = lokal(pfad)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=ziel.parent, delete=False) as f:
            tmp = Path(f.name)
            if f.write(raw) != len(raw):
                raise OSError("Unvollständige Ausgabe / Incomplete output")
            f.flush()
            os.fsync(f.fileno())
        if lokal(tmp).read_bytes() != raw:
            raise OSError("Ausgabe beim Lesen verändert / Output changed on readback")
        if os.name == "nt":
            os.rename(tmp, lokal(ziel))  # Windows refuses replacement.
            tmp = None
        else:
            os.link(tmp, lokal(ziel))  # POSIX rename would overwrite.
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    if lokal(ziel).read_bytes() != raw:
        raise OSError("Ausgabe beim Lesen verändert / Output changed on readback")


class Messungen(archiv.Archiv):
    def get_measurement_meta(self, uuid: str) -> dict[str, Any]:
        return self.paket(uuid)["meta"]

    def get_frequency_response(self, uuid: str) -> dict[str, Any]:
        fr = self.paket(uuid)["fr"]
        # Identische Startfrequenzprüfung wie im Live-Client.
        rc._require_unsmoothed(fr, "Frequenzgang")
        return rc.decode_frequency_response(fr)

    def get_impulse_response(self, uuid: str) -> dict[str, Any]:
        ir = rc.decode_impulse_response(self.paket(uuid)["ir"])
        ir["normalised"] = True
        return ir


def einlesen(a):
    try:
        import importdaten as regeln
        from importkurven import validate_geometry
    except ImportError as exc:
        if exc.name == "numpy" or "numpy" in str(exc).lower():
            raise ValueError("Für import-rew fehlt NumPy / import-rew requires NumPy") from exc
        raise

    root = lokal(a.archiv.absolute())
    ziel = lokal(a.output.absolute())
    if (
        not root.is_dir()
        or ziel.suffix.lower() != ".json"
        or ziel.exists()
        or not ziel.parent.is_dir()
        or ziel.is_relative_to(root)
    ):
        raise ValueError(
            "Archiv und neues JSON-Ziel außerhalb prüfen / Choose a new JSON file outside the archive"
        )
    for f in root.iterdir():
        lokal(f)
    quelle = Messungen(root, a.archiv_sha256)
    m = quelle.manifest
    if type(m.get("synthetisch", False)) is not bool or m.get("synthetisch", False) != a.uebung:
        raise ValueError("Übungskennzeichnung prüfen / Check practice flag")
    if a.room and not all(math.isfinite(v) and v > 0 for v in a.room):
        raise ValueError("Raummaße prüfen / Check room dimensions")
    if a.t_e0 is not None and not (math.isfinite(a.t_e0) and a.t_e0 >= 0):
        raise ValueError("Streuung prüfen / Check repeatability")
    kopien = Kopien.auswahl(a, m)
    orte = zusatz(a.koordinaten)
    geometrie = zusatz(a.modengeometrie)
    if geometrie is not None:
        validate_geometry(geometrie, a.room)
    with quelle.original(ziel) as original:
        daten = regeln.build_pipeline_input(
            m,
            quelle,
            tuple(a.room) if a.room else None,
            a.aba_zustand,
            original,
            a.mic_seriennummer,
            kopien=kopien,
        )
    if geometrie is not None:
        daten["axial_geometry"] = geometrie
    beleg = daten["provenance"]
    beleg["manifest_sha256"] = quelle.index["manifest"]
    if a.uebung:
        beleg["synthetisch"] = True
    if orte is not None:
        regeln.apply_coordinates(daten, orte)
    if a.t_e0 is not None:
        daten["lr_check_t_e0_db"] = a.t_e0
    hinweise = regeln.import_warnings(m, a.aba_zustand) + beleg["metadata_warnings"]
    schreiben(ziel, daten)
    return daten, list(dict.fromkeys(hinweise))


def main(argv):
    a = argumente(argv)
    try:
        ergebnis, hinweise = einlesen(a)
    except (
        ImportError,
        OSError,
        ValueError,
        ArithmeticError,
        TypeError,
        RuntimeError,
        LookupError,
        AttributeError,
    ) as exc:
        print(f"Import gestoppt / Import stopped · {exc}", file=sys.stderr)
        return 2
    if a.uebung:
        print("SYNTHETISCH / SYNTHETIC")
    print("Positionen / Positions", len(ergebnis["positions"]))
    for text in hinweise:
        print("Hinweis / Note", text)
    beleg = ergebnis["provenance"]
    print("Importstatus / Import status", beleg["import_status"])
    for zeile in beleg["measurements"]:
        if zeile["import_status"] != "GUELTIG":
            print("Eingeschränkt / Limited", zeile["measurement_name"])
    return 0
