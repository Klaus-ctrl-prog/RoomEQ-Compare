# 4. RoomEQ-Compare 0.2.0
[Herunterladen · RoomEQ-Compare-0.2.0.zip](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/releases/download/v0.2.0/RoomEQ-Compare-0.2.0.zip)

[English](README.en.md) · [Änderungen](CHANGELOG.md) · [MIT](LICENSE) · [Sicherheit](SECURITY.md) · [Rückmeldung](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/issues/new?template=feedback-de.yml)

Wie nah liegen der linke und der rechte Kanal am gewählten Ziel? RoomEQ-Compare zeigt den Fehler vor und nach einer Änderung am Hauptplatz und an den anderen Plätzen. Ob der Unterschied hörbar ist, bleibt offen.

## Beispiel ohne Installation ansehen

1. Die ZIP vollständig in einen lokalen Ordner entpacken. Darin **RoomEQ-Compare** öffnen.
2. In Brave **Strg+O** drücken und im Ordner **Berichte** die Datei **[de.html](Berichte/de.html)** wählen. Für Englisch gibt es [en.html](Berichte/en.html). Die Seiten funktionieren offline ohne Python, REW, Spatial oder Audiogeräte.
3. Oben muss **SYNTHETISCH** stehen. In der Zeile **Hauptplatz** sinkt der Zielfehler links von 3 auf 1 dB und rechts von 2,4 auf 0,8 dB. Ein negatives Δ bedeutet weniger Fehler. Die Zahlen sagen nichts darüber aus, wie laut du hören solltest.

![Am Hauptplatz sinkt der Zielfehler links um 2 dB und rechts um 1,6 dB.](images/de.svg)

Das Beispiel nutzt drei künstliche Plätze und vier Frequenzen von 20 bis 160 Hz. Die Rechengrenze beträgt hier 0,1 dB. Unter den Kanälen stehen die Unterschiede zwischen links und rechts je Frequenzband. Sie gehen nicht ins Urteil ein. Ein Strich oder ein fehlendes Band bedeutet, dass Daten fehlen. Zum Drucken wechselt die Seite auf hellen Grund.

## Beispiel selbst berechnen

Unter Windows mit Python 3.12 und Tk **RoomEQ-Compare.pyw** öffnen. Falls die Dateizuordnung fehlt, in PowerShell im Ordner **über** RoomEQ-Compare den folgenden Befehl ausführen.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/RoomEQ-Compare.pyw
~~~

**Beispiel** anklicken. Nach zwei gleichen Prüfständen im Abstand von zehn Sekunden erstellt oder prüft Compare das Blatt. Die Beispielprüfung endet, sobald der Bericht bereit ist. **Bericht öffnen** prüft die gespeicherte Datei erneut und übergibt sie an Brave. Für das zweite Blatt **English report** auswählen und noch einmal **Beispiel** anklicken.

Fehlt Brave, bleibt das Blatt gespeichert. Nur dann erscheint die getrennte Wahl **Im Standardbrowser öffnen**. Bei verändertem Bericht oder Startfehler gibt es keinen automatischen Wechsel.

Für die Kommandozeile im selben übergeordneten Ordner einen **neuen** Zielordner verwenden. Das Ergebnis heißt **MeinVergleich/RoomEQ-Compare.html**. Die Quelldateien bleiben unverändert.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py -o MeinVergleich
~~~

## Zwei eigene REW-Texte ansehen

**UNGEPRÜFT · nur Kurvenvergleich.** Textleser geprüft an einem Exportpaar aus REW 5.40 Beta 156. Die Prüfung bezieht sich auf das Einlesen der Textwerte. Beim geprüften Paar wichen einzelne Textwerte ab 16,6 kHz um höchstens 0,017 dB von den Pegeln der REW-API ab. Für eine Vorschau genügen zwei bereits vorhandene Frequenzgänge desselben Kanals am selben Platz.

1. In REW unter **File → Export measurement as text** je Messung eine eigene Textdatei speichern. Dieselbe Messauflösung und denselben Frequenzbereich wählen. Ohne Glättung und ohne gesetzte SPL-Referenz exportieren. Den Kopf mit den Messangaben erhalten.
2. **RoomEQ-Compare.pyw → REW-Texte** öffnen. Über **Vorher** und **Nachher** je eine lokale Datei wählen. Compare liest die beiden Dateien, prüft sie und speichert die Vorschau automatisch. **Tauschen** kehrt die Zuordnung um. **Bericht öffnen** zeigt die gespeicherte Seite in Brave. Beim Sprachwechsel entsteht ein neuer Bericht.
3. **Zurück** führt zum Hauptfenster. Die Vorschauen liegen getrennt unter **RoomEQ-Compare/Vorschau** im unten genannten Ausgabeordner. Keine Freigabe oder Abschlussdatei entsteht.

Der Leser erwartet eine einzelne REW-Messung mit Hz und SPL(dB), optional einer Phasenspalte. Die Phase wird nicht ausgewertet. Pro Datei gelten 16 MiB und 300.000 Datenzeilen als Obergrenzen. Sammeldateien, Dubletten, ungültige Reihen und erkannte Widersprüche bei Platz oder Kanal werden abgewiesen. Unbekannte Angaben bleiben offen. Prüfe die Zuordnung auch selbst.

Bei gleichem Raster, gleicher bekannter Glättung und passenden Pegelangaben zeigt Δ den Pegel nachher minus vorher. Fehlt der Pegelbezug in **beiden** Dateien, zeigt die ungeprüfte Vorschau zusätzlich **Pegelbezug nicht angegeben**. Die Differenz und ihr Mittel beschreiben dann nur die exportierten Zahlen. Ob der Bezug gleich war, bleibt offen. Nennt ihn nur eine Datei, widersprechen sich die Angaben oder ist eine Angabe unklar, erscheinen nur die Kurven. Titel, Zielpegel und Dateiname belegen den Bezug nicht.

**Nur für Bild und Tabelle** mittelt Compare zwei ausdrücklich ungeglättete Exporte über 1/12 Oktave. Jeder gleich große Oktavanteil zählt gleich. Zwischen den Messpunkten verläuft der Pegel in dB über der logarithmischen Frequenz geradlinig. Am Rand zählt nur der verfügbare Bereich. Die Glättung kann schmale Einbrüche verdecken und von REW abweichen. Ist die Glättung eines Exports aktiv oder unbekannt, bleiben beide Kurven wie exportiert. Die Tabelle nennt die tatsächlich gewählten Frequenzen. Die Pegelwarnung und der Mittelwert beruhen auf den ursprünglichen Exportwerten.

Auf jeder Druckseite steht **UNGEPRÜFT**. Das Mittel von 500 bis 2000 Hz gewichtet beide Oktaven gleich. Bei Lücken über 1/6 Oktave oder unvollständiger Abdeckung bleibt es offen. Ab 1 dB Betrag weist die Seite auf eine mögliche Lautstärkeänderung hin. Es gibt keine automatische Angleichung oder Aussage zur Hörbarkeit.

## Geprüfter Vergleich und Grenzen

**Für diesen Weg reichen zwei REW-Texte nicht.** Es gibt keinen direkten MDAT-Import. Der kalibrierte Durchlauf mit echten Geräten steht aus. Compare prüft Dateien, startet kein REW, spielt keinen Ton und überträgt keine Filter.

- **Abgeschlossener Vergleich**. Der Eingangsordner enthält Abschluss.json, L, R und Seiten. Eine unabhängig bestätigte Textdatei außerhalb des Eingangs enthält nur die SHA-256 von Abschluss.json. Dieser Weg benötigt kein Spatial. Bei unklarem Stand die Quelle und den Beleg prüfen. Den Beleg niemals aus den fraglichen Dateien selbst ableiten.
- **[Drei Archive](ARCHIVE.md)**. Compare liest REW-Archiv-1 ohne Spatial-Installation. Unterstützt wird nur das Profil **wohnzimmer** mit P01 bis P07, L am Fenster und R zum Flur. Andere Profile oder unbelegte Rollen stoppen die Auswertung. Eine unabhängig geprüfte Vorgabe zu Reihenfolge, Aufbau, Ziel und Filtern bleibt erforderlich. Das Werkzeug zum Erstellen dieser Freigabe fehlt noch.

Für den abgeschlossenen Vergleich lässt sich alternativ dieser Befehl im übergeordneten Ordner verwenden. **Ergebnis** und **Beleg.txt** müssen dort vorliegen.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/compare.py Ergebnis -o Bericht --quittung Beleg.txt
~~~

Im Fenster **Ordner** und **Beleg** wählen, dann **Start**. **Übung** gilt nur für künstliche Daten. Die Überwachung prüft alle zehn Sekunden und benötigt zwei gleiche Stände. Fehlende Dateien bleiben offen. Ein bestätigter Widerspruch, zwei gleiche Fehler in Folge, 360 Prüfungen oder eine Stunde beenden die Überwachung. **Stopp** oder **Esc** bricht sie ab. Eine laufende Berechnung kann noch auslaufen.

Protokolle und Berichte des Fensters liegen unter **%LOCALAPPDATA%/RoomEQ-Compare**, ersatzweise im persönlichen Ordner unter **RoomEQ-Compare**. Ordner mit **offen-** sind unvollständig. Berichte können Ortskennungen und Angaben zum Aufbau enthalten. Vor einer Weitergabe auch die Protokolle auf persönliche Angaben prüfen.

## Paket prüfen

In einer frisch entpackten Kopie im Ordner **über** RoomEQ-Compare starten. **ComparePruefung** darf noch nicht existieren. Das Skript prüft die Dateiliste, sucht nach typischen privaten Angaben, führt die Tests aus und gleicht Grafiken und Beispielberichte mit der Neuberechnung ab. Es erstellt eine ZIP und eine Prüfsumme.

~~~powershell
python -I -B -X utf8 RoomEQ-Compare/pruefen.py ComparePruefung
~~~
