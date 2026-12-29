# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Nur ausdrücklich gewählte lokale Kopien. Archivangaben sind keine Lesepfade."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
from typing import Any

import messkette as mic
from lokalpfad import lokal


UNCALIBRATED = "Mikrofon nicht kalibriert"
LIMITS = (
    UNCALIBRATED + " – keine Filterfreigabe. Absoluter Klangverlauf, Zielkurve, "
    "Höhen und Tiefbasspegel sind nicht belastbar."
)


_CAL_SERIAL_RE = re.compile(r"(\d{3})-?(\d{4})(?!\d)")


def serial_from_name(mic_cal_path: Any) -> str | None:
    """Seriennummer aus dem Dateinamen der Kalibrierdatei (miniDSP: 7-stellig, z. B. 7000000_90deg.txt)."""
    if not isinstance(mic_cal_path, str):
        return None
    match = _CAL_SERIAL_RE.match(re.split(r"[\\/]", mic_cal_path)[-1])
    return match.group(1) + match.group(2) if match else None


_SERNO_RE = re.compile(r"SERNO:\s*(\d{3})-?(\d{4})(?!\d)", re.IGNORECASE)
CAL_HEADER_MAX_BYTES = 4096


def check_measurement(record: dict[str, Any], chain: Any, meta: Any, kopie) -> None:
    """Gegen die gespeicherte Eingangswahl und den aktuellen MeasurementSummary prüfen."""
    mic.validate(record)
    key, path = mic._input(chain)
    if record["input_id"] != key or record["path_id"] != mic._digest(path):
        raise ValueError("Messung gehört nicht zur bestätigten Mikrofon-Messkette")
    reported = meta.get("micCalPath") if isinstance(meta, dict) else None
    if not isinstance(reported, str):
        raise ValueError("micCalPath nicht belegt")
    if record["mode"] == "uncalibrated":
        if reported.strip() != mic.NO_CAL:
            raise ValueError("micCalPath widerspricht der Bestätigung ohne Kalibrierung")
    elif (
        not Path(path).is_absolute()
        or Path(path).name != record["file"]
        or Path(reported) != Path(path)
        or kopie != record["sha256"]
    ):
        raise ValueError("micCalPath oder Dateiinhalt weicht von der bestätigten Kalibrierung ab")


# Von REW `GET /measurements/{uuid}` uebernommene Felder (REW-Name -> Schluessel).
REW_META_FIELDS: dict[str, str] = {
    "rewVersion": "rew_version",
    "sampleRate": "sample_rate_hz",
    "micCalPath": "mic_cal_file",
    "soundcardCalPath": "soundcard_cal_file",
    "date": "date",
}


def _basename(path: str) -> str:
    """Dateiname unabhaengig vom Pfadtrenner (REW liefert Windows-Pfade)."""
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def measurement_provenance(
    meta: dict[str, Any] | None, ir_windows_raw: dict[str, Any] | None, kopien
) -> dict[str, Any]:
    """Herkunft einer REW-Messung aus Metadaten und IR-Fenstern.

    Nur explizite Kopien. Kein Zugriff auf die gemeldeten Dateipfade.
    """
    result: dict[str, Any] = {key: None for key in REW_META_FIELDS.values()}
    mic_cal_full: str | None = None
    soundcard_cal_full: str | None = None
    if isinstance(meta, dict):
        for rew_key, key in REW_META_FIELDS.items():
            value = meta.get(rew_key)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                result[key] = value
        if isinstance(meta.get("micCalPath"), str):
            mic_cal_full = meta["micCalPath"]
        if isinstance(meta.get("soundcardCalPath"), str):
            soundcard_cal_full = meta["soundcardCalPath"]
    # Datenschutz: nur Dateinamen, keine lokalen Pfade (Benutzername) in Ausgaben.
    for key in ("mic_cal_file", "soundcard_cal_file"):
        value = result[key]
        result[key] = _basename(value) if isinstance(value, str) and value else None
    result["mic_cal_sha256"] = kopien.mikro_hash(mic_cal_full)
    # Auch die Soundkarten-Kalibrierung: eine spaeter geaenderte Datei waere sonst
    # nicht nachweisbar ("Not applicable" o. ae. ist keine lesbare Datei -> None).
    result["soundcard_cal_sha256"] = kopien.karte_hash(soundcard_cal_full)
    result["ir_windows"] = dict(ir_windows_raw) if isinstance(ir_windows_raw, dict) else None
    return result


@dataclass(frozen=True)
class Kopie:
    name: str
    digest: str
    serial: str | None = None

    @classmethod
    def laden(cls, datei, erwartet, mikro):
        if datei is None and erwartet is None:
            return None
        if datei is None or not isinstance(erwartet, str) or not re.fullmatch("[a-f0-9]{64}", erwartet):
            raise ValueError("Kalibrierkopie und SHA-256 erforderlich / Calibration copy and SHA-256 required")
        pfad = lokal(Path(datei).absolute())
        if not pfad.is_file() or pfad.stat().st_size > 4_194_304:
            raise ValueError("Kalibrierkopie prüfen / Check calibration copy")
        raw = pfad.read_bytes()
        if not raw or sha256(raw).hexdigest() != erwartet:
            raise ValueError("Kalibrierkopie weicht ab / Calibration digest mismatch")
        nummer = None
        if mikro:
            kopf = raw[:CAL_HEADER_MAX_BYTES].decode("latin-1")
            treffer = _SERNO_RE.findall(kopf)
            if len(treffer) != 1 or len(re.findall(r"SERNO:", kopf, re.I)) != 1:
                raise ValueError("SERNO fehlt oder ist mehrdeutig / Missing or ambiguous SERNO")
            nummer = "".join(treffer[0])
            if serial_from_name(pfad.name) not in (None, nummer):
                raise ValueError("SERNO widerspricht dem Dateinamen / SERNO conflicts with filename")
        return cls(pfad.name, erwartet, nummer)

    @staticmethod
    def abgleich(pfad, kopie):
        if pfad is None or (isinstance(pfad, str) and pfad.strip() in ("", mic.NO_CAL, "Not applicable")):
            if kopie:
                raise ValueError("Unerwartete Kalibrierkopie / Unexpected calibration copy")
            return None
        if not isinstance(pfad, str) or kopie is None or kopie.name != _basename(pfad):
            raise ValueError("Passende Kalibrierkopie fehlt / Matching calibration copy missing")
        return kopie.digest


@dataclass(frozen=True)
class Kopien:
    mikro: Kopie | None
    karte: Kopie | None

    @classmethod
    def auswahl(cls, args, manifest):
        record = manifest.get("mic_calibration")
        belegt = None
        if record is not None:
            mic.validate(record)
            belegt = record.get("sha256")
            if args.mikrofon_sha256 is not None and args.mikrofon_sha256 != belegt:
                raise ValueError("Widersprüchliche Prüfsummen / Conflicting digests")
        mikro = Kopie.laden(args.mikrofon, belegt or args.mikrofon_sha256, True)
        if mikro and record and record.get("serial") is not None and str(record["serial"]) != mikro.serial:
            raise ValueError("SERNO widerspricht dem Manifest / SERNO conflicts with manifest")
        return cls(mikro, Kopie.laden(args.soundkarte, args.soundkarte_sha256, False))

    @property
    def seriennummer(self):
        return self.mikro.serial if self.mikro else None

    def mikro_hash(self, pfad):
        return Kopie.abgleich(pfad, self.mikro)

    def karte_hash(self, pfad):
        return Kopie.abgleich(pfad, self.karte)
