"""Offline comparison of two bound repetitions. Advisory only."""

from dataclasses import dataclass
from math import isfinite, sqrt
from statistics import median

from .aufnahme import Impuls, Zeitreihe

VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class Hinweis:
    status: str
    grund: str
    stellen: tuple[tuple[float, float], ...] = ()
    freigabe: bool = False


def impulsfenster(impuls, vor, nach):
    """Samples before and from a verified arrival. No peak search or padding."""
    if type(impuls) is not Impuls or impuls.direkt is None:
        return None
    if type(vor) is not int or type(nach) is not int or vor < 0 or nach < 1:
        return None
    a, b = impuls.direkt - vor, impuls.direkt + nach
    return impuls.werte[a:b] if 0 <= a < b <= len(impuls.werte) else None


def passt(a, b):
    if type(a) is not Zeitreihe or type(b) is not Zeitreihe:
        return False
    return (
        a.sha256 != b.sha256
        and a.rolle.versuch != b.rolle.versuch
        and a.rolle.platz == b.rolle.platz
        and a.rolle.kanal == b.rolle.kanal
        and a.rolle.zustand == b.rolle.zustand
        and a.rate == b.rate
        and a.ende - a.start == b.ende - b.start
        and a.rate <= a.ende - a.start
        and 8000 <= a.rate <= 192000
        and a.rate % 100 == 0
        and a.signal
        and a.signal == b.signal
        and a.zeitbezug
        and a.zeitbezug == b.zeitbezug
        and a.kette
        and a.kette == b.kette
        and not a.meldungen
        and not b.meldungen
    )


def vergleichen(a, b):
    """Caller verifies both time marks and the level as part of the chain."""
    if not passt(a, b):
        return Hinweis("offen", "Zuordnung, Pegel, Zeitbezug und technische Hinweise prüfen.")
    schritt = a.rate // 100
    block = []
    n = 0
    links = rechts = letzter = diff = teil = 0.0
    na = nb = 0
    laenge = a.nullfolge
    werte = zip(a.werte(a.start, a.ende), b.werte(b.start, b.ende), strict=True)
    for x, y in werte:
        na = na + 1 if x == 0 else 0
        nb = nb + 1 if y == 0 else 0
        if (
            not isfinite(x)
            or not isfinite(y)
            or abs(x) >= 1
            or abs(y) >= 1
            or max(na, nb) >= laenge
        ):
            return Hinweis("offen", "Nullfolge, Vollaussteuerung oder ungültige Werte prüfen.")
        links += x * x
        rechts += y * y
        teil += (x - y) ** 2
        n += 1
        if n % schritt == 0:
            if n >= 2 * schritt:
                block.append(sqrt((letzter + teil) / (2 * schritt)))
            diff += teil
            letzter, teil = teil, 0.0
    if max(links, rechts) <= 1e-12 * n or diff + teil > 0.01 * max(links, rechts):
        return Hinweis("offen", "Pegel, Zeitversatz oder vollständiges Signal prüfen.")
    grenze = max(1e-6, median(block)) * 2.5
    hoch = [x > grenze for x in block]
    if sum(hoch) > 0.1 * len(hoch):
        return Hinweis("offen", "Abweichung über längere Abschnitte.")
    ab = None
    stellen = []
    for i, an in enumerate([*hoch, False]):
        if an and ab is None:
            ab = i
        if not an and ab is not None:
            if i - ab >= 2:
                stellen.append((ab / 100, (i + 1) / 100))
            ab = None
    if stellen:
        return Hinweis(
            "auffällig", "Beide Aufnahmen an den markierten Stellen prüfen.", tuple(stellen)
        )
    return Hinweis(
        "unauffällig", "Keine markante Differenz. Gleiche Störungen können verborgen bleiben."
    )
