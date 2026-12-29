"""Offline checks with artificial pairs only."""
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-B", "-X", "utf8"]
CMD = [str(ROOT / "compare.py"), "laeufe"]
HAS_NUMPY = find_spec("numpy") is not None


def beispiel(folder, rechts=4):
    folder.mkdir()
    model = {}
    werte = {}
    for ch, gain in (("l", -3), ("r", rechts)):
        werte["positions_eq_" + ch] = ["P1", "P2"]
        werte[ch + "_spread_db_mean"] = 1.5
        model["mode_confirmations_" + ch] = [
            {"freq_hz": 52, "classification": "mode", "decay_confirmed": False}]
        (folder / f"frequency_table_{ch}.csv").write_text(
            f"freq_hz,averaged_spl_db\n20,{60 + gain}\n100,{60 + gain}\n400,65\n2000,65\n",
            encoding="utf8")
    return {"messwerte": werte, "modellannahmen": model}


class Laeufe(unittest.TestCase):
    def setUp(self):
        ctx = tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.base = Path(ctx.name)
        self.a, self.b, self.out = [self.base / x for x in ("Ä vorher", "Privat", "Ergebnis")]
        self.old = beispiel(self.a)
        self.new = beispiel(self.b, -2)
        self.write()

    def write(self):
        for folder, data in ((self.a, self.old), (self.b, self.new)):
            (folder / "report.json").write_text(json.dumps(data), encoding="utf8")

    def command(self, *extra, ohne=False):
        return subprocess.run([*PY, *(["-S"] if ohne else []), *CMD,
                               self.a, self.b, self.out, *extra],
                              capture_output=True, encoding="utf8", timeout=25, check=False)

    def test_ohne_numpy(self):
        p = self.command(ohne=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("NumPy", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(HAS_NUMPY, "NumPy")
    def test_cli(self):
        p = self.command()
        self.assertEqual(p.returncode, 0, p.stderr)
        result = (self.out / "compare_report.json").read_text("utf8")
        html = (self.out / "compare_report.html").read_text("utf8")
        self.assertIn("4. RoomEQ-Compare", html)
        self.assertNotIn("Privat", result + html)
        self.assertNotIn(str(self.base), html)
        self.assertNotIn("<script", html.lower())
        obj = json.loads(result)
        self.assertEqual(obj["delta_kurven"]["l"]["max_delta_db"], 0.0)
        self.assertAlmostEqual(obj["delta_kurven"]["r"]["min_delta_db"], -6.0)
        for role in ("vorher", "nachher"):
            self.assertEqual(len(obj["quellen"][role]["report.json"]), 64)
        self.assertEqual(self.command().returncode, 2)
        self.assertEqual((self.out / "compare_report.json").read_text("utf8"), result)


@unittest.skipUnless(HAS_NUMPY, "NumPy")
class Eingaben(unittest.TestCase):
    write = Laeufe.write

    def setUp(self):
        Laeufe.setUp(self)
        sys.path.insert(0, str(ROOT))
        self.addCleanup(sys.path.remove, str(ROOT))
        import laeufe
        self.m = laeufe

    def test_kanal(self):
        self.new["messwerte"]["positions_eq_l"] = ["P1", str(self.base / "Geheim")]
        self.write()
        r = self.m.run_compare(self.a, self.b, self.out)
        self.assertIsNone(r.delta_l)
        self.assertFalse((self.out / "compare_delta_l.csv").exists())
        self.assertIsNone(r.spread_before_l_db)
        self.assertFalse(r.mode_comparisons_l)
        self.assertTrue(r.mode_comparisons_r)
        self.assertAlmostEqual(r.delta_r.delta_db[0], -6)
        for f in self.out.iterdir():
            self.assertNotIn("Geheim", f.read_text("utf8"))

    def test_detail(self):
        self.new["modellannahmen"]["mode_confirmations_r"][0]["freq_hz"] += 3
        self.new["modellannahmen"]["mode_confirmations_l"][0]["freq_hz"] += 3.01
        self.write()
        r = self.m.run_compare(self.a, self.b, self.out, None)
        self.assertEqual(r.mode_comparisons_r[0].freq_after_hz, 55)
        self.assertEqual(len(r.mode_comparisons_l), 2)
        self.assertEqual(r.delta_l.alignment_shift_db, 0)
        self.assertIsNone(r.align_band_hz)

    def test_kaputte_tabelle(self):
        (self.b / "frequency_table_l.csv").write_text(
            "freq_hz,averaged_spl_db\n20,Geheim\n2000,65\n", encoding="utf8")
        (self.b / "frequency_table_r.csv").unlink()
        r = self.m.run_compare(self.a, self.b, self.out)
        self.assertIsNone(r.delta_l)
        self.assertIsNone(r.delta_r)
        self.assertEqual(list(self.out.glob("*.csv")), [])
        self.assertNotIn("Geheim", str(r.notes))
        self.assertIn("frequency_table_r.csv", str(r.notes))

    def test_struktur(self):
        path = self.b / "report.json"
        for raw in ("[]", '{"messwerte":{}, "modellannahmen":{}, "messwerte":{}}',
                    '{"messwerte":{"l_spread_db_mean":true},"modellannahmen":{}}',
                    '{"messwerte":{},"modellannahmen":{"mode_confirmations_l":[{"freq_hz":9}]}}',
                    '{"messwerte":{"r_spread_db_mean":1e999},"modellannahmen":{}}'):
            path.write_text(raw, encoding="utf8")
            with self.assertRaises(ValueError):
                self.m.run_compare(self.a, self.b, self.out)
            self.assertFalse(self.out.exists())

    def test_getrennt(self):
        for folder in (self.a, self.b, self.a / "Neu", self.b / "Neu", self.base / "x" / ".." / "o"):
            with self.assertRaises((OSError, ValueError)):
                self.m.run_compare(self.a, self.b, folder)
        original = Path.lstat

        def attributes(path):
            info = original(path)
            if path != self.a / "report.json":
                return info
            return SimpleNamespace(st_mode=info.st_mode, st_nlink=links, st_file_attributes=flags)

        # Exercise both metadata checks even where the host forbids creating links.
        for links, flags in ((2, 0), (1, stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with patch.object(Path, "lstat", attributes), self.assertRaisesRegex(ValueError, "link"):
                self.m.run_compare(self.a, self.b, self.out)
            self.assertFalse(self.out.exists())

    def test_abbruch(self):
        vorher = set(self.base.iterdir())
        with (patch.object(self.m, "render_compare_html", side_effect=OSError),
              self.assertRaises(OSError)):
            self.m.run_compare(self.a, self.b, self.out)
        self.assertEqual(set(self.base.iterdir()), vorher)

    def test_wechsel(self):
        def wechsel(*args, **kwargs):
            (self.b / "frequency_table_l.csv").unlink()
            return "Test"
        with (patch.object(self.m, "render_compare_html", side_effect=wechsel),
              self.assertRaises((ValueError, OSError))):
            self.m.run_compare(self.a, self.b, self.out)
        self.assertFalse(self.out.exists())
