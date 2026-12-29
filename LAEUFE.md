# 4. RoomEQ-Compare · Zwei fertige Auswertungen

[English](#two-completed-analyses) · [Übersicht](README.md)

**Was hat sich im Frequenzgang geändert?** Dieser Weg stellt die mittleren Pegel zweier bereits ausgewerteter Messreihen gegenüber. Für einen aussagekräftigen Vergleich nur eine Sache ändern und an denselben Plätzen nachmessen. Die Zuordnung der Dateien zu den beiden Messreihen bleibt wichtig. Compare kann die tatsächlichen Aufstellorte und die aktive Filterung aus den Ergebnissen allein nicht feststellen.

1. Zwei lokale Ausgabeordner aus Spatial `analyze` wählen. Jeder braucht `report.json`. Für jede Kurve braucht es auf beiden Seiten die passende `frequency_table_l.csv` oder `frequency_table_r.csv`. Keine Verknüpfungen verwenden. Die Ordner während der Prüfung unverändert lassen.
2. In PowerShell im Ordner über **RoomEQ-Compare** starten. Das Beispiel verwendet die Ordner **Vorher** und **Nachher**. **Vergleich** muss neu sein und außerhalb beider Quellen liegen. Der übergeordnete Ordner muss existieren. Python 3.12 und NumPy werden benötigt. Alles läuft lokal ohne REW und ohne installiertes Spatial.
3. **Vergleich/compare_report.html** in Brave öffnen und zuerst die Hinweise lesen.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py laeufe Vorher Nachher Vergleich
~~~

## So liest du das Ergebnis

- **Δ in dB** ist der angeglichene Pegel nach der Änderung minus dem Pegel davor. Mehr Pegel muss keine Verbesserung sein. Die Kurven haben dieselbe vertikale Skala. Die Frequenzachse richtet sich je Kanal nach dem gemeinsamen Bereich. Der Pegelabgleich verschiebt die Nachherkurve um einen festen Betrag. Maßgeblich ist das energetische Mittel der gemeinsamen Rasterpunkte zwischen 400 und 2.000 Hz. Die Bänder können nur zum Teil abgedeckt sein.
- **Keine Kurve** erscheint bei fehlender oder ungeeigneter Tabelle, fehlendem gemeinsamem Raster oder fehlenden Punkten für den Abgleich. Bei abweichenden Platzlisten entfallen auch Streuung und Modenzuordnung dieses Kanals. Alte Berichte ohne Platzliste lassen den Abgleich der Plätze offen. Warnungen zu Mikrofon, Kalibrierung und Zeitfenstern beachten.
- **Moden** sind Modellannahmen. Die Zuordnung beginnt beim kleinsten Frequenzabstand bis einschließlich 3 Hz. Jeder Eintrag kann nur einmal zugeordnet werden. Ein Strich heißt, dass kein Wert vorliegt. EQ-Zahlen zählen aufgeführte Vorschläge. Vorhandene Subwooferwerte stehen in den Hinweisen. Daraus folgt keine Filterfreigabe.
- **Dateien** enthalten je berechenbarer Seite die volle Kurve auf einem logarithmischen Raster mit 160 Schritten pro Dekade in `compare_delta_l.csv` und `compare_delta_r.csv`. In `compare_report.json` stehen die Kennwerte und unter `quellen` die SHA-256-Prüfsummen der gelesenen Dateien. Die beiden Verzeichnisfelder tragen daraus abgeleitete Kennungen. Prüfsummen dokumentieren die Eingaben, sie bestätigen keine Messbedingungen. Messergebnisse vor einer Weitergabe auf persönliche Angaben prüfen.

## Two completed analyses

Use two local output folders from Spatial `analyze` with the same seats and one change between runs. Each folder needs `report.json` and the matching `frequency_table_l.csv` or `frequency_table_r.csv` on both sides for each curve. Keep both folders unchanged and avoid links. Use Python 3.12 with NumPy. Neither REW nor a Spatial installation is required.

From the parent of **RoomEQ-Compare** run the following command. Choose a new output folder outside both inputs, with an existing parent. Open **Comparison/compare_report.html** in Brave and check the notes first.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py laeufe Before After Comparison --en
~~~

**Δ** is the aligned level after the change minus the level before it. Positive means louder. Both plots use the same vertical scale. Each channel uses its own shared frequency range with 160 logarithmic steps per decade. A constant shift matches the energy averages of available samples from 400 to 2,000 Hz. Coverage can be partial. An unusable table or missing overlap or reference samples prevents a curve. A seat mismatch also prevents spread and mode comparisons for that channel. Missing seat lists leave the match unverified. Check microphone, calibration and time window warnings.

Mode pairs use the closest available match within 3 Hz, each entry at most once. A dash indicates missing data. EQ counts refer to listed proposals. Subwoofer results appear in the notes when available. The analysis cannot establish filter use, actual seat locations, audibility or approval.

The available difference curves are in `compare_delta_l.csv` and `compare_delta_r.csv`. The metrics and input checksums are in `compare_report.json` under the original German keys. Directory identifiers use SHA-256 digests of the input file list and checksums. These document the inputs only. Review results for personal data before sharing.

## Python

`laeufe.run_compare(before_dir, after_dir, output_dir, align_band_hz=(400.0, 2000.0), en=False)` · `align_band_hz=None` schaltet den Abgleich aus / disables alignment.
