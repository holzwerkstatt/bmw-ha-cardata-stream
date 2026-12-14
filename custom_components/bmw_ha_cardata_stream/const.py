"""Constants for the BMW CarData integration."""
from __future__ import annotations

from typing import Final

DOMAIN: Final = "bmw_ha_cardata_stream"

# Configuration keys
CONF_CLIENT_ID: Final = "client_id"
CONF_REFRESH_TOKEN: Final = "refresh_token"
CONF_ACCESS_TOKEN: Final = "access_token"
CONF_ID_TOKEN: Final = "id_token"
CONF_GCID: Final = "gcid"
CONF_TOKEN_EXPIRES_AT: Final = "token_expires_at"
CONF_VINS: Final = "vins"
CONF_VEHICLE_INFO: Final = "vehicle_info"
CONF_DISABLE_API_POLLING: Final = "disable_api_polling"
CONF_CONTAINER_ID: Final = "container_id"
CONF_CONTAINER_KEYS: Final = "container_keys"
CONF_EXTRA_DESCRIPTORS: Final = "extra_descriptors"

# BMW CarData OAuth endpoints
BMW_AUTH_BASE: Final = "https://customer.bmwgroup.com/gcdm/oauth"
BMW_DEVICE_CODE_URL: Final = f"{BMW_AUTH_BASE}/device/code"
BMW_TOKEN_URL: Final = f"{BMW_AUTH_BASE}/token"

# BMW CarData API endpoints
BMW_API_BASE: Final = "https://api-cardata.bmwgroup.com"
BMW_VEHICLE_MAPPINGS_URL: Final = f"{BMW_API_BASE}/customers/vehicles/mappings"
BMW_BASIC_DATA_URL: Final = f"{BMW_API_BASE}/customers/vehicles/{{vin}}/basicData"
BMW_TELEMATIC_URL: Final = f"{BMW_API_BASE}/customers/vehicles/{{vin}}/telematicData"
BMW_CONTAINERS_URL: Final = f"{BMW_API_BASE}/customers/containers"

# REST data is only handed out for the keys of a "container" (BMW limit: 10
# containers per account). The integration creates one with this name.
CONTAINER_NAME: Final = "Home Assistant"
CONTAINER_PURPOSE: Final = "Home Assistant bmw_ha_cardata_stream integration"

# MyBMW vehicle overview (Germany), where the CarData client is created under
# "BMW CarData". The host bmw-cardata.bmwgroup.com is no page for people: browsers
# download a file from it. Other countries have their own MyBMW site.
BMW_PORTAL_URL: Final = "https://www.bmw.de/de-de/mybmw/vehicle-overview"

# BMW MQTT Stream
BMW_MQTT_HOST: Final = "customer.streaming-cardata.bmwgroup.com"
BMW_MQTT_PORT: Final = 9000
# Sekunden ohne Verkehr, nach denen paho ein PINGREQ sendet. Der BMW-Server schließt die
# Verbindung nach 60 s ohne Verkehr vom Client (gemessen mit Keepalive 60 und 240: Trennung
# jeweils nach 60,0 s, ohne DISCONNECT-Paket). 30 s hält sie vorher offen; BavarianData und
# bmw-cardata-ha nutzen ebenfalls 30.
BMW_MQTT_KEEPALIVE: Final = 30

# OAuth Scopes
BMW_OAUTH_SCOPES: Final = "authenticate_user openid cardata:streaming:read cardata:api:read"

# Intervals
WATCHDOG_INTERVAL_MINUTES: Final = 5  # stream check; restart after two misses
TOKEN_REFRESH_INTERVAL: Final = 3000  # 50 minutes (BMW token expires after ~1h)

# Daily API quota
DAILY_API_QUOTA: Final = 50

# GPS descriptors used by device_tracker
DESCRIPTOR_GPS_LATITUDE: Final = "vehicle.cabin.infotainment.navigation.currentLocation.latitude"
DESCRIPTOR_GPS_LONGITUDE: Final = "vehicle.cabin.infotainment.navigation.currentLocation.longitude"
DESCRIPTOR_HEADING: Final = "vehicle.cabin.infotainment.navigation.currentLocation.heading"
