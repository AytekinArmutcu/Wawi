"""
Alle Routen der App als flache Liste - fuer die Sucher-Tests.

**Warum es diesen Helfer gibt (AUDIT.md #96).** Bis FastAPI 0.110 loeste
`include_router` jeden eingebundenen Router in einzelne `APIRoute`-Objekte
auf, und `app.routes` enthielt alle 332 Endpunkte samt der beim Einbinden
gesetzten Abhaengigkeiten (der Modul-Waechter `_dep`). Seit dem Wechsel auf
FastAPI 0.141 / Starlette 1.7 bleibt der Router verschachtelt:
`app.routes` enthaelt dann nur noch sechs Eintraege, darunter einen
`_IncludedRouter`.

Mehrere Sucher liefen ueber `app.routes` - und wurden damit **still
wirkungslos**: `test_jede_api_route_ist_geschuetzt` pruefte null Routen und
war gruen. Ein Test, der nichts mehr findet, ist gefaehrlicher als einer, der
rot wird.

`fastapi.routing.iter_route_contexts` ist der oeffentliche Weg, die
verschachtelten Router wieder flach aufzuloesen. Jeder Eintrag bietet `path`,
`methods`, `endpoint` und `dependant` - wie frueher die `APIRoute`, und der
`dependant` enthaelt die beim Einbinden gesetzten Abhaengigkeiten.

`MINDESTANZAHL` haelt fest, dass die Liste nicht wieder leerlaeuft: faellt
die Zahl unter diesen Wert, hat sich die Aufloesung erneut geaendert, und die
Sucher wuerden nichts mehr pruefen.
"""

#: Die App hat rund 330 Routen. Deutlich weniger heisst: die Aufloesung ist
#: kaputt, nicht die App kleiner geworden.
MINDESTANZAHL = 300


def api_routen(app) -> list:
    """Alle Routen flach, unabhaengig davon, wie FastAPI sie ablegt."""
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:      # FastAPI vor der Verschachtelung: schon flach
        routen = list(app.routes)
    else:
        routen = list(iter_route_contexts(app.routes))
    assert len(routen) >= MINDESTANZAHL, (
        f"nur {len(routen)} Routen gefunden - die Aufloesung der Router hat sich "
        f"geaendert, die Sucher-Tests pruefen sonst nichts mehr")
    return routen


def abhaengigkeiten(route) -> set:
    """Namen aller direkten Abhaengigkeiten einer Route (Waechter eingeschlossen)."""
    dependant = getattr(route, "dependant", None)
    if dependant is None:
        return set()
    return {d.call.__name__ for d in dependant.dependencies}
