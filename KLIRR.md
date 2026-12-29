# 4. RoomEQ-Compare · Klirr aus Dateien / Distortion from files

## Deutsch

**0.3.0 · Erste Stufe.** Dieser optionale Leser zeigt lokale Rohwerte. Für die Auswertung der anderen Vergleiche ist er nicht erforderlich. Er startet kein Messprogramm und ändert keine Dateien. Die vierte Wertung bleibt **Nicht beurteilbar**. Die Werte beschreiben die gesamte Messkette.

Im Ordner RoomEQ-Compare mit Python 3.12 ausführen. Der Pfad bezeichnet eine unveränderte Arbeitskopie eines Ordners nach dem [Dateivertrag von RoomEQ-Distortion](https://github.com/Klaus-ctrl-prog/RoomEQ-Distortion/blob/d656859e/src/rew_distortion/sources/file_loader.py).

    python -I -B klirrlesen.py "Messkopie"

- Das Manifest nennt die Messungs-ID und die fünf Dateien für Version, Liste, Zusammenfassung und Klirr in dBFS und Prozent. Die Kopie bleibt privat. Ein einzelner SPL-Text, eine MDAT oder eine Filterdatei reicht hier nicht.
- Compare prüft Verzeichnis, Dateigrenzen, unveränderte Lesestände, Rollen, Zuordnung, Einheit und Frequenzraster. In dieser Stufe gelten die Originalabfragen mit drei Punkten je Oktave. Nachträgliche Prüfsummen allein bestätigen keine Quelle. Gleichnamige Messungen sind nicht austauschbar.
- Die optionale sechste Antwort heißt `dBr.json` und steht neben dem Manifest. Die interne Funktion `klirr.read` braucht für die Gegenprobe zusätzlich unabhängig gesicherte SHA-256 je Datei einschließlich Manifest, die Messungs-ID und den archivierten Bezug. Die Gegenprobe übernimmt 0,05 dB Toleranz. Die reine Dateiansicht kennt keinen externen Beleg und kennzeichnet die Gegenprobe deshalb immer als offen.
- Zur Zuordnung gehören Messreihe, Platz, Kanal, Durchgang, EQ-Weg, dieselbe Aufnahme, Messpegel in dB SPL und Sweeplänge in Abtastwerten. Archiv und Ziel müssen übereinstimmen. Fehlende Pegel- oder Längenbelege lassen das Paket getrennt. Eine Zuordnung allein erlaubt keinen Vergleich.
- `NO_HARMONICS` bedeutet fehlende Harmonische. `NOISE_LIMITED` gilt bei höchstens 20 dB Abstand des Grundtons zum Störpegel. `H2_IN_NOISE` und entsprechende Hinweise markieren Harmonische am oder unter dem Störpegel. `DBR_UNVERIFIED` meldet eine offene Gegenprobe. `H2_LOW_MARGIN` und entsprechende Hinweise markieren Werte über dem Störpegel mit weniger als 20 dB Abstand je Frequenz und Ordnung. Sie gelten als nicht beurteilbar. 20 dB bedeuten in der Rechenprobe ein Amplitudenverhältnis von zehn zu eins. Diese vorläufige Grenze erlaubt auch bei größerem Abstand keine Bewertung echter Messungen. Ein fehlender oder verdeckter Wert belegt keinen niedrigen Klirr. Die Zahlen sind die unveränderten Angaben aus der Datei.

## English

**0.3.0 · File input only.** Run `python -I -B klirrlesen.py "Copy" --en` from the package directory with Python 3.12. The reader opens a local copy of the RoomEQ-Distortion five-response bundle. It does not connect to REW, change the source or enable a verdict. Other comparisons remain independent.

The manifest links the UUID to version, measurement list, summary and both distortion tables (dBFS and percent, three points per octave). A separate `dBr.json` requires independent checksums and capture evidence for cross-checking (0.05 dB tolerance). The command only displays unlinked raw values. Binding requires the same sweep, series, seat, channel, run, EQ path, measured SPL and sweep length in samples.

Missing harmonics, a fundamental no more than 20 dB above noise or harmonics at or below the noise floor remain inconclusive. `H2_LOW_MARGIN` and similar notes mark harmonics above the noise floor with less than 20 dB of separation at that frequency. They are not assessable. The 20 dB threshold represents a tenfold amplitude ratio in the synthetic test. Even a larger margin does not qualify real measurements for assessment. A missing check cannot indicate low distortion. The numbers refer to the entire measurement chain.

## Herkunft / Attribution

Local reader, parser, models, provenance and identity from RoomEQ-Distortion d656859e, with formatting and standard library adjustments. Only the numerical dBr check from live_check.py is included. See [LICENSE-Distortion](LICENSE-Distortion). No network client, live settings, raw recordings or private test packages are included.
