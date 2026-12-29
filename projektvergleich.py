"""Synthetic stereo only. Reuse the normal three-run and per-seat calculation."""

import hashlib
import math
import os
import re
import tempfile
import uuid
from html import escape
from pathlib import Path

import auswerten as ausgabe
import endergebnis as ende
import ergebnisblatt as html
import farben
import nachmessung as nm
import roomprojekt as rp
import seiten
from lokalpfad import lokal

DATA = "Platz, Kanal oder Werte fehlen. / Missing seat, channel or values."
SOURCE = "Die Ergebnisse gehören zu verschiedenen Ständen. / Inconsistent project versions."
FILTER = "Filter und Rechenweg passen nicht zusammen. / Filter result mismatch."
HZ = list(range(1, 2001))


def _need(ok, msg=DATA):
    if not ok:
        raise ValueError(msg)


def _number(x):
    return type(x) in (int, float) and -500 <= x <= 500 and math.isfinite(x)


def _curve(data):
    _need(isinstance(data, list) and len(data) == len(HZ) and all(map(_number, data)))
    return data


def _rows(data, places):
    _need(isinstance(data, dict) and set(data) == set(places))
    for pair in data.values():
        _need(isinstance(pair, dict) and set(pair) == {"L", "R"})
        for values in pair.values():
            _curve(values)


def _match(project):
    player = project.read("player")
    filt = project.read("filter")
    layout = project.read("plan")
    for doc in [layout, filt, player]:
        _need(
            type(doc.get("version")) is int
            and doc["version"] == 1
            and doc.get("synthetisch") is True
            and doc.get("freigabe") is False,
            SOURCE,
        )
    _need(
        player.get("filter") == project.ref("filter")
        and player.get("plan") == filt.get("plan") == project.ref("plan"),
        SOURCE,
    )
    places = filt.get("plaetze")
    _need(
        isinstance(places, list)
        and 2 <= len(places) <= 14
        and all(isinstance(x, str) and re.fullmatch(r"P(?!00)[0-9]{2}", x) for x in places)
        and len(set(places)) == len(places)
        and places == layout.get("plaetze")
        and layout.get("kanaele") == ["L", "R"]
        and filt.get("hauptplatz") == layout.get("hauptplatz")
        and layout.get("hauptplatz") in places
    )
    _need(
        filt.get("rate") == 48000
        and filt.get("raster") == [1, 2000, 1]
        and _number(filt.get("ziel"))
    )
    _rows(filt.get("eingang"), places)
    _rows(player.get("wiederholung"), places)
    for pos in places:
        for c in "LR":
            before = filt["eingang"][pos][c]
            again = player["wiederholung"][pos][c]
            _need(
                all(abs(a - b - 0.03) < 1e-8 for a, b in zip(again, before)),
                "Wiederholung passt nicht zur Rechenprobe. / Synthetic repeat mismatch.",
            )
    _need(
        isinstance(filt.get("wege"), dict)
        and isinstance(player.get("wege"), dict)
        and set(filt["wege"]) == set(player["wege"])
        and set(filt["wege"]) in ({"A"}, {"A", "B"}),
        FILTER,
    )
    return filt, player


def _check_way(name, expected, actual, base):
    _need(isinstance(expected, dict) and isinstance(actual, dict), FILTER)
    stages = expected.get("filter")
    _need(isinstance(stages, list) and len(stages) <= 40 and (name == "B" or stages), FILTER)
    routes = []
    for row in stages:
        _need(isinstance(row, list) and len(row) == 5, FILTER)
        c, num, hz, gain, q = row
        _need(
            c in ("L", "R")
            and type(num) is int
            and 0 < num <= 999
            and all(map(_number, (hz, gain, q)))
            and 20 <= hz <= 200
            and -60 <= gain <= 0
            and 0.1 <= q <= 100,
            FILTER,
        )
        routes.append([c, f"{c}{num}"])
    if routes:
        rp.check_routes(routes, actual.get("benutzt"))
    else:
        _need(actual.get("benutzt") == [], FILTER)
    _rows(actual.get("nachher"), base)
    _need(
        isinstance(expected.get("wirkung"), dict) and set(expected["wirkung"]) == {"L", "R"}, FILTER
    )
    _need(_number(actual.get("abweichung")) and 0 <= actual["abweichung"] <= 1e-6, FILTER)
    for c in "LR":
        effect = _curve(expected["wirkung"][c])
        for pos in base:
            after = actual["nachher"][pos][c]
            _need(
                all(abs(b - a - d) <= 1e-6 for a, b, d in zip(base[pos][c], after, effect)), FILTER
            )


def _run(name, settings, filt, player, dest):
    series = {s: {} for s in nm.PHASEN}
    variant = player["wege"][name]
    _check_way(name, filt["wege"][name], variant, filt["eingang"])
    entries = {
        "vorher": filt["eingang"],
        "wiederholung": player["wiederholung"],
        "nachher": variant["nachher"],
    }
    setup = dict.fromkeys(seiten.METADATEN, "Simulation")
    setup.update(
        weg="Künstlich",
        fenster="Vollständig",
        sampling="48000 Hz",
        bezug="Rechenbezug",
        kalibrierung="Künstlich",
    )
    for phase, rows in entries.items():
        for pos, pair in rows.items():
            for c, curve in pair.items():
                key = f"Simulation-{phase}-{pos}-{c}"
                # No recording exists. The uniqueness token identifies a calculated row,
                # including its role. It is never submitted as evidence for real data.
                token = nm.sha(nm.bytes_von([key, curve]))
                series[phase][pos, c] = {
                    "id": key,
                    "impuls": token,
                    "hz": HZ,
                    "db": curve,
                    "aufbau": setup,
                    "zustand": "Simulation",
                    "profil": name if phase == "nachher" else "Ohne EQ",
                }
    checksum = nm.schreiben(settings, series, dest, simulation=True)
    _need("Rechenprobe" in ausgabe.bericht(dest, checksum))
    result = {}
    for channel in "LR":
        folder = dest / channel
        plan, a, b = ende.messen(folder)
        verdict, reason, groups, stats = ende.auswerten(plan, a, b, folder)
        result[channel] = {
            "urteil": verdict,
            "grund": reason,
            "haupt": groups["Hauptplatz"]["delta"],
            "nah": groups["nah"]["delta"],
            "verlust": stats["groesste_aenderung"],
            "ort": stats["unguenstigste"][0],
            "plaetze": stats["plaetze"],
        }
    return result


def auswerten(project):
    filt, player = _match(project)
    main = filt["hauptplatz"]
    seats = {
        x: {"position": x, "rolle": "Hauptplatz" if x == main else "nah"} for x in filt["plaetze"]
    }
    # Synthetic roles only. No claim about physical proximity, window or corridor.
    aim = [20 * 10 ** (j / 48) for j in range(49)]
    settings = {
        "synthetisch": True,
        "wertbar": True,
        "orte": seats,
        "kanaltest": {"L": "Fenster", "R": "Flur"},
        "hz": aim,
        "ziel": [filt["ziel"]] * len(aim),
    }
    with tempfile.TemporaryDirectory() as temp:
        results = {
            k: _run(k, settings, filt, player, Path(temp) / k) for k in sorted(player["wege"])
        }
    data = {
        "version": 1,
        "synthetisch": True,
        "freigabe": False,
        "hauptplatz": main,
        "player": project.ref("player"),
        "filter": project.ref("filter"),
        "plan": project.ref("plan"),
        "wege": results,
    }
    if project.available("vergleich") and project.read("vergleich") == data:
        return project
    q = project.write("vergleich", data, ("plan", "filter", "player"))
    _need(q.read("vergleich") == data, SOURCE)
    return q


def _document(project, doc, en):
    def tr(de, english):
        return english if en else de

    def number(value, sign=True):
        _need(_number(value))
        value = 0 if abs(value) < 0.0005 else value
        text = f"{value:+.3f}" if sign and value != 0 else f"{value:.3f}"
        return text if en else text.replace(".", ",")

    main = doc["hauptplatz"]
    title = tr("Was ändert sich an den Plätzen?", "What changes at each seat?")
    labels = {
        "besser": tr("besser", "better"),
        "schlechter": tr("schlechter", "worse"),
        ende.OFFEN: tr("nicht entscheidbar", "inconclusive"),
    }
    css = (
        html.farbenliste(farben.DARK)
        + html.CSS
        + "@media print{"
        + html.farbenliste(farben.PAPER)
        + "}"
    )
    out = [
        f'<!doctype html><html lang="{tr("de", "en")}"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
        f"<title>RoomEQ-Compare · {title}</title><style>{css}</style></head><body>",
        f"<header>4. RoomEQ-Compare · {escape(project.label)}</header><h1>{title}</h1>",
        "<strong>"
        + tr("SYNTHETISCH · Rechenprobe", "SYNTHETIC · Calculation exercise")
        + "</strong>",
        "<p>"
        + tr(
            "Keine Aufnahme. Kontrollmessung und Hörurteil fehlen. Die Rechnung prüft nur die gezeigten Plätze.",
            "No recording. Follow-up measurements and listening verdicts are missing. Results cover only the seats shown.",
        )
        + "</p>",
        "<p>"
        + tr(
            "★ Hauptplatz · Alle anderen Plätze zählen in der Übung als nahe Plätze. "
            "Ein Minus bedeutet weniger Zielfehler. Die Rechengrenze beträgt 0,1 dB.",
            "★ Main seat · All other seats are treated as nearby for this exercise. "
            "A negative change means less target error. The calculation threshold is 0.1 dB.",
        )
        + "</p>",
    ]
    for name, pair in doc["wege"].items():
        _need(name in ("A", "B"))
        out.append(
            "<h2>"
            + tr("Variante ", "Variant ")
            + name
            + tr(" im Vergleich zum Ausgangszustand", " vs no EQ")
            + "</h2><main>"
        )
        for channel, side in [("L", tr("Links", "Left")), ("R", tr("Rechts", "Right"))]:
            result = pair[channel]
            verdict = result["urteil"]
            reason = result["grund"]
            message = html.GRUND[reason] if en else reason
            worst = result["verlust"]
            if worst >= 0.1:
                action = tr(
                    "Diesen Platz vor einer Entscheidung getrennt prüfen.",
                    "Check this seat separately before deciding.",
                )
            elif verdict == "besser":
                action = tr(
                    "Die Verbesserung am echten Aufbau nachprüfen.",
                    "Verify the predicted improvement in the room.",
                )
            else:
                action = tr(
                    "Aus dieser Rechnung ergibt sich keine Empfehlung für eine Änderung.",
                    "This calculation does not support a change.",
                )
            at = escape(result["ort"])
            out += [
                f"<section><h2>{side} · {labels[verdict]}</h2><p>{escape(message)}</p>",
                "<p>"
                + tr("Hauptplatz", "Main seat")
                + f" {escape(main)} · {number(result['haupt'])} dB<br>"
                + tr("Ungünstigster Wert", "Least favourable change")
                + f" {at} · {number(worst)} dB</p>",
                f"<p><b>{action}</b></p>",
            ]
            rows = [
                [
                    row["platz"] + (" ★" if row["platz"] == main else ""),
                    number(row["vorher"], False),
                    number(row["nachher"], False),
                    number(row["delta"]),
                ]
                for row in result["plaetze"]
            ]
            out += [
                html.tabelle(
                    [tr("Platz", "Seat"), tr("Vorher", "Before"), tr("Nachher", "After"), "Δ dB"],
                    rows,
                ),
                "</section>",
            ]
        out.append("</main>")
    out.append(
        "<footer>"
        + tr(
            "Zielfehler in dB von 20 bis 200 Hz. Die künstliche Wiederholung hat einen festen Versatz von 0,03 dB. "
            "In FilterCheck gilt eine andere Rechenregel. Vergleiche die Änderungen innerhalb eines Berichts. "
            "Abklingen, Gruppenlaufzeit und Klirr bleiben offen. Keine Gerätefreigabe.",
            "Target error in dB from 20 to 200 Hz. The synthetic repeat has a fixed 0.03 dB offset. "
            "FilterCheck uses a different calculation. Compare changes within one report. "
            "Decay, group delay and distortion remain open. No equipment approval.",
        )
        + "<br>SHA-256 · "
        + project.ref("vergleich")
        + "</footer></body></html>"
    )
    return "\n".join(out) + "\n"


def sichern(project, folder, en=False):
    doc = project.read("vergleich")
    _need(
        doc.get("synthetisch") is True
        and doc.get("freigabe") is False
        and all(doc.get(k) == project.ref(k) for k in ("plan", "filter", "player")),
        SOURCE,
    )
    raw = _document(project, doc, en).encode()
    dest = lokal(Path(folder).absolute())
    dest.mkdir(parents=True, exist_ok=True)
    report = lokal(dest / uuid.uuid4().hex)
    report.mkdir()
    path = lokal(report / "RoomEQ-Compare.html")
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    _need(lokal(path).read_bytes() == raw and rp.open_project(project.key) == project, SOURCE)
    return path, hashlib.sha256(raw).hexdigest()
