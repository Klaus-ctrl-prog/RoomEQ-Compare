# Archivleser · Archive reader

**Deutsch** · RoomEQ-Compare nutzt ausgewählte Leseprüfungen aus [Spatial-Analyzer](https://github.com/Klaus-ctrl-prog/Spatial-Analyzer/tree/6e30c70f3cc11dd2d28ee7d59766b5043afd8142/spatial_analyzer). Sie liegen im Paket. Es gibt keinen automatischen Download, keine Live-Abfrage und keinen Zugriff auf die in der Messung genannten Kalibrierpfade. Die Prüfung umfasst die archivierten Belege. Eine Quittung bestätigt keinen physischen Aufbau. Die Prüfsumme der Vorgabe muss unabhängig vorliegen.

**English** · RoomEQ-Compare includes selected read-only checks from Spatial-Analyzer. It does not download dependencies, contact REW or open calibration paths from measurements. It checks recorded evidence. A receipt cannot verify a physical setup. Obtain the expected digest for the instructions independently.

## Drei Archive vergleichen · Compare three archives

- **REW-Archiv-1** · Manifestversion 2, Profil `wohnzimmer`, P01 bis P07. Einzelkanäle L am Fenster, R zum Flur. Die Tabelle `WOHNZIMMER` in `messkette.py` bildet die erlaubten Blockrollen ab. Die Prüfung ohne Block bleibt möglich. Für beide Kanäle müssen an jedem gewählten Platz alle drei Phasen vorhanden sein. Eine erlaubte Einzelrolle reicht dafür nicht aus.
- **REW-Archiv-1** · Manifest version 2, profile `wohnzimmer`, P01 to P07. Single channels L by the window and R facing the hall. The `WOHNZIMMER` table in `messkette.py` records allowed block roles. Archives without a block remain supported. The comparison requires all three phases on both channels at every selected seat.
- Nur ungeglättete, lineare SPL-Daten. Dezimalwerte der Antwort als Float32 in Big-Endian-Bytefolge dekodieren. Der Impulsnachweis verwendet Float64 in Little-Endian-Bytefolge, Startzeit, Zeitintervall und Normierungsmerkmal. Die Standardbibliothek ersetzt hier NumPy.
- Only unsmoothed linear SPL responses. Decode binary values as big-endian float32. The impulse digest covers little-endian float64 samples, start time, time step and normalization flag. These operations use the Python standard library.

## Ein Archiv einlesen · Import one archive

Der separate Aufruf [import-rew](IMPORT.md) nutzt dieselben Archivprüfungen. Die zusätzlichen Fachregeln für das Einzelarchiv umfassen auch SUB, SAXX und die B-Auswahl. Für Raster, Interpolation, Phasenentfaltung und Impulsrechnung nutzt dieser Aufruf NumPy. Die drei Lesezugriffe in `import_rew.py` ergänzen den bestehenden Dateileser. Die Kommandozeile, das Schreiben ohne Ersetzen und der Abgleich mit ausdrücklich gewählten Kopien sind lokale Anpassungen. Tests in [tests/test_import_rew.py](tests/test_import_rew.py).

The separate [import-rew](IMPORT.md) command shares the archive checks and also handles SUB, SAXX and selection of B. This command uses NumPy for grids, interpolation, phase unwrapping and impulse calculations. Three additional reader methods extend the existing file reader. Local adaptations include argument handling, writing without replacement and checking explicitly chosen calibration copies. Source ranges below describe the original code before adaptation.

## Kampagnen · Campaigns

Die getrennte [Kampagnenprüfung](KAMPAGNEN.md) liest ausdrücklich gewählte Berichte. Die Messung und der Abruf mit REW bleiben außerhalb. Nur die Auswertung gespeicherter Rohkurven importiert hier NumPy. Im Vergleich gelten zusätzliche Prüfungen für Run-ID, vollständige Bandgrenzen, positive Fensterbreiten, eindeutige Positionen, lineare ungeglättete Frequenzgänge, zusammenpassende Streuung und alle Kombinationen der Geräteangaben beim Nullvergleich. Die Vorschau wählt keine Messung aus.

The [campaign command](KAMPAGNEN.md) reads selected reports offline. Only the separate raw response calculation for campaigns imports NumPy. Additional checks cover run IDs, band definitions, positive window widths, positions, unsmoothed linear responses, consistent spread and equipment across baseline and comparison reports. Preview never starts comparison.

## Zuordnung · Source map

Spatial-Analyzer `6e30c70f3cc11dd2d28ee7d59766b5043afd8142` · Copyright (c) 2026 Klaus · [MIT](LICENSE-Spatial). Die Zeilen beziehen sich auf die Originale in `spatial_analyzer/`. Source line numbers refer to the upstream files, including adapted checks.

| Ziel · Target | Regeln · Checks | Probe · Test |
| --- | --- | --- |
| archiv.py | Archiv, Index, Paket, Nachweis · Archive, index, packet, evidence | test_read_and_recheck, test_invalid_packets |
| messdaten.py | Raster, Einheiten, Zeiten, Fingerabdruck · Grid, units, timing, fingerprint | test_read_and_recheck, test_invalid_packets |
| messmanifest.py | Profil, Version, Begleitdatei, Fenster · Profile, version, sidecar, windows | test_profile_version_and_dry_run, test_partial_signed_record, test_invalid_packets |
| messkette.py | Kanal, Block, Eingang, Mikrofon · Channel, block, input, microphone | test_role_and_channel, test_microphone_binding, test_chain_and_timestamp |
| import_rew.py | Offline-Aufruf und neue Datei · Offline command and new output | test_schreibabbruch, test_ohne_numpy |
| importdaten.py | Auswahl, Warnungen, L+R, Koordinaten · Selection, warnings, L+R, coordinates | test_aba, test_koordinaten_nicht_doppelt |
| importkurven.py | Raster, Phase, Impuls · Grid, phase, impulse | test_kanalwerte_und_grenzen, test_ohne_timing_und_fingerabdruck |
| importnachweis.py | Bestätigte Kopien · Verified copies | test_cal_nur_aus_kopie, test_cal_kein_eindeutiges_serno |
| kampagne.py | Vergleich und Nullvergleich · Comparison and baseline | tests/test_kampagne.py |
| kampagne_auswertung.py | Bandpegel und Streuung · Band level and spread | tests/test_kampagne.py |
| nachmessung.py | Herkunft, Gerätebelege, Warnungen, Zeitstatus · Origin, equipment records, warnings, timing status | tests/test_vergleich.py |

Die ersten vier Testgruppen stehen in [tests/test_archiv.py](tests/test_archiv.py). The digest column below identifies each upstream source before adaptation.

| Ziel · Target | Quelle · Source | Zeilen · Lines | SHA-256 |
| --- | --- | --- | --- |
| messdaten.py | rew_konventionen.py | 12–14, 23–24 | `ea9c313a8709390224bb03de0504eef3323392a90e8a04dc6971041d6298db04` |
| messdaten.py | rew_client.py | 37–38, 184–188, 736–873 | `33d9805d1a53f1e0954d82440f25bbbcf5af3c39b3dd1ba2aa94b2ecdfa8b031` |
| messdaten.py | provenance.py | 115–122 | `9af8ea5d900cff4421076248b0aadf1a4aa428a41a9fb4943b4111b9a14480a0` |
| messkette.py | mic_calibration.py | 17, 60–111, 134–165 | `3619ab39703fbc58a39d9676597526016d25b5009c587f28e1c0d27a60ae9169` |
| messkette.py | guided_session.py | 165–178, 410–458, 485–517, 544–581, 907–914, 962–974, 980–1043, 2762, 2767–2769, 2825–2826 | `9b5bf627e152d3ac72e78ed0ddb994ae66ad1d212cc0551276149383f17ab9b4` |
| messkette.py | rew_import.py | 275–292 | `0160a929b7e5ac0d7d52483fc6ef293bf5b07be7b99086679caa067b94b053cc` |
| messmanifest.py | guided_session.py | 1959, 1963–1965 | `9b5bf627e152d3ac72e78ed0ddb994ae66ad1d212cc0551276149383f17ab9b4` |
| messmanifest.py | session_integrity.py | 15, 45–51 | `3fc09601ec1d44ddf4872cc353742467a5404e9d833afd27eca1cf78d1fd0b82` |
| messmanifest.py | provenance.py | 33–40 | `9af8ea5d900cff4421076248b0aadf1a4aa428a41a9fb4943b4111b9a14480a0` |
| messmanifest.py | rew_import.py | 74–75, 85–86, 124–132, 192–247, 264–272, 465–474, 503–510, 642–666 | `0160a929b7e5ac0d7d52483fc6ef293bf5b07be7b99086679caa067b94b053cc` |
| archiv.py | rew_archiv.py | 27–63, 69–114, 128–157, 250–293, 308–321 | `a630e5888dd828c160cad65719e23c3758cd2f69647e0c52a0476fc6c6481be0` |
| importkurven.py | models.py | 94–110 | `4914eda86cf435141c803f6de320d47b2b60ed75de30d52c0b8c9dc107693f2d` |
| importkurven.py | grid.py | 16–135, 155–174 | `02486c083301aeddbb64655170d8f2d89b56ee4953374235670fb35cfba52084` |
| importkurven.py | axial_diagnosis.py | 19–20, 30–59 | `b6865d90c6d40e307e79d94a3a048e9c270f098794adefe4c4832f1ad28c9150` |
| importkurven.py | spatial_coverage.py | 40–47 | `08fd5eb66fa8b2583adea3054a30a4196fa8effaa39aacf7cf8a6a75ea9c03b9` |
| importkurven.py | rew_import.py | 76–82, 89–94, 397–462, 477–498 | `0160a929b7e5ac0d7d52483fc6ef293bf5b07be7b99086679caa067b94b053cc` |
| importnachweis.py | mic_calibration.py | 18–37, 236–254 | `3619ab39703fbc58a39d9676597526016d25b5009c587f28e1c0d27a60ae9169` |
| importnachweis.py | provenance.py | 23–30, 43–45, 75–104 | `9af8ea5d900cff4421076248b0aadf1a4aa428a41a9fb4943b4111b9a14480a0` |
| importdaten.py | rew_import.py | 67–73, 97–189, 250–263, 295–395, 513–641, 669–973 | `0160a929b7e5ac0d7d52483fc6ef293bf5b07be7b99086679caa067b94b053cc` |
| importdaten.py | guided_session.py | 650–671, 1276, 1307–1341, 1688, 1695, 1767–1857, 2772–2778 | `9b5bf627e152d3ac72e78ed0ddb994ae66ad1d212cc0551276149383f17ab9b4` |
| import_rew.py | rew_archiv.py | 294–306 | `a630e5888dd828c160cad65719e23c3758cd2f69647e0c52a0476fc6c6481be0` |
| kampagne.py | kampagne_auswertung.py | 23–27 | `0bdfd4fecb9838358b1231bdebd8382e287c57a9233340a76c5960b334ba6dc3` |
| kampagne.py | kampagne_vergleich.py | 18–26, 31–47, 60–266 | `a74fc044ca2935077ff21d10c426e00258724bb127636649672ed3dcff57cb7d` |
| kampagne_auswertung.py | kampagne_auswertung.py | 13–18, 28–49, 50–70 (Dateiadapter · offline adapter), 72–132 | `0bdfd4fecb9838358b1231bdebd8382e287c57a9233340a76c5960b334ba6dc3` |
| laeufe.py | compare.py | 44–133, 145–163, 181–325, 328–367, 371–384, 394–432 (angepasst · adapted) | `7832616fd1e7fe3633e01e0f08c1250e5382e75f4928133404afa3ee26791aa7` |
| laeufe.py | averaging.py | 28, 42–63 | `55419044d6b0dcb939348af0d679a9815fa8eb6a3dd0bcf8bdd068c929392183` |
| laeufe.py | mic_calibration.py | 257–267 | `3619ab39703fbc58a39d9676597526016d25b5009c587f28e1c0d27a60ae9169` |
| laeufe.py | reporting.py | 270–284 | `90980f904d53fb34db984b86c6bf3e0d390c1a4aed07caf843ca9c8c4c899895` |
