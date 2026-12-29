# Von 1. RoomEQ-Plan zu 4. RoomEQ-Compare

**RoomEQ-Aufnahme-1** · Vertrag für die lokale Übergabe. Entwurf für Plan. Der Prüfkern von Compare erzeugt daraus **RoomEQ-Freigabe-2**. Einbau in Plan und echte Aufnahmebelege stehen aus.

## Vor der ersten Aufnahme

Plan legt `Vergleichsplan.json` mit `format` gleich `RoomEQ-Aufnahme-1`, `art` gleich `Plan`, `sitzung`, `synthetisch`, `rollen`, `orte`, `kanaltest`, `filterquelle`, `hz`, `ziel` und `aufbau` fest. **Vor der ersten Messung** speichert Plan die SHA-256 der unveränderten Datei als `plan_sha256` im Anfangsstand des Laufs. Jedes Manifest übernimmt diesen Wert aus dem gesicherten Anfangsstand. Beim Fortsetzen und vor jeder Sicherung erneut damit vergleichen. Compare prüft jedes Manifest gegen die Plankopie. Eine Abweichung sperrt. Fehlt der Eintrag, nennt der Bericht die betroffene Reihe. Dann ist nur die Selbstprüfung möglich.

- Die drei Schlüssel von `rollen` sind `vorher`, `wiederholung` und `nachher`. Jeweils `lauf` als eigene Blockkennung, `block` als Ganzzahl 1 bis 4 und `aba` als gewählter Zustand oder null. Sitzung, echte Läufe und Versuche verwenden jeweils 32 kleine Hexzeichen. Nur in Übungen sind andere Laufnamen und ein leerer Block zulässig.
- `orte` enthält die ausgewählten Plätze aus P01 bis P07 mit `position` und `rolle` gemäß [Archivweg](ARCHIVE.md). Genau ein Hauptplatz und mindestens ein naher Kontrollplatz. `kanaltest` ordnet L dem Fenster und R dem Flur zu. `filterquelle` bestimmt je Kanal den Quellplatz. `hz` ist das positive logarithmische Raster, `ziel` die gleich lange Zielkurve in dB. Alle 19 Angaben von `aufbau` sind belegt, `sampling` in ganzen Hz, etwa `48000 Hz`.

## Bei jeder Sicherung

Plan sichert nach vollständigem Rücklesen die ursprünglichen Nachweise getrennt. Erst nach der dritten vollständigen Reihe legt Plan `Aufnahme.json` neben die unveränderte Plankopie und die drei REW-Archiv-1-Ordner. Diese Datei trägt dasselbe `format`, `art` gleich `Aufnahme`, dieselbe `sitzung`, `plan_sha256` und `reihen` mit denselben drei Rollenschlüsseln. Pro Rolle sind diese Felder erforderlich.

- `lauf`, `block`, `aba`, `versuch`, `manifest_sha256`, `pakete_sha256`, `auftrag_sha256`, `archiv_sha256`, `kanaltest`, `aufbau`, `geprueft` und `anwendung`. Erst nach Prüfung von Pegel, Störungen und Messbedingungen gilt `geprueft` als wahr. Fehlt nur die frühere Summe der Archiv.json, erhält dieses Feld null und die Lücke bleibt sichtbar.
- `anwendung` nennt `weg`, `bezug`, `von` und `bis` in ISO 8601 mit T und +00:00 über alle verwendeten Messungen, `weiterer_eq` ausdrücklich falsch, `quelle` und `aktiv`. Bei `Technik` enthält `aktiv` L und R, je null in den ersten beiden Reihen, danach die nachgewiesenen Profilwerte. Bei technisch nicht auslesbarer Anwendung gilt `Vor Ort` mit `aktiv` gleich null. Dann ist eine persönliche Bestätigung nötig. Ein Widerspruch sperrt.

## Prüfsummen und Ergebnis

SHA-256 der tatsächlichen Dateibytes für Plan, Manifest und Archivindex. Für Objekte gilt `nachmessung.bytes_von` mit UTF-8, sortierten Schlüsseln, kompakten Trennzeichen und abschließendem LF. Die Paketsumme bezieht sich auf `Archiv.json.daten`, der Profilwert auf `equaliser` und `filters` als gemeinsames Objekt. Der Auftragswert bindet `sitzung`, `plan_sha256`, `rolle` und die ersten sechs oben genannten Reihenfelder.

Compare prüft die lokale Kopie und schreibt `Freigabe.json` in einen neuen Ordner. Stufe **Selbst geprüft · Nicht unabhängig bestätigt**. Eine unabhängige Bestätigung erfordert eine eigene Entscheidung zum genauen Stand. Die Freigabe gilt nur für die Auswertung.
