"""Elektrischer Summengang von RBJ-Peaks. Keine Aussage über Signalspitzen."""

import heapq
import itertools
import math
from functools import lru_cache

FS = 48000
TOL = 0.0005


def _gang(stufen, hz):
    # Nach Division durch z^-1 und 2 hat der Realteil die Form cos(w)-cos(w0).
    # Differenz als Produkt, um Auslöschung nahe der Filtermitte zu vermeiden.
    w = math.tau * hz / FS
    werte = []
    for f, g, q in stufen:
        w0 = math.tau * f / FS
        a = 10 ** (g / 40)
        r = 2 * math.sin((w0 + w) / 2) * math.sin((w0 - w) / 2)
        t = math.sin(w0) * math.sin(w) / (2 * q)
        werte.append(10 * math.log10((r * r + (t * a) ** 2) / (r * r + (t / a) ** 2)))
    return tuple(werte)


@lru_cache(maxsize=512)
def _maximum(stufen):
    # Jeder einzelne Peaking-EQ ist links und rechts seiner Mitte monoton.
    # Zwischen zwei Mitten ist daher die Summe der Einzelmaxima eine obere
    # Schranke. Nur Intervalle teilen, die das bisherige Maximum übertreffen.
    # Entgegengesetzte dB-Werte bei gleicher Mitte und Güte sind reziprok.
    uebrig = []
    for f, g, q in stufen:
        if (f, -g, q) in uebrig:
            uebrig.remove((f, -g, q))
        elif g:
            uebrig.append((f, g, q))
    stufen = tuple(uebrig)
    if not any(g > 0 for f, g, q in stufen):
        return 0.0, 0.0, 0.0
    grenzen = sorted({0.0, FS / 2, *(f for f, g, q in stufen)})
    wert = {f: _gang(stufen, f) for f in grenzen}
    best, ort = max((math.fsum(x), f) for f, x in wert.items())
    offen = []

    def aufnehmen(a, b):
        oben = math.fsum(map(max, wert[a], wert[b]))
        heapq.heappush(offen, (-oben, a, b))

    for a, b in itertools.pairwise(grenzen):
        aufnehmen(a, b)
    for _ in range(20000):
        minus, a, b = heapq.heappop(offen)
        if -minus <= best + TOL:
            return best, ort, max(-minus, best)
        m = (a + b) / 2
        wert[m] = _gang(stufen, m)
        best, ort = max((best, ort), (math.fsum(wert[m]), m))
        aufnehmen(a, m)
        aufnehmen(m, b)
    # Auch bei fast vollständiger Aufhebung bleibt die Schranke gültig.
    return best, ort, max(-offen[0][0], best)


def berechnen(eq):
    """Gemeinsame Vorabsenkung vor jedem rechnerischen Pegelabgleich."""
    if set(eq) != {"L", "R"}:
        raise ValueError("Beide Seiten erforderlich")
    seiten = {}
    for c in "LR":
        stufen = tuple(tuple(w) for w in eq[c])
        if len(stufen) > 64 or not all(
            all(type(x) in (int, float) and math.isfinite(x) for x in (f, g, q))
            and 20 <= f <= 200
            and -30 <= g <= 30
            and 0.1 <= q <= 100
            for f, g, q in stufen
        ):
            raise ValueError("Außerhalb des Rechenbereichs für Bassfilter")
        maximum, hz, oben = _maximum(stufen)
        seiten[c] = {"maximum_db": maximum, "bei_hz": hz, "obergrenze_db": oben}
    grenze = max(s["obergrenze_db"] for s in seiten.values())
    return {
        "genau": all(
            s["obergrenze_db"] - s["maximum_db"] <= TOL for s in seiten.values()
        ),
        "rate": FS,
        "seiten": seiten,
        "reserve_db": grenze,
        "vorpegel_db": -math.ceil(100 * grenze) / 100,
        "hinweis": "Summengang vor Pegelabgleich. Signalspitzen, Kompression und Klirr offen.",
    }
