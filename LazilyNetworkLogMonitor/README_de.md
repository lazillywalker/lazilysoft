# Lazily Network Log Monitor 0.1.4 • Testversion

Unter Linux Mint oder Ubuntu (amd64) mit sudo apt install ./lazily-network-log-monitor_0.1.4-1_amd64.deb installieren. Als normaler Benutzer starten, Einstellungen prüfen, Starten und dann Suchen wählen. Das Schließen des Fensters beendet die Aufzeichnung nicht. Standard sind 7 Tage und 500 MB. Bei deaktivierter Löschung pausiert die Aufzeichnung am Limit.

Nur eigene beobachtete Verbindungen in ~/.local/share/lazily-network-log-monitor. Kurze Verbindungen und unverbundenes UDP können fehlen. Keine automatische Übertragung. Pseudonymisierte Berichte vor Weitergabe prüfen. Exporte bleiben erhalten. Entfernung mit lazily-network-log-remove, KEEP behält die Daten.

Fehler werden ab 0.1.2 getrennt erfasst. Standardmäßig aus. Start aktiviert die Erfassung neuer eigener Journaleinträge auch ab der nächsten Anmeldung, Stopp deaktiviert sie. Aufbewahrung 30 Tage, Prozesskontext ±30 Sekunden. Suchen aktualisiert die Gruppen. JSON enthält standardmäßig keinen Meldungstext. Vor Weitergabe auf vertrauliche Inhalte prüfen.

Vor dem Upgrade alte Dienste stoppen, Fenster schließen und Daten auf verschlüsseltem Speicher sichern. Schlüsselbund und key.id aufbewahren. Zeitstempel und Anzahl bleiben sichtbar. Das Protokoll umfasst nur App-Aktionen. Geschützte Exporte mit lazily-network-log-decrypt datei.json.lnl datei.json öffnen. Die Ausgabe ist Klartext.

Im Tray können beide Dienste einzeln gestartet oder gestoppt werden. Der Start aktiviert die geplante Bereinigung. „Alle Überwachungen stoppen und beenden“ wartet auf beide Dienste. „Symbol schließen“ lässt die Überwachung weiterlaufen. Die Autostart-Einstellungen der Dienste bleiben unverändert.
