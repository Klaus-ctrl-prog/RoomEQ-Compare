"""Read completed comparison inputs without modifying them or launching REW."""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import uuid

import compare
from lokalpfad import lokal
from schleife import aktiv, Warten, Widerspruch


def inventar(quelle, stopp):
    """Ignore clocks as evidence of completion. They only invalidate cached results."""
    result = []
    for f in compare.dateibaum(quelle):
        aktiv(stopp)
        stat = f.stat()
        if len(result) >= 4096 or stat.st_size > 256 * 1024 ** 2:
            raise ValueError("Eingabe zu groß / Input too large")
        if f.name == "OFFEN.txt" or f.suffix.lower() in (".tmp", ".part", ".partial", ".crdownload"):
            raise Warten("Datei noch offen / Incomplete file")
        result.append((f.relative_to(quelle).as_posix(), stat.st_size, stat.st_mtime_ns,
                       stat.st_ctime_ns, stat.st_ino))
    return sorted(result)


def inhalt(quelle, stand, stopp):
    h = hashlib.sha256()
    for name, n, *_ in stand:
        aktiv(stopp)
        einzel = hashlib.sha256()
        with lokal(quelle/name).open("rb") as f:
            while b := f.read(1024 * 1024):
                aktiv(stopp)
                einzel.update(b)
        h.update(json.dumps([name, n, einzel.hexdigest()]).encode())
    return h.hexdigest()


def belege(quelle, stand):
    namen = {x[0] for x in stand}
    treffer = namen.intersection(("Abschluss.json", "Freigabe.json", "Plan.json"))
    if not treffer:
        raise Warten("Plan, Freigabe oder Abschluss fehlt / Missing instructions or result")
    if len(treffer) > 1:
        raise ValueError("Mehrere Vorgaben / Conflicting instructions")
    name = treffer.pop()
    quelle_plan = lokal(quelle/name)
    if name == "Abschluss.json":
        return quelle_plan
    indizes = [n for n in namen if n.endswith("/Archiv.json") and n.count("/") == 1]
    if len(indizes) < 3:
        raise Warten(f"Archive / archives · {len(indizes)} / 3")
    if len(indizes) > 3:
        raise ValueError("Mehr als drei Archive / Too many archives")
    for index in indizes:
        ordner = (quelle/index).parent
        try:
            if lokal(quelle/index).stat().st_size > 32_000_000:
                raise ValueError("Archivindex zu groß / Index too large")
            doc = json.loads((quelle/index).read_bytes())
        except (UnicodeError, json.JSONDecodeError) as e:
            raise Warten("Archivindex unvollständig / Incomplete archive index") from e
        if not isinstance(doc, dict) or not isinstance(doc.get("daten"), dict) or not doc["daten"]:
            raise ValueError("Archivindex ungültig / Invalid archive index")
        pflicht = {"Version.json", "Manifest.json", "Nachweis.json"}
        for sha in doc["daten"].values():
            if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
                raise ValueError("Archivbeleg ungültig / Invalid digest")
            pflicht.add(sha+".json")
        fehlen = sum((ordner.name+"/"+n) not in namen for n in pflicht)
        if fehlen:
            raise Warten(f"Archivdateien fehlen / Missing archive files · {fehlen}")
    return quelle_plan


def abschlussdateien(quelle, index, stopp):
    """Check referenced files, including available ones when another is still missing."""
    fehlt = []

    def laden(name, sha):
        aktiv(stopp)
        if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("Prüfsumme ungültig / Invalid checksum")
        pfad = lokal(quelle / name)
        if not pfad.exists():
            fehlt.append(name)
            return None
        try:
            return compare.ende.lesen(pfad, sha)
        except ValueError:
            if pfad.exists():
                raise
            fehlt.append(name)
            return None

    aus = index.get("ausgaben")
    if not isinstance(aus, dict) or not {"L", "R"} < aus.keys():
        raise ValueError("Unvollständiger Abschluss / Invalid result index")
    phasen = {"vorher", "nachher", "wiederholung"}
    for ziel, sha in aus.items():
        if ziel in ("L", "R"):
            plan = laden(ziel + "/vergleich.json", sha)
            if plan is None:
                continue
            for phase in sorted(phasen):
                if phase != "wiederholung" or phase in plan:
                    laden(f"{ziel}/{phase}.json", plan.get(phase))
        else:
            if (not re.fullmatch("Seiten/[A-Za-z0-9_-]{1,32}", ziel)
                    or PureWindowsPath(ziel).is_reserved()):
                raise ValueError("Ortskennung ungültig / Invalid position")
            plan = laden(ziel + "/Paar.json", sha)
            if plan is None:
                continue
            paare = plan.get("paare")
            if (not isinstance(paare, dict) or "vorher" not in paare
                    or not paare.keys() <= phasen):
                raise ValueError("Phasen ungültig / Invalid phases")
            for phase, werte in paare.items():
                if not isinstance(werte, dict):
                    raise TypeError("Paar ungültig / Invalid pair")
                for kanal in ("L", "R"):
                    laden(f"{ziel}/{phase}-{kanal}.json", werte.get(kanal))
    if fehlt:
        return f"Dateien fehlen / Missing files · {len(fehlt)} · {fehlt[0]}"
    return None


class Ordner:
    def __init__(self, quelle, belegdaten, ablage, *, uebung=False, en=False):
        self.quelle = lokal(Path(quelle).absolute())
        self.ablage = lokal(Path(ablage).absolute())
        if not self.quelle.is_dir() or self.ablage.is_relative_to(self.quelle):
            raise ValueError("Getrennte lokale Ordner wählen / Separate local folders required")
        self.beleg = lokal(Path(belegdaten).absolute()) if belegdaten else None
        if self.beleg and self.beleg.is_relative_to(self.quelle):
            raise ValueError("Beleg getrennt halten / Independent receipt required")
        self.uebung, self.en = uebung, en
        st = self.quelle.stat()
        self.name = f"compare-{st.st_dev}-{st.st_ino}" if st.st_ino else os.path.normcase(str(self.quelle))
        self.vorher = self.bestaetigt = self.frage = self.fertig = None
        self.bericht = self.blatt_hash = self.noetig = self.luecke = None

    def summe(self):
        if self.quelle == compare.BASIS / "Beispiel":
            return compare.DEMO
        if self.beleg is None or not lokal(self.beleg).is_file():
            raise Warten("Getrennten Prüfbeleg wählen / Select independent receipt")
        wert = compare.lesesumme(self.beleg, self.quelle)
        if not re.fullmatch("[a-f0-9]{64}", wert):
            raise ValueError("Prüfbeleg ungültig / Invalid receipt")
        return wert

    def zustimmen(self, frage):
        if not frage or frage != self.frage:
            raise ValueError("Veraltete Auswahl / Stale confirmation")
        self.bestaetigt = frage
        self.frage = None

    def __call__(self, stopp):
        aktiv(stopp)
        self.bericht = self.blatt_hash = self.frage = None
        try:
            return self.pruefen(stopp)
        except (ValueError, KeyError, TypeError) as e:
            raise Widerspruch(str(e)) from e
        except (FileNotFoundError, PermissionError) as e:
            self.vorher = self.bestaetigt = None
            raise Warten("Datei fehlt oder wird geschrieben / Missing or busy file") from e

    def pruefen(self, stopp):
        q = self.quelle
        stand = inventar(q, stopp)
        vorgabe = belege(q, stand)
        hashwert = self.summe()
        signal = (stand, hashwert)
        if signal != self.vorher:
            self.vorher, self.bestaetigt, self.fertig = signal, None, None
            self.luecke = None
            raise Warten("Zweiten unveränderten Stand abwarten / Waiting for stable files")
        if compare.digest(vorgabe) != hashwert:
            raise ValueError("Vorgabe und Nachweis weichen ab / Receipt mismatch")
        # A changed payload must never be accepted on a matching filename alone.
        if self.fertig and self.fertig[0] == signal:
            return self.vorhanden(self.fertig[1], self.fertig[2])
        if vorgabe.name == "Abschluss.json":
            if not self.luecke:
                index = compare.ende.lesen(vorgabe, hashwert)
                if index.get("synthetisch") is not self.uebung:
                    raise ValueError("Übung oder Messung prüfen / Check practice mode")
                self.luecke = abschlussdateien(q, index, stopp)
            if self.luecke:
                raise Warten(self.luecke)
        ident = inhalt(q, stand, stopp)
        if stand != inventar(q, stopp) or hashwert != self.summe():
            self.vorher = None
            raise Warten("Änderung während der Prüfung / Input changed")
        kennung = hashlib.sha256(json.dumps([ident, hashwert, self.uebung, self.en]).encode()).hexdigest()
        basis = lokal(self.ablage / "Berichte")
        ziel = lokal(basis / kennung)
        if ziel.exists():
            return self.vorhanden(ziel, kennung)
        auswahl = False
        plan = None
        if vorgabe.name != "Abschluss.json":
            plan = compare.ende.lesen(vorgabe, hashwert)
            if plan.get("synthetisch") is not self.uebung:
                raise ValueError("Übung oder Messung prüfen / Check practice mode")
            if self.noetig == kennung and self.bestaetigt != kennung:
                self.frage = kennung
                raise Warten("Aufbau am Gerät prüfen / Verify physical setup")
            auswahl = self.bestaetigt == kennung
        aktiv(stopp)
        basis.mkdir(parents=True, exist_ok=True)
        tmp = lokal(basis / ("offen-" + uuid.uuid4().hex))
        tmp.mkdir()
        bericht = tmp / "Blatt"
        # A failed attempt remains separate. Never expose a partial result as final.
        try:
            compare.starten(q, bericht, sha256=hashwert, uebung=self.uebung, en=self.en,
                            aufbau_auswahl=auswahl)
        except compare.nm.AufbauOffen as e:
            if plan is None or "aufbau_bestaetigt" in plan:
                raise ValueError("Bestätigung widersprüchlich / Conflicting approval") from e
            self.frage = self.noetig = kennung
            raise Warten("Aufbau am Gerät prüfen / Verify physical setup") from e
        aktiv(stopp)
        if (stand != inventar(q, stopp) or self.summe() != hashwert or
                inhalt(q, stand, stopp) != ident or stand != inventar(q, stopp)):
            self.vorher = None
            raise Warten("Neue Daten während der Auswertung / Input changed")
        html = bericht / "RoomEQ-Compare.html"
        nachweis = dict(kennung=kennung, eingang=ident, beleg=hashwert, blatt=compare.digest(html),
                        aufbau_auswahl=auswahl, uebung=self.uebung, englisch=self.en)
        with (tmp/"Stand.json").open("x", encoding="utf8") as f:
            json.dump(nachweis, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        aktiv(stopp)
        if lokal(ziel).exists():
            raise ValueError("Ziel schon vorhanden / Output exists")
        tmp.rename(ziel)
        return self.vorhanden(ziel, kennung)

    def vorhanden(self, ziel, kennung):
        stand = json.loads(lokal(ziel/"Stand.json").read_bytes())
        html = lokal(ziel/"Blatt/RoomEQ-Compare.html")
        if stand["kennung"] != kennung or compare.digest(html) != stand["blatt"]:
            raise ValueError("Bericht verändert / Report changed")
        self.blatt_hash = stand["blatt"]
        self.bericht = html
        self.fertig = (self.vorher, ziel, kennung)
        return "Bericht verfügbar / Report ready"
