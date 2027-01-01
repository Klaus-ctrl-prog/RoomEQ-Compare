[RoomEQ-Compare 0.4.0 herunterladen / Download · ZIP](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/releases/download/v0.4.0/RoomEQ-Compare-0.4.0.zip)

# RoomEQ-Compare

## 0.4.0 · Vorabversion / Pre-release · 2027-01-01

- Beim Schließen eines Platzvergleichs wird die laufende Arbeit abgebrochen. Fenster werden im Hauptthread freigegeben. / Closing a seat comparison requests cancellation. Windows are released on the UI thread.
- **Korrektur gegenüber 0.3.0 / Fix since 0.3.0** · Der Einzelvergleich erkennt die REW-Glättung „Variable“ und „Var“ als gleich. Verschiedene Glättungen bleiben offen. / Single-pair comparison now recognises REW’s “Variable” and “Var” as the same smoothing. Different settings still block comparison.

- **REW** · Gemeinsames Band und logarithmische Interpolation für lineare und gerundete Frequenzraster. Hauskurve nur nach Pegelwahl. / Shared band and log-frequency interpolation for linear and rounded grids. Explicit level choice for house curves.
- **Mehrere Plätze / Multiple seats** · Lokale REW-Texte automatisch zuordnen, offene Fälle per Klick klären, größte Verluste je Kanal zeigen. Zwei künstliche Beispiele, nur Methode 1. / Match local REW texts, resolve gaps by selection and see the largest loss per channel. Two synthetic examples, frequency response only.
- **Deutsch** · Die [Bassübung](README.md) vergleicht den Pegel, den Abstand zum Ziel und den relativen Nachlauf an zwei künstlichen Plätzen. Fehlende Angaben halten das Zeiturteil offen. Ein separates Beispiel erklärt den gemeinsamen Vorpegel. Bei einer vorübergehend gesperrten Tcl-Startdatei versucht Compare den Start einmal erneut.
- **English** · [Bass practice](README.en.md) compares level, distance from target and relative late energy at two synthetic seats. Missing evidence leaves timing open. A separate example explains the shared preamp. Compare retries once if a Tcl startup file is temporarily unavailable.

## 0.3.0 · 2026-12-29 · Vorabversion / Preview

- [6. Zeitverlauf](README.md) zeigt lokale WAVs und Modellbeispiele mit deutschen und englischen Hinweisen. Ohne Zeitbeleg bleibt die Bewertung offen.
- [6. Waveforms](README.en.md) displays local WAV files and examples with German and English guidance. Timing must be verified before any assessment.

- [Player-Projekt auswerten](README.md) mit künstlichen Kurven, kontrollierter Zuordnung, Hauptplatz und ungünstigster Änderung je Kanal. Kein Hörurteil und keine Gerätefreigabe.
- [Analyse a Player project](README.en.md) using synthetic curves, checked assignments, the main seat and the least favourable change on each channel. No listening verdict or equipment approval.

- Klirr zeigt je Frequenz und Ordnung einen Hinweis bei weniger als 20 dB Abstand zum Störpegel. Die Grenze gilt nur für die Rechenprobe.
- A warning now identifies each harmonic less than 20 dB above the noise floor at a given frequency. This is a test threshold only.
- [Klirr aus Dateien](KLIRR.md) getrennt und ohne REW lesen. Noch kein Vergleich zwischen Reihen.
- Read local distortion files separately. No live access or comparison across runs.

- Compare schützt die Spitzen der Vergleichskopien mit einer zweiten Schätzung und zusätzlicher gemeinsamer Absenkung.
- Compare checks peaks with a second estimator and adds shared headroom to the comparison copies.
- Optionale Pegelprobe für zwei oder drei künstliche Fassungen mit dem Player. Keine Wiedergabe oder Aufnahme.
- Optional Player level check for two or three synthetic versions. No playback or recording.
- [Hörvergleich](HOEREN.md) mit künstlichen Beispielen ohne Ton üben. Die Wahl bleibt bis zur gemeinsamen Auflösung verdeckt.
- [Practise a listening comparison](HOEREN.md) with silent, synthetic examples. Choices stay hidden until all contributions are closed.
- Drei Reihen im Fenster prüfen. Der Bericht zeigt die Prüfart, fehlende ursprüngliche Plannachweise und ausgelassene Messungen. Eine separate Bestätigung gilt nur für den geprüften Stand.
- Check three runs in the window. Reports retain review level, missing pre-recording plan digests and excluded measurements. An external review applies to a single file set.

- [Aufnahmebelege](UEBERGABE.md) für drei Reihen prüfen. Die neue Vorgabe ist zunächst nur selbst geprüft. Eine unabhängige Bestätigung erfolgt gesondert.
- Check local recording evidence for three runs. The new instruction records a self-check. Independent confirmation is separate.

- [Zwei fertige Auswertungen](LAEUFE.md) mit getrennten Kurven je Kanal, Moden und Hinweise zum Pegelabgleich.
- Compare [two completed analyses](LAEUFE.md#two-completed-analyses) with separate channel curves, modes and alignment notes.
- [Kampagnen](KAMPAGNEN.md) anhand zweier gespeicherter Berichte vergleichen, bei Bedarf mit Nullvergleich. Die Ordnersuche schlägt zwei Dateinamen vor. Für die Einzelrechnung aus gespeicherten Rohkurven gibt es eine separate Schnittstelle.
- Compare two saved [campaign reports](KAMPAGNEN.md) with an optional baseline. Folder search suggests two filenames. A separate function evaluates stored raw curves.

- [Ein Archiv einlesen](IMPORT.md) mit dem optionalen Befehl `import-rew`. Er prüft eine externe Archivprüfsumme und lokale Kalibrierkopien. Die bisherigen Vergleiche laufen weiterhin ohne NumPy.
- [Import one archive](IMPORT.md) with the optional `import-rew` command. It checks an external archive digest and local calibration copies. Existing comparison modes still run without NumPy.

## 0.2.0 · Vorabversion / Preview

### Deutsch

- Drei geprüfte Arbeitskopien von REW-Archiv-1 direkt mit Python 3.12 vergleichen. Die zusätzliche Spatial-Installation entfällt.
- Der Leser prüft Manifestversion 2 und das Profil **wohnzimmer** vor der Auswertung. Eine falsche oder fehlende Angabe konnte bislang bei passenden Einzelbelegen unbemerkt bleiben.
- [Anleitung](README.md) mit Schritt 4, Rückmeldeformularen und [privater Sicherheitsmeldung](SECURITY.md). Der Vergleich mit kalibrierten Geräten steht noch aus.

### English

- Compare three verified REW-Archiv-1 working copies directly in Python 3.12. A separate Spatial installation is no longer needed.
- The reader now checks manifest version 2 and the **wohnzimmer** profile. Missing or different values could previously pass with matching individual records.
- [Instructions](README.en.md) for step 4, feedback forms and [private reporting](SECURITY.md). A calibrated hardware run is still pending.

## 0.1.0 · Vorabversion / Preview

### Deutsch

- [Deutschen Beispielbericht](Berichte/de.html) direkt nach dem Entpacken offline in Brave ansehen. [Anleitung](README.md)
- Zielfehler für links und rechts vor und nach einer Änderung je Platz vergleichen. Die Bandtabellen zeigen die Unterschiede zwischen den Kanälen.
- Das Fenster beendet die Beispielprüfung nach dem ersten vollständigen Bericht. Für eigene Ordner bleibt die laufende Prüfung verfügbar. Die Paketprüfung vergleicht beide Berichte mit der Neuberechnung.
- Zwei REW-Einzeltexte als ungeprüfte Vorschau vergleichen. Textleser geprüft an einem Exportpaar aus REW 5.40 Beta 156.
- Für Bild und Tabelle zwei ungeglättete Exporte über 1/12 Oktave mitteln. Frequenzachse ab 20 Hz, soweit Daten vorhanden sind. Pegelhinweis und Vergleichsmittel bleiben bei den Exportwerten.
- Auf jeder Druckseite steht UNGEPRÜFT. Fehlt der Pegelbezug beidseitig, warnt die Vorschau bei der Differenzanzeige.
- Nur künstliche Beispiele. Ein kalibrierter Durchlauf mit Geräten steht aus. Kein allgemeiner MDAT- oder Textimport, kein Ton und keine Filterübertragung.

### English

- Open the [English example](Berichte/en.html) offline in Brave after extraction. [Instructions](README.en.md)
- Compare each channel’s target error before and after a change at each seat. The band tables show the differences between channels.
- The demo stops checking after the first complete report. Monitoring remains available for your own folders. The package check compares both reports with freshly calculated results.
- Compare two REW text exports in an unverified preview. Text reader tested with one pair of exports from REW 5.40 Beta 156.
- Average two unsmoothed exports over 1/12 octave for the plot and table. Show standard ticks starting at 20 Hz where available. The volume notice and comparison mean still use the exported levels.
- Each printed page is marked UNVERIFIED. A visible warning accompanies differences when both level references are absent.
- The examples use artificial data. A calibrated hardware run is pending. No general MDAT or text import, audio playback or filter transfer.
