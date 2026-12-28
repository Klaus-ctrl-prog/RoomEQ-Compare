"""Offline REW-Archiv-1. All records and values are artificial."""
import base64
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import archiv
import messdaten as md
import messkette as mk
import messmanifest as mm
import nachmessung as nm


def packed(*values):
    return base64.b64encode(struct.pack(f">{len(values)}f", *values)).decode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def store(path, obj):
    raw = json.dumps(obj, ensure_ascii=False).encode()
    path.write_bytes(raw)
    return digest(raw)


def archive(root):
    uid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    freq = dict(magnitude=packed(47.5, 45, 50), phase=packed(-7, 0, 1.5),
                freqStep=0.5, startFreq=0, unit="SPL", smoothing="None")
    windows = dict(leftWindowType="A", rightWindowType="A", leftWindowWidthms=5,
                   rightWindowWidthms=15, refTimems=0.0, addFDW=False, addMTW=False)
    samples = (0.5, -0.25, 0.0625)
    impulse = dict(data=packed(*samples), sampleInterval=0.001, startTime=-0.001, sampleRate=1000)
    ident = digest(b"-0.001|0.001|True|" + struct.pack("<3d", *samples))
    item = dict(uuid=uid, status="completed", position_id="P01", channel="L", measurement_name="P01_L",
                rew_provenance={"identitaet": {"date": "test", "ir_sha256": ident}})
    manifest = dict(profile="wohnzimmer", dry_run=False, synthetisch=True, manifest_version=2,
                    run_id="example", entries=[item])
    mh = store(root / "Manifest.json", manifest)
    proof = dict(manifest_name="input.json", run_id="example", n_entries=1, sha256=mh)
    sh = store(root / "Nachweis.json", proof)
    vh = store(root / "Version.json", dict(message="TEST"))
    packet = dict(ort="P01", kanal="L", fr=freq, meta=dict(uuid=uid, title="P01_L", date="test"),
                  ir=impulse, ir_roh=dict(impulse, unit="percent"), windows=windows,
                  equaliser={"name": "example"}, filters=[])
    raw = json.dumps(packet).encode()
    ph = digest(raw)
    (root / (ph + ".json")).write_bytes(raw)
    index = dict(format="REW-Archiv-1", name="input.json", endpunkte=archiv.PFADE, fertig=True,
                 version=vh, stand={"version": "TEST"}, daten={uid: ph}, manifest=mh, nachweis=sh)
    return store(root / "Archiv.json", index), uid


class Offline(unittest.TestCase):
    def test_read_and_recheck(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "test"
            root.mkdir()
            index, uid = archive(root)
            result = archiv.Archiv(root, index)
            with result.original(Path(folder) / "report") as file:
                self.assertEqual(mm.manifest_integrity(file, result.manifest)["status"],
                                 mm.INTEGRITY_UNCHANGED)
            fr = archiv._fr(result.paket(uid)["fr"])
            self.assertEqual(list(fr["freq_hz"]), [0, 0.5, 1])
            self.assertEqual(list(fr["spl_db"]), [47.5, 45, 50])
            self.assertEqual(list(fr["phase_deg"]), [-7, 0, 1.5])
            self.assertIsNone(mm._require_plain_windows(result.get_ir_windows(uid), uid))
            packet = root / (result.index["daten"][uid] + ".json")
            packet.write_bytes(packet.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "Prüfsumme falsch"):
                result.paket(uid)
            with self.assertRaisesRegex(ValueError, "Prüfsumme falsch"):
                archiv.Archiv(root, index)

    def test_profile_version_and_dry_run(self):
        for field, bad, why in (
            ("profile", ["different", "", None], "wohnzimmer"),
            ("manifest_version", [1, 3, True, "2", None], "Manifestversion"),
            ("dry_run", [True, 0, None], "Trockenplan"),
        ):
            for value in bad:
                with self.subTest(field=field, value=value):
                    data = dict(profile="wohnzimmer", manifest_version=2, dry_run=False)
                    if value is None:
                        del data[field]
                    else:
                        data[field] = value
                    with self.assertRaisesRegex(ValueError, why):
                        archiv._auftraege(data)

    def test_partial_signed_record(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "a.json"
            manifest = dict(run_id="ok", entries=[])
            checksum = store(p, manifest)
            proof = dict(manifest_name=p.name, run_id="ok", n_entries=0, sha256=checksum)
            store(mm.integrity_sidecar_path(p), {"pending": proof})
            self.assertEqual(mm.manifest_integrity(p, manifest)["status"], mm.INTEGRITY_UNPROVEN)
            store(mm.integrity_sidecar_path(p), dict(proof, n_entries=False))
            self.assertEqual(mm.manifest_integrity(p, manifest)["status"], mm.INTEGRITY_CHANGED)

    def test_invalid_packets(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}'):
            self.assertRaises(ValueError, archiv._objekt, raw)
        for name in ("../bad", "A:bad", "NUL", "a."):
            self.assertRaises(ValueError, archiv._name, name)
        f = dict(magnitude=packed(30), phase=packed(5), freqStep=1, startFreq=1, smoothing="None", unit="SPL")
        for changes in (dict(phase=None), dict(phase=packed(1, 2)), dict(magnitude=packed(float("nan"))),
                        dict(phase="="), dict(freqStep=0), dict(unit=""), dict(ppo=24), dict(smoothing="1/6")):
            with self.subTest(change=changes):
                self.assertRaises((RuntimeError, ValueError), archiv._fr, dict(f, **changes))
        self.assertRaises(RuntimeError, md.decode_big_endian_float32, b"x")
        self.assertRaises(RuntimeError, md.decode_impulse_response,
                          dict(data=packed(1), sampleRate=1000, sampleInterval=0.01, startTime=0))
        for flags in ({}, dict(add_fdw=0, add_mtw=False), dict(add_fdw=False, add_mtw=True)):
            self.assertRaises(ValueError, mm._require_plain_windows, flags, "test")

    def test_role_and_channel(self):
        for place, ch, state, block, valid in [
            ("P01", "R", "A1", 3, True), ("P02", "R", "A1", 3, False),
            ("P02", "R", "B", 3, True), ("P01", "R", "B", 2, False),
            ("P07", "L", "A2", 2, True), ("P08", "R", None, 1, False),
            ("P01", "R", None, True, False), ("P02", "L", None, 4, True),
        ]:
            with self.subTest(place=place, channel=ch, state=state, block=block):
                chain = dict(driver={"driver": "Java"}, java_output_channel={"channel": ch},
                             java_ref={"channel": "L"}, timing_reference="Acoustic")
                name = f"ABA_{state}_{ch}_{place}" if state else f"{place}_{ch}"
                e = dict(channel=ch, position_id=place, aba_state=state, measurement_name=name,
                         rew_chain=chain, rew_channel_before=chain)
                self.assertEqual(mk._role_error(e, ch, block) is None, valid)
                e["rew_channel_before"] = dict(chain, java_ref={"channel": "R"})
                self.assertIsNotNone(mk._role_error(e, ch, block))

    def test_microphone_binding(self):
        path = "/example/test_90deg.txt"
        data = dict(separateCalFileForEachInput=False, currentInputSelection="test",
                    calDataAllInputs={"calFilePath": path})
        chain = dict(driver={"driver": "Java"}, sample_rate=48000,
                     java_input_device="test", java_input_channel="L", input_cal=data)
        key = digest(json.dumps(["test", {"driver": "Java"}, 48000, "test", "L"]).encode())
        proof = dict(mode="file", confirmed=True, sha256="1" * 64, input_id=key,
                     path_id=digest(json.dumps(path).encode()), file="test_90deg.txt", orientation_deg=90)
        meta = {"micCalPath": path}
        self.assertEqual(nm.kalibrierung(proof, chain, meta)["input_id"], key)
        for cal, signal, info in [
            (dict(proof, orientation_deg=0), chain, meta), (dict(proof, confirmed=False), chain, meta),
            (dict(proof, sha256=""), chain, meta), (proof, chain, {"micCalPath": "/other/test_90deg.txt"}),
            (proof, dict(chain, java_input_channel="R"), meta),
            (proof, dict(chain, input_cal=dict(data, separateCalFileForEachInput=True)), meta),
        ]:
            self.assertRaises(ValueError, nm.kalibrierung, cal, signal, info)

    def test_chain_and_timestamp(self):
        self.assertIn("level", mk.chain_field_status({})["fehlend"])
        self.assertTrue(mm._is_session_timestamp("2026-01-01T00:00:00+00:00"))
        for t in ("2026-01-01T00:00:00", "unknown", False):
            self.assertFalse(mm._is_session_timestamp(t))
