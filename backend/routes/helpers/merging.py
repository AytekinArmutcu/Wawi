"""
Quellbelege eines Sammelbelegs atomar reservieren (AUDIT.md #15).

Beide Kombinier-Endpunkte - `POST /sales-quotes/combine` und
`POST /purchase-orders/combine` - liefen bis 2026-09-09 in dieser Reihenfolge:

1. alle Quellen lesen und pruefen,
2. den Sammelbeleg **einfuegen**,
3. die Quellen per ``update_many`` auf ``merged`` setzen - ohne Status im
   Filter und ohne ``merged_into: None``.

Zwischen Schritt 1 und 3 liegt ein Fenster. Kombinieren zwei Nutzer
ueberlappende Belege gleichzeitig, laufen dieselben Positionen in **zwei**
Sammelbelege; beide tragen eine verbrauchte Belegnummer, und die Quelle zeigt
am Ende nur auf einen davon. Scheitert Schritt 3, steht der Sammelbeleg schon
in der Datenbank, waehrend die Quellen weiter im Ablauf sind - dieselbe Ware
also zweimal.

Die Reihenfolge ist deshalb umgedreht: **erst reservieren, dann einfuegen.**
Der Filter des Reservierungs-Updates traegt die Bedingung mit, die vorher nur
gelesen wurde. Wer als Zweiter kommt, findet nichts mehr zu aendern und
bekommt einen 409, statt still einen zweiten Beleg zu erzeugen.

Es gibt keine Transaktion (MongoDB laeuft hier ohne Replica Set, CLAUDE.md 2),
deshalb wird Beleg fuer Beleg reserviert und bei einem Fehlschlag wieder
freigegeben. ``find_one_and_update`` liefert dafuer den Zustand **vorher** -
nur so laesst sich der urspruengliche Status wiederherstellen. Pauschal auf
``draft`` zurueckzusetzen waere falsch: ein versendetes Angebot waere danach
wieder ein Entwurf.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from pymongo import ReturnDocument


async def reserviere_quellen(collection, quellen: list, ziel_nummer: str,
                             status_filter: dict, nummer_feld: str,
                             bezeichnung: str) -> list:
    """Quellen einzeln und bedingt auf ``merged`` setzen.

    ``status_filter`` ist die Statusbedingung der jeweiligen Belegart (beim
    Angebot eine Positivliste, bei der Bestellung eine Negativliste). Sie
    gehoert in den **Filter**, nicht in eine vorgelagerte Pruefung.

    Gibt die Dokumente im Zustand *vor* der Reservierung zurueck. Schlaegt eine
    fehl, werden die bereits reservierten wieder freigegeben und ein 409
    geworfen.
    """
    jetzt = datetime.now(timezone.utc).isoformat()
    reserviert: list = []

    for quelle in quellen:
        # Als Pipeline, damit der bisherige Status im selben Schritt in
        # `status_vor_zusammenfuehrung` landet: wird die Sammelbestellung
        # geloescht, kehrt jede Quelle in genau diesen Status zurueck
        # (purchase._quellen_freigeben, 2026-10-12).
        vorher = await collection.find_one_and_update(
            {"id": quelle["id"], "merged_into": None, **status_filter},
            [{"$set": {
                "status_vor_zusammenfuehrung": "$status",
                "status": "merged",
                "merged_into": {"$literal": ziel_nummer},
                "updated_at": {"$literal": jetzt},
            }}],
            return_document=ReturnDocument.BEFORE,
        )
        if vorher is None:
            await gib_quellen_frei(collection, reserviert, ziel_nummer)
            nummer = quelle.get(nummer_feld) or quelle["id"]
            raise HTTPException(
                status_code=409,
                detail=(f"{bezeichnung} {nummer} wurde inzwischen geaendert oder ist "
                        f"bereits in einem anderen Sammelbeleg. Bitte die Auswahl neu laden."),
            )
        reserviert.append(vorher)

    return reserviert


async def gib_quellen_frei(collection, reserviert: list, ziel_nummer: str) -> None:
    """Reservierung zuruecknehmen - Status und ``updated_at`` wie vorher.

    Der Filter enthaelt ``merged_into: ziel_nummer``: freigegeben wird nur, was
    dieser Aufruf selbst reserviert hat.
    """
    for vorher in reserviert:
        await collection.update_one(
            {"id": vorher["id"], "merged_into": ziel_nummer},
            {"$set": {
                "status": vorher.get("status"),
                "merged_into": None,
                "updated_at": vorher.get("updated_at"),
            }, "$unset": {"status_vor_zusammenfuehrung": ""}},
        )
