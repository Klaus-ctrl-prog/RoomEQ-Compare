"""Self-contained summary of local analyses. No source names, scripts or external files."""
import math
from html import escape

import farben
from ergebnisblatt import CSS, farbenliste, tabelle

ADD = """
h1{line-height:1.18}svg{width:100%;display:block;margin:.8rem 0;color:var(--muted)}
h3{font-size:1rem;margin:1.25rem 0 .25rem}li{margin-bottom:.4rem}
aside{margin-top:1.5rem;border-left:4px solid var(--focus);padding:.3rem 1rem;background:var(--field)}
ul{padding-left:1rem}td,th{vertical-align:top;overflow-wrap:anywhere}
article{break-inside:avoid}main>section{min-width:0}tr{break-inside:avoid}
@media(max-width:420px){section{padding:.65rem}table{font-size:.87rem}h1{font-size:1.6rem}}
@media print{section{break-inside:auto}h2,h3{break-after:avoid}article,table{break-inside:avoid}}
"""


def _chart(delta, side, scale, t):
    xs, ys = delta.freq_hz, delta.delta_db
    if len(xs) < 2:
        return ""
    lo, hi = math.log(xs[0]), math.log(xs[-1])
    points = " ".join(f"{41 + 325 * (math.log(f) - lo)/(hi - lo):.2f},{73-52*(float(y)/scale):.2f}"
                      for f, y in zip(xs, ys))
    label = t("Pegeländerung über der Frequenz", "Level change by frequency")
    color = "left" if side == "l" else "right"
    dash = "" if side == "l" else ' stroke-dasharray="6 3"'
    parts = [f'<svg viewBox="0 0 380 164" role="img" aria-label="{label}">',
             f'<title>{label}</title><g font-size="12" fill="currentColor">',
             '<text x="4" y="11">dB</text>']
    for shift in (1, 0, -1):
        y = 73 - 52 * shift
        value = f"{shift*scale:+g}" if shift else "0"
        opacity = "1" if shift == 0 else ".35"
        parts.extend([f'<text x="35" y="{y+4}" text-anchor="end">{value}</text>',
                      f'<path stroke="currentColor" opacity="{opacity}" d="M41 {y}H366"/>'])
    for i in range(4):
        x = 41 + 325*i/3
        freq = math.exp(lo + (hi-lo)*i/3)
        parts.append(f'<text x="{x}" y="143" text-anchor="middle">{freq:.4g}</text>')
    parts += ['<text x="204" y="160" text-anchor="middle">Hz · log</text></g>',
              (f'<polyline points="{points}" fill="none" stroke="var(--{color})" '
              f'stroke-width="2.1" stroke-linejoin="round"{dash}/></svg>')]
    return "".join(parts)


def _english(note):
    if note.startswith(("Vorher:", "Nachher:")):
        return ("Before" if note.startswith("Vorher") else "After") + (
            " · Uncalibrated microphone. Absolute response, target, high and low frequencies "
            "are unreliable. No filter approval.")
    if note.startswith("Mikrofon"):
        return "Microphone angle or calibration file differs or is unknown. This can affect the treble."
    if note.startswith("Subwoofer"):
        if "Gain" not in note:
            return "Only one analysis includes subwoofer settings."
        return (note.replace("Subwoofer-Optimierung:", "Subwoofer ·").replace("Polaritaet", "polarity")
                .replace("Grad", "degrees").replace("->", "→"))
    side = note.split()[1].strip("':").upper()
    for key, message in (
        ("ungültige Messpositionen", "Invalid seat list. No comparison."),
        ("unterschiedliche Messpositionen", "Different seat sets. No curve, spread or mode pairing."),
        ("Messpositionen nicht", "Seat information missing. Seat match unknown."),
        ("nicht vollständig", "Impulse response windows are not fully documented."),
        ("IR-Fenster", "Different impulse response windows may change the frequency response."),
        ("Modenvergleich", "Missing channel data for mode comparison."),
        ("fehlt", "Frequency table missing. No difference curve."),
        ("Referenzband", "No shared samples in the alignment band. No difference curve."),
        ("steigende Frequenzen", "Check ascending frequencies and finite levels. No difference curve."),
        ("nicht lesbar", "Invalid frequency table. No difference curve."),
    ):
        if key in note:
            return side + " · " + message
    return side + " · No usable shared frequency range. No difference curve."


def render_compare_html(report, *, en=False):
    def t(de, english):
        return english if en else de

    def number(x, signed=True):
        if x is None:
            return "—"
        value = f"{x:+.2f}" if signed else f"{x:.2f}"
        return (value if en else value.replace(".", ",")) + " dB"

    def mode(freq, kind, decay):
        if kind is None:
            return "—"
        name = {
            "mode": t("Mode", "Mode"),
            "mode_candidate": t("mögliche Mode", "possible mode"),
            "mode_candidate_unmodeled": t("mögliche Mode ohne Modell", "possible mode outside model"),
            "comb_filter_candidate": t("möglicher Kammfilter", "possible comb filter"),
            "spatially_inconsistent": t("ortsabhängig", "varies by seat"),
            "unclassified": t("offen", "unclassified"),
            "unclear": t("unklar", "unclear"),
        }.get(kind, kind)
        state = {None: t("offen", "unknown"), True: t("ja", "yes"), False: t("nein", "no")}
        return f"{freq:.1f} Hz · {name} · " + t("Abklingen bestätigt", "Decay confirmed") + " " + state[decay]

    title = t("Zwei Auswertungen im Vergleich", "Two analyses compared")
    css = (farbenliste(farben.DARK) + CSS + ADD +
           "@media(prefers-color-scheme:light){" + farbenliste(farben.LIGHT) + "}" +
           "@media print{" + farbenliste(farben.PAPER) + "}")
    out = ['<!doctype html><html lang="' + t("de", "en") + '"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           f"<title>RoomEQ-Compare · {title}</title><style>{css}</style></head><body>",
           "<header>4. RoomEQ-Compare &nbsp; / &nbsp; 0.4.0</header>",
           f"<h1>{title}</h1>",
           "<p>" + t("Δ ist der Pegel nach der Änderung minus dem Pegel davor. Positiv bedeutet lauter. "
                     "Ob das besser klingt oder ein Filter aktiv war, bleibt offen.",
                     "Δ is the level after the change minus the level before it. Positive means louder. "
                     "This cannot establish sound quality or whether a filter was active.") + "</p>"]
    if report.align_band_hz is None:
        align = t("Ohne Pegelabgleich", "No level alignment")
    else:
        a, b = report.align_band_hz
        align = t("Pegelabgleich", "Level alignment") + f" · {a:g}–{b:g} Hz"
    out.append("<strong>" + align + "</strong>")
    if report.before_dir == report.after_dir:
        out.append("<p>" + t("Beide Eingaben sind inhaltsgleich.", "The inputs are identical.") + "</p>")
    if report.notes:
        out.append("<aside><h2>" + t("Grenzen des Vergleichs", "Comparison limits") + "</h2><ul>")
        for note in report.notes:
            text = _english(note) if en else (note.replace("uebersprungen", "übersprungen")
                                              .replace("Polaritaet", "Polarität").replace("->", "→"))
            out.append("<li>" + escape(text) + "</li>")
        out.append("</ul></aside>")
    out.append("<main>")
    data = report.to_dict()
    scale = max([1] + [math.ceil(max(abs(float(min(d.delta_db))), abs(float(max(d.delta_db)))))
                       for d in (report.delta_l, report.delta_r) if d is not None])
    old, new = t("Vorher", "Before"), t("Nachher", "After")
    for side, label in (("l", t("Links", "Left")), ("r", t("Rechts", "Right"))):
        out.append(f"<section><article><h2>{side.upper()} · {label}</h2>")
        delta = getattr(report, "delta_" + side)
        if delta is None:
            out.append("<p>" + t("Keine vergleichbare Kurve.", "No comparable curve.") + "</p>")
        else:
            out.append(_chart(delta, side, scale, t))
            info = data["delta_kurven"][side]
            out.append(tabelle([t("Pegeländerung", "Level change"), "Δ"], [
                (t("Mittel · 20–200 Hz", "Mean · 20–200 Hz"), number(info["mean_delta_db_mode_band_20_200hz"])),
                (t("Mittel · gemeinsamer Bereich", "Mean · shared range"), number(info["mean_delta_db"])),
                ("Minimum", number(info["min_delta_db"])), ("Maximum", number(info["max_delta_db"]))]))
            out.append("<small>" + t("Korrektur der Nachherkurve", "Shift applied to after curve") +
                       " · " + number(delta.alignment_shift_db) + f" · compare_delta_{side}.csv</small>")
        spread = data["messwerte"][f"spread_db_mean_{side}"]
        eq = data["empfehlungen"][f"eq_proposal_count_{side}"]
        out.append("</article>" + tabelle([t("Berichte", "Reports"), old, new], [
            (t("Streuung", "Spread"), number(spread["vorher"], False), number(spread["nachher"], False)),
            (t("EQ-Vorschläge¹", "EQ proposals¹"), eq["vorher"], eq["nachher"])]))
        out.append("<h3>" + t("Moden · höchstens 3 Hz Abstand", "Modes · at most 3 Hz apart") + "</h3>")
        rows = [(mode(m.freq_hz, m.classification_before, m.decay_confirmed_before),
                 mode(m.freq_after_hz, m.classification_after, m.decay_confirmed_after))
                for m in getattr(report, "mode_comparisons_" + side)]
        out.append(tabelle([old, new], rows) if rows else t("Keine Einträge.", "No entries."))
        out.append("</section>")
    out.append("</main><footer>¹ " + t("Anzahl der aufgeführten Vorschläge. Fehlende Listen zählen als 0.",
                                       "Number of listed proposals. An absent list counts as 0.") +
               "<br>" + old + " · " + escape(report.before_dir[:16]) + " &nbsp; " + new +
               " · " + escape(report.after_dir[:16]) + " · " + escape(report.generated_at) +
               "<br>SHA-256 · compare_report.json</footer></body></html>")
    return "".join(out)
