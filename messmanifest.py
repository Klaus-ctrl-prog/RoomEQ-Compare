# Spatial-Analyzer 6e30c70f · Copyright (c) 2026 Klaus · MIT (LICENSE-Spatial)
"""Leseprüfungen für Messmanifest und zugehörigen Nachweis."""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Any

from messdaten import ir_fingerprint


INTEGRITY_SUFFIX = ".integritaet"


def integrity_sidecar_path(manifest_path: str | Path) -> Path:
    p = Path(manifest_path)
    return p.with_name(p.name + INTEGRITY_SUFFIX)


UNPROVEN = "Früherer Stand ohne Integritätsnachweis. Herkunft bleibt ungeprüft."


def differences(record: Any, name: str, run: str | None, sha: str, count: int) -> list[str]:
    """One comparison for resume and import. Legacy files have an explicit null run ID."""
    fields = {"manifest_name": (name, "Dateiname"), "run_id": (run, "Sitzung (run_id)"),
              "sha256": (sha, "Prüfsumme (SHA-256)"), "n_entries": (count, "Eintragszahl (n_entries)")}
    return [label for key, (expected, label) in fields.items()
            if not isinstance(record, dict) or key not in record
            or type(record[key]) is not type(expected) or record[key] != expected]


def file_sha256(path: str | Path | None) -> str | None:
    """SHA-256 einer lokal lesbaren Datei, sonst None."""
    if not path:
        return None
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except (OSError, ValueError):
        return None


SUPPORTED_PROFILE = "wohnzimmer"
SUPPORTED_MANIFEST_VERSION = 2


class RewImportError(ValueError):
    """Manifest oder REW-Daten erlauben keinen eindeutigen Import."""


INTEGRITY_UNCHANGED = "UNVERAENDERT"
INTEGRITY_CHANGED = "VERAENDERT"
INTEGRITY_UNPROVEN = "NICHT_NACHWEISBAR"
INTEGRITY_LIMIT = (
    "belegt nur, dass das Manifest seit dem letzten Speichern durch die Session unveraendert ist; "
    "kein Schutz gegen absichtliche Aenderung, keine Aussage ueber den physischen Aufbau"
)


def manifest_integrity(manifest_path: str | Path | None, manifest: dict[str, Any]) -> dict[str, str]:
    """Vergleicht das Manifest mit seiner Begleitdatei (guided_session.write_integrity_sidecar).

    UNVERAENDERT: Begleitdatei gehoert zu dieser Session (run_id, Dateiname) und die
    Pruefsumme stimmt. VERAENDERT: Begleitdatei passt zur Session, Pruefsumme nicht.
    NICHT_NACHWEISBAR: Nachweis fehlt, ist unlesbar, fremd oder nur vorlaeufig."""
    def result(status: str, reason: str) -> dict[str, str]:
        return {"status": status, "grund": reason, "grenze": INTEGRITY_LIMIT}

    if manifest_path is None:
        return result(INTEGRITY_UNPROVEN, "kein Manifestpfad (Pruefung nicht moeglich)")
    if UNPROVEN in (manifest.get("resume_warnings") or []):
        return result(INTEGRITY_UNPROVEN, UNPROVEN)
    path = Path(manifest_path)
    try:
        side = json.loads(integrity_sidecar_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return result(INTEGRITY_UNPROVEN, "Begleitdatei fehlt oder ist unlesbar")
    if not isinstance(side, dict):
        return result(INTEGRITY_UNPROVEN, "Begleitdatei ungueltig")
    run_id = manifest.get("run_id")
    entries = manifest.get("entries")
    digest = file_sha256(path)
    if not isinstance(run_id, str) or not run_id or not isinstance(entries, list) or not digest:
        return result(INTEGRITY_UNPROVEN, "Session oder Manifest nicht pruefbar")
    count = len(entries)

    def matches(record: Any) -> bool:
        return not differences(record, path.name, run_id, digest, count)

    # Before the manifest swap the final record still covers the current file.
    # Afterwards only pending may match. Resume can finalize it, import never does.
    if matches(side):
        return result(INTEGRITY_UNCHANGED, "Pruefsumme und Session stimmen ueberein")
    if matches(side.get("pending")):
        return result(
            INTEGRITY_UNPROVEN,
            "Speichervorgang unterbrochen. Nur der vorlaeufige Nachweis passt. "
            "Sitzung pruefen, fortsetzen, speichern und erneut importieren.",
        )
    if side.get("run_id") != run_id or side.get("manifest_name") != path.name:
        return result(INTEGRITY_UNPROVEN, "Begleitdatei gehoert nicht zu dieser Session (run_id/Dateiname)")
    return result(INTEGRITY_CHANGED, "Manifest nach dem letzten Speichern durch die Session veraendert")


def _is_session_timestamp(value: Any) -> bool:
    """Zeitpunkt wie guided_session._now_iso (ISO 8601 mit Zeitzone +00:00)."""
    if not isinstance(value, str) or not value.endswith("+00:00"):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _require_plain_windows(windows: dict[str, Any], name: str) -> None:
    """REW berechnet den Frequenzgang aus der gefensterten IR. Mit FDW/MTW
    waere er bereits frequenzabhaengig gefenstert (doppelt zu `fdw.py`).
    Allow-List: nur das belegte `false` ist zulaessig, alles andere sperrt."""
    for key, label in (("add_fdw", "FDW"), ("add_mtw", "MTW")):
        if windows.get(key) is not False:
            raise RewImportError(
                f"{name}: REW-Fensterung {label} ist nicht als inaktiv belegt "
                f"({key}={windows.get(key)!r}) - in REW deaktivieren"
            )


_WINDOW_SIGNATURE_KEYS = ("leftWindowType", "leftWindowWidthms", "rightWindowType", "rightWindowWidthms")


def _window_signature(windows: dict[str, Any]) -> tuple[Any, ...] | None:
    raw = windows.get("raw")
    if not isinstance(raw, dict) or not all(k in raw for k in _WINDOW_SIGNATURE_KEYS):
        return None
    return tuple(raw[k] for k in _WINDOW_SIGNATURE_KEYS)


def _check_identity(meta: dict[str, Any], ir: dict[str, Any], entry: dict[str, Any], name: str,
                    warnings: list[str]) -> str:
    """Sicherheitsregel 13.12.2026: REW-UUIDs sind nur sitzungsgebundene Zugriffsschluessel.
    Jeder Import (neue Sitzung) prueft deshalb, ob hinter der UUID noch dieselben Messdaten
    liegen wie bei der Aufnahme (`rew_provenance.identitaet` im Manifest).

    BESTAETIGT: IR-Fingerabdruck (und Datum, falls erfasst) gleich. Abweichung sperrt.
    NICHT_REVALIDIERBAR: Manifest ohne Identitaetsblock (vor 13.12.2026) - Hinweis.
    """
    prov = entry.get("rew_provenance")
    ident = prov.get("identitaet") if isinstance(prov, dict) else None
    if not isinstance(ident, dict) or not isinstance(ident.get("ir_sha256"), str):
        warnings.append(
            f"{name}: Identitaet nicht revalidierbar (Manifest ohne Daten-Fingerabdruck) - "
            "die UUID ist nur ein Sitzungsschluessel, Zuordnung nur ueber den REW-Namen"
        )
        return "NICHT_REVALIDIERBAR"
    if ir_fingerprint(ir) != ident["ir_sha256"]:
        raise RewImportError(
            f"{name}: hinter der UUID liegen andere IR-Daten als bei der Aufnahme "
            "(neue REW-Sitzung, neu geladene oder geaenderte Messung) - Zuordnung erneut belegen"
        )
    if ident.get("date") is not None and meta.get("date") != ident["date"]:
        raise RewImportError(f"{name}: Messdatum weicht von der Aufnahme ab - Zuordnung erneut belegen")
    return "BESTAETIGT"

def pruefe_profil(manifest: dict[str, Any]) -> None:
    version = manifest.get("manifest_version")
    if type(version) is not int or version != SUPPORTED_MANIFEST_VERSION:
        raise RewImportError("Manifestversion 2 erforderlich / Manifest version 2 required")
    if manifest.get("profile") != SUPPORTED_PROFILE:
        raise RewImportError("Nur Profil wohnzimmer unterstützt / Only the wohnzimmer profile is supported")
