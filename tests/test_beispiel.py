"""Aus dem Modulordner oder aus einem beliebigen Arbeitsverzeichnis ausführbar."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

BASIS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASIS))
import auswerten
import endergebnis
import seiten

SHA = "c43a16102df272fe6c70bfe27f9fb77bc513114316a16e22a5a746c5758f2749"


class Beispiel(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = shutil.copytree(BASIS/"Beispiel", Path(t.name)/"Beispiel mit Umlaut ä")

    def index(self, edit):
        f = self.d / "Abschluss.json"
        obj = json.loads(f.read_bytes())
        edit(obj)
        f.write_text(json.dumps(obj), encoding="utf8")
        return hashlib.sha256(f.read_bytes()).hexdigest()

    def test_alle(self):
        t = auswerten.bericht(self.d, SHA)
        self.assertEqual(t.count("Rechenprobe · keine Nachmessung"), 2)
        self.assertEqual(t.count("SYNTHETISCH"), 5)
        for ch in "LR":
            self.assertIn(ch+" · besser", t)
            v, rc = endergebnis.blatt(self.d/ch)
            self.assertEqual(rc, 0)
            self.assertEqual(v+"\n",(self.d/ch/"Blatt.txt").read_text("utf8"))
        for ort in ("P01", "P02", "P03"):
            self.assertIn((self.d/"Seiten"/ort/"Anzeige.txt").read_text("utf8").strip(),t)

    def test_pruefsumme(self):
        with self.assertRaises(ValueError):
            auswerten.bericht(self.d,"0"*64)

    def test_kein_umetikettieren(self):
        h = self.index(lambda x:x.update(synthetisch=False))
        with self.assertRaises(ValueError):
            auswerten.bericht(self.d,h)

    def test_ort_fehlt(self):
        h = self.index(lambda x:x["ausgaben"].pop("Seiten/P02"))
        with self.assertRaises(ValueError):
            auswerten.bericht(self.d,h)

    def test_andere_seite(self):
        (self.d/"Seiten/P02/nachher-L.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            auswerten.bericht(self.d,SHA)
        self.assertEqual(endergebnis.blatt(self.d/"R")[1],0)

    def test_verwechslung(self):
        h = self.index(lambda x:x["ausgaben"].update(L=x["ausgaben"]["R"]))
        with self.assertRaises(ValueError):
            auswerten.bericht(self.d,h)

    def test_gleicher_zielfehler_verschiedene_kurven(self):
        _,a,b = endergebnis.messen(self.d/"L")
        b["kurven"] = {o:[72.]*4 for o in a["orte"]}
        _, rms = endergebnis.kurvenstreuung(a,b)
        self.assertAlmostEqual(rms,6.)

    def test_vorzeichen(self):
        mw,rms = seiten.werte([20,30,40],[1,1,1],[2,2,2])[20,40]
        self.assertEqual((mw,rms),(-1,1))


if __name__=="__main__":
    unittest.main()
