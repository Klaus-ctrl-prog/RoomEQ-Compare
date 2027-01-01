"""All fixtures here are artificial, including the files distributed as examples."""

import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import endergebnis as rule
import platzdaten as pd
import platzvergleich as pv
import schleife


class Multi(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        shutil.copytree(ROOT / "Seat-demo/EN", self.folder, dirs_exist_ok=True)
        self.goal = self.folder / "Target.txt"
        self.labels = {"p01": "Hauptplatz", "p02": "nah", "p03": "nah"}
        self.first = self.folder / "P01 L Before.txt"

    def read(self):
        return pd.load(self.folder, self.goal, self.stop)

    def result(self, batch=None, confirmed=True, roles=None):
        batch = batch or self.read()
        if roles is None:
            roles = [r.role for r in batch.items]
        return pv.evaluate(batch, roles, self.labels, confirmed, self.stop)

    def change(self, path, old, new):
        s = path.read_text("utf8")
        self.assertIn(old, s)
        path.write_text(s.replace(old, new), encoding="utf8")

    def test_demo(self):
        for lang, target in (("DE", "Ziel"), ("EN", "Target")):
            root = ROOT / "Seat-demo" / lang
            batch = pd.load(root, root / (target + ".txt"), self.stop)
            self.assertEqual(len(batch.items), 18)
            self.assertTrue(
                all(r.curve.meta["synthetic"] == "yes" for r in batch.items)
            )
            result = self.result(batch)
            self.assertTrue(result.synthetic)
            l, r = result.sides
            self.assertEqual(
                (l.channel, l.verdict, l.worst), ("L", "schlechter", ["p03"])
            )
            self.assertAlmostEqual(l.loss, 1.8)
            self.assertLess(l.means["nah"], 0)
            self.assertEqual(l.threshold, 0.125)
            self.assertAlmostEqual(l.seats[2].pair.mean, 1.8)
            self.assertTrue(l.seats[2].pair.hint)
            self.assertEqual(r.verdict, "besser")
            self.assertEqual(r.loss, -2)
            self.assertFalse(result.unknown)

    def test_agrees_with_archives(self):
        from unittest.mock import patch

        batch = self.read()
        for side in self.result(batch).sides:

            def model(key, side=side):
                return {
                    "hz": list(side.seats[0].pair.before.x),
                    "ziel": [76.0] * side.points,
                    "kurven": {
                        r.name: list(getattr(r.pair, key).y) for r in side.seats
                    },
                    "orte": {
                        name: {"rolle": role} for name, role in self.labels.items()
                    },
                }

            groups = {
                k: [p for p, r in self.labels.items() if r == k] for k in rule.GRUPPEN
            }
            with (
                patch.object(rule, "pruefen", return_value=groups),
                patch.object(rule, "grenze", return_value=(side.threshold, "")),
            ):
                answer = rule.auswerten(
                    {"wertbar": True}, model("before"), model("after"), None
                )
            self.assertEqual((side.verdict, side.reason), answer[:2])
            self.assertEqual(side.means, {k: v["delta"] for k, v in answer[2].items()})

    def test_names(self):
        self.assertEqual(
            pd.guess("Links_P23-Vorher", {}), pd.Role("p23", "L", "before")
        )
        self.assertEqual(
            pd.guess("p01", {"title": "Right after"}), pd.Role("p01", "R", "after")
        )
        self.assertEqual(pd.guess("P1 L Before", {"title": "P2 R After"}), pd.Role())
        for name in (
            "P34x BeforeAfter R2",
            "colour L+R",
            "far-rightmost left2",
            "date",
        ):
            self.assertEqual(pd.guess(name, {}), pd.Role())

    def test_assignment(self):
        self.change(self.first, "P01 L Before", "unlabeled")
        self.first.rename(self.folder / "unknown.txt")
        batch = self.read()
        result = self.result(batch)
        self.assertEqual(len(result.unknown), 1)
        self.assertTrue(all(s.threshold is None for s in result.sides))
        roles = [
            i.role if i.role.seat else pd.Role("p01", "L", "before")
            for i in batch.items
        ]
        self.assertEqual(self.result(batch, roles=roles).sides[1].verdict, "besser")

    def test_conflicting_header(self):
        self.first.rename(self.folder / "P09 R Before.txt")
        self.assertEqual(sum(bool(pd.conflict(i)) for i in self.read().items), 1)
        batch = self.read()
        self.assertTrue(self.result(batch).unknown)
        roles = [
            pd.Role("p09", "R", "before") if "P09" in i.path.name else i.role
            for i in batch.items
        ]
        self.assertTrue(self.result(batch, roles=roles).unknown)

    def test_no_goal(self):
        self.goal.unlink()
        result = self.result(pd.load(self.folder, None, self.stop))
        for s in result.sides:
            for row in s.seats:
                self.assertEqual(row.reason, "target")
                self.assertIsNotNone(row.pair.delta)
                self.assertIsNone(row.error)

    def test_no_repeat(self):
        (self.folder / "P02 R Repeat.txt").unlink()
        l, r = self.result().sides
        self.assertEqual(r.verdict, rule.OFFEN)
        self.assertEqual(r.seats[1].reason, "repeat")
        self.assertTrue(r.seats[1].pair.delta)
        self.assertIsNone(r.loss)
        self.assertEqual(l.verdict, "schlechter")

    def test_blockers(self):
        orig = self.first.read_bytes()
        for key, src, to in (
            ("smooth", "Smoothing: Variable", "Smoothing: 1/6 octave"),
            ("ref", "* Note:", "* SPL reference: unknown\n* Note:"),
            ("ref", "* Note:", "* SPL reference: relative\n* Note:"),
            ("ref", "* Note:", "* SPL offset: 2 dB\n* Note:"),
            ("weight", "compensation: Off", "compensation: On"),
        ):
            self.first.write_bytes(orig)
            self.change(self.first, src, to)
            row = self.result().sides[0].seats[0]
            self.assertEqual(row.reason, key)
            self.assertIsNone(row.pair)

    def test_ref_absent_everywhere(self):
        batch = self.read()
        self.assertTrue(all("ref" not in row.curve.meta for row in batch.items))
        self.assertTrue(self.result(batch).implicit)
        self.assertTrue(all(s.threshold is not None for s in self.result(batch).sides))
        self.assertTrue(
            all(s.threshold is None for s in self.result(batch, False).sides)
        )

    def test_realistic_grids_and_rounding(self):
        batch = self.read()
        self.assertEqual(len(batch.items[0].curve.x), 957)
        self.assertEqual(batch.items[0].curve.meta["smooth"], "var")
        self.assertTrue(
            any("11.71875000 Hz" in s.path.read_text("utf8") for s in batch.items)
        )
        for side in self.result(batch).sides:
            self.assertTrue(23000 <= side.points <= 23040)
            self.assertGreaterEqual(side.band[0], 20.141602)
            self.assertLessEqual(side.band[1], 20000)
        self.change(self.first, "20.141602,", "20.141605,")
        self.assertEqual(self.result().sides[0].verdict, "schlechter")

    def test_no_common_band(self):
        self.goal.write_text("21000 0\n22000 1\n", encoding="utf8")
        self.assertTrue(all(side.reason == "grid" for side in self.result().sides))

    def test_sparse_goal(self):
        import platzraster as grid

        self.goal.write_text(
            "* Measurement data measured by REW V5.40\n* Note: SYNTHETIC\n* Freq(Hz) SPL(dB)\n500 76\n1000 76\n2000 76\n",
            encoding="utf8",
        )
        batch = self.read()
        for side in self.result(batch).sides:
            self.assertIsNotNone(side.threshold)
            self.assertTrue(500 <= side.band[0] < side.band[1] <= 2000)
        with self.assertRaises(ValueError):
            grid.value(batch.target.curve, 499)

    def test_plain_house_and_explicit_offset(self):
        import platzblatt as view
        import platzraster as grid

        self.goal.write_text("! Test\n100, 6\n1000, 0\n10000, -4\n", encoding="utf8")
        b = self.read()
        self.assertAlmostEqual(grid.value(b.target.curve, 100**0.5 * 1000**0.5), 3)
        pending = self.result(b)
        self.assertTrue(pending.relative)
        self.assertEqual(pending.sides[0].seats[0].reason, "relative")
        r = pv.evaluate(
            b, [s.role for s in b.items], self.labels, True, self.stop, "offset"
        )
        self.assertEqual(r.level, 76)
        self.assertTrue(all(s.threshold for s in r.sides))
        html = view.render(r, True, self.stop)
        self.assertIn("selected addition +76.0", html)
        self.assertIn("7,680 per decade", html)
        self.assertIn("as exported", html)
        self.assertEqual(
            r.sides[0].seats[0].pair.mean, pending.sides[0].seats[0].pair.mean
        )

    def test_normalized_export(self):
        self.change(self.goal, "76.0000", "0.0000")
        r = self.result()
        self.assertTrue(r.relative)
        self.assertFalse(any(s.threshold for s in r.sides))
        b = self.read()
        r = pv.evaluate(
            b, [s.role for s in b.items], self.labels, True, self.stop, "offset"
        )
        self.assertAlmostEqual(r.sides[0].loss, 1.8)

    def test_conflicting_target_levels(self):
        self.change(self.first, "76.0 dB", "73.0 dB")
        self.goal.write_text("20 6\n1000 0\n20000 -4\n", encoding="utf8")
        b = self.read()
        r = pv.evaluate(
            b, [s.role for s in b.items], self.labels, True, self.stop, "offset"
        )
        self.assertIsNone(r.level)
        self.assertEqual(r.sides[0].seats[0].reason, "anchor")

    def test_wrong_units_and_invalid_house(self):
        import platzraster as grid

        for bad in (
            "* Freq(Hz) SPL(dBFS)\n20 3\n100 0",
            "20 1\n20 2",
            "50 0\n20 1",
            "20 0\n200 NaN",
            "20 5\n",
            "20 3\n100 0 7",
        ):
            self.goal.write_text(bad, encoding="utf8")
            with self.assertRaises(ValueError):
                grid.read_target(self.goal, self.stop)
        self.change(self.first, "SPL(dB)", "SPL(dBFS)")
        self.assertTrue(self.result().unknown)

    def test_goal_and_repeat_checks(self):
        self.change(self.goal, "* Note:", "* SPL reference: relative\n* Note:")
        self.assertFalse(any(s.threshold for s in self.result().sides))
        self.change(self.goal, "* SPL reference: relative\n", "")
        self.change(
            self.folder / "P03 L Repeat.txt", "Smoothing: Variable", "Smoothing: None"
        )
        self.assertEqual(self.result().sides[0].seats[2].reason, "smooth")

    def test_ambiguous(self):
        p = self.folder / "P01 L extra before.txt"
        shutil.copyfile(self.first, p)
        batch = self.read()
        self.assertEqual(self.result(batch).sides[0].seats[0].reason, "ambiguous")
        roles = [pd.Role(phase=pd.SKIP) if x.path == p else x.role for x in batch.items]
        self.assertEqual(self.result(batch, roles=roles).skipped, [p])

    def test_copy_with_different_header(self):
        self.change(self.folder / "P01 L Repeat.txt", "80.6250", "80.5000")
        self.assertEqual(self.result().sides[0].seats[0].reason, "copy")

    def test_unconfirmed_and_missing_roles(self):
        self.assertTrue(
            all(s.reason == "setup" for s in self.result(confirmed=False).sides)
        )
        self.labels.clear()
        side = self.result().sides[0]
        self.assertEqual(side.reason, "roles")
        self.assertEqual(side.worst, ["p03"])

    def test_synthetic_mixed(self):
        self.change(self.first, "SYNTHETIC", "unnamed")
        self.assertTrue(all(s.reason == "mix" for s in self.result().sides))

    def test_changed(self):
        batch = self.read()
        self.change(self.first, "80.5000", "82.0000")
        with self.assertRaises(ValueError):
            self.result(batch)

    def test_inventory_change(self):
        batch = self.read()
        (self.folder / "missing.txt").write_bytes(b"?")
        with self.assertRaises(ValueError):
            self.result(batch)
        self.assertTrue(self.result().unknown)

    def test_demo_requires_original_files(self):
        self.assertTrue(pd.is_demo(self.read(), True))
        self.change(self.first, "80.5000", "81.2000")
        self.assertFalse(pd.is_demo(self.read(), True))

    def test_floor_and_ties(self):
        for name, old, new in (
            ("P01 L Repeat", "80.6250", "80.5100"),
            ("P02 L Repeat", "80.0250", "79.9100"),
            ("P03 L Repeat", "79.4250", "79.3100"),
            ("P02 L After", "77.2000", "81.7000"),
        ):
            self.change(self.folder / (name + ".txt"), old, new)
        side = self.result().sides[0]
        self.assertEqual(side.threshold, 0.1)
        self.assertEqual(set(side.worst), {"p02", "p03"})

    def test_wrong_target(self):
        self.goal.write_bytes(b"not a curve")
        self.assertEqual(self.result().sides[0].seats[0].reason, "badtarget")

    def test_bilingual_report(self):
        import platzblatt as pp

        batch = self.read()
        for en, words in [
            (False, ["Größter Verlust", "Schlechter", "+1,800"]),
            (True, ["Largest loss", "Worse", "+1.800"]),
        ]:
            html = pp.render(self.result(batch), en, self.stop)
            for word in words:
                self.assertIn(word, html)
            self.assertEqual(html.count("<details>"), 6)
            self.assertEqual(html.count('<details class="method">'), 2)
            self.assertIn("20 Hz to 20 kHz" if en else "20 Hz bis 20 kHz", html)
            self.assertIn(
                " · Repeat threshold " if en else " · Grenze aus Wiederholung ", html
            )
            overview = html.split('<details class="method">')[0]
            self.assertNotIn("7,680" if en else "7.680", overview)
            self.assertIn("+1.8 dB" if en else "+1,8 dB", overview)
            self.assertNotIn("+1.800" if en else "+1,800", overview)
            self.assertNotIn(str(self.folder), html)
            self.assertNotIn("Before.txt", html)
            self.assertNotIn("<script", html)
            self.assertEqual(html.count('class="loss"'), 1)
        self.assertIn("Repeat", pp.word("repeat", True))
        self.assertEqual(
            len(pp.WHY),
            len([k for k in pp.WHY if pp.why(k, False) and pp.why(k, True)]),
        )

    def test_open_report(self):
        import platzblatt as pp

        self.change(self.first, "* Note:", "* SPL reference: relative\n* Note:")
        result = self.result()
        html = pp.render(result, True, self.stop)
        self.assertIn("Conflicting level reference", html)
        self.assertIn("Loss unknown", html)
        self.assertNotIn("Größter Verlust", html)

    def test_no_export_in_source_or_after_change(self):
        import platzblatt as pp

        batch = self.read()
        result = self.result(batch)
        with self.assertRaises(ValueError):
            pp.save(batch, result, self.folder, False, self.stop)
        with tempfile.TemporaryDirectory() as td:
            name, digest = pp.save(batch, result, Path(td).resolve(), True, self.stop)
            self.assertEqual(pd.hashlib.sha256(name.read_bytes()).hexdigest(), digest)
            self.change(self.goal, "76.0000", "75.1000")
            with self.assertRaises(ValueError):
                pp.save(batch, result, Path(td).resolve(), True, self.stop)
            self.assertEqual(len(list(Path(td).rglob("*.html"))), 1)

    def test_markup_is_escaped(self):
        import platzblatt as pp

        for p in list(self.folder.glob("P01*")):
            self.change(p, "P01", "")
            self.change(p, "* Note", "* Seat: <b>guest</b>\n* Note")
            p.rename(self.folder / p.name[4:])
        self.labels["<b>guest</b>"] = self.labels.pop("p01")
        result = self.result()
        text = pp.render(result, True, self.stop)
        self.assertIn("&lt;b&gt;guest&lt;/b&gt;", text)
        self.assertNotIn("<b>guest</b>", text)

    def test_cancelled(self):
        self.stop.set()
        with self.assertRaises(schleife.Halt):
            self.read()


if __name__ == "__main__":
    unittest.main()
