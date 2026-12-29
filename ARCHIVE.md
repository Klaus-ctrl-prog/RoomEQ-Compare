# Drei Archive · Three archives

Die Zusatzfunktion liest lokale Arbeitskopien. Der integrierte Leser für REW-Archiv-1 benötigt nur Python 3.12. Er unterstützt nur Manifestversion 2 und das Profil **wohnzimmer** mit P01 bis P07. Geprüft wurden künstliche Archive. Die Anwendung ist auf den Aufbau mit L am Fenster und R zum Flur beschränkt. Der neue [Prüfkern für Aufnahmebelege](UEBERGABE.md) prüft getrennte Plan- und Aufnahmedateien. Im Fenster dafür **Drei Reihen** wählen. Die Übergabe aus Plan steht aus. Der folgende Aufruf verwendet das bisherige Format.

The built-in REW-Archiv-1 reader uses local copies and Python 3.12 only. It supports manifest version 2 and the **wohnzimmer** profile with P01 to P07. Testing used synthetic archives. This setup requires L by the window and R facing the hall. The new evidence checker uses a separate format. Choose **Three runs** in the window. Plan integration is pending. The command below uses the existing format.

Im Ordner über RoomEQ-Compare starten. / Run from the parent of RoomEQ-Compare.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py Reihen --quittung Soll.txt -o Bericht
python -I -B -X utf8 RoomEQ-Compare/compare.py Series --receipt Expected.txt --practice --en -o Exercise
~~~

Im Quellordner genau drei Unterordner mit je einer Archiv.json, ferner **eine** Freigabe.json oder Plan.json. Für eine externe Vorgabe dient **--freigabe DATEI**. Die Prüfsumme bezieht sich auf diese Vorgabe, einschließlich Zeilenenden. **--uebung** ist für künstliche Archive Pflicht. Fehlende oder doppelte Belege stoppen den Import. Reihenfolge und Zustände werden überprüft. Namen und Änderungsdatum entscheiden nie.

Provide exactly three archive subfolders with Archiv.json each and a single Freigabe.json or Plan.json in their parent. Use **--plan FILE** for an external instruction file. The independent digest covers that file byte for byte. Use **--practice** for synthetic archives. Missing or duplicate evidence stops import. Names and modification dates do not determine roles.

## Freigabe.json · UTF-8

| Schlüssel / Key | Bedeutung / Meaning |
| --- | --- |
| synthetisch | Wahrheitswert für die ganze Reihe / Boolean practice flag |
| wertbar, anwendung_bestaetigt | Auswertung und Filteranwendung unabhängig bestätigt / Independently checked eligibility and actual profile use |
| kanaltest | L = Fenster, R = Flur |
| filterquelle | Je Kanal die Ortskennung der Filterquelle / Seat ID supplying filters per channel |
| orte | Je Ortskennung rolle (Hauptplatz, nah, fern) und position / Role and position for every seat ID |
| hz, ziel | Gemeinsames Frequenzraster und festes Ziel in dB / Shared frequency grid and fixed target in dB |
| aufbau | Gemeinsame dokumentierte Bedingungen / Documented setup shared across all runs |
| profilabgleich | Bestätigter Profilhash je Kanal / Verified profile digest per channel |
| reihen | vorher, wiederholung, nachher. Jeweils genau sha256 (Archiv.json), aba (Zustand / state), geprueft (bestätigt / confirmed) |

Aufbau / Setup keys · weg, pegel, kalibrierung, ausrichtung, kapsel_cm, tuer, sampling, sweep, fenster, bezug, balance, stopfen, hochpass, sub, desk, wall, hoehen, bass, phasenkorrektur.

Das ältere Planformat enthält archive mit Aufbau je Phase und Profilabgleich bei nachher. Ohne Kennzeichnung im Manifest braucht der Messweg ausdrücklich synthetisch=false im Plan, bestätigte Dateikalibrierung und widerspruchsfreie Messdaten. Trockenläufe sowie künstliche Kennzeichen sperren diesen Weg. Eine Prüfsumme belegt den Datenstand. Die tatsächliche Aufstellung und Herkunft müssen unabhängig geprüft sein.

The older plan format embeds setup per phase in archive and the profile comparison under nachher. If the manifest lacks an origin flag, measurement mode requires explicit synthetisch=false in the plan, confirmed file calibration and consistent measurement evidence. Dry runs and synthetic markers block that mode. A checksum identifies the data. Physical setup and origin require independent confirmation.

## Fehlende KEF-Werte und Warnungen / Missing KEF values and warnings

Fehlen automatische KEF-Werte, auch die Lautstärke, muss der unabhängig geprüfte Plan zusätzlich auf oberster Ebene `"aufbau_bestaetigt": true` enthalten. Erst nach Abgleich am Gerät setzen. Alle Angaben unter `aufbau` und die Bestätigung jeder Reihe bleiben erforderlich. Übernommene Gerätewerte müssen einander auch über Lücken hinweg entsprechen. Fehlende Werte bleiben leer und erscheinen als „nicht automatisch belegt“. Es wird kein Wert geschätzt. Die Freigabe für einen Filter oder ein Gerät bleibt getrennt.

When KEF readings are incomplete, including volume, the independently checked plan also requires top-level `"aufbau_bestaetigt": true` after checking the actual setup. Complete setup documentation and individual run confirmations remain mandatory. Conflicting readings block the comparison across all runs. Missing readings remain unknown and are listed on the report.

Die von Spatial erwarteten Warnungen "clipping" und "aba_drift" stehen im Blatt. Fehler, andere Warnungen und unklare Metadaten sperren weiter. Im Messbetrieb erlaubt INCONCLUSIVE ausschließlich den Vergleich der Pegelverläufe. Betroffene Reihen werden genannt. Fehlender Zeitstatus, FAIL und unbekannte Werte sperren. Für die Archivübung ist weiterhin OK erforderlich. Keine Freigabe für Phase, Summe aus links und rechts, Laufzeit oder Export. Der kalibrierte Gesamtlauf bleibt ungeprüft. Archive unverändert lassen.

The report lists expected clipping and aba_drift warnings. Other warnings, errors and unclear metadata still block the comparison. For measurement archives, INCONCLUSIVE permits a magnitude-only comparison. Affected series are listed. Missing timing status, FAIL and unknown values block the analysis. Practice archives still require OK. No approval for phase, channel summation, delay or export. The calibrated workflow remains unverified. Leave the archives unchanged.

Fehlt die Bestätigung des Aufbaus im geprüften Plan und verlangt ein fehlender KEF-Wert eine Entscheidung, bietet das Fenster die Bestätigung für genau diesen Datenstand an. Nur nach eigener Kontrolle am Gerät wählen. Die Entscheidung gilt ausschließlich für diese Prüfung, wird im Ergebnis unter Stand.json dokumentiert und ändert die Vorgabe nicht. Ein ausdrückliches Nein oder ein Widerspruch sperrt weiterhin. Die Kommandozeile verlangt die Bestätigung im Plan.

If the checked plan contains no setup decision and a KEF value is missing, the window can record an explicit confirmation for the current evidence only. Check the physical setup first. Stand.json records the decision outside the unchanged source. An explicit refusal or conflicting evidence still blocks processing. The command line still requires confirmation in the plan.

[Herkunft und Grenzen des Lesers · Reader sources and limits](HERKUNFT.md)
