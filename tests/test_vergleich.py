"""Tests with local comparison curves and manifest fields, no emulated REW responses."""
from pathlib import Path
from copy import deepcopy
from itertools import product
import json
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
import compare
import nachmessung as n
import Probe


def felder():
    return dict(run_id="b"*32, dry_run=False, mic_calibration=dict(mode="file", confirmed=True,
                input_id="0"*64, path_id="1"*64, sha256="2"*64, orientation_deg=90,
                file="test_90deg.txt"), entries=[dict(status="completed", detection_status="ok",
                rew_provenance={"mic_orientation_deg":90}, qc_findings=[])])


class Herkunft(unittest.TestCase):
    def test_ohne_feld(self):
        m = felder()
        self.assertTrue(n.herkunft(m, False, plan_status=False))
        for modus, status in product([False, True], [None, False, True, "false", 0]):
            if modus or status is not False:
                self.assertRaises(ValueError, n.herkunft, m, modus, plan_status=status)
        for zustand in [1, 0, "false", None, "true"]:
            for modus in (False, True):
                self.assertRaises(ValueError, n.herkunft, dict(m, synthetisch=zustand),
                                  modus, plan_status=modus)

    def test_alle_drei(self):
        for modus in (True, False):
            for arten in product((True, False), repeat=3):
                def alle():
                    for art in arten:
                        n.herkunft(dict(felder(), synthetisch=art), modus, plan_status=modus)
                if all(art is modus for art in arten):
                    alle()
                else:
                    self.assertRaises(ValueError, alle)

    def test_signale(self):
        for extra in (dict(run_id="SYNTHETISCH-vorher"), dict(dry_run=True),
                      dict(mic_calibration=None), dict(synthetic=True), dict(entries=[])):
            self.assertRaises(ValueError, n.herkunft, felder() | extra, False, plan_status=False)
        for extra in (dict(detection_status="SYNTHETISCH"), dict(qc_findings=[{"check":"synthetisch"}]),
                      dict(notes_text="Trockenlauf"), dict(rew_provenance={"mic_orientation_deg":0})):
            m = felder()
            m["entries"][0].update(extra)
            self.assertRaises(ValueError, n.herkunft, m, False, plan_status=False)
        for k in felder()["mic_calibration"]:
            m = felder()
            del m["mic_calibration"][k]
            self.assertRaises(ValueError, n.herkunft, m, False, plan_status=False)
        for extra in (dict(mode="uncalibrated"), dict(confirmed=1), dict(sha256=""),
                      dict(file="no cal file"), dict(orientation_deg=True)):
            m = felder()
            m["mic_calibration"].update(extra)
            self.assertRaises(ValueError, n.herkunft, m, False, plan_status=False)

    def test_hinweis(self):
        # Only check the label path. No measurement is derived from these test values.
        with tempfile.TemporaryDirectory() as tmp:
            from unittest.mock import patch
            import endergebnis, seiten
            path = BASE / "Beispiel"
            plan, a, b = endergebnis.messen(path/"L")
            plan["herkunft_aus_plan"] = True
            label = "Herkunft aus dem Plan, nicht im Manifest vermerkt"
            with patch.object(endergebnis, "messen", return_value=(plan,a,b)):
                self.assertIn(label, endergebnis.blatt(path/"L")[0])
            ort = path/"Seiten/P01"
            import shutil
            kopie = shutil.copytree(ort, Path(tmp)/"P01")
            paar = kopie/"Paar.json"
            data = json.loads(paar.read_bytes())
            data["herkunft_aus_plan"] = True
            paar.write_bytes(n.bytes_von(data))
            self.assertIn(label, seiten.blatt(kopie, compare.digest(paar)))


class Report(unittest.TestCase):
    def setUp(self):
        self.p = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_demo(self):
        for en in (False, True):
            ziel = self.p / str(en)
            self.assertTrue(compare.starten(BASE/"Beispiel", ziel, sha256=compare.DEMO, en=en))
            text = (ziel/"RoomEQ-Compare.html").read_text("utf8")
            self.assertIn("SYNTHETIC" if en else "SYNTHETISCH", text)
            self.assertIn("Left · Better" if en else "Links · besser", text)
            self.assertIn("Nearby" if en else "Nahe Plätze", text)
            self.assertNotIn("Nahmittel", text)
            self.assertIn("main seat" if en else "Der Fehler sinkt am Hauptplatz", text)
            start = text.index('<article class="bandstart">')
            self.assertLess(start, text.index("Left and right difference" if en else "Abstand zwischen"))
            self.assertIn("</details></article><details open>", "".join(text.splitlines()))
            self.assertIn(".bandstart{break-inside:avoid}", text)
            self.assertNotIn("<script", text.lower())
            self.assertNotIn("http://", text)
            self.assertIn(compare.DEMO, text)
            with self.assertRaises(ValueError):
                compare.starten(BASE/"Beispiel", ziel, sha256=compare.DEMO)

    def test_regression(self):
        Probe.pruefen(self.p)

    def test_stopp(self):
        ziel = self.p / "Ausgabe"
        for h in (None,"c"*64):
            self.assertRaises(ValueError, compare.starten, BASE/"Beispiel", ziel, sha256=h)
            self.assertFalse(ziel.exists())
        ein = self.p / "Ordner"
        ein.mkdir()
        self.assertRaises(ValueError, compare.starten, ein, ziel)
        with self.assertRaises(ValueError):
            compare.lesesumme(ein / "sha.txt", ein)
        self.assertFalse(ziel.exists())

    def test_ordner(self):
        # Deliberately unordered names, no archived responses in this fixture.
        belege = {}
        for name, phase in zip(("3","1","2"), n.PHASEN):
            pfad = self.p / name
            pfad.mkdir()
            (pfad/"Archiv.json").write_bytes(phase.encode())
            belege[phase] = dict(sha256=compare.digest(pfad/"Archiv.json"), lauf=name)
        plan = {"archive":belege}
        self.assertRaises(ValueError, compare.zuordnen, self.p, None)
        self.assertEqual(compare.zuordnen(self.p,plan)["archive"]["vorher"]["ordner"],"3")
        falsch = deepcopy(plan)
        falsch["archive"]["nachher"]["sha256"] = "f"*64
        self.assertRaises(ValueError, compare.zuordnen, self.p, falsch)
        (self.p/"1/Archiv.json").write_bytes(b"vorher")
        self.assertRaises(ValueError, compare.zuordnen, self.p, plan)


class Starter(unittest.TestCase):
    def test_keine_automatische_bestaetigung(self):
        aufbau = {key: "kontrolliert" for key in n.seiten.METADATEN}
        keys = ("volume", "wall_mode")
        bisher = {}
        for status in (False, None, 1, "ja"):
            self.assertRaises(ValueError, n.kef_pruefen, None, keys, bisher, aufbau, status, False)
        self.assertRaises(ValueError, n.kef_pruefen, {}, keys, bisher, aufbau, True, True)
        self.assertRaises(ValueError, n.kef_pruefen, {}, keys, bisher, dict(aufbau, pegel="?"), True, False)
        werte, fehlt = n.kef_pruefen(None, keys, bisher, aufbau, True, False)
        self.assertEqual(sorted(keys), fehlt)
        self.assertTrue(all(werte[k] is None for k in fehlt))
        self.assertFalse(bisher)
        for snapshot in ({"wall_mode": False}, None, {"volume": 0}, {"wall_mode": False}):
            n.kef_pruefen(snapshot, keys, bisher, aufbau, True, False)
        self.assertEqual(bisher, {"volume": 0, "wall_mode": False})
        for schlecht in ({"wall_mode": True}, {"volume": 1}, {"volume": False}, [], "offen"):
            self.assertRaises(ValueError, n.kef_pruefen, schlecht, keys, bisher, aufbau, True, False)

    def test_warnungen_und_metadaten(self):
        entry = dict(rew_write="ok", metadata_findings=[],
                     qc_findings=[dict(severity="ok", check="noise_floor")])
        def review(severity, check):
            return severity != "ok" and not (severity == "warning" and check in ("clipping", "aba_drift"))
        self.assertEqual(n.qualitaet(entry, review), [])
        for k in ("aba_drift", "clipping"):
            entry["qc_findings"].append(dict(severity="warning", check=k))
        self.assertEqual(n.qualitaet(entry, review), ["aba_drift", "clipping"])
        self.assertRaises(ValueError, n.qualitaet, entry, lambda *_: True)
        for bad in ([], [None], [{}], [dict(severity="error", check="clipping")],
                    [dict(severity="warning", check="timing_reference")]):
            self.assertRaises(ValueError, n.qualitaet, dict(entry, qc_findings=bad), review)
        for bad in (None, {}, [{"field":"sampleRate"}]):
            self.assertRaises(ValueError, n.qualitaet, dict(entry, metadata_findings=bad), review)
        self.assertRaises(ValueError, n.qualitaet, dict(entry, rew_write="aus"), review)

    def test_ausgabe_aller_hinweise(self):
        p, daten = Probe.beispiel()
        beleg = {"a": {"kef_offen": ["volume"], "qc_hinweise": ["clipping"]},
                 "b": {"kef_offen": ["volume", "wall_mode"], "qc_hinweise": ["aba_drift"]}}
        with tempfile.TemporaryDirectory() as tmp:
            ziel = Path(tmp).resolve() / "Ausgabe"
            h = n.schreiben(p, daten, ziel, simulation=True, belege=beleg)
            de, uebung = compare.blatt(ziel, h, False)
            en, _ = compare.blatt(ziel, h, True)
            self.assertTrue(uebung)
            self.assertIn("not automatically verified", en)
            for text in [de, *((ziel/x).read_text("utf8") for x in
                              ("L/Blatt.txt", "R/Blatt.txt", "Seiten/P01/Anzeige.txt"))]:
                self.assertIn("nicht automatisch belegt", text)
                self.assertIn("volume, wall_mode", text)
                self.assertIn("aba_drift, clipping", text)
            index = json.loads((ziel/"Abschluss.json").read_bytes())
            del index["kef_offen"]
            (ziel/"Abschluss.json").write_bytes(n.bytes_von(index))
            self.assertRaises(ValueError, compare.blatt, ziel, n.sha(n.bytes_von(index)), False)


class Zeit(unittest.TestCase):
    def test_status(self):
        for modus in False, True:
            self.assertFalse(n.nur_pegel({"timing_qc":{"status":"OK"}}, modus))
            for feld in (None, True, [], {}, {"status":None},
                         {"status":True}, {"status":"FAIL"}, {"status":"inconclusive"},
                         {"status":"INCONCLUSIVE "}, {"status":"offen"}, {"status":[]}):
                self.assertRaises(ValueError, n.nur_pegel, {"timing_qc":feld}, modus)
            self.assertRaises(ValueError, n.nur_pegel, {}, modus)
        manifest = {"timing_qc":{"status":"INCONCLUSIVE"}}
        self.assertTrue(n.nur_pegel(manifest, False))
        self.assertRaises(ValueError, n.nur_pegel, manifest, True)
        self.assertRaises(ValueError, n.nur_pegel, manifest, 0)

    def test_hinweis_und_widerspruch(self):
        p, daten = Probe.beispiel()
        mit = {"a":{"zeit_offen": ["vorher"]}, "b":{"zeit_offen":["nachher"]}}
        with tempfile.TemporaryDirectory() as tmp:
            ziel = Path(tmp).resolve()/"Blatt"
            h = n.schreiben(p, daten, ziel, simulation=True, belege=mit)
            de, _ = compare.blatt(ziel, h, False)
            en, _ = compare.blatt(ziel, h, True)
            self.assertIn("Timing unverified", en)
            for text in [de, *((ziel/x).read_text("utf8") for x in
                              ("L/Blatt.txt", "R/Blatt.txt", "Seiten/P01/Anzeige.txt"))]:
                self.assertIn("Zeitbezug nicht belegt, nur Pegelverlauf verglichen", text)
            index = json.loads((ziel/"Abschluss.json").read_bytes())
            self.assertEqual(index.pop("zeit_offen"), ["nachher","vorher"])
            (ziel/"Abschluss.json").write_bytes(n.bytes_von(index))
            self.assertRaises(ValueError, compare.blatt, ziel, n.sha(n.bytes_von(index)), False)
