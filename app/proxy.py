"""Trust a reverse proxy's forwarded headers, only when `web.proxy.trust_forwarded` is on (the hosted demo).

Off by default: the app then uses the address that really connected, and never reads X-Forwarded-For or
X-Forwarded-Proto (the plain entry point also tells uvicorn not to). On Render, the proxy is the only way
in, so the app can believe what the proxy adds, and only that:

- The client address is one entry of `client_address_header`, counted from the right
  (`client_address_from_right`, 1 by default). A proxy appends the address it saw to the right of whatever
  arrived, so entries to the left can have been written by the client itself. Taking the entry from the
  right means a client cannot pick its own address: it cannot dodge the per-address sign-in limit, and it
  cannot spend someone else's.
- The scheme is the rightmost value of X-Forwarded-Proto, and only "https" or "http" are believed. The
  session cookie is Secure on the host in any case (`web.cookie_secure: true` in config/hosted.yaml).

A header that is missing, too short, or not an IP address leaves the connecting address as it is.
"""

from __future__ import annotations

import ipaddress

from .config_loader import ProxySettings


def client_address(header: str | None, from_right: int) -> str | None:
    """The address `from_right` entries from the right of a forwarded header, or None if there is no valid one."""
    if not header:
        return None
    entries = [e.strip() for e in header.split(",") if e.strip()]
    if len(entries) < from_right:
        return None
    candidate = entries[-from_right]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


class TrustedProxy:
    """ASGI middleware: set the request's client address and scheme from the trusted proxy's headers."""

    def __init__(self, app, settings: ProxySettings) -> None:
        self.app = app
        self.header = settings.client_address_header.lower().encode("latin-1")
        self.from_right = settings.client_address_from_right

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] in ("http", "websocket"):
            headers: dict[str, str] = {}
            for key, value in scope.get("headers", []):  # repeated headers are joined, in order, as one list
                name, text = key.decode("latin-1").lower(), value.decode("latin-1")
                headers[name] = f"{headers[name]},{text}" if name in headers else text
            address = client_address(headers.get(self.header.decode("latin-1")), self.from_right)
            proto = (headers.get("x-forwarded-proto") or "").split(",")[-1].strip().lower()
            scope = dict(scope)
            if address:
                scope["client"] = (address, 0)
            if proto in ("http", "https"):
                scope["scheme"] = proto if scope["type"] == "http" else ("wss" if proto == "https" else "ws")
        await self.app(scope, receive, send)
