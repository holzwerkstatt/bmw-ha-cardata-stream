# BMW CarData for Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Note:** this text is an AI-generated translation of the German
> documentation. If in doubt, the [German version](README.md) applies.

Unofficial Home Assistant integration for **BMW CarData**. It reads the
vehicle data BMW provides through CarData (state of charge, range, doors,
tyre pressure, location and more) and creates sensors for it.

The integration is read-only. BMW CarData offers no commands to the vehicle
(locking, climate control, start charging).

## ⚠️ Use at your own risk

This is a private hobby project. It is not affiliated with BMW AG and is
neither supported nor reviewed by BMW.

* **No warranty, no liability.** The software is provided without any
  guarantee. The author is not liable for damage, data loss, wrong values,
  blocked accounts or any consequences thereof.
* **Barely tested.** Developed and run with a single vehicle (BMW i4). Other
  models, Mini and combustion cars are untested.
* **BMW can change the interface at any time** or restrict access. The
  integration will then stop working without notice.
* **Values may be outdated or wrong.** The integration shows the last known
  value, even if BMW has not sent anything new for a long time. Do not rely
  on it for anything important (for example "car is locked").
* **Personal data.** VIN, location and access tokens are stored in your Home
  Assistant. The integration logs only the last four characters of VIN and
  account id, at log level "debug" too; it does not log position or
  navigation destination. Other parts of Home Assistant may still do so.
  Check logs before sharing them.
* **Limited quota.** BMW allows 50 requests per day on the REST interface.
  The service `bmw_ha_cardata_stream.fetch_data` uses this quota.
* **Your agreement with BMW.** You use BMW CarData with your own BMW account
  and your own client ID. The terms you accepted in the BMW portal apply;
  complying with them is your responsibility.

If you do not agree, do not install the integration.

### No support

There is no entitlement to help, bug fixes or further development. I read
issues and questions on GitHub only occasionally and do not answer them
reliably. Requests for other models cannot be checked without such a
vehicle. If you need something, you may adapt the code under the license.

## Features

| Area | Scope |
|---|---|
| Sensors | all ~290 data points of BMW's data catalogue, about 70 of them as binary sensors (doors, windows, charging …) |
| Location | one `device_tracker` per vehicle |
| Transport | BMW's MQTT stream (continuous); REST is only used on request via the service |
| Login | BMW device code flow, no password in Home Assistant |
| Multiple vehicles | all vehicles of the BMW account |

A sensor is created once BMW has sent its data point for the first time.
Which ones that are depends on the model.

**Supported data points.** The integration knows all data points of BMW's
telematics data catalogue (as of November 2026), including those for
combustion cars, plug-in hybrids and Mini. About 120 of them have
hand-picked names, units and icons and were checked with a BMW i4. The rest
are generated from the catalogue: their name is derived from the technical
path (e.g. "Drivetrain Fuel System Remaining Fuel"), unit and type come from
the catalogue. They are untested.

If BMW sends a data point that is in no list, the integration creates a
plain text sensor for it, so new BMW data shows up without an update.

## Requirements

* Home Assistant 2025.3 or newer (in use with 2026.11, automated tests run
  with 2026.2). The integration icon is shown from 2026.3 on.
* A BMW or Mini with an active ConnectedDrive contract in the EU
* A BMW account in which the vehicle is registered with you as primary user
* Outgoing connections from Home Assistant to `customer.bmwgroup.com`,
  `api-cardata.bmwgroup.com` (port 443) and
  `customer.streaming-cardata.bmwgroup.com` (port 9000)

## Installation

By installing you confirm that you have read "Use at your own risk".

### Switching from another BMW integration

BMW allows only one stream connection per BMW account. If another
integration uses the CarData stream (for example BMW Cardata, BavarianData
or another BMW CarData integration), the two keep kicking each other off
the connection. Remove the old integration first:

1. Settings → Devices & services → old integration → **Delete**.
   If it was installed with HACS, remove it there as well.
2. Install this integration and set it up as described below. If BMW
   rejects the login with your existing client ID, create a new CarData
   client in the BMW portal.
3. This integration's entities have their own IDs. Switch automations,
   scripts and dashboards to the new entities. The history of the old
   entities is not carried over.

The former "BMW Connected Drive" integration has been removed from Home
Assistant and does not use the stream. You can simply delete its entry.

### 1. Set up CarData in the BMW portal

**Check first:**

* You must be registered in the BMW account as the **primary user** of the
  vehicle. Secondary users get no data from BMW; the integration does not
  set up such vehicles.
* BMW allows **one stream connection per BMW account**. If another program
  already uses the CarData stream (for example evcc or a second Home
  Assistant instance), the two keep kicking each other out. Stop the other
  program before setting up the integration.

1. Log in to the BMW portal of your country (Germany:
   <https://www.bmw.de/de-de/mybmw/vehicle-overview>, Mini:
   <https://www.mini.de/de-de/mymini/vehicle-overview>) and open
   **BMW CarData** for the vehicle.
2. **Create a CarData client** and enable **CarData API** and
   **CarData Stream**.
3. Copy the **client ID** (36 characters with hyphens). Do not click
   "authenticate device", Home Assistant does that.
4. **Configure the data stream** and select the data points you want. Only
   selected data points are sent; without a selection the integration stays
   empty.

The labels in the portal change occasionally and depend on the language.

### 2. Install the integration

In HACS, search for "BMW CarData" and download it. Another developer's
integration has the same name: pick the repository
`holzwerkstatt/bmw-ha-cardata-stream`.

If HACS does not find it: add this repository as a custom repository of
type "Integration" and download it from there. Without HACS: copy the folder
`custom_components/bmw_ha_cardata_stream` from this repository to
`<config>/custom_components/bmw_ha_cardata_stream`. `<config>` is the folder
that contains `configuration.yaml`.

### 3. Restart Home Assistant

### 4. Add the integration

1. Settings → Devices & services → Add integration → "BMW CarData"
2. Enter the client ID
3. Open the link shown, log in with your BMW account and confirm
4. Only when the BMW page shows the confirmation, click "Submit" in Home
   Assistant

If you click "Submit" too early, Home Assistant reports
"authorization_pending": confirm on the BMW page and submit again. The code
shown is valid for ten minutes; after that, restart the setup.

If the login expires later, Home Assistant offers a **re-authentication**
under Settings → Devices & services. It uses the same client ID. If you
created a new CarData client in the BMW portal, remove the integration and
add it again with the new client ID.

### 5. Wait for data

BMW only sends when something changes at the vehicle. Sensors therefore
appear gradually, for example after locking and unlocking or a short drive.

### Unpairing

1. In Home Assistant: Settings → Devices & services → BMW CarData →
   **Delete**.
2. In the BMW portal under **BMW CarData**, delete the CarData client you
   created for Home Assistant. This also revokes access on BMW's side.
3. When selling the vehicle, also remove it from your BMW account.

## Entities

Charging power is shown in kW. BMW's catalogue states watts; the
integration converts based on the unit BMW sends. If the value looks off by
a factor of 1000, please report it.

The device is named after the brand and model BMW reports, e.g.
"BMW i4 eDrive40". Home Assistant derives the entity names from it, e.g.
`sensor.bmw_i4_edrive40_soc`.

## Service

`bmw_ha_cardata_stream.fetch_data` fetches the data once via the REST interface. Each
call uses one of the 50 daily requests per vehicle. With several BMW
accounts configured, the service fetches all of them.

BMW only hands out REST data for a so-called container, a list of data
points in the BMW account. On first use the integration creates a container
named "Home Assistant" (two extra requests) and keeps using it. BMW allows
ten containers per account. If BMW rejects the container, it is deleted and
replaced at most once per call. Some data points are only available via the
stream or dedicated endpoints and are missing from the REST response.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| No or few sensors | No or few data points selected for the stream in the BMW portal; or the vehicle has not sent anything yet |
| An expected sensor never appears | The data point is not selected for the stream, or the vehicle does not provide it |
| A binary sensor shows "unknown" | BMW sends a text code the integration does not know; please report the raw value (it is in the debug log) |
| "Authentication expired" | Complete the re-authentication offered in Home Assistant |
| Error "authorization_pending" during setup | "Submit" was clicked too early; confirm on the BMW page and submit again |
| No connection to the stream | Outgoing port 9000 blocked (firewall) |
| After an internet outage the integration does not load, but no re-login is requested | It retries by itself once BMW is reachable again |
| A new vehicle in the BMW account does not appear | The vehicle list is stored at setup: remove and re-add the integration |

Detailed log in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.bmw_ha_cardata_stream: debug
```

VIN, account id and position are masked in it. Still check the log before posting it in an issue.

## Known limitations

* Read-only, no remote functions.
* Sensors generated from the catalogue are untested; type or unit may not
  fit in some cases.
* After the access token is renewed (about every 50 minutes) the
  integration reconnects to the stream; no data arrives for that short time.
* BMW allows only one stream connection per BMW account. If a second
  program uses the same account (e.g. evcc or another Home Assistant), they
  keep kicking each other out.
* Secondary users of a vehicle get no data from BMW; only vehicles where
  the account is the primary user are set up.
* If the stream connection drops permanently, the integration restores it
  within ten minutes.
* Tests run against a simulated BMW account. In real use only a BMW i4 has
  been tried.

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

`python3 tools/update_catalogue.py` updates the catalogue: it fetches BMW's
public catalogue and rewrites `catalogue.py`.

## Acknowledgements

These projects helped in understanding BMW's login and stream
connection. They served as a reference; the code of this integration
is an independent implementation.

* [kvanbiesen/bmw-cardata-ha](https://github.com/kvanbiesen/bmw-cardata-ha)
* [JjyKsi/bmw-cardata-ha](https://github.com/JjyKsi/bmw-cardata-ha)
* [whi-tw/bmw-cardata-streaming-poc](https://github.com/whi-tw/bmw-cardata-streaming-poc)
* [dj0abr/bmw-mqtt-bridge](https://github.com/dj0abr/bmw-mqtt-bridge)
* [evcc](https://github.com/evcc-io/evcc)

## Origin and license

Own implementation. The data points come from BMW's CarData documentation
(<https://bmw-cardata.bmwgroup.com>).

License: MIT, see [LICENSE](LICENSE). BMW and Mini are trademarks of BMW AG.
