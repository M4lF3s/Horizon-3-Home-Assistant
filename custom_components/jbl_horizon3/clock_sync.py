"""Convert a Home Assistant time zone into per-request bridge settings."""

from dataclasses import dataclass
from datetime import datetime
import re
from zoneinfo import ZoneInfo

CONF_AUTO_SYNC_TIME = "auto_sync_time"
CONF_NTP_SERVER = "ntp_server"
CONF_TIME_ZONE = "time_zone"
DEFAULT_NTP_SERVER = "pool.ntp.org"

_DNS_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


def valid_ntp_server(host: str) -> bool:
    """Accept a DNS name or IPv4 address, not a URL or host:port string."""
    return len(host) <= 253 and all(_DNS_LABEL.fullmatch(label) for label in host.split("."))


@dataclass(frozen=True)
class ClockSyncSettings:
    server: str
    zone: ZoneInfo

    def command_suffix(self, now: datetime) -> str:
        """The ESP supplies UTC from SNTP; HA supplies the DST-aware offset."""
        offset = now.astimezone(self.zone).utcoffset()
        assert offset is not None
        return f" {self.server} {int(offset.total_seconds())}"
