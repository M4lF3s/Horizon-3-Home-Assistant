"""Request/response transport over Home Assistant's MQTT connection."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import re
from uuid import uuid4

from homeassistant.components import mqtt
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .clock_sync import ClockSyncSettings

_LOGGER = logging.getLogger(__name__)
_STATUS = re.compile(r"v([123]) ([0-9a-f]{16})")
_HEX_FRAME = re.compile(r"(?:[0-9a-fA-F]{2}){3,512}")


class BridgeError(HomeAssistantError):
    """The bridge or clock could not complete a command."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"Horizon 3: {code.replace('_', ' ')}")


@dataclass
class _Exchange:
    session: str
    id: str
    done: asyncio.Future[str]
    frames: list[bytes] = field(default_factory=list)


class Bridge:
    """One outstanding, correlated GATT transaction on one bridge."""

    def __init__(self, hass: HomeAssistant, bridge_id: str,
                 clock_sync: ClockSyncSettings | None = None) -> None:
        self.hass = hass
        self.topic = f"horizon3/{bridge_id}"
        self.session: str | None = None
        self.clock_sync = clock_sync
        self._protocol_version = 0
        self._warned_legacy = False
        self.state_changed: Callable[[], None] | None = None
        self._subscriptions: list[Callable[[], None]] = []
        self._pending: _Exchange | None = None

    @property
    def online(self) -> bool:
        return self.session is not None

    async def async_start(self) -> None:
        try:
            self._subscriptions.append(await mqtt.async_subscribe(
                self.hass, f"{self.topic}/reply", self._on_reply
            ))
            self._subscriptions.append(mqtt.async_subscribe_connection_status(
                self.hass, self._on_connection
            ))
            self._subscriptions.append(await mqtt.async_subscribe(
                self.hass, f"{self.topic}/status", self._on_status, qos=1
            ))
        except BaseException:
            self.close()
            raise

    @callback
    def close(self) -> None:
        self.state_changed = None
        self._set_session(None)
        for unsubscribe in self._subscriptions:
            unsubscribe()
        self._subscriptions.clear()

    @callback
    def _set_session(self, session: str | None, version: int = 0) -> None:
        self._protocol_version = version
        if self.session == session:
            return
        self.session = session
        if self._pending and not self._pending.done.done():
            self._pending.done.set_result("session_changed" if session else "bridge_offline")
        if self.state_changed is not None:
            self.state_changed()

    @callback
    def _on_connection(self, connected: bool) -> None:
        if not connected:
            self._set_session(None)

    @callback
    def _on_status(self, message: mqtt.ReceiveMessage) -> None:
        payload = message.payload
        if payload == "offline":
            self._set_session(None)
        elif isinstance(payload, str) and (match := _STATUS.fullmatch(payload)):
            version = int(match[1])
            if version == 1 and self.clock_sync and not self._warned_legacy:
                _LOGGER.warning("Auto-update time requires updated ESP32 firmware for %s", self.topic)
                self._warned_legacy = True
            self._set_session(match[2], version)

    @callback
    def _on_reply(self, message: mqtt.ReceiveMessage) -> None:
        pending = self._pending
        if pending is None or pending.done.done() or message.retain or not isinstance(message.payload, str):
            return
        parts = message.payload.split(" ", 3)
        if len(parts) < 3 or parts[:2] != [pending.session, pending.id]:
            return
        if parts[2:] == ["ok"]:
            pending.done.set_result("ok")
        elif len(parts) == 4 and parts[2] == "error" and re.fullmatch(r"[a-z_]{1,48}", parts[3]):
            pending.done.set_result(parts[3])
        elif len(parts) == 4 and parts[2] == "frame" and _HEX_FRAME.fullmatch(parts[3]):
            if len(pending.frames) < 24:
                pending.frames.append(bytes.fromhex(parts[3]))
            else:
                pending.done.set_result("too_many_frames")

    async def request(self, data: bytes) -> list[bytes]:
        settings = self.clock_sync if self._protocol_version >= 2 else None
        return await self._request(data.hex().upper(), settings)

    async def sync_clock(self, settings: ClockSyncSettings) -> None:
        if self.session is None:
            raise BridgeError("bridge_offline")
        if self._protocol_version < 3:
            raise BridgeError("time_sync_requires_bridge_firmware_update")
        await self._request("SYNC", settings, require_frame=False)

    async def _request(self, command: str, sync: ClockSyncSettings | None,
                       *, require_frame: bool = True) -> list[bytes]:
        if self.session is None:
            raise BridgeError("bridge_offline")
        if self._pending is not None:
            raise BridgeError("bridge_busy")
        pending = _Exchange(self.session, uuid4().hex[:16], self.hass.loop.create_future())
        self._pending = pending
        try:
            message = f"{pending.session} {pending.id} {command}"
            if sync:
                message += sync.command_suffix(datetime.now(timezone.utc))
            async with asyncio.timeout(30):
                await mqtt.async_publish(self.hass, f"{self.topic}/command", message,
                                         qos=1, retain=False)
                status = await pending.done
        except TimeoutError as exc:
            raise BridgeError("bridge_timeout") from exc
        finally:
            self._pending = None
            pending.done.cancel()
        if status != "ok":
            raise BridgeError(status)
        if require_frame and not pending.frames:
            raise BridgeError("missing_clock_reply")
        return pending.frames
