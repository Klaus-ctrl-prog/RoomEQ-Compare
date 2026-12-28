"""Gepaarten Kontrollvergleich auf gemeinsamem logarithmischem Raster rechnen."""
import argparse
import json
import math
from pathlib import Path


def _zahlen(seq, n):
    if not isinstance(seq, list) or len(seq) != n:
        raise ValueError("Unvollständige Messreihe")
    if not all(type(x) in (int, float) and math.isfinite(x) for x in seq):
        raise ValueError("Messwert fehlt oder ist nicht endlich")
    return seq


def vergleichen(hz, ziel, vorher, nachher):
    """Nur Kontrollplätze. Gleiche Einheit, Referenz und Glättung vorausgesetzt."""
    if not isinstance(hz, list) or len(hz) < 2:
        raise ValueError("Mindestens zwei Frequenzen erforderlich")
    n = len(hz)
    _zahlen(hz, n)
    _zahlen(ziel, n)
    if hz[0] <= 0 or hz[-1] <= hz[0]:
        raise ValueError("Ungültiges Band")
    step = (math.log2(hz[-1]) - math.log2(hz[0])) / (n - 1)
    if any(b <= a or not math.isclose(math.log2(b) - math.log2(a), step, rel_tol=1e-6)
           for a, b in zip(hz, hz[1:])):
        raise ValueError("Abweichendes Frequenzraster")
    if not isinstance(vorher, dict) or not isinstance(nachher, dict) or not vorher or vorher.keys() != nachher.keys():
        raise ValueError("Kontrollplätze vorher und nachher müssen übereinstimmen")

    def rms(values):
        values = _zahlen(values, n)
        errors = [v - t for v, t in zip(values, ziel)]
        scale = max(map(abs, errors))
        if scale == 0:
            return 0.0
        result = scale * math.sqrt(math.fsum((x / scale) ** 2 for x in errors) / n)
        if not math.isfinite(result):
            raise ValueError("Zielabweichung nicht endlich")
        return result

    rows = []
    for name, curve in vorher.items():
        if not isinstance(name, str) or not name.isprintable() or not name.strip() or name.strip() != name:
            raise ValueError("Ungültige Platzkennung")
        a, b = rms(curve), rms(nachher[name])
        d = b - a
        rows.append(dict(platz=name, vorher=a, nachher=b, delta=d,
                         urteil="gleich" if abs(d) < 0.1 else "schlechter" if d > 0 else "besser"))
    worst = max(x["delta"] for x in rows)
    return dict(band=[hz[0], hz[-1]], plaetze=rows, groesste_aenderung=worst,
                unguenstigste=[x["platz"] for x in rows if x["delta"] == worst])


def eindeutig(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Doppelter Schlüssel oder Platz")
    return obj


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("eingabe", type=Path)
    a = p.parse_args()
    try:
        v = vergleichen(**json.loads(a.eingabe.read_bytes(), object_pairs_hook=eindeutig))
    except (OSError, ValueError, OverflowError, TypeError) as exc:
        p.error(str(exc))
    print("Kontrollplätze · Abweichung vom Ziel in dB · kleiner ist besser")
    for r in v["plaetze"]:
        print(f"{r['platz']}  {r['vorher']:.3f} → {r['nachher']:.3f}  {r['delta']:+.3f}  {r['urteil']}")
    print(f"Ungünstigste Änderung an {', '.join(v['unguenstigste'])}  {v['groesste_aenderung']:+.3f} dB")


if __name__ == "__main__":
    main()
