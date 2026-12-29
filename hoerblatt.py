"""Static, bilingual practice result. All curves are explicitly synthetic."""

import math
from html import escape

import farben
from ergebnisblatt import CSS, farbenliste, tabelle
from hoerwahl import NONE, VERSIONS

# Deviations from a flat reference in dB for the six frequencies below.
# One baseline per seat and channel, separate checks for each simulated filter.
FREQ = (20, 32, 50, 80, 125, 200)
CURVES = {
    ("P01", "L"): ((2, 3, 5, -3, -2, 1), (1, 1, 1, -1, -1, 1), (1, 2, 2, -1, -1, 0)),
    ("P01", "R"): ((1, 4, 4, -2, -3, 1), (1, 1, 2, -1, -1, 1), (1, 1, 2, -1, -2, 1)),
    ("P02", "L"): ((2, 1, 3, -2, -2, 1), (1, -2, -1, -2, -2, 1), (1, -1, 0, -2, -1, 1)),
    ("P02", "R"): ((2, 3, 4, -1, -2, 1), (1, 0, 0, -1, -2, 1), (1, 1, 1, -1, -1, 1)),
    ("P03", "L"): ((1, 1, 2, -2, -1, 1), (1, -2, -2, -2, -1, 1), (1, -1, -1, -2, 0, 1)),
    ("P03", "R"): ((1, 2, 2, -2, -1, 1), (1, -1, -2, -2, -1, 1), (1, 0, -1, -2, 0, 1)),
}


def _chart(curves, names, label):
    def x(hz):
        return 34 + 304 * math.log10(hz / 20)

    svg = [
        f'<svg viewBox="0 0 366 172" role="img" aria-label="{escape(label)}">',
        f'<title>{escape(label)}</title><g fill="currentColor" font-size="12">',
        '<text x="5" y="12">dB</text>',
    ]
    for db in (5, 0, -5):
        y = 76 - db * 11
        svg += [
            f'<text x="26" y="{y + 4}" text-anchor="end">{db}</text>',
            f'<path d="M34 {y}H338" stroke="currentColor" opacity="{1 if db == 0 else 0.3}"/>',
        ]
    for f in FREQ:
        svg.append(f'<text text-anchor="middle" x="{x(f):.1f}" y="149">{f}</text>')
    svg += ['<text x="186" text-anchor="middle" y="168">Hz</text></g>']
    for curve, name, key, dash in zip(
        curves, names, ("before", "after", "right"), ("2 4", "none", "9 4")
    ):
        points = " ".join(f"{x(f):.1f},{76 - 11 * db}" for f, db in zip(FREQ, curve, strict=True))
        svg.append(
            f'<polyline fill="none" stroke="var(--{key})" stroke-width="2.4" '
            f'stroke-dasharray="{dash}" points="{points}"><title>{name}</title></polyline>'
        )
    return "".join(svg) + "</svg>"


def render(record, old, en):
    def t(de, eng):
        return eng if en else de

    sets = record["draw"]["sets"]
    size = len(sets[0])
    versions = VERSIONS[:size]
    names = [
        t("Ohne EQ", "No EQ"),
        t("A · Hauptplatz", "A · Main seat"),
        t("B · Alle Plätze", "B · All seats"),
    ][:size]
    title = t("Welche Fassung hast du gewählt?", "Which version did you choose?")
    css = (
        farbenliste(farben.DARK)
        + CSS
        + "svg{width:100%;display:block}article{min-width:0;break-inside:avoid}"
        "td,th{overflow-wrap:anywhere}h1{line-height:1.14}section{border-top-color:var(--main)}"
        "table{table-layout:fixed}code{overflow-wrap:anywhere}footer{margin-top:1.5rem}"
        "@media(max-width:480px){section{padding:.55rem}table{font-size:.86rem}h1{font-size:1.55rem}}"
        "@media(prefers-color-scheme:light){" + farbenliste(farben.LIGHT) + "}"
        "@media print{" + farbenliste(farben.PAPER) + "main{display:grid;grid-template-columns:1fr 1fr}"
        "section{break-inside:auto}h2{break-after:avoid}tr{break-inside:avoid}}"
    )
    out = [
        f'<!doctype html><html lang="{t("de", "en")}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
        f"<title>RoomEQ-Compare · {title}</title><style>{css}</style></head><body>",
        "<header>4. RoomEQ-Compare &nbsp; / &nbsp; "
        + t("Hörvergleich", "Listening comparison")
        + "</header>",
        "<p><strong>"
        + t("SYNTHETISCH · Übung ohne Ton", "SYNTHETIC · Silent practice")
        + "</strong></p>",
        f"<h1>{title}</h1>",
        "<p>" + t("Couch Mitte · P01 · Stereo", "Centre seat · P01 · Stereo") + " · 00:42–00:52</p>",
    ]
    rows = [
        [
            t("1. Messkurve", "1. Response"),
            t("Zielabweichung je Platz und Kanal siehe unten.", "See below for each seat and channel."),
        ]
    ]
    for i, label in enumerate(
        (t("2. Deine Wahl", "2. Your choice"), t("3. Zweites Urteil", "3. Second opinion"))
    ):
        if i >= len(sets):
            rows.append([label, t("Nicht erhoben", "Not collected")])
            continue
        vote = record["votes"][i]
        if vote is None:
            rows.append([label + " · Astra", t("Nicht abgehört", "Not auditioned")])
            continue
        if i:
            label += t(" · zweite Person (Übung)", " · second person (practice)")
        version = vote["version"]
        choice = (
            t("Keine klare Vorliebe", "No clear preference")
            if version == NONE
            else vote["sign"] + "   " + names[versions.index(version)]
        )
        if old and old[i]:
            same = old[i]["version"] == version
            choice += " · " + (
                t("gleich gewählt", "same choice") if same else t("anders gewählt", "different choice")
            )
        rows.append([label, choice])
    rows.append(
        [
            t("4. Klirr", "4. Distortion"),
            t("Nicht beurteilbar · keine Klirrdaten", "Cannot assess · no distortion data"),
        ]
    )
    rows.extend([
        [t("5. Abklingen", "5. Decay"),
         t("Offen · Bewertung noch gesperrt", "Open · assessment not yet enabled")],
        [t("6. Zeitverlauf", "6. Waveforms"),
         t("Offen · keine zugeordneten Aufnahmen in der Hörübung",
           "Open · no matched recordings in listening practice")],
    ])
    out += [
        "<section>",
        tabelle([t("Vergleich", "Comparison"), t("Ergebnis", "Result")], rows),
        "<p>"
        + t(
            "Eine Wahl zeigt eine Vorliebe im Moment. Kein Nachweis eines hörbaren Unterschieds.",
            "A choice reflects a momentary preference. It does not demonstrate audibility.",
        )
        + "</p>",
        "<small>"
        + t(
            "Technische Prüfung · Keine Aufnahme. Kein Hörurteil von Astra.",
            "Technical check · No recording. No listening assessment by Astra.",
        )
        + "</small></section>",
    ]
    if info := record["draw"].get("evidence"):
        out.append(
            "<section><h2>"
            + t("Player · künstliche Pegelprobe", "Player · synthetic level check")
            + "</h2>"
        )
        values = []
        for label, key in [
            (t("Digital", "Digital"), "digital"),
            (t("Aufnahmekopien", "Recording copies"), "recordings"),
        ]:
            for name, clip in zip(names, info[key], strict=True):
                row = [label + " · " + name]
                for field in ("lufs", "peak", "gain"):
                    value = f"{clip[field]:.4f}"
                    row.append(value if en else value.replace(".", ","))
                values.append(row)
        out.append(tabelle([t("Fassung", "Version"), "LUFS", "dBTP*", "Δ dB"], values))
        out.append(
            "<small>"
            + t(
                "* Geschätzte Spitze. Δ ist die Absenkung. Die UMIK-Angaben sind simuliert. Kein Gerätebeleg.",
                "* Estimated peak. Δ is attenuation. UMIK data are simulated. No hardware verification.",
            )
            + "</small></section>"
        )
    mapping = []
    for i, key in enumerate(sets):
        if record["votes"][i] is not None:
            signs = {item["version"]: k for k, item in key.items()}
            mapping.append([t("Person ", "Listener ") + str(i + 1), *(signs[v] for v in versions)])
    out.append(
        "<section><h2>"
        + t("Auflösung", "Key")
        + "</h2>"
        + tabelle([t("Zeichen", "Symbols"), *names], mapping)
        + "</section>"
    )
    out.append(
        "<section><h2>"
        + t("Abstand zur Zielkurve", "Deviation from target")
        + "</h2><p>"
        + t(
            "Kleinere Werte liegen näher am Ziel. Quadratischer Mittelwert an sechs Frequenzen in dB.",
            "Lower values are closer to target. RMS error over six frequencies in dB.",
        )
        + "</p>"
    )
    errors, charts = [], []
    for (seat, channel), curves in CURVES.items():
        label = seat + " · " + (t("Links", "Left") if channel == "L" else t("Rechts", "Right"))

        def rms(c):
            result = f"{math.sqrt(sum(v * v for v in c) / len(c)):.2f}"
            return result if en else result.replace(".", ",")

        errors.append([label, *(rms(c) for c in curves[:size])])
        charts.append(f"<article><h3>{label}</h3>" + _chart(curves[:size], names, label) + "</article>")
    out += [
        tabelle([t("Platz", "Seat"), *names], errors),
        "<p>"
        + t("Gepunktet ohne EQ · Durchgezogen A", "Dotted without EQ · Solid A")
        + (t(" · Gestrichelt B", " · Dashed B") if size == 3 else "")
        + "</p><main>",
        *charts,
        "</main></section>",
    ]
    out += [
        "<footer>"
        + t(
            "Künstliche Angaben und Kurven. Die Übung kennt die Zuordnung. Nur Opus verwahrt die echte Auslosung.",
            "Synthetic data and curves. The practice app knows the key. Only Opus holds a real key.",
        ),
        "<br>Start.sha256 · " + escape(record["commitment"]) + "</footer></body></html>",
    ]
    return "".join(out)
