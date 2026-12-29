"""Getrennte Kanalurteile und Seitenanzeigen eines abgeschlossenen Vergleichs."""
import argparse
import re
import sys
from pathlib import Path, PureWindowsPath

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import endergebnis
import seiten


def bericht(quelle, sha):
    index = endergebnis.lesen(quelle / "Abschluss.json", sha)
    if type(index["synthetisch"]) is not bool:
        raise ValueError("Herkunft des Vergleichs fehlt")
    art = "Rechenprobe" if index["synthetisch"] else "Messung"
    dateien = index["ausgaben"]
    if not isinstance(dateien, dict):
        raise ValueError("Ungültiges Verzeichnis der Eingaben")
    orte = None
    teile = []
    for kanal in ("L", "R"):
        pfad = quelle / kanal
        if pfad.resolve().parent != quelle.resolve():
            raise ValueError("Umgeleiteter Kanalordner")
        plan = endergebnis.lesen(pfad / "vergleich.json", dateien[kanal])
        norm, a, b = endergebnis.messen(pfad)
        if any(x.get("synthetisch", index["synthetisch"]) is not index["synthetisch"]
               for x in (plan, a, b)):
            raise ValueError("Herkunft in den Kanaldaten widersprüchlich")
        if any(plan.get(k) != index.get(k) for k in ("pruefart", "herkunft_aus_plan", "kef_offen", "qc_hinweise", "zeit_offen")):
            raise ValueError("Herkunft oder Hinweise im Kanalplan widersprüchlich")
        if norm != plan or plan["art"] != art or a["kanal"] != kanal or b["kanal"] != kanal:
            raise ValueError("Kanal, Herkunft oder Plan widersprüchlich")
        if orte is None:
            orte = plan["orte"]
        elif orte != plan["orte"]:
            raise ValueError("Die Kanalpläne nennen verschiedene Orte")
        text, code = endergebnis.blatt(pfad)
        if code:
            raise ValueError(text)
        teile.append(text)
    if not isinstance(orte, dict) or not orte:
        raise ValueError("Orte fehlen")
    erwartet = {"L", "R"} | {"Seiten/" + ort for ort in orte}
    if set(dateien) != erwartet:
        raise ValueError("Seitenangaben passen nicht zum Plan")
    for ort in sorted(orte):
        if PureWindowsPath(ort).is_reserved() or not re.fullmatch("[A-Za-z0-9_-]{1,32}", ort):
            raise ValueError("Ungültige Ortskennung")
        pfad = quelle / "Seiten" / ort
        if pfad.resolve() != quelle.resolve() / "Seiten" / ort:
            raise ValueError("Umgeleiteter Ortsordner")
        h = dateien["Seiten/"+ort]
        paar = endergebnis.lesen(pfad / "Paar.json", h)
        if any(paar.get(k) != index.get(k) for k in ("pruefart", "herkunft_aus_plan", "kef_offen", "qc_hinweise", "zeit_offen")):
            raise ValueError("Herkunft oder Hinweise im Seitenplan widersprüchlich")
        if paar["ort"] != ort or paar["synthetisch"] is not index["synthetisch"]:
            raise ValueError("Ort oder Herkunft der Seitenanzeige weicht ab")
        teile.append(seiten.blatt(pfad, h))
    return "\n\n".join(teile)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ordner", type=Path)
    p.add_argument("index_sha256")
    a = p.parse_args()
    try:
        print(bericht(a.ordner, a.index_sha256))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError,
            RecursionError, IndexError) as exc:
        p.exit(2, f"Nicht entscheidbar · {exc}\n")


if __name__ == "__main__":
    main()
