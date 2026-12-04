# Familienplaner 0.2

Ein Tages- und Wochenplan für den Haushalt. Offene Aufgaben bleiben auch am nächsten Tag sichtbar. Unter **Heute** stehen fällige, überfällige und Aufgaben ohne Termin. Heute abgehakte Aufgaben können unter **Erledigt** wieder geöffnet werden. Im Wochenplan bleiben erledigte Wochentermine auch später sichtbar. Der Tag richtet sich im Heimnetz nach der Uhr des Servers.

## Wochenplan und Routinen

Unter **Wochenplan** zwischen Wochen wechseln oder über **Diese Woche** zurückspringen. Jeder Tag hat eine Schaltfläche zum Anlegen einer Aufgabe mit vorausgewählter Fälligkeit. Überfällige und offene Aufgaben ohne Fälligkeit stehen unter den Wochentagen.

Beim Anlegen einer Aufgabe ist **Fällig am** für einmalige Aufgaben optional. Für **Jede Woche** bestimmt das Datum den ersten Termin und den Wochentag. Mit **Zuständigkeit wöchentlich wechseln** wechseln sich die vorhandenen Haushaltsmitglieder ab, beginnend mit der ausgewählten Person. Die Reihenfolge steht im Formular; sie wird beim Anlegen festgehalten. Später hinzugefügte Personen verändern bestehende Rotationen nicht. Ohne Wechsel bleibt die ausgewählte Person zuständig; ohne Person bleibt die Routine unverteilt.

Jede Woche hat einen eigenen Eintrag. Das Abhaken oder Wiederöffnen eines Termins verändert keinen anderen Termin. Fehlende Wochentermine werden beim Öffnen nachgeholt. Beim Abhaken ist mindestens der nächste Termin bereits vorhanden. Die Zuordnung richtet sich nach den Wochen seit dem ersten Termin, unabhängig davon, wann abgehakt wurde.

Vorhandene Browserdaten und SQLite-Datenbanken aus 0.1 werden beim nächsten Laden bzw. Serverstart übernommen. Die Datenbankdatei bleibt am bisherigen Ort. Die Tests für den Browser laufen mit `node --test tests/storage.test.cjs`, die SQLite-Tests mit `python -m unittest discover -s tests -p test_server.py`.

## GitHub Pages

Die [Website auf GitHub Pages](https://killerlkw.github.io/Familienplaner/) verwendet dieselbe Oberfläche wie die Heimnetz-Version und speichert Personen und Aufgaben ausschließlich im Browser des jeweiligen Geräts. Zwischen Geräten findet keine Synchronisierung statt. Das Datum richtet sich dort nach der Geräteuhr. Beim Löschen der Websitedaten oder im privaten Browsermodus können diese Daten verloren gehen. Haushaltsdaten werden nicht ins Repository hochgeladen.

Die Darstellung übernimmt Farben, Schrift, Navigation, Karten und Dialoge von TaskTracker und Investment Tracker. Unter **Darstellung** stehen Blau, Grün, Violett, Sand, Dunkel und die Systemeinstellung zur Wahl.

Nach Änderungen an `web/` mit `python tools/build_pages.py` die statische Ausgabe in `docs/` aktualisieren und mit veröffentlichen. GitHub Pages verwendet den Branch `main` und den Ordner `/docs`. Zum lokalen Prüfen: `python -m http.server 8797 --directory docs`, dann `http://127.0.0.1:8797/` öffnen. Speichertests: `node --test tests/storage.test.cjs`.

## Auf dem Rechner ausprobieren

Mit Python ab 3.8 im Projektordner starten. Alle benötigten Module gehören zur Python-Standardbibliothek.

```sh
python3 server.py
```

Unter Windows funktioniert je nach Installation auch `py -3 server.py`. Im Browser [den lokalen Tagesplan öffnen](http://127.0.0.1:8796/). Die Daten stehen in `data/plan.sqlite3`.

## Auf dem Raspberry Pi einrichten

Den Quellordner auf den Pi kopieren oder das private Repository dort klonen. Auf Raspberry Pi OS mit systemd im Quellordner ausführen:

```sh
sudo install -d -m 755 /opt/familienplaner/web
sudo install -m 644 server.py /opt/familienplaner/server.py
sudo install -m 644 web/index.html web/style.css web/app.js web/storage.js web/planning.js /opt/familienplaner/web/
sudo install -m 644 pi/familienplaner.service /etc/systemd/system/familienplaner.service
sudo systemctl daemon-reload
sudo systemctl enable --now familienplaner.service
systemctl status familienplaner.service
```

Im Heim-WLAN den Link `http://homeserver.local:8796/` an die Familie verteilen. Falls der Name auf einem Handy nicht aufgelöst wird, die LAN-IP des Pi einsetzen. Für den Zugriff unterwegs muss das VPN ins Heimnetz führen. Version 0.1 ist für ein vertrauenswürdiges Heimnetz vorgesehen. Jede Person mit Netzzugriff auf den Dienst kann Aufgaben und Profile bearbeiten. Die Profilwahl merkt sich nur den Namen auf dem jeweiligen Gerät. Am Router keine Portweiterleitung für diesen Dienst einrichten.

## Erste gemeinsame Aufgabe

1. Auf dem ersten Handy **Person hinzufügen** wählen und den eigenen Namen eintragen. Mit **＋ Aufgabe** etwa „Altglas wegbringen“ als unverteilt anlegen.
2. Auf dem zweiten Handy über **Profil wählen** einen anderen Namen auswählen oder anlegen. Bei der Aufgabe **Übernehmen** antippen.
3. Die Aufgabe über das Kästchen abhaken. Beide Handys zeigen sie beim nächsten Abruf unter **Erledigt**. Geöffnete Ansichten aktualisieren sich etwa alle vier Sekunden.

## Aktualisieren und Daten sichern

Für ein Update die Programmdateien wie oben installieren und anschließend `sudo systemctl restart familienplaner` ausführen. Die Datenbank liegt separat in `/var/lib/familienplaner/plan.sqlite3`. Ins GitHub-Repository gehören Programmcode und Anleitung. Haushaltsdaten werden separat gesichert. Für eine einfache konsistente Kopie den Dienst kurz stoppen, die Datenbank auf ein zweites Gerät sichern und den Dienst wieder starten.

Als nächster Meilenstein ist gemäß Second Brain die Bring!-Anbindung in Version 0.3 vorgesehen. Sie ist noch nicht enthalten.
