"""Constants for Outage Schedule."""
from typing import Final
from zoneinfo import ZoneInfo

DOMAIN: Final = "outage_schedule"
UA_TZ: Final = ZoneInfo("Europe/Kyiv")

BASE: Final = "https://app.yasno.ua/api/blackout-service/public/shutdowns"
REGIONS_URL: Final = f"{BASE}/addresses/v2/regions"
STREETS_URL: Final = f"{BASE}/addresses/v2/streets"
HOUSES_URL: Final = f"{BASE}/addresses/v2/houses"
GROUP_URL: Final = f"{BASE}/addresses/v2/group"
PLANNED_URL: Final = f"{BASE}/regions/{{region_id}}/dsos/{{dso_id}}/planned-outages"
PROBABLE_URL: Final = f"{BASE}/probable-outages"

CONF_REGION_ID: Final = "region_id"
CONF_REGION_NAME: Final = "region_name"
CONF_DSO_ID: Final = "dso_id"
CONF_DSO_NAME: Final = "dso_name"
CONF_STREET_ID: Final = "street_id"
CONF_STREET_NAME: Final = "street_name"
CONF_HOUSE_ID: Final = "house_id"
CONF_HOUSE_NAME: Final = "house_name"
CONF_SCAN_HOURS: Final = "scan_hours"
DEFAULT_SCAN_HOURS: Final = 6

STATUS_MAP: Final = {
    "ScheduleApplies": "schedule",
    "NoOutages": "no_outages",
    "WaitingForSchedule": "waiting",
    "EmergencyShutdowns": "emergency",
}
STATUS_OPTIONS: Final = ["schedule", "no_outages", "waiting", "emergency", "unknown"]
OUTAGE_SLOT: Final = "Definite"
# weekly forecast: both kinds count as a possible outage
PROBABLE_SLOTS: Final = ("Definite", "Possible")
PROBABLE_DAYS: Final = 7

CONF_GRID_ENTITY: Final = "grid_entity"
CONF_GRID_ON_MEANS: Final = "grid_on_means"
GRID_ON_LOST: Final = "power_lost"
GRID_ON_PRESENT: Final = "power_present"
CONF_TOLERANCE: Final = "tolerance_min"
DEFAULT_TOLERANCE: Final = 30
CONF_FORECAST: Final = "forecast"
DEFAULT_FORECAST: Final = False
MATCH_OPTIONS: Final = ["ok", "overrun", "unplanned", "power_during_outage", "unknown"]
