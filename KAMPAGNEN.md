# Zwei Kampagnen vergleichen · Compare two campaigns

## Deutsch

Dieser Befehl vergleicht die gespeicherten Auswertungen von zwei Messreihen. Er zeigt je Frequenzbereich, ob sich der relative Pegel stärker geändert hat als die Messungen schwanken. Er bewertet weder Klang noch Filter und startet keine Messung.

Im Ordner über **RoomEQ-Compare** mit Python 3.12 beginnen. Für die fertigen Berichte sind REW, Spatial und NumPy entbehrlich. Nur in einem ausdrücklich gewählten Ordner kann man sich die beiden letzten Dateinamen nach Namenssortierung vorschlagen lassen. Die Vorschau berechnet nichts.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py kampagne --ordner Berichte
python -I -B -X utf8 RoomEQ-Compare/compare.py kampagne Vorher.json Nachher.json
~~~

**Bei „VORLÄUFIG“** bleibt offen, ob schon ein erneuter Aufbau den Unterschied erklären könnte. Liegen zwei weitere Berichte von getrennten Aufbauten ohne beabsichtigte Änderung vor, kann man sie als Nullvergleich mitgeben.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py kampagne Vorher.json Nachher.json --null A.json B.json --json Vergleich.json
~~~

- Die Dateinamen sind Beispiele. Nur vorhandene Kampagnenberichte mit Auswertung wählen. Die Reihenfolge der Argumente bestimmt die Rollen. Die zwei zusätzlichen Berichte müssen aus einem echten Nullvergleich stammen. Das lässt sich aus den Kurven allein nicht verifizieren.
- Jeder Bericht benötigt eine eigene Laufkennung. Die Prüfung berücksichtigt Messart, Kalibrierangabe, Geräte, Fenster, lineares ungeglättetes Raster, Messpositionen und Bezugsband. Alte Titel dienen nur dann zur Zuordnung, wenn alle Positionsfelder der betreffenden Reihe fehlen und jeweils eine eindeutige Position lesbar ist. Fehlende Geräteangaben bleiben als Hinweis sichtbar. Ohne Kalibrierdatei gilt das Ergebnis nur als Funktionstest.
- Eine fehlende Bandmessung führt zu „keine Daten“. Ein blockierter Vergleich meldet den Grund und endet mit Code 2. Das optionale JSON-Ziel muss neu sein. Es enthält den Prüfstatus, die Kennungen und die Dateiprüfsummen. Auch ein abgelehnter Vergleich kann einen Prüfbericht enthalten. Bei unlesbaren Dateien entsteht kein Ergebnis.
- Es gibt zwei Arten von Messreihen. An mehreren Plätzen zeigt die Rechnung die Streuung zwischen Positionen. Am selben Platz zeigt sie die Wiederholbarkeit. Die Pegel pro Band werden energetisch gemittelt und je Kurve auf 500 bis unter 2.000 Hz bezogen. Unterschiede des Gesamtpegels stehen in der einzelnen Auswertung. Für die Streuung gelten 3 und 6 dB als Arbeitswerte.
- „Lauter“ und „leiser“ beziehen sich auf die Änderung der mittleren Relativpegel. Der Betrag muss **größer** sein als die Streuung jeder Reihe, der Arbeitswert 1 dB und der Betrag des Nullvergleichs, falls vorhanden. Beispiel mit 2 dB Änderung und 2,2 dB Unterschied beim erneuten Aufbau ergibt „keine belegte Änderung“.

## English

Use the command above with two saved campaign reports in before, after order. Python 3.12 is sufficient. Add `--en` for English output. A preview using `--folder Reports` lists the last two matching names in filename order in the selected folder only. Select the actual files separately.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py kampagne Before.json After.json --en
python -I -B -X utf8 RoomEQ-Compare/compare.py kampagne Before.json After.json --baseline A.json B.json --en --json Comparison.json
~~~

- Without a baseline, results are preliminary. A baseline requires two additional campaigns after separate setups without any intentional change. Check their origin yourself. Curves alone cannot establish this.
- Every input needs a distinct run ID and a saved evaluation. Checks cover campaign type, calibration, equipment, impulse windows, linear unsmoothed grids, positions and reference band. Legacy positions may come from unambiguous titles when the whole campaign lacks position fields. Missing equipment evidence is flagged. Uncalibrated results are function tests only.
- Individual campaigns describe variation across positions or repeatability at one position. Energy averages use a reference from 500 Hz up to but excluding 2,000 Hz. Overall level is separate. Working limits for spread are 3 and 6 dB.
- A relative level change must exceed both spreads, the working minimum of 1 dB and any absolute baseline difference. No sound quality rating or filter recommendation is made. Missing band data stay unknown. An incompatible pair returns code 2. An optional new JSON file can document this refusal. Keys and original diagnostics in JSON are in German.

## Schnittstelle für gespeicherte Kurven · Saved curve interface

`kampagne_auswertung.aus_antworten(antworten, gleiche_stelle)` verarbeitet bereits zugeordnete, geprüfte Antworten im Speicher. Dafür wird NumPy benötigt. Je Eintrag sind `uuid`, `titel`, `position`, `fr` und `ir_fenster` erforderlich. `fr` enthält die gespeicherte lineare REW-Antwort in SPL mit explizit ungeglätteten Daten. `gleiche_stelle` ist ein Wahrheitswert aus dem Messplan. Das Ergebnis gehört in das Feld `auswertung`. Ein alter Bericht enthält keine rekonstruierbaren Rohkurven. Die Schnittstelle bedient keine Geräte.

The optional function uses NumPy to process preselected saved raw responses in memory. Each record needs the identifiers and two response objects listed above. Set the same-position flag from the measurement plan. The function returns the evaluation only. It never queries REW or fabricates raw curves from an existing summary.

[Herkunft und Grenzen · Source and limits](HERKUNFT.md)
