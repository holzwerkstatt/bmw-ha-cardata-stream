# Änderungen

## Unveröffentlicht

* Der Link im Einrichtungsdialog führt zur MyBMW-Fahrzeugübersicht (Deutschland), wo der CarData-Client angelegt wird. Vorher zeigte er auf bmw-cardata.bmwgroup.com; Browser luden dort eine Datei herunter statt eine Seite zu öffnen.

*The link in the setup dialog leads to the MyBMW vehicle overview (Germany), where the CarData client is created. Before, it pointed to bmw-cardata.bmwgroup.com, where browsers downloaded a file instead of opening a page.*

## 2.0.7

* Die Integration heißt in HACS und Home Assistant „BMW CarData Stream“. Unter „BMW CarData“ steht im HACS-Katalog bereits eine andere Integration. Domain, Entitäts-IDs und bestehende Einträge bleiben unverändert.
* Neue Einträge ohne erkanntes Fahrzeug zeigen im Titel nur noch die letzten vier Zeichen der Konto-ID statt der ersten acht.

*The integration is called "BMW CarData Stream" in HACS and Home Assistant. Another integration in the HACS catalogue already uses "BMW CarData". Domain, entity IDs and existing entries stay the same.*

*New entries without a detected vehicle show only the last four characters of the account ID in their title instead of the first eight.*

## 2.0.6

* Beim Beenden von Home Assistant wird der Stream getrennt. Vorher lief die MQTT-Verbindung weiter, bis Home Assistant beendet war.

*The stream is disconnected when Home Assistant stops. Before, the MQTT connection kept running until Home Assistant had exited.*

* Scheitert das Einrichten der Entitäten, wird der Stream wieder getrennt, statt ohne Besitzer weiterzulaufen.

*If setting up the entities fails, the stream is disconnected instead of running on without an owner.*

* Der Stream bleibt verbunden. Der BMW-Server trennt nach 60 s ohne Verkehr vom Client; bisher schickte die Integration erst nach 60 s ein Lebenszeichen und wurde etwa alle 90 s getrennt. Jetzt alle 30 s.

*The stream stays connected. The BMW server drops the connection after 60 s without traffic from the client; the integration only sent a keepalive after 60 s and was dropped about every 90 s. Now every 30 s.*

* Das Log nennt bei Verbindung und Trennung, wie lange die Verbindung hielt, ob der Server sie beendet hat, und die vom Server gemeldeten MQTT-Eigenschaften. Konto-ID und Fahrgestellnummer erscheinen darin nur gekürzt.

*On connect and disconnect the log shows how long the connection lasted, whether the server closed it, and the MQTT properties the server reported. Account ID and VIN appear only shortened.*

* Die README beschreibt den Umstieg von einer anderen BMW-Integration statt des Umstiegs von 1.x.

*The README describes switching from another BMW integration instead of upgrading from 1.x.*

* Die Installation beginnt mit der Suche in HACS; benutzerdefiniertes Repository und manuelles Kopieren bleiben als Ausweg.

*Installation starts with searching in HACS; the custom repository and copying by hand remain as fallbacks.*

## 2.0.5

* Am Code hat sich nichts geändert. Releases entstehen jetzt automatisch, sobald die automatischen Prüfungen (HACS, hassfest, Tests) nach einem Merge bestanden sind.

*No code changes. Releases are now created automatically once the checks (HACS, hassfest, tests) have passed after a merge.*

## 2.0.4

* README: Links zu den Übersetzungen (English, Français, Español) stehen jetzt direkt unter dem Titel. Am Code hat sich nichts geändert.

## 2.0.3

* Auch mit Protokollstufe „debug“ erscheinen Fahrgestellnummer und BMW-Konto-ID nur noch mit den letzten vier Zeichen. Position und Navigationsziel stehen nicht mehr im Log, die rohe MQTT-Nachricht ebenfalls nicht. Wer ein Debug-Log in einem Issue veröffentlicht, gibt diese Daten damit nicht mehr preis.
* Issue-Formulare mit Hinweis, keine persönlichen Daten zu melden.

## 2.0.2

* Das Repository heißt jetzt `bmw-ha-cardata-stream`, passend zur Domain. Die Links in `manifest.json` (Dokumentation, Fehlermeldungen) zeigen auf den neuen Namen.

## 2.0.1

* Türen und Fenster heißen nach Fahrer- und Beifahrerseite statt links/rechts („Door Driver Front“ statt „Door Front Left“). BMW meldet Fahrer/Beifahrer; bei Rechtslenkern war die Anzeige bisher seitenverkehrt.
* „Tank Range Remaining“ heißt „Remaining Range“, „Tank Flap Permanently Unlocked“ heißt „Flap Permanently Unlocked“: Beides gilt auch für Elektroautos.
* Bestehende Entitäten behalten ihre Entitäts-ID; nur der angezeigte Name ändert sich.

## 2.0.0

**Umbenennung, nicht kompatibel:** Die Domain heißt jetzt `bmw_ha_cardata_stream` (vorher `bmw_cardata`), der Ordner `custom_components/bmw_ha_cardata_stream`, der Dienst `bmw_ha_cardata_stream.fetch_data`. Der alte Name ist bereits von einer anderen Integration in HACS belegt. Wer 1.x nutzt, muss die Integration einmal entfernen und neu einrichten, siehe „Umstieg von 1.x" in der README.

* Fahrgestellnummer und BMW-Konto-ID erscheinen in Logs oberhalb der Stufe „debug" nur noch mit den letzten vier Zeichen.
* Dokumentation auch auf Englisch, Französisch und Spanisch (KI-generierte Übersetzungen).
* Automatische Prüfungen auf GitHub: HACS-Validierung, hassfest und Tests.

## 1.3.1

* `fetch_data`: Lehnt BMW den Container ab (400/403), wird er gelöscht und höchstens einmal pro Aufruf ersetzt. Vorher entstand bei fehlender Berechtigung bei jedem Aufruf und für jedes Fahrzeug ein neuer Container, bis BMWs Grenze von zehn erreicht war.
* Fahrzeugbild, Ladehistorie und andere Listen werden nicht mehr per REST abgefragt und erhalten keinen Sensor mehr. Die von 1.3.0 dafür angelegten Sensoren werden beim Start entfernt.
* Token-Erneuerung: Gleichzeitige Anfragen (Zeitplan, Stream-Überwachung, `fetch_data`) senden nur noch eine Anfrage an BMW. Vorher konnte die zweite mit dem schon verbrauchten Refresh-Token scheitern und eine unnötige Neuanmeldung auslösen.
* `fetch_data` bricht bei einer Ablehnung der Anmeldung (HTTP 401) nicht mehr mit einem Fehler ab.
* Eigenes Icon (Ordner `brand/`, angezeigt ab Home Assistant 2026.3).

## 1.3.0

* Alle Datenpunkte aus BMWs Telematikdatenkatalog werden unterstützt (rund 290 statt 124), also auch Verbrenner, Plug-in-Hybride und Mini. Die zusätzlichen Sensoren sind automatisch aus dem Katalog erzeugt und ungetestet.
* Datenpunkte, die in keiner Liste stehen, erhalten automatisch einen Textsensor.
* Binärsensoren verstehen weitere Textcodes von BMW (`wahr`, `OPEN`, `FLAP_LOCKED` …); Unbekanntes ergibt „unbekannt" statt „aus".
* Der REST-Container enthält alle Katalog-Datenpunkte und wird ersetzt, wenn sich der Katalog mit einem Update ändert.
* Lange Datenpunktnamen führen nicht mehr zu doppelten Kennungen.

## 1.2.0

Abgleich mit BMWs Leitfaden (Version 1.6), API-Beschreibung und Datenkatalog:

* Dienst `fetch_data` legt den von BMW verlangten Container an und fragt damit ab; vorher konnte die Abfrage nicht funktionieren.
* Der Modellname wird aus `modelName` gelesen; das Gerät hieß sonst „BMW Unknown Model".
* Nur Fahrzeuge, bei denen das Konto Hauptnutzer ist, werden eingerichtet.
* Werte, die BMW als Text liefert (REST), werden als Zahlen behandelt; „INVALID" ergibt „unbekannt" statt eines Fehlers.
* Ladeleistung: Umrechnung von Watt in Kilowatt.
* Binärsensoren verstehen BMWs Textcodes (`ASN_isTrue`, `AC_LIMIT_ACTIVE` …).
* Mindestens 30 Sekunden Pause zwischen Verbindungsversuchen zum Stream.
* Sieben Datenpunkte, die BMWs Katalog nicht (mehr) führt, bleiben aus dem Container heraus.

## 1.1.0

* Kein Neuladen der Integration mehr bei jeder Token-Erneuerung (alle 50 Minuten).
* Der Standort bleibt über einen Neustart erhalten.
* Ein Internetausfall beim Start führt nicht mehr zur Aufforderung, sich neu anzumelden.
* Überwachung der Stream-Verbindung: Wiederaufbau nach spätestens zehn Minuten.
* Der Token-Wechsel hält Home Assistant nicht mehr an.
* „Charging Target Time" liefert ein Datum statt eines Fehlers.
* Binärsensoren verstehen auch Text („true") statt eines Wahrheitswerts.
* Reifendruck gerundet; zwei doppelt vergebene Sensornamen umbenannt.
* Dienst `fetch_data` fragt alle eingerichteten BMW-Konten ab.
* Benötigt `paho-mqtt` ab Version 2; Standort und Fahrgestellnummer nur noch auf Protokollstufe „debug".
* Automatische Tests.

## 1.0.0

* Erste Fassung.
