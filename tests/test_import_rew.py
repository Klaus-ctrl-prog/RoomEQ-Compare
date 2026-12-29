"""Synthetic data only. The tests never use REW or hardware."""

import contextlib
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_archiv import digest, packed, store, archiv, mk
import import_rew as imp

ROOT = Path(__file__).resolve().parents[1]
CAL = "1000001_90deg.txt"
DATA = b"SERNO: 1000001\n20 0\n"


def bauen(root, channels=("L", "R"), aba=False, cal=None, raw=DATA, adjust=None):
    """Create a self-contained archive. cal is metadata only, never read here."""
    root.mkdir()
    chain = dict(
        driver="JAVA",
        java_input_device="TEST",
        java_input_channel="L",
        sample_rate=48000,
        input_cal=dict(
            currentInputSelection="L",
            separateCalFileForEachInput=False,
            calDataAllInputs=dict(calFilePath=str(cal or "")),
        ),
    )
    key, path = mk._input(chain)
    mic = dict(input_id=key, path_id=mk._digest(path), mode="uncalibrated", confirmed=True, orientation_deg=90)
    if cal:
        mic.update(mode="file", file=CAL, serial="1000001", sha256=digest(raw))
    m = dict(
        entries=[],
        profile="wohnzimmer",
        manifest_version=2,
        dry_run=False,
        synthetisch=True,
        run_id="demo",
        block=3 if aba else 1,
        mic_calibration=mic,
        timing_qc={"status": "OK"},
    )
    samples = [0.0] * 12000
    samples[6000] = 1.0
    dt = 1 / 48000
    impulse = dict(data=packed(*samples), sampleInterval=dt, startTime=-0.125, sampleRate=48000)
    ident = digest(f"-0.125|{dt!r}|True|".encode() + struct.pack("<12000d", *samples))
    payloads = {}
    for i, ch in enumerate(channels):
        uid = f"aaaaaaaa-bbbb-cccc-dddd-{i:012x}"
        title = f"ABA_B_{ch}_P01" if aba else "P01_" + ch
        item = dict(
            uuid=uid,
            measurement_name=title,
            channel=ch,
            position_id="P01",
            status="completed",
            aba_state="B" if aba else None,
            rew_chain=chain,
            rew_provenance=dict(identitaet=dict(date="test", ir_sha256=ident), mic_orientation_deg=90),
        )
        m["entries"].append(item)
        meta = dict(
            uuid=uid,
            title=title,
            date="test",
            startFreq=1,
            endFreq=2101,
            sampleRate=48000,
            micCalPath=str(cal or "No cal file"),
            soundcardCalPath="Not applicable",
        )
        fr = dict(
            magnitude=packed(*([57 + i] * 2101)),
            phase=packed(*([10 + i] * 2101)),
            freqStep=1,
            startFreq=1,
            unit="SPL",
            smoothing="None",
        )
        w = dict(
            leftWindowType="A",
            rightWindowType="A",
            leftWindowWidthms=125,
            rightWindowWidthms=500,
            refTimems=0.0,
            addFDW=False,
            addMTW=False,
        )
        obj = dict(
            ort="P01",
            kanal=ch,
            fr=fr,
            meta=meta,
            ir=impulse,
            ir_roh=dict(impulse, unit="percent"),
            windows=w,
            equaliser={"name": "test"},
            filters=[],
        )
        if adjust:
            adjust(i, m, item, obj)
        data = json.dumps(obj).encode()
        payloads[uid] = digest(data)
        (root / (digest(data) + ".json")).write_bytes(data)
    mh = store(root / "Manifest.json", m)
    proof = dict(manifest_name="in.json", run_id="demo", n_entries=len(channels), sha256=mh)
    idx = dict(
        format="REW-Archiv-1",
        name="in.json",
        endpunkte=archiv.PFADE,
        fertig=True,
        manifest=mh,
        nachweis=store(root / "Nachweis.json", proof),
        daten=payloads,
        stand={"version": "TEST"},
        version=store(root / "Version.json", dict(message="TEST")),
    )
    return store(root / "Archiv.json", idx)


class Schutz(unittest.TestCase):
    def test_schreibabbruch(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "new.json"
            with patch.object(os, "fsync", side_effect=OSError("disk")), self.assertRaises(OSError):
                imp.schreiben(file, {"value": True})
            self.assertEqual(list(file.parent.iterdir()), [])

    def test_bestehende_datei(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "old.json"
            file.write_bytes(b"original")
            with self.assertRaises(FileExistsError):
                imp.schreiben(file, {})
            self.assertEqual(file.read_bytes(), b"original")

    def test_ohne_numpy(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = [sys.executable, "-I", "-B", "-X", "utf8", "-S", str(ROOT / "compare.py")]
            normal = subprocess.run(args + ["-o", tmp + "/report"], capture_output=True)
            self.assertEqual(normal.returncode, 0, normal.stderr)
            self.assertTrue((Path(tmp) / "report/RoomEQ-Compare.html").is_file())
            test = subprocess.run(
                args + ["import-rew", tmp, tmp + "/a.json", "--archiv-sha256", "0" * 64], capture_output=True
            )
            self.assertEqual(test.returncode, 2, test.stderr)
            self.assertIn(b"fehlt NumPy", test.stderr)
            self.assertIn(b"requires NumPy", test.stderr)
            self.assertFalse((Path(tmp) / "a.json").exists())


@unittest.skipUnless(find_spec("numpy"), "Optional import-rew requires NumPy")
class Import(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src = self.base / "Archiv"
        self.out = self.base / "result.json"

    def aufruf(self, index, *args, practice=True, error=None):
        output = io.StringIO()
        argv = [self.src, self.out, "--archiv-sha256", index, *args]
        if practice:
            argv.append("--uebung")
        with contextlib.redirect_stderr(output), contextlib.redirect_stdout(output):
            status = imp.main(list(map(str, argv)))
        if error:
            self.assertEqual(status, 2, output.getvalue())
            self.assertIn(error, output.getvalue())
            self.assertFalse(self.out.exists())
            return
        self.assertEqual(status, 0, output.getvalue())
        self.assertIn("SYNTHETIC", output.getvalue())
        return json.loads(self.out.read_bytes())

    def test_kanalwerte_und_grenzen(self):
        index = bauen(self.src)
        self.aufruf("0" * 64, error="Prüfsumme")
        self.aufruf(index, practice=False, error="practice")
        result = self.aufruf(index)
        p = result["positions"][0]
        self.assertEqual(p["id"], "sofa_mitte")
        for n, ch in enumerate(("l", "r")):
            self.assertAlmostEqual(p[ch]["spl_db"][20], 57 + n)
            self.assertAlmostEqual(p[ch]["phase_deg"][20], 10 + n)
            self.assertEqual(max(p[ch]["impulse_response"]["samples"]), 1.0)
        info = result["provenance"]
        self.assertIs(info["synthetisch"], True)
        self.assertEqual(info["import_status"], "EINGESCHRAENKT")
        self.assertEqual(len(info["measurements"]), 2)
        for row in info["measurements"]:
            self.assertEqual(row["cal_identitaet"], "OHNE_KALIBRIERUNG")
            self.assertEqual(row["identitaet"], "BESTAETIGT")
            self.assertIn("keine Filterfreigabe", str(row["import_gruende"]))

    def test_ohne_timing_und_fingerabdruck(self):
        def edit(i, m, item, obj):
            m["timing_qc"] = None
            del item["rew_provenance"]["identitaet"]

        result = self.aufruf(bauen(self.src, adjust=edit))
        self.assertNotIn("phase_deg", result["positions"][0]["l"])
        self.assertEqual(result["provenance"]["measurements"][0]["identitaet"], "NICHT_REVALIDIERBAR")

    def test_cal_nur_aus_kopie(self):
        original = self.base / "nie-oeffnen" / CAL
        index = bauen(self.src, cal=original)
        copy = self.base / CAL
        copy.write_bytes(DATA)
        name = self.base / "1000001.txt"
        name.write_bytes(DATA)
        args = ["--mikrofon", copy, "--mic-seriennummer", "1000001"]
        real = io.open

        def guard(path, *a, **kw):
            if not isinstance(path, int) and Path(path) == original:
                self.fail("Attempt to read archived path")
            return real(path, *a, **kw)

        with patch.object(io, "open", guard):
            self.aufruf(index, error="SHA-256")
            self.aufruf(index, "--mikrofon", name, error="copy missing")
            self.aufruf(index, "--mikrofon", copy, "--mic-seriennummer", "1000002", error="Seriennummer")
            copy.write_bytes(DATA + b"\n")
            self.aufruf(index, *args, error="digest")
            copy.write_bytes(DATA)
            out = self.aufruf(index, *args)
        self.assertNotIn("nie-oeffnen", str(out))
        row = out["provenance"]["measurements"][0]
        self.assertEqual(row["mic_cal_sha256"], digest(DATA))
        self.assertEqual(row["cal_identitaet"], "BESTAETIGT")

    def test_cal_kein_eindeutiges_serno(self):
        raw = DATA + DATA
        copy = self.base / CAL
        copy.write_bytes(raw)
        index = bauen(self.src, cal=self.base / "archived" / CAL, raw=raw)
        self.aufruf(index, "--mikrofon", copy, error="SERNO")

    def test_unterschiedliche_fenster(self):
        def edit(i, m, item, obj):
            obj["windows"]["rightWindowWidthms"] += i

        self.aufruf(bauen(self.src, adjust=edit), error="unterschiedlicher REW-IR-Fensterung")

    def test_koordinaten_nicht_doppelt(self):
        datei = self.base / "orte.json"
        store(datei, {"P01": [1, 2, 1], "sofa_mitte": [2, 2, 1]})
        self.aufruf(bauen(self.src), "--koordinaten", datei, error="P01")

    def test_aba(self):
        index = bauen(self.src, ("L", "R", "LR"), aba=True)
        self.aufruf(index, error="nur A-B-A-Messungen")
        result = self.aufruf(index, "--aba-zustand", "B", "--t-e0", "0.25")
        self.assertIn("lr", result["positions"][0])
        self.assertIn("lr_check_gate", result)
        self.assertEqual(result["lr_check_t_e0_db"], 0.25)
