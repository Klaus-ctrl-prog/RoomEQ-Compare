"""Independent miniature archive set, with one early choice and two later recordings."""

from __future__ import annotations

import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_archiv import archiv, digest, mk, nm, packed, store

import belege
import compare
import seiten


def h(obj):
    return digest(nm.bytes_von(obj))


def miniature(base, *, verankert=False):
    root = base / "Reihen"
    root.mkdir()
    plan = {
        "format": "RoomEQ-Aufnahme-1",
        "art": "Plan",
        "synthetisch": True,
        "sitzung": "e" * 32,
        "orte": {
            "P01": {"rolle": "nah", "position": "Links"},
            "P02": {"rolle": "Hauptplatz", "position": "Mitte"},
        },
        "kanaltest": {"L": "Fenster", "R": "Flur"},
        "filterquelle": {"L": "P01", "R": "P01"},
        "hz": [50, 100, 200],
        "ziel": [65, 66, 65],
        "aufbau": dict.fromkeys(seiten.METADATEN, "Test"),
        "rollen": {},
    }
    plan["aufbau"]["sampling"] = "48000 Hz"
    rollen = ("vorher", "wiederholung", "nachher")
    for i, phase in enumerate(rollen, 1):
        plan["rollen"][phase] = {"lauf": str(i) * 32, "block": 1, "aba": None}
    record = {
        "format": plan["format"],
        "art": "Aufnahme",
        "sitzung": plan["sitzung"],
        "plan_sha256": store(root / "Vergleichsplan.json", plan),
        "reihen": {},
    }
    sources = {}
    for i, phase in enumerate(rollen, 1):
        folder = root / f"Satz{4 - i}"
        folder.mkdir()
        role = plan["rollen"][phase]
        rows = []
        packets = {}
        for j, (pos, side) in enumerate((("P01", "L"), ("P01", "R"), ("P02", "L"), ("P02", "R"))):
            title = f"{pos}_{side}"
            uid = f"aaaaaaaa-bbbb-cccc-dddd-{10 * i + j:012x}"
            chain = {
                "driver": {"driver": "Java"},
                "java_output_channel": {"channel": side},
                "java_ref": {"channel": "L"},
                "timing_reference": "Acoustic",
                "input_cal": "Test",
                "sample_rate": {"value": 48000, "unit": "Hz"},
                "java_input_device": "Test",
                "java_output_device": "Test",
                "java_input_channel": "Test",
                "sweep": "Test",
                "level": "Test",
            }
            samples = [1.0, (i * 4 + j) / 32, 0.125]
            imp = {"data": packed(*samples), "sampleInterval": 0.001, "startTime": -0.001, "sampleRate": 1000}
            ir = digest(b"-0.001|0.001|True|" + struct.pack("<3d", *samples))
            rows.append(
                {
                    "uuid": uid,
                    "status": "completed",
                    "channel": side,
                    "position_id": pos,
                    "aba_state": None,
                    "measurement_name": title,
                    "timestamp": f"2020-12-2{i}T10:00:0{j}+00:00",
                    "rew_write": "ok",
                    "metadata_findings": [],
                    "qc_findings": [{"severity": "ok", "check": "OK"}],
                    "rew_channel_before": chain,
                    "rew_chain": chain,
                    "kef_snapshot": dict.fromkeys(mk.KEF_EXPECTED_KEYS, 1),
                    "rew_provenance": {"identitaet": {"date": "test", "ir_sha256": ir}},
                }
            )
            eq = {
                "equaliser": {"name": "TEST"},
                "filters": [{"type": "PK", "enabled": True, "freq": 50 + j, "gain": -1}] if i < 3 else [],
            }
            if i == 1 and pos == "P01":
                sources[side] = h(eq)
            w = {
                "leftWindowType": "A",
                "rightWindowType": "A",
                "leftWindowWidthms": 5,
                "rightWindowWidthms": 15,
                "refTimems": 0,
                "addFDW": False,
                "addMTW": False,
            }
            fr = {
                "magnitude": packed(62, 60 + i, 65, 68, 69),
                "phase": packed(0, 1, 2, 3, 4),
                "freqStep": 50,
                "startFreq": 0,
                "unit": "SPL",
                "smoothing": "None",
            }
            packet = dict(
                ort=pos,
                kanal=side,
                ir=imp,
                ir_roh=dict(imp, unit="percent"),
                windows=w,
                meta={"uuid": uid, "title": title, "sampleRate": 48000, "date": "test"},
                fr=fr,
                **eq,
            )
            raw = nm.bytes_von(packet)
            packets[uid] = digest(raw)
            (folder / (digest(raw) + ".json")).write_bytes(raw)
        rows.append({"status": "skipped", "channel": "L", "position_id": "P04", "aba_state": None})
        manifest = {
            "manifest_version": 2,
            "dry_run": False,
            "synthetisch": True,
            "profile": "wohnzimmer",
            "run_id": role["lauf"],
            "block": 1,
            "entries": rows,
            "timing_qc": {"status": "OK"},
        }
        if verankert:
            manifest["plan_sha256"] = record["plan_sha256"]
        mh = store(folder / "Manifest.json", manifest)
        proof = {"manifest_name": "input.json", "run_id": role["lauf"], "n_entries": len(rows), "sha256": mh}
        idx = {
            "format": "REW-Archiv-1",
            "name": "input.json",
            "endpunkte": archiv.PFADE,
            "fertig": True,
            "version": store(folder / "Version.json", {"message": "TEST"}),
            "stand": {"version": "TEST"},
            "daten": packets,
            "manifest": mh,
            "nachweis": store(folder / "Nachweis.json", proof),
        }
        evidence = {
            "quelle": "Technik",
            "weg": "Test",
            "bezug": "Test",
            "weiterer_eq": False,
            "von": f"2020-12-2{i}T09:59:59+00:00",
            "bis": f"2020-12-2{i}T10:00:04+00:00",
            "aktiv": sources if i == 3 else {"L": None, "R": None},
        }
        row = dict(
            **role,
            versuch=str(i + 4) * 32,
            manifest_sha256=mh,
            pakete_sha256=h(packets),
            archiv_sha256=store(folder / "Archiv.json", idx),
            kanaltest=plan["kanaltest"],
            aufbau=plan["aufbau"],
            geprueft=True,
            anwendung=evidence,
        )
        record["reihen"][phase] = row
    write_record(root, record)
    return root, copy.deepcopy(plan), json.loads((root / "Aufnahme.json").read_bytes())


def write_record(root, record):
    for phase, r in record["reihen"].items():
        fields = {
            key: r[key] for key in ("lauf", "block", "aba", "versuch", "manifest_sha256", "pakete_sha256")
        }
        r["auftrag_sha256"] = h(
            dict(sitzung=record["sitzung"], plan_sha256=record["plan_sha256"], rolle=phase, **fields)
        )
    store(root / "Aufnahme.json", record)


class Erzeuger(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.src, self.plan, self.data = miniature(self.base)
        self.out = self.base / "Ergebnis"

    def make(self, answer=None):
        write_record(self.src, self.data)
        return belege.erstellen(self.src, self.out, uebung=True, fragen=answer)

    def test_erfolg(self):
        result = self.make()
        self.assertEqual(result["format"], "RoomEQ-Freigabe-2")
        self.assertEqual(result["pruefung"]["stufe"], "Selbst geprüft")
        self.assertEqual(result["pruefung"]["luecken"], [])
        self.assertEqual(len(result["pruefung"]["ausgelassen"]), 3)
        self.assertTrue(result["vorgabe"]["synthetisch"])
        self.assertEqual(result["vorgabe"]["filterquelle"]["R"], "P01")
        self.assertEqual(result, json.loads((self.out / "Freigabe.json").read_bytes()))
        with self.assertRaisesRegex(ValueError, "Widersprüchliche Vorgaben"):
            compare.starten(
                self.src, self.base / "Alt", freigabe=self.out / "Freigabe.json", sha256=h(result), uebung=True
            )
        self.assertFalse((self.base / "Alt").exists())

    def test_fehlender_index(self):
        self.data["reihen"]["vorher"]["archiv_sha256"] = None
        result = self.make()
        self.assertEqual(result["pruefung"]["luecken"], ["vorher"])
        self.assertIsNone(result["reihen"]["vorher"]["archiv_sha256"])
        self.assertEqual(len(result["reihen"]["vorher"]["ist_sha256"]), 64)

    def test_eine_entscheidung(self):
        for row in self.data["reihen"].values():
            row["anwendung"].update(quelle="Vor Ort", aktiv=None)
        seen = []
        for answer in ("Nein", "Ungeklärt", None, True, "ja"):
            with self.assertRaises(ValueError):
                self.make(lambda _message, answer=answer: answer)
            self.assertFalse(self.out.exists())
        result = self.make(lambda info: seen.append(info) or "Ja")
        self.assertEqual(len(seen), 1)
        self.assertEqual(result["pruefung"]["anwendung"], "vom Nutzer bestätigt")
        self.assertEqual(seen[0]["profilabgleich"], result["vorgabe"]["profilabgleich"])

    def test_vertauschung(self):
        a = self.data["reihen"]
        a["vorher"], a["wiederholung"] = a["wiederholung"], a["vorher"]
        with self.assertRaises(ValueError):
            self.make()

    def test_kein_ueberstimmen(self):
        base = copy.deepcopy(self.data)
        for keys, value in [
            (("archiv_sha256",), "a" * 64),
            (("manifest_sha256",), "a" * 64),
            (("pakete_sha256",), "a" * 64),
            (("geprueft",), 1),
            (("block",), True),
            (("aba",), "B"),
            (("aufbau", "weg"), "Anderer Weg"),
            (("anwendung", "weiterer_eq"), True),
            (("anwendung", "weiterer_eq"), None),
            (("anwendung", "quelle"), "unbekannt"),
            (("anwendung", "aktiv", "L"), "a" * 64),
            (("anwendung", "von"), "2020-12-23T10:00:02+00:00"),
            (("anwendung", "bezug"), "fremd"),
        ]:
            with self.subTest(keys=keys, value=value):
                self.data = copy.deepcopy(base)
                row = self.data["reihen"]["nachher"]
                for key in keys[:-1]:
                    row = row[key]
                row[keys[-1]] = value
                with self.assertRaises(ValueError):
                    self.make(self.fail)
                self.assertFalse(self.out.exists())

    def test_auswahl_geaendert(self):
        self.plan["ziel"][0] += 1
        store(self.src / "Vergleichsplan.json", self.plan)
        with self.assertRaises(ValueError):
            self.make()

    def test_wechsel_waehrend_frage(self):
        self.data["reihen"]["nachher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)

        def answer(_):
            (self.src / "Satz1" / "Manifest.json").write_text("{}", encoding="utf8")
            return "Ja"

        with self.assertRaises(ValueError):
            self.make(answer)
        self.assertFalse(self.out.exists())

    def test_schreibabbruch(self):
        with patch.object(belege, "_schreiben", side_effect=OSError), self.assertRaises(OSError):
            self.make()
        self.assertFalse(self.out.exists())

    def test_ziel(self):
        for folder in (self.src, self.src / "Neu", self.base):
            self.out = folder
            with self.assertRaises((ValueError, OSError)):
                self.make()
        self.assertFalse((self.src / "Neu").exists())

    def test_abweichende_abtastrate(self):
        for rate in ("44100 Hz", "ungeprüft", "gar nicht bekannt"):
            self.plan["aufbau"]["sampling"] = rate
            for record in self.data["reihen"].values():
                record["aufbau"]["sampling"] = rate
            self.data["plan_sha256"] = store(self.src / "Vergleichsplan.json", self.plan)
            with self.assertRaisesRegex(ValueError, "Abtastrate"):
                self.make()

    def test_zeit_ohne_uhr(self):
        self.data["reihen"]["vorher"]["anwendung"]["von"] = "2020-12-21+00:00"
        with self.assertRaisesRegex(ValueError, "Anwendungszeit"):
            self.make()

    def test_doppelfilter_vor_frage(self):
        self.data["reihen"]["vorher"]["anwendung"].update(quelle="Vor Ort", aktiv=None)
        self.data["reihen"]["nachher"]["anwendung"]["weiterer_eq"] = True
        with self.assertRaisesRegex(ValueError, "zweite Filterung"):
            self.make(self.fail)

    def test_falscher_auftrag(self):
        self.data["reihen"]["vorher"]["versuch"] = "9" * 32
        store(self.src / "Aufnahme.json", self.data)
        with self.assertRaisesRegex(ValueError, "Auftrag"):
            belege.erstellen(self.src, self.out, uebung=True)
