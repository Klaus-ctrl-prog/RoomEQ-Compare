# RoomEQ-Compare
[Download · RoomEQ-Compare-0.2.0.zip](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/releases/download/v0.2.0/RoomEQ-Compare-0.2.0.zip)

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
