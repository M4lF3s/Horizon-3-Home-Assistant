"""Alarm and global clock setting switches."""

from functools import partial

from homeassistant.components.switch import SwitchEntity

from .entity import AlarmEntity, HorizonEntity, add_alarm_entities
from .protocol import CUSTOM_REPEAT, DAYS


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([
        SettingsSwitch(coordinator, "snooze", "Alarm snooze"),
        SettingsSwitch(coordinator, "sleep", "Sleep mode"),
        SettingsSwitch(coordinator, "display", "Bedtime dimming", field="bedtime_enabled"),
    ])
    add_alarm_entities(entry, async_add_entities, AlarmSwitch, AlarmSunriseSwitch,
                       *(partial(AlarmDaySwitch, day=day) for day in DAYS))


class SettingsSwitch(HorizonEntity, SwitchEntity):
    def __init__(self, coordinator, section, label, *, field="enabled"):
        super().__init__(coordinator, section if field == "enabled" else f"{section}_{field}", label)
        self.section = section
        self.field = field

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.section(self.section).get(self.field)

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.set_fields(self.section, **{self.field: True})

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_fields(self.section, **{self.field: False})


class AlarmSwitch(AlarmEntity, SwitchEntity):
    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "enabled", "enabled")

    @property
    def is_on(self) -> bool | None:
        alarm = self.alarm
        return alarm.enabled if alarm else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.set_alarm_enabled(self.alarm_id, True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_alarm_enabled(self.alarm_id, False)


class AlarmSunriseSwitch(AlarmEntity, SwitchEntity):
    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "light_enabled", "sunrise")

    @property
    def is_on(self) -> bool | None:
        return self.alarm.light_enabled if self.alarm else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.set_alarm_sunrise(self.alarm_id, True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_alarm_sunrise(self.alarm_id, False)


class AlarmDaySwitch(AlarmEntity, SwitchEntity):
    def __init__(self, coordinator, alarm_id, *, day):
        super().__init__(coordinator, alarm_id, f"custom_{day.lower()}", f"custom {day}")
        self.bit = DAYS[day]

    def _field_available(self, alarm) -> bool:
        return alarm.repeat == CUSTOM_REPEAT and alarm.custom_days is not None

    @property
    def is_on(self) -> bool | None:
        alarm = self.alarm
        if alarm is not None and alarm.custom_days is not None:
            return bool(alarm.custom_days & self.bit)
        return None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.set_alarm_day(self.alarm_id, self.bit, True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_alarm_day(self.alarm_id, self.bit, False)
