"""Zusatzanzeige für Paare linearer, ungeglätteter L/R-Exporte. Kein Messurteil."""
import argparse
import hashlib
import json
import math
from pathlib import Path

GRENZEN = (20, 40, 80, 160, 300, 600, 1200, 2400, 4800, 9600, 19200)
METADATEN = ("weg", "pegel", "kalibrierung", "ausrichtung", "kapsel_cm", "tuer",
             "sampling", "sweep", "fenster", "bezug", "balance", "stopfen",
             "hochpass", "sub", "desk", "wall", "hoehen", "bass", "phasenkorrektur")


def pruefe(ok, text):
    if not ok:
        raise ValueError(text)


def eindeutig(items):
    d = dict(items)
    pruefe(len(d) == len(items), "Doppelter Eintrag")
    return d


def lade(p, h):
    pruefe(p.is_file() and not p.is_symlink() and p.stat().st_size < 32_000_000, "Datei fehlt")
    b = p.read_bytes()
    pruefe(hashlib.sha256(b).hexdigest() == h, "Prüfsumme weicht ab")
    return json.loads(b, object_pairs_hook=eindeutig)


def messhinweise(plan, en=False):
    lines = []
    if "pruefart" in plan:
        import pruefart
        lines.extend(pruefart.zeilen(plan["pruefart"], en))
    if plan.get("zeit_offen"):
        phasen = {"vorher":"before", "wiederholung":"repeat", "nachher":"after"}
        labels = [v if en else k for k, v in phasen.items() if k in plan["zeit_offen"]]
        praefix = ("Timing unverified, magnitude response only" if en else
                   "Zeitbezug nicht belegt, nur Pegelverlauf verglichen")
        lines.append(praefix + " · " + ", ".join(labels))
    if plan.get("kef_offen"):
        prefix = ("KEF settings not automatically verified (setup confirmed manually)" if en
                  else "KEF nicht automatisch belegt (Aufbau von Hand bestätigt)")
        lines.append(prefix + " · " + ", ".join(plan["kef_offen"]))
    if plan.get("qc_hinweise"):
        prefix = "Expected QC warnings, review the log" if en else "Erwartete Warnungen, Protokoll prüfen"
        lines.append(prefix + " · " + ", ".join(plan["qc_hinweise"]))
    return lines


def belegt(x):
    return (isinstance(x, str) and x.isprintable() and x.strip() == x and
            x.casefold() not in ("", "?", "offen", "unklar", "unbekannt", "-", "n/a"))


def werte(hz, l, r):
    pruefe(len(hz) == len(l) == len(r) and len(hz) >= 2, "Unvollständige Kurve")
    for z in (hz, l, r):
        pruefe(all(type(x) in (float, int) and math.isfinite(x) for x in z), "Ungültige Zahl")
    step = hz[1] - hz[0]
    pruefe(step > 0 and hz[0] >= 0 and all(
        math.isclose(b-a, step, rel_tol=1e-6) for a,b in zip(hz,hz[1:])), "Raster")
    aus = {}
    for a,b in zip(GRENZEN,GRENZEN[1:]):
        d = [x-y for f,x,y in zip(hz,l,r) if a <= f < b]
        val = None
        if hz[0] <= a and hz[-1]+step >= b and len(d) >= 2:
            val = math.fsum(d)/len(d), math.hypot(*d)/math.sqrt(len(d))
            pruefe(all(math.isfinite(x) for x in val), "Überlauf")
        aus[(a,b)] = val
    return aus


def blatt(path, digest):
    plan = lade(path/"Paar.json", digest)
    pruefe(plan["kanaltest"] == {"L":"Fenster","R":"Flur"}, "Kanaltest fehlt")
    pruefe(type(plan["synthetisch"]) is bool and belegt(plan["ort"]), "Ort oder Herkunft")
    pruefe("vorher" in plan["paare"] and plan["paare"].keys() <=
           {"vorher","wiederholung","nachher"}, "Unbekannte Phase")
    aus, quellen = {}, set()
    meta = hz = neutral = None
    for phase in ("vorher","wiederholung","nachher"):
        if phase not in plan["paare"]:
            continue
        paar = []
        for ch in "LR":
            z = lade(path/f"{phase}-{ch}.json", plan["paare"][phase][ch])
            pruefe(z["kanal"] == ch and z["phase"] == phase and z["ort"] == plan["ort"]
                   and z["synthetisch"] is plan["synthetisch"], "Zuordnung oder Herkunft")
            pruefe(z["gueltig"] is True and z["glaettung"] == "None" and z["einheit"] == "SPL",
                   "Gültigkeit, Glättung oder Pegel")
            pruefe(belegt(z["id"]) and z["id"] not in quellen, "Messkennung")
            quellen.add(z["id"])
            pruefe(all(belegt(z["aufbau"].get(k)) for k in METADATEN), "Aufbau offen")
            pruefe(set(z["profil"]) == {"L","R"} and all(belegt(p) for p in z["profil"].values()),
                   "Profil offen")
            if meta is None:
                meta, hz, neutral = z["aufbau"], z["hz"], z["profil"]
            pruefe(z["aufbau"] == meta and z["hz"] == hz, "Aufbau oder Raster abweichend")
            pruefe(phase == "nachher" or z["profil"] == neutral, "Ausgangsprofil abweichend")
            paar.append(z)
        pruefe(paar[0]["profil"] == paar[1]["profil"], "Uneinheitlicher Profilstand")
        aus[phase] = werte(hz,paar[0]["db"],paar[1]["db"])
    s = [("SYNTHETISCH · " if plan["synthetisch"] else "") + plan["ort"]+" · L minus R in dB",
         "Positiv bedeutet links lauter. Abstand ist der RMS der Differenz.",
         "Band Hz       vorher Δ / RMS      Wiederholung        nachher        Änderung RMS"]
    if plan.get("herkunft_aus_plan"):
        s.insert(1, "Herkunft aus dem Plan, nicht im Manifest vermerkt")
    s[1:1] = messhinweise(plan)
    for band,v in aus["vorher"].items():
        a,b = band
        if a in (20,300):
            s.append("Unter 300 Hz" if a==20 else "Ab 300 Hz")
        feld = f"{a:5}–{b:<5}"
        for phase in ("vorher","wiederholung","nachher"):
            x = aus.get(phase,{}).get(band)
            feld += f" {x[0]:+7.3f} / {x[1]:6.3f}" if x else "             offen"
        if v and "nachher" in aus:
            delta = aus["nachher"][band][1]-v[1]
            feld += f" {delta:+7.3f} " + ("näher" if delta < -.0005 else
                                          "weiter auseinander" if delta > .0005 else "gleich gerundet")
        s.append(feld)
    if "wiederholung" not in aus:
        s.append("Keine Wiederholung. Belastbarkeit offen.")
    s.append("Hörbarkeit unklar. Nur Anzeige ohne Einfluss auf das Urteil.")
    return "\n".join(s)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ordner", type=Path)
    p.add_argument("index_sha256")
    a = p.parse_args()
    try:
        print(blatt(a.ordner, a.index_sha256))
    except (ValueError, KeyError, TypeError, OSError, OverflowError, AttributeError) as exc:
        p.exit(2, f"Links/rechts offen · {exc}\n")
