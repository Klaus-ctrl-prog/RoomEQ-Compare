"""Draw the checked sample values as SVG for both manuals. No browser required."""
from html import escape
from pathlib import Path
import sys
from xml.etree import ElementTree as XML

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base))
import compare
import endergebnis as ende
from farben import DARK as p


def zeichnen(en):
    q = base / "Beispiel"
    _, probe = compare.blatt(q, compare.DEMO, en)
    if not probe:
        raise ValueError("Practice data only")

    def t(de, en_text):
        return en_text if en else de

    title = t("Zielfehler am Hauptplatz", "Main seat target error")
    zeilen = []
    for ch in "LR":
        pfad = q / ch
        plan, a, b = ende.messen(pfad)
        _, _, werte, v = ende.auswerten(plan, a, b, pfad)
        zeilen.extend((ch, phase, werte["Hauptplatz"][phase]) for phase in ("vorher", "nachher"))
    maximum = max(0.1, max(x[2] for x in zeilen))
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 312" role="img">',
           f"<title>{title}</title>",
           f'<rect width="720" height="312" rx="12" fill="{p["base"]}"/>']

    def text(x, y, s, size=16, farbe="text"):
        out.append(f'<text x="{x}" y="{y}" font-family="Segoe UI,Arial,sans-serif" '
                   f'font-size="{size}" fill="{p[farbe]}">{escape(s)}</text>')

    text(27,32,"RoomEQ Compare    /    " + t("SYNTHETISCH", "SYNTHETIC"),15,"main")
    text(27,66,title,24)
    for i, (ch, phase, wert) in enumerate(zeilen):
        y = 106 + 41*i
        vorher = phase == "vorher"
        label = t("Vorher", "Before") if vorher else t("Nachher", "After")
        text(27,y,f"{ch}    {label}")
        farbe = p["before" if vorher else "after"]
        out.append(f'<rect x="154" y="{y-13}" width="{390*wert/maximum:.2f}" height="14" rx="4" fill="{farbe}"/>')
        v = f"{wert:.3f}"
        text(575,y,(v if en else v.replace(".",","))+" dB")
    text(27,284,t("Kleinere Werte sind günstiger. Keine echte Nachmessung.",
                  "Lower is better. No actual follow-up measurement."),15,"muted")
    out.append("</svg>")
    data = "\n".join(out) + "\n"
    XML.fromstring(data)
    return data


if __name__ == "__main__":
    ziel = Path(sys.argv[1])
    ziel.mkdir()
    for code in ("de", "en"):
        with (ziel / (code + ".svg")).open("x", encoding="utf8", newline="\n") as datei:
            datei.write(zeichnen(code == "en"))
