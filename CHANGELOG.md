# Änderungen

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
