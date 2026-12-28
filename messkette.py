# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Eingang, Kalibrierung und Rollen der archivierten Messkette."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any


NO_CAL = "No cal file"


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _input(chain: Any) -> tuple[str, str]:
    if not isinstance(chain, dict):
        raise ValueError("REW-Eingang nicht abrufbar")
    driver = chain.get("driver")
    if isinstance(driver, dict):
        driver = driver.get("driver")
    fields = {
        "JAVA": ("java_input_device", "java_input_channel"),
        "ASIO": ("asio_device", "asio_input"),
    }.get(str(driver).strip().upper())
    cal = chain.get("input_cal")
    if not fields or not isinstance(cal, dict):
        raise ValueError("Treiber oder Eingangskalibrierung unbekannt")
    keys = ("driver", "sample_rate", *fields)
    if any(
        chain.get(k) in (None, "", {}) or k in (chain.get("nicht_abrufbar") or []) for k in keys
    ):
        raise ValueError("REW-Eingang unvollständig")
    separate = cal.get("separateCalFileForEachInput")
    selection = cal.get("currentInputSelection")
    if (
        not isinstance(selection, str)
        or not selection.strip()
        or "input_cal" in (chain.get("nicht_abrufbar") or [])
    ):
        raise ValueError("Aktiver REW-Eingang nicht belegt")
    if separate is False:
        data = cal.get("calDataAllInputs")
    elif separate is True:
        # b156 meldet L/R. Die Zuordnung numerischer Eingänge zu L/R
        # ist nicht belegt, daher keine Zuordnung über den Gerätenamen.
        raise ValueError(
            "Kalibrierdatei des gewählten Eingangs nicht feststellbar. REW > Einstellungen > "
            "Kal.-Dateien: separate Dateien je Eingang prüfen. Nur bei gleicher Kalibrierung "
            "für alle Kanäle gemeinsame Datei wählen und erneut prüfen."
        )
    else:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("calFilePath"), str):
        raise ValueError("Kalibrierdatei des gewählten Eingangs nicht feststellbar")
    return _digest([selection, *(chain[k] for k in keys)]), data["calFilePath"].strip()


def file_orientation(path: str) -> int | None:
    match = re.search(
        r"(?:^|[_ -])(90|0)(?:deg|°)(?:[_. -]|$)", path.replace("\\", "/").split("/")[-1], re.I
    )
    return int(match[1]) if match else None


def validate(record: Any) -> None:
    if not isinstance(record, dict) or record.get("confirmed") is not True:
        raise ValueError("Mikrofonkalibrierung nicht bestätigt")
    angle = record.get("orientation_deg")
    if type(angle) is not int or angle not in (0, 90):
        raise ValueError("Mikrofonausrichtung muss 0° oder 90° sein")
    for key in ("input_id", "path_id"):
        if not isinstance(record.get(key), str) or not re.fullmatch("[0-9a-f]{64}", record[key]):
            raise ValueError("Mikrofonbestätigung unvollständig")
    name = record.get("file")
    if record.get("serial") is not None and not re.fullmatch(r"\d{7}", str(record["serial"])):
        raise ValueError("Ungültige Mikrofon-Seriennummer")
    if record.get("mode") == "uncalibrated":
        if (
            name is not None
            or record.get("serial") is not None
            or record.get("sha256") is not None
            or record["path_id"] != _digest("")
        ):
            raise ValueError("Widersprüchliche Angabe zur fehlenden Kalibrierung")
    elif (
        record.get("mode") != "file"
        or not isinstance(name, str)
        or not name
        or not isinstance(record.get("sha256"), str)
        or not re.fullmatch("[0-9a-f]{64}", record["sha256"])
    ):
        raise ValueError("Ungültige Kalibrierdatei")
    elif name == NO_CAL or "/" in name or "\\" in name:
        raise ValueError("Ungültiger Kalibrierdateiname")
    elif file_orientation(name) not in (None, angle):
        raise ValueError("Kalibrierdatei passt nicht zur Mikrofonausrichtung")


_CHAIN_COMPARE_KEYS = (
    "driver", "sample_rate", "java_input_device", "java_output_device", "java_input_channel",
    "java_output_channel", "java_ref", "asio_device", "asio_input", "asio_output", "asio_ref_input",
    "input_cal", "output_cal", "sweep", "level", "timing_reference", "timing_offset",
    # Schutz-Einstellungen bewusst nicht: sie aendern die Messdaten nicht (stehen aber je Messung im Manifest).
    "sweep_repetitions", "timing_tzero_without_reference",
    "timing_loopback_cal_merge", "timing_acoustic_trim", "timing_wired_trim",
)


CHAIN_REQUIRED_KEYS: tuple[str, ...] = ("driver", "sample_rate", "input_cal", "sweep", "level", "timing_reference")
_CHAIN_DRIVER_KEYS: dict[str, tuple[str, ...]] = {
    "JAVA": ("java_input_device", "java_output_device", "java_input_channel", "java_output_channel", "java_ref"),
    "ASIO": ("asio_device", "asio_input", "asio_output"),
}
_CHAIN_DRIVER_OPTIONAL: dict[str, tuple[str, ...]] = {"ASIO": ("asio_ref_input",)}


def _chain_driver(chain: dict[str, Any]) -> str | None:
    value = chain.get("driver")
    if isinstance(value, dict):
        value = value.get("driver")
    return value.strip().upper() if isinstance(value, str) and value.strip() else None


_JAVA_ROLE_KEYS = ("driver", "java_output_channel", "java_ref", "timing_reference")
_JAVA_OUTPUT = {"L": "L", "R": "R", "LR": "L+R"}


def java_channel_error(chain: dict[str, Any] | None, channel: str | None) -> str | None:
    """Prüft die Einstellung. Ob der Lautsprecher wirklich spielt, bleibt offen."""
    expected = _JAVA_OUTPUT.get(channel) if isinstance(channel, str) else None
    if not expected:
        return "Kein eindeutiger Sollkanal im Messplan."
    if not isinstance(chain, dict):
        return "REW-Messkette nicht abrufbar."
    failed = chain.get("nicht_abrufbar", [])
    if not isinstance(failed, list) or any(k in failed for k in _JAVA_ROLE_KEYS):
        return "Treiber, Ausgang oder Timing-Referenz nicht abrufbar."
    if chain.get("driver") != {"driver": "Java"}:
        return "Java-Treiber nicht belegt."
    if chain.get("java_output_channel") != {"channel": expected}:
        return f"REW > Messen: Ausgang {expected} wählen."
    if chain.get("timing_reference") != "Acoustic" or chain.get("java_ref") != {"channel": "L"}:
        return "REW > Messen: akustische Timing-Referenz links wählen."
    return None


def java_role_error(before: dict[str, Any] | None, after: dict[str, Any] | None,
                    channel: str | None) -> str | None:
    """Beide Zeitpunkte unabhängig gegen den geplanten Kanal prüfen."""
    for when, chain in (("vor", before), ("nach", after)):
        error = java_channel_error(chain, channel)
        if error:
            return f"Kanalnachweis {when} dem Sweep fehlt. {error}"
    return None


def chain_field_status(chain: dict[str, Any] | None) -> dict[str, list[str]]:
    """Ordnet die verglichenen Messketten-Felder ein (#147):
    `fehlend` = erwartet, aber nicht belegt (sperrt), `nicht_anwendbar` = gehoert zum
    anderen Treiber, `ungeprueft` = optionale Angabe nicht abrufbar (wird genannt, sperrt
    nicht). Ohne Kette ist alles Erwartete fehlend."""
    if not isinstance(chain, dict):
        return {"fehlend": list(CHAIN_REQUIRED_KEYS), "nicht_anwendbar": [], "ungeprueft": []}
    unavailable = chain.get("nicht_abrufbar") or []
    if not isinstance(unavailable, list) or not all(isinstance(k, str) for k in unavailable):
        return {"fehlend": ["nicht_abrufbar"], "nicht_anwendbar": [], "ungeprueft": []}
    failed = set(unavailable)

    def present(key: str) -> bool:
        value = chain.get(key)
        return value not in (None, "", {}, []) and key not in failed

    driver = _chain_driver(chain) if present("driver") else None
    required = list(CHAIN_REQUIRED_KEYS) + list(_CHAIN_DRIVER_KEYS.get(driver or "", ()))
    if driver in _CHAIN_DRIVER_KEYS:
        own = set(_CHAIN_DRIVER_KEYS[driver]) | set(_CHAIN_DRIVER_OPTIONAL.get(driver, ()))
        other = {k for keys in (*_CHAIN_DRIVER_KEYS.values(), *_CHAIN_DRIVER_OPTIONAL.values()) for k in keys}
        not_applicable = sorted(other - own)
    else:
        not_applicable = []
    return {
        "fehlend": [k for k in required if not present(k)],
        "nicht_anwendbar": not_applicable,
        "ungeprueft": [
            k for k in _CHAIN_COMPARE_KEYS if k not in required and k not in not_applicable and not present(k)
        ],
    }


EXPECTED_WARNING_CHECKS: tuple[str, ...] = ("clipping", "aba_drift")


KEF_EXPECTED_KEYS: tuple[str, ...] = (
    "volume", "desk_mode", "wall_mode", "phase_correction", "high_pass", "sub_polarity", "bass_extension",
)


def _review_finding(severity: str | None, check: str | None) -> bool:
    return severity != "ok" and not (severity == "warning" and check in EXPECTED_WARNING_CHECKS)

# Zulässige Kombinationen je Block aus build_plan(wohnzimmer).
# Die Aufnahmefolge selbst wird hier nicht gesteuert.
WOHNZIMMER = {
    "plaetze": tuple(f"P{i:02d}" for i in range(1, 8)),
    "bloecke": {
        1: (("L", None), ("R", None)),
        2: (("L", "A1"), ("L", "B"), ("L", "A2")),
        3: (("L", "A1"), ("L", "B"), ("R", "B"), ("L", "A2")),
        4: (("L", None), ("R", None)),
    },
    "zusaetze": {(3, "P01"): (("R", "A1"), ("LR", "B"))},
}


def _role_error(entry: dict[str, Any], expected: str, block: int | None) -> str | None:
    position, state = entry.get("position_id", ""), entry.get("aba_state")
    if entry.get("channel") != expected or position not in WOHNZIMMER["plaetze"]:
        return "Kanalnachweis widerspricht der Schrittrolle."
    if block is not None:
        if type(block) is not int or (expected, state) not in (
            WOHNZIMMER["bloecke"].get(block, ()) + WOHNZIMMER["zusaetze"].get((block, position), ())
        ):
            return f"Kanalnachweis für diesen Schritt in Block {block} nicht möglich."
    if state is not None and state not in ("A1", "B", "A2"):
        raise ValueError(f"Unbekannter A-B-A-Zustand {state!r} (erwartet A1/B/A2)")
    name = f"ABA_{state}_{expected}_{position}" if state is not None else f"{position}_{expected}"
    if entry.get("measurement_name") != name:
        return f"Kanalnachweis widerspricht dem Messplan ({name})."
    return java_role_error(entry.get("rew_channel_before"), entry.get("rew_chain"), expected)
