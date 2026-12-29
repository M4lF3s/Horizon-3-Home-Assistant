"""Configure a local ESP32 bridge by its MQTT identifier."""

import re
from zoneinfo import ZoneInfo, available_timezones

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import mqtt, persistent_notification
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .clock_sync import (
    CONF_AUTO_SYNC_TIME, CONF_NTP_SERVER, CONF_TIME_ZONE, DEFAULT_NTP_SERVER,
    ClockSyncSettings, valid_ntp_server,
)
from .const import CONF_BRIDGE_ID, DOMAIN


class HorizonConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up one entry per MQTT bridge."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return HorizonOptionsFlow()

    async def async_step_user(self, user_input=None):
        if not mqtt.mqtt_config_entry_enabled(self.hass):
            return self.async_abort(reason="mqtt_required")
        errors = {}
        if user_input is not None:
            bridge_id = user_input[CONF_BRIDGE_ID].strip()
            if re.fullmatch(r"[a-z0-9_-]{1,32}", bridge_id):
                await self.async_set_unique_id(bridge_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"JBL Horizon 3 ({bridge_id})",
                                               data={CONF_BRIDGE_ID: bridge_id})
            errors[CONF_BRIDGE_ID] = "invalid_bridge_id"
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_BRIDGE_ID, default="bedside"): str,
        }))


class HorizonOptionsFlow(config_entries.OptionsFlow):
    """Save time settings and explicitly sync the clock once."""

    async def async_step_init(self, user_input=None):
        zones = await self.hass.async_add_executor_job(available_timezones)
        errors = {}
        if user_input is not None:
            server = user_input[CONF_NTP_SERVER].strip()
            if not valid_ntp_server(server):
                errors[CONF_NTP_SERVER] = "invalid_ntp_server"
            if user_input[CONF_TIME_ZONE] not in zones:
                errors[CONF_TIME_ZONE] = "invalid_time_zone"
            if not errors:
                zone = await self.hass.async_add_executor_job(ZoneInfo, user_input[CONF_TIME_ZONE])
                await self._sync_on_save(ClockSyncSettings(server, zone), user_input[CONF_AUTO_SYNC_TIME])
                return self.async_create_entry(data={**user_input, CONF_NTP_SERVER: server})

        values = self.config_entry.options if user_input is None else user_input
        timezone = values.get(CONF_TIME_ZONE, self.hass.config.time_zone)
        return self.async_show_form(step_id="init", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_AUTO_SYNC_TIME, default=values.get(CONF_AUTO_SYNC_TIME, False)):
                selector.BooleanSelector(),
            vol.Required(CONF_NTP_SERVER, default=values.get(CONF_NTP_SERVER, DEFAULT_NTP_SERVER)):
                selector.TextSelector(),
            vol.Required(CONF_TIME_ZONE, default=timezone if timezone in zones else "UTC"):
                selector.SelectSelector(selector.SelectSelectorConfig(
                    options=sorted(zones), mode=selector.SelectSelectorMode.DROPDOWN,
                )),
        }))

    async def _sync_on_save(self, settings: ClockSyncSettings, auto: bool) -> None:
        entry = self.config_entry
        notification_id = f"jbl_horizon3_clock_sync_{entry.entry_id}"
        try:
            if entry.state is not config_entries.ConfigEntryState.LOADED:
                raise HomeAssistantError("The Horizon 3 integration is not loaded")
            await entry.runtime_data.save_clock_sync(settings, auto)
        except HomeAssistantError as exc:
            # Saving preferences must still work when the clock is unplugged, especially to turn auto-sync off.
            persistent_notification.async_create(
                self.hass,
                f"The time settings were saved, but the clock did not acknowledge a time update: {exc}. "
                "Check the ESP32 and the NTP server, then save again to retry.",
                title=f"{entry.title}: time sync incomplete",
                notification_id=notification_id,
            )
        else:
            persistent_notification.async_dismiss(self.hass, notification_id)
