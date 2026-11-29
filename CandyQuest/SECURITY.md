# Sicherheits- und Datenschutz-Hinweise

Diese Repository-Fassung ist anonymisiert und enthält keine produktiven Zugangsdaten.

## Niemals committen

- `.session_key`
- `candyquest.db`
- `mqtt_config.json`
- `.env` oder `mqtt.env`
- MQTT-Passwörter
- Datenbankbackups
- virtuelle Python-Umgebungen (`venv/`)

## Betrieb

- Standardmäßig nur über `127.0.0.1` betreiben.
- Netzwerkfreigabe ausschließlich in einem kontrollierten Labornetz.
- Für einen öffentlichen oder dauerhaften Dienst sind ein geeigneter WSGI-Server, TLS, Broker-ACLs, sichere Sessionverwaltung, Logging, Monitoring und zusätzliche Sicherheitsprüfungen erforderlich.
- `broker_acknowledged` ist keine physische Ausgabebestätigung.
- MQTT-Aufträge mit Status `unknown` oder `sending` nicht blind erneut senden.

## Meldung eines Problems

Im privaten Repository kann ein Issue ohne Zugangsdaten, Passwörter oder personenbezogene Daten angelegt werden.
