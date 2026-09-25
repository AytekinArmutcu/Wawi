"""
Sicherheits-Header als zweite Lage hinter Caddy (AUDIT.md #108).

Alle Sicherheits-Header setzte allein Caddy (`deploy/Caddyfile`). Der
Dev-Stack und jeder Betrieb ohne Caddy liefen ohne `nosniff`, ohne
Framing-Schutz und ohne Inhaltsregeln - ausgerechnet dort, wo Downloads,
PDFs und die Selbstauskunft direkt vom Backend kommen.

Die Werte sind **dieselben wie im Caddyfile**; `tests/test_sicherheits_header.py`
haelt Caddy, diese Datei und `frontend/nginx.conf` gegeneinander. Hinter
Caddy aendert sich nichts: der `header`-Block dort wird nach der Antwort des
Backends angewandt (er enthaelt ein `-Server`) und ersetzt die Werte.

Ein Header, den ein Endpunkt schon selbst setzt, bleibt unangetastet.
"""
from __future__ import annotations

#: Inhaltsregeln wie in `deploy/Caddyfile` - Begruendung je Direktive dort.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
    "frame-src 'self' blob:; form-action 'self'; base-uri 'self'; "
    "frame-ancestors 'self'; object-src 'none'"
)

SICHERHEITS_HEADER = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "SAMEORIGIN",
    "referrer-policy": "strict-origin-when-cross-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "content-security-policy": CONTENT_SECURITY_POLICY,
}


class SicherheitsHeader:
    """Reine ASGI-Middleware: haengt die Header an jede HTTP-Antwort."""

    def __init__(self, app):
        self.app = app
        self._header = [(k.encode("latin-1"), v.encode("latin-1"))
                        for k, v in SICHERHEITS_HEADER.items()]

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def senden(nachricht):
            if nachricht["type"] == "http.response.start":
                vorhanden = {name.lower() for name, _ in nachricht.get("headers", [])}
                zusatz = [(k, v) for k, v in self._header if k not in vorhanden]
                if zusatz:
                    nachricht = {**nachricht,
                                 "headers": list(nachricht.get("headers", [])) + zusatz}
            await send(nachricht)

        await self.app(scope, receive, senden)
