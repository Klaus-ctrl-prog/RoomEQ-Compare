"""Offline first use and independent demo checks."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import beobachten
import compare
import schleife


class Vorschau(unittest.TestCase):
    def test_beide_sprachen_aus_dem_paket(self):
        for lang, title, left, right, explanation in (
            ("de", "SYNTHETISCH", "-2,000", "-1,600", "Nachher minus Vorher"),
            ("en", "SYNTHETIC", "-2.000", "-1.600", "After minus Before"),
        ):
            with self.subTest(lang=lang):
                file = ROOT / "Berichte" / (lang + ".html")
                html = file.read_bytes().decode("utf8")
                neu, demo = compare.blatt(ROOT / "Beispiel", compare.DEMO, lang == "en")
                self.assertTrue(demo)
                self.assertEqual(html, neu)
                for part in (f'lang="{lang}"', title, left, right, explanation,
                             compare.DEMO, "default-src 'none'"):
                    self.assertIn(part, html)
                self.assertNotRegex(html.lower(), r"<script|\b(?:src|href)\s*=|https?://")
                self.assertIn("Berichte/" + file.name, json.loads((ROOT / "Dateiliste.json").read_bytes()))

    def test_einstieg(self):
        for name, lang in (("README.md", "de"), ("README.en.md", "en")):
            with self.subTest(name=name):
                text = (ROOT / name).read_text("utf8")
                self.assertEqual("# 4. RoomEQ-Compare 0.4.0", text.splitlines()[2])
                url = ("https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/"
                       "releases/download/v0.4.0/RoomEQ-Compare-0.4.0.zip")
                self.assertTrue(text.splitlines()[0].endswith(f"]({url})"))
                self.assertNotIn("0.3.0-dev", text)
                self.assertIn("01.01.2027" if lang == "de" else "1 January 2027", text)
                self.assertIn("Bass · Übung / Practice", text)
                self.assertIn("Vorabversion" if lang == "de" else "pre-release", text)
                self.assertNotIn("releases/download/v0.3.0", text)
                self.assertEqual(text.count(url), 1)
                self.assertIn("wohnzimmer", text)
                self.assertIn("SECURITY.md", text)
                self.assertTrue((ROOT / ".github" / "ISSUE_TEMPLATE" / ("feedback-" + lang + ".yml")).is_file())
                self.assertIn("Berichte/" + lang + ".html", text.split("~~~")[0])
                self.assertIn("CHANGELOG.md", text)
                self.assertTrue((ROOT / "CHANGELOG.md").is_file())

    def test_beispieltexte_ohne_externe_schwellen(self):
        for side in "LR":
            text = (ROOT / "Beispiel" / side / "Blatt.txt").read_text("utf8")
            self.assertIn("Hörbarkeit bleibt offen", text)
            self.assertNotIn("https://", text)
            self.assertNotIn("W5-", text)

    def test_demo_beendet_nach_stabilem_bericht(self):
        with tempfile.TemporaryDirectory() as td:
            ziel = Path(td).resolve()
            job = beobachten.Ordner(ROOT / "Beispiel", None, ziel, uebung=True)
            messages, waits = [], []
            status = schleife.lauf(ziel, job.name, job, threading.Event(),
                                   lambda code, text: messages.append(code),
                                   einmal=True, warte=waits.append, anzahl=4)
            self.assertEqual((status, messages, waits), ("ende", ["offen", "ok"], [10]))
            self.assertIsNotNone(job.bericht)
            self.assertEqual(compare.digest(job.bericht), job.blatt_hash)
            log = next(ziel.glob("*.jsonl")).read_text("utf8").splitlines()
            self.assertEqual([json.loads(line)["status"] for line in log], messages)

    def test_beobachtung_bleibt_aktiv(self):
        with tempfile.TemporaryDirectory() as td:
            calls = []
            schleife.lauf(Path(td).resolve(), "watch", lambda _: calls.append(1),
                          threading.Event(), lambda *_: None, anzahl=3, warte=lambda _: False)
            self.assertEqual(len(calls), 3)
