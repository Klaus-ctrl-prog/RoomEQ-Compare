"""Artificial input only. No export from an actual REW session is bundled."""
import math
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import beobachten
import compare
import schleife

GRID = [500 * 2**(i / 12) for i in range(25)]


def fake(offset: float | Callable[[float], float] = 0, *, grid=GRID,
         smooth: str | None = "None", ref: str | None = "absolute", fields="", sep=" ", comma=False):
    header = ["* Measurement data measured by REW V5.40", "* Note: SYNTHETIC <private>"]
    for key, field in [("Smoothing", smooth), ("SPL reference", ref)]:
        if field:
            header.append(f"* {key}: {field}")
    if fields:
        header.append(fields)
    header.append("* " + sep.join(("Freq(Hz)", "SPL(dB)", "Phase(degrees)")))
    for x in grid:
        d = offset(x) if callable(offset) else offset
        row = sep.join((f"{x:.7f}", f"{76 + d:.7f}", "0"))
        header.append(row.replace(".", ",") if comma else row)
    return ("\n".join(header) + "\n").encode()


class Preview(unittest.TestCase):
    def setUp(self):
        import textvergleich as tv

        self.tv = tv
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.a = self.root / "before ä.txt"
        self.b = self.root / "after #1.txt"
        self.stop = threading.Event()

    def pair(self, a, b):
        self.a.write_bytes(a)
        self.b.write_bytes(b)
        return self.tv.paar(self.a, self.b, self.stop)

    def test_variable_smoothing_in_single_pair(self):
        for label in ("Variable", "var", "VAR"):
            pair = self.pair(fake(smooth="Variable"), fake(1, smooth=label))
            self.assertIsNone(pair.reason)
            self.assertAlmostEqual(pair.mean, 1.0)
            self.assertTrue(pair.hint)
        for label in ("None", None, "Psy", "VariableX", "1/6 octave"):
            pair = self.pair(fake(smooth="Variable"), fake(1, smooth=label))
            self.assertIsNone(pair.delta)
            self.assertIsNotNone(pair.reason)

    def test_signed_and_threshold(self):
        for x in (-2, 2, -1, 1, -.99, .99):
            with self.subTest(offset=x):
                p = self.pair(fake(), fake(x))
                assert p.mean is not None and p.delta is not None
                self.assertAlmostEqual(p.mean, x)
                self.assertEqual(p.hint, abs(x) >= 1)
                self.assertEqual(len(p.delta), len(GRID))
                for diff in p.delta:
                    self.assertAlmostEqual(diff, x, places=10)
                rev = self.tv.paar(self.b, self.a, self.stop)
                assert rev.mean is not None
                self.assertAlmostEqual(rev.mean, -x)
                self.assertEqual(rev.hint, p.hint)

    def test_rounding_boundary(self):
        for value in ("76.9999999999", "75.0000000001"):
            p = self.pair(fake(), fake(1).replace(b"77.0000000", value.encode()))
            self.assertTrue(p.hint)
        self.assertFalse(self.pair(fake(), fake(.9999999)).hint)

    def test_formats(self):
        for sep, comma in [(" ", False), ("\t", True), (";", True), (",", False)]:
            with self.subTest(sep=sep):
                p = self.pair(b"\xef\xbb\xbf" + fake(), fake(2, sep=sep, comma=comma))
                assert p.mean is not None
                self.assertAlmostEqual(p.mean, 2)

    def test_no_guessing(self):
        for b in (fake(2, ref=None), fake(2, ref="other"), fake(2, smooth="Var"),
                  fake(2, smooth=None), fake(2, grid=GRID[1:])):
            p = self.pair(fake(), b)
            self.assertIsNone(p.delta)
            self.assertIsNone(p.mean)
            self.assertFalse(p.hint)
            self.assertTrue(p.reason)

    def test_short_and_sparse_do_not_trigger(self):
        for grid in ([20, 40, 80, 160], GRID[:-1], GRID[1:], GRID[:5] + GRID[11:], [500, 2000]):
            p = self.pair(fake(grid=grid), fake(2, grid=grid))
            self.assertIsNone(p.mean)
            self.assertFalse(p.hint)

    def test_constant_per_octave_weight(self):
        for grid in (GRID, sorted(GRID + list(range(525, 995, 10)))):
            p = self.pair(fake(grid=grid), fake(lambda x: math.log2(x/1000)*2, grid=grid))
            assert p.mean is not None
            self.assertAlmostEqual(p.mean, 0, places=6)
            self.assertFalse(p.hint)

    def test_reject_duplicates_and_conflicts(self):
        for left, right in [
            (fake(), fake()), (fake(), fake(comma=True, sep=";")),
            (fake(fields="* Channel: L"), fake(2, fields="* Channel: R")),
            (fake(fields="* Position: A"), fake(2, fields="* Position: B")),
            (fake(fields="* Measurement: P01 L"), fake(2, fields="* Measurement: P01 R")),
            (fake(), fake(2, fields="* Smoothing: Var")),
        ]:
            with self.assertRaises(ValueError):
                self.pair(left, right)

    def test_reject_invalid_and_ambiguous_sources(self):
        for raw in (b"", b"No REW here", fake(2).replace(b"SPL(dB)", b"dBFS"),
                    fake(2).replace(b"Freq(Hz)", b"Time(ms)"), fake(2) + b"2001 inf 0\n",
                    fake(2, grid=[500, 500]), fake(2, grid=[500, 499]),
                    fake(2, grid=[0, 1]), fake(2, grid=[10]), fake(2) + b"2001 23\n",
                    fake(2) + fake(3), fake(2, sep=",", comma=True), b"\x00" + fake(2),
                    fake(2).replace(b"78.0000000", b"NaN")):
            with self.assertRaises(ValueError):
                self.pair(fake(), raw)

    def test_view_constant_and_slope(self):
        from textblatt import _smooth

        points = tuple(1000 * 2**(i/48) for i in (-2, -1, 0, 1, 2))
        self.assertTrue(all(abs(y-76) < 1e-8 for y in _smooth(points, (76,)*5)))
        # Exact mean of the log-linear ramp over a clipped edge or full centered interval.
        result = _smooth(points, (70, 73, 76, 79, 82))
        for y, expected in zip(result, (73, 74.5, 76, 77.5, 79), strict=True):
            self.assertAlmostEqual(y, expected, delta=1e-8)

    def test_view_notch_and_density(self):
        from textblatt import _smooth

        for indices in ((-2, 0, 2), (-2, -1.7, -1.5, -1, 0, 2)):
            x = tuple(1000 * 2**(i/48) for i in indices)
            y = tuple(64 + 6*abs(i) for i in indices)
            shown = _smooth(x, y)
            self.assertAlmostEqual(shown[indices.index(0)], 70, delta=1e-8)
            reverse = _smooth(x, tuple(76-v for v in y))
            for a, b in zip(shown, reverse, strict=True):
                self.assertAlmostEqual(76-a, b, delta=1e-8)

    def test_view_raw_result_and_level_alert(self):
        from textblatt import render

        x = sorted([*GRID, 1000 * 2**(-1/24), 1000 * 2**(1/24)])
        p = self.pair(fake(grid=x), fake(lambda f: 2 - (12 if f == 1000 else 0), grid=x))
        original = (p.mean, p.delta, p.after.y)
        self.assertTrue(p.hint)
        for en in (False, True):
            html = render(p, en)
            self.assertIn("1/12 octave" if en else "1/12 Oktave", html)
            self.assertIn("dB mean" if en else "dB-Mittel", html)
            self.assertIn("volume" if en else "Lautstärke", html)
            self.assertIn("-4.000" if en else "-4,000", html)
            self.assertIn(f"{p.mean:+.3f}".replace(".", "." if en else ","), html)
            self.assertIn("UNVERIFIED" if en else "UNGEPRÜFT", html)
        self.assertEqual(original, (p.mean, p.delta, p.after.y))
        assert p.delta is not None
        self.assertEqual(min(p.delta), -10)

    def test_view_never_double_smooth(self):
        from unittest.mock import patch

        from textblatt import render

        for a, b in (("None", "Psy"), ("1/12 octave", "1/12 octave"), ("None", None), ("Psy", "None")):
            p = self.pair(fake(smooth=a), fake(2, smooth=b))
            with patch("textblatt._smooth", side_effect=AssertionError("double smoothing")):
                page = render(p, True)
            self.assertIn("No extra smoothing", page)
            self.assertEqual("Δ dB" in page, a == b)
        blocked = self.pair(fake(), fake(2, ref=None))
        html = render(blocked, False)
        self.assertIn("1/12 Oktave", html)
        self.assertNotIn("Δ dB", html)

    def test_display_axis_and_text_precision(self):
        from textblatt import render

        grid = [0.366211, 10, 20.14, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 19999.878]
        p = self.pair(fake(grid=grid), fake(1, grid=grid))
        page = render(p, True)
        for mark in ("20", "50", "100", "200", "500", "1k", "2k", "5k", "10k", "20k"):
            self.assertIn(">" + mark + "</text>", page)
        self.assertNotIn(">0.366<", page)
        self.assertNotIn(">10<", page)
        for name, amount, freq in [("README.md", "0,017 dB", "16,6 kHz"),
                                   ("README.en.md", "0.017 dB", "16.6 kHz")]:
            text = (ROOT / name).read_text("utf8")
            self.assertIn(amount, text)
            self.assertIn(freq, text)

    def test_display_small_ranges(self):
        from textblatt import render

        for grid in ([3, 4], [19.9, 20], [21, 22], [500, 2000], [21000, 22000]):
            p = self.pair(fake(grid=grid), fake(2, grid=grid))
            page = render(p, False)
            self.assertEqual(page.count("<polyline "), 2)
            self.assertNotIn("nan,", page)
            self.assertNotIn('points=""', page)
            self.assertIn("UNGEPRÜFT", page)

    def test_hz_only_drop_fractional_zeroes(self):
        from textblatt import render

        p = self.pair(fake(), fake(2))
        extra = self.pair(fake(grid=[500.125, 1999.5]), fake(2, grid=[500.125, 1999.5]))
        for en in (False, True):
            page = render(p, en)
            self.assertIn("500–2000 Hz", page)
            self.assertIn("+2.000 dB" if en else "+2,000 dB", page)
            self.assertIn(">1000<", page)
            page = render(extra, en)
            self.assertIn(">500.125<" if en else ">500,125<", page)
            self.assertIn(">1999.5<" if en else ">1999,5<", page)

    def test_reader_status_in_docs_and_ui(self):
        import textvergleich as tv

        for en, name in ((False, "README.md"), (True, "README.en.md")):
            expected = ("Text reader tested with one pair of exports from REW 5.40 Beta 156." if en
                        else "Textleser geprüft an einem Exportpaar aus REW 5.40 Beta 156.")
            self.assertEqual(tv.reader_status(en), expected)
            for path in (ROOT / name, ROOT / "CHANGELOG.md"):
                text = path.read_text("utf8")
                self.assertIn(expected, text)
                self.assertNotIn("provisional" if en else "vorläufig", text.lower())
            self.assertIn("UNVERIFIED" if en else "UNGEPRÜFT", (ROOT / name).read_text("utf8"))

    def test_report_and_strict_path(self):
        self.a.write_bytes(fake())
        self.b.write_bytes(fake(2))
        for en in (False, True):
            report, digest = self.tv.schreiben(self.a, self.b, self.root / "output", en, self.stop)
            html = report.read_text("utf8")
            self.assertEqual(compare.digest(report), digest)
            self.assertIn("UNVERIFIED" if en else "UNGEPRÜFT", html)
            self.assertIn("REW 5.40 Beta 156.", html)
            self.assertNotIn("provisional" if en else "vorläufig", html.lower())
            self.assertIn("volume" if en else "Lautstärke", html)
            self.assertIn("SYNTHETIC" if en else "KÜNSTLICH", html)
            self.assertIn("default-src 'none'", html)
            self.assertIn("@media print", html)
            self.assertIn("<svg", html)
            for marker in ("<script", "private", "before ä", "after #1", "Abschluss.json",
                           "Better", "besser", "http://", "https://"):
                self.assertNotIn(marker, html)
            self.assertEqual(list(report.parent.iterdir()), [report])
            with self.assertRaises(schleife.Warten):
                beobachten.belege(report.parent, beobachten.inventar(report.parent, self.stop))
            with self.assertRaises(ValueError):
                compare.starten(report.parent, self.root / "strict", sha256=digest)
            self.assertFalse((self.root / "strict").exists())
        self.assertEqual(self.a.read_bytes(), fake())
        self.assertEqual(self.b.read_bytes(), fake(2))

    def test_missing_and_sparse_explanation(self):
        from textblatt import render

        p = self.pair(fake(), fake(2, ref=None))
        for en in [True, False]:
            html = render(p, en)
            self.assertIn("level reference" if en else "Pegelbezug", html)
            self.assertNotIn("Δ dB", html)
        p = self.pair(fake(grid=[100, 200]), fake(2, grid=[100, 200]))
        self.assertIn("No mean", render(p, True))
        self.assertIn("Kein Mittelwert", render(p, False))

    def test_changed_during_report(self):
        from unittest.mock import patch

        self.a.write_bytes(fake())
        self.b.write_bytes(fake(2))

        def change(_pair, _en):
            self.a.write_bytes(fake(3))
            return "changed"

        folder = self.root / "unfinished"
        with patch("textblatt.render", side_effect=change), self.assertRaises(ValueError):
            self.tv.schreiben(self.a, self.b, folder, False, self.stop)
        self.assertEqual(list(folder.iterdir()), [])

    def test_explicit_combined_or_conflicting_channel(self):
        for tag in ("* Channel: L + R", "* Measurement: L+R Test", "* Channel: R\n* Measurement: P01 L"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.pair(fake(), fake(1, fields=tag))

    def test_unknown_or_different_correction(self):
        for setting in ("* SPL offset: unknown", "* SPL offset: ?", "* SPL offset: missing"):
            self.assertIsNone(self.pair(fake(fields=setting), fake(2, fields=setting)).mean)
        a = fake(fields="* C-weighting compensation: Off")
        b = fake(2, fields="* C-weighting compensation: On")
        self.assertIsNone(self.pair(a, b).delta)

    def test_no_bass_bias(self):
        grid = [20, 100, 200, *GRID, 5000]
        p = self.pair(fake(grid=grid), fake(lambda f: 10 if f < 500 else .25, grid=grid))
        assert p.mean is not None
        self.assertAlmostEqual(p.mean, .25)
        self.assertFalse(p.hint)

    def test_no_reference_in_native_style_header(self):
        """Synthetic pair using the field sequence of an older REW header, without personal data."""
        from textblatt import render

        def native(offset):
            head = ("* Measurement data measured by REW V5.40 beta 135\n"
                    "* Source: SYNTHETIC\n* Format: 256k Log Swept Sine\n"
                    "* Dated: test\n* REW Settings:\n*  C-weighting compensation: Off\n"
                    "*  Target level: 75.0 dB\n* Note: SYNTHETIC\n"
                    "* Measurement: R example\n* Smoothing: None\n"
                    "* Frequency Step: 25 Hz\n* Start Frequency: 500 Hz\n*\n"
                    "* Freq(Hz) SPL(dB) Phase(degrees)\n")
            return (head + "".join(f"{x} {75+offset} 0\n" for x in range(500, 2001, 25))).encode()

        p = self.pair(native(0), native(2))
        self.assertEqual(p.before.meta["channel"], "R")
        self.assertEqual(p.mean, 2.0)
        self.assertTrue(p.hint)
        self.assertEqual(p.delta, (2.,) * 61)
        rev = self.pair(native(2), native(0))
        self.assertEqual(rev.mean, -2.0)
        for en, label in ((False, "Pegelbezug nicht angegeben"), (True, "Level reference not specified")):
            html = render(p, en)
            self.assertIn(label, html)
            self.assertIn("Δ dB", html)
            self.assertIn("UNVERIFIED" if en else "UNGEPRÜFT", html)
            self.assertNotIn(label, render(self.pair(fake(), fake(2)), en))

    def test_no_reference_still_requires_matching_basis(self):
        from textblatt import render

        a = fake(ref=None)
        for b in (fake(2), fake(2, ref=None, smooth=None), fake(2, ref=None, grid=GRID[1:]),
                  fake(2, ref=None, fields="* SPL offset: 2 dB"), fake(2, ref=None, smooth="Var")):
            for left, right in [(a, b), (b, a)]:
                p = self.pair(left, right)
                self.assertIsNone(p.delta)
                self.assertIsNone(p.mean)
                self.assertNotIn("Δ dB", render(p, True))
        p = self.pair(fake(ref="absolute"), fake(2, ref="off"))
        self.assertIsNone(p.delta)

    def test_visible_print_label_and_continuation(self):
        from textblatt import render

        p = self.pair(fake(), fake(2))
        for en, text in ((True, "UNVERIFIED"), (False, "UNGEPRÜFT")):
            page = render(p, en)
            self.assertIn("<header><strong>" + text, page)
            self.assertNotIn("position:fixed", page)
            self.assertIn("@top-center", page)
            self.assertIn('content:"' + text, page)
            self.assertIn("@page :first", page)

    def test_stop_and_size(self):
        self.a.write_bytes(fake())
        self.b.write_bytes(fake(2))
        self.stop.set()
        out = self.root / "cancel"
        with self.assertRaises(schleife.Halt):
            self.tv.schreiben(self.a, self.b, out, False, self.stop)
        self.assertFalse(out.exists())
        self.stop.clear()
        with self.b.open("wb") as f:
            f.truncate(16 * 1024**2 + 1)
        with self.assertRaises(ValueError):
            self.tv.paar(self.a, self.b, self.stop)
