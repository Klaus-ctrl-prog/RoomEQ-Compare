"""Practice evidence is synthetic. A valid handover never authorises playback."""

import sys
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hoerbeleg as hb
import hoerwahl as hw


def h(data):
    return sha256(data).hexdigest()


def clip(j, level=-20.0):
    # Structural fixtures only. No loudness inference from this test pattern.
    data = bytes(6) + bytes([j, 1, 0, 2, 3, 0]) * 479998 + bytes(6)
    wav = hb.header(48000, len(data)) + data
    return hb.Copy(wav, h(wav), level, -1.0, -0.5)


def fixture(n=3):
    ids = [h(bytes([j])) for j in range(12)]
    profiles = (None, *ids[: n - 1])
    digital = hb.Render(
        ids[5], 48000, 42 * 48000, 10 * 48000, profiles, tuple(clip(x) for x in range(n)), False
    )
    controls = tuple(
        hb.Control(v, ids[6], ids[7], ids[8 + i], k, "P01", "LR", False)
        for i, (v, k) in enumerate(zip("AB", profiles[1:]))
    )
    recordings = tuple(clip(x + 5) for x in range(n))
    rows = tuple(
        hb.Proof(
            "0AB"[i], c.digest, profiles[i], None, recordings[i].digest, ids[i + 2], True, True, True
        )
        for i, c in enumerate(digital.copies)
    )
    return hb.Evidence(digital, controls, recordings, rows)


class Proof(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.e = fixture()

    def test_nonzero_edges(self):
        ref = clip(2)
        for pos in (44, 49, len(ref.data) - 6, len(ref.data) - 1):
            data = ref.data[:pos] + bytes([1]) + ref.data[pos + 1 :]
            with self.assertRaises(ValueError):
                replace(ref, data=data, digest=h(data)).check(48000, 480000)

    def test_no_key_or_roles(self):
        s = hw.Practice(self.root, 3, True, evidence=self.e)
        first = s.current
        with self.assertRaises(ValueError):
            s.anonymous()
        for sign in first.signs:
            first.finish(first.start(sign), True)
        s.seal(first, first.signs[0])
        copies = s.anonymous()
        self.assertEqual(set(copies), set(s.current.signs))
        self.assertEqual({h(c[0]) for c in copies.values()}, {c.digest for c in self.e.recordings})
        for sign, (data, key) in copies.items():
            self.assertEqual(h(data), key)
            self.assertEqual(len(data), 44 + 480000 * 6)
            self.assertNotIn(sign, first.signs)
            s.current.finish(s.current.start(sign), True)
        s.seal(s.current, s.current.signs[-1])
        self.assertEqual([p.name for p in s.folder.iterdir()], ["Start.sha256"])
        path, _ = s.reveal()
        self.assertIn("Player", path.read_text("utf8"))
        self.assertEqual(s.repeat()._draw["evidence"], s._draw["evidence"])

    def test_measurement_control(self):
        e = self.e
        a, b = e.controls
        for altered in (
            replace(b, baseline=h(b"other")),
            replace(b, setup=h(b"wrong")),
            replace(b, version="A"),
            replace(b, after=a.after),
            replace(b, after=b.baseline),
            replace(b, profile=a.profile),
            replace(b, seat="P02"),
            replace(b, channels="RL"),
            replace(b, extra_eq=True),
            replace(b, extra_eq=None),
        ):
            with self.assertRaises(ValueError):
                replace(e, controls=(a, altered)).check(3)
        with self.assertRaises(ValueError):
            replace(e, controls=(a,)).check(3)

    def test_umik_and_eq(self):
        e = self.e
        ref, a, b = e.proofs
        for modified in (
            replace(a, source_eq=None),
            replace(a, device_eq=a.source_eq),
            replace(a, device_eq="unknown"),
            replace(a, umik=None),
            replace(a, umik=ref.umik),
            replace(a, level_ok=None),
            replace(a, level_ok=1),
            replace(a, aligned=False),
            replace(a, clean=False),
            replace(a, played=b.played),
            replace(a, captured=ref.captured),
        ):
            with self.assertRaises(ValueError):
                replace(e, proofs=(ref, modified, b)).check(3)

    def test_metadata_and_peaks(self):
        e = self.e
        ref, a, b = e.recordings
        for bad in (
            replace(a, peak=-0.999),
            replace(a, gain=0.0001),
            replace(a, lufs=-20.0101),
            replace(a, lufs=float("nan")),
            replace(a, digest=b.digest),
            replace(a, data=a.data + b"LIST"),
            replace(a, data=a.data[:32] + b"unfiltered.wav" + a.data[46:]),
        ):
            updated = replace(bad, digest=h(bad.data)) if bad.data != a.data else bad
            with self.assertRaises(ValueError):
                proof = replace(e.proofs[1], captured=updated.digest)
                replace(
                    e, recordings=(ref, updated, b), proofs=(e.proofs[0], proof, e.proofs[2])
                ).check(3)

    def test_pair_and_missing_b(self):
        pair = fixture(2)
        pair.check(2)
        with self.assertRaises(ValueError):
            hw.Practice(self.root, 3, True, evidence=pair)
        e = self.e
        with self.assertRaises(ValueError):
            replace(e, recordings=e.recordings[:2]).check(3)
        with self.assertRaises(ValueError):
            replace(e, render=replace(e.render, start=1)).check(3)
        with self.assertRaises(ValueError):
            replace(e, render=replace(e.render, frames=480001)).check(3)

    def test_boundary_and_tampering(self):
        e = self.e
        ref, a, b = e.recordings
        replace(e, recordings=(ref, replace(a, lufs=-20.01), b)).check(3)
        with self.assertRaises(ValueError):
            replace(e, recordings=(ref, replace(a, lufs=-20.01), replace(b, lufs=-19.999999))).check(3)
        s = hw.Practice(self.root, 3, True, evidence=e)
        object.__setattr__(e.controls[0], "after", h(b"swap"))
        with self.assertRaises(ValueError):
            s._check()

    def test_no_role_overlap(self):
        e = self.e
        a, b = e.controls
        for item in (
            replace(a, baseline=e.render.copies[1].digest),
            replace(a, after=e.recordings[0].digest),
            replace(a, after=a.setup),
        ):
            with self.assertRaises(ValueError):
                replace(e, controls=(item, replace(b, baseline=item.baseline))).check(3)
        with self.assertRaises(ValueError):
            replace(e, proofs=(replace(e.proofs[0], umik=e.render.source), *e.proofs[1:])).check(3)

    def test_device_route_accepts_only_plain_input(self):
        e = self.e
        ref = e.render.copies[0]
        clear = replace(e.render, device=True, copies=(ref,) * 3)
        proofs = tuple(
            replace(row, device_eq=row.source_eq, source_eq=None, played=ref.digest) for row in e.proofs
        )
        replace(e, render=clear, proofs=proofs).check(3)
        with self.assertRaises(ValueError):
            replace(e, render=replace(e.render, device=True), proofs=proofs).check(3)
        with self.assertRaises(ValueError):
            replace(e, render=clear).check(3)
