# Ein Archiv einlesen · Import one archive

## Deutsch

Dieser Zusatzbefehl für die lokale Prüfung erzeugt eine neue JSON-Datei mit Messkurven, Herkunft und Prüfergebnis. Für einen Vergleich von drei Messreihen gilt [Drei Archive](ARCHIVE.md). Die Einzeldatei erteilt keine Freigabe für Filter, Wiedergabe oder Messungen.

Erforderlich sind Python 3.12 und NumPy für Frequenzraster, Phasen und Impulsantworten. Das Programm installiert nichts. Es liest eine lokale Arbeitskopie von REW-Archiv-1 mit Manifestversion 2 und Profil `wohnzimmer`. REW und Spatial werden nicht aufgerufen.

Beispiel für ein künstliches Archiv. Der Aufrufer stellt die unabhängig bestätigte SHA-256 von `Archiv.json` als `$ArchivSHA` bereit. Keine Prüfsumme aus zweifelhaften Daten ableiten. Das neue Ziel liegt in einem vorhandenen Ordner außerhalb des Archivs.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py import-rew Archiv Ergebnis.json --archiv-sha256 $ArchivSHA --uebung
~~~

- `--uebung` gehört genau zu einem mit `synthetisch: true` markierten Manifest. Ein Trockenplan ist kein Archiv. Eine fehlende Kennzeichnung belegt keine echte Messung.
- Pro Platz werden L und R benötigt. P01 ist der Hauptplatz. Eine separate Subwoofer-Messung muss für alle Plätze vorliegen, wenn sie verwendet wird. `--aba-zustand B` wählt B einer A-B-A-Reihe mit optionaler L+R-Kontrolle an P01. Ihr Zustandsnachweis steht unter `lr_check_gate`. `--t-e0` übernimmt eine belegte Wiederholstreuung in dB.
- Die gespeicherten Kalibrierpfade werden nie als Dateien geöffnet. Für eine Mikrofondatei ist `--mikrofon KOPIE` mit gleichem Namen, eindeutigem SERNO-Eintrag im Kopf und passender SHA-256 nötig. Fehlt der Kalibriernachweis im Manifest, ist zusätzlich `--mikrofon-sha256` mit unabhängig belegtem Wert erforderlich. Mit `--mic-seriennummer` die erwartete Nummer prüfen. Ohne diese Angabe bleibt die Zuordnung eingeschränkt. Bestätigt unkalibrierte Messungen bleiben eingeschränkt. Für eine Soundkartendatei sind `--soundkarte KOPIE` und `--soundkarte-sha256` erforderlich. Alle Kopien müssen lokal sein und dürfen höchstens 4 MiB groß sein.
- Optional in Metern, `--room LÄNGE BREITE HÖHE`, `--koordinaten DATEI` mit etwa `{"P01":[2,3,1]}` und `--modengeometrie DATEI` mit etwa `{"source_positions_m":{"l":[1,1,1]},"dimension_ranges_m":{"width":[3.9,4.1]}}`. Jede JSON-Datei darf höchstens 1 MiB groß sein. x ist die Breite, y die Länge, z die Höhe. Die technische Kennung `sofa_mitte` bezeichnet P01. Doppelte Zuordnung wird abgewiesen.
- Code 2 meldet einen Abbruch. Code 0 bestätigt den Import. `provenance.import_status` und je Messung `import_gruende` getrennt prüfen. `EINGESCHRAENKT` und Warnungen bleiben sichtbar. Ohne bestätigtes Timing wird keine Phase übernommen. Übungsdaten bleiben in `provenance.synthetisch` gekennzeichnet, auch bei formal gültigen Daten. Die JSON-Datei kann private Notizen, Kennungen und Einstellungen enthalten. Lokal aufbewahren.

## English

The optional command above converts one local REW-Archiv-1 working copy (manifest version 2, profile `wohnzimmer`) to a new JSON file with curves, provenance and checks. Use [Three archives](ARCHIVE.md) for comparisons. Importing one archive grants no permission to measure, listen or apply filters.

This command requires NumPy for grid calculations, phase and impulse processing in addition to Python 3.12. It installs nothing and calls neither REW nor Spatial. Supply the independently confirmed SHA-256 of `Archiv.json` as `$ArchivSHA`. Choose an existing local destination folder outside the archive. The command refuses to replace files.

- Add `--practice` exactly when the manifest marks the data with `synthetisch: true`. A dry run cannot be imported. An absent flag cannot establish real-world origin.
- Include L and R at every seat and P01 as the reference. Separate subwoofer measurements require coverage at all seats. Use `--aba-zustand B` to select B from an A-B-A run. A combined L+R check is optional at P01. Check its evidence under `lr_check_gate`. Use `--t-e0` for documented repeatability in dB.
- Recorded calibration paths are never opened. Supply `--mikrofon COPY` for a recorded microphone file. The name, one unambiguous SERNO header and SHA-256 must match. If the manifest lacks a calibration record, also provide an independent `--mikrofon-sha256`. Use `--mic-seriennummer` to check the expected serial. Omitting this check or importing confirmed uncalibrated measurements limits the result. A recorded sound card file requires `--soundkarte COPY` and `--soundkarte-sha256`. Local copies are limited to 4 MiB each.
- Optional inputs in metres include `--room LENGTH WIDTH HEIGHT`, `--koordinaten FILE` for seats and `--modengeometrie FILE` for source positions and dimension ranges. See JSON examples above. Each file is limited to 1 MiB. Axes x, y, z follow width, length and height. Use only one identifier for P01, also known as `sofa_mitte`.
- Exit 2 indicates a stop. Exit 0 confirms import. Check `provenance.import_status`, individual `import_gruende` and warnings. `EINGESCHRAENKT` means limited. Phase is omitted without verified timing. Practice data retain `provenance.synthetisch` regardless of formal validity. Keep the JSON local. It may include private notes, identifiers and settings.

[Herkunft und Lizenz · Origin and licence](HERKUNFT.md)
