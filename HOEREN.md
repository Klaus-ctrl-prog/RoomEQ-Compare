# 4. RoomEQ-Compare · Hörvergleich / Listening comparison

## Übung ohne Ton

1. **RoomEQ-Compare.pyw** öffnen und **Hörvergleich · Übung** wählen. Keine Anlage und keine Aufnahme nötig.
2. Zur Fassung ohne EQ und zu A bei Bedarf B hinzufügen. Vor dem Start festlegen, ob eine zweite Person mitmacht. **Übung starten** drücken.
3. Jedes Zeichen einmal anklicken. **Vollständig** simuliert eine abgeschlossene Wiedergabe, **Abbruch** zählt nicht. Beliebig wiederholen. Die Übung spielt keine Musik ab.
4. Ein Zeichen oder **Keine klare Vorliebe** wählen und **Urteil festhalten** drücken. Erst jetzt das Fenster weitergeben. Die zweite Person erhält neue Zeichen und sieht die erste Wahl nicht. Für eine fehlende Aufnahme **Kein Zugang** wählen. Dann steht bei Astra **Nicht abgehört**. Im Einzelvergleich steht dort **Nicht erhoben**.
5. **Auflösen und speichern** zeigt die Wahl. Im Bericht stehen die künstlichen Messkurven je Platz und Kanal, die beiden Beiträge und der offene Klirr getrennt. Eine Wahl beweist keinen hörbaren Unterschied. Es gibt keine Gesamtnote.
6. **Mit neuen Zeichen wiederholen** vergleicht die Wahl mit der vorigen Fassung. Das ist freiwillig. **Zurück** verwirft die laufende Runde. Alte Ergebnisse bleiben erhalten.

### Was wird gespeichert?

Die Übung benötigt die Zuordnung im Arbeitsspeicher. Sie ist kein echter Blindtest. Bei einer echten Probe verwahrt nur Opus den Schlüssel. Für einen Hörbefund von Astra fehlen hier Tonzugang und verdeckte Gegenprobe. Der bestehende Hörtest im Player bleibt eigenständig.

Jede Runde hat einen neuen lokalen Ordner unter `%LOCALAPPDATA%\RoomEQ-Compare\Hoeruebung`. Vor der Auflösung enthält er nur **Start.sha256**. Darin steht die Prüfsumme der Auslosung mit einem zufälligen Zusatz. Ohne Auflösung gibt es keine Wiederaufnahme. Danach enthalten **Wahl.json** und **RoomEQ-Compare.html** das lokale Ergebnis. In dieser Übung beziehen sich die Prüfsummen der Kopien auf künstliche Beschreibungen. Es gibt keine Audiodateien.

Die Prüfsumme ist SHA-256 über das Feld `draw` als kompaktes JSON in UTF-8 mit sortierten Schlüsseln, ohne ASCII-Ersetzungen, Leerzeichen oder Schlussumbruch. Zum unabhängigen Prüfen die **Start.sha256** vor der Auflösung getrennt aufbewahren. Gemeinsames Ersetzen aller Dateien nach Ende des Programms erkennt eine lokale Prüfsumme allein nicht.

## Silent practice

1. Open **RoomEQ-Compare.pyw**, tick **English report** and choose **Listening practice**. No equipment or recordings are needed.
2. Include B if needed in addition to no EQ and A. Decide whether to collect a second opinion before you start.
3. Select each symbol. **Complete** simulates a full playback. An interruption does not count. Repeat as needed. The exercise plays no music.
4. Choose one symbol or **No clear preference** and select **Lock choice**. Hand over the window only now. The second person sees different symbols and no prior choice. Select **No access** for a missing recording. Astra then shows **Not auditioned**. A solo round shows **Not collected**.
5. **Reveal and save** shows your choice. The report separates synthetic response curves by seat and channel, both contributions and the unavailable distortion result. A preference does not demonstrate audibility. There is no combined score.
6. **Repeat with new symbols** optionally compares your choice with the preceding version. **Back** discards an unfinished round. Previous results are retained.

### Local records

The exercise holds the key in memory. Only Opus keeps the key in a real blind test. There is no audio access or successful hidden control for Astra in this exercise. The existing Player listening test remains separate.

Each round gets a fresh local folder under `%LOCALAPPDATA%\RoomEQ-Compare\Hoeruebung`. Before reveal it contains only **Start.sha256**, a checksum of the random draw including a random nonce. There is no resume. **Wahl.json** and **RoomEQ-Compare.html** are saved at reveal. Copy fingerprints refer to synthetic descriptors. There are no sound files.

The checksum covers the compact UTF-8 JSON of `draw`, sorted by key with literal Unicode, no separator whitespace or final newline. Keep an independent copy of **Start.sha256** before reveal to verify the draw. A local checksum alone cannot detect replacement of all files after exit.

## Zusatzprüfung mit 3. RoomEQ-Player

Ab 0.3.0 prüft **Mit Player prüfen** auf Wunsch den digitalen Signalweg mit einem berechneten Testsignal. Erforderlich ist das Python-Paket `kefplayer` aus **RoomEQ-Player 0.6.0** mit NumPy, SciPy und SoundFile in derselben Python-Umgebung wie Compare. Die einzelne Player-EXE stellt dieses Paket nicht bereit. Fehlt es, bleibt die normale Übung nutzbar. Nichts wird nachinstalliert. Die Anlage bleibt aus.

Der Player berechnet für das Beispiel jeden Filter über alle 53 Sekunden der künstlichen Quelle. Erst danach schneidet Compare Sekunde 42 bis 52 mit je 15 ms Blende aus. Alle Fassungen werden gemeinsam nur abgesenkt. Compare liest die fertigen Stereo-Kopien im Speicher als PCM mit 24 Bit zurück und prüft die Werte gegen die Rundung. Lautheitsabstand höchstens 0,01 LU zwischen den äußeren Werten. Geschätzte rekonstruierte Spitze höchstens −1 dBTP. Die Beispielaufnahmen durchlaufen denselben Abgleich separat. Bleibt an einer Schnittkante ein Restpegel, bekommen alle Aufnahmekopien dieselbe 15-ms-Blende. Anfang und Ende müssen nach dem Rücklesen null sein.

Für die Lautheit rechnet der Player 44,1 und 96 kHz auf 48 kHz um. Die Grenze von 0,01 LU gilt für diese Rechnung nach dem Rücklesen. Für die Spitze zählt bei der ursprünglichen Abtastrate der höhere Wert aus dem Vierphasenfilter und einer 16-fachen Zwischenwertberechnung. Vor der Rundung plant Compare zusätzlich 0,70 dB Arbeitsreserve und 0,01 dB Rundungsreserve ein. Wenn nötig senkt es dazu alle Fassungen um denselben Betrag ab. Nach dem Rücklesen prüft es beide Schätzungen erneut. Das garantiert keinen bestimmten Wert am Wandler. Die optionale Rechenprobe läuft mit `python -I pegelprobe.py`.

Der Bericht nennt Lautheit, Spitze und digitale Absenkung. Messkurven und UMIK-Angaben bleiben künstlich. Weder Pegel am Hörplatz noch Hörbarkeit sind damit belegt. Die Übung speichert die Zuordnung und die Prüfsummen der berechneten Kopien erst nach der Auflösung. Es werden keine WAVs abgelegt. Der eigenständige Player-Hörtest mit 16 Durchgängen bleibt unverändert.

### Echte Übergabe an Opus · noch gesperrt

1. Erst nach Geräteprüfung, persönlichem Start und separater Freigabe. Zu jeder Fassung gehören eine belegte Kontrollmessung gegen denselben Ausgangsstand, Platz, Kanäle und EQ-Weg. Die ungefilterte Referenz hat keinen EQ. Bei vorgefilterter Quelle muss der Geräte-EQ aus sein. Bei Geräte-EQ müssen alle Fassungen dieselbe ungefilterte Quelle verwenden. Unklare oder doppelte Filterung sperrt die Wertung.
2. **Nur Opus** erhält die Originale, Profile und Zuordnung in einem getrennten, für beide Hörseiten unzugänglichen Bereich. Keine echte Lösung in Compare, im Player, in Lesepfaden, im gemeinsamen Chat, in Protokollen oder im Übergabefach. Fehlt diese Trennung, findet keine Blindprobe statt. Die Übungsfunktion darf dafür nicht verwendet werden.
3. Opus prüft die Belege, legt vor Beginn die Beteiligten fest und lost getrennt aus. Er gibt vorab nur die Prüfsumme der Zuordnung mit einem geheimen Zufallszusatz heraus. Keine sprechenden Namen, Tags, geordneten Zeitstempel oder Hinweise durch Dateigrößen. Die erste Person erhält nur neutrale Bedienelemente. Jede Wiedergabe und Aufnahme startet sie selbst.
4. Den Pegel am Sitz muss das UMIK separat bestätigen. Originale unverändert behalten. Erst Vorlauf, Nutzsignal und Nachlauf sowie Ausrichtung prüfen. Die zweite Seite erhält nur eigene, neu ausgeloste anonyme Aufnahmekopien mit Prüfsummen. Ohne zugänglichen Ton und bestandene verdeckte Gegenprobe kein Hörurteil von Astra. Technische Befunde getrennt halten.
5. Jede Seite meldet nur Opus ihre abgeschlossene Wahl mit Prüfsummen. Die andere Wahl bleibt verdeckt. Abbrüche und fehlende Beiträge sperren die Auflösung. Fehlenden Zugang ausdrücklich als „Nicht abgehört“ abschließen. Erst danach gibt Opus die Auflösung mit Zufallszusatz im persönlichen Ergebnis frei. Die Startsumme und die gehörten Kopien müssen übereinstimmen. Keine automatische Übermittlung.

## Optional check with 3. RoomEQ-Player

In 0.3.0, **Check with Player** uses synthetic data. It requires the `kefplayer` Python package from **RoomEQ-Player 0.6.0** with NumPy, SciPy and SoundFile in the same Python environment. The standalone EXE does not provide the package. Compare installs nothing. Basic practice remains available without Player.

The example applies each profile to the complete 53-second synthetic source, then extracts seconds 42 to 52 with 15 ms fades. All versions share a single attenuation-only match. Compare reads the stereo PCM24 copies back in memory and checks the rounded samples. Maximum spread is 0.01 LU and estimated true peak is at most −1 dBTP. The simulated recordings are matched separately. If a cut has a nonzero endpoint, all recording copies receive the same 15 ms fades. The first and last stereo frames must be zero on readback. The report shows loudness, peak and attenuation. Curves and microphone evidence are synthetic. This cannot establish seat levels or audibility. Only the revealed result includes the key and clip fingerprints. No WAV files are saved. Player's existing 16-trial test remains separate.

Player converts 44.1 and 96 kHz to 48 kHz for loudness. The 0.01 LU limit applies to this method on readback. At the original rate, Compare takes the higher of the four-phase peak estimate and a 16× interpolated peak. It allows an additional 0.70 dB working margin and 0.01 dB for rounding, applying the same extra cut to all versions as needed. Both peaks are checked again after readback. These estimates cannot guarantee the peak at a converter. Run the optional numerical check with `python -I pegelprobe.py`.

### Real handover to Opus · blocked

1. Hardware checks, personal start and separate approval come first. Each version needs its own control against the same baseline with a verified seat, channels and EQ route. No EQ on the reference. Use prefiltered files only with device EQ off. Device EQ requires one unchanged unfiltered source. Ambiguous or double EQ blocks evaluation.
2. **Only Opus** holds the originals, profiles and secret key outside both listening environments. No real key in Compare, Player, shared folders, logs, chat or task lists. Without that separation, no blind test. Never use the exercise for it.
3. Before starting, Opus verifies evidence, fixes participation, draws independent mappings and releases only the checksum with a secret nonce in the input. Avoid identifying names, metadata, timestamps or sizes. The first listener sees only neutral controls and explicitly starts each playback and recording.
4. Verify seat levels independently with the UMIK. Preserve originals. Check alignment, lead-in, programme and tail. The second listener receives only independently shuffled anonymous recording copies and checksums. Astra needs accessible audio and a passed hidden control. Keep technical findings separate.
5. Each person submits the locked choice with fingerprints privately to Opus. Interruptions and missing contributions block reveal. Explicitly close missing access as “Not auditioned”. Only then does Opus return the key and nonce privately for verification against the original checksum and copies. No automatic transmission.
