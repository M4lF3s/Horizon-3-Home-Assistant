"""Poll device state and serialize read-after-write transactions."""

import asyncio
from collections.abc import Callable
from datetime import time, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import protocol
from .bridge import Bridge, BridgeError
from .clock_sync import ClockSyncSettings

_LOGGER = logging.getLogger(__name__)
_LINK_ERRORS = {"bridge_offline", "session_changed", "clock_not_found", "multiple_clocks",
                "ble_client", "ble_connect", "ble_pair", "ble_service", "ble_characteristics",
                "ble_subscribe", "ble_disconnect", "bridge_timeout"}
_VERIFY_RETRY_ERRORS = {"clock_not_found", "ble_connect", "ble_disconnect", "ble_write", "ble_timeout"}


class HorizonCoordinator(DataUpdateCoordinator[dict[str, dict]]):
    """Keep the most recent validated response for each independent section."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, bridge: Bridge, bridge_id: str) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"Horizon 3 ({bridge_id})",
                         update_interval=timedelta(seconds=60), always_update=False)
        self.bridge = bridge
        self.bridge_id = bridge_id
        self.data = {}
        self._lock = asyncio.Lock()
        self._started = False

    @callback
    def start_polling(self) -> None:
        self._started = True
        self.bridge.state_changed = self._bridge_changed
        if self.bridge.online:
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def stop_polling(self) -> None:
        self._started = False
        self.bridge.state_changed = None

    @callback
    def _bridge_changed(self) -> None:
        self.async_set_updated_data({})
        if self._started and self.bridge.online:
            self.hass.async_create_task(self.async_request_refresh())

    def section(self, name: str) -> dict:
        return self.data.get(name, {})

    async def _read(self, section: str) -> dict:
        frames = await self.bridge.request(protocol.READS[section])
        if section == "alarms":
            return protocol.parse_alarms(frames)
        return protocol.parse_settings(section, frames[0])

    async def _async_update_data(self) -> dict[str, dict]:
        async with self._lock:
            status = self.bridge.session
            if status is None:
                raise UpdateFailed("MQTT bridge is offline")
            data = {}
            last_error = None
            for section in protocol.READS:
                try:
                    data[section] = await self._read(section)
                except (HomeAssistantError, protocol.ProtocolError) as exc:
                    last_error = exc
                    _LOGGER.debug("Could not read %s: %s", section, exc)
                    if isinstance(exc, BridgeError) and exc.code in _LINK_ERRORS:
                        break
            if status != self.bridge.session:
                raise UpdateFailed("MQTT bridge changed session while polling")
            if not data:
                raise UpdateFailed(str(last_error or "No device state"))
            return data

    async def _apply(self, section: str,
                     commands: list[bytes] | Callable[[protocol.Alarm], dict[str, protocol.AlarmValue]],
                     expected: dict[str, protocol.AlarmValue] | None = None,
                     alarm_id: int | None = None) -> None:
        async with self._lock:
            status = self.bridge.session
            if status is None:
                raise BridgeError("bridge_offline")
            if callable(commands):
                try:
                    alarms = await self._read("alarms")
                except protocol.ProtocolError as exc:
                    raise HomeAssistantError(str(exc)) from exc
                self.async_set_updated_data({**self.data, "alarms": alarms})
                alarm = alarms.get(alarm_id)
                if alarm is None:
                    raise HomeAssistantError("The alarm is no longer on the clock")
                expected = commands(alarm)
                if not expected:
                    return
                wire = dict(expected)
                if isinstance(volume := wire.get("volume"), int):
                    wire["volume"], expected["volume"] = protocol.alarm_volume(volume)
                commands = [protocol.alarm_update(alarm.id, **wire)]
            assert expected is not None
            observed = None
            acknowledged = False
            try:
                for command in commands:
                    if status != self.bridge.session:
                        raise BridgeError("session_changed")
                    protocol.check_ack((await self.bridge.request(command))[0], command)
                acknowledged = True
                # Allow time to settle, and retry only the read if the BLE link drops.
                last_read_error = None
                for delay in (0.25, 1.0, 2.5):
                    await asyncio.sleep(delay)
                    if status != self.bridge.session:
                        raise BridgeError("session_changed")
                    try:
                        actual = await self._read(section)
                    except BridgeError as exc:
                        if exc.code not in _VERIFY_RETRY_ERRORS:
                            raise
                        last_read_error = exc
                        _LOGGER.debug("Retryable %s readback error: %s", section, exc)
                        continue
                    last_read_error = None
                    self.async_set_updated_data({**self.data, section: actual})
                    if alarm_id is None:
                        observed = {key: actual.get(key) for key in expected}
                    else:
                        alarm = actual.get(alarm_id)
                        observed = {key: getattr(alarm, key, None) for key in expected}
                    if observed == expected:
                        return
                if last_read_error is not None:
                    raise last_read_error
                raise HomeAssistantError(f"Requested {expected}, clock reported {observed}")
            except (HomeAssistantError, protocol.ProtocolError) as exc:
                # Never leave optimistic state after a failed or partially applied update.
                if observed is None and status == self.bridge.session:
                    self.async_set_updated_data({key: value for key, value in self.data.items() if key != section})
                if acknowledged:
                    raise HomeAssistantError(f"Clock acknowledged the {section} write, but verification failed: {exc}") from exc
                raise HomeAssistantError(str(exc)) from exc

    async def set_fields(self, section: str, **fields: int | bool | time) -> None:
        await self._apply(section, [protocol.setting(section, key, value) for key, value in fields.items()], fields)

    async def set_alarm_enabled(self, alarm_id: int, enabled: bool) -> None:
        await self._apply("alarms", [protocol.alarm_enabled(alarm_id, enabled)], {"enabled": enabled}, alarm_id)

    async def set_alarm_time(self, alarm_id: int, value: time) -> None:
        value = time(value.hour, value.minute, value.second)

        def edit(alarm):
            fields = {"time": value}
            if alarm.light_enabled:
                lead = alarm.sunrise_lead
                if lead is None:
                    raise HomeAssistantError("Set the sunrise lead time before moving this alarm")
                fields["light_start"] = protocol.sunrise_start(value, lead)
            return fields

        await self._apply("alarms", edit, alarm_id=alarm_id)

    async def set_alarm_sunrise(self, alarm_id: int, enabled: bool) -> None:
        def edit(alarm):
            fields: dict[str, protocol.AlarmValue] = {"sunrise": enabled, "light_enabled": enabled}
            if enabled:
                if alarm.time is None:
                    raise HomeAssistantError("The clock did not report this alarm’s time")
                lead = alarm.sunrise_lead
                fields["light_start"] = protocol.sunrise_start(
                    alarm.time, protocol.DEFAULT_SUNRISE_MINUTES if lead is None else lead,
                )
            return fields

        await self._apply("alarms", edit, alarm_id=alarm_id)

    async def set_alarm_sunrise_lead(self, alarm_id: int, minutes: int) -> None:
        if not 0 <= minutes <= protocol.MAX_SUNRISE_MINUTES:
            raise HomeAssistantError("Sunrise must start 0–60 minutes before the alarm")

        def edit(alarm):
            if not alarm.light_enabled or alarm.time is None:
                raise HomeAssistantError("Turn on sunrise before setting its lead time")
            return {"light_start": protocol.sunrise_start(alarm.time, minutes)}

        await self._apply("alarms", edit, alarm_id=alarm_id)

    async def set_alarm_repeat(self, alarm_id: int, repeat: int) -> None:
        if repeat not in protocol.REPEATS:
            raise HomeAssistantError("Unknown alarm recurrence")

        def edit(alarm):
            if repeat != protocol.CUSTOM_REPEAT:
                return {"repeat": repeat}
            mask = alarm.custom_days if alarm.repeat == protocol.CUSTOM_REPEAT else None
            return {"repeat": repeat, "custom_days": mask or protocol.REPEAT_MASKS.get(alarm.repeat, 0x3E)}

        await self._apply("alarms", edit, alarm_id=alarm_id)

    async def set_alarm_day(self, alarm_id: int, bit: int, active: bool) -> None:
        def edit(alarm):
            if alarm.repeat != protocol.CUSTOM_REPEAT or alarm.custom_days is None:
                raise HomeAssistantError("Select Custom recurrence before editing the days")
            mask = alarm.custom_days | bit if active else alarm.custom_days & ~bit
            if not mask:
                raise HomeAssistantError("Select a replacement day before turning off the last day")
            return {"repeat": protocol.CUSTOM_REPEAT, "custom_days": mask}

        await self._apply("alarms", edit, alarm_id=alarm_id)

    async def set_alarm_volume(self, alarm_id: int, volume: int) -> None:
        if not 0 <= volume <= 100:
            raise HomeAssistantError("Alarm volume must be between 0 and 100")
        await self._apply("alarms", lambda _: {"volume": volume}, alarm_id=alarm_id)

    async def set_alarm_sound(self, alarm_id: int, sound: tuple[int, int]) -> None:
        if sound not in protocol.SOUNDS:
            raise HomeAssistantError("Unknown alarm sound")
        await self._apply("alarms", lambda _: {"sound": sound}, alarm_id=alarm_id)

    async def save_clock_sync(self, settings: ClockSyncSettings, auto: bool) -> None:
        async with self._lock:
            self.bridge.clock_sync = settings if auto else None
            await self.bridge.sync_clock(settings)

    async def radio_action(self, action: str) -> None:
        command = protocol.radio_action(action)
        async with self._lock:
            try:
                protocol.check_ack((await self.bridge.request(command))[0], command)
            except protocol.ProtocolError as exc:
                raise HomeAssistantError(str(exc)) from exc
