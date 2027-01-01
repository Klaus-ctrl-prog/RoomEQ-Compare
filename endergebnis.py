"""Ein Blatt pro Kanal aus separat gesicherten Exporten. Nur Lesezugriff."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from kontrollplatz import eindeutig, vergleichen
from seiten import messhinweise

GRUPPEN = ("Hauptplatz", "nah", "fern")
FELDER = ("glaettung", "fenster", "pegelbezug", "signalweg", "kanal")
OFFEN = "nicht entscheidbar"


def lesen(p, sha=None):
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 32 * 1024 * 1024:
        raise ValueError(f"{p.name} fehlt oder ist nicht als Export lesbar")
    raw = p.read_bytes()
    if sha is not None and hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"Prüfsumme für {p.name} stimmt nicht")
    obj = json.loads(raw, object_pairs_hook=eindeutig)
    if not isinstance(obj, dict):
        raise ValueError(f"Kein Datensatz in {p.name}")
    return obj


def text(v, feld):
    if (not isinstance(v, str) or not v.isprintable() or not v.strip()
            or v.strip() != v or v.casefold() in ("?", "-", "offen", "unbekannt", "n/a")):
        raise ValueError(f"{feld} fehlt oder ist unklar")
    return v


def messen(ordner):
    plan = lesen(ordner / "vergleich.json")
    seiten = []
    for phase in ("vorher", "nachher"):
        sha = text(plan[phase], f"Prüfsumme {phase}")
        seite = lesen(ordner / f"{phase}.json", sha)
        if seite["phase"] != phase:
            raise ValueError("Vorher und Nachher sind nicht richtig zugeordnet")
        seiten.append(seite)
    return plan, *seiten


def pruefen(plan, a, b):
    art = plan["art"]
    if art not in ("Messung", "Rechenprobe") or a["art"] != art or b["art"] != art:
        raise ValueError("Messung und Vorhersage sind nicht vergleichbar")
    if text(a["quelle"], "Quelle") == text(b["quelle"], "Quelle"):
        raise ValueError("Identische Quellenkennung für beide Zustände")
    for k in FELDER:
        if text(a[k], k) != text(b[k], k):
            raise ValueError(f"{k} weicht ab")
    if a["kanal"] == "L+R":
        if not all(x["gemeinsame_uhr"] is True for x in (a, b)):
            raise ValueError("Für L+R fehlt die gemeinsame Zeitbasis")
    elif a["kanal"] not in ("L", "R", "Einzelquelle"):
        raise ValueError("Kanalzuordnung ungeklärt")
    if a["hz"] != b["hz"] or a["ziel"] != b["ziel"]:
        raise ValueError("Frequenzraster oder Sollkurve weicht ab")
    for x in (a, b):
        if not isinstance(x["orte"], dict) or not isinstance(x["kurven"], dict):
            raise ValueError("Platzliste oder Kurven fehlen")
        if x["gueltig"] is not True:
            raise ValueError("Messung gestört oder ungeprüft")
        if x["kurven"].keys() != x["orte"].keys():
            raise ValueError("Kurven und Positionen unvollständig")
    if a["orte"] != b["orte"] or a["orte"] != plan["orte"]:
        raise ValueError("Positionen oder Rollen stimmen nicht mit dem Plan überein")
    gruppen = {g: [] for g in GRUPPEN}
    gesehen = set()
    for ort, eintrag in a["orte"].items():
        text(ort, "Ort")
        pos = text(eintrag["position"], "Position")
        if pos in gesehen or eintrag["rolle"] not in gruppen:
            raise ValueError("Position doppelt oder Rolle unbekannt")
        gesehen.add(pos)
        gruppen[eintrag["rolle"]].append(ort)
    if len(gruppen["Hauptplatz"]) != 1 or not gruppen['nah']:
        raise ValueError("Genau ein Hauptplatz und nahe Kontrollplätze nötig")
    return gruppen


def kurvenstreuung(a, r):
    """RMS vor der Ortsauswahl bilden, mit demselben Raster wie G1."""
    # Auch Ziel, Raster, Zahlen und Vollständigkeit der Wiederholung prüfen.
    vergleichen(r["hz"], r["ziel"], a["kurven"], r["kurven"])
    abstand = {}
    for ort, vorher in a["kurven"].items():
        diff = [x - y for x, y in zip(vorher, r["kurven"][ort])]
        skala = max(map(abs, diff))
        if not math.isfinite(skala):
            raise ValueError("Kurvendifferenz nicht endlich")
        if not skala:
            abstand[ort] = 0.0
            continue
        abstand[ort] = skala * math.sqrt(math.fsum((x / skala)**2 for x in diff) / len(diff))
    return max(abstand.items(), key=lambda item: item[1])


def grenze(ordner, plan, a, b):
    if plan["art"] == "Rechenprobe":
        return 0.1, "Rechengrenze für das Beispiel"
    try:
        sha = text(plan["wiederholung"], "Prüfsumme der Wiederholung")
        r = lesen(ordner / "wiederholung.json", sha)
        if (r.get("synthetisch", False) is not False or
                r["phase"] != "wiederholung" or r["quelle"] == b["quelle"]
                or text(a["zustand"], "Ausgangszustand") != text(r["zustand"], "Wiederholung")
                or not text(b["zustand"], "Zustand nachher")):
            raise ValueError("Wiederholung unklar")
        pruefen(plan, a, r)
        return wiederholgrenze(a, r)
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError):
        return None, "Die unveränderte Wiederholungsmessung fehlt oder passt nicht."


def wiederholgrenze(a, r):
    ort, streuung = kurvenstreuung(a, r)
    return max(0.1, streuung), f"Größte RMS-Abweichung der Wiederholung {ort} · {streuung:.3f} dB"


def richtung(d, t):
    return "besser" if d <= -t else "schlechter" if d >= t else "etwa gleich"


def auswerten(plan, a, b, ordner):
    gruppen = pruefen(plan, a, b)
    vergleichen(b["hz"], b["ziel"], b["kurven"], b["kurven"])
    v = vergleichen(a["hz"], a["ziel"], a["kurven"], b["kurven"])
    daten = {z["platz"]: z for z in v["plaetze"]}
    werte = {}
    for rolle, orte in gruppen.items():
        if orte:
            werte[rolle] = {
                k: math.fsum(daten[o][k] for o in orte) / len(orte)
                for k in ("vorher", "nachher", "delta")
            }
    t, beleg = grenze(ordner, plan, a, b)
    v["schwelle"] = t
    v["beleg"] = beleg
    v["satz"] = "Ohne passende Wiederholung lässt sich die Änderung nicht beurteilen."
    if t is None:
        return OFFEN, beleg, werte, v
    h, n = (werte[g]["delta"] for g in GRUPPEN[:2])
    f = werte["fern"]["delta"] if "fern" in werte else None
    x = v["groesste_aenderung"]
    satz = "Am Hauptplatz " + richtung(h, t)
    if x >= t:
        ort = v["unguenstigste"][0]
        rolle = a["orte"][ort]["rolle"]
        if rolle != "Hauptplatz":
            wo = "entfernten" if rolle == "fern" else "nahen"
            zusatz = "deutlich " if x > 1.5 else ""
            satz += f", an einem {wo} Platz {zusatz}schlechter"
    v["satz"] = satz + "."
    u, grund = gruppenurteil(plan.get("wertbar"), h, n, f, x, t)
    return u, grund, werte, v


def gruppenurteil(wertbar, h, n, f, x, t):
    """Apply the same decision after the source-specific checks."""
    if wertbar is not True:
        u, grund = OFFEN, "Zulassung für diese Auswertung fehlt."
    elif x > 1.5 and x >= t:
        u, grund = "schlechter", "Ein Platz verliert mehr als 1,5 dB."
    elif n >= t:
        u, grund = "schlechter", "Der Fehler im Nahmittel steigt."
    elif h >= t:
        u, grund = OFFEN, "Der Hauptplatz wird schlechter."
    elif t > 1.5:
        u, grund = OFFEN, "Die Streuung übersteigt die Schadensgrenze."
    elif h <= -t and n <= -t and (f is None or f < t):
        u = "besser"
        grund = "Hauptplatz und Nahmittel gewinnen."
    elif max(abs(h), abs(n), abs(f or 0.0)) < t:
        u, grund = OFFEN, "Die Änderungen der Mittelwerte liegen unter der Grenze."
    else:
        u, grund = OFFEN, "Die Gruppen zeigen keinen gemeinsamen Vorteil."
    return u, grund


def blatt(ordner):
    try:
        plan, a, b = messen(ordner)
        u, grund, werte, v = auswerten(plan, a, b, ordner)
        art = "Nachmessung" if plan["art"] == "Messung" else "SYNTHETISCH · Rechenprobe · keine Nachmessung"
        if plan.get("herkunft_aus_plan"):
            art += " · Herkunft aus dem Plan, nicht im Manifest vermerkt"
        t = v["schwelle"]
        z = [f"{art} · {a['kanal']} · {u}", v["satz"], grund,
             f"Spectrum · {a['hz'][0]:.2f} bis {a['hz'][-1]:.2f} Hz · Zielfehler in dB",
             "                 vorher   nachher   Änderung"]
        z[1:1] = messhinweise(plan)
        for g in GRUPPEN:
            if g not in werte:
                z.append("fern           entfernte Plätze nicht gemessen")
                continue
            w = werte[g]
            z.append(f"{g:14s} {w['vorher']:8.3f}  {w['nachher']:8.3f}  {w['delta']:+8.3f}")
        delta = v["groesste_aenderung"]
        z.append(f"Ungünstigste Änderung · {', '.join(v['unguenstigste'])} · {delta:+.3f} dB")
        n = sum(row["delta"] > 1e-8 for row in v["plaetze"])
        z.append(f"Fehler gestiegen an {n} von {len(v['plaetze'])} Plätzen.")
        if t is not None:
            k = sum(row["delta"] >= t for row in v["plaetze"])
            z.append(f"{v['beleg']} · Grenze {t:.3f} dB · ab dieser Grenze schlechter an {k}.")
        for key in ("Decay", "Spektrogramm", "Gruppenlaufzeit", "Pegelreserve",
                    "Klirr"):
            try:
                info = text(plan.get("zusatz", {}).get(key), key)
            except (ValueError, AttributeError):
                info = "offen"
            z.append(f"{key} · {info[:120]}")
        z += ["Hörbarkeit bleibt offen. Die Rechengrenze ist keine Hörschwelle.",
              "Zusatztexte aus dem Vergleichsplan, ohne Einfluss auf das Urteil.",
              "Kleinere Zielfehler sind günstiger. Keine Filter- oder Messfreigabe."]
        return "\n".join(z), 0
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        return (f"{OFFEN} · Messpaar oder Angaben prüfen · {exc}\n"
                "Hauptplatz, nah, fern und ungünstigster Platz bleiben offen."), 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("messordner", type=Path)
    ausgabe, code = blatt(parser.parse_args().messordner)
    print(ausgabe)
    sys.exit(code)
