# BMW CarData für Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

Inoffizielle Home-Assistant-Integration für **BMW CarData**. Sie liest die
Fahrzeugdaten, die BMW über CarData bereitstellt (Ladestand, Reichweite,
Türen, Reifendruck, Standort und mehr), und legt sie als Sensoren an.

Die Integration kann nur lesen. Befehle an das Fahrzeug (Verriegeln,
Klimatisieren, Laden starten) bietet BMW CarData nicht an.

*English: unofficial, read-only Home Assistant integration for BMW CarData
(MQTT stream plus REST on request). Not affiliated with BMW. Use at your own
risk, no warranty.*

Die englische, französische und spanische Fassung sind KI-generierte
Übersetzungen dieser Dokumentation.

## ⚠️ Nutzung auf eigene Gefahr

Dies ist ein privates Hobbyprojekt. Es steht in keiner Verbindung zur BMW AG
und wird von BMW weder unterstützt noch geprüft.

* **Keine Gewährleistung, keine Haftung.** Die Software wird ohne jede
  Zusicherung bereitgestellt. Für Schäden, Datenverlust, falsche Werte,
  gesperrte Zugänge oder Folgen daraus haftet der Autor nicht.
* **Kaum erprobt.** Entwickelt und betrieben mit einem einzigen Fahrzeug
  (BMW i4). Andere Modelle, Mini und Verbrenner sind nicht getestet.
* **BMW kann die Schnittstelle jederzeit ändern** oder den Zugang
  einschränken. Dann fällt die Integration ohne Vorwarnung aus.
* **Werte können veraltet oder falsch sein.** Die Integration zeigt den
  zuletzt bekannten Wert, auch wenn BMW lange nichts Neues gesendet hat.
  Verlasse dich für nichts Wichtiges darauf (zum Beispiel „Auto ist
  verriegelt").
* **Persönliche Daten.** Fahrgestellnummer, Standort und Zugangstoken liegen
  in deinem Home Assistant. Die Integration protokolliert von
  Fahrgestellnummer und Konto-ID nur die letzten vier Zeichen, auch mit
  Protokollstufe „debug"; Position und Navigationsziel schreibt sie nicht ins
  Log. Andere Teile von Home Assistant tun das unter Umständen doch. Prüfe
  Logs, bevor du sie weitergibst.
* **Begrenztes Kontingent.** BMW erlaubt 50 Abfragen pro Tag über die
  REST-Schnittstelle. Der Dienst `bmw_ha_cardata_stream.fetch_data` verbraucht davon.

* **Dein Vertrag mit BMW.** Du nutzt BMW CarData mit deinem eigenen
  BMW-Konto und deiner eigenen Client-ID. Es gelten die Bedingungen, die du
  dafür im BMW-Portal akzeptiert hast; für deren Einhaltung bist du selbst
  verantwortlich.

Wenn du damit nicht einverstanden bist, installiere die Integration nicht.

### Kein Support

Es gibt keinen Anspruch auf Hilfe, Fehlerbehebung oder Weiterentwicklung.
Fehlermeldungen und Fragen auf GitHub lese ich nur gelegentlich und
beantworte sie nicht zuverlässig. Wünsche nach Unterstützung weiterer Modelle
kann ich mangels Fahrzeug nicht prüfen. Wer etwas braucht, darf den Code
gemäß Lizenz selbst anpassen.

## Was die Integration kann

| Bereich | Umfang |
|---|---|
| Sensoren | alle rund 290 Datenpunkte aus BMWs Datenkatalog, davon knapp 70 als Binärsensoren (Türen, Fenster, Laden …) |
| Standort | ein `device_tracker` je Fahrzeug |
| Übertragung | MQTT-Stream von BMW (laufend); die REST-Abfrage läuft nur auf Anforderung über den Dienst |
| Anmeldung | Gerätecode-Verfahren von BMW, kein Passwort in Home Assistant |
| Mehrere Fahrzeuge | alle Fahrzeuge des BMW-Kontos |

Ein Sensor entsteht erst, wenn BMW den zugehörigen Datenpunkt zum ersten Mal
gesendet hat. Welche das sind, hängt vom Modell ab.

**Welche Datenpunkte unterstützt werden.** Die Integration kennt alle
Datenpunkte aus BMWs Telematikdatenkatalog (Stand November 2026), also auch
die für Verbrenner, Plug-in-Hybride und Mini. Rund 120 davon haben von Hand
gewählte Namen, Einheiten und Symbole und sind mit einem BMW i4 geprüft. Die
übrigen sind automatisch aus dem Katalog erzeugt: Ihr Name ergibt sich aus
dem technischen Pfad (zum Beispiel „Drivetrain Fuel System Remaining Fuel"),
Einheit und Typ stammen aus dem Katalog. Sie sind ungetestet.

Sendet BMW einen Datenpunkt, der noch in keiner Liste steht, legt die
Integration dafür einen einfachen Textsensor an. Neue Daten von BMW
erscheinen so ohne Update.

## Voraussetzungen

* Home Assistant 2025.3 oder neuer (im Betrieb getestet mit 2026.11, die
  automatischen Tests laufen mit 2026.2). Das Icon der Integration erscheint
  ab 2026.3.
* Ein BMW oder Mini mit aktivem ConnectedDrive-Vertrag in der EU
* Ein BMW-Konto, in dem das Fahrzeug als Hauptnutzer eingetragen ist
* Ausgehende Verbindungen von Home Assistant zu `customer.bmwgroup.com`,
  `api-cardata.bmwgroup.com` (Port 443) und
  `customer.streaming-cardata.bmwgroup.com` (Port 9000)

## Installation

Mit der Installation bestätigst du, den Abschnitt „Nutzung auf eigene Gefahr"
gelesen zu haben.

### Umstieg von einer anderen BMW-Integration

BMW erlaubt nur eine Stream-Verbindung je BMW-Konto. Nutzt eine andere
Integration den CarData Stream (zum Beispiel BMW Cardata, BavarianData oder
eine andere BMW-CarData-Integration), werfen sich beide gegenseitig aus der
Verbindung. Deshalb zuerst die alte Integration entfernen:

1. Einstellungen → Geräte & Dienste → alte Integration → **Löschen**.
   War sie mit HACS installiert, sie dort ebenfalls entfernen.
2. Diese Integration installieren und wie unten beschrieben einrichten.
   Lehnt BMW die Anmeldung mit der bisherigen Client-ID ab, im BMW-Portal
   einen neuen CarData-Client anlegen.
3. Die Entitäten dieser Integration haben eigene IDs. Automationen, Skripte
   und Dashboards auf die neuen Entitäten umstellen. Der Verlauf der alten
   Entitäten wird nicht übernommen.

Die frühere Integration „BMW Connected Drive“ ist aus Home Assistant
entfernt und nutzt den Stream nicht. Ihren Eintrag kannst du einfach
löschen.

### 1. CarData im BMW-Portal einrichten

**Vorher prüfen:**

* Du musst im BMW-Konto als **Hauptnutzer** des Fahrzeugs eingetragen sein.
  Mitnutzer erhalten von BMW keine Daten; solche Fahrzeuge richtet die
  Integration nicht ein.
* BMW erlaubt **eine Stream-Verbindung je BMW-Konto**. Nutzt bereits ein
  anderes Programm den CarData Stream (zum Beispiel evcc oder eine zweite
  Home-Assistant-Instanz), werfen sich beide gegenseitig aus der Verbindung.
  Beende das andere Programm, bevor du die Integration einrichtest.

1. Im BMW-Portal anmelden (Deutschland:
   <https://www.bmw.de/de-de/mybmw/vehicle-overview>, für Mini
   <https://www.mini.de/de-de/mymini/vehicle-overview>; in anderen Ländern die
   Seite des jeweiligen Landes) und beim Fahrzeug den Bereich
   **BMW CarData** öffnen.
2. **CarData-Client erstellen**, dabei **CarData API** und **CarData Stream**
   aktivieren.
3. Die **Client-ID** kopieren (36 Zeichen mit Bindestrichen). Nicht auf
   „Gerät authentifizieren" klicken, das erledigt Home Assistant.
4. **Datenstream konfigurieren** und die gewünschten Datenpunkte auswählen.
   Nur ausgewählte Datenpunkte werden gesendet; ohne Auswahl bleibt die
   Integration leer.

Die Beschriftungen im Portal ändern sich gelegentlich und hängen von der
Sprache ab.

### 2. Integration installieren

In HACS nach „BMW CarData" suchen und herunterladen. Es gibt eine
gleichnamige Integration eines anderen Entwicklers: auf das Repository
`holzwerkstatt/bmw-ha-cardata-stream` achten.

Findet HACS die Integration nicht: dieses Repository als benutzerdefiniertes
Repository vom Typ „Integration" hinzufügen und dann herunterladen. Ohne
HACS: den Ordner `custom_components/bmw_ha_cardata_stream` aus diesem
Repository nach `<config>/custom_components/bmw_ha_cardata_stream` kopieren.
`<config>` ist der Ordner, in dem `configuration.yaml` liegt.

### 3. Home Assistant neu starten

### 4. Integration hinzufügen

1. Einstellungen → Geräte & Dienste → Integration hinzufügen → „BMW CarData"
2. Client-ID eingeben
3. Den angezeigten Link öffnen, mit dem BMW-Konto anmelden und bestätigen
4. Erst wenn die BMW-Seite die Bestätigung anzeigt, in Home Assistant auf
   „Senden" klicken

Klickst du zu früh auf „Senden", meldet Home Assistant
„authorization_pending": auf der BMW-Seite bestätigen und erneut senden. Der
angezeigte Code gilt zehn Minuten; danach die Einrichtung neu starten.

Läuft die Anmeldung später ab, bietet Home Assistant unter Einstellungen →
Geräte & Dienste eine **Neuanmeldung** an. Sie nutzt dieselbe Client-ID. Hast
du im BMW-Portal einen neuen CarData-Client angelegt, die Integration
entfernen und mit der neuen Client-ID neu hinzufügen.

### 5. Auf Daten warten

BMW sendet nur, wenn sich am Fahrzeug etwas ändert. Die Sensoren erscheinen
deshalb nach und nach, zum Beispiel nach dem Ver- und Entriegeln oder einer
kurzen Fahrt.

### Kopplung aufheben

1. In Home Assistant: Einstellungen → Geräte & Dienste → BMW CarData →
   **Löschen**.
2. Im BMW-Portal unter **BMW CarData** den CarData-Client löschen, den du
   für Home Assistant angelegt hast. So entziehst du den Zugang auch auf
   BMW-Seite.
3. Beim Verkauf des Fahrzeugs zusätzlich das Fahrzeug aus deinem BMW-Konto
   entfernen.

## Entitäten

Die Ladeleistung wird in kW angezeigt. BMW nennt im Katalog Watt als Einheit;
die Integration rechnet um und richtet sich dabei nach der Einheit, die BMW
mitsendet. Wirkt der Wert um den Faktor 1000 falsch, bitte melden.

Das Gerät heißt wie Marke und Modell, die BMW meldet, zum Beispiel
„BMW i4 eDrive40". Daraus bildet Home Assistant die Namen der Entitäten, etwa
`sensor.bmw_i4_edrive40_soc`. Bei dir heißen sie entsprechend deinem
Fahrzeug. Die Sensornamen sind englisch.

## Dienst

`bmw_ha_cardata_stream.fetch_data` holt die Daten einmal über die REST-Schnittstelle.
Jeder Aufruf verbraucht je Fahrzeug eine der 50 täglichen Abfragen. Sind
mehrere BMW-Konten eingerichtet, fragt der Dienst alle ab.

BMW gibt Daten über REST nur für einen sogenannten Container heraus, eine
Liste von Datenpunkten im BMW-Konto. Beim ersten Aufruf legt die Integration
dafür einen Container mit dem Namen „Home Assistant" an (zwei zusätzliche
Abfragen) und verwendet ihn danach weiter. BMW erlaubt zehn Container je
Konto. Lehnt BMW den Container ab, wird er gelöscht und höchstens einmal pro
Aufruf ersetzt. Einige Datenpunkte liefert BMW nur über den Stream oder nur über
eigene Abfragen; sie fehlen in der REST-Antwort.

## Fehlersuche

| Symptom | Ursache / Abhilfe |
|---|---|
| Keine oder wenige Sensoren | Im BMW-Portal sind keine oder wenige Datenpunkte für den Stream ausgewählt; oder das Fahrzeug hat noch nichts gesendet |
| Ein erwarteter Sensor fehlt dauerhaft | Der Datenpunkt ist im BMW-Portal nicht für den Stream ausgewählt, oder das Fahrzeug liefert ihn nicht |
| Ein Binärsensor zeigt „unbekannt" | BMW sendet einen Textcode, den die Integration nicht kennt; den Rohwert bitte melden (er steht im Debug-Log) |
| „Authentifizierung abgelaufen" | Die angebotene Neuanmeldung in Home Assistant durchführen |
| Fehler „authorization_pending" bei der Einrichtung | Zu früh auf „Senden" geklickt; auf der BMW-Seite bestätigen und erneut senden |
| Keine Verbindung zum Stream | Port 9000 ausgehend gesperrt (Firewall) |
| Home Assistant verlangt nach einem Internetausfall keine Neuanmeldung, lädt die Integration aber nicht | Sie versucht es von selbst erneut, sobald BMW wieder erreichbar ist |
| Neues Fahrzeug im BMW-Konto erscheint nicht | Die Fahrzeugliste wird bei der Einrichtung gespeichert: Integration entfernen und neu hinzufügen |

Ausführliches Log in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.bmw_ha_cardata_stream: debug
```

Fahrgestellnummer, Konto-ID und Position sind darin unkenntlich gemacht. Prüfe das Log trotzdem, bevor du es in einem Issue veröffentlichst.

## Bekannte Einschränkungen

* Nur lesend, keine Fernfunktionen.
* Die automatisch aus dem Katalog erzeugten Sensoren sind ungetestet; Typ
  oder Einheit können im Einzelfall nicht passen.
* Nach einer Erneuerung des Zugangstokens (etwa alle 50 Minuten) baut die
  Integration die Stream-Verbindung neu auf; in dieser kurzen Zeit kommen
  keine Daten an.
* BMW erlaubt nur eine Stream-Verbindung je BMW-Konto. Läuft ein zweites
  Programm am selben Konto (zum Beispiel evcc oder eine weitere
  Home-Assistant-Instanz), werfen sich beide gegenseitig aus der Verbindung.
* Mitnutzer eines Fahrzeugs erhalten von BMW keine Daten; eingerichtet werden
  nur Fahrzeuge, bei denen das Konto Hauptnutzer ist.
* Bricht die Stream-Verbindung dauerhaft ab, stellt die Integration sie nach
  spätestens zehn Minuten wieder her.
* Die Tests laufen gegen ein nachgebildetes BMW-Konto. Im echten Betrieb ist
  nur ein BMW i4 erprobt.

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

Den Katalog aktualisiert `python3 tools/update_catalogue.py`; das Skript ruft
BMWs öffentlichen Katalog ab und schreibt `catalogue.py` neu.

Die Tests starten eine Home-Assistant-Testinstanz und ersetzen Anmeldung und
Stream durch Attrappen. Sie ersetzen keinen Test mit einem echten Fahrzeug.

## Danksagung

Beim Verständnis von BMWs Anmeldung und Stream-Verbindung haben diese
Projekte geholfen. Sie dienten als Orientierung; der Code dieser
Integration ist eine eigene Umsetzung.

* [kvanbiesen/bmw-cardata-ha](https://github.com/kvanbiesen/bmw-cardata-ha)
* [JjyKsi/bmw-cardata-ha](https://github.com/JjyKsi/bmw-cardata-ha)
* [whi-tw/bmw-cardata-streaming-poc](https://github.com/whi-tw/bmw-cardata-streaming-poc)
* [dj0abr/bmw-mqtt-bridge](https://github.com/dj0abr/bmw-mqtt-bridge)
* [evcc](https://github.com/evcc-io/evcc)

## Herkunft und Lizenz

Eigene Umsetzung. Die Datenpunkte stammen aus der BMW-Dokumentation zu
CarData (<https://bmw-cardata.bmwgroup.com>).

Lizenz: MIT, siehe [LICENSE](LICENSE). BMW und Mini sind Marken der BMW AG.
