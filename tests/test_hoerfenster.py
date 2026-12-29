"""Walk through the real panel while the entire window remains hidden."""

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import farben
import fenster
import hoerfenster
import tkfarben


class Panel(unittest.TestCase):
    def setUp(self):
        root = self.win = tk.Tk()
        self.addCleanup(root.destroy)
        fenster.hide_test_window(root)
        tkfarben.apply(root, farben.palette())
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.en = tk.BooleanVar()
        self.panel = hoerfenster.Ansicht(root, ttk.Frame(root), self.path, self.en, self.fail)
        self.panel.enter()

    def click(self, text):
        self.win.update_idletasks()
        matches = [b for b in self.panel.buttons if text in b.cget("text")]
        self.assertEqual(len(matches), 1, text)
        matches[0].invoke()
        self.win.update()
        self.assertFalse(self.win.winfo_ismapped())
        self.assertEqual(self.win.state(), "withdrawn")

    def choose(self, value):
        radios = [
            b
            for row in self.panel.body.winfo_children()
            for b in row.winfo_children()
            if isinstance(b, ttk.Radiobutton) and str(b.cget("value")) == value
        ]
        (one,) = radios
        one.invoke()

    def test_joint(self):
        self.click("Übung starten")
        p = self.panel
        self.assertEqual(p.choice.get(), "")
        self.click("Kreis")
        self.click("Abbruch")
        self.assertFalse(p.session.current.heard)
        for name in ("Kreis", "Dreieck", "Quadrat"):
            self.click(name)
            self.click("Vollständig")
        self.click("Urteil festhalten")
        self.assertEqual(p.session.current.signs[0], "○")
        self.choose("△")
        self.click("Urteil festhalten")
        self.assertEqual(p.choice.get(), "")
        self.assertFalse(list(self.path.rglob("*.json")))
        self.click("Kein Zugang")
        self.assertFalse(list(self.path.rglob("*.html")))
        self.click("Auflösen")
        self.assertIn("Nicht abgehört", p.report[0].read_text("utf8"))
        self.click("wiederholen")
        self.assertEqual(p.choice.get(), "")
        self.assertIsNone(p.report)
        self.assertNotIn("○", p.session.current.signs)
        self.click("Zurück")
        self.assertIsNone(p.session)

    def test_optional_bridge(self):
        import time
        from unittest.mock import patch

        from test_hoerbeleg import fixture

        p = self.panel
        p.third.set(False)
        example = fixture(2)
        with patch("hoerprobe.example", return_value=example) as build:
            self.click("Mit Player prüfen")
            limit = time.monotonic() + 12
            while p.running:
                self.assertLess(time.monotonic(), limit)
                self.win.update()
                time.sleep(0.01)
        build.assert_called_once_with(size=2)
        self.assertIsNotNone(p.session)
        self.assertIsNotNone(p.session._evidence)
        self.assertEqual([f.name for f in p.session.folder.iterdir()], ["Start.sha256"])

    def test_missing_player(self):
        import time
        from unittest.mock import patch

        p = self.panel
        with patch("hoerprobe.example", side_effect=ImportError):
            self.click("Mit Player prüfen")
            limit = time.monotonic() + 12
            while p.running:
                self.assertLess(time.monotonic(), limit)
                self.win.update()
                time.sleep(0.01)
        self.assertIsNone(p.session)
        self.assertIn("Player", p.status.get())
        self.click("Übung starten")
        self.assertIsNone(p.session._evidence)

    def test_solo(self):
        self.en.set(True)
        self.panel.enter()
        self.panel.joint.set(False)
        self.panel.third.set(False)
        self.click("Start practice")
        for name in ("Circle", "Triangle"):
            self.click(name)
            self.click("Complete")
        self.choose("none")
        self.click("Lock choice")
        self.click("Reveal")
        self.assertIn("Not collected", self.panel.report[0].read_text("utf8"))

    def test_guard(self):
        self.click("Übung starten")
        (self.panel.session.folder / "Start.sha256").write_text("bad")
        for name in ("Kreis", "Dreieck", "Quadrat"):
            self.click(name)
            self.click("Vollständig")
        self.choose("none")
        self.click("Urteil festhalten")
        self.assertFalse(list(self.path.rglob("*.json")))
        self.assertIsNone(self.panel.session)
        self.assertIsNone(self.panel.report)
