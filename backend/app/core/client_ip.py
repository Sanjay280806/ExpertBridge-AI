"""The address of the person behind a request (slice 6.11).

Requests reach the API through the website's server (and in production also through Caddy), so
the direct peer is a proxy. Only when that peer is a trusted proxy is `X-Forwarded-For` read, from
the right, skipping further trusted proxies: the first address that is not one is the client. A
client cannot choose its own address this way, because anything it puts in the header is to the
left of what the trusted proxies add.
"""

from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network

from fastapi import Request

from app.core.config import get_settings


@lru_cache
def _trusted(spec: str) -> tuple[IPv4Network | IPv6Network, ...]:
    return tuple(ip_network(part.strip(), strict=False) for part in spec.split(",") if part.strip())


def _is_trusted(address: str, networks: tuple) -> bool:
    try:
        ip = ip_address(address)
    except ValueError:
        return False
    return any(ip in network for network in networks)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    networks = _trusted(get_settings().trusted_proxies)
    if not networks or not _is_trusted(peer, networks):
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    for address in reversed([part.strip() for part in forwarded.split(",") if part.strip()]):
        if not _is_trusted(address, networks):
            return address
    return peer
