"""Synthetic preferences. Never initialise a sound device."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hoerwahl as hw


def complete(turn):
    for sign in turn.signs:
        turn.finish(turn.start(sign), True)


class Practice(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Ä"

    def new(self, size=3, joint=True):
        return hw.Practice(self.root, size, joint)

    def test_no_key_until_two_votes(self):
        s = self.new()
        first = s.current
        complete(first)
        s.seal(first, first.signs[-1])
        (before,) = self.root.rglob("*.*")
        self.assertEqual(before.name, "Start.sha256")
        self.assertRegex(before.read_bytes(), rb"^[a-f0-9]{64}\n$")
        with self.assertRaises(ValueError):
            s.reveal()
        with self.assertRaises(ValueError):
            s.seal(first, first.signs[1])
        next_turn = s.current
        self.assertTrue(set(first.signs).isdisjoint(next_turn.signs))
        with self.assertRaises(ValueError):
            next_turn.start(first.signs[0])
        complete(next_turn)
        s.seal(next_turn, next_turn.signs[0])
        self.assertEqual(list(self.root.rglob("*.*")), [before])
        report, digest = s.reveal()
        result = json.loads((report.parent / "Wahl.json").read_bytes())
        key = json.dumps(
            result["draw"], ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        self.assertEqual(hashlib.sha256(key).hexdigest(), before.read_text().strip())
        self.assertGreaterEqual(len(result["draw"]["nonce"]), 32)
        self.assertEqual(digest, hashlib.sha256(report.read_bytes()).hexdigest())
        for i, vote in enumerate(result["votes"]):
            entry = result["draw"]["sets"][i][vote["sign"]]
            self.assertEqual(vote["copy"], entry["copy"])
            self.assertEqual(vote["version"], entry["version"])
            self.assertEqual(set(vote["heard"]), set(result["draw"]["sets"][i]))
        self.assertIn("Kein Nachweis", report.read_text("utf8"))
        with self.assertRaises(ValueError):
            s.reveal()

    def test_interruption_and_stale_id(self):
        s = self.new(2, False)
        t = s.current
        one, two = t.signs
        with self.assertRaises(ValueError):
            t.start("A.wav")
        token = t.start(one)
        with self.assertRaises(ValueError):
            t.start(two)
        t.finish(token, False)
        t.finish(t.start(two), True)
        new = t.start(one)
        with self.assertRaises(ValueError):
            t.finish(token, True)
        with self.assertRaises(ValueError):
            t.finish(new, 1)
        with self.assertRaises(ValueError):
            s.seal(t, one)
        t.finish(new, True)
        replay = t.start(one)
        with self.assertRaises(ValueError):
            s.seal(t, one)
        t.finish(replay, False)
        for choice in (None, "", "EQ.wav", two + " "):
            with self.assertRaises(ValueError):
                s.seal(t, choice)
        s.seal(t, hw.NONE)
        with self.assertRaises(ValueError):
            t.start(one)
        p, _ = s.reveal()
        text = p.read_text("utf8")
        self.assertIn("Keine klare Vorliebe", text)
        self.assertIn("Nicht erhoben", text)
        self.assertNotIn("B ·", text)
        self.assertNotIn("Nicht abgehört", text)

    def test_missing_access_is_no_vote(self):
        s = self.new()
        with self.assertRaises(ValueError):
            s.unavailable(s.current)
        complete(s.current)
        s.seal(s.current, hw.NONE)
        s.unavailable(s.current)
        p, _ = s.reveal(en=True)
        data = json.loads((p.parent / "Wahl.json").read_bytes())
        self.assertIsNone(data["votes"][1])
        self.assertIn("Not auditioned", p.read_text("utf8"))
        self.assertNotIn("Not collected", p.read_text("utf8"))

    def test_repeat_compares_version_instead_of_symbol(self):
        s = self.new(2, False)
        t = s.current
        complete(t)
        s.seal(t, t.signs[0])
        path, _ = s.reveal()
        orig = path.read_bytes()
        data = json.loads((path.parent / "Wahl.json").read_bytes())
        for same in (True, False):
            other = s.repeat()
            self.assertTrue(set(t.signs).isdisjoint(other.current.signs))
            complete(other.current)
            (sign,) = [
                k
                for k, clip in other._draw["sets"][0].items()
                if (clip["version"] == data["votes"][0]["version"]) == same
            ]
            other.seal(other.current, sign)
            new, _ = other.reveal()
            self.assertIn("gleich gewählt" if same else "anders gewählt", new.read_text("utf8"))
            self.assertEqual(path.read_bytes(), orig)

    def test_changed_key_and_receipt(self):
        for change in ("receipt", "draw", "lost", "old"):
            s = self.new(3, False)
            t = s.current
            complete(t)
            s.seal(t, hw.NONE)
            path = s.folder / "Start.sha256"
            if change == "old":
                done, _ = s.reveal()
                (done.parent / "Wahl.json").write_bytes(b"{}")
                with self.assertRaises(ValueError):
                    s.repeat()
                continue
            if change == "receipt":
                path.write_bytes(b"0" * 64 + b"\n")
            elif change == "lost":
                path.unlink()
            else:
                s._draw["sets"][0][t.signs[0]]["version"] = "wrong"
            with self.assertRaises((OSError, ValueError)):
                s.reveal()
            self.assertFalse((s.folder / "Wahl.json").exists())

    def test_fixed_votes_and_report(self):
        s = self.new()
        complete(s.current)
        s.seal(s.current, s.current.signs[0])
        s._votes[0][0]["version"] = "wrong"
        with self.assertRaises(ValueError):
            s.unavailable(s.current)

        s = self.new()
        with self.assertRaises(ValueError):
            s.summary()
        complete(s.current)
        s.seal(s.current, hw.NONE)
        s.unavailable(s.current)
        report, _ = s.reveal()
        self.assertIn("Keine klare Vorliebe", s.summary())
        self.assertIn("Nicht abgehört", s.summary())
        report.write_bytes(b"Changed")
        with self.assertRaises(ValueError):
            s.summary()

    def test_all_controls_are_synthetic(self):
        s = self.new()
        complete(s.current)
        s.seal(s.current, hw.NONE)
        complete(s.current)
        s.seal(s.current, hw.NONE)
        report, _ = s.reveal()
        text = report.read_text("utf8")
        self.assertEqual(text.count("<svg "), 6)
        self.assertEqual(text.count("<polyline "), 18)
        self.assertIn("SYNTHETISCH", text)
        self.assertIn("P01 · Links", text)
        self.assertIn("P03 · Rechts", text)
        self.assertIn("5. Abklingen", text)
        self.assertIn("6. Zeitverlauf", text)
        self.assertIn("2,94", text)
        self.assertIn("1,00", text)
        self.assertIn("default-src 'none'", text)
        self.assertNotRegex(text.lower(), r"<script|https?://|<audio|<iframe|<link")

    def test_modes_and_boundaries(self):
        for size, joint in ((1, True), (4, False), (True, True), (2, 1), (2.0, False)):
            with self.assertRaises(ValueError):
                self.new(size, joint)
        s = self.new()
        with self.assertRaises(ValueError):
            s.repeat()
        other = self.new()
        complete(other.current)
        with self.assertRaises(ValueError):
            s.seal(other.current, hw.NONE)
        with self.assertRaises(ValueError):
            hw.Practice(Path("local"), 2, False)
