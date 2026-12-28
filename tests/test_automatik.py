import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import schleife as loop


class Schleife(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name).resolve()
        self.stop = threading.Event()
        self.meldungen = []

    def lauf(self, arbeit, **opts):
        return loop.lauf(self.out, "test", arbeit, self.stop,
                         lambda *m: self.meldungen.append(m), **opts)

    def test_eine_stunde_simuliert(self):
        sim = [0.0]

        def warten(sekunden):
            sim[0] += sekunden

        def offen(_):
            raise loop.Warten("offen")

        start = time.process_time()
        self.assertEqual("ende", self.lauf(offen, uhr=lambda: sim[0], warte=warten))
        cpu = time.process_time() - start
        records = next(self.out.glob("*.jsonl")).read_text("utf8").splitlines()
        self.assertEqual(len(records), 360)
        self.assertEqual(json.loads(records[-1])["nr"], 360)
        self.assertEqual(len(self.meldungen), 2)
        print(f"Idle 360 checks / 1 h simulated, CPU {cpu:.5f} s")

    def test_gleicher_fehler_zweimal(self):
        def aus(_):
            raise ValueError("Unklar")

        self.assertEqual("abbruch", self.lauf(aus, warte=lambda _: False))
        self.assertEqual([x[0] for x in self.meldungen], ["fehler", "abbruch"])

    def test_stoppen_waehrend_schritt(self):
        def arbeit(stopp):
            stopp.set()
            loop.aktiv(stopp)

        self.assertEqual("stopp", self.lauf(arbeit))

    def test_konkurrenz_und_absturz(self):
        with self.assertRaises(InterruptedError):
            with loop.exklusiv(self.out, "test"):
                with self.assertRaises(RuntimeError):
                    self.lauf(lambda _: "ok", anzahl=1)
                raise InterruptedError()
        self.assertEqual("ende", self.lauf(lambda _: "ok", anzahl=1))


import shutil
from unittest.mock import patch
import beobachten as b
import compare


class Beobachtung(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.basis = Path(temp.name).resolve()
        self.ordner = self.basis/"Quelle"
        shutil.copytree(ROOT/"Beispiel", self.ordner)
        self.blatt = self.ordner/"Abschluss.json"
        self.out = self.basis/"Ergebnis"
        self.beleg = self.basis/"Soll.txt"
        self.beleg.write_text(compare.DEMO, encoding="utf8")
        self.stopp = threading.Event()
        self.job = self.neu()

    def neu(self):
        return b.Ordner(self.ordner, self.beleg, self.out, uebung=True)

    def test_nachlieferung(self):
        for name in ("L/vergleich.json", "R/nachher.json", "Seiten/P01/Paar.json",
                     "Seiten/P02/vorher-L.json", "L/wiederholung.json"):
            with self.subTest(name=name):
                pfad = self.ordner / name
                alt = pfad.read_bytes()
                pfad.rename(self.basis / "kopie")
                try:
                    for _ in range(4):
                        self.assertRaises(loop.Warten, self.job, self.stopp)
                    self.assertIsNone(self.job.bericht)
                finally:
                    (self.basis / "kopie").rename(pfad)
                self.assertEqual(alt, pfad.read_bytes())
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.job(self.stopp)
        bericht = self.job.bericht
        self.assertTrue(isinstance(bericht, Path) and bericht.is_file())
        self.assertEqual(len(list(self.out.rglob("Stand.json"))), 1)

    def test_falsch_trotz_luecke(self):
        (self.ordner / "L/nachher.json").rename(self.basis / "kopie")
        (self.ordner / "Seiten/P02/nachher-R.json").write_bytes(b"{}")
        meldungen = []
        code = loop.lauf(self.basis / "log", "test", self.job, self.stopp,
                         lambda k, v: meldungen.append(k), warte=lambda _: False, anzahl=4)
        self.assertEqual(code, "abbruch")
        self.assertEqual(meldungen, ["offen", "abbruch"])
        self.assertFalse(self.out.exists())

    def test_zweimal_und_neustart(self):
        vor = b.inhalt(self.ordner, b.inventar(self.ordner, self.stopp), self.stopp)
        with patch.object(compare, "starten", wraps=compare.starten) as anzahl:
            self.assertRaises(loop.Warten, self.job, self.stopp)
            self.job(self.stopp)
            self.assertTrue(self.job.bericht.is_file())
            self.job(self.stopp)
            other = self.neu()
            self.assertRaises(loop.Warten, other, self.stopp)
            other(self.stopp)
            self.assertEqual(self.job.bericht, other.bericht)
            self.blatt.touch()
            self.assertRaises(loop.Warten, other, self.stopp)
            other(self.stopp)
            self.assertEqual(anzahl.call_count, 1)
        self.assertEqual(vor, b.inhalt(self.ordner, b.inventar(self.ordner, self.stopp), self.stopp))

    def test_neue_reihe(self):
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.job(self.stopp)
        alt = self.job.bericht
        self.blatt.write_bytes(self.blatt.read_bytes() + b" ")
        self.beleg.write_text(compare.digest(self.blatt), encoding="utf8")
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.job(self.stopp)
        self.assertTrue(alt.exists() and self.job.bericht.exists())
        self.assertNotEqual(alt, self.job.bericht)

    def test_teildatei_und_original_bleibt(self):
        original = self.blatt.read_bytes()
        self.blatt.write_bytes(original[:30])
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.blatt.write_bytes(original)
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.assertFalse(self.out.exists())
        self.job(self.stopp)
        self.assertEqual(self.job.blatt_hash, b.compare.digest(self.job.bericht))
        self.job.bericht.write_bytes(b"x")
        self.assertRaises(ValueError, self.job, self.stopp)

    def test_fehlende_datei_und_kein_falscher_modus(self):
        (self.ordner / "probe.part").touch()
        self.assertRaises(loop.Warten, self.job, self.stopp)
        (self.ordner / "probe.part").unlink()
        self.job.uebung = False
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.assertRaises(ValueError, self.job, self.stopp)
        self.assertFalse(self.out.exists())

    def test_keine_freigabe_aus_kopie(self):
        self.assertRaises(ValueError, b.Ordner, self.ordner, self.blatt, self.out)
        self.assertRaises(ValueError, b.Ordner, self.ordner, self.beleg, self.ordner/"out")
        self.assertRaises(ValueError, self.job.zustimmen, "stale")
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.beleg.write_text("0"*64, encoding="utf8")
        self.assertRaises(loop.Warten, self.job, self.stopp)
        self.assertRaises(ValueError, self.job, self.stopp)

    def test_abbruch_waehrend_auswertung(self):
        real = compare.starten

        def stoppen(*args, **kwargs):
            real(*args, **kwargs)
            self.stopp.set()

        self.assertRaises(loop.Warten, self.job, self.stopp)
        with patch.object(compare, "starten", stoppen):
            self.assertRaises(loop.Halt, self.job, self.stopp)
        self.assertFalse(any(self.out.rglob("Stand.json")))
        neu = self.neu()
        self.stopp.clear()
        self.assertRaises(loop.Warten, neu, self.stopp)
        neu(self.stopp)
        self.assertTrue(neu.bericht.is_file())

    def test_auswahl_nur_am_passenden_stand(self):
        aufbau = {k: "belegt" for k in compare.nm.seiten.METADATEN}
        self.assertRaises(compare.nm.AufbauOffen, compare.nm.kef_pruefen,
                          None, ("volume",), {}, aufbau, None, False)
        self.assertEqual(compare.nm.kef_pruefen(None, ("volume",), {}, aufbau, True, False),
                         ({"volume":None}, ["volume"]))
        with self.assertRaises(ValueError) as e:
            compare.nm.kef_pruefen(None, ("volume",), {}, aufbau, False, False)
        self.assertNotIsInstance(e.exception, compare.nm.AufbauOffen)

    def test_stunde_leerer_ordner(self):
        eingang = self.basis/"leer"
        eingang.mkdir()
        job = b.Ordner(eingang, self.beleg, self.out)
        t = [0]
        cpu = time.process_time()
        real = time.perf_counter()
        loop.lauf(self.out, job.name, job, self.stopp, lambda *_: None, uhr=lambda: t[0],
                  warte=lambda sec: t.__setitem__(0, t[0]+sec))
        print(f"Folder / 360 polls, 1h simulated: cpu {time.process_time()-cpu:.5f}s, wall {time.perf_counter()-real:.5f}s")
        self.assertFalse(any(self.out.rglob("*.html")))
        self.assertEqual(len(next(self.out.glob("*.jsonl")).read_text().splitlines()), 360)
