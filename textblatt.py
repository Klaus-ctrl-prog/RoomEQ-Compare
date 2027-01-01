"""Self-contained, explicitly unverified preview. Never include source notes or paths."""
from __future__ import annotations

import math
from bisect import bisect_left, bisect_right

import farben
from ergebnisblatt import farbenliste, tabelle
from textvergleich import reader_status

STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:2vw 4vw;max-width:1024px;background:var(--base);
color:var(--text);font:16px/1.45 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}
header{display:flex;align-items:center;flex-wrap:wrap;gap:.7rem;justify-content:space-between;
padding-bottom:.75rem;border-bottom:1px solid var(--edge)}h1{font-size:1.8rem;margin:1rem 0 .15rem}
p{margin:.5rem 0}strong{color:var(--ink);background:var(--focus);padding:.25rem .5rem;border-radius:.2rem}
header span,footer{color:var(--muted)}aside,figure{background:var(--field);margin:1rem 0;
padding:.75rem 1rem;border-radius:.55rem;break-inside:avoid}aside{border-left:4px solid var(--main)}
aside.warn{border-color:var(--focus)}b{font-size:1.1em}svg{display:block;width:100%;height:auto}
svg text{fill:var(--text);font-size:15px}figcaption{display:flex;flex-wrap:wrap;gap:1rem}
i:before{display:inline-block;width:36px;content:"";border-top:3px dotted var(--before);
margin-right:8px;vertical-align:middle}i+i:before{border-top:3px dashed var(--after)}
i{font-style:normal}div{overflow:auto}table{border-collapse:collapse;width:100%;text-align:right}
th,td{padding:.33rem;border-bottom:1px solid var(--edge)}td:first-child,th:first-child{text-align:left}
footer{font-size:.87rem;margin-top:1rem;overflow-wrap:anywhere}small{display:block;margin:.4rem 0}
@media(max-width:520px){body{font-size:14px}h1{font-size:1.4rem}figure{padding:.5rem}
figure div svg{min-width:560px}th,td{padding:.2rem}aside{padding:.6rem}}
@media print{body{font-size:10pt;padding:0}header{padding:0 0 2mm;break-after:avoid}
strong{background:white;color:black;border:1px solid black}
h1{font-size:16pt}aside,figure{margin:.4rem 0;padding:.4rem}div{overflow:visible}
table,footer{break-inside:avoid}th,td{padding:.12rem}small{margin:.2rem 0}figure div svg{min-width:0}}
"""


TICKS = (20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000)


def _smooth(frequency, level):
    """Integrate the linear dB trace on a log2 axis, clipping each 1/12-octave band."""
    u = tuple(map(math.log2, frequency))
    area = [0.0]
    for i in range(1, len(u)):
        area.append(area[-1] + (u[i] - u[i-1]) * (level[i] + level[i-1]) * .5)

    def integral(at):
        if at <= u[0]:
            return 0.0
        if at >= u[-1]:
            return area[-1]
        i = bisect_right(u, at) - 1
        dx = at - u[i]
        return area[i] + dx * (level[i] + .5 * dx / (u[i+1] - u[i]) * (level[i+1] - level[i]))

    out = []
    for i, center in enumerate(u):
        left = max(u[0], center - 1/24)
        right = min(u[-1], center + 1/24)
        out.append((integral(right) - integral(left)) / (right - left) if right > left else level[i])
    return tuple(out)


def _display(pair):
    curves = (pair.before, pair.after)
    smooth = all(c.meta.get("smooth") in ("none", "keine") for c in curves)
    # Keep a valid trace for subsonic-only and very short inputs.
    cut = all(c.x[-1] > 20 for c in curves)
    traces = []
    for c in curves:
        y = _smooth(c.x, c.y) if smooth else c.y
        start = bisect_left(c.x, 20) if cut else 0
        traces.append((c.x[start:], y[start:]))
    return traces, smooth, cut


def _plot(curves, title, cut):
    low = min(f[0] for f, _ in curves)
    high = max(f[-1] for f, _ in curves)
    # Reserve space for the nominal endpoints, without extending the measurements.
    if cut and low < 21:
        low = 20
    if high < 20000 and high >= 19999:
        high = 20000
    if high <= low:
        low, high = low / 1.05, high * 1.05
    floor = min(min(y) for _, y in curves) - 1
    ceiling = max(max(y) for _, y in curves) + 1
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100, 200, 500) if (ceiling-floor) <= s*6)
    bottom = step * math.floor(floor/step)
    top = step * math.ceil(ceiling/step)
    span = math.log2(high/low)

    def x(f):
        return 65 + 775*math.log2(f/low)/span

    def y(v):
        return 22 + 210*(top-v)/(top-bottom)

    lines = [f'<svg role="img" aria-label="{title}" viewBox="0 0 900 280"><title>{title}</title>']
    intervals = (top-bottom)//step
    for j in range(intervals + 1):
        level = top - j*(top-bottom)/intervals
        row = y(level)
        lines.append(f'<path d="M65 {row}h775" stroke="var(--edge)" opacity=".45"/>'
                     f'<text x="57" y="{row+5}" text-anchor="end">{level:.4g}</text>')
    ticks = [(f, f"{f//1000}k" if f >= 1000 else str(f)) for f in TICKS if low <= f <= high]
    if len(ticks) < 2:
        ticks = [(low, f"{low:.5g}"), (high, f"{high:.5g}")]
    for f, label in ticks:
        col = x(f)
        lines.append(f'<path d="M{col:.2f} 22V232" stroke="var(--edge)" opacity=".45"/>'
                     f'<text x="{col:.2f}" y="259" text-anchor="middle">{label}</text>')
    lines.append('<text x="6" y="15">dB</text><text x="875" y="259">Hz</text>')
    for (freq, level_data), color, dash in zip(curves, ("before", "after"), ("2 4", "10 4 2 4"), strict=True):
        if len(freq) == 1:
            lines.append(f'<circle cx="{x(freq[0]):.2f}" cy="{y(level_data[0]):.2f}" r="3" fill="var(--{color})"/>')
            continue
        # Keep first, extrema and last point per horizontal pixel in original order.
        points = []
        bins = {}
        for i, f in enumerate(freq):
            bins.setdefault(int(x(f)), []).append(i)
        for indices in bins.values():
            key = level_data.__getitem__
            for i in sorted({indices[0], min(indices, key=key), max(indices, key=key), indices[-1]}):
                points.append(f"{x(freq[i]):.2f},{y(level_data[i]):.2f}")
        lines.append(f'<polyline points="{" ".join(points)}" stroke="var(--{color})" '
                     f'stroke-width="2.5" stroke-dasharray="{dash}" fill="none"/>')
    return "".join(lines) + "</svg>"


def render(pair, en):
    def t(de, english):
        return english if en else de

    def num(v, signed=False):
        s = f"{v:+.3f}" if signed else f"{v:.3f}"
        return s if en else s.replace(".", ",")

    def hz(v):
        return num(v).rstrip("0").rstrip(".,")

    a, b = pair.before, pair.after
    label = t("UNGEPRÜFT · nur Kurvenvergleich", "UNVERIFIED · curves only")
    # The first page has a real header in normal flow. Use the page margin
    # only for subsequent sheets. A fixed box above the content was clipped.
    printed = ('@page{margin:16mm;@top-center{content:"' + label +
               '";color:black;font:700 10pt sans-serif}}'
               '@page :first{@top-center{content:none}}')
    title = t("Vorher und nachher", "Before and after")
    before, after = t("Vorher", "Before"), t("Nachher", "After")
    out = [f'<!doctype html><html lang="{t("de", "en")}"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           f"<title>{label} · RoomEQ-Compare</title><style>", farbenliste(farben.DARK), STYLE, printed,
           "@media print{" + farbenliste(farben.PAPER) + "}</style></head><body>",
           f"<header><strong>{label}</strong><span>RoomEQ-Compare · 0.4.0</span></header>",
           f"<h1>{title}</h1><p>{reader_status(en)} " +
           t("Ein Platz, ein Kanal.", "One seat, one channel.") + "</p>"]
    if "synthetic" in a.meta or "synthetic" in b.meta:
        out.append("<p>" + t("KÜNSTLICH · Testdaten", "SYNTHETIC · Test data") + "</p>")
    if "ref" not in a.meta and "ref" not in b.meta:
        out.append('<aside class="warn"><b>' +
                   t("Pegelbezug nicht angegeben", "Level reference not specified") +
                   "</b><br>" + t("Ob beide Messungen denselben Bezug haben, bleibt offen.",
                                   "A shared reference cannot be verified from these files.") + "</aside>")
    if pair.reason:
        out.append("<aside><b>" + t("Nur Kurven", "Curves only") + "</b><br>" +
                   t(*pair.reason) + t(". Differenz und Mittel bleiben offen.",
                                       ". Difference and mean are unavailable.") + "</aside>")
    elif pair.mean is None:
        out.append("<aside>" + t("Kein Mittelwert. 500 bis 2000 Hz sind nicht vollständig oder zu grob erfasst.",
                                 "No mean. Coverage of 500 to 2000 Hz is incomplete or too sparse.") + "</aside>")
    else:
        out.append('<aside class="' + ("warn" if pair.hint else "") + '"><b>' +
                   t("Mittlere Änderung ", "Mean change ") + num(pair.mean, True) +
                   f" dB</b> · {hz(pair.band[0])}–{hz(pair.band[1])} Hz")
        if pair.hint:
            out.append("<p>" + t("Auch die Lautstärke könnte sich geändert haben. Es wurde nichts angeglichen.",
                                 "The volume may also have changed. No levels were adjusted.") + "</p>")
        out.append("<small>" + t("Aus den Exportwerten über log Hz gemittelt. Hinweis ab 1 dB in beide Richtungen. Keine Hörschwelle.",
                                 "Mean of the exported values over log Hz. Notice at ±1 dB. This is not an audibility threshold.") +
                   "</small></aside>")
    curves, smooth, cut = _display(pair)
    if smooth:
        scope = t("Bild und Tabelle", "Plot and table") if pair.delta is not None else t("Bild", "Plot")
        note = scope + t(" · 1/12 Oktave, dB-Mittel über log Hz. "
                 "Kann schmale Einbrüche verdecken und von der REW-Glättung abweichen.",
                 " · 1/12 octave, dB mean over log Hz. "
                 "May hide narrow dips and differ from REW smoothing.")
    else:
        note = t("Keine zusätzliche Glättung. Mindestens ein Export ist geglättet oder die Angabe fehlt.",
                 "No extra smoothing. At least one export is smoothed or its smoothing is unknown.")
    out.append(f"<figure><figcaption><i>{before}</i><i>{after}</i></figcaption>"
               f"<small>{note}</small><div>" + _plot(curves, title, cut) + "</div></figure>")
    if pair.delta is not None:
        (freq, first), (_, second) = curves
        indices = {0, len(freq) - 1}
        for target in TICKS:
            if freq[0] < target < freq[-1]:
                i = bisect_left(freq, target)
                indices.add(min((i-1, i), key=lambda k: abs(freq[k] - target)))
        out.append("<p>" + t("Auswahl · Δ = Nachher minus Vorher, in dB.",
                             "Selected points · Δ = After minus Before, in dB.") + "</p>")
        rows = [[hz(freq[i]), num(first[i]), num(second[i]), num(second[i] - first[i], True)]
                for i in sorted(indices)]
        out.append(tabelle(["Hz", before, after, "Δ dB"], rows))
    out.append("<footer>" + t("Mikrofonposition, Kalibrierung, Filter und Wiederholbarkeit sind unbelegt. "
                             "Keine Aussage über Klang. Keine Mess- oder Filterfreigabe.",
                             "Microphone position, calibration, filters and repeatability are unverified. "
                             "No listening verdict or approval for measurements or filters.") +
               f"<br>SHA-256 · {before} {a.digest[:16]}… · {after} {b.digest[:16]}…</footer></body></html>")
    return "\n".join(out)
