"""Horizon 3 GATT frames. No Home Assistant or MQTT dependencies."""

from dataclasses import dataclass
from datetime import time


class ProtocolError(ValueError):
    """The clock returned a malformed reply or declined a command."""


def frame(opcode: int, payload: bytes = b"") -> bytes:
    return bytes((0xAA, opcode, len(payload))) + payload


def unframe(data: bytes, opcode: int) -> bytes:
    if len(data) < 3 or data[:2] != bytes((0xAA, opcode)):
        raise ProtocolError(f"Expected a {opcode:02X} frame")
    if data[2] == len(data) - 3:
        return data[3:]
    if len(data) > 255 and any(
        int.from_bytes(data[2:4], order) == len(data) - 4 for order in ("little", "big")
    ):
        return data[4:]
    raise ProtocolError("Frame length does not match the notification")


def tlv(tag: int, value: bytes) -> bytes:
    return bytes((tag, len(value))) + value


def read_tlvs(data: bytes) -> dict[int, bytes]:
    fields: dict[int, bytes] = {}
    while data:
        if len(data) < 2 or len(data) < 2 + data[1]:
            raise ProtocolError("Truncated TLV")
        tag, size = data[:2]
        fields[tag] = data[2 : 2 + size]
        data = data[2 + size :]
    return fields


def _byte(fields: dict[int, bytes], tag: int, max_value: int = 255) -> int | None:
    field = fields.get(tag)
    if field is None:
        return None
    if len(field) != 1 or field[0] > max_value:
        raise ProtocolError(f"Invalid byte field {tag:02X}")
    return field[0]


def _flag(fields: dict[int, bytes], tag: int) -> bool | None:
    value = _byte(fields, tag, 1)
    return None if value is None else bool(value)


def _time(fields: dict[int, bytes], tag: int, size: int = 3) -> time | None:
    value = fields.get(tag)
    if value is None:
        return None
    try:
        if len(value) != size:
            raise ValueError
        return time(*value)
    except ValueError as exc:
        raise ProtocolError(f"Invalid clock time in field {tag:02X}") from exc


@dataclass(frozen=True)
class Alarm:
    id: int
    enabled: bool | None
    time: time | None
    repeat: int | None
    light_start: time | None
    custom_days: int | None = None
    sunrise: bool | None = None
    light_enabled: bool | None = None
    volume: int | None = None
    sound: tuple[int, int] | None = None

    @property
    def sunrise_lead(self) -> int | None:
        if self.time is None or self.light_start is None:
            return None
        minutes = (_minutes(self.time) - _minutes(self.light_start)) % 1440
        return minutes if minutes <= MAX_SUNRISE_MINUTES else None


READS = {
    "alarms": frame(0x78, b"\x00"),
    "snooze": frame(0x78, b"\x02"),
    "light": frame(0x7A),
    "display": frame(0x86),
    "sleep": frame(0x8A),
}
CUSTOM_REPEAT = 0xC1
REPEATS = {1: "Every day", 2: "Once", 3: "Weekdays", 4: "Weekends", CUSTOM_REPEAT: "Custom"}
DAYS = {name: 1 << (index % 7) for index, name in enumerate(
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"), 1
)}
REPEAT_MASKS = {1: 0x7F, 3: 0x3E, 4: 0x41}
SOUNDS = {(2, index): name for index, name in enumerate(
    ("Daybreak", "Sunbeam", "Soft Chimes", "Forest", "Buzzer"), 1
)} | {(1, index): f"Radio preset {index}" for index in range(1, 6)}
MAX_SUNRISE_MINUTES = 60
DEFAULT_SUNRISE_MINUTES = 30
BEDTIME_PRESETS = {1: "Preset 1", 2: "Preset 2", 4: "Preset 3"}
BEDTIME_TIME_TAGS = {
    f"bedtime_{slot}_{edge}": tag
    for slot, start in enumerate((0x83, 0x90, 0x92), 1)
    for edge, tag in (("start", start), ("end", start + 1))
}


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def sunrise_start(alarm_time: time, minutes_before: int) -> time:
    if not 0 <= minutes_before <= MAX_SUNRISE_MINUTES:
        raise ValueError("Invalid sunrise lead time")
    return time(*divmod((_minutes(alarm_time) - minutes_before) % 1440, 60))


def alarm_volume(requested: int) -> tuple[int, int]:
    """Return the write byte and its expected percent on 26.42.5 readback."""
    if not 0 <= requested <= 100:
        raise ValueError("Invalid alarm volume")
    level = (requested * 32 + 50) // 100
    # A literal zero takes a special path (level 1); a nonzero byte below 3 selects level 0.
    return max(1, level * 3), level * 100 // 32


def parse_alarms(frames: list[bytes]) -> dict[int, Alarm]:
    if not frames:
        raise ProtocolError("No alarm-list frames")
    alarms: dict[int, Alarm] = {}
    for data in frames:
        payload = unframe(data, 0x79)
        if not payload or payload[0] != 0:
            raise ProtocolError("Not an alarm list")
        rest = payload[1:]
        while rest:
            count, rest = rest[0], rest[1:]
            if count == 0 and not rest:
                break
            if count == 0 or len(rest) < count:
                raise ProtocolError("Invalid alarm record length")
            fields = read_tlvs(rest[:count])
            rest = rest[count:]
            id_bytes = fields.get(0x72, b"")
            if len(id_bytes) != 2:
                raise ProtocolError("Alarm record has no two-byte ID")
            alarm_id = int.from_bytes(id_bytes, "little")
            sound = fields.get(0x7A)
            if sound is not None and len(sound) != 2:
                raise ProtocolError("Invalid alarm sound field")
            alarms[alarm_id] = Alarm(
                alarm_id, _flag(fields, 0x78), _time(fields, 0x76),
                _byte(fields, 0x74), _time(fields, 0x7C), _byte(fields, 0x75, 0x7F),
                _flag(fields, 0x77), _flag(fields, 0x7D), _byte(fields, 0x79, 100),
                (sound[0], sound[1]) if sound is not None else None,
            )
    return alarms


def parse_settings(section: str, data: bytes) -> dict[str, int | bool | time | None]:
    if section == "snooze":
        payload = unframe(data, 0x79)
        if len(payload) < 2 or payload[0] != 2 or payload[1] != len(payload) - 2:
            raise ProtocolError("Invalid global alarm settings")
        return {"enabled": _flag(read_tlvs(payload[2:]), 0x7E)}
    if section == "light":
        fields = read_tlvs(unframe(data, 0x7B))
        return {"enabled": _flag(fields, 0x71), "brightness": _byte(fields, 0x72, 100),
                "warmth": _byte(fields, 0x73, 100)}
    if section == "display":
        fields = read_tlvs(unframe(data, 0x87))
        clock_format = _byte(fields, 0x89)
        bedtime_preset = _byte(fields, 0x94)
        settings: dict[str, int | bool | time | None] = {
            "brightness": _byte(fields, 0x81, 100),
            "format": clock_format if clock_format in (1, 2) else None,
            "bedtime_enabled": _flag(fields, 0x82),
            "bedtime_brightness": _byte(fields, 0x85, 100),
            "bedtime_preset": bedtime_preset if bedtime_preset in BEDTIME_PRESETS else None,
        }
        for field, tag in BEDTIME_TIME_TAGS.items():
            try:
                settings[field] = _time(fields, tag, size=2)
            except ProtocolError:
                # An unset or malformed optional preset must not hide normal display controls.
                settings[field] = None
        return settings
    if section == "sleep":
        fields = read_tlvs(unframe(data, 0x8B))
        return {"enabled": _flag(fields, 0x71)}
    raise ValueError(f"Unknown section: {section}")


def check_ack(data: bytes, command: bytes) -> None:
    payload = unframe(data, 0)
    if len(payload) < 2 or payload[0] != command[1]:
        raise ProtocolError("Acknowledgement does not match the command")
    if payload[1]:
        raise ProtocolError(f"Clock rejected opcode {command[1]:02X}: status {payload[1]:02X}")


def alarm_enabled(alarm_id: int, enabled: bool) -> bytes:
    return frame(0x89, b"\x71\x01\xC2" + tlv(0x78, bytes((int(enabled),)))
                 + tlv(0x72, alarm_id.to_bytes(2, "little")))


AlarmValue = int | bool | time | tuple[int, int]


def alarm_update(alarm_id: int, **fields: AlarmValue) -> bytes:
    """Serialize partial alarm edits; preserve fields not explicitly sent."""
    if not fields:
        raise ValueError("An alarm edit must include at least one field")
    payload = b"\x71\x01\xC2" + tlv(0x72, alarm_id.to_bytes(2, "little"))
    for key, tag in (("repeat", 0x74), ("custom_days", 0x75), ("time", 0x76), ("sunrise", 0x77),
                     ("volume", 0x79), ("sound", 0x7A), ("light_start", 0x7C), ("light_enabled", 0x7D)):
        if key not in fields:
            continue
        value = fields.pop(key)
        if isinstance(value, time):
            data = bytes((value.hour, value.minute, value.second))
        elif isinstance(value, tuple):
            data = bytes(value)
        else:
            data = bytes((value,))
        payload += tlv(tag, data)
    if fields:
        raise ValueError(f"Unknown alarm fields: {', '.join(fields)}")
    return frame(0x89, payload)


def alarm_time(alarm_id: int, value: time) -> bytes:
    return alarm_update(alarm_id, time=value)


def setting(section: str, field: str, value: int | bool | time) -> bytes:
    if section == "display" and field in BEDTIME_TIME_TAGS:
        if not isinstance(value, time) or value.second or value.microsecond:
            raise ValueError("Bedtime requires a local hour and minute")
        return frame(0x88, tlv(BEDTIME_TIME_TAGS[field], bytes((value.hour, value.minute))))
    if section == "display" and field == "bedtime_preset" and value not in BEDTIME_PRESETS:
        raise ValueError(f"Invalid bedtime preset: {value!r}")
    opcode, tag, minimum, maximum = {
        ("snooze", "enabled"): (0x89, 0x7E, 0, 1),
        ("light", "enabled"): (0x80, 0x71, 0, 1),
        ("light", "brightness"): (0x80, 0x72, 0, 100),
        ("light", "warmth"): (0x80, 0x73, 0, 100),
        ("display", "brightness"): (0x88, 0x81, 0, 100),
        ("display", "format"): (0x88, 0x89, 1, 2),
        ("display", "bedtime_enabled"): (0x88, 0x82, 0, 1),
        ("display", "bedtime_brightness"): (0x88, 0x85, 0, 100),
        ("display", "bedtime_preset"): (0x88, 0x94, 1, 4),
        ("sleep", "enabled"): (0x8C, 0x71, 0, 1),
    }[(section, field)]
    if not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"Invalid {section} {field}: {value!r}")
    return frame(opcode, (b"\x71\x01\xC6" if section == "snooze" else b"") + tlv(tag, bytes((value,))))


def radio_action(action: str) -> bytes:
    value = {"play": 0xC7, "stop": 0xC8, "previous": 0xCA, "next": 0xCB}[action]
    return frame(0x77, tlv(0x71, bytes((value,))))
