"""Only artificial proof files and the small, independent test archives."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from test_belege import digest, miniature, store, write_record

import pruefart


def second(folder, reference, **extra):
    doc = {
        "format": "RoomEQ-Pruefung-1",
        "pruefer": "Beispielstelle",
        "zeit": datetime.now(UTC).isoformat(),
        "entscheidung": "Bestätigt",
        "freigabe_sha256": digest((reference / "Freigabe.json").read_bytes()),
        "umfang": {"originale": True, "rollen": True, "anwendung": True, "vorgabe": True},
    }
    doc.update(extra)
    folder.mkdir(exist_ok=True)
    f = folder / "Pruefung.json"
    store(f, doc)
    (folder / "Freigabe.json").write_bytes((reference / "Freigabe.json").read_bytes())
    return f


class Art(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src, self.plan, self.data = miniature(self.base, verankert=True)
        self.out = self.base / "Ergebnis"
        self.external = self.base / "Geprüft"

    def create(self, path=None, **kwargs):
        return pruefart.auswerten(self.src, path or self.out, uebung=True, **kwargs)

    def test_selbst(self):
        self.data["reihen"]["vorher"]["archiv_sha256"] = None
        self.data["reihen"]["nachher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)
        write_record(self.src, self.data)
        checks = []
        html = self.create(fragen=lambda x: checks.append(x) or "Ja")
        self.assertEqual(len(checks), 1)
        self.assertEqual(html.name, "RoomEQ-Compare.html")
        body = html.read_text("utf8")
        self.assertIn("SYNTHETISCH", body)
        self.assertLess(body.index("Nicht unabhängig bestätigt"), body.index("<main>"))
        self.assertIn("vom Nutzer bestätigt", body)
        self.assertIn("Vorher", body)
        self.assertIn("P04", body)
        for name in ("L/Blatt.txt", "R/Blatt.txt", "Seiten/P02/Anzeige.txt"):
            text = (self.out / "Ergebnis" / name).read_text("utf8")
            self.assertIn("Nicht unabhängig bestätigt", text)
            self.assertIn("Vorher", text)
        with patch("belege._ja", side_effect=AssertionError):
            self.assertEqual(pruefart.oeffnen(self.out), html)
        with self.assertRaises(ValueError):
            self.create(self.base / "Zwei", pruefung=second(self.external, self.out))

    def test_unabhaengig(self):
        self.create()
        f = second(self.external, self.out)
        neu = self.base / "Zweite"
        html = self.create(neu, pruefung=f, en=True)
        text = html.read_text("utf8")
        self.assertIn("Independently confirmed", text)
        self.assertIn("Beispielstelle", text)
        self.assertIn("SYNTHETIC", text)
        self.assertNotIn("Not independently confirmed", text)
        self.assertIn("Unabhängig bestätigt", (neu / "Ergebnis/R/Blatt.txt").read_text("utf8"))
        self.assertEqual(pruefart.oeffnen(neu), html)
        self.assertEqual((neu / "Freigabe.json").read_bytes(), (self.out / "Freigabe.json").read_bytes())
        self.assertIn("Nicht unabhängig bestätigt", (self.out / "RoomEQ-Compare.html").read_text("utf8"))

    def test_unzureichend(self):
        self.create()
        for conflict in (
            {"entscheidung": "Widerrufen"},
            {"entscheidung": True},
            {"freigabe_sha256": "a" * 64},
            {"umfang": {"vorgabe": True}},
            {"pruefer": ""},
            {"zeit": "morgen"},
        ):
            f = second(self.external, self.out, **conflict)
            with self.assertRaises(ValueError):
                self.create(self.base / "Zwei", pruefung=f)
            self.assertFalse((self.base / "Zwei").exists())
        (self.external / "Pruefung.json").write_text("1" * 64, encoding="utf8")
        with self.assertRaises(ValueError):
            self.create(self.base / "Zwei", pruefung=self.external / "Pruefung.json")

    def test_andere_quelle(self):
        self.create()
        f = second(self.external, self.out)
        with (self.src / "Aufnahme.json").open("ab") as stream:
            stream.write(b"\n")
        with self.assertRaises(ValueError):
            self.create(self.base / "Zwei", pruefung=f)

    def test_planstand_falsch(self):
        self.plan["ziel"][1] += 1.0
        self.data["plan_sha256"] = store(self.src / "Vergleichsplan.json", self.plan)
        write_record(self.src, self.data)
        with self.assertRaisesRegex(ValueError, "Planstand"):
            self.create()
        self.assertFalse(self.out.exists())

    def test_planstand_offen(self):
        alt = self.base / "Alt"
        alt.mkdir()
        self.src, _, _ = miniature(alt)
        html = self.create()
        self.assertIn("Planstand vor der Aufnahme fehlt", html.read_text("utf8"))
        with self.assertRaises(ValueError):
            self.create(self.base / "Extern", pruefung=second(self.external, self.out))

    def test_pruefung_vor_messung(self):
        self.create()
        f = second(self.external, self.out, zeit="2010-01-01T00:00:00+00:00")
        with self.assertRaisesRegex(ValueError, "vor der Aufnahme"):
            self.create(self.base / "Zwei", pruefung=f)

    def test_gepruefte_nutzerantwort(self):
        self.data["reihen"]["nachher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)
        write_record(self.src, self.data)
        self.create(fragen=lambda _: "Ja")
        f = second(self.external, self.out)
        html = self.create(self.base / "Zwei", pruefung=f, fragen=self.fail)
        self.assertIn("Unabhängig bestätigt", html.read_text("utf8"))
        self.assertIn("vom Nutzer bestätigt", html.read_text("utf8"))

    def test_ende(self):
        self.create()
        for name in (
            "Freigabe.json",
            "Ergebnis/Abschluss.json",
            "Ergebnis/Seiten/P02/Paar.json",
            "Ergebnis/L/Blatt.txt",
            "RoomEQ-Compare.html",
        ):
            p = self.out / name
            original = p.read_bytes()
            p.write_bytes(original + b"\n")
            with self.assertRaises(ValueError):
                pruefart.oeffnen(self.out)
            p.write_bytes(original)

    def test_stopp(self):
        with self.assertRaises(InterruptedError):
            self.create(stopp=lambda: True)
        self.assertFalse(self.out.exists())

    def test_falsche_stufe(self):
        self.create()
        status = json.loads((self.out / "Ergebnis/Abschluss.json").read_bytes())["pruefart"]
        status["stufe"] = "Unabhängig bestätigt"
        with self.assertRaises(ValueError):
            pruefart.zeilen(status)
