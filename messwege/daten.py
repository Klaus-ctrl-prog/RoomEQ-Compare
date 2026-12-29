"""Gemeinsame, unveränderliche Sicht. Keine Dateien, Geräte oder Netzverbindungen."""
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from itertools import pairwise

VERSION = "1.0"
ZAHL = re.compile(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[Ee][+-]?\d+)?", re.ASCII)
MAX_ZEILEN = 300_000


@dataclass(frozen=True, slots=True)
class Rolle:
    platz: str
    kanal: str
    zustand: str
    versuch: str

    def __post_init__(self):
        for wert in (self.platz, self.kanal, self.zustand, self.versuch):
            if type(wert) is not str or not wert.strip() or wert.strip() != wert:
                raise ValueError("Zuordnung fehlt oder ist unklar.")
        if self.kanal not in ("L", "R"):
            raise ValueError("Einzelkanal L oder R erforderlich.")


@dataclass(frozen=True, slots=True)
class Zuordnung:
    """Nur vom Aufrufer geprüfte Angaben aus dem Archiv zur exakten Datei."""
    sha256: str
    rolle: Rolle | None = None
    kalibriert: bool | None = None
    grund: str = "Kein Kalibrierbeleg zur Datei."
    pegelbezug: str | None = None
    zeitbezug: str | None = None
    messpegel: str | None = None
    glaettung: str | None = None
    fenster: str | None = None

    def __post_init__(self):
        if self.rolle is not None and type(self.rolle) is not Rolle:
            raise ValueError("Ungültige Zuordnung.")
        if self.kalibriert is not None and type(self.kalibriert) is not bool:
            raise ValueError("Kalibrierstatus ist unklar.")
        if self.kalibriert is not None and self.grund == "Kein Kalibrierbeleg zur Datei.":
            raise ValueError("Beleg zur Kalibrierung fehlt.")
        for wert in (self.sha256, self.grund, self.pegelbezug, self.zeitbezug,
                     self.messpegel, self.glaettung, self.fenster):
            if wert is not None and (type(wert) is not str or not wert.strip()):
                raise ValueError("Ungültige Archivangabe.")
        if not self.grund or not re.fullmatch("[a-f0-9]{64}", self.sha256 or ""):
            raise ValueError("Grund oder Prüfsumme fehlt.")


@dataclass(frozen=True, slots=True)
class Quelle:
    format: str
    version: str
    sha256: str
    kuenstlich: bool | None = None


@dataclass(frozen=True, slots=True)
class Kurve:
    hz: tuple[Decimal, ...]
    db: tuple[Decimal, ...]
    quelle: Quelle
    beleg: Zuordnung
    glaettung: str | None

    @property
    def einheit(self):
        return "Hz", "dB"

    @property
    def phase_grad(self):
        return None

    @property
    def rolle(self):
        return self.beleg.rolle

    @property
    def kalibrierung(self):
        if self.beleg.kalibriert is None:
            return "Kalibrierung unbekannt"
        return "Kalibrierung angewandt" if self.beleg.kalibriert else "Kalibrierung nicht angewandt"

    def __post_init__(self):
        if type(self.quelle) is not Quelle or type(self.beleg) is not Zuordnung:
            raise ValueError("Herkunft fehlt.")
        if self.quelle.sha256 != self.beleg.sha256:
            raise ValueError("Prüfsumme stimmt nicht mit der Zuordnung überein.")
        if type(self.hz) is not tuple or type(self.db) is not tuple or not (
            5 <= len(self.hz) == len(self.db) <= MAX_ZEILEN
        ):
            raise ValueError("5 bis 300000 vollständige Zeilen erforderlich.")
        if any(type(x) is not Decimal or not x.is_finite() or not Decimal(".001") <= x <= 1_000_000
               for x in self.hz) or any(a >= b for a, b in pairwise(self.hz)):
            raise ValueError("Frequenzen müssen im gültigen Bereich streng steigen.")
        if any(type(y) is not Decimal or not y.is_finite() or y.copy_abs() > 1000 for y in self.db):
            raise ValueError("Pegel außerhalb des gültigen Bereichs.")


def eingang(roh, beleg):
    if type(roh) is not bytes or not 0 < len(roh) <= 16 * 1024 * 1024:
        raise ValueError("Leere, veränderliche oder zu große Eingabe (16 MiB).")
    ist = sha256(roh).hexdigest()
    if beleg is None:
        beleg = Zuordnung(ist)
    if type(beleg) is not Zuordnung or ist != beleg.sha256:
        raise ValueError("Prüfsumme abweichend. Zuordnung zur Datei erneut prüfen.")
    text = roh.decode("utf-8-sig").replace("\r\n", "\n")
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", text):
        raise ValueError("Unerlaubtes Steuerzeichen.")
    if text.count("\n") > MAX_ZEILEN + 2048:
        raise ValueError("Zu viele Zeilen.")
    return text, beleg


def werte(zeile, nr):
    if "," in zeile:
        raise ValueError(f"Zeile {nr} enthält ein Komma. Dezimalpunkt und Leerzeichen oder Tabulator verwenden.")
    if len(zeile) > 4096:
        raise ValueError(f"Zeile {nr} zu lang.")
    teile = re.split("[ \t]+", zeile)
    if len(teile) not in (2, 3):
        raise ValueError(f"Zeile {nr} benötigt Hz und dB, optional Grad.")
    zahlen = []
    for token in teile:
        if len(token) > 48 or not ZAHL.fullmatch(token):
            raise ValueError(f"Ungültige Zahl in Zeile {nr}.")
        try:
            x = Decimal(token)
            if not -308 <= x.adjusted() <= 308:
                raise ValueError(f"Zahl außerhalb des Bereichs in Zeile {nr}.")
        except InvalidOperation as exc:
            raise ValueError(f"Ungültige Zahl in Zeile {nr}.") from exc
        zahlen.append(x)
    return zahlen
