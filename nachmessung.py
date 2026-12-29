"""Drei geprüfte REW-Archive in Messvergleich und Links/Rechts-Anzeige überführen."""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import tempfile
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from lokalpfad import lokal
import os
import seiten
import endergebnis as ende

PHASEN = ("vorher", "wiederholung", "nachher")


def ok(v, grund):
    if not v:
        raise ValueError(grund)


def bytes_von(x):
    return (json.dumps(x, allow_nan=False, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")) + "\n").encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def speichern(p, x):
    b = bytes_von(x)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("xb") as f:
        f.write(b)
    ok(p.read_bytes() == b, "Schreibfehler")
    return sha(b)


def auf_log(hz, y, raster):
    from bisect import bisect_left
    ok(hz[0] <= raster[0] and hz[-1] >= raster[-1], "Ziel außerhalb des Messbereichs")
    out = []
    for f in raster:
        i = bisect_left(hz, f)
        if hz[i] == f:
            out.append(y[i])
        else:
            t = (f - hz[i-1]) / (hz[i] - hz[i-1])
            out.append(y[i-1] + t * (y[i] - y[i-1]))
    return out


def herkunft(manifest, uebung, *, plan_status=None):
    """Check origin and the saved calibration. Return True for unlabelled Spatial sessions."""
    ok(type(uebung) is bool and isinstance(manifest, dict), "Herkunft fehlt")
    fehlt = "synthetisch" not in manifest
    if fehlt:
        ok(not uebung and plan_status is False, "Herkunft im Manifest fehlt")
    else:
        ok(manifest["synthetisch"] is uebung, "Archiv und Betriebsmodus widersprechen sich")
    lauf = manifest.get("run_id")
    ok(isinstance(lauf, str) and lauf.strip(), "Laufkennung fehlt")
    if uebung:
        return False
    ok(manifest.get("dry_run") is False, "Trockenlauf oder Modus unbekannt")
    ok(re.fullmatch("[a-f0-9]{32}", lauf), "Keine Spatial-Laufkennung")
    def markiert(v):
        if isinstance(v, dict):
            return (any(v.get(k) is not False for k in ("synthetisch", "synthetic", "dry_run", "simulation")
                        if k in v) or any(markiert(x) for x in v.values()))
        if isinstance(v, list):
            return any(map(markiert, v))
        return isinstance(v, str) and any(k in v.casefold() for k in
            ("synthetisch", "synthetic", "trockenlauf", "dry-run", "dry_run", "rechenprobe",
             "künstlich", "simuliert", "simulated", "übung ohne geräte"))
    ok(not markiert(manifest), "Künstliches Merkmal im Messarchiv")
    cal = manifest.get("mic_calibration")
    ok(isinstance(cal, dict) and cal.get("confirmed") is True and cal.get("mode") == "file",
       "Geladene Mikrofonkalibrierung fehlt")
    for key in ("sha256", "path_id", "input_id"):
        ok(isinstance(cal.get(key), str) and re.fullmatch("[0-9a-f]{64}", cal[key]),
           "Kalibriernachweis unvollständig")
    ok(type(cal.get("orientation_deg")) is int and cal["orientation_deg"] in (0, 90)
       and isinstance(cal.get("file"), str) and cal["file"].strip()
       and cal["file"].strip().casefold() != "no cal file"
       and not re.search(r"[\\/]", cal["file"]), "Kalibrierdatei oder Winkel ungültig")
    anzahl = 0
    for e in manifest["entries"]:
        if e.get("status") == "completed":
            anzahl += 1
            ok(e.get("detection_status") == "ok", "Messung nicht eindeutig erkannt")
            prov = e.get("rew_provenance")
            ok(isinstance(prov, dict) and type(prov.get("mic_orientation_deg")) is int
               and prov["mic_orientation_deg"] == cal["orientation_deg"], "Mikrofonwinkel widersprüchlich")
    ok(anzahl > 0, "Keine abgeschlossene Messung")
    return fehlt


def kalibrierung(cal, kette, meta):
    """Check archived fields without reading a local path supplied by a measurement."""
    from pathlib import PurePosixPath, PureWindowsPath
    import messkette as mic
    mic.validate(cal)
    key, path = mic._input(kette)
    typ = PureWindowsPath if PureWindowsPath(path).is_absolute() else PurePosixPath
    pfad = typ(path)
    wert = meta.get("micCalPath")
    ok(key == cal["input_id"] and mic._digest(path) == cal["path_id"] and
       pfad.is_absolute() and pfad.name == cal["file"] and isinstance(wert, str)
       and typ(wert) == pfad and ".." not in pfad.parts, "Mikrofonweg widerspricht dem Archiv")
    return {key: cal[key] for key in ("input_id", "path_id", "orientation_deg", "sha256")}


def qualitaet(e, review):
    """Use Spatial's decision, retaining a narrow list of displayable warnings."""
    ok(e.get("rew_write") == "ok" and e.get("metadata_findings") == [],
       "REW-Eintrag oder Metadaten offen")
    findings = e.get("qc_findings")
    ok(isinstance(findings, list) and findings, "Messqualität fehlt")
    warnungen = set()
    for x in findings:
        ok(isinstance(x, dict) and seiten.belegt(x.get("check")), "Unklare Qualitätsprüfung")
        check, severity = x["check"], x.get("severity")
        ok(not review(severity, check), "Messqualität offen")
        if severity != "ok":
            ok(severity == "warning" and check in ("clipping", "aba_drift"),
               "Unbekannte Warnung")
            warnungen.add(check)
    return sorted(warnungen)


class AufbauOffen(ValueError):
    """Missing automatic values may need an explicit, input-bound decision."""


def kef_pruefen(snapshot, keys, bisher, aufbau, bestaetigt, uebung):
    """Keep all observed values, even across gaps. A manual check never fills a gap."""
    ok(snapshot is None or isinstance(snapshot, dict), "KEF-Angaben ungültig")
    werte = {k: (snapshot or {}).get(k) for k in keys}
    fehlen = sorted(k for k, v in werte.items() if v is None)
    if fehlen:
        if (not uebung and bestaetigt is None and isinstance(aufbau, dict)
                and all(seiten.belegt(aufbau.get(k)) for k in seiten.METADATEN)):
            raise AufbauOffen("KEF-Angaben fehlen. Aufbau im Plan ausdrücklich bestätigen.")
        ok(not uebung and bestaetigt is True and isinstance(aufbau, dict)
           and all(seiten.belegt(aufbau.get(k)) for k in seiten.METADATEN),
           "KEF-Angaben fehlen. Aufbau im Plan ausdrücklich bestätigen.")
    for k, v in werte.items():
        if v is None:
            continue
        ok(not isinstance(v, str) or seiten.belegt(v), "KEF-Wert unklar")
        ok(k not in bisher or bytes_von(bisher[k]) == bytes_von(v),
           "Widersprüchlicher KEF-Wert: " + k)
        bisher[k] = v
    return werte, fehlen


def nur_pegel(manifest, uebung):
    """Only this SPL-only reader may accept a known inconclusive timing result."""
    timing = manifest.get("timing_qc")
    status = timing.get("status") if isinstance(timing, dict) else None
    ok(type(uebung) is bool and (status == "OK" or (status == "INCONCLUSIVE" and not uebung)),
       "Zeitstatus fehlt, ist negativ oder unbekannt. Archiv unverändert lassen.")
    return status == "INCONCLUSIVE"


def hinweise(belege):
    result = {}
    for key in ("kef_offen", "qc_hinweise", "zeit_offen"):
        werte = sorted({n for b in belege.values() for n in b.get(key, [])})
        if werte:
            result[key] = werte
    if any(b.get("herkunft_aus_plan") is True for b in belege.values()):
        result["herkunft_aus_plan"] = True
    return result


def pruefe_reihen(plan, wurzel, ziel, *, uebung=False):
    """Read and cross-check measurements before deciding actual filter use."""
    import archiv as rw
    import messmanifest as ri
    from messkette import (
        _role_error,
        chain_field_status, KEF_EXPECTED_KEYS, _CHAIN_COMPARE_KEYS, _review_finding,
    )
    bekannte_werte = {}
    aus, filterbelege, gesehen, kennung = {}, {}, set(), set()
    ok(type(uebung) is bool and plan["synthetisch"] is uebung,
       "Plan und Modus widersprechen sich. Künstliche Daten erfordern --uebung.")
    ok(set(plan["archive"]) == set(PHASEN), "Drei Archive erforderlich")
    for phase in PHASEN:
        a = plan["archive"][phase]
        quelle = lokal(Path(os.path.abspath(wurzel / a["ordner"])))
        for datei in quelle.iterdir():
            lokal(datei)
        archiv = rw.Archiv(quelle, a["sha256"])
        indirekt = herkunft(archiv.manifest, uebung, plan_status=plan["synthetisch"])
        ok(archiv.sha256 not in kennung, "Archiv wiederverwendet")
        kennung.add(archiv.sha256)
        with archiv.original(ziel) as original:
            status = ri.manifest_integrity(original, archiv.manifest)
        ok(status["status"] == ri.INTEGRITY_UNCHANGED, "Manifestnachweis fehlt")
        eingeschraenkt = nur_pegel(archiv.manifest, uebung)
        ok(archiv.manifest["run_id"] == a["lauf"] and a["geprueft"] is True,
           "Lauf, Pegel, Störungen und Messbedingungen bestätigen")
        daten = {}
        for uid, e in archiv.entries.items():
            ort, ch = e["position_id"], e["channel"]
            if ort not in plan["orte"] or ch not in ("L", "R") or e.get("aba_state") != a["aba"]:
                continue
            ok(uid not in gesehen and (ort,ch) not in daten, "Messung doppelt")
            gesehen.add(uid)
            ok(not _role_error(e, ch, archiv.manifest.get("block")), "Kanalrolle unklar")
            ident = e["rew_provenance"]["identitaet"]
            ok(ident["ir_sha256"] and ident["date"], "Impuls oder Messdatum fehlt")
            warnungen = qualitaet(e, _review_finding)
            k = e["rew_chain"]
            ok(not chain_field_status(k)["fehlend"], "Messkette offen")
            kef, fehlen = kef_pruefen(e.get("kef_snapshot"), KEF_EXPECTED_KEYS, bekannte_werte,
                                       a["aufbau"], plan.get("aufbau_bestaetigt"), uebung)
            p = archiv.paket(uid)
            w = archiv.get_ir_windows(uid)
            ri._require_plain_windows(w, uid)
            fr = rw._fr(p["fr"])
            eq = {"equaliser":p["equaliser"], "filters":p["filters"]}
            filterbelege[uid] = {"archiv":archiv.sha256, "phase":phase, "ort":ort, "kanal":ch,
                                 "paket":archiv.index["daten"][uid], **eq}
            m = p["meta"]
            kal = m.get("micCalPath")
            ok(m.get("sampleRate") and (uebung or
               (isinstance(kal, str) and kal.strip() and kal.strip().casefold() != "no cal file")),
               "Kalibrierung oder Sampling fehlt")
            zustand = [archiv.index["stand"]["version"], {n:k.get(n) for n in _CHAIN_COMPARE_KEYS},
                       kef if uebung else None, m["sampleRate"], kal,
                       m.get("soundcardCalPath"), {k:v for k,v in w["raw"].items() if k!="refTimems"}]
            if eingeschraenkt:
                filterbelege[uid]["zeit_offen"] = [phase]
            if warnungen:
                filterbelege[uid]["qc_hinweise"] = warnungen
            if not uebung:
                filterbelege[uid]["kef"] = kef
                if fehlen:
                    filterbelege[uid]["kef_offen"] = fehlen
                kalinfo = kalibrierung(archiv.manifest["mic_calibration"], k, m)
                zustand.append(kalinfo)
                filterbelege[uid]["kalibrierung"] = kalinfo
                if indirekt:
                    filterbelege[uid]["herkunft_aus_plan"] = True
            ok(ri._is_session_timestamp(e["timestamp"]), "Ungültiger Messzeitpunkt")
            daten[ort,ch] = dict(id=uid, zeit=datetime.fromisoformat(e["timestamp"]),
                datum=ident["date"], impuls=ident["ir_sha256"],
                zustand=sha(bytes_von(zustand)), profil=sha(bytes_von(eq)),
                aufbau=a["aufbau"], hz=fr["freq_hz"].tolist(), db=fr["spl_db"].tolist())
        aus[phase] = daten
    for phase in PHASEN:
        ok(set(aus[phase]) == {(o,c) for o in plan["orte"] for c in "LR"}, "Platzliste unvollständig")
    for k in aus["vorher"]:
        ok(aus["vorher"][k]["zeit"] < aus["wiederholung"][k]["zeit"] < aus["nachher"][k]["zeit"],
           "Reihenfolge der drei Aufnahmen offen")
    ok(set(plan["filterquelle"]) == {"L","R"}, "Filterquellen fehlen")
    for ch in "LR":
        quelle = plan["filterquelle"][ch]
        f = filterbelege[aus["vorher"][quelle,ch]["id"]]
        ok(f["kanal"] == ch and f["phase"] == "vorher" and
           any(x["type"] != "None" and x.get("enabled") is True for x in f["filters"]),
           "Kein aktiver REW-Filter am angegebenen Ausgangspunkt")
        profil = aus["vorher"][quelle,ch]["profil"]
        ok(plan["archive"]["nachher"]["profilabgleich"][ch] == profil,
           "Anwendung des Profils ungeprüft")
        for ort in plan["orte"]:
            ok(aus["wiederholung"][ort,ch]["profil"] == aus["vorher"][ort,ch]["profil"],
               "Filter bei Wiederholung verändert")
        for phase in PHASEN:
            for (ort,c),z in aus[phase].items():
                if c == ch:
                    z["profil"] = profil if phase == "nachher" else "Ausgangszustand"
    return aus, filterbelege


def aus_archiv(plan, wurzel, ziel, *, uebung=False):
    aus, filterbelege = pruefe_reihen(plan, wurzel, ziel, uebung=uebung)
    ok(plan["anwendung_bestaetigt"] is True, "Anwendung des Profils ungeprüft")
    return aus, filterbelege


def schreiben(plan, daten, ziel, *, simulation, belege=None, plan_hash=None, pruefart=None):
    ok(plan["synthetisch"] is simulation and type(simulation) is bool, "Herkunft")
    ok(simulation or belege, "Filterantworten fehlen")
    ok(plan["kanaltest"] == {"L":"Fenster","R":"Flur"}, "Seiten ungeprüft")
    ok(plan["wertbar"] is True, "Auswertung nicht zugelassen")
    orte, raster = plan["orte"], plan["hz"]
    ok(isinstance(orte,dict) and all(re.fullmatch(r"[A-Za-z0-9_-]{1,32}",o) for o in orte)
       and all(not PureWindowsPath(o).is_reserved() for o in orte)
       and len({o.lower() for o in orte}) == len(orte), "Orte nicht eindeutig")
    soll = {(o,c) for o in orte for c in "LR"}
    ok(set(daten) == set(PHASEN) and all(set(daten[p]) == soll for p in PHASEN),
       "Plätze oder Seiten unvollständig")
    ende.vergleichen(raster, plan["ziel"], {"A":plan["ziel"]}, {"A":plan["ziel"]})
    ids, impulse = set(), set()
    vorher = daten["vorher"]
    for phase in PHASEN:
        for key,z in daten[phase].items():
            r = vorher[key]
            ok(seiten.belegt(z["id"]) and z["id"] not in ids and z["impuls"] not in impulse,
               "Doppelte Aufnahme")
            ids.add(z["id"])
            impulse.add(z["impuls"])
            ok(z["zustand"] == r["zustand"] and z["hz"] == r["hz"] and z["aufbau"] == r["aufbau"],
               "Messkette, Aufbau oder Raster verändert")
            ok(phase == "nachher" or z["profil"] == r["profil"], "Filter bei Wiederholung verändert")
            ok(len(z["hz"]) == len(z["db"]), "Länge")
    hinweis = hinweise(belege or {})
    if pruefart is not None:
        import pruefart as vermerk
        vermerk.zeilen(pruefart)
        ok(pruefart["freigabe_sha256"] == plan_hash, "Prüfart passt nicht zur Vorgabe")
        hinweis["pruefart"] = pruefart
    lokal(ziel.absolute()).mkdir(parents=True, exist_ok=False)
    try:
        nachweise = {"synthetisch":simulation, "filter":belege,
                     "plan_sha256":plan_hash or sha(bytes_von(plan)), "ausgaben":{}}
        nachweise.update(hinweis)
        for ort in orte:
            ordner = ziel/"Seiten"/ort
            paar = dict(**hinweis, ort=ort, synthetisch=simulation, kanaltest=plan["kanaltest"], paare={})
            for phase in PHASEN:
                profil = {c:daten[phase][ort,c]["profil"] for c in "LR"}
                paar["paare"][phase] = {}
                for ch in "LR":
                    z = daten[phase][ort,ch]
                    seite = dict(kanal=ch, phase=phase, ort=ort, synthetisch=simulation, gueltig=True,
                                 glaettung="None", einheit="SPL", id=z["id"], aufbau=z["aufbau"],
                                 profil=profil, hz=z["hz"], db=z["db"])
                    paar["paare"][phase][ch] = speichern(ordner/f"{phase}-{ch}.json", seite)
            h = speichern(ordner/"Paar.json", paar)
            nachweise["ausgaben"]["Seiten/"+ort] = h
            (ordner/"Anzeige.txt").write_text(seiten.blatt(ordner,h)+"\n",encoding="utf8")
        for ch in "LR":
            v = dict(**hinweis, synthetisch=simulation, art="Rechenprobe" if simulation else "Messung", wertbar=True, orte=orte)
            for phase in PHASEN:
                z = {o:daten[phase][o,ch] for o in orte}
                ketten = {x["zustand"] for x in z.values()}
                ok(len(ketten)==1, "Unterschiedliche Ketten oder Fenster zwischen Orten")
                info = next(iter(z.values()))["aufbau"]
                b = dict(synthetisch=simulation, art=v["art"], phase=phase, gueltig=True, kanal=ch, orte=orte,
                    hz=raster, ziel=plan["ziel"], glaettung="None", fenster=info["fenster"],
                    pegelbezug=info["bezug"], signalweg=info["weg"],
                    zustand=sha(bytes_von({o:x["profil"] for o,x in z.items()})),
                    quelle=sha(bytes_von({o:x["id"] for o,x in z.items()})),
                    kurven={o:auf_log(x["hz"],x["db"],raster) for o,x in z.items()})
                v[phase] = speichern(ziel/ch/(phase+".json"), b)
            nachweise["ausgaben"][ch] = speichern(ziel/ch/"vergleich.json", v)
            text, code = ende.blatt(ziel/ch)
            ok(code == 0, text)
            (ziel/ch/"Blatt.txt").write_text(text+"\n",encoding="utf8")
        return speichern(ziel/"Abschluss.json", nachweise)
    except BaseException:
        (ziel/"OFFEN.txt").write_text("Keine Auswertung. Teilstand verwerfen.\n",encoding="utf8")
        raise

def lauf(p, h, ziel, *, uebung=False):
    plan = ende.lesen(lokal(p.absolute()),h)
    return aus_plan(plan, p, h, ziel, uebung=uebung)


def aus_plan(plan, p, h, ziel, *, uebung=False):
    lokal(ziel.absolute())
    ok(not ziel.exists(), "Neuen Zielordner wählen")
    daten, belege = aus_archiv(plan,p.parent,ziel,uebung=uebung)
    # Erst nach beidseitiger Prüfung die Ausgaben am gemeinsamen Ziel zeigen.
    ziel.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=ziel) as tmp:
        d = Path(tmp)/"Ergebnis"
        index = schreiben(plan,daten,d,simulation=uebung,belege=belege,plan_hash=h)
        d.rename(ziel/"Ergebnis")
        return index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uebung", action="store_true",
                        help="Nur künstliche Archive als Rechenprobe auswerten")
    parser.add_argument("plan",type=Path)
    parser.add_argument("plan_sha256")
    parser.add_argument("ziel",type=Path)
    a = parser.parse_args()
    try:
        h = lauf(a.plan, a.plan_sha256, a.ziel, uebung=a.uebung)
        print("SYNTHETISCH ·" if a.uebung else "Messung ·", "Ergebnis/Abschluss.json", h)
    except (ValueError,KeyError,OSError,RuntimeError,TypeError,IndexError,AttributeError,
            OverflowError,RecursionError,ImportError) as exc:
        parser.exit(2,f"Nicht entscheidbar · {exc}\n")
