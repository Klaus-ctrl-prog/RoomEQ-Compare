# Archivleser · Archive reader

**Deutsch** · RoomEQ-Compare nutzt ausgewählte Leseprüfungen aus [Spatial-Analyzer](https://github.com/Klaus-ctrl-prog/Spatial-Analyzer/tree/6e30c70f3cc11dd2d28ee7d59766b5043afd8142/spatial_analyzer). Sie liegen im Paket. Es gibt keinen automatischen Download, keine Live-Abfrage und keinen Zugriff auf die in der Messung genannten Kalibrierpfade. Die Prüfung umfasst die archivierten Belege. Eine Quittung bestätigt keinen physischen Aufbau. Die Prüfsumme der Vorgabe muss unabhängig vorliegen.

**English** · RoomEQ-Compare includes selected read-only checks from Spatial-Analyzer. It does not download dependencies, contact REW or open calibration paths from measurements. It checks recorded evidence. A receipt cannot verify a physical setup. Obtain the expected digest for the instructions independently.

## Grenzen · Limits

- **REW-Archiv-1** · Manifestversion 2, Profil `wohnzimmer`, P01 bis P07. Einzelkanäle L am Fenster, R zum Flur. Die Tabelle `WOHNZIMMER` in `messkette.py` bildet die erlaubten Blockrollen ab. Die Prüfung ohne Block bleibt möglich. Für beide Kanäle müssen an jedem gewählten Platz alle drei Phasen vorhanden sein. Eine erlaubte Einzelrolle reicht dafür nicht aus.
- **REW-Archiv-1** · Manifest version 2, profile `wohnzimmer`, P01 to P07. Single channels L by the window and R facing the hall. The `WOHNZIMMER` table in `messkette.py` records allowed block roles. Archives without a block remain supported. The comparison requires all three phases on both channels at every selected seat.
- Nur ungeglättete, lineare SPL-Daten. Dezimalwerte der Antwort als Float32 in Big-Endian-Bytefolge dekodieren. Der Impulsnachweis verwendet Float64 in Little-Endian-Bytefolge, Startzeit, Zeitintervall und Normierungsmerkmal. Die Standardbibliothek ersetzt hier NumPy.
- Only unsmoothed linear SPL responses. Decode binary values as big-endian float32. The impulse digest covers little-endian float64 samples, start time, time step and normalization flag. These operations use the Python standard library.

## Zuordnung · Source map

Spatial-Analyzer `6e30c70f3cc11dd2d28ee7d59766b5043afd8142` · Copyright (c) 2026 Klaus · [MIT](LICENSE-Spatial). Die Zeilen beziehen sich auf die Originale in `spatial_analyzer/`. Source line numbers refer to the upstream files, including adapted checks.

| Ziel · Target | Regeln · Checks | Probe · Test |
| --- | --- | --- |
| archiv.py | Archiv, Index, Paket, Nachweis · Archive, index, packet, evidence | test_read_and_recheck, test_invalid_packets |
| messdaten.py | Raster, Einheiten, Zeiten, Fingerabdruck · Grid, units, timing, fingerprint | test_read_and_recheck, test_invalid_packets |
| messmanifest.py | Profil, Version, Begleitdatei, Fenster · Profile, version, sidecar, windows | test_profile_version_and_dry_run, test_partial_signed_record, test_invalid_packets |
| messkette.py | Kanal, Block, Eingang, Mikrofon · Channel, block, input, microphone | test_role_and_channel, test_microphone_binding, test_chain_and_timestamp |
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
