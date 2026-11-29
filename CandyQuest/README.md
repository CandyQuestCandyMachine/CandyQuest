# Candy Quest

Candy Quest ist ein Hausmesseprojekt von fünf Auszubildenden zum Fachinformatiker für Systemintegration. Eine Flask-Webanwendung prüft Quizantworten und erzeugt bei einer richtigen Antwort einen persistenten Ausgabeauftrag. Ein separater Python-Worker veröffentlicht diesen Auftrag über Eclipse Paho an einen Eclipse-Mosquitto-Broker. Der Raspberry Pi, ESP8266 und die Motorsteuerung gehören zum vollständigen Hardwareaufbau, sind aber nicht notwendig, um die Weboberfläche lokal zu prüfen.

## Projektkontext

Anonymisierte Repository-Fassung eines schulischen Teamprojekts aus dem Bereich Fachinformatik/Systemintegration. Personenbezogene Angaben, produktive Zugangsdaten, Laufzeitdaten und lokale Netzparameter sind bewusst nicht enthalten.

## Architektur

```text
Browser -> Flask -> SQLite -> Paho MQTT -> Mosquitto
                                           |
                                           v
                                      Raspberry Pi
                                           |
                                           v
                                         ESP8266
                                           |
                                           v
                               74HC595 -> DRV8825 -> Motor
```

## Funktionsumfang

- fünf Kategorien und vier aktive Schwierigkeits-/Ausgabestufen
- 20 aktive Fragenfelder mit je vier Antworten
- Spielrunden, Ergebnisspeicherung und Rundensnapshots
- Admin-Login, Fragenentwürfe und Übernahme beim nächsten Game
- MES-Dashboard für Quiz- und MQTT-Status
- persistente MQTT-Aufträge mit eindeutiger OrderNumber
- vier aktive Slots: Haribo, Maoam, Snickers und Kinder Riegel

## Technische Grenzen

- `broker_acknowledged` bestätigt nur die Brokerannahme, nicht die physische Ausgabe.
- Es gibt keinen Sensor, der eine tatsächlich gefallene Süßigkeit bestätigt.
- QoS 1 kann Nachrichten doppelt zustellen. Der Empfänger muss OrderNumbers persistent deduplizieren.
- Die Beispielkonfiguration verwendet kein TLS. Nutzung nur in einem kontrollierten lokalen Netz.
- Der Flask-Entwicklungsserver ist für Demonstration und Prüfung gedacht, nicht für einen öffentlichen Produktivdienst.
- Die Seed-Fragen sind Demonstrationsinhalte und sollten vor einem erneuten Messebetrieb redaktionell geprüft werden.

## Repository

Git-Klonadresse:

```bash
git clone https://github.com/CandyQuestCandyMachine/CandyQuest.git
cd CandyQuest
```

Das Repository ist für die schulische Prüfung als private, anonymisierte Quellcodefassung vorgesehen.

# Schnellstart ohne MQTT

## Ubuntu / Debian

```bash
sudo apt update
sudo apt install -y git python3 python3-pip python3-venv

git clone https://github.com/CandyQuestCandyMachine/CandyQuest.git
cd Candy-Quest

python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python setup_admin.py
python check_db.py
python verify_installation.py
python app.py
```

Browser: `http://127.0.0.1:5000`

## Windows PowerShell

```powershell
git clone https://github.com/CandyQuestCandyMachine/CandyQuest.git
Set-Location Candy-Quest

py -3 -m venv venv
venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python setup_admin.py
python check_db.py
python verify_installation.py
python app.py
```

Browser: `http://127.0.0.1:5000`

`setup_admin.py` initialisiert bei einer leeren Installation automatisch die SQLite-Datenbank aus `data/schema.sql` und `data/catalog_seed.json` und fragt anschließend interaktiv nach Benutzername und einem Passwort mit mindestens zwölf Zeichen.

# MQTT optional einrichten

## 1. Konfigurationsdatei erzeugen

Ubuntu:

```bash
cp mqtt_config.example.json mqtt_config.json
nano mqtt_config.json
```

Windows PowerShell:

```powershell
Copy-Item mqtt_config.example.json mqtt_config.json
notepad mqtt_config.json
```

In `mqtt_config.json` Broker-IP, Port, Topic, Benutzername und freigegebene Slots anpassen. Für einen reinen Webtest `enabled` auf `false` lassen.

## 2. Passwort setzen

Ubuntu, im Terminal des MQTT-Workers:

```bash
read -r -s -p "MQTT-Passwort: " CANDY_MQTT_PASSWORD
echo
export CANDY_MQTT_PASSWORD
```

Windows PowerShell:

```powershell
$env:CANDY_MQTT_PASSWORD = Read-Host "MQTT-Passwort" -AsSecureString |
    ConvertFrom-SecureString -AsPlainText
```

Das Kennwort niemals in `mqtt_config.json`, Git oder Issues eintragen.

## 3. Prozesse getrennt starten

Terminal 1:

```bash
source venv/bin/activate
python app.py
```

Terminal 2:

```bash
source venv/bin/activate
export CANDY_MQTT_PASSWORD='LOKAL_SETZEN'
python mqtt_worker.py
```

Status prüfen:

```bash
python mqtt_status.py
```

Nach einer richtigen Antwort entsteht beispielsweise:

```text
OrderNumber_1 Slot_ID1 "Haribo"
```

Verwendet werden QoS 1 und `retain=False`. Unklare Aufträge mit Status `unknown` oder `sending` dürfen wegen möglicher Doppelausgabe nicht blind erneut gesendet werden.

# Netzwerkzugriff konfigurieren

Standardmäßig läuft die Anwendung nur lokal. Für einen Laboraufbau können Umgebungsvariablen gesetzt werden.

Ubuntu-Beispiel:

```bash
export CANDY_WEB_HOST='0.0.0.0'
export CANDY_WEB_PORT='5000'
export CANDY_TRUSTED_HOSTS='localhost,127.0.0.1,[::1],SERVER_IP'
export CANDY_ADMIN_IPS='ADMIN_CLIENT_IP'
python app.py
```

- `CANDY_WEB_HOST` bestimmt die Bindung des Webservers.
- `CANDY_TRUSTED_HOSTS` enthält erlaubte Host-Header.
- `CANDY_ADMIN_IPS` enthält Client-IPs, die `/admin` erreichen dürfen. Login bleibt zusätzlich notwendig.

Die Platzhalter SERVER_IP und ADMIN_CLIENT_IP müssen durch Werte des eigenen Labornetzes ersetzt werden. Keine Portfreigabe ins Internet vornehmen.

# Wichtige Dateien

| Datei/Ordner | Aufgabe |
|---|---|
| `app.py` | Flask-Routen, Quizlogik, Dashboard und Game-Abschluss |
| `admin.py` | Login, CSRF-Schutz, Admin-IP-Prüfung und Fragenentwürfe |
| `database.py` | Datenbankinitialisierung, Katalog, Slots und Rundensnapshots |
| `mqtt_orders.py` | persistente MQTT-Aufträge und Statusübergänge |
| `mqtt_worker.py` | Veröffentlichung über Eclipse Paho |
| `mqtt_status.py` | Anzeige der letzten MQTT-Aufträge |
| `setup_admin.py` | Datenbank- und Admin-Ersteinrichtung |
| `check_db.py` | SQLite-Integritäts- und Fremdschlüsselprüfung |
| `data/schema.sql` | Datenbankschema |
| `data/catalog_seed.json` | initialer Fragen- und Slotkatalog |
| `templates/` | Jinja-/HTML-Vorlagen |
| `static/` | CSS, Logo und Produktbilder |

# Prüfungen

```bash
python -m py_compile *.py
python check_db.py
python -m pip check
python -c "import flask, paho.mqtt.publish; print('Flask und Paho verfügbar')"
```

# Sicherheit und Datenschutz

Nicht im Repository enthalten sind:

- produktive `candyquest.db`
- `.session_key`
- MQTT-Passwort
- reale `mqtt_config.json`
- `venv`
- Backups und Cachedateien

Das Repository enthält Produktabbildungen zu Demonstrationszwecken im schulischen Projekt. Vor einer öffentlichen oder kommerziellen Weiterverwendung sind Marken- und Bildrechte gesondert zu prüfen.

# Fragen

Bei Rückfragen zur Installation oder Architektur können berechtigte Benutzer im privaten Repository ein Issue anlegen. Technische Probleme können im privaten GitHub-Repository als Issue dokumentiert werden. Bitte niemals Passwörter oder andere Geheimnisse in Issues eintragen.
