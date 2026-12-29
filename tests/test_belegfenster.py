"""Drive the actual question without exposing any native window or launching a browser."""

import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

from test_belege import miniature, write_record

import belegfenster
import fenster


class Ansicht(unittest.TestCase):
    def setUp(self):
        self.win = tk.Tk()
        self.addCleanup(self.win.destroy)
        fenster.hide_test_window(self.win)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.stop = threading.Event()
        self.panel = belegfenster.Ansicht(
            self.win,
            ttk.Frame(self.win),
            self.path / "Neu",
            self.stop,
            tk.BooleanVar(value=True),
            tk.BooleanVar(),
            self.fail,
        )
        self.panel.enter()

    def wait(self, fn):
        until = time.monotonic() + 25
        while not fn():
            self.win.update()
            self.assertLess(time.monotonic(), until)
            time.sleep(0.01)
        self.assertFalse(self.win.winfo_ismapped())
        self.assertEqual(self.win.state(), "withdrawn")

    def test_entscheidung(self):
        src, _, data = miniature(self.path)
        data["reihen"]["nachher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)
        write_record(src, data)
        self.assertEqual(len(self.panel.answers), 3)
        with patch("belegfenster.filedialog.askdirectory", return_value=str(src)):
            self.panel.select()
        self.wait(lambda: self.panel.pending is not None)
        text = self.panel.text.get("1.0", "end")
        for key in ("P01", "50", "L", "R", "genau einmal"):
            self.assertIn(key, text)
        self.assertTrue(self.panel.running)
        self.assertFalse(any(self.path.rglob("Freigabe.json")))
        self.panel.answers[0].invoke()
        self.wait(lambda: not self.panel.running)
        self.assertIn("Nicht unabhängig bestätigt", self.panel.text.get("1.0", "end"))
        self.assertEqual(len(list(self.path.rglob("Freigabe.json"))), 1)
        self.assertTrue(self.panel.show.instate(["!disabled"]))

    def test_abbruch(self):
        src, _, data = miniature(self.path)
        data["reihen"]["nachher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)
        write_record(src, data)
        with patch("belegfenster.filedialog.askdirectory", return_value=str(src)):
            self.panel.select()
        self.wait(lambda: self.panel.pending is not None)
        self.stop.set()
        self.wait(lambda: not self.panel.running)
        self.assertTrue(self.panel.show.instate(["disabled"]))
        self.assertFalse(any(self.path.rglob("Freigabe.json")))
