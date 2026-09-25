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

**Laengengrenzen** (seit 2026-09-25, AUDIT.md #92). Kein Feld der Anwendung
hatte eine; unterhalb der 16 MB eines MongoDB-Dokuments wurde alles
gespeichert - eine 12 MB grosse Notiz, beliebig tief verschachtelte
Template-Werte. Die Uebersichten lesen ohne Feldauswahl, das PDF rendert die
Notiz im einzigen Arbeitsprozess: ein einzelner Beleg haelt alle Nutzer auf.
Weil der Rumpf hier ohnehin einmal geparst wird, gilt fuer **jeden**
JSON-Rumpf, auch fuer die vielen Endpunkte mit freiem ``dict``, an denen ein
``max_length`` im Modell nie ankaeme:

* ein Text hoechstens :data:`MAX_TEXT` Zeichen,
* hoechstens :data:`MAX_TIEFE` Ebenen Verschachtelung.

Ausgenommen sind die Schluessel in :data:`DATEI_FELDER`: dort steht eine Datei
als Base64, und dafuer gelten eigene, engere Grenzen (Logo 2 MB, Anlagen
10 MB, Kundendateien 25 MB, Mailanhang in ``mail_guard``).
"""
from __future__ import annotations

import json

#: Groesser werden JSON-Ruempfe in dieser Anwendung nicht (Uploads laufen als
#: multipart). Was darueber liegt, puffert die Middleware nicht, sondern
#: reicht es ungeprueft weiter - die Grenze setzt ohnehin Caddy.
MAX_PRUEFGROESSE = 16 * 1024 * 1024

_METHODEN = {"POST", "PUT", "PATCH"}

#: Laengster Text in einem Rumpf. Eine Notiz, ein Mailtext, ein Laufzettel
#: kommen nicht in die Naehe; eine Zeichenkette darueber ist ein Fehler oder
#: Absicht.
MAX_TEXT = 20_000

#: Tiefste Verschachtelung. Belege mit Positionen, Varianten, Template-Werten
#: und deren Kind-Feldern kommen auf gut zehn Ebenen.
MAX_TIEFE = 32

#: Schluessel, unter denen eine **Datei** als Base64 steht - `file_data`
#: (Kundendateien, E-Mail-Anlagen, alte Positionsanhaenge), `data` (deren
#: frueher Name), `logo_data` (Firmenlogo), `content` (einmaliger Mailanhang).
DATEI_FELDER = frozenset({"file_data", "data", "logo_data", "content"})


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


def _zahl(n: int) -> str:
    """20000 -> „20.000"."""
    return f"{n:,}".replace(",", ".")


def _zu_gross(wert, pfad: str, tiefe: int) -> str | None:
    """Die erste Verletzung von :data:`MAX_TEXT`/:data:`MAX_TIEFE` als Text."""
    if tiefe > MAX_TIEFE:
        return (f"Die Daten sind zu tief verschachtelt (mehr als {MAX_TIEFE} "
                f"Ebenen, bei „{pfad or 'Wurzel'}“).")
    if isinstance(wert, str):
        if len(wert) > MAX_TEXT:
            return (f"Das Feld „{pfad or 'Wurzel'}“ ist zu lang ({_zahl(len(wert))} Zeichen, "
                    f"erlaubt sind {_zahl(MAX_TEXT)}).")
        return None
    if isinstance(wert, dict):
        for schluessel, inhalt in wert.items():
            if schluessel in DATEI_FELDER and isinstance(inhalt, str):
                continue
            fund = _zu_gross(inhalt, f"{pfad}.{schluessel}" if pfad else str(schluessel),
                             tiefe + 1)
            if fund:
                return fund
    elif isinstance(wert, list):
        for nummer, inhalt in enumerate(wert):
            fund = _zu_gross(inhalt, f"{pfad}.{nummer}" if pfad else str(nummer), tiefe + 1)
            if fund:
                return fund
    return None


def rumpf_fehler(rumpf: bytes) -> str | None:
    """Die Absage fuer einen JSON-Rumpf, oder ``None``, wenn er passt.

    Prueft ``NaN``/``Infinity`` (AUDIT.md #77) sowie Laenge und Tiefe
    (AUDIT.md #92). Anderweitig kaputtes JSON meldet FastAPI selbst.
    """
    try:
        daten = json.loads(rumpf, parse_constant=_ablehnen)
    except _KeinJson as fund:
        return (f"{fund} ist kein gueltiger Zahlenwert - "
                "fehlende Zahlen bitte als null senden.")
    except RecursionError:
        return f"Die Daten sind zu tief verschachtelt (mehr als {MAX_TIEFE} Ebenen)."
    except ValueError:
        return None
    return _zu_gross(daten, "", 0)


class StrengesJson:
    """Lehnt ``NaN``/``Infinity``/``-Infinity``, zu lange Texte und zu tiefe
    Verschachtelung in JSON-Ruempfen mit 422 ab."""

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
            fund = rumpf_fehler(b"".join(teile))
            if fund is not None:
                antwort = json.dumps({"detail": fund}).encode("utf-8")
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
