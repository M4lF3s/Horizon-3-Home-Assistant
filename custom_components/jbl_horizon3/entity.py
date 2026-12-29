"""Shared entities and dynamic alarm discovery."""

from collections.abc import Callable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import HorizonEntry
from .const import DOMAIN
from .coordinator import HorizonCoordinator
from .protocol import CUSTOM_REPEAT, DAYS, REPEATS, Alarm


class HorizonEntity(CoordinatorEntity[HorizonCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: HorizonCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.bridge_id}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.bridge_id)},
                                            manufacturer="JBL", model="Horizon 3",
                                            name=f"Horizon 3 ({coordinator.bridge_id})")

    @property
    def available(self) -> bool:
        return self.coordinator.bridge.online and super().available


class AlarmEntity(HorizonEntity):
    def __init__(self, coordinator: HorizonCoordinator, alarm_id: int, field: str, label: str) -> None:
        super().__init__(coordinator, f"alarm_{alarm_id:04x}_{field}", f"Alarm {alarm_id:04X} {label}")
        self.alarm_id = alarm_id
        self.field = field

    @property
    def alarm(self) -> Alarm | None:
        return self.coordinator.section("alarms").get(self.alarm_id)

    @property
    def available(self) -> bool:
        alarm = self.alarm
        return super().available and alarm is not None and self._field_available(alarm)

    def _field_available(self, alarm: Alarm) -> bool:
        return getattr(alarm, self.field) is not None

    @property
    def extra_state_attributes(self) -> dict:
        alarm = self.alarm
        result = {"alarm_id": f"{self.alarm_id:04X}"}
        if alarm and alarm.repeat in REPEATS:
            result["repeat"] = REPEATS[alarm.repeat]
            if alarm.repeat == CUSTOM_REPEAT and alarm.custom_days is not None:
                result["custom_days"] = [name for name, bit in DAYS.items() if alarm.custom_days & bit]
        if alarm and alarm.light_start is not None:
            result["light_start"] = alarm.light_start.isoformat()
        return result


def add_alarm_entities(entry: HorizonEntry, add_entities: AddEntitiesCallback,
                       *factories: Callable[[HorizonCoordinator, int], AlarmEntity]) -> None:
    coordinator = entry.runtime_data
    seen: set[int] = set()

    @callback
    def discover() -> None:
        new = set(coordinator.section("alarms")) - seen
        if new:
            seen.update(new)
            add_entities([factory(coordinator, alarm_id) for alarm_id in sorted(new) for factory in factories])

    entry.async_on_unload(coordinator.async_add_listener(discover))
    discover()
