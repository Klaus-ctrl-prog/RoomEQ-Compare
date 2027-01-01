"""Local bilingual output, no scripts and no names or absolute paths from the input."""

import hashlib
import tempfile
import uuid
from html import escape
from pathlib import Path

from lokalpfad import lokal
from platzdaten import verify
from schleife import aktiv
from textblatt import _plot

WORDS = {
    "Hauptplatz": ("Hauptplatz", "Main seat"),
    "nah": ("Nah", "Near"),
    "fern": ("Fern", "Far"),
    "besser": ("Besser", "Better"),
    "schlechter": ("Schlechter", "Worse"),
    "etwa gleich": ("Etwa gleich", "Similar"),
    "nicht entscheidbar": ("Offen", "Open"),
    "before": ("Vorher", "Before"),
    "after": ("Nachher", "After"),
    "repeat": ("Wiederholung", "Repeat"),
    "skip": ("Auslassen", "Skip"),
    "": ("Offen", "Open"),
}
WHY = {
    "grid": (
        "Kein gemeinsamer Bereich mit zwei Rasterpunkten zwischen 20 Hz und 20 kHz. Größeres gemeinsames Band exportieren.",
        "No overlap covering two grid points between 20 Hz and 20 kHz. Export a wider shared range.",
    ),
    "relative": (
        "Mögliche Hauskurve. Zielpegel ausdrücklich wählen oder eine absolute REW-Zielkurve verwenden.",
        "Possible house curve. Select a target level explicitly or choose an absolute REW target.",
    ),
    "anchor": (
        "Kein einheitlicher Zielpegel in den Exporten. Absolute Zielkurve aus REW wählen.",
        "No common target level in the exports. Select an absolute target from REW.",
    ),
    "smooth": (
        "Alle Kurven mit gleicher, dokumentierter Glättung exportieren.",
        "Export all curves with the same documented smoothing.",
    ),
    "ref": (
        "Pegelbezug oder Offset widersprüchlich. In REW ohne relative Anzeige mit gleichem Bezug als SPL(dB) exportieren.",
        "Conflicting level reference or offset. Export SPL(dB) with the same reference and no relative display in REW.",
    ),
    "weight": (
        "Beim Export dieselbe C-Bewertung verwenden und dokumentieren.",
        "Use and document the same C-weighting in each export.",
    ),
    "target": (
        "Zielkurve als REW-Text wählen.",
        "Select a REW text file as the target.",
    ),
    "badtarget": (
        "Ziel als einzelnen REW-Export mit Hz und SPL(dB) wählen.",
        "Select a single REW target export with Hz and SPL(dB).",
    ),
    "repeat": (
        "Unveränderte Wiederholung von Vorher ergänzen.",
        "Include an independent repeat of the unchanged before state.",
    ),
    "missing": ("Vorher oder Nachher ergänzen.", "Include both before and after."),
    "copy": (
        "Identische Kurve gefunden. Unabhängige Messungen wählen.",
        "Duplicate curve. Choose independent measurements.",
    ),
    "ambiguous": (
        "Eine Datei pro Rolle wählen. Dubletten ausdrücklich auslassen.",
        "Select one file per role. Explicitly skip duplicates.",
    ),
    "setup": (
        "Gleichen Aufbau und unabhängige Wiederholung bestätigen.",
        "Confirm the same setup and an independent repeat.",
    ),
    "unknown": ("Offene Zuordnungen prüfen.", "Resolve unassigned files."),
    "log": (
        "Für das Zielurteil alle Kurven mit gleichem logarithmischem Raster exportieren.",
        "Export all curves on the same logarithmic grid to assess target error.",
    ),
    "roles": (
        "Einen Hauptplatz und mindestens einen nahen Platz festlegen. Alle Plätze zuordnen.",
        "Assign all seats, including one main seat and at least one near seat.",
    ),
    "mix": (
        "Übung und andere Daten getrennt auswerten.",
        "Separate practice and other data.",
    ),
    "partial": (
        "Für diesen Kanal fehlen vergleichbare Daten. Gründe je Platz beachten.",
        "Incomplete channel. See the reasons for each seat.",
    ),
    "Ein Platz verliert mehr als 1,5 dB.": ("", "One seat loses more than 1.5 dB."),
    "Der Fehler im Nahmittel steigt.": ("", "Mean error at near seats increased."),
    "Der Hauptplatz wird schlechter.": ("", "The main seat got worse."),
    "Die Streuung übersteigt die Schadensgrenze.": (
        "",
        "Repeat variation exceeds the loss limit.",
    ),
    "Hauptplatz und Nahmittel gewinnen.": (
        "",
        "Main and near seats improve on average.",
    ),
    "Die Änderungen der Mittelwerte liegen unter der Grenze.": (
        "",
        "Mean changes are below the threshold.",
    ),
    "Die Gruppen zeigen keinen gemeinsamen Vorteil.": (
        "",
        "No consistent benefit across groups.",
    ),
}


def word(key, en):
    return WORDS[key][int(en)]


def why(key, en):
    return WHY[key][int(en)] or key


def num(x, en, signed=True, digits=3):
    if x is None:
        return "—"
    s = f"{x:+.{digits}f}" if signed else f"{x:.{digits}f}"
    return s if en else s.replace(".", ",")


def seat(name):
    return name.upper() if name.startswith("p") and name[1:].isdigit() else name


def summary(side, en):
    value = word(side.verdict, en)
    if side.loss is None:
        extra = "Loss unknown" if en else "Verlust offen"
    elif side.loss <= 0:
        extra = "No increase in target error" if en else "Kein Anstieg des Zielfehlers"
    else:
        extra = "Largest loss " if en else "Größter Verlust "
        extra += (
            ", ".join(map(seat, side.worst))
            + "  "
            + num(side.loss, en, digits=1)
            + " dB"
        )
    return f"{side.channel} · {value}   /   {extra}"


STYLE = """
:root{--edge:#adc3c6;--before:#1c5778;--after:#a34a18}
*{box-sizing:border-box}body{margin:0;background:#f4f7f8;color:#193644;font:16px/1.45 'Segoe UI',sans-serif}
main{max-width:1120px;margin:auto;padding:26px 24px 48px}
header{font-size:.83rem;letter-spacing:.1em;font-weight:700;color:#13645c}
h1{font-size:2rem;margin:6px 0}h2{font-size:1.12rem;margin:0;padding:12px 16px;background:#124254;color:white}
p{margin:6px 0 12px}section,details{background:white;border:1px solid #d5e0e3;margin:16px 0}
aside{padding:0 16px}aside p{margin:10px 0}
table{border-collapse:collapse;width:100%;text-align:right;font-variant-numeric:tabular-nums}
th{font-weight:600;background:#e5eff0}td,th{padding:9px;border-top:1px solid #d4e0e4}
td:first-child,th:first-child,td:last-child,th:last-child{text-align:left}
td:last-child{max-width:340px}tr.loss{background:#fff0db;color:#813800}
b,strong{font-weight:650}small{display:block}details{padding:12px}
summary{cursor:pointer;font-weight:600}svg{width:100%;max-width:840px;display:block;margin:auto}
svg text{fill:currentColor;font:15px sans-serif}
div{overflow:auto}aside,h2,summary,td{overflow-wrap:anywhere}
@media(max-width:700px){main{padding:15px}table{min-width:680px}}
@media print{section{break-inside:avoid}body{font-size:11pt}main{padding:0}h2{color:#193644}}
"""


def frequency(hz, en):
    if hz < 1000:
        return f"{hz:.0f} Hz"
    whole = f"{hz / 1000:.1f}".removesuffix(".0")
    return (whole if en else whole.replace(".", ",")) + " kHz"


def calculation(side, result, en, headings):
    def t(de, eng):
        return eng if en else de

    if not side.band:
        return ""
    lo, hi = side.band
    count = f"{side.points:,}" if en else f"{side.points:,}".replace(",", ".")
    out = [
        '<details class="method"><summary>'
        + t("Rechenweg", "Calculation")
        + "</summary>",
        f"<p>{num(lo, en, False)}–{num(hi, en, False)} Hz · {count} "
        + t("Punkte · 7.680 je Dekade", "points · 7,680 per decade")
        + "</p>",
        t(
            "<p>Lineare Zwischenwerte in dB über der logarithmischen Frequenz. Nur das gemeinsame Band aller gewählten Reihen und des Ziels, soweit vorhanden.</p>",
            "<p>Linear interpolation in dB over log frequency. Only the common range of the selected series and the target, if present.</p>",
        ),
    ]
    if result.mode == "offset" and result.level is not None:
        out.append(
            "<p>"
            + t("Zielversatz ", "Target offset ")
            + num(result.level, en)
            + " dB</p>"
        )
    if side.threshold is not None:
        items = [
            t("Grenze aus Wiederholung ", "Repeat threshold ")
            + num(side.threshold, en, False)
            + " dB"
        ]
        items.extend(
            word(k, en) + " " + num(v, en) + " dB" for k, v in side.means.items()
        )
        out.append("<p>" + " · ".join(items) + "</p>")
    out.append(
        "<div><table><thead><tr>"
        + "".join(f"<th>{h}</th>" for h in headings[:-1])
        + "</tr></thead><tbody>"
    )
    for r in side.seats:
        cols = [
            escape(seat(r.name)),
            *(
                num((r.error or {}).get(k), en, k == "delta")
                for k in ("vorher", "nachher", "delta")
            ),
            num(r.pair.mean if r.pair else None, en),
        ]
        out.append("<tr>" + "".join(f"<td>{v}</td>" for v in cols) + "</tr>")
    return "".join(out) + "</tbody></table></div></details>"


def render(result, en, stop):
    def t(de, english):
        return english if en else de

    def val(n, signed=True):
        return num(n, en, signed, digits=1)

    title = t("Meine Plätze im Vergleich", "My seats compared")
    badge = (
        t("Künstliche Daten", "Synthetic data")
        if result.synthetic
        else t("REW-Texte", "REW text")
    )
    out = [
        f'<!doctype html><html lang="{t("de", "en")}"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{title}</title><style>{STYLE}</style><main>",
        f"<header>ROOMEQ-COMPARE 0.4.0 &nbsp; / &nbsp; {badge}</header><h1>{title}</h1>",
        t(
            "<p>Nur die Messkurve. Weniger Zielfehler ist besser. Alle Werte in dB, ohne Pegelausgleich.</p>",
            "<p>Response only. Less target error is better. All values in dB, without level matching.</p>",
        ),
    ]
    counts = (
        t("Dateien offen", "Files unresolved"),
        t("Bewusst ausgelassen", "Explicitly skipped"),
    )
    if result.unknown or result.skipped:
        out.append(
            f"<p><b>{counts[0]} {len(result.unknown)} · {counts[1]} {len(result.skipped)}</b></p>"
        )
    if not result.sides:
        out.append(
            t(
                "<p>Keine Paare. Platz, Kanal und Messphase zuordnen.</p>",
                "<p>No pairs. Assign seats, channels and phases.</p>",
            )
        )
    if result.implicit:
        info = t(
            "SPL(dB) wie exportiert, ohne eigene Referenzzeile in mindestens einer Messung.",
            "SPL(dB) as exported. At least one measurement has no separate reference field.",
        )
        info += (
            t(
                " Gleicher Bezug vom Nutzer bestätigt.",
                " Matching reference confirmed by the user.",
            )
            if result.confirmed and not result.synthetic
            else (
                t(" Beispielaufbau.", " Example setup.")
                if result.synthetic and result.confirmed
                else t(
                    " Gleicher Bezug unbestätigt.", " Matching reference unconfirmed."
                )
            )
        )
        out.append(f"<p>{info}</p>")
    else:
        out.append(
            t(
                "<p>Messpegel nach SPL-Angaben im Dateikopf.</p>",
                "<p>Levels from SPL entries in the measurement headers.</p>",
            )
        )
    if result.mode == "offset" and result.level is not None:
        out.append(
            "<p><b>"
            + t(
                "Hauskurve auf flacher Basis · gewählter Zuschlag ",
                "House curve on a flat baseline · selected addition ",
            )
            + val(result.level)
            + t(
                " dB aus dem gemeinsamen REW-Zielpegel. Nur das Ziel wurde verschoben.",
                " dB from the common REW target level. Only the target was shifted.",
            )
            + "</b></p>"
        )
    elif result.relative and result.mode == "absolute":
        out.append(
            t(
                "<p>Auswahl · Zielwerte unverändert als absolute dB.</p>",
                "<p>Selected · unshifted target as absolute dB.</p>",
            )
        )
    elif result.relative:
        out.append(
            t(
                "<p>Mögliche Hauskurve. Kein automatischer Versatz.</p>",
                "<p>Possible house curve. No automatic offset.</p>",
            )
        )
    graphs = []
    for side in result.sides:
        out.append(
            f"<section><h2>{escape(summary(side, en))}</h2><aside><p>{escape(why(side.reason, en))}"
        )
        if side.band:
            lo, hi = side.band
            out.append(
                " · " + frequency(lo, en) + t(" bis ", " to ") + frequency(hi, en)
            )
        if side.threshold is not None:
            out.append(
                t(" · Grenze aus Wiederholung ", " · Repeat threshold ")
                + val(side.threshold, False)
                + " dB."
            )
            if side.means:
                out.append(
                    " &nbsp; "
                    + " · ".join(
                        word(k, en) + " " + val(v) for k, v in side.means.items()
                    )
                )
        headings = [
            t("Platz", "Seat"),
            t("Fehler vorher", "Error before"),
            t("Fehler nachher", "Error after"),
            t("Δ Fehler", "Δ Error"),
            t("Δ Pegel¹", "Δ Level¹"),
            t("Befund", "Finding"),
        ]
        out.append(
            "</p></aside><div><table><thead><tr>"
            + "".join(f"<th>{h}</th>" for h in headings)
            + "</tr></thead><tbody>"
        )
        for r in side.seats:
            aktiv(stop)
            error = r.error or {}
            name = escape(seat(r.name))
            label = word(result.labels.get(r.name, ""), en)
            reason = (
                word(r.direction, en)
                if r.direction
                else why(r.reason or side.reason, en)
            )
            loss = r.name in side.worst and side.loss > 0
            out.append('<tr class="loss">' if loss else "<tr>")
            out.append(f"<td><b>{name}</b><small>{label}</small></td>")
            for k in ("vorher", "nachher", "delta"):
                out.append("<td>" + val(error.get(k), k == "delta") + "</td>")
            pair = r.pair
            level = val(pair.mean) if pair else "—"
            if pair:
                if pair.hint:
                    reason += t(" · Pegel prüfen", " · Check level")
                x, y = pair.before.x, pair.delta
                idx = max(range(len(y)), key=lambda i: abs(y[i]))
                hz = val(x[idx], False)
                text = f"{r.channel} · {name} · " + t(
                    "Größte Pegeldifferenz ", "Largest level shift "
                )
                text += val(y[idx]) + " dB " + t("bei ", "at ") + hz + " Hz"
                caption = t(
                    "Gepunktet vorher, gestrichelt nachher.",
                    "Dotted before, dashed after.",
                )
                graph = _plot(
                    ((x, pair.before.y), (x, pair.after.y)), t("Pegel", "Level"), False
                )
                graphs.append(
                    f"<details><summary>{text}</summary><p>{caption}</p>{graph}</details>"
                )
            out.append(f"<td>{level}</td><td>{escape(reason)}</td></tr>")
        out.append("</tbody></table></div>")
        out.append(calculation(side, result, en, headings))
        out.append("</section>")
    out.append(
        t(
            "<p>¹ Nachher minus Vorher im Band 500–2000 Hz. Ein Strich bedeutet fehlende Daten oder unzureichende Abdeckung. Die Pegeländerung allein sagt nichts über eine Verbesserung aus.</p>",
            "<p>¹ After minus before across 500–2000 Hz. A dash means missing data or insufficient coverage. A level shift alone does not establish an improvement.</p>",
        )
    )
    out.append(
        t(
            "<p>Zielfehler als quadratischer Mittelwert über das gemeinsame logarithmische Raster. Nur zugeordnete Plätze. Kein Gesamturteil, kein Nachweis der Messkette.</p>",
            "<p>Root mean square error across the common logarithmic grid. Assigned seats only. No overall verdict or verification of the measurement chain.</p>",
        )
    )
    if graphs:
        out.append(
            "<h3>"
            + t("Messkurven und Pegeländerung", "Responses and level shift")
            + "</h3>"
        )
        out.extend(graphs)
    out.append("</main></html>")
    return "".join(out)


def save(batch, result, folder, en, stop):
    verify(batch, stop)
    raw = render(result, en, stop).encode("utf8")
    base = lokal(Path(folder).absolute())
    if base.is_relative_to(batch.folder):
        raise ValueError("Separate output folder required")
    base.mkdir(exist_ok=True, parents=True)
    final = lokal(base / ("Seats-" + uuid.uuid4().hex))
    with tempfile.TemporaryDirectory(dir=base) as temp:
        stage = lokal(Path(temp) / "Report")
        stage.mkdir()
        dest = stage / "RoomEQ-Compare.html"
        with dest.open("xb") as f:
            f.write(raw)
        if lokal(dest).read_bytes() != raw:
            raise ValueError("Report changed")
        verify(batch, stop)
        stage.rename(final)
    return final / dest.name, hashlib.sha256(raw).hexdigest()
