"""Trusted event networks (#157): the venue wifi puts almost everyone behind one public IP.

Requests from a trusted network get a much higher per-IP login limit and short blocks
(30 s doubling to 2 minutes), plus a per-device key (`X-Device-Id`, client-controlled, so only honoured inside a trusted
network). Sources: `GTMLAB_TRUSTED_NETWORKS` (comma-separated CIDRs) and the `trusted_network`
table, which the organizer edits in the Cuentas tab.
"""

import ipaddress
import logging
import re
from typing import Any

log = logging.getLogger(__name__)

type Net = ipaddress.IPv4Network | ipaddress.IPv6Network

_DEVICE = re.compile(r"[A-Za-z0-9_-]{8,64}")


MIN_PREFIX = {4: 24, 6: 48}  # broader ranges would let almost anyone into the loose limits


def parse_cidr(text: str) -> Net:
    net = ipaddress.ip_network(text.strip(), strict=False)
    if net.prefixlen < MIN_PREFIX[net.version]:
        raise ValueError(
            f"{net} is too broad for a trusted network: IPv4 must be /24 or narrower,"
            " IPv6 /48 or narrower"
        )
    return net


def parse_env(value: str) -> list[Net]:
    out: list[Net] = []
    for part in value.split(","):
        if part.strip():
            try:
                out.append(parse_cidr(part))
            except ValueError as e:
                log.error("ignoring GTMLAB_TRUSTED_NETWORKS entry %r: %s", part, e)
    return out


def mine(ip: str) -> Net:
    """The network to remember for a viewer: /32 for IPv4, the /64 for IPv6."""
    addr = ipaddress.ip_address(ip)
    return ipaddress.ip_network(f"{addr}/{32 if addr.version == 4 else 64}", strict=False)


def contains(nets: list[Net], ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr.version == n.version and addr in n for n in nets)


def device_id(raw: str | None) -> str | None:
    return raw if raw and _DEVICE.fullmatch(raw) else None


async def load(app: Any) -> None:
    """(Re)build `app.state.trusted_nets` from the env setting and the table."""
    nets = parse_env(app.state.settings.trusted_networks)
    async with app.state.pool.connection() as conn:
        rows = await (await conn.execute("select cidr from trusted_network")).fetchall()
    for r in rows:
        try:
            nets.append(parse_cidr(r["cidr"]))
        except ValueError as e:
            log.error("ignoring trusted_network %r: %s", r["cidr"], e)
    app.state.trusted_nets = nets
