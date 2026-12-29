"""Offline, synthetic distortion packages. No live connection or private identifiers."""

import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import klirr
from klirr.exceptions import RewDistortionError
from klirr.parsers.distortion import HEADERS, TYPE


def uid(n):
    return f"aaaaaaaa-bbbb-cccc-dddd-{n:012x}"


def package(p, n=1, *, check=True, offset=0.0, noise=-85):
    def write(name, doc):
        (p / name).write_text(json.dumps(doc), encoding="utf8")

    def table(unit, rows):
        return {
            "type": TYPE,
            "measurement": "privat",
            "columnHeaders": list(HEADERS[unit]),
            "data": rows,
        }

    ref = {"uuid": uid(n), "title": "privat"}
    docs = {
        "version": {"message": "5.40 Beta 135 API 0.9.8"},
        "measurement_list": {"1": ref},
        "summary": dict(
            **ref,
            rewVersion="V5.40 beta 135",
            sampleRate=48000,
            startFreq=10,
            endFreq=20000,
            date="2026-Jan-01 00:00:00",
            splOffsetdB=120,
        ),
        "distortion_dbfs": table("dBFS", [[20, -10, -50, noise, -50], [80, -10, 0, -85]]),
        "distortion_pct": table(
            "percent", [[20, -10, 1, 100 * 10 ** ((noise + 10) / 20), 1], [80, -10, 0, 0.01778]]
        ),
    }
    write("manifest.json", {"uuid": uid(n), "responses": {r: {"file": r + ".json"} for r in docs}})
    for name, doc in docs.items():
        write(name + ".json", doc)
    if check:
        write("dBr.json", table("dBr", [[20, -10, -40 + offset, noise + 10, -40], [80, -10, -75]]))


def hashes(p):
    return {x.name: sha256(x.read_bytes()).hexdigest() for x in p.iterdir()}


class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        package(self.p)
        self.s = klirr.Sweep(uid(1), "serie", "P01", "L", "vorher", "ohne", 72.0, 262144)
        self.expected = hashes(self.p)

    def read(self, s=None):
        return klirr.read(self.p, expected=self.expected, archived=self.s, target=s or self.s)

    def edit(self, name, change):
        path = self.p / (name + ".json")
        doc = json.loads(path.read_bytes())
        change(doc)
        path.write_text(json.dumps(doc), encoding="utf8")

    def test_values_are_distinct_from_evidence(self):
        with patch("socket.socket", side_effect=AssertionError):
            x = klirr.read(self.p)
            self.assertFalse(x.bound)
            self.assertIsNone(x.crosscheck)
            self.assertEqual(x.curve.points[0].rew_harmonics_pct[2], 1)
            self.assertNotIn("privat", klirr.summary(x))
            self.assertNotIn(uid(1), klirr.summary(x))
            y = self.read()
            self.assertTrue(y.bound)
            assert y.crosscheck is not None
            self.assertEqual(y.crosscheck["points_compared"], 1)
            self.assertEqual(y.notes[0], ())
            self.assertIn("NO_HARMONICS", y.notes[1])
            self.assertEqual(self.expected, hashes(self.p))

    def test_binding(self):
        for field, value in (
            ("uuid", uid(2)),
            ("seat", "P02"),
            ("channel", "R"),
            ("series", "aaa"),
            ("run", "nachher"),
            ("eq", "B"),
            ("level_db_spl", 71),
            ("samples", 131072),
        ):
            with self.subTest(field), self.assertRaises(ValueError):
                self.read(replace(self.s, **{field: value}))
        for field in ("level_db_spl", "samples"):
            self.s = replace(self.s, **{field: None})
            a = self.read()
            self.assertFalse(a.bound)
            self.assertEqual(len(a.curve.points), 2)

    def test_changed_bytes_and_same_title(self):
        with (self.p / "distortion_pct.json").open("ab") as f:
            f.write(b" ")
        with self.assertRaises(ValueError):
            self.read()
        package(self.p, 2)
        self.expected = hashes(self.p)
        with self.assertRaises(ValueError):
            self.read()

    def test_countercheck(self):
        for d, errors in ((0.049, 0), (0.05, 0), (0.051, 1)):
            package(self.p, offset=d)
            self.expected = hashes(self.p)
            checked = self.read().crosscheck
            assert checked is not None
            self.assertEqual(checked["inconsistent_points"], errors)
        (self.p / "dBr.json").unlink()
        self.expected = hashes(self.p)
        self.assertFalse(self.read().bound)

    def test_noise(self):
        for noise in (-30, -50, -49):
            package(self.p, noise=noise)
            self.expected = hashes(self.p)
            self.assertTrue(self.read().notes[0])

    def test_noise_per_harmonic(self):
        for noise, flag in (
            (-49, "H2_IN_NOISE"),
            (-50, "H2_IN_NOISE"),
            (-51, "H2_LOW_MARGIN"),
            (-69.999, "H2_LOW_MARGIN"),
            (-70, None),
            (-70.001, None),
        ):
            with self.subTest(noise=noise):
                package(self.p, noise=noise)
                self.expected = hashes(self.p)
                result = self.read()
                self.assertEqual(result.notes[0], (flag,) if flag else ())
                self.assertNotIn("H2_LOW_MARGIN", result.notes[1])
                for en, text in [(False, "H2 nicht beurteilbar"), (True, "H2 not assessable")]:
                    row = klirr.summary(result, en).splitlines()[3]
                    self.assertEqual(text in row, flag is not None)
                    self.assertIn("H2=1", row)
                self.assertEqual(hashes(self.p), self.expected)
        point = replace(
            result.curve.points[0],
            noise_dbfs=-71,
            harmonics_dbfs={2: -50, 3: -70, 4: -71},
            rew_harmonics_pct={2: 1, 3: 0.1, 4: 0.089},
        )
        self.assertEqual(klirr._notes(point, {"flags": []}), ("H3_LOW_MARGIN", "H4_IN_NOISE"))

    def test_reject_roles_units_grid(self):
        cases = [
            ("manifest", lambda a: a["responses"].pop("summary")),
            ("manifest", lambda a: a["responses"]["summary"].update(file="../a")),
            ("manifest", lambda a: a["responses"]["summary"].update(file="version.json")),
            ("summary", lambda a: a.update(uuid=uid(3))),
            ("distortion_dbfs", lambda a: a.update(columnHeaders=list(HEADERS["percent"]))),
            ("distortion_pct", lambda a: a["data"][1].__setitem__(0, 81)),
            ("distortion_dbfs", lambda a: a["data"][1].__setitem__(0, 20)),
            ("dBr", lambda a: a["data"][0].pop()),
            ("dBr", lambda a: a["data"][1].__setitem__(0, 90)),
        ]
        for name, change in cases:
            package(self.p)
            self.edit(name, change)
            self.expected = hashes(self.p)
            with self.subTest(name), self.assertRaises((RewDistortionError, ValueError)):
                self.read()

    def test_limit_and_truncation(self):
        path = self.p / "summary.json"
        for data in (b"{", b"x" * (5 * 1024 * 1024 + 1)):
            path.write_bytes(data)
            with self.assertRaises((RewDistortionError, ValueError)):
                klirr.read(self.p)

    def test_link(self):
        try:
            os.link(self.p / "summary.json", self.p / "link")
        except PermissionError:
            self.skipTest("Hard link creation unavailable")
        with self.assertRaises(ValueError):
            klirr.read(self.p)

    def symlink(self, name, target):
        path = self.p / name
        path.replace(target)
        try:
            path.symlink_to(target)
        except OSError as err:
            if getattr(err, "winerror", 0) == 1314 or isinstance(err, PermissionError):
                self.skipTest("Symlink creation unavailable")
            raise
        with self.assertRaises(ValueError):
            klirr.read(self.p)

    def test_manifest_link(self):
        self.symlink("manifest.json", self.p / "outside-name")

    def test_internal_link(self):
        self.symlink("summary.json", self.p / "other-name")

    def test_external_link(self):
        with tempfile.TemporaryDirectory() as folder:
            self.symlink("summary.json", Path(folder) / "elsewhere")

    def test_reparse_guard_on_all_roles(self):
        from types import SimpleNamespace

        for name in self.expected:
            lstat = Path.lstat

            def attribute(path, name=name, lstat=lstat):
                st = lstat(path)
                if path == self.p / name:
                    return SimpleNamespace(st_mode=st.st_mode, st_file_attributes=1024)
                return st

            with (
                self.subTest(name),
                patch.object(Path, "lstat", attribute),
                self.assertRaises(ValueError),
            ):
                klirr.read(self.p)

    def test_changed_while_reading(self):
        real = klirr._read_named

        def swap(root, name, limit):
            data = real(root, name, limit)
            if name == "summary.json":
                with (self.p / name).open("ab") as f:
                    f.write(b" ")
            return data

        with patch.object(klirr, "_read_named", swap), self.assertRaises(ValueError):
            klirr.read(self.p)
