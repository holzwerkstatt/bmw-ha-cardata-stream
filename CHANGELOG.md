# Änderungen

## 1.4.0

Wartungsversion der 1.x-Reihe (Domain `bmw_cardata`) für bestehende Installationen, die nicht auf 2.x umsteigen wollen.

* Beim Beenden von Home Assistant wird der Stream getrennt. Vorher lief die MQTT-Verbindung weiter, bis Home Assistant beendet war.
* Der Stream bleibt verbunden. Der BMW-Server trennt nach 60 s ohne Verkehr vom Client; bisher schickte die Integration erst nach 60 s ein Lebenszeichen und wurde etwa alle 90 s getrennt. Jetzt alle 30 s.
* Das Log nennt bei Verbindung und Trennung, wie lange die Verbindung hielt, ob der Server sie beendet hat, und die vom Server gemeldeten MQTT-Eigenschaften (ohne Kontodaten).

## 1.3.2

* Fahrgestellnummer und BMW-Konto-ID erscheinen in Logs oberhalb der Stufe „debug" nur noch mit den letzten vier Zeichen.
* Englische Dokumentation (`README.en.md`).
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
