"""Offline checks with model data only."""

import hashlib
import io
import struct
import sys
import unittest
import wave
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import zeitansicht as z  # noqa: E402
from messwege.aufnahme import Impuls  # noqa: E402
from messwege.zeitverlauf import impulsfenster, vergleichen  # noqa: E402


def wav(n=3, c=2, rate=48000):
    x = io.BytesIO()
    with wave.open(x, "wb") as f:
        f.setparams((c, n, rate, 0, "NONE", ""))
        f.writeframes(
            b"".join(
                int(v * 2 ** (8 * n - 1)).to_bytes(n, "little", signed=True)
                for v in (0.25, -0.5, 0.125, 0.375) * 500
            )
        )
    return x.getvalue()


class Zeitverlauf(unittest.TestCase):
    def test_zeitbezug(self):
        a, b = z.probe("einmal")
        for x in (
            a,
            replace(b, zeitbezug=None),
            replace(b, rate=44100),
            replace(b, kette="2" * 64),
            replace(b, signal="anders"),
            replace(b, rolle=replace(b.rolle, kanal="R")),
            replace(b, meldungen=("Takt",)),
        ):
            self.assertEqual(vergleichen(a, x).status, "offen")
        self.assertEqual(vergleichen(a, None).status, "offen")

    def test_fall(self):
        for fall in ("einmal", "beide", "ohne"):
            a, b = z.probe(fall)
            v = vergleichen(a, b)
            self.assertEqual(v.status, "auffällig" if fall == "einmal" else "unauffällig")
            self.assertFalse(v.freigabe)
            if fall == "einmal":
                self.assertTrue(any(u <= 0.5 <= w for u, w in v.stellen))
        self.assertNotEqual(a.sha256, b.sha256)

    def test_wertfehler(self):
        a, b = z.probe("einmal")
        for wert in (0.0, 1.0, float("nan")):
            raw = b.roh[:240] + struct.pack("<f", wert) * 64 + b.roh[496:]
            q = replace(b, roh=raw, sha256=hashlib.sha256(raw).hexdigest())
            self.assertEqual(vergleichen(a, q).status, "offen")

    def test_start(self):
        a, b = z.probe("einmal")
        extra = b"\x00" * 80 + b.roh
        neu = replace(
            b, roh=extra, start=20, ende=b.ende + 20, sha256=hashlib.sha256(extra).hexdigest()
        )
        self.assertEqual(vergleichen(a, b), vergleichen(a, neu))

    def test_impuls(self):
        x = Impuls((0.0, 0.15, 0.25, 1.0, -0.1), 1000, 1, Decimal("-1"))
        self.assertEqual(impulsfenster(x, 0, 2), (0.15, 0.25))
        self.assertEqual(impulsfenster(x, 1, 3), (0.0, 0.15, 0.25, 1.0))
        for obj in (None, replace(x, direkt=None)):
            self.assertIsNone(impulsfenster(obj, 0, 2))
        for a, b in ((1, 5), (2, 1), (0, 0), (0, True), (-1, 3)):
            self.assertIsNone(impulsfenster(x, a, b))

    def test_pcm(self):
        for n in (2, 3, 4):
            data = wav(n)
            rate, channels = z.pcm(data)
            self.assertEqual((rate, len(channels)), (48000, 2))
            self.assertEqual(list(channels[0][:2]), [0.25, 0.125])
            self.assertEqual(list(channels[1][:2]), [-0.5, 0.375])
            for bad in (data[:-1], data + b"abcd", wav(1), wav(2, 4), b""):
                with self.assertRaises(ValueError):
                    z.pcm(bad)

    def test_kein_urteil(self):
        a, b = wav(), wav(2)
        for data in (a, wav(2, 1), wav(2, 2, 44100)):
            with self.assertRaises(ValueError):
                z.vorschau(a, data)
        with self.assertRaises(ValueError):
            z.vorschau(a, b)
        x = z.vorschau(a, b[:-2] + b"\0\1")
        self.assertEqual(x.status, "offen")
        self.assertFalse(x.stellen)

    def test_anzeige(self):
        import tkinter as tk
        from unittest.mock import patch

        import fenster

        root = tk.Tk()
        self.addCleanup(root.destroy)
        fenster.hide_test_window(root)
        fenster.place(root, 810, 500, 650, 420)
        zeige = z.einrichten(root)
        root.update()
        self.assertFalse(root.winfo_ismapped())
        canvas = next(w for w in root.winfo_children() if isinstance(w, z.ttk.Frame))
        c = next(w for w in canvas.winfo_children() if isinstance(w, tk.Canvas))
        for b in (
            z.gebunden(*z.probe("einmal")),
            z.impulsansicht(z.beispiel_ir(), 96, 240),
            z.vorschau(wav(), wav(2)[:-2] + bytes((0, 1))),
        ):
            zeige(b, "Modell")
            with (
                patch.object(c, "winfo_width", return_value=640),
                patch.object(c, "winfo_height", return_value=256),
            ):
                z.malen(c, b, 0, 50, 1)
                self.assertGreater(len(c.find_all()), 6)
                z.malen(c, b, len(b.a) - 1, 90, 64)
                self.assertGreater(len(c.find_all()), 6)
        self.assertFalse(root.winfo_ismapped())

    def test_nummern(self):
        s = (ROOT / "hoerblatt.py").read_text("utf-8")
        self.assertLess(s.index("4. Klirr"), s.index("5. Abklingen"))
        self.assertLess(s.index("5. Abklingen"), s.index("6. Zeitverlauf"))
        self.assertIn("6. Zeitverlauf", (ROOT / "RoomEQ-Compare.pyw").read_text("utf-8"))


class Bedienung(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from unittest.mock import Mock

        import tkfarben

        root = tk.Tk()
        self.addCleanup(root.destroy)
        z.fenster.hide_test_window(root)
        root.report_callback_exception = Mock()
        self.root = root
        tkfarben.apply(root, z.farben.palette())
        z.fenster.place(root, 850, 540, 650, 480)
        z.einrichten(root)
        root.update()
        frame = next(w for w in root.winfo_children() if isinstance(w, z.ttk.Frame))
        # The withdrawn host may keep its 1x1 startup size on Windows.
        frame.pack_forget()
        frame.place(
            x=0,
            y=0,
            width=650,
            height=480,
        )
        root.update_idletasks()
        controls = [w for row in frame.winfo_children() for w in row.winfo_children()]
        self.buttons = [w for w in controls if isinstance(w, z.ttk.Button)]
        self.channels = [w for w in controls if isinstance(w, z.ttk.Radiobutton)]
        self.scales = [w for w in controls if isinstance(w, z.ttk.Scale)]
        self.canvas = next(w for w in frame.winfo_children() if isinstance(w, tk.Canvas))
        self.labels = [
            w for w in [*frame.winfo_children(), *controls] if isinstance(w, z.ttk.Label)
        ]
        self.info, self.legend = (
            w.cget("textvariable") for w in self.labels if w.cget("textvariable")
        )
        self.assertFalse(root.winfo_ismapped())

    def render(self):
        done = z.tk.BooleanVar(self.root)
        self.root.after(85, done.set, True)
        self.root.wait_variable(done)
        self.assertFalse(self.root.winfo_ismapped())
        self.root.report_callback_exception.assert_not_called()
        self.assertGreaterEqual(self.canvas.winfo_width(), 150)
        self.assertGreaterEqual(self.canvas.winfo_height(), 100)
        return self.root.getvar(self.info)

    def test_knoepfe(self):
        self.assertIn("Waveforms", self.root.title())
        self.assertIn("Keine Wiedergabe", self.render())
        self.assertIn("No playback", self.render())
        labels = " ".join([self.root.getvar(self.legend), *(w.cget("text") for w in self.labels)])
        for word in ("Zeit", "Time", "Zoom", "Differenz", "difference", "full scale"):
            self.assertIn(word, labels)
        self.assertEqual(len(self.buttons), 6)
        for button in self.buttons:
            self.assertGreaterEqual(button.winfo_width(), button.winfo_reqwidth())
        self.assertEqual(len(self.channels), 2)
        self.assertEqual(len(self.scales), 2)
        self.assertIn("Two WAVs", self.buttons[0].cget("text"))
        for button, (de, en, meldung, hint) in zip(
            self.buttons[1:],
            (
                ("Einmal", "One only", "auffällig", "marked"),
                ("In beiden", "Both", "unauffällig", "hidden"),
                ("Ohne", "Neither", "unauffällig", "hidden"),
                ("IR 5 ms", "IR 5 ms", "Impulsantwort", "Impulse response"),
                ("IR 50 ms", "IR 50 ms", "Impulsantwort", "Impulse response"),
            ),
            strict=True,
        ):
            with self.subTest(de=de):
                self.assertIn(de, button.cget("text"))
                self.assertIn(en, button.cget("text"))
                button.invoke()
                message = self.render()
                for word in ("Modell", "Model", meldung, hint, en):
                    self.assertIn(word, message)
                self.assertIn(
                    "time window" if de.startswith("IR") else "difference",
                    self.root.getvar(self.legend),
                )
                self.assertGreater(len(self.canvas.find_all()), 6)
                self.assertTrue(self.channels[1].instate(["disabled"]))

    def test_wav_dialog(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as tmp, patch.object(z.filedialog, "askopenfilenames") as dialog:
            a, b, c = [Path(tmp) / f"{v}.wav" for v in "ABC"]
            a.write_bytes(wav())
            b.write_bytes(wav(2)[:-2] + bytes((0, 1)))
            c.write_bytes(b"not a wave")

            def choose(*files):
                dialog.return_value = tuple(map(str, files))
                self.buttons[0].invoke()
                return self.render()

            info = choose(a, b)
            self.assertIn("Vorschau", info)
            self.assertIn("No assessment", info)
            self.assertIn("Two complete recordings", dialog.call_args.kwargs["title"])
            self.assertIs(dialog.call_args.kwargs["parent"], self.root)
            for radio in reversed(self.channels):
                radio.invoke()
                self.assertEqual(self.render(), info)
                self.assertTrue(radio.instate(["selected"]))
            for slider in self.scales:
                slider.set(32)
            self.assertEqual(self.render(), info)
            items = self.canvas.find_all()
            self.assertGreater(len(items), 6)
            self.assertEqual(choose(), info)
            self.assertEqual(self.canvas.find_all(), items)
            for files in ((a, c), (c, b), (a,), (a, a)):
                err = choose(*files)
                self.assertIn("Offen", err)
                self.assertIn("different PCM", err)
                self.assertFalse(self.canvas.find_all())
                self.assertTrue(self.channels[1].instate(["disabled"]))
            self.assertEqual(choose(a, b), info)
            self.assertGreater(len(self.canvas.find_all()), 6)
            self.assertEqual([w.get() for w in self.scales], [50, 1])
            self.assertTrue(self.channels[0].instate(["selected"]))
            self.assertEqual(dialog.call_count, 7)
            self.assertEqual(a.read_bytes(), wav())
            self.assertEqual(b.read_bytes(), wav(2)[:-2] + bytes((0, 1)))
            self.assertEqual(c.read_bytes(), b"not a wave")
