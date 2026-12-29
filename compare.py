"""RoomEQ-Compare · Offline result sheet and optional REW archive importer."""
import argparse
import hashlib
from pathlib import Path
import sys
import tempfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import auswerten
import endergebnis as ende
import nachmessung as nm
from lokalpfad import lokal
from ergebnisblatt import seite

BASIS = Path(__file__).resolve().parent
DEMO = "c43a16102df272fe6c70bfe27f9fb77bc513114316a16e22a5a746c5758f2749"


def digest(pfad):
    with lokal(pfad).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def dateibaum(pfad):
    # No traversal via text in a receipt. Check all result subdirectories first.
    for p in lokal(pfad).iterdir():
        lokal(p)
        if p.is_dir():
            yield from dateibaum(p)
        else:
            yield p


def lesesumme(datei, ordner):
    p = lokal(datei.absolute())
    if p.is_relative_to(ordner) or p.stat().st_size > 1024:
        raise ValueError("Prüfsumme getrennt aufbewahren / Use an independent checksum file")
    return p.read_text("utf-8-sig").strip().lower()


def zuordnen(ordner, plan):
    """Three roles from a separately checked receipt, never by directory name or time."""
    kandidaten = {}
    for pfad in lokal(ordner).iterdir():
        lokal(pfad)
        if not pfad.is_dir():
            continue
        index = lokal(pfad / "Archiv.json")
        if index.is_file():
            sha = digest(index)
            if sha in kandidaten:
                raise ValueError("Archiv doppelt / Duplicate archive")
            kandidaten[sha] = pfad
    if len(kandidaten) != 3:
        raise ValueError(
            "Genau drei Archivordner erforderlich. Einzeltexte reichen für die Kurvenvorschau. "
            "Hier braucht es Vorher, Wiederholung und Nachher. / Need exactly three archive folders "
            "for before, repeat and after. Use REW files to preview individual curves."
        )
    if not plan:
        raise ValueError("Drei Archive gefunden. Getrennt geprüfte Vorgabe für Rollen, Ziel, "
                         "Aufbau und Filter fehlt / Three archives found. Need verified roles, "
                         "target, setup and filter evidence")
    if set(plan.get("archive", {})) != set(nm.PHASEN):
        raise ValueError("Vorher, Wiederholung und Nachher fehlen / Three roles required")
    aus = {}
    for phase in nm.PHASEN:
        beleg = plan["archive"][phase]
        pfad = kandidaten.pop(beleg["sha256"], None)
        if pfad is None:
            raise ValueError("Archiv stimmt nicht mit dem Beleg überein / Archive receipt mismatch")
        # Confirm the stored identifier during the ordinary import. Only derive it
        # when the externally verified archive digest is available.
        lauf = beleg.get("lauf")
        if "lauf" not in beleg:
            from archiv import Archiv
            for datei in pfad.iterdir():
                lokal(datei)
            lauf = Archiv(pfad, beleg["sha256"]).manifest["run_id"]
        aus[phase] = dict(beleg, ordner=pfad.name, lauf=lauf)
    return dict(plan, archive=aus)


def blatt(quelle, hashwert, englisch):
    if not hashwert:
        raise ValueError("Prüfsumme fehlt / Missing independent checksum")
    for p in dateibaum(quelle):
        if p.name == "OFFEN.txt":
            raise ValueError("Unvollständiger Vergleich / Incomplete comparison")
    index = ende.lesen(quelle / "Abschluss.json", hashwert)
    # Validate the entire comparison before displaying any value.
    text = auswerten.bericht(quelle, hashwert)
    html = seite(quelle, index, hashwert, englisch)
    if text != auswerten.bericht(quelle, hashwert):
        raise ValueError("Stand geändert / Data changed")
    return html, index["synthetisch"]


def starten(quelle, ziel, *, freigabe=None, sha256=None, uebung=False, en=False, aufbau_auswahl=False):
    quelle = lokal(quelle.absolute())
    ziel = lokal(ziel.absolute())
    if ziel.exists() or ziel.is_relative_to(quelle):
        raise ValueError("Neuen Zielordner außerhalb der Quelle wählen / Choose a new folder outside input")
    if not quelle.is_dir() or not ziel.parent.is_dir():
        raise ValueError("Ordner prüfen / Check input and destination folders")
    fertig = lokal(quelle / "Abschluss.json").is_file()
    if fertig:
        if freigabe:
            raise ValueError("Abschluss statt Plan prüfen / Check result digest instead of plan")
        html, kuenstlich = blatt(quelle, sha256, en)
        if uebung and not kuenstlich:
            raise ValueError("Keine Übung / Not a practice result")
    else:
        if freigabe is None:
            vorgaben = [p for name in ("Freigabe.json", "Plan.json")
                        if (p := lokal(quelle / name)).is_file()]
            if not vorgaben:
                zuordnen(quelle, None)
            if len(vorgaben) != 1:
                raise ValueError("Vorgabe nicht eindeutig / Ambiguous comparison instructions")
            freigabe = vorgaben[0]
        f = lokal(freigabe.absolute())
        if not sha256:
            raise ValueError("Getrennte Prüfsumme fehlt / Missing independent checksum")
        plan = ende.lesen(f, sha256)
        if "reihen" in plan:
            # Compact receipt from the prior assessment. No directories, run IDs
            # or derived plan files are entered by the person reading the result.
            if "archive" in plan or not isinstance(plan.get("aufbau"), dict):
                raise ValueError("Widersprüchliche Vorgaben / Conflicting instructions")
            rollen = plan["reihen"]
            if set(rollen) != set(nm.PHASEN):
                raise ValueError("Drei Rollen nötig / Three roles required")
            plan["archive"] = {}
            for rolle, daten in rollen.items():
                if set(daten) != {"sha256", "aba", "geprueft"}:
                    raise ValueError("Belegfelder prüfen / Check receipt fields")
                plan["archive"][rolle] = dict(daten, aufbau=plan["aufbau"])
            plan["archive"]["nachher"]["profilabgleich"] = plan["profilabgleich"]
        if plan.get("synthetisch") is not uebung:
            raise ValueError("Betriebsart prüfen / Check practice mode")
        if aufbau_auswahl is not False:
            if aufbau_auswahl is not True or uebung or "aufbau_bestaetigt" in plan:
                raise ValueError("Widersprüchliche Bestätigung / Conflicting confirmation")
            # Only the verified in-memory plan for this run. The original digest is unchanged.
            plan = dict(plan, aufbau_bestaetigt=True)
        plan = zuordnen(quelle, plan)
    with tempfile.TemporaryDirectory(dir=ziel.parent) as tmp:
        ausgabe = Path(tmp) / "Report"
        if fertig:
            ausgabe.mkdir()
        else:
            neu = nm.aus_plan(plan, quelle / "Plan.json", sha256, ausgabe, uebung=uebung)
            html, kuenstlich = blatt(ausgabe / "Ergebnis", neu, en)
        with (ausgabe / "RoomEQ-Compare.html").open("x", encoding="utf8", newline="\n") as out:
            out.write(html)
        if ziel.exists():
            raise FileExistsError(ziel)
        ausgabe.rename(ziel)
    return kuenstlich


def main():
    if sys.argv[1:2] == ["laeufe"]:
        try:
            import laeufe
        except ImportError:
            print("NumPy oder Programmdateien fehlen / Check NumPy and the program files.", file=sys.stderr)
            raise SystemExit(2)
        raise SystemExit(laeufe.main(sys.argv[2:]))
    if sys.argv[1:2] == ["kampagne"]:
        import kampagne
        raise SystemExit(kampagne.main(sys.argv[2:]))
    if sys.argv[1:2] == ["import-rew"]:
        import import_rew
        raise SystemExit(import_rew.main(sys.argv[2:]))
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path)
    p.add_argument("-o", "--output", required=True, type=Path)
    p.add_argument("--en", action="store_true")
    p.add_argument("--uebung", "--practice", action="store_true")
    p.add_argument("--freigabe", "--plan", type=Path)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--sha256")
    g.add_argument("--quittung", "--receipt", type=Path)
    a = p.parse_args()
    try:
        if a.folder is None and (a.freigabe or a.sha256 or a.quittung):
            raise ValueError("Quellordner fehlt / Input folder missing")
        quelle = a.folder or BASIS / "Beispiel"
        h = DEMO if a.folder is None else a.sha256
        if a.quittung:
            h = lesesumme(a.quittung, quelle.absolute())
        probe = starten(quelle, a.output, freigabe=a.freigabe, sha256=h, uebung=a.uebung, en=a.en)
        print("SYNTHETISCH / SYNTHETIC" if probe else "Nachmessung / Follow-up",
              a.output / "RoomEQ-Compare.html")
    except ImportError:
        p.exit(2, "Programmdateien prüfen / Check the extracted program files.\n")
    except (OSError, ValueError, RuntimeError, KeyError, IndexError, TypeError, AttributeError,
            OverflowError, RecursionError) as exc:
        p.exit(2, f"Offen / No result · {exc}\n")


if __name__ == "__main__":
    main()
