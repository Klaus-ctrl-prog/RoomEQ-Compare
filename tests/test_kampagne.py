"""Künstliche Kampagnenberichte. Keine Aufnahme und kein Zugriff auf REW."""

import base64
from importlib.util import find_spec
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(ROOT / "compare.py"), "kampagne"]


def bericht(pegel=0, streuung=0, *, positionen=True, lauf="a"):
    basis = [
        dict(
            uuid=f"u{i}",
            position=f"Pos{i}",
            titel=f"[SPATIAL x] Pos{i}",
            freqStep=1,
            ppo=None,
            startFreq=1,
            glaettung="None",
            ir_fenster=dict(
                leftWindowType="A",
                rightWindowType="B",
                leftWindowWidthms=125,
                rightWindowWidthms=500,
                addFDW=False,
                addMTW=False,
                refTimems=i,
            ),
        )
        for i in (1, 2)
    ]
    bounds = (20, 60, 200, 800, 3000, 10000, 20000)
    labels = ("Tiefbass", "Bass", "Grundton", "Mitten", "Höhen", "Brillanz")
    bands = []
    for i, name in enumerate(labels):
        level = pegel if i == 1 else 0
        bands.append(
            dict(
                bereich=name,
                von_hz=bounds[i],
                bis_hz=bounds[i + 1],
                relativpegel_db=[level - streuung / 2, level + streuung / 2],
                streuung_db=streuung,
            )
        )
    aw = dict(
        beurteilbar=True,
        art="positionen" if positionen else "wiederholbarkeit",
        bezug_hz=[500, 2000],
        bereiche=bands,
        datengrundlage=basis,
    )
    return dict(
        lauf=lauf, kalibrierdatei="test.txt" if positionen else None, geraete={"ausgang": "test"}, auswertung=aw
    )


class Kommando(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.files = []
        for n, db in enumerate([0, 2, 1, -2]):
            f = self.folder / f"kampagne_{n}.json"
            f.write_text(json.dumps(bericht(db, lauf=str(n))), encoding="utf8")
            self.files.append(f)

    def run_cli(self, *args, code=0):
        result = subprocess.run([*PY, *args], capture_output=True, check=False, timeout=20)
        out = (result.stdout + result.stderr).decode("utf8")
        self.assertEqual(result.returncode, code, out)
        self.assertNotIn("Traceback", out)
        return out

    def test_ohne_numpy(self):
        out = self.folder / "neu.json"
        a, b, c, d = self.files
        self.assertIn("VORLÄUFIG", self.run_cli(a, b))
        self.assertIn("louder", self.run_cli(a, b, "--en"))
        self.assertNotIn("VORLÄUFIG", self.run_cli(a, b, "--null", c, d, "--json", out))
        j = json.loads(out.read_bytes())
        self.assertEqual(j["bereiche"][1]["urteil"], "keine belegte Änderung")
        self.assertEqual(j["bereiche"][1]["schwelle_db"], 3)
        old = out.read_bytes()
        self.run_cli(a, b, "--json", out, code=2)
        self.assertEqual(old, out.read_bytes())
        self.run_cli(a, a, code=2)
        self.run_cli(a, b, "--null", c, c, code=2)

    def test_vorschlag_ist_keine_auswertung(self):
        text = self.run_cli("--ordner", self.folder)
        self.assertIn("Vorschlag", text)
        self.assertIn(self.files[-1].name, text)
        self.assertIn(self.files[-2].name, text)
        self.assertNotIn(self.files[0].name, text)
        self.assertNotIn("Urteil", text)
        self.run_cli(code=2)
        self.run_cli(self.files[0], code=2)
        with tempfile.TemporaryDirectory() as empty:
            self.run_cli("--ordner", empty, code=2)

    def test_ungueltige_datei_bleibt_unveraendert(self):
        f, g = self.files[:2]
        out = self.folder / "a.json"
        for data in (b'{"a":2,"a":1}', b'{"x":NaN}', b"[]", b"{", b'{"auswertung":true}'):
            f.write_bytes(data)
            self.run_cli(f, g, "--json", out, code=2)
            self.assertFalse(out.exists())
            self.assertEqual(f.read_bytes(), data)


class Vergleich(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, "path", [str(ROOT), *sys.path]):
            import kampagne

            cls.k = kampagne

    def test_fehlende_glaettung_fenster_und_nullbeleg(self):
        for feld, wert in (("glaettung", None), ("ir_fenster.leftWindowWidthms", -1)):
            a = bericht()
            for d in a["auswertung"]["datengrundlage"]:
                if feld.startswith("ir_fenster"):
                    d["ir_fenster"]["leftWindowWidthms"] = wert
                else:
                    d[feld] = wert
            with self.subTest(feld=feld):
                self.assertFalse(self.k.vergleiche(a, a).vergleichbar)
        a, b, c, d = [bericht() for _ in range(4)]
        c.pop("geraete")
        v = self.k.vergleiche(a, b, null=(c, d, "Null"))
        self.assertIn("Geräte", " ".join(v.hinweise))

    def test_mehrdeutiger_alttitel(self):
        a = bericht()
        for d in a["auswertung"]["datengrundlage"]:
            del d["position"]
        a["auswertung"]["datengrundlage"][0]["titel"] += " [SPATIAL y] Pos7"
        self.assertFalse(self.k.vergleiche(a, bericht()).vergleichbar)

    def test_modus_nicht_mischen(self):
        a, b = bericht(), bericht()
        a["synthetisch"] = True
        self.assertFalse(self.k.vergleiche(a, b).vergleichbar)
        b["synthetisch"] = True
        v = self.k.vergleiche(a, b)
        self.assertTrue(v.vergleichbar)
        self.assertIn("SYNTHETISCH", str(v.hinweise))

    def test_grenzen(self):
        for delta, spread, erwartet in (
            (0, 0, "keine belegte Änderung"),
            (1, 0, "keine belegte Änderung"),
            (-1.01, 0, "leiser"),
            (2, 2, "keine belegte Änderung"),
            (2.1, 2, "lauter"),
        ):
            v = self.k.vergleiche(bericht(0, spread), bericht(delta))
            self.assertTrue(v.vergleichbar, v.gruende)
            self.assertEqual(v.bereiche[1]["urteil"], erwartet)
            self.assertEqual(v.bereiche[1]["schwelle_db"], max(1, spread))
        a = bericht()
        b = bericht(3)
        b["auswertung"]["bereiche"][1].update(relativpegel_db=[None, None], streuung_db=None)
        v = self.k.vergleiche(a, bericht(2), null=(a, b, "A B"))
        self.assertEqual(v.bereiche[1]["urteil"], "keine Daten")
        json.dumps(self.k.als_json(v), allow_nan=False)

    def test_positionen_alt_und_neu(self):
        a, b = bericht(), bericht()
        rows = b["auswertung"]["datengrundlage"]
        rows.reverse()
        self.assertTrue(self.k.vergleiche(a, b).vergleichbar)
        del rows[0]["position"]
        self.assertFalse(self.k.vergleiche(a, b).vergleichbar)
        del rows[1]["position"]
        v = self.k.vergleiche(a, b)
        self.assertTrue(v.vergleichbar)
        self.assertIn("Titel", str(v.hinweise))
        rows[1]["titel"] = "[SPATIAL x] Pos10"
        self.assertFalse(self.k.vergleiche(a, b).vergleichbar)
        self.assertFalse(self.k.vergleiche(a, bericht(), null=(a, b, "A B")).vergleichbar)

    def test_grundlage_ungueltig_auch_beidseitig(self):
        for field, value in (
            ("beurteilbar", "ja"),
            ("bezug_hz", []),
            ("bereiche", []),
            ("datengrundlage", []),
            ("art", ""),
        ):
            a = bericht()
            a["auswertung"][field] = value
            self.assertFalse(self.k.vergleiche(a, a).vergleichbar, field)
        for field, value in (
            ("freqStep", True),
            ("ir_fenster", []),
            ("glaettung", False),
            ("position", "Pos1"),
            ("uuid", "u1"),
        ):
            a = bericht()
            for d in a["auswertung"]["datengrundlage"]:
                d[field] = value
            self.assertFalse(self.k.vergleiche(a, a).vergleichbar, field)
        for field, value in (
            ("relativpegel_db", [1]),
            ("streuung_db", -1),
            ("streuung_db", True),
            ("streuung_db", 0.001),
            ("relativpegel_db", [False, 0]),
            ("bereich", "Bass"),
        ):
            a = bericht()
            a["auswertung"]["bereiche"][0][field] = value
            self.assertFalse(self.k.vergleiche(a, a).vergleichbar, field)

    def test_geraete_und_nullvergleich(self):
        a, b = bericht(), bericht()
        b["geraete"] = {"ausgang": "other"}
        self.assertFalse(self.k.vergleiche(a, b).vergleichbar)
        c = bericht()
        del c["geraete"]
        self.assertIn("Geräte", str(self.k.vergleiche(a, c).hinweise))
        self.assertFalse(self.k.vergleiche(c, a, null=(c, b, "N")).vergleichbar)
        self.assertFalse(self.k.vergleiche(a, bericht(positionen=False)).vergleichbar)
        v = self.k.vergleiche(bericht(positionen=False), bericht(positionen=False))
        self.assertIn("Funktionstest", " ".join(self.k.seite(v)))


@unittest.skipUnless(find_spec("numpy"), "Optional raw calculation needs NumPy")
class Auswertung(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(sys, "path", [str(ROOT), *sys.path]):
            import kampagne_auswertung

            cls.k = kampagne_auswertung

    def roh(self):
        rows = bericht()["auswertung"]["datengrundlage"]
        for i, d in enumerate(rows):
            values = [60 + i * 4 + (8 * i if 20 <= hz < 60 else 0) for hz in range(5, 20001, 5)]
            mag = base64.b64encode(struct.pack(">4000f", *values)).decode()
            d["fr"] = dict(startFreq=5, freqStep=5, magnitude=mag, smoothing="None", unit="SPL")
        return rows

    def test_energie_streuung_gesamtpegel(self):
        import numpy as np

        self.assertAlmostEqual(
            self.k.bandpegel(np.array([100, 150]), np.array([0.0, -300.0]), 60, 200), -3.01029995664
        )
        for repeat in (True, False):
            curves = self.k.lies_kurven(self.roh())
            v = self.k.auswerten(curves, repeat)
            self.assertTrue(v.beurteilbar, v.grund)
            self.assertAlmostEqual(v.gesamtpegel_unterschied_db, 4)
            self.assertAlmostEqual(v.bereiche[0]["streuung_db"], 8)
            self.assertAlmostEqual(v.bereiche[1]["streuung_db"], 0)
            self.assertEqual(v.bereiche[0]["urteil"], "schwankt stark" if repeat else "ortsabhängig")
            self.assertNotIn("spl", v.datengrundlage[0])
            json.dumps(self.k.als_json(v), allow_nan=False)
            self.assertFalse(self.k.auswerten(curves[:1], repeat).beurteilbar)
            curves[0]["f"] += 1
            self.assertFalse(self.k.auswerten(curves, repeat).beurteilbar)

    def test_gespeicherte_antworten(self):
        rows = self.roh()
        out = self.k.aus_antworten(rows, False)
        self.assertTrue(out["beurteilbar"])
        self.assertEqual([d["position"] for d in out["datengrundlage"]], ["Pos1", "Pos2"])
        rows[1]["position"] = "Pos1"
        with self.assertRaises(ValueError):
            self.k.aus_antworten(rows, False)
        self.assertEqual(self.k.aus_antworten(rows, True)["art"], "wiederholbarkeit")
        rows[1]["ir_fenster"]["rightWindowWidthms"] = 123
        with self.assertRaises(ValueError):
            self.k.aus_antworten(rows, True)

    def test_rohdaten_widerspruch(self):
        for key, value in (("unit", "dBFS"), ("smoothing", "1/3"), ("ppo", 24), ("freqStep", 0)):
            rows = self.roh()
            rows[0]["fr"][key] = value
            with self.assertRaises((ValueError, RuntimeError)):
                self.k.lies_kurven(rows)
        for key in ("position", "uuid", "ir_fenster", "fr"):
            rows = self.roh()
            del rows[0][key]
            with self.assertRaises(ValueError):
                self.k.lies_kurven(rows)
