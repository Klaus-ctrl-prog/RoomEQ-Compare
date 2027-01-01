"""Read-only, self-contained HTML. User text is escaped and never treated as markup."""
from html import escape
import endergebnis as ende
import seiten
import farben

GRUND = {
    "Zulassung für diese Auswertung fehlt.": "Assessment not approved.",
    "Ein Platz verliert mehr als 1,5 dB.": "One seat loses more than 1.5 dB.",
    "Der Fehler im Nahmittel steigt.": "Average error at nearby seats increased.",
    "Der Hauptplatz wird schlechter.": "Error increased at the main seat.",
    "Die Streuung übersteigt die Schadensgrenze.": "Repeat variation exceeds the loss limit.",
    "Hauptplatz und Nahmittel gewinnen.": "The main seat and the nearby average improved.",
    "Die Änderungen der Mittelwerte liegen unter der Grenze.": "Group changes are below the threshold.",
    "Die Gruppen zeigen keinen gemeinsamen Vorteil.": "No consistent advantage across groups.",
    "Die unveränderte Wiederholungsmessung fehlt oder passt nicht.": "Missing or inconsistent repeat.",
}

CSS = """
*{box-sizing:border-box}body{margin:0 auto;padding:3vw;max-width:1000px;background:var(--base);
color:var(--text);font:16px/1.48 'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}
h1{font-size:2rem;letter-spacing:-.03em;margin:6px 0}h2{font-size:1.18rem;margin:.3em 0}
header,footer{color:var(--muted)}header{border-bottom:2px solid var(--main);padding-bottom:.8rem}
strong{display:inline-block;background:var(--main);color:var(--ink);padding:.22rem .65rem;border-radius:.3rem}
section,details{margin-top:1rem;padding:1rem;border-radius:12px;background:var(--field);break-inside:avoid}
section{border-top:4px solid var(--left)}section+section{border-top-color:var(--right)}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,385px),1fr));gap:1rem}
div{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right}td,th{padding:6px 4px;
border-bottom:1px solid var(--edge)}td:first-child,th:first-child{text-align:left}
small,footer{display:block;font-size:.86rem;margin:1em 0;overflow-wrap:anywhere}summary{cursor:pointer}
summary:focus-visible{outline:2px solid var(--focus)}p{margin:.6rem 0}
@media print{body{font-size:10pt;padding:0}main{display:block}section,.bandstart{break-inside:avoid}
section,details{padding:.25rem}summary{font-weight:bold}footer{font-size:8pt}}
"""


def farbenliste(p):
    return ":root{" + "".join(f"--{k}:{v};" for k, v in p.items() if v.startswith("#")) + "}"


def tabelle(kopf, zeilen):
    def zeile(tag, werte):
        return "<tr>" + "".join(f"<{tag}>{escape(str(w))}</{tag}>" for w in werte) + "</tr>"
    return ("<div><table><thead>" + zeile("th", kopf) + "</thead><tbody>" +
            "".join(zeile("td", werte) for werte in zeilen) + "</tbody></table></div>")


def seite(ordner, index, h, en):
    def t(de, english):
        return english if en else de

    def zahl(x, vorzeichen=False):
        a = f"{x:+.3f}" if vorzeichen else f"{x:.3f}"
        return a if en else a.replace(".", ",")

    synthetisch = index["synthetisch"]
    art = (t("SYNTHETISCH · Nur Rechenprobe", "SYNTHETIC · Practice only") if synthetisch else
           t("Nachmessung", "Follow-up measurement"))
    titel = t("Vorher und nachher", "Before and after")
    out = ['<!doctype html><html lang="' + t("de", "en") + '"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">',
           "<title>RoomEQ-Compare · " + art + "</title><style>" + farbenliste(farben.DARK) + CSS +
           "@media print{" + farbenliste(farben.PAPER) + "}</style></head><body>",
           "<header>RoomEQ-Compare &nbsp; / &nbsp; 0.4.0</header><h1>" + titel + "</h1>",
           "<strong>" + art + "</strong>"]
    for line in seiten.messhinweise(index, en):
        if "pruefart" in index and line.startswith(("Selbst geprüft", "Unabhängig bestätigt",
                                                   "Self-checked", "Independently confirmed")):
            out.append('<h2 style="overflow-wrap:anywhere">' + escape(line) + "</h2>")
        else:
            out.append("<p>" + escape(line) + "</p>")
    if index.get("herkunft_aus_plan"):
        out.append("<p>" + t("Herkunft aus dem Plan, nicht im Manifest vermerkt",
                            "Origin declared in the plan, not recorded in the manifest") + "</p>")
    out.append("<p>" + t("Zielfehler in dB. Δ = Nachher minus Vorher. Ein Minus bedeutet weniger Fehler.",
                        "Target error in dB. Δ = After minus Before. A negative value means less error.") + "</p>")
    if synthetisch:
        out.append("<p>" + t("Die Grenze von 0,100 dB gilt für die Rechenprobe. Die Hörbarkeit bleibt offen.",
                            "The 0.100 dB threshold is a rule for this example. Audibility is unknown.") + "</p>")
    out.append("<main>")
    rollen = {"Hauptplatz":t("Hauptplatz","Main"), "nah":t("Nahe Plätze","Nearby"),
              "fern":t("Ferne Plätze","Distant")}
    klartext = {
        "Hauptplatz und Nahmittel gewinnen.": "Der Fehler sinkt am Hauptplatz und im Mittel der nahen Plätze.",
        "Der Fehler im Nahmittel steigt.": "An den nahen Plätzen steigt der Fehler im Mittel.",
    }
    for ch in "LR":
        p = ordner / ch
        plan, a, b = ende.messen(p)
        urteil, grund, werte, v = ende.auswerten(plan, a, b, p)
        u = {"besser":"Better", "schlechter":"Worse", ende.OFFEN:"Inconclusive"}[urteil] if en else urteil
        name = t("Links", "Left") if ch == "L" else t("Rechts", "Right")
        out.append(f"<section><h2>{name} · {u}</h2><p>{escape(GRUND[grund] if en else klartext.get(grund, grund))}</p>")
        threshold = zahl(v["schwelle"]) + " dB" if v["schwelle"] is not None else t("offen", "unknown")
        out.append("<small>" + f"{v['band'][0]:g}–{v['band'][1]:g} Hz · " +
                   t("Grenze ", "Threshold ") + threshold + "</small>")
        rows = []
        def zeile(label, item):
            rows.append([label, zahl(item["vorher"]), zahl(item["nachher"]), zahl(item["delta"], True)])
        for gruppe in ende.GRUPPEN:
            if gruppe in werte:
                zeile(rollen[gruppe], werte[gruppe])
        for r in v["plaetze"]:
            zeile(r["platz"], r)
        out.append(tabelle([t("Ort", "Seat"), t("Vorher", "Before"), t("Nachher", "After"), "Δ dB"], rows))
        out.append("<small>" + t("Ungünstigste Änderung an ", "Least favourable change at ") +
                   escape(", ".join(v["unguenstigste"])) + " · " + zahl(v["groesste_aenderung"], True) +
                   " dB</small></section>")
    out.append('</main><article class="bandstart">')
    out.append("<h2>" + t("Abstand zwischen links und rechts", "Left and right difference") + "</h2>")
    out.append("<p>" + t("RMS in dB je Frequenzband. Ein Strich kennzeichnet fehlende Daten. "
                         "Diese Werte ändern das Urteil nicht.",
                         "RMS in dB per band. A dash indicates missing data. These values do not affect the verdict.") + "</p>")
    erste_tabelle = True
    for key, digest in sorted(index["ausgaben"].items()):
        if not key.startswith("Seiten/"):
            continue
        path = ordner / key
        paar = seiten.lade(path / "Paar.json", digest)
        data = {}
        for phase, sums in paar["paare"].items():
            l, r = (seiten.lade(path / f"{phase}-{ch}.json", sums[ch]) for ch in "LR")
            data[phase] = seiten.werte(l["hz"], l["db"], r["db"])
        rows = []
        for band in data["vorher"]:
            werte = [data.get(n, {}).get(band) for n in ("vorher", "wiederholung", "nachher")]
            if any(werte):
                rows.append(["%d–%d" % band] + [zahl(v[1]) if v else "–" for v in werte])
        out.append("<details open><summary>" + escape(paar["ort"]) + "</summary>")
        out.append(tabelle(["Hz", t("Vorher", "Before"), t("Wiederholung", "Repeat"), t("Nachher", "After")],
                           rows) if rows else "<p>" + t("Keine vollständigen Bänder.", "No complete bands.") + "</p>")
        out.append("</details>")
        if erste_tabelle:
            out.append("</article>")
            erste_tabelle = False
    if erste_tabelle:
        out.append("</article>")
    out.append("<footer>" + t("Hörbarkeit offen. Keine Freigabe für Filter oder Messung.",
                             "Audibility unknown. No approval for filters or measurement.") +
               "<br>Abschluss.json · SHA-256 " + escape(h) + "</footer></body></html>")
    return "\n".join(out)
