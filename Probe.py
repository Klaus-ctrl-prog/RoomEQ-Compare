"""Nur künstliche Vergleichskurven, keine REW-API oder nachgebildeten Antworten."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nachmessung as n


def beispiel():
    p = dict(synthetisch=True, wertbar=True, kanaltest={"L":"Fenster","R":"Flur"},
             hz=[20,40,80,160], ziel=[75.0]*4,
             orte={"P01":{"rolle":"Hauptplatz","position":"Mitte"},
                   "P02":{"rolle":"nah","position":"Fenster"},
                   "P03":{"rolle":"nah","position":"Flur"}})
    daten = {}
    for phase,delta in zip(n.PHASEN,(3.,3.04,1.)):
        d = {}
        for o in p["orte"]:
            for c in "LR":
                z = phase+o+c
                hz = list(range(10,211,5))
                db = [75+delta*(1 if c=="L" else 0.8) for f in hz]
                d[o,c] = dict(id=z,impuls="Test"+z, zustand="gleich",
                    profil="Korrektur" if phase=="nachher" else "Ausgang",
                    aufbau={k:"Beispiel" for k in n.seiten.METADATEN},hz=hz,db=db)
        daten[phase] = d
    return p,daten


def pruefen(d):
    p,daten = beispiel()
    for ziel,verlust in (("besser",False),("schlechter",True)):
        x=deepcopy(daten)
        if verlust:
            x["nachher"]["P03","L"]["db"] = [81.]*41
        ordner=d/ziel
        h=n.schreiben(p,x,ordner,simulation=True)
        assert h==n.sha((ordner/"Abschluss.json").read_bytes())
        assert f"L · {ziel}" in (ordner/"L/Blatt.txt").read_text("utf8")
        assert "R · besser" in (ordner/"R/Blatt.txt").read_text("utf8")
        assert "SYNTHETISCH" in (ordner/"Seiten/P01/Anzeige.txt").read_text("utf8")
    assert n.auf_log([10,30],[50,70],[20]) == [60]
    for i,defekt in enumerate([
        lambda a,b:b.pop("vorher"),
        lambda a,b:b["nachher"].pop(("P02","R")),
        lambda a,b:a.update(wertbar=False),
        lambda a,b:a.update(kanaltest={}),
        lambda a,b:a.update(synthetisch=False),
        lambda a,b:a.update(hz=[1,2,4,8]),
        lambda a,b:a.update(orte={}),
        lambda a,b:a["orte"]["P02"].update(rolle="Fehler"),
        lambda a,b:b["wiederholung"]["P01","L"].update(profil="anders"),
        lambda a,b:b["nachher"]["P01","R"].update(id="vorherP01R"),
        lambda a,b:b["nachher"]["P01","R"].update(impuls="TestvorherP01L"),
        lambda a,b:b["wiederholung"]["P01","L"].update(aufbau={}),
        lambda a,b:b["nachher"]["P03","L"].update(zustand="anders"),
        lambda a,b:b["nachher"]["P03","L"].update(hz=[1]),
        lambda a,b:b["nachher"]["P03","L"].update(db=[1]),
        lambda a,b:b["nachher"]["P03","L"].update(db=[float("nan")]*41)
    ]):
        a,b=deepcopy((p,daten))
        defekt(a,b)
        try:
            n.schreiben(a,b,d/str(i),simulation=True)
        except (KeyError,ValueError):
            assert not (d/str(i)/"Abschluss.json").exists()
        else:
            raise AssertionError(i)
    print("2 Rechenproben, 16 Fehlerfälle und Interpolation bestanden")


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        pruefen(Path(tmp))
