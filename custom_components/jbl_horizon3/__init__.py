"""Local Home Assistant integration for the JBL Horizon 3 MQTT bridge."""

from zoneinfo import ZoneInfo

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .bridge import Bridge
from .clock_sync import (
    CONF_AUTO_SYNC_TIME, CONF_NTP_SERVER, CONF_TIME_ZONE, DEFAULT_NTP_SERVER, ClockSyncSettings,
)
from .const import CONF_BRIDGE_ID
from .coordinator import HorizonCoordinator

PLATFORMS = [Platform.SWITCH, Platform.TIME, Platform.LIGHT, Platform.NUMBER,
             Platform.SELECT, Platform.BUTTON]
type HorizonEntry = ConfigEntry[HorizonCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: HorizonEntry) -> bool:
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("Configure Home Assistant's MQTT integration first")
    bridge_id = entry.data[CONF_BRIDGE_ID]
    sync = None
    if entry.options.get(CONF_AUTO_SYNC_TIME):
        zone = await hass.async_add_executor_job(
            ZoneInfo, entry.options.get(CONF_TIME_ZONE, hass.config.time_zone)
        )
        sync = ClockSyncSettings(entry.options.get(CONF_NTP_SERVER, DEFAULT_NTP_SERVER), zone)
    bridge = Bridge(hass, bridge_id, sync)
    coordinator = HorizonCoordinator(hass, entry, bridge, bridge_id)
    entry.runtime_data = coordinator
    await bridge.async_start()
    entry.async_on_unload(bridge.close)
    entry.async_on_unload(coordinator.stop_polling)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_polling()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
