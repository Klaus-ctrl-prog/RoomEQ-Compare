"""Ergänzende, dateigebundene Angaben zu den unveränderten Kurven."""

import hashlib
import math
import re
import struct
from dataclasses import dataclass
from decimal import Decimal

from .daten import Kurve, Rolle

VERSION = "1.1"


def _zahl(x):
    return type(x) in (int, float) and -1e12 <= x <= 1e12 and math.isfinite(x)


@dataclass(frozen=True, slots=True)
class Impuls:
    """Direktindex aus getrenntem Beleg. Niemals durch das größte Maximum ersetzen."""

    werte: tuple[float, ...]
    rate: int
    direkt: int | None
    start_ms: Decimal

    def __post_init__(self):
        if (
            type(self.werte) is not tuple
            or not self.werte
            or not all(_zahl(x) for x in self.werte)
            or type(self.rate) is not int
            or not 1 <= self.rate <= 1_000_000
            or type(self.start_ms) is not Decimal
            or not self.start_ms.is_finite()
            or self.start_ms.copy_abs() > 1_000_000
        ):
            raise ValueError("Impuls oder Zeitangaben unvollständig.")
        if self.direkt is not None and (
            type(self.direkt) is not int
            or not 0 <= self.direkt < len(self.werte)
            or self.werte[self.direkt] == 0
        ):
            raise ValueError("Erste Ankunft nicht belegt.")

    def ab_direkt(self, anzahl):
        if (
            self.direkt is None
            or type(anzahl) is not int
            or anzahl < 1
            or self.direkt + anzahl > len(self.werte)
        ):
            raise ValueError("Fenster für die erste Ankunft nicht belegt.")
        return self.werte[self.direkt : self.direkt + anzahl]

    @property
    def ankunft_ms(self):
        if self.direkt is None:
            return None
        return self.start_ms + Decimal(1000 * self.direkt) / self.rate


@dataclass(frozen=True, slots=True)
class Bindung:
    sha256: str
    rolle: Rolle
    seite: str | None = None
    impuls: Impuls | None = None
    stoerabstand: tuple[float | None, ...] | None = None
    vorher: str | None = None
    aktuell: str | None = None

    def __post_init__(self):
        if type(self.rolle) is not Rolle or self.seite not in ("L", "R", None):
            raise ValueError("Rolle oder unabhängiger Seitennachweis unklar.")
        if self.impuls is not None and type(self.impuls) is not Impuls:
            raise ValueError("Impuls fehlt.")
        if self.stoerabstand is not None and (
            type(self.stoerabstand) is not tuple
            or any(v is not None and not _zahl(v) for v in self.stoerabstand)
        ):
            raise ValueError("Ungültige Störabstände.")
        for x in (self.sha256, self.vorher, self.aktuell):
            if x is not None and (type(x) is not str or not re.fullmatch("[a-f0-9]{64}", x)):
                raise ValueError("Ungültiger Prüfnachweis.")


@dataclass(frozen=True, slots=True)
class Messung:
    kurve: Kurve
    bindung: Bindung

    def __post_init__(self):
        if (
            type(self.kurve) is not Kurve
            or type(self.bindung) is not Bindung
            or self.kurve.rolle != self.bindung.rolle
            or self.kurve.quelle.sha256 != self.bindung.sha256
        ):
            raise ValueError("Beleg gehört nicht zu dieser Kurve.")
        if self.bindung.stoerabstand is not None and len(self.bindung.stoerabstand) != len(
            self.kurve.hz
        ):
            raise ValueError("Störabstände passen nicht zum Raster.")

    @property
    def rolle(self):
        return self.bindung.rolle

    @property
    def gebunden(self):
        b = self.bindung
        if not b.vorher or not b.aktuell:
            return None
        return b.vorher == b.aktuell

    @property
    def bedingungen(self):
        k = self.kurve
        b = k.beleg
        return (
            k.hz,
            b.fenster,
            k.glaettung,
            b.pegelbezug,
            b.messpegel,
            self.bindung.aktuell,
            b.kalibriert,
        )


@dataclass(frozen=True, slots=True)
class Aufnahme:
    plaetze: tuple[str, ...]
    zustand: str
    messungen: tuple[Messung, ...]

    def __post_init__(self):
        if (
            type(self.plaetze) is not tuple
            or not self.plaetze
            or not all(type(x) is str and x.strip() == x and x for x in self.plaetze)
            or len(set(self.plaetze)) != len(self.plaetze)
            or type(self.zustand) is not str
            or not self.zustand.strip()
        ):
            raise ValueError("Platzliste oder Zustand unklar.")
        if type(self.messungen) is not tuple or any(
            type(m) is not Messung
            or m.rolle.platz not in self.plaetze
            or m.rolle.zustand != self.zustand
            for m in self.messungen
        ):
            raise ValueError("Messung außerhalb der vorgesehenen Plätze oder des Zustands.")


@dataclass(frozen=True, slots=True)
class Zeitreihe:
    """Ein Kanal, unveränderte float32-LE-Werte nach einem geprüften Dateileser."""

    rolle: Rolle
    roh: bytes
    sha256: str
    rate: int
    start: int
    ende: int
    signal: str | None
    zeitbezug: str | None
    kette: str | None
    meldungen: tuple[str, ...] = ()

    def __post_init__(self):
        if (
            type(self.rolle) is not Rolle
            or type(self.roh) is not bytes
            or len(self.roh) % 4
            or not 0 < len(self.roh) <= 64 * 1024 * 1024
            or hashlib.sha256(self.roh).hexdigest() != self.sha256
            or any(type(n) is not int for n in (self.rate, self.start, self.ende))
            or not 1 <= self.rate <= 768000
            or not 0 <= self.start < self.ende <= len(self.roh) // 4
        ):
            raise ValueError("Zeitreihe, Abtastrate, Prüfsumme oder Nutzbereich prüfen.")
        if (
            type(self.meldungen) is not tuple
            or any(type(x) is not str or not x.strip() for x in self.meldungen)
            or any(
                x is not None and (type(x) is not str or not x.strip() or x.strip() != x)
                for x in (self.signal, self.zeitbezug, self.kette)
            )
            or self.kette is not None
            and not re.fullmatch("[a-f0-9]{64}", self.kette)
        ):
            raise ValueError("Angaben der Zeitreihe prüfen.")

    @property
    def nullfolge(self):
        # Nur das Suchmuster der künstlichen Probe.
        return max(2, math.ceil(self.rate / 2000))

    def werte(self, start, ende):
        if not 0 <= start < ende <= len(self.roh) // 4:
            raise ValueError("Ungültiger Signalabschnitt.")
        return (x for (x,) in struct.iter_unpack("<f", memoryview(self.roh)[4 * start : 4 * ende]))
