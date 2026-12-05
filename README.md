# OpenPartitionMaster

Eigenständiges Werkzeug zur Datenträgerverwaltung für Windows und Linux. Die Oberfläche läuft im Standardbrowser. Der lokale Python-Prozess verwendet die Speicherwerkzeuge des Betriebssystems und bindet sich nur an die Loopback-Adresse.

## Start

Erforderlich ist Python 3.10 oder neuer. Im Projektordner starten:

```text
python3 app.py
```

Unter Windows kann alternativ `py -3 app.py` verwendet werden. Windows verwendet das integrierte PowerShell-Storage-Modul. Unter Linux liefern `lsblk` und weitere util-linux-Werkzeuge die Datenträgerdaten. Je nach Aktion werden außerdem GNU Parted, e2fsprogs, dosfstools, exfatprogs, ntfs-3g oder smartmontools benötigt. Aktionen mit fehlenden Rechten oder Programmen zeigen die Fehlermeldung im Fenster. Schreibende Verwaltungsaktionen benötigen üblicherweise Administratorrechte. Zum Beenden im Terminal Strg+C drücken.

## Funktionsstand

| Funktion | Windows | Linux |
| --- | --- | --- |
| Übersicht, Partitionskarte, Details | Ja | Ja |
| Initialisieren, erstellen, löschen, formatieren | PowerShell Storage | Parted, sfdisk und mkfs |
| Größe ändern | Mit PowerShell für unterstützte Volumes | ext2/3/4 offline |
| Verschieben | Offen | GPT offline in einen freien, nicht überlappenden Zielbereich |
| Freien Platz umverteilen, zusammenführen und teilen | Offen | Angrenzenden freien Bereich manuell nutzen. GPT-Partition mit ext2/3/4 offline aufteilen. Zusammenführen offen. |
| Volume-Eigenschaften | Label, Laufwerksbuchstabe, aktiv, verborgen, Clustergröße bei Neuformatierung | Label und MBR-Flags |
| Inhalte öffnen | Eingehängte Partition im System-Dateimanager | Eingehängte Partition im System-Dateimanager |
| Vorschau | Einzelne Aktion vormerken, verwerfen und bestätigen | Einzelne Aktion vormerken, verwerfen und bestätigen |
| Klonen | Offen | Sektorkopie für gleich große, inaktive Datenträger oder auf eine passende Zielpartition eines anderen Datenträgers |
| Windows migrieren | Offen | Systemdatenträger offline sektorweise kopierbar. Bootfähige Migration mit Anpassung der Startkonfiguration ist offen. |
| Konvertieren | Leere MBR/GPT-Tabelle und FAT nach NTFS | Leere MBR/GPT-Tabelle |
| Dynamische Volumes, Storage Spaces und RAID | Storage Spaces anzeigen | Linux-Blockgeräte und Speicherverbünde anzeigen |
| Diagnose | Dateisystemprüfung/-reparatur und verfügbare Zuverlässigkeitszähler | Dateisystemprüfung/-reparatur, SMART, Oberfläche und Lesetest |
| Ausrichten, optimieren | Ausrichtung prüfen und Defragmentierung anstoßen | Ausrichtung und ext4-Fragmentierung prüfen. Für GPT kann eine Partition manuell auf einen ausgerichteten Start verschoben werden. |
| Überschreiben und Schreibschutz | Schreibschutz | Schreibschutz und Nullüberschreiben einer Partition oder eines Datenträgers |

Der Schreibzugriff auf aktive Systemdatenträger ist gesperrt. Unter Linux werden zusätzlich eingehängte Datenträger und aktive Speicherverbünde gesperrt. Die Vorschau zeigt die beabsichtigte Änderung an. Sie bietet keinen Rollback nach dem Ausführen. Clustergröße, Dateisystemprüfung und Formatierung hängen vom Dateisystem, der Plattform und den verfügbaren Systemwerkzeugen ab.
