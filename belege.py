"""Lokale Aufnahmebelege für drei fest geplante Reihen. Keine Geräte- oder Exportfreigabe."""

from __future__ import annotations

import math
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import archiv
import endergebnis
import nachmessung as nm
import seiten
from archiv import _objekt, _schreiben
from lokalpfad import lokal
from messkette import WOHNZIMMER
from messmanifest import _is_session_timestamp
from nachmessung import PHASEN, bytes_von, ok, sha

AUFNAHME = "RoomEQ-Aufnahme-1"
FREIGABE = "RoomEQ-Freigabe-2"
PLAN = "Vergleichsplan.json"
BELEG = "Aufnahme.json"
ROLLENFELDER = ("lauf", "block", "aba")
AUFTRAG = (*ROLLENFELDER, "versuch", "manifest_sha256", "pakete_sha256")
VORGABE = ("synthetisch", "orte", "kanaltest", "filterquelle", "hz", "ziel", "aufbau")
PHASENFELDER = (*AUFTRAG, "auftrag_sha256", "archiv_sha256", "kanaltest", "aufbau", "geprueft", "anwendung")


def _felder(obj, keys, wo):
    ok(isinstance(obj, dict) and obj.keys() == set(keys), f"{wo} · Felder fehlen oder widersprechen sich")


def _kennung(value, length, wo):
    ok(
        isinstance(value, str) and len(value) == length and re.fullmatch("[a-f0-9]+", value),
        f"{wo} · Kennung oder Prüfsumme ungültig",
    )


def _fingerprint(x):
    return sha(bytes_von(x))


def _lesen(pfad):
    datei = lokal(pfad)
    ok(datei.is_file() and datei.stat().st_size <= 32 * 1024 * 1024, f"{datei.name} fehlt oder ist zu groß")
    raw = datei.read_bytes()
    return _objekt(raw), sha(raw)


def _bestand(root):
    from hashlib import file_digest

    dirs = []
    hashes = {}
    for f in lokal(root).iterdir():
        lokal(f)
        if f.is_dir():
            dirs.append(f)
        else:
            ok(f.name in (PLAN, BELEG), "Nur Vergleichsplan, Aufnahme und drei Archive zulässig")
    ok(len(dirs) == 3, "Genau drei Archivordner erforderlich")
    for f in [root / PLAN, root / BELEG, *(p for d in dirs for p in d.iterdir())]:
        ok(lokal(f).is_file(), "Datei fehlt oder Ordner im Archiv")
        with f.open("rb") as reader:
            hashes[f.relative_to(root)] = file_digest(reader, "sha256").hexdigest()
    return dirs, hashes


def _plan(plan, uebung):
    _felder(plan, (*VORGABE, "format", "art", "sitzung", "rollen"), PLAN)
    ok(plan["format"] == AUFNAHME and plan["art"] == "Plan", "Unbekanntes Planformat")
    ok(type(uebung) is bool and plan["synthetisch"] is uebung, "Betriebsart und Plan prüfen")
    _kennung(plan["sitzung"], 32, "Sitzung")
    _felder(plan["rollen"], PHASEN, "Planrollen")
    _felder(plan["aufbau"], seiten.METADATEN, "Aufbau")
    ok(all(seiten.belegt(v) for v in plan["aufbau"].values()), "Aufbau unvollständig")
    ok(plan["kanaltest"] == {"L": "Fenster", "R": "Flur"}, "Kanaltest ungeklärt")
    orte = plan["orte"]
    ok(isinstance(orte, dict) and orte.keys() <= set(WOHNZIMMER["plaetze"]), "Platzliste ungültig")
    roles, used = [], set()
    for ort, row in orte.items():
        _felder(row, ("rolle", "position"), ort)
        pos = endergebnis.text(row["position"], "Position")
        ok(pos.casefold() not in used and row["rolle"] in endergebnis.GRUPPEN, "Platz oder Rolle unklar")
        roles.append(row["rolle"])
        used.add(pos.casefold())
    ok(roles.count("Hauptplatz") == 1 and "nah" in roles, "Hauptplatz oder Nahplatz fehlt")
    _felder(plan["filterquelle"], "LR", "Filterquelle")
    ok(all(x in orte for x in plan["filterquelle"].values()), "Filterquelle außerhalb der Auswahl")
    ziel = plan["ziel"]
    endergebnis.vergleichen(plan["hz"], ziel, {"Test": ziel}, {"Test": ziel})
    runs = set()
    for phase, role in plan["rollen"].items():
        _felder(role, ROLLENFELDER, phase)
        run, block, aba = (role[k] for k in ROLLENFELDER)
        ok(seiten.belegt(run) and run not in runs, f"{phase} · Lauf fehlt oder doppelt")
        runs.add(run)
        if not uebung:
            _kennung(run, 32, phase)
        ok(
            (uebung and block is None) or (type(block) is int and block in WOHNZIMMER["bloecke"]),
            f"{phase} · Block fehlt oder ungültig",
        )
        ok(aba in (None, "A1", "B", "A2"), f"{phase} · Zustand ungültig")


def _auftrag(plan, plan_hash, record):
    _felder(record, ("format", "art", "sitzung", "plan_sha256", "reihen"), BELEG)
    ok(record["format"] == AUFNAHME and record["art"] == "Aufnahme", "Unbekanntes Aufnahmeformat")
    ok(
        record["sitzung"] == plan["sitzung"] and record["plan_sha256"] == plan_hash,
        "Sitzung oder Vergleichsplan verändert",
    )
    _felder(record["reihen"], PHASEN, "Aufnahmerollen")
    trials = set()
    for phase, row in record["reihen"].items():
        _felder(row, PHASENFELDER, phase)
        _kennung(row["versuch"], 32, phase)
        ok(row["versuch"] not in trials, f"{phase} · Versuch doppelt")
        trials.add(row["versuch"])
        ok(
            bytes_von(plan["rollen"][phase]) == bytes_von({k: row[k] for k in ROLLENFELDER}),
            f"{phase} · Lauf, Block oder Zustand weicht ab",
        )
        ok(
            row["geprueft"] is True
            and row["aufbau"] == plan["aufbau"]
            and row["kanaltest"] == plan["kanaltest"],
            f"{phase} · Aufbau, Kanaltest oder Qualität offen",
        )
        fields = {k: row[k] for k in AUFTRAG}
        check = {"sitzung": plan["sitzung"], "plan_sha256": plan_hash, "rolle": phase, **fields}
        ok(row["auftrag_sha256"] == _fingerprint(check), f"{phase} · Auftrag verändert")
        if row["archiv_sha256"] is not None:
            _kennung(row["archiv_sha256"], 64, phase)


def _zuordnen(plan, record, dirs, hashes):
    by_manifest = {}
    for folder in dirs:
        key = hashes[Path(folder.name) / "Manifest.json"]
        ok(key not in by_manifest, "Doppeltes Manifest")
        by_manifest[key] = folder

    selected, actual, skipped, gap, anchors = {}, {}, [], [], []
    for phase in PHASEN:
        row = record["reihen"][phase]
        folder = by_manifest.pop(row["manifest_sha256"], None)
        ok(folder is not None, f"{phase} · Manifest fehlt oder verändert")
        value = hashes[Path(folder.name) / "Archiv.json"]
        evidence = row["archiv_sha256"]
        if evidence is None:
            gap.append(phase)
        else:
            ok(value == evidence, f"{phase} · Archivindex verändert")
        index, now = _lesen(folder / "Archiv.json")
        ok(
            value == now
            and index["manifest"] == row["manifest_sha256"]
            and _fingerprint(index["daten"]) == row["pakete_sha256"],
            f"{phase} · Archiv und ursprüngliche Pakete stimmen nicht überein",
        )
        names = {"Archiv.json", "Manifest.json", "Nachweis.json", "Version.json"}
        for key in index["daten"].values():
            _kennung(key, 64, phase)
            names.add(key + ".json")
        ok({p.name for p in folder.iterdir()} == names, f"{phase} · Archivdateien prüfen")
        manifest, mh = _lesen(folder / "Manifest.json")
        ok(
            mh == row["manifest_sha256"]
            and manifest["run_id"] == row["lauf"]
            and bytes_von(manifest["block"]) == bytes_von(row["block"]),
            f"{phase} · falscher Lauf oder Block",
        )
        ok(manifest["synthetisch"] is plan["synthetisch"], f"{phase} · Herkunft fehlt oder weicht ab")
        if "plan_sha256" not in manifest:
            anchors.append(phase)
        else:
            ok(
                manifest["plan_sha256"] == record["plan_sha256"],
                f"{phase} · Planstand weicht vom Laufnachweis ab",
            )
        for item in manifest["entries"]:
            ort, ch = item["position_id"], item["channel"]
            chosen = ort in plan["orte"] and ch in ("L", "R") and item.get("aba_state") == row["aba"]
            if chosen:
                ok(item["status"] == "completed", f"{phase} · Pflichtplatz {ort} {ch} ausgelassen")
                rate = item["rew_chain"]["sample_rate"]
                if isinstance(rate, dict):
                    ok(rate.get("unit") == "Hz", f"{phase} · Einheit der Abtastrate fehlt")
                    rate = rate["value"]
                ok(
                    type(rate) in (int, float)
                    and 0 < rate <= 1_000_000
                    and int(rate) == rate
                    and plan["aufbau"]["sampling"] == f"{int(rate)} Hz",
                    f"{phase} · Abtastrate überprüfen",
                )
            else:
                ok(
                    ort in WOHNZIMMER["plaetze"] and ch in ("L", "R", "LR", "SUB", "Sub", "sub", None),
                    f"{phase} · unbekannte Zuordnung",
                )
                skipped.append({"phase": phase, "ort": ort, "kanal": ch, "status": item["status"]})
        selected[phase] = {
            "ordner": folder.name,
            "lauf": row["lauf"],
            "sha256": value,
            "geprueft": True,
            "aba": row["aba"],
            "aufbau": row["aufbau"],
        }
        actual[phase] = {**row, "ist_sha256": value}
    return selected, actual, skipped, gap, anchors


def _profile(root, plan, selected):
    # Derive expected L/R profiles from the designated source seat. The existing
    # archive reader verifies every referenced packet again, including these two.
    prior = selected["vorher"]
    folder = root / prior["ordner"]
    index, key = _lesen(folder / "Archiv.json")
    manifest, mh = _lesen(folder / "Manifest.json")
    ok(prior["sha256"] == key and index["manifest"] == mh, "Quelle verändert")
    result = {}
    for ch in "LR":
        pos = plan["filterquelle"][ch]
        match = [
            row
            for row in manifest["entries"]
            if row.get("channel") == ch
            and row.get("position_id") == pos
            and row.get("aba_state") == prior["aba"]
            and row["status"] == "completed"
        ]
        ok(len(match) == 1, f"Vorher · {ch} · Filterquelle nicht eindeutig")
        name = index["daten"][match[0]["uuid"]]
        _kennung(name, 64, "Filterquelle")
        p = _objekt(archiv._lesen(lokal(folder / (name + ".json")), name))
        result[ch] = _fingerprint({k: p[k] for k in ("equaliser", "filters")})
    return result


def _anwendung(plan, actual, curves, profiles):
    pending = []
    for phase in PHASEN:
        proof = actual[phase]["anwendung"]
        _felder(proof, ("quelle", "weg", "bezug", "weiterer_eq", "von", "bis", "aktiv"), phase + " · Anwendung")
        ok(proof["weiterer_eq"] is False, f"{phase} · zweite Filterung möglich")
        ok(
            all(proof[key] == plan["aufbau"][key] for key in ("weg", "bezug")),
            f"{phase} · Signalweg oder Pegelbezug weicht ab",
        )
        ok(
            all(
                _is_session_timestamp(proof[k])
                and "T" in proof[k]
                and datetime.fromisoformat(proof[k]).tzinfo is not None
                for k in ("von", "bis")
            ),
            f"{phase} · Anwendungszeit fehlt",
        )
        start, end = (datetime.fromisoformat(proof[k]) for k in ("von", "bis"))
        ok(
            all(start <= row["zeit"] <= end for row in curves[phase].values()),
            f"{phase} · Anwendung deckt die Messzeiten nicht ab",
        )
        if proof["quelle"] == "Vor Ort" and proof["aktiv"] is None:
            pending.append(phase)
        else:
            wanted = profiles if phase == "nachher" else {"L": None, "R": None}
            ok(
                proof["quelle"] == "Technik" and proof["aktiv"] == wanted,
                f"{phase} · aktives Profil stimmt nicht oder ist ungeklärt",
            )
    return pending


def _konsistenz(plan, curves):
    seen, impulses = set(), set()
    for phase in PHASEN:
        for key, item in curves[phase].items():
            ref = curves["vorher"][key]
            ok(
                item["id"].casefold() not in seen and item["impuls"] not in impulses,
                f"{phase} · Messkennung oder Impuls wiederverwendet",
            )
            seen.add(item["id"].casefold())
            impulses.add(item["impuls"])
            ok(
                item["zustand"] == ref["zustand"] and item["hz"] == ref["hz"],
                f"{phase} · Messkette oder Raster verändert",
            )
            ok(
                item["hz"][0] <= plan["hz"][0]
                and item["hz"][-1] >= plan["hz"][-1]
                and all(math.isfinite(x) for x in item["db"]),
                f"{phase} · Messbereich unvollständig",
            )
        for ch in "LR":
            ok(
                len({r["zustand"] for (_, k), r in curves[phase].items() if k == ch}) == 1,
                f"{phase} · Messkette zwischen den Plätzen verändert",
            )


def _ja(fragen, art, info, gespeichert=None):
    if gespeichert is not None:
        ok(gespeichert, art + " · keine bestätigte Entscheidung")
        choice = gespeichert.pop(0)
        _felder(choice, ("art", "stand", "zeit", "wahl"), "Frühere Entscheidung")
        ok(
            choice["art"] == art
            and choice["stand"] == _fingerprint(info)
            and choice["wahl"] == "Ja"
            and _is_session_timestamp(choice["zeit"]),
            art + " · veraltete Bestätigung",
        )
        return choice
    ok(fragen is not None, art + " · persönliche Bestätigung offen")
    answer = fragen(_objekt(bytes_von({"art": art, **info})))
    ok(type(answer) is str and answer == "Ja", art + " · nicht bestätigt")
    return {"art": art, "stand": _fingerprint(info), "zeit": datetime.now(UTC).isoformat(), "wahl": "Ja"}


def _vorbereiten(root, ziel, uebung, fragen, *, gespeichert=None):
    dirs, hashes = _bestand(root)
    plan, ph = _lesen(root / PLAN)
    record, rh = _lesen(root / BELEG)
    ok(ph == hashes[Path(PLAN)] and rh == hashes[Path(BELEG)], "Vorgaben verändert")
    _plan(plan, uebung)
    _auftrag(plan, ph, record)
    selected, actual, skips, gaps, anchors = _zuordnen(plan, record, dirs, hashes)
    profiles = _profile(root, plan, selected)
    selected["nachher"]["profilabgleich"] = profiles
    fields = {k: plan[k] for k in VORGABE}
    internal = {**fields, "archive": selected}
    decisions = []
    info = {
        "plan_sha256": ph,
        "aufnahme_sha256": rh,
        "profilabgleich": profiles,
        "aufbau": plan["aufbau"],
        "filterquelle": plan["filterquelle"],
        "archive": {phase: row["ist_sha256"] for phase, row in actual.items()},
        "synthetisch": uebung,
    }
    try:
        curves, evidence = nm.pruefe_reihen(internal, root, ziel, uebung=uebung)
    except nm.AufbauOffen:
        decisions.append(_ja(fragen, "Aufbau", info, gespeichert))
        internal["aufbau_bestaetigt"] = True
        curves, evidence = nm.pruefe_reihen(internal, root, ziel, uebung=uebung)
    _konsistenz(plan, curves)
    missing = _anwendung(plan, actual, curves, profiles)
    if missing:
        info["filter"] = {
            ch: [
                f
                for f in evidence[curves["vorher"][plan["filterquelle"][ch], ch]["id"]]["filters"]
                if f.get("enabled") is True and f["type"] != "None"
            ]
            for ch in "LR"
        }
        decisions.append(_ja(fragen, "Anwendung", {**info, "offene_reihen": missing}, gespeichert))
    internal["anwendung_bestaetigt"] = True
    internal["wertbar"] = True
    result = {
        "format": FREIGABE,
        "sitzung": plan["sitzung"],
        "plan_sha256": ph,
        "aufnahme_sha256": rh,
        "vorgabe": {**fields, "profilabgleich": profiles},
        "reihen": actual,
        "pruefung": {
            "stufe": "Selbst geprüft",
            "hinweis": "Nicht unabhängig bestätigt",
            "anwendung": "vom Nutzer bestätigt" if missing else "technisch belegt",
            "entscheidungen": decisions,
            "luecken": gaps,
            "plan_offen": anchors,
            "ausgelassen": skips,
            "messhinweise": nm.hinweise(evidence),
        },
    }
    return result, hashes, internal, curves, evidence


def erstellen(quelle, ziel, *, uebung=False, fragen=None):
    """Create a self-checked, versioned instruction in a separate, new folder.

    Each decision callback receives an isolated description of this exact input.
    No default consent, no automatic independent approval and no overwrite.
    """
    root, path = (lokal(Path(p).absolute()) for p in (quelle, ziel))
    ok(root.is_dir() and not path.exists() and path.parent.is_dir(), "Quellordner und neues Ziel prüfen")
    ok(not any(root.samefile(p) for p in path.parents), "Ziel außerhalb der Quelle wählen")
    try:
        result, hashes, internal, curves, evidence = _vorbereiten(root, path, uebung, fragen)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            nm.schreiben(
                internal,
                curves,
                Path(tmp) / "Test",
                simulation=uebung,
                belege=evidence,
                plan_hash=result["plan_sha256"],
            )
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        raise ValueError("Plan, Aufnahme oder Archiv unvollständig") from exc
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "Belege"
        stage.mkdir()
        f = stage / "Freigabe.json"
        digest = _schreiben(f, bytes_von(result))
        reread, actual = _lesen(f)
        ok(digest == actual and bytes_von(reread) == bytes_von(result), "Fehler beim Rücklesen")
        ok(hashes == _bestand(root)[1], "Quellen während der Prüfung verändert")
        ok(not lokal(path).exists(), "Neues Ziel erforderlich")
        stage.rename(path)
    return result
