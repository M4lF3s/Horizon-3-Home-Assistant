"""Alarm times and native bedtime schedule times."""

from datetime import time

from homeassistant.components.time import TimeEntity

from .entity import AlarmEntity, HorizonEntity, add_alarm_entities
from .protocol import BEDTIME_TIME_TAGS


async def async_setup_entry(hass, entry, async_add_entities):
    add_alarm_entities(entry, async_add_entities, AlarmTime)
    async_add_entities([BedtimeTime(entry.runtime_data, field) for field in BEDTIME_TIME_TAGS])


class AlarmTime(AlarmEntity, TimeEntity):
    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "time", "time")

    @property
    def native_value(self) -> time | None:
        alarm = self.alarm
        return alarm.time if alarm else None

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.set_alarm_time(self.alarm_id, value)


class BedtimeTime(HorizonEntity, TimeEntity):
    def __init__(self, coordinator, field):
        _, slot, edge = field.split("_")
        super().__init__(coordinator, f"display_{field}", f"Bedtime preset {slot} {edge}")
        self.field = field

    @property
    def native_value(self) -> time | None:
        return self.coordinator.section("display").get(self.field)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.set_fields("display", **{self.field: time(value.hour, value.minute)})
