"""Exercise the real three-series evaluator in isolated synthetic projects."""

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
import projektvergleich as pv
import roomprojekt as rp


def project():
    seats = ["P01", "P02", "P03"]
    plan = {
        "version": 1,
        "lauf": "a" * 32,
        "plan": "b" * 64,
        "beleg": "c" * 64,
        "synthetisch": True,
        "freigabe": False,
        "hauptplatz": "P02",
        "plaetze": seats,
        "kanaele": ["L", "R"],
    }
    p = rp.create("Stereo").write("plan", plan)
    before = {x: {c: [60.0] * 2000 for c in "LR"} for x in seats}
    repeat = {x: {c: [60.03] * 2000 for c in "LR"} for x in seats}
    # An independent ratio of squared magnitudes at each integer frequency.
    import math

    curve = []
    a = 10 ** (-4 / 40)
    w0 = 2 * math.pi * 50 / 48000
    for i in range(1, 2001):
        w = 2 * math.pi * i / 48000
        d = math.cos(w) - math.cos(w0)
        s = math.sin(w0) * math.sin(w) / 8
        curve.append(10 * math.log10((d * d + (s * a) ** 2) / (d * d + (s / a) ** 2)))
    for x in seats[:2]:
        before[x]["L"] = [60 - y for y in curve]
        repeat[x]["L"] = [60.03 - y for y in curve]
    after = {
        x: {"L": [a + b for a, b in zip(before[x]["L"], curve)], "R": [60.0] * 2000} for x in seats
    }
    f = {
        "version": 1,
        "synthetisch": True,
        "freigabe": False,
        "plan": p.ref("plan"),
        "hauptplatz": "P02",
        "rate": 48000,
        "raster": [1, 2000, 1],
        "plaetze": seats,
        "eingang": before,
        "ziel": 60,
        "wege": {
            "A": {
                "filter": [["L", 1, 50, -4, 4]],
                "wirkung": {"L": curve, "R": [0.0] * 2000},
                "delta": [0] * 6,
                "warnungen": [4],
            },
            "B": {
                "filter": [],
                "wirkung": {"L": [0.0] * 2000, "R": [0.0] * 2000},
                "delta": [0] * 6,
                "warnungen": [],
            },
        },
    }
    p = p.write("filter", f, ("plan",))
    player = {
        "version": 1,
        "synthetisch": True,
        "freigabe": False,
        "plan": p.ref("plan"),
        "filter": p.ref("filter"),
        "wiederholung": repeat,
        "wege": {
            "A": {"nachher": after, "benutzt": [["L", "L1"]], "abweichung": 0},
            "B": {"nachher": before, "benutzt": [], "abweichung": 0},
        },
    }
    return p.write("player", player, ("filter",))


class Uebergabe(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.dict(os.environ, LOCALAPPDATA=str(self.base)))

    def test_urteil(self):
        p = project()
        q = pv.auswerten(p)
        d = q.read("vergleich")
        self.assertEqual(d["hauptplatz"], "P02")
        self.assertEqual(d["player"], p.ref("player"))
        self.assertFalse(d["freigabe"])
        self.assertTrue(d["synthetisch"])
        self.assertEqual(set(d["wege"]), {"A", "B"})
        self.assertEqual(set(d["wege"]["A"]), {"L", "R"})
        self.assertEqual(d["wege"]["A"]["L"]["ort"], "P03")
        self.assertLess(d["wege"]["A"]["L"]["haupt"], 0)
        self.assertGreater(d["wege"]["A"]["L"]["verlust"], 0)
        self.assertEqual(d["wege"]["B"]["L"]["urteil"], "nicht entscheidbar")
        for en, words in [
            (True, ("SYNTHETIC", "P03", "P02", "No recording")),
            (False, ("SYNTHETISCH", "P03", "P02", "Keine Aufnahme", "Hörurteil")),
        ]:
            f, h = pv.sichern(q, self.base / "Vergleich", en)
            self.assertEqual(h, hashlib.sha256(f.read_bytes()).hexdigest())
            for word in words:
                self.assertIn(word, f.read_text("utf8"))
        self.assertEqual(pv.auswerten(q), q)

    def test_falsche_zuordnung(self):
        for fault in ("filter", "doppelt", "fehlt", "vertauscht", "wiederholung", "wirkungsfehler"):
            with self.subTest(fault=fault):
                p = project()
                doc = p.read("player")
                a = doc["wege"]["A"]
                if fault == "filter":
                    doc["filter"] = "d" * 64
                elif fault == "doppelt":
                    a["benutzt"] *= 2
                elif fault == "fehlt":
                    del a["nachher"]["P02"]
                elif fault == "vertauscht":
                    a["benutzt"] = [["R", "L1"]]
                elif fault == "wiederholung":
                    doc["wiederholung"]["P01"]["R"][44] = 60.0
                else:
                    a["nachher"]["P02"]["L"][51] += 5
                p = p.write("player", doc, ("filter",))
                with self.assertRaises(ValueError):
                    pv.auswerten(p)
                self.assertFalse(rp.open_project(p.key).available("vergleich"))

    def test_veraltet(self):
        p = project()
        q = p.write("filter", p.read("filter"), ("plan",))
        with self.assertRaisesRegex(ValueError, "veraltet"):
            pv.auswerten(q)

    def test_fenster(self):
        import time
        import tkinter as tk
        from tkinter import ttk

        import fenster
        import projektfenster

        p = project()
        q = project()
        root = tk.Tk()
        self.addCleanup(root.destroy)
        fenster.hide_test_window(root)
        import runpy

        ui = runpy.run_path(str(BASE / "RoomEQ-Compare.pyw"))
        brave = self.base / "BraveSoftware/Brave-Browser/Application/brave.exe"
        brave.parent.mkdir(parents=True)
        brave.touch()
        self.enterContext(patch.object(Path, "home", return_value=self.base))
        launch = self.enterContext(patch("subprocess.Popen"))
        default = self.enterContext(patch("webbrowser.open"))
        panel = projektfenster.Ansicht(
            root,
            ttk.Frame(root),
            self.base / "Berichte",
            tk.BooleanVar(root, False),
            ui["bericht_oeffnen"],
        )

        def wait():
            end = time.monotonic() + 15
            while panel.running and time.monotonic() < end:
                root.update()
                time.sleep(0.02)
            self.assertFalse(panel.running)

        panel.enter()
        wait()
        self.assertEqual(panel.choice.current(), -1)
        self.assertTrue(panel.start.instate(["disabled"]))
        panel.choice.current(list(panel.choice.cget("values")).index(q.label))
        panel.choice.event_generate("<<ComboboxSelected>>")
        root.update()
        panel.start.invoke()
        wait()
        self.assertEqual(rp.find("vergleich").offer.key, q.key)
        self.assertEqual(rp.open_project(p.key), p)
        launch.assert_not_called()
        panel.show.invoke()
        _, saved, digest = panel.saved
        launch.assert_called_once_with([str(brave), saved.as_uri()])
        self.assertEqual(saved.name, "RoomEQ-Compare.html")
        self.assertEqual(digest, hashlib.sha256(saved.read_bytes()).hexdigest())
        launch.reset_mock()
        other, other_digest = pv.sichern(rp.open_project(q.key), panel.folder)
        self.assertNotEqual(saved.parent, other.parent)
        self.assertEqual(other_digest, digest)
        self.assertEqual(saved.read_bytes(), other.read_bytes())
        saved.write_bytes(b"changed")
        panel.show.invoke()
        launch.assert_not_called()
        self.assertIn("geändert", panel.status.get())
        saved.write_bytes(other.read_bytes())
        changed = rp.open_project(q.key)
        changed.write("plan", {"neu": True})
        panel.show.invoke()
        launch.assert_not_called()
        default.assert_not_called()
        self.assertIn("geändert", panel.status.get())
        self.assertEqual(root.state(), "withdrawn")

    def test_einzeltexte(self):
        import compare
        for name in ("R1.txt", "R2.txt"):
            (self.base / name).write_text("50 70", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Einzeltexte.*Vorher.*Wiederholung.*Nachher"):
            compare.zuordnen(self.base, None)

    def test_gemeinsam(self):
        self.assertEqual(
            hashlib.sha256((BASE / "roomprojekt.py").read_bytes()).hexdigest(),
            "9706f9ccd29be641ad3ae4455b209c1401804591680f3896c35d077de5919fd1",
        )
