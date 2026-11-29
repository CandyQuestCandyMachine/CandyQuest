# Schritt-für-Schritt-Installation

## Nur Webanwendung prüfen

1. Repository klonen.
2. Im Projektordner eine neue virtuelle Umgebung erstellen.
3. `pip install -r requirements.txt` ausführen.
4. `python setup_admin.py` ausführen.
5. `python check_db.py` ausführen; erwartet werden `ok` und eine leere Fremdschlüsselliste.
6. `python app.py` starten.
7. `http://127.0.0.1:5000` öffnen.
8. Adminzugang unter `/admin/login` testen.

## MQTT zusätzlich prüfen

1. `mqtt_config.example.json` nach `mqtt_config.json` kopieren.
2. Lokalen Broker und Benutzer eintragen.
3. `enabled` erst nach dem Broker-Test auf `true` setzen.
4. MQTT-Passwort über `CANDY_MQTT_PASSWORD` setzen.
5. Webseite und `mqtt_worker.py` in getrennten Terminals starten.
6. Raspberry Pi zunächst nur protokollieren lassen; Motorweitergabe deaktivieren.
7. Eine unbeantwortete Frage eines freigegebenen Slots richtig beantworten.
8. Payload und OrderNumber am Pi sowie mit `python mqtt_status.py` vergleichen.
9. Falsche Antwort und Browser-Reload dürfen keinen weiteren Auftrag erzeugen.
10. Erst danach die Motorweitergabe kontrolliert aktivieren.

## Fehlerdiagnose

- `No module named paho`: virtuelle Umgebung aktivieren und `python -m pip install -r requirements.txt` wiederholen.
- HTTP 400: `CANDY_TRUSTED_HOSTS` prüfen.
- HTTP 403 auf `/admin`: Quell-IP in `CANDY_ADMIN_IPS` eintragen und neu starten.
- MQTT `unknown`: Fehler in `python mqtt_status.py` lesen; nicht blind erneut senden.
- Keine Nachricht am Pi: Topic, Brokeradresse, Anmeldung, ACLs und Zeitpunkt des Subscribers prüfen. `retain=False` liefert alte Nachrichten nicht nach.

## Installation verifizieren

Nach der Paketinstallation kann der automatisierte Smoke-Test ausgeführt werden:

```bash
python verify_installation.py
```

Der Test arbeitet mit einer temporären Datenbank und verändert keine produktiven Daten. Geprüft werden Flask und Paho, Datenbankinitialisierung, Fremdschlüssel, fünf Kategorien, vier aktive Slots, zwanzig aktive Fragen, achtzig Antworten, zentrale HTTP-Seiten und statische Produktbilder.
