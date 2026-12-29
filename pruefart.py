"""Separate an external review from self-checks and keep it visible in every report."""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime
from pathlib import Path

import belege as b
from archiv import _schreiben
from lokalpfad import lokal
from nachmessung import PHASEN, bytes_von, ok, schreiben

SELBST = "Selbst geprüft"
EXTERN = "Unabhängig bestätigt"
REVIEW = "RoomEQ-Pruefung-1"
NAMES = {
    "vorher": ("Vorher", "Before"),
    "wiederholung": ("Wiederholung", "Repeat"),
    "nachher": ("Nachher", "After"),
}


def _zeit(value):
    ok(b._is_session_timestamp(value) and "T" in value, "Prüfzeit fehlt")
    stamp = datetime.fromisoformat(value)
    ok(stamp.tzinfo and stamp <= datetime.now(UTC), "Prüfzeit unklar")
    return stamp


def _review(review, expected):
    b._felder(
        review,
        ("format", "freigabe_sha256", "zeit", "pruefer", "umfang", "entscheidung"),
        "Unabhängige Prüfung",
    )
    ok(
        review["format"] == REVIEW and review["entscheidung"] == "Bestätigt",
        "Bestätigung fehlt oder wurde widerrufen",
    )
    b._kennung(expected, 64, "Freigabe")
    ok(review["freigabe_sha256"] == expected, "Prüfung gehört zu einer anderen Vorgabe")
    ok(b.seiten.belegt(review["pruefer"]) and len(review["pruefer"]) <= 80, "Prüfstelle unbekannt")
    _zeit(review["zeit"])
    b._felder(review["umfang"], ("originale", "rollen", "anwendung", "vorgabe"), "Prüfumfang")
    ok(all(v is True for v in review["umfang"].values()), "Unabhängige Prüfung unvollständig")


def _extern(path, root):
    path = lokal(Path(path).absolute())
    ok(
        path.name == "Pruefung.json" and not any(root.samefile(p) for p in path.parents),
        "Pruefung.json getrennt von der Aufnahme wählen",
    )
    review, key = b._lesen(path)
    proof, original = b._lesen(path.with_name("Freigabe.json"))
    _review(review, original)
    ok(proof["format"] == b.FREIGABE and original == b._fingerprint(proof), "Alte oder geänderte Vorlage")
    ok(proof["pruefung"]["luecken"] == [], "Frühere Archivsumme fehlt. Nur Selbstprüfung möglich.")
    ok(proof["pruefung"].get("plan_offen") == [], "Ursprünglicher Planstand fehlt. Nur Selbstprüfung möglich.")
    ok(
        all(_zeit(proof["reihen"][phase]["anwendung"]["bis"]) <= _zeit(review["zeit"]) for phase in PHASEN),
        "Bestätigung vor der Aufnahme",
    )
    for choice in proof["pruefung"]["entscheidungen"]:
        ok(_zeit(choice["zeit"]) <= _zeit(review["zeit"]), "Bestätigung vor Nutzerentscheidung")
    return review, key, proof


def _status(proof, review):
    checks = proof["pruefung"]
    h = b._fingerprint(proof)
    result = {
        "freigabe_sha256": h,
        "stufe": EXTERN if review else SELBST,
        "anwendung": checks["anwendung"],
        "luecken": checks["luecken"],
        "plan_offen": checks["plan_offen"],
        "ausgelassen": checks["ausgelassen"],
        "gegenpruefung": review,
    }
    zeilen(result)
    return result


def zeilen(status, en=False):
    """Validate the stored level before showing it, including for single-channel exports."""
    b._felder(
        status,
        ("freigabe_sha256", "stufe", "anwendung", "luecken", "plan_offen", "ausgelassen", "gegenpruefung"),
        "Prüfart",
    )
    value = status["freigabe_sha256"]
    b._kennung(value, 64, "Vorgabe")
    gaps, skipped, review = (status[k] for k in ("luecken", "ausgelassen", "gegenpruefung"))
    ok(isinstance(gaps, list) and set(gaps) <= set(PHASEN) and isinstance(skipped, list), "Prüfhinweise fehlen")
    anchors = status["plan_offen"]
    ok(isinstance(anchors, list) and set(anchors) <= set(PHASEN), "Planbezug unklar")
    if review is None:
        ok(status["stufe"] == SELBST, "Unabhängige Bestätigung fehlt")
        lines = [
            "Self-checked · Not independently confirmed"
            if en
            else "Selbst geprüft · Nicht unabhängig bestätigt"
        ]
    else:
        _review(review, value)
        ok(status["stufe"] == EXTERN and not gaps and not anchors, "Prüfstufe widersprüchlich")
        lines = [("Independently confirmed" if en else EXTERN) + f" · {review['pruefer']} · {review['zeit']}"]
    mode = status["anwendung"]
    ok(mode in ("vom Nutzer bestätigt", "technisch belegt"), "Anwendung ungeklärt")
    if mode == "vom Nutzer bestätigt":
        lines.append("Profile use confirmed by user" if en else "Profilanwendung vom Nutzer bestätigt")
    else:
        lines.append("Profile use recorded in technical evidence" if en else "Profilanwendung technisch belegt")
    if gaps:
        note = (
            "No recording-time checksum, current file only"
            if en
            else "Prüfsumme der Aufnahme fehlt, nur heutiger Dateistand belegt"
        )
        lines.append(note + " · " + ", ".join(NAMES[k][int(en)] for k in gaps))
    if anchors:
        note = "No pre-recording plan digest" if en else "Planstand vor der Aufnahme fehlt"
        lines.append(note + " · " + ", ".join(NAMES[k][int(en)] for k in anchors))
    if skipped:
        labels = []
        for item in skipped:
            b._felder(item, ("phase", "ort", "kanal", "status"), "Auslassung")
            ok(
                item["phase"] in PHASEN
                and item["ort"] in b.WOHNZIMMER["plaetze"]
                and item["kanal"] in ("L", "R", "LR", "SUB", "sub", "Sub", None)
                and item["status"] in ("skipped", "completed"),
                "Unklare Auslassung",
            )
            labels.append(f"{NAMES[item['phase']][int(en)]} {item['ort']} / {item['kanal'] or '–'}")
        lines.append(("Excluded · " if en else "Ausgelassen · ") + ", ".join(labels))
    return lines


def _stop(stopp):
    if stopp is not None and stopp():
        raise InterruptedError("Gestoppt / Stopped")


def _snapshot(folder):
    from compare import dateibaum, digest

    return {
        p.relative_to(folder).as_posix(): digest(p) for p in dateibaum(folder) if p != folder / "Stand.json"
    }


def oeffnen(ordner):
    """Reopen the saved point-in-time report, with no new decision and no network access."""
    from compare import blatt

    folder = lokal(Path(ordner).absolute())
    saved, h = b._lesen(folder / "Stand.json")
    b._felder(saved, ("format", "dateien", "en"), "Ergebnisstand")
    ok(saved["format"] == "RoomEQ-Bericht-1" and type(saved["en"]) is bool, "Format des Ergebnisses prüfen")
    files = saved["dateien"]
    ok(_snapshot(folder) == files, "Bestand geändert oder unvollständig")
    proof, ph = b._lesen(folder / "Freigabe.json")
    ok(proof["format"] == b.FREIGABE and ph == b._fingerprint(proof), "Vorgabe prüfen")
    out = folder / "Ergebnis"
    index, ih = b._lesen(out / "Abschluss.json")
    review = None
    if "Pruefung.json" in files:
        review = b._lesen(folder / "Pruefung.json")[0]
    ok(
        index["plan_sha256"] == ph and index.get("pruefart") == _status(proof, review),
        "Prüfstufe oder Vorgabe geändert",
    )
    html, demo = blatt(out, ih, saved["en"])
    page = folder / "RoomEQ-Compare.html"
    ok(
        demo is proof["vorgabe"]["synthetisch"] and page.read_bytes() == html.encode(),
        "Bericht nicht mehr aktuell",
    )
    ok(_snapshot(folder) == files and b._lesen(folder / "Stand.json")[1] == h, "Stand geändert")
    return page


def auswerten(quelle, ziel, *, uebung=False, en=False, fragen=None, pruefung=None, stopp=None):
    """A review file is an explicit external statement, not proof of the reviewer's identity."""
    from compare import blatt

    _stop(stopp)
    root, target = (lokal(Path(p).absolute()) for p in (quelle, ziel))
    ok(root.is_dir() and target.parent.is_dir() and not target.exists(), "Neues Ziel wählen")
    ok(not any(root.samefile(p) for p in target.parents), "Ausgabe außerhalb des Eingangs wählen")
    approved = _extern(pruefung, root) if pruefung is not None else None
    decisions = None if approved is None else list(approved[2]["pruefung"]["entscheidungen"])
    if approved:
        ok(
            not any(Path(pruefung).absolute().parent.samefile(p) for p in target.parents),
            "Ausgabe außerhalb des Prüfordners wählen",
        )
    _stop(stopp)
    proof, hashes, internal, curves, evidence = b._vorbereiten(
        root, target, uebung, fragen if not approved else None, gespeichert=decisions
    )
    _stop(stopp)
    if approved:
        ok(
            bytes_von(proof) == bytes_von(approved[2]) and not decisions,
            "Geprüfte Vorlage gehört zu einem anderen Stand",
        )
    status = _status(proof, approved[0] if approved else None)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "Bericht"
        stage.mkdir()
        ph = _schreiben(stage / "Freigabe.json", bytes_von(proof))
        if approved:
            _schreiben(stage / "Pruefung.json", bytes_von(approved[0]))
        folder = stage / "Ergebnis"
        ih = schreiben(
            internal, curves, folder, simulation=uebung, belege=evidence, plan_hash=ph, pruefart=status
        )
        _stop(stopp)
        html, demo = blatt(folder, ih, en)
        ok(demo is uebung, "Herkunft geändert")
        _schreiben(stage / "RoomEQ-Compare.html", html.encode())
        receipt = {"format": "RoomEQ-Bericht-1", "en": en, "dateien": _snapshot(stage)}
        _schreiben(stage / "Stand.json", bytes_von(receipt))
        oeffnen(stage)
        ok(b._bestand(root)[1] == hashes, "Eingaben während der Prüfung verändert")
        if approved:
            ok(_extern(pruefung, root) == approved, "Externe Bestätigung geändert")
        _stop(stopp)
        ok(not lokal(target).exists(), "Neues Ziel wählen")
        stage.rename(target)
    return target / "RoomEQ-Compare.html"
