"""Ambient light on/off and brightness."""

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity

from .entity import HorizonEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([AmbientLight(entry.runtime_data)])


class AmbientLight(HorizonEntity, LightEntity):
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_color_mode = ColorMode.BRIGHTNESS

    def __init__(self, coordinator):
        super().__init__(coordinator, "ambient_light", "Ambient light")

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.section("light").get("enabled")

    @property
    def brightness(self) -> int | None:
        percent = self.coordinator.section("light").get("brightness")
        return None if percent is None else round(percent * 255 / 100)

    @property
    def available(self) -> bool:
        return super().available and self.is_on is not None

    async def async_turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS not in kwargs:
            await self.coordinator.set_fields("light", enabled=True)
        elif kwargs[ATTR_BRIGHTNESS] == 0:
            await self.async_turn_off()
        else:
            percent = max(1, round(kwargs[ATTR_BRIGHTNESS] * 100 / 255))
            await self.coordinator.set_fields("light", brightness=percent, enabled=True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.set_fields("light", enabled=False)
