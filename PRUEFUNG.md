# Zweite Prüfung · Independent review

**Selbst geprüft · Nicht unabhängig bestätigt** ist die Grundstufe. Die erste Auswertung braucht keine zweite Person. Für **Unabhängig bestätigt** prüft eine zweite Stelle am Original den gesicherten Plan, alle Rollen und Messreihen, die tatsächliche Filteranwendung und die endgültige Freigabe.json. Sie berechnet deren SHA-256 unabhängig. Fehlende Prüfsummen aus Plan oder Aufnahme lassen nur die Grundstufe zu. Ein persönliches Ja belegt für sich allein keine unabhängige Prüfung.

**Self-checked · Not independently confirmed** is the default. An independent reviewer checks the original plan, all roles and recordings, actual filter use and the exact Freigabe.json. The reviewer computes its SHA-256 independently. Missing original plan or archive checksums limit the result to a self-check. A personal confirmation alone is insufficient.

## Übergabe durch die Prüfstelle · Reviewer handoff

Die Prüfstelle legt ihre Entscheidung in einem getrennten lokalen Ordner mit der unveränderten Freigabe.json ab. Die folgende Schnittstelle ist für Prüfwerkzeuge bestimmt. Nutzer wählen die Datei im Fenster aus. Keine Bestätigung automatisch aus den vorgelegten Summen erzeugen.

The reviewer supplies the decision alongside the unmodified Freigabe.json in a separate local directory. The following interface is for review tools. End users choose the file in the window. Never infer approval from a matching checksum.

| Pruefung.json | Wert · Value |
| --- | --- |
| format | RoomEQ-Pruefung-1 |
| freigabe_sha256 | SHA-256 der Dateibytes, kleine Hexzeichen · exact file bytes, lowercase hex |
| pruefer | Name oder Prüfkennung · name or reviewer ID |
| zeit | ISO 8601, UTC mit T und +00:00 · after recording and user decisions |
| entscheidung | Nur der Wortlaut **Bestätigt** gilt · only **Bestätigt** is accepted |
| umfang | Objekt mit **originale**, **rollen**, **anwendung**, **vorgabe**, alle wahr · all four must be true |

Das Programm prüft Inhalt, Zeiten und Zuordnung. Die Person und die Herkunft der Datei müssen über den getrennten Übergabeweg bekannt sein. Eine lokale Datei allein kann die Identität nicht belegen. Das Ergebnis dokumentiert die Entscheidung zum Erstellungszeitpunkt. Bei Widerruf den alten Bericht nicht weiterverwenden. Mit der jeweils aktuellen Prüfung neu auswerten.

The program checks content, timestamps and binding. Establish the reviewer's identity and the file's origin through the separate handoff. The file alone cannot establish identity. The result records the decision at issue. Stop using a withdrawn report and run a fresh assessment with the current review.
