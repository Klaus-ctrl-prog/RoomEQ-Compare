[RoomEQ-Compare 0.4.0 herunterladen · ZIP](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/releases/download/v0.4.0/RoomEQ-Compare-0.4.0.zip)

# 4. RoomEQ-Compare 0.4.0

[English](README.en.md) · [Änderungen](CHANGELOG.md) · [MIT](LICENSE) · [Sicherheit](SECURITY.md) · [Rückmeldung](https://github.com/Klaus-ctrl-prog/RoomEQ-Compare/issues/new?template=feedback-de.yml)

**Vorabversion 0.4.0** · Für den ersten Blick genügt [der Beispielbericht](Berichte/de.html) in Brave. Das Player-Projekt und der Hörvergleich nutzen künstliche Daten. Die Prüfung mit echten Messreihen am Hörplatz steht noch aus. Das Programm startet weder Aufnahme noch Wiedergabe.

## Wurde es an meinen Plätzen besser?

Öffnen Sie `RoomEQ-Compare.pyw` und wählen Sie **Mehrere Plätze · REW / Multiple seats**. **Beispiel** öffnet eine künstliche Messreihe. Links sinkt der Fehler im Nahmittel, aber P03 verliert 1,8 dB. Dieser Verlust entscheidet das linke Urteil. Rechts gewinnen alle drei Plätze. **Bericht öffnen** zeigt die Kurven. Die Übung bleibt stumm.

1. **Ordner wählen.** Je Platz und Kanal einen einzelnen REW-Text mit Hz und SPL(dB) pro Messphase verwenden. Compare liest direkt im Ordner liegende `.txt` und `.frd` ohne Verknüpfungen. Beispiele für eindeutige Namen stehen in [Seat-demo/DE](Seat-demo/DE). Aus Namen und Kopfzeilen erkennt es etwa `P01 L Vorher`, `P01 L Wiederholung` und `P01 L Nachher`. Die Wiederholung ist eine unabhängige Messung des unveränderten Ausgangszustands.
2. **Zielkurve wählen.** Ein absolutes Ziel lässt sich in REW mit **Generate measurement from target shape** als eigene Kurve erzeugen und dann als Messung exportieren. Das ist der passende Weg, wenn auch die Zielform des Lautsprechers berücksichtigt werden soll. Für reine [Hauskurven](https://www.roomeqwizard.com/help/help_en-GB/html/housecurve.html) genügen aufsteigende Paare aus Frequenz in Hz und Versatz in dB, etwa mit Leerzeichen oder Tabulator getrennt. Bei einem Zweispaltentext oder einer Kurve mit Werten bis 0 dB oder darunter verlangt Compare eine Entscheidung. **Hauskurve · Zielpegel addieren** zeigt den gemeinsamen Zielpegel aus den Messköpfen vor dem Klick an. Er wird als flache Basis nur zum Ziel addiert. Ohne gemeinsamen Wert bleibt die Option aus. **Zielwerte absolut** nur für tatsächliche Absolutwerte wählen. Es gibt keine automatische Verschiebung.
3. Eine Zeile wählen, offene Zuordnungen über die Auswahllisten klären. Widersprüche zu Platz oder Kanal im Dateikopf müssen an der Quelle geklärt werden. **Als Hauptplatz** setzt den Mittelpunkt. **Übrige nah** ordnet die noch offenen Plätze als nah ein. Entfernte Plätze einzeln als **Fern** markieren. **Datei auslassen** schließt genau diese Datei aus. Der Bericht nennt die Anzahl.
4. Nur bei gleichem Aufbau, Messweg, Pegelbezug und Fenster sowie unabhängiger Wiederholung bestätigen. **Auswerten** speichert einen neuen lokalen Bericht. **Bericht öffnen** zeigt ihn in Brave. Die Quellen bleiben unverändert. Bei Änderungen neu einlesen.

Der Bericht zeigt den Pegelunterschied von 500 bis 2000 Hz bei ausreichender Abdeckung und die Kurven ohne automatischen Ausgleich. Für das Urteil je Kanal sind ein Hauptplatz, mindestens ein naher Platz und das gemeinsame logarithmische Raster erforderlich. Der Zielfehler ist der quadratische Mittelwert der Abstände in dB mit anschließender Quadratwurzel. Die Grenze ist die größte entsprechende Differenz zwischen Vorher und Wiederholung, mindestens 0,1 dB. Ein Verlust über 1,5 dB, der mindestens die Grenze erreicht, hat Vorrang. Der größte Verlust bleibt sichtbar. Aussagen gelten nur für die ausgewählten Plätze und die Messkurve. Textdaten belegen weder die reale Messkette noch einen Höreindruck. Kein Gesamturteil.

**Was REW liefert.** Im [EQ-Fenster](https://www.roomeqwizard.com/betahelp/help/html/eqwindow.html) sind Hauskurven Zusätze zur Zielform. Beim [Textexport](https://www.roomeqwizard.com/betahelp/help/html/file.html) kann eine aktive SPL-Referenz den ausgegebenen Pegel verändern. Ohne gesonderte Referenzzeile verwendet Compare die Spalte SPL(dB) wie exportiert. Bestätigen Sie nur, wenn alle Messungen denselben Bezug haben und in REW keine relative Anzeige aktiv war. Widersprüche, ungleiche Glättung und falsche Einheiten verhindern das Urteil. Ohne passendes Ziel oder Wiederholung bleiben nur die verwertbaren Unterschiede.

**Raster.** Die künstlichen Beispiele zeigen links 96 Punkte pro Oktave mit gerundeten Frequenzen und rechts ein lineares Raster. Pro Kanal zählt das gemeinsame Band von Messungen und Ziel innerhalb von 20 Hz bis 20 kHz. Compare interpoliert dB linear über log₁₀(f), auch für Hauskurven, und verlängert keine Kurve. Es nutzt 7.680 Schritte je Dekade, also 48 Unterteilungen je R160-Schritt. Die höhere Rechendichte erzeugt keine neuen Messdetails. Anfang, Ende und Punktzahl stehen im Bericht. Bei nur einem gemeinsamen Rasterpunkt bleibt der Vergleich offen.

## Bassübung · Was bleibt nach 100 Millisekunden?

**Vorabversion · 01.01.2027.** Öffnen Sie `RoomEQ-Compare.pyw` und wählen Sie **Bass · Übung / Practice** und **DE**. Das Beispiel läuft ohne Ton, Internet, REW oder eigene Dateien. Beide Plätze, beide Kanäle und alle Pegel sind künstlich.

1. Wählen Sie **Vorn · L**. Der frühe Pegel fällt von +5 auf +2 dB, der späte von −7 auf −10 dB. Beide sinken um 3 dB. Bezogen auf den frühen Pegel bleibt der Nachlauf bei −12 dB.
2. Wechseln Sie zu **Vorn · R**. Der frühe Pegel sinkt genauso stark, der späte auf −14 dB. Der relative Nachlauf sinkt damit von −12 auf −16 dB. **Hinten · L** zeigt, warum leiser einen größeren Abstand zum Ziel bedeuten kann.
3. Lassen Sie den Zeitbezug oder den späten Bandwert weg. Der Nachlauf bleibt offen. Schalten Sie die Angabe wieder zu, um den Vergleich fortzusetzen. **Schließen** beendet die Übung. Beim erneuten Öffnen beginnt sie mit den vollständigen Beispieldaten.

Das Beispiel vergleicht bei 63 Hz die Bandpegel von 0–100 und 100–200 ms. Das Ziel für das erste Fenster liegt bei 0 dB. Der Fehler ist der Betrag des Abstands davon. Der relative Nachlauf ist der späte minus der frühe Pegel. Die Änderung ist der Wert nachher minus vorher. Die Balken zeigen −24 bis 0 dB. Aus zwei Fenstern folgt keine Nachhallzeit.

Der Vorpegel ist ein getrenntes Rechenbeispiel. Zwei überlappende, parametrische Filter werden gemeinsam bei 48 kHz berechnet. Die gemeinsame Absenkung richtet sich nach der oberen Grenze des Summenfrequenzgangs. Das Beispiel stellt kein Gerät ein und trifft keine Aussage über einzelne Signalspitzen.

[Klirr aus Dateien](KLIRR.md) · 0.3.0 zeigt getrennte Rohwerte. Die Wertung bleibt offen.

Wie nah liegen der linke und der rechte Kanal am gewählten Ziel? RoomEQ-Compare zeigt den Fehler vor und nach einer Änderung am Hauptplatz und an den anderen Plätzen. Ob der Unterschied hörbar ist, bleibt offen.

## Zeitverlauf ansehen

**6. Zeitverlauf** öffnet die [lokale Ansicht](ZEITVERLAUF.md). Die Beispiele **Einmal**, **In beiden** und **Ohne** zeigen, wie sich ein Fremdton auf die Differenz auswirkt. Eine gemeinsame Störung kann in der Differenz verschwinden. **IR 5 ms** und **IR 50 ms** markieren zwei Fenster derselben Impulsantwort. **Zwei WAVs** zeigt zwei verschiedene lokale PCM-Aufnahmen ab Dateianfang. Wähle Dateien mit gleicher Dauer, Abtastrate und Kanalzahl, jeweils höchstens 24 MiB. Bei Abbruch bleibt die Ansicht erhalten. Bei ungültiger Auswahl verschwinden die Kurven. Ohne Beleg für Zeit und Messaufbau bleibt die Wertung offen. Es wird kein Ton ausgegeben. **5. Abklingen** bleibt für die Bewertung gesperrt.

## Projekt aus dem Player auswerten

Öffne **RoomEQ-Compare.pyw** und wähle **Player-Projekt auswerten**. Bei genau einem passenden Projekt ist es schon ausgewählt. Gibt es mehrere, wähle nach Name und Datum. Klicke auf **Auswerten**, danach auf **Bericht öffnen**.

Der Bericht zeigt A und gegebenenfalls B jeweils gegenüber dem unveränderten Stand. Oben stehen je Kanal der Grund, der Hauptplatz und der Platz mit der ungünstigsten Änderung. Darunter stehen alle Einzelwerte. Kleinere Zielfehler sind günstiger. Die frühere FilterCheck-Warnung und die Compare-Rechengrenze beruhen auf verschiedenen Verfahren. Die angezeigten Werte sind keine Hörschwellen.

Die Rechenprobe ordnet die übrigen Plätze der Gruppe nah zu. Links und rechts, Fenster und Flur sowie die Wiederholung mit 0,03 dB Versatz sind simuliert. Es liegen keine Messaufnahmen oder Hörurteile vor. Ein veralteter Schritt muss im zugehörigen Modul neu gerechnet werden. Prüfsummen erkennen versehentliche Änderungen, können aber keine Fälschung ausschließen. Alle anderen Vergleiche funktionieren unabhängig von den übrigen Modulen.

## Beispiel ohne Installation ansehen

1. Die ZIP vollständig in einen lokalen Ordner entpacken. Darin **RoomEQ-Compare** öffnen.
2. In Brave **Strg+O** drücken und im Ordner **Berichte** die Datei **[de.html](Berichte/de.html)** wählen. Für Englisch gibt es [en.html](Berichte/en.html). Die Seiten funktionieren offline ohne Python, REW, Spatial oder Audiogeräte.
3. Oben muss **SYNTHETISCH** stehen. In der Zeile **Hauptplatz** sinkt der Zielfehler links von 3 auf 1 dB und rechts von 2,4 auf 0,8 dB. Ein negatives Δ bedeutet weniger Fehler. Die Zahlen sagen nichts darüber aus, wie laut du hören solltest.

![Am Hauptplatz sinkt der Zielfehler links um 2 dB und rechts um 1,6 dB.](images/de.svg)

Das Beispiel nutzt drei künstliche Plätze und vier Frequenzen von 20 bis 160 Hz. Die Rechengrenze beträgt hier 0,1 dB. Unter den Kanälen stehen die Unterschiede zwischen links und rechts je Frequenzband. Sie gehen nicht ins Urteil ein. Ein Strich oder ein fehlendes Band bedeutet, dass Daten fehlen. Zum Drucken wechselt die Seite auf hellen Grund.

**Neu in 0.3.0** · [Hörvergleich ohne Ton üben](HOEREN.md). Zwei oder drei Fassungen verdeckt wählen und getrennt auflösen. Optional prüft der Player künstliche Kopien auf gleiche Lautheit.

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

## Drei Reihen aus einer Planübergabe

Der neue Weg ist mit künstlichen Daten geprüft. Die automatische Übergabe aus Plan steht noch aus. Ältere Vorgaben und Textpaare bleiben auf den bisherigen Wegen.

1. **Drei Reihen** öffnen. Nur bei künstlichen Daten **Übung** wählen.
2. Für die Selbstprüfung **Reihen prüfen** wählen und den Ordner mit [Vergleichsplan, Aufnahme und den drei Archivordnern](UEBERGABE.md) öffnen. Compare prüft die Dateien und erstellt automatisch einen neuen Bericht. Fehlen ursprüngliche Plan- oder Archivprüfsummen, stehen die betroffenen Reihen oben im Bericht.
3. Bei technisch nicht auslesbarer Anwendung zeigt Compare den Signalweg und die Filter je Kanal. Nur bei bekanntem Aufbau bestätigen. **Nein**, **Ungeklärt** oder Abbrechen lassen die Auswertung offen. Ein Widerspruch sperrt sie in jedem Fall.
4. Optional prüft eine zweite Person die Originale, die Rollen, die tatsächliche Anwendung und die erzeugte Freigabe. Sie übergibt ihre [Bestätigung](PRUEFUNG.md) getrennt. **Prüfstelle** wählen, die externe Pruefung.json öffnen und anschließend **Reihen prüfen**. Eine positive Entscheidung gilt nur für genau diesen Stand.
5. **Gespeichert** öffnet nach erneuter Prüfung den vollständigen Berichtordner mit Stand.json. Er liegt unter dem lokalen Anwendungsordner **RoomEQ-Compare/Reihen**. Der Bericht dokumentiert den Stand bei Ausstellung. Spätere Änderungen und Widerrufe außerhalb der Kopie erkennt die Offline-Anzeige nicht. Vor erneuter Verwendung die aktuelle Prüfung heranziehen. Eine Weitergabe kann Prüfnamen und Messangaben offenlegen.

## Geprüfter Vergleich und Grenzen

**Für diesen Weg reichen zwei REW-Texte nicht.** Es gibt keinen direkten MDAT-Import. Der kalibrierte Durchlauf mit echten Geräten steht aus. Compare prüft Dateien, startet kein REW, spielt keinen Ton und überträgt keine Filter.

- **Abgeschlossener Vergleich**. Der Eingangsordner enthält Abschluss.json, L, R und Seiten. Eine unabhängig bestätigte Textdatei außerhalb des Eingangs enthält nur die SHA-256 von Abschluss.json. Dieser Weg benötigt kein Spatial. Bei unklarem Stand die Quelle und den Beleg prüfen. Den Beleg niemals aus den fraglichen Dateien selbst ableiten.
- **[Zwei fertige Auswertungen](LAEUFE.md)**. Mit NumPy die Frequenzgänge vor und nach einer Änderung vergleichen. Links und rechts bleiben getrennt.
- **[Zwei Kampagnen](KAMPAGNEN.md)**. Compare vergleicht zwei gespeicherte Kampagnenberichte ohne NumPy und zeigt Änderungen je Frequenzbereich. Ohne Nullvergleich bleibt offen, wie stark der erneute Aufbau das Ergebnis beeinflusst hat.
- **[Ein Archiv einlesen](IMPORT.md)**. Der optionale Befehl `import-rew` erzeugt eine lokale JSON-Datei für die weitere Prüfung. Dafür wird NumPy benötigt. Es gibt keinen automatischen Download.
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
