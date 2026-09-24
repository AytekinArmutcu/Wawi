"""
`NaN` und `Infinity` sind kein JSON (AUDIT.md #77).

RFC 8259 kennt sie nicht; Pythons `json.loads` nimmt sie trotzdem an, und
Pydantic laesst sie bei `float` durch. Eine Rechnungsposition mit
`{"quantity": NaN, "price_per_1000": Infinity}` wurde gespeichert, und
`document_totals` rechnete damit weiter. Nachgestellt am 2026-09-24: die
Rechnung wurde gespeichert, die Uebersicht zeigte sie mit leerem Bruttobetrag
(Pydantic gibt `NaN` als `null` aus), und ihr PDF endete in einem 500.

Statt an Dutzenden Modellen `allow_inf_nan=False` zu setzen, lehnt diese
ASGI-Middleware sie **vor** jedem Endpunkt ab: jeder JSON-Rumpf wird einmal
streng geparst. Nichts in der Anwendung braucht die Werte; eine fehlende
Zahl ist `null`.

Reine ASGI-Middleware statt `BaseHTTPMiddleware`: der Rumpf wird gepuffert
und dem Endpunkt unveraendert erneut zugestellt. Multipart-Uploads und alles
ohne JSON-Inhaltstyp laufen ungelesen durch.
"""
from __future__ import annotations

import json

#: Groesser werden JSON-Ruempfe in dieser Anwendung nicht (Uploads laufen als
#: multipart). Was darueber liegt, puffert die Middleware nicht, sondern
#: reicht es ungeprueft weiter - die Grenze setzt ohnehin Caddy.
MAX_PRUEFGROESSE = 16 * 1024 * 1024

_METHODEN = {"POST", "PUT", "PATCH"}


class _KeinJson(ValueError):
    pass


def _ablehnen(konstante: str):
    raise _KeinJson(konstante)


def ist_strenges_json(rumpf: bytes) -> str | None:
    """``None``, wenn der Rumpf kein ``NaN``/``Infinity`` enthaelt, sonst das
    gefundene Literal. Anderweitig kaputtes JSON meldet FastAPI selbst."""
    try:
        json.loads(rumpf, parse_constant=_ablehnen)
    except _KeinJson as fund:
        return str(fund)
    except ValueError:
        return None
    return None


class StrengesJson:
    """Lehnt ``NaN``/``Infinity``/``-Infinity`` in JSON-Ruempfen mit 422 ab."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in _METHODEN:
            return await self.app(scope, receive, send)
        kopf = dict(scope.get("headers") or [])
        inhalt = kopf.get(b"content-type", b"").split(b";")[0].strip().lower()
        if inhalt != b"application/json":
            return await self.app(scope, receive, send)

        teile, groesse, mehr = [], 0, True
        nachrichten = []
        while mehr:
            nachricht = await receive()
            nachrichten.append(nachricht)
            if nachricht["type"] != "http.request":
                break
            teil = nachricht.get("body", b"")
            groesse += len(teil)
            teile.append(teil)
            mehr = nachricht.get("more_body", False)
            if groesse > MAX_PRUEFGROESSE:
                break

        if groesse <= MAX_PRUEFGROESSE and not mehr:
            fund = ist_strenges_json(b"".join(teile))
            if fund is not None:
                antwort = json.dumps({
                    "detail": (f"{fund} ist kein gueltiger Zahlenwert - "
                               "fehlende Zahlen bitte als null senden."),
                }).encode("utf-8")
                await send({"type": "http.response.start", "status": 422,
                            "headers": [(b"content-type", b"application/json"),
                                        (b"content-length", str(len(antwort)).encode())]})
                await send({"type": "http.response.body", "body": antwort})
                return

        async def wiedergabe():
            if nachrichten:
                return nachrichten.pop(0)
            return await receive()

        return await self.app(scope, wiedergabe, send)
