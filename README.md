# Familienplaner 0.3 · Bring!-Anbindung vorbereitet

Ein Tages- und Wochenplan für den Haushalt. Offene Aufgaben bleiben auch am nächsten Tag sichtbar. Unter **Heute** stehen fällige, überfällige und Aufgaben ohne Termin. Heute abgehakte Aufgaben können unter **Erledigt** wieder geöffnet werden. Im Wochenplan bleiben erledigte Wochentermine auch später sichtbar. Der Tag richtet sich im Heimnetz nach der Uhr des Servers.

## Wochenplan und Routinen

Unter **Wochenplan** zwischen Wochen wechseln oder über **Diese Woche** zurückspringen. Jeder Tag hat eine Schaltfläche zum Anlegen einer Aufgabe mit vorausgewählter Fälligkeit. Überfällige und offene Aufgaben ohne Fälligkeit stehen unter den Wochentagen.

Beim Anlegen einer Aufgabe ist **Fällig am** für einmalige Aufgaben optional. Für **Jede Woche** bestimmt das Datum den ersten Termin und den Wochentag. Mit **Zuständigkeit wöchentlich wechseln** wechseln sich die vorhandenen Haushaltsmitglieder ab, beginnend mit der ausgewählten Person. Die Reihenfolge steht im Formular; sie wird beim Anlegen festgehalten. Später hinzugefügte Personen verändern bestehende Rotationen nicht. Ohne Wechsel bleibt die ausgewählte Person zuständig; ohne Person bleibt die Routine unverteilt.

Jede Woche hat einen eigenen Eintrag. Das Abhaken oder Wiederöffnen eines Termins verändert keinen anderen Termin. Fehlende Wochentermine werden beim Öffnen nachgeholt. Beim Abhaken ist mindestens der nächste Termin bereits vorhanden. Die Zuordnung richtet sich nach den Wochen seit dem ersten Termin, unabhängig davon, wann abgehakt wurde.

Vorhandene Browserdaten und SQLite-Datenbanken aus 0.1 werden beim nächsten Laden bzw. Serverstart übernommen. Die Datenbankdatei bleibt am bisherigen Ort. Die Tests für den Browser laufen mit `node --test tests/storage.test.cjs`, die SQLite-Tests mit `python -m unittest discover -s tests -p test_server.py`.

## GitHub Pages

Die [Website auf GitHub Pages](https://killerlkw.github.io/Familienplaner/) verwendet dieselbe Oberfläche wie die Heimnetz-Version und speichert Personen und Aufgaben ausschließlich im Browser des jeweiligen Geräts. Zwischen Geräten findet keine Synchronisierung statt. Das Datum richtet sich dort nach der Geräteuhr. Beim Löschen der Websitedaten oder im privaten Browsermodus können diese Daten verloren gehen. Haushaltsdaten werden nicht ins Repository hochgeladen.

Die Darstellung übernimmt Farben, Schrift, Navigation, Karten und Dialoge von TaskTracker und Investment Tracker. Unter **Darstellung** stehen Blau, Grün, Violett, Sand, Dunkel und die Systemeinstellung zur Wahl.

Der Bereich **Einkauf** kennzeichnet auf GitHub die gerätelokale Version und bietet **Familienplaner im Heimnetz öffnen** als direkten Wechsel zur Pi-Version an. Die statische GitHub-Seite meldet sich nicht bei Bring! an. Die Live-Einkaufsliste wird im Familienplaner auf dem Pi genutzt. Eine von GitHub installierte Homebildschirm-App öffnet weiterhin GitHub; für den gemeinsamen Familienbetrieb die Pi-Adresse verwenden.

Das Haus-mit-Haken-Logo wird auch als Website- und Homebildschirm-Icon verwendet. Dafür sind ein Apple-Touch-Icon, Android-Icons und ein Web-App-Manifest hinterlegt. Bereits vorhandene Verknüpfungen können zunächst ein zwischengespeichertes Icon behalten. Die Icon-Dateien lassen sich bei einer Logoänderung mit `python tools/build_icons.py` neu erzeugen (Pillow nur für diesen Entwicklungsschritt erforderlich).

Nach Änderungen an `web/` mit `python tools/build_pages.py` die statische Ausgabe in `docs/` aktualisieren und mit veröffentlichen. GitHub Pages verwendet den Branch `main` und den Ordner `/docs`. Zum lokalen Prüfen: `python -m http.server 8797 --directory docs`, dann `http://127.0.0.1:8797/` öffnen. Speichertests: `node --test tests/storage.test.cjs`.

## Bring! auf dem Pi verbinden

Die Integration verwendet die [inoffizielle Python-Bibliothek bring-api](https://miaucl.github.io/bring-api/reference/) in der festgelegten Version 1.1.2. Dafür wird Python 3.11 oder neuer benötigt; Tages- und Wochenplan funktionieren weiterhin ohne dieses optionale Paket. Die bestehende Liste wird verbunden. Es wird keine neue Bring!-Liste angelegt.

Auf Windows **Bring-einrichten.cmd** ausführen. Der Updater verwendet wie die vorhandenen Tracker `ludwig@homeserver.fritz.box`. Die normale SSH-Anmeldung und gegebenenfalls das sudo-Passwort werden im Terminal eingegeben. Danach fragt die Einrichtung direkt auf dem Pi die Bring!-Anmeldung und die Nummer der vorhandenen Liste ab. Das Passwort wird verdeckt eingegeben. Es gehört nicht in den Chat oder in Shell-Argumente.

Eine andere Adresse lässt sich mit `./Pi-einrichten.ps1 -Bring -Server homeserver.local -PiUser ludwig` angeben. Ohne Bring!-Einrichtung genügt **Pi-einrichten.cmd**. `./Pi-einrichten.ps1 -Check` prüft nur die SSH-Verbindung und Python-Version.

Vor einem Update sichert das Skript eine vorhandene SQLite-Datenbank konsistent nach `/var/lib/familienplaner/plan.before-update-*.sqlite3`. Programmdateien stehen unter `/opt/familienplaner/`. Die Bring!-Bibliothek erhält eine eigene Umgebung unter `/opt/familienplaner/.venv-bring/`. Auf Raspberry Pi OS muss bei Bedarf vorher `sudo apt install python3-venv` ausgeführt werden.

Zugangsdaten stehen ausschließlich in `/etc/familienplaner/bring.json` mit Dateirechten 600. systemd übergibt die Datei über `LoadCredential` an den Dienst. Die Datei enthält `email`, `password`, `list_uuid` und `list_name`; weder Browser noch GitHub bekommen diese Werte. Bestehende Konfigurationen werden vom Einrichtungshelfer nicht überschrieben. Nach einer Änderung der Konfiguration den Dienst neu starten.

Die von systemd bereitgestellte Kopie kann durch eine Zugriffs-ACL in `stat` als 440 erscheinen. Der Dienst akzeptiert diese schreibgeschützte Kopie ausschließlich im vom Dienstmanager übergebenen Verzeichnis unter `/run/credentials/`. Normale Konfigurationsdateien bleiben auf private Rechte beschränkt. Wenn eine ältere Version trotz erfolgreicher Einrichtung „Konfiguration ist nicht geschützt“ meldet, **Pi-einrichten.cmd** erneut ausführen. Die vorhandene Bring!-Konfiguration bleibt dabei erhalten.

Danach [den Familienplaner im Heimnetz](https://homeserver.fritz.box/familienplaner/#einkauf) öffnen. Neue Artikel und das Abhaken werden einzeln an Bring! gesendet. Beim Öffnen und während der sichtbaren Nutzung wird die Liste etwa alle 30 Sekunden neu gelesen. **Neu abrufen** fragt sofort ab. Ein Abruf umfasst die offenen und zuletzt gekauften Artikel. Der letzte erfolgreiche Stand bleibt auch nach einem Serverneustart verfügbar. Bei Ausfall wird dieser Stand als nicht aktuell gekennzeichnet; Änderungen bleiben gesperrt, bis wieder erfolgreich abgerufen wurde. Fehlgeschlagene Eingaben bleiben im Formular erhalten. Es gibt keine automatische Warteschlange, die später unerwartet Änderungen sendet.

Wenn eine Änderung gesendet, der anschließende Abruf aber fehlgeschlagen ist, zeigt die App diesen Unterschied an. Bestätigte Anfragen werden auf dem Server vermerkt, damit ein erneuter Sendeversuch keine bereits gekaufte Position wieder öffnet. Artikel werden über ihre UUID unterschieden, auch bei gleichem Namen.

Liefert Bring! nach dem Abhaken weiterhin einen offenen Artikel zurück, meldet der Planer das Abhaken als noch nicht bestätigt. Auch ein erneuter Versuch mit derselben Anfrage meldet erst dann Erfolg, wenn der Artikel tatsächlich nicht mehr offen ist. Die bereits angenommene Änderung wird dabei nicht erneut gesendet.

Bring! kann einen erneut hinzugefügten Artikel mit derselben UUID gleichzeitig als offen und als zuletzt gekauft melden. In diesem Fall gilt er im Planer als offen; das Abhaken wird weiterhin an Bring! gesendet. Gleiche UUIDs werden innerhalb einer Liste nur einmal angezeigt.

**Live-Abnahme noch offen:** Mit dem eigenen Bring!-Konto einen eindeutig benannten Testartikel im Planer hinzufügen, in Bring! prüfen und dort abhaken; nach **Neu abrufen** muss er im Planer unter **Zuletzt gekauft** erscheinen. Anschließend den Gegenweg (in Bring! hinzufügen, im Planer abhaken) prüfen. Erst danach gilt die Bring!-Anbindung für den Familienbetrieb als abgenommen. Automatisierte Tests verwenden ausschließlich simulierte Antworten und keine echten Zugangsdaten.

Tests mit installiertem optionalem Paket: `python -m unittest discover -s tests -p 'test_*.py'`. Für lokale Browserprüfungen gibt es `python tests/serve_bring_preview.py`; die dortigen QA-Schaltflächen und Testdaten sind nicht Bestandteil des installierten Dienstes.

**Gezielte Bring!-Diagnose:** `Bring-pruefen.cmd` lädt nur den Diagnosehelfer auf den Pi und führt ihn mit dessen vorhandener Bring!-Konfiguration aus. Er prüft die installierten Programm-Prüfsummen und die SDK-Version, hakt ausschließlich den eindeutig vorhandenen offenen Artikel **Familienplaner Test B** ab und liest die Liste mit einer neuen Anmeldung erneut. Fehlt der Testartikel oder gibt es mehrere gleichnamige offene Artikel, wird nichts gesendet. Die Ausgabe enthält nur technische Prüfergebnisse und wird lokal unter `data/bring-diagnostic.json` abgelegt; Zugangsdaten und andere Einkaufsartikel werden nicht ausgegeben. Die temporäre Prüfdatei auf dem Pi wird anschließend entfernt. Dieser Diagnoseaufruf installiert keine neue Serverversion.

SSH- und sudo-Abfragen werden unmittelbar angezeigt, auch ohne Zeilenumbruch. Die Konsoleneingabe bleibt direkt verbunden; die Ergebniserfassung verwendet keine zeilenweise PowerShell-Pipeline. Die Prüfung zeigt ihren aktuellen Schritt und dauert höchstens etwa 80 Sekunden nach der Anmeldung. Ein noch wartendes altes Prüffenster zuerst mit `Strg+C` beenden, dann `Bring-pruefen.cmd` erneut starten.

## Auf dem Rechner ausprobieren

Mit Python ab 3.8 im Projektordner starten. Alle benötigten Module gehören zur Python-Standardbibliothek.

```sh
python3 server.py
```

Unter Windows funktioniert je nach Installation auch `py -3 server.py`. Im Browser [den lokalen Tagesplan öffnen](http://127.0.0.1:8796/). Die Daten stehen in `data/plan.sqlite3`.

## Auf dem Raspberry Pi einrichten

Unter Windows **Pi-einrichten.cmd** ausführen. Das Skript installiert den Dienst und ergänzt im vorhandenen nginx-HTTPS-Server die Route `/familienplaner/`. Zertifikat, Tasktracker und Investmenttracker werden weiterverwendet. Bei einer fehlerhaften nginx-Konfiguration wird die vorherige Konfiguration wiederhergestellt; Sicherungen stehen unter `/var/backups/familienplaner/`.

Für die manuelle Einrichtung den Quellordner auf den Pi kopieren und dort `sudo sh pi/install.sh .` ausführen (für die erstmalige Bring!-Einrichtung zusätzlich `1`). Voraussetzung ist die vorhandene nginx-Site `/etc/nginx/sites-available/tasktracker-https` samt aktiviertem HTTPS. Ein vorhandener Bring!-Zugang bleibt bei einem normalen Update erhalten.

Im Heim-WLAN [den Familienplaner über HTTPS](https://homeserver.fritz.box/familienplaner/) öffnen und diese Adresse auf dem Homebildschirm speichern. Das Zertifikat gilt für den Namen des Pi; keine beliebige IP-Adresse einsetzen. Auf weiteren Geräten muss die bereits für die anderen Tracker verwendete lokale Stammzertifizierungsstelle vertrauenswürdig sein. Es wird kein neuer privater Zertifikatsschlüssel auf den Rechner übertragen.

Für den Zugriff unterwegs muss das VPN ins Heimnetz führen. Jede Person mit Netzzugriff auf den Dienst kann Aufgaben und Profile bearbeiten. Die Profilwahl merkt sich nur den Namen auf dem jeweiligen Gerät.

## Erste gemeinsame Aufgabe

1. Auf dem ersten Handy **Person hinzufügen** wählen und den eigenen Namen eintragen. Mit **＋ Aufgabe** etwa „Altglas wegbringen“ als unverteilt anlegen.
2. Auf dem zweiten Handy über **Profil wählen** einen anderen Namen auswählen oder anlegen. Bei der Aufgabe **Übernehmen** antippen.
3. Die Aufgabe über das Kästchen abhaken. Beide Handys zeigen sie beim nächsten Abruf unter **Erledigt**. Geöffnete Ansichten aktualisieren sich etwa alle vier Sekunden.

## Aktualisieren und Daten sichern

Für ein Update **Pi-einrichten.cmd** erneut ausführen. Die Datenbank liegt separat in `/var/lib/familienplaner/plan.sqlite3`. Ins GitHub-Repository gehören Programmcode und Anleitung. Haushaltsdaten werden separat gesichert. Für eine einfache konsistente Kopie den Dienst kurz stoppen, die Datenbank auf ein zweites Gerät sichern und den Dienst wieder starten.

Der nächste Meilenstein nach der Bring!-Live-Abnahme ist gemäß Second Brain Version 1.0: persönliche Zugänge, Startbildschirm-Verknüpfung, automatische Sicherung und Wiederherstellung sowie Abnahme des Pi-Familienbetriebs.
