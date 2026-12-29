"""Display brightness and device-defined ambient warmth."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, UnitOfTime

from .entity import AlarmEntity, HorizonEntity, add_alarm_entities
from .protocol import MAX_SUNRISE_MINUTES


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([
        ClockNumber(coordinator, "display", "brightness", "Display brightness"),
        ClockNumber(coordinator, "display", "bedtime_brightness", "Bedtime brightness"),
        ClockNumber(coordinator, "light", "warmth", "Ambient light warmth"),
    ])
    add_alarm_entities(entry, async_add_entities, AlarmVolume, AlarmSunriseLead)


class ClockNumber(HorizonEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, section, field, label):
        super().__init__(coordinator, f"{section}_{field}", label)
        self.section = section
        self.field = field

    @property
    def native_value(self) -> int | None:
        return self.coordinator.section(self.section).get(self.field)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    async def async_set_native_value(self, value: float):
        await self.coordinator.set_fields(self.section, **{self.field: round(value)})


class AlarmVolume(AlarmEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "volume", "volume")

    @property
    def native_value(self) -> int | None:
        return self.alarm.volume if self.alarm else None

    async def async_set_native_value(self, value: float):
        await self.coordinator.set_alarm_volume(self.alarm_id, round(value))


class AlarmSunriseLead(AlarmEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_SUNRISE_MINUTES
    _attr_native_step = 10
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "sunrise_lead", "sunrise lead time")

    def _field_available(self, alarm) -> bool:
        return bool(alarm.light_enabled) and alarm.time is not None

    @property
    def native_value(self) -> int | None:
        return self.alarm.sunrise_lead if self.alarm else None

    async def async_set_native_value(self, value: float):
        await self.coordinator.set_alarm_sunrise_lead(self.alarm_id, round(value))
