"""Clock display format and alarm recurrence and sound."""

from homeassistant.components.select import SelectEntity

from .entity import AlarmEntity, HorizonEntity, add_alarm_entities
from .protocol import BEDTIME_PRESETS, REPEATS, SOUNDS

FORMATS = {1: "12-hour", 2: "24-hour"}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities([ClockFormat(coordinator), BedtimePreset(coordinator)])
    add_alarm_entities(entry, async_add_entities, AlarmRepeat, AlarmSound)


class ClockFormat(HorizonEntity, SelectEntity):
    _attr_options = list(FORMATS.values())

    def __init__(self, coordinator):
        super().__init__(coordinator, "clock_format", "Clock format")

    @property
    def current_option(self) -> str | None:
        return FORMATS.get(self.coordinator.section("display").get("format"))

    @property
    def available(self) -> bool:
        return super().available and self.current_option is not None

    async def async_select_option(self, option: str):
        value = next(value for value, label in FORMATS.items() if label == option)
        await self.coordinator.set_fields("display", format=value)


class BedtimePreset(HorizonEntity, SelectEntity):
    def __init__(self, coordinator):
        super().__init__(coordinator, "display_bedtime_preset", "Active bedtime preset")

    @property
    def options(self) -> list[str]:
        display = self.coordinator.section("display")
        return [label for slot, label in enumerate(BEDTIME_PRESETS.values(), 1)
                if all(display.get(f"bedtime_{slot}_{edge}") is not None for edge in ("start", "end"))]

    @property
    def current_option(self) -> str | None:
        value = self.coordinator.section("display").get("bedtime_preset")
        label = BEDTIME_PRESETS.get(value)
        return label if label in self.options else None

    @property
    def available(self) -> bool:
        return (super().available and bool(self.options) and
                self.coordinator.section("display").get("bedtime_preset") is not None)

    async def async_select_option(self, option: str):
        value = next(value for value, label in BEDTIME_PRESETS.items() if label == option)
        await self.coordinator.set_fields("display", bedtime_preset=value)


class AlarmRepeat(AlarmEntity, SelectEntity):
    _attr_options = list(REPEATS.values())

    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "repeat", "recurrence")

    @property
    def current_option(self) -> str | None:
        return REPEATS.get(self.alarm.repeat) if self.alarm else None

    async def async_select_option(self, option: str):
        value = next(value for value, label in REPEATS.items() if label == option)
        await self.coordinator.set_alarm_repeat(self.alarm_id, value)


class AlarmSound(AlarmEntity, SelectEntity):
    _attr_options = list(SOUNDS.values())

    def __init__(self, coordinator, alarm_id):
        super().__init__(coordinator, alarm_id, "sound", "sound")

    @property
    def current_option(self) -> str | None:
        return SOUNDS.get(self.alarm.sound) if self.alarm else None

    async def async_select_option(self, option: str):
        value = next(value for value, label in SOUNDS.items() if label == option)
        await self.coordinator.set_alarm_sound(self.alarm_id, value)
