"""Radio actions without optimistic playback state."""

from homeassistant.components.button import ButtonEntity

from .entity import HorizonEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([RadioButton(entry.runtime_data, action) for action in ("play", "stop", "previous", "next")])


class RadioButton(HorizonEntity, ButtonEntity):
    def __init__(self, coordinator, action):
        super().__init__(coordinator, f"radio_{action}", f"Radio {action}")
        self.action = action

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data)

    async def async_press(self):
        await self.coordinator.radio_action(self.action)
