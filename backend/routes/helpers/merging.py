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


#: Status einer Quelle ohne ``status_vor_zusammenfuehrung`` - zusammengefuehrt
#: vor 2026-10-12, als ``reserviere_quellen`` ihn noch nicht merkte. Beim
#: Angebot (kombinierbar sind nur ``draft`` und ``sent``) steht "Versendet" nur
#: mit Beleg dafuer: ``sent_at`` setzt allein der Mailversand. Sonst Entwurf -
#: ein faelschlich "Versendet" verdeckte ein Angebot, das nie beim Kunden war;
#: ein faelschlich "Entwurf" fuehrt hoechstens zu einem zweiten Versand, und
#: das Versandprotokoll zeigt den ersten.
ANGEBOT_RUECKFALL = {"$cond": [{"$ifNull": ["$sent_at", False]}, "sent", "draft"]}

#: Bei der Bestellung Entwurf: bestellt war keine Quelle
#: (``purchase.NICHT_KOMBINIERBARE_BESTELLSTATUS``).
BESTELLUNG_RUECKFALL = "draft"


def status_nach_aufloesung(rueckfall) -> dict:
    """Der Status einer Quelle, wenn ihr Sammelbeleg geht - als Ausdruck.

    Eine Stelle fuer ``loese_sammelbeleg_auf`` und den Probelauf von
    ``scripts/repair_verwaiste_quellen.py``, der dieselbe Regel nur liest.
    """
    return {"$cond": [
        {"$eq": ["$status", "merged"]},
        {"$ifNull": ["$status_vor_zusammenfuehrung", rueckfall]},
        "$status",
    ]}


async def loese_sammelbeleg_auf(collection, ziel_nummer: str, nummer_feld: str,
                                rueckfall) -> list:
    """Die Quellen eines **geloeschten** Sammelbelegs zurueck in den Ablauf.

    Das Gegenstueck zu ``reserviere_quellen`` fuer einen Sammelbeleg, den es
    nicht mehr gibt. Ohne das blieben die Quellen fuer immer ``merged`` mit
    einem ``merged_into``, das ins Leere zeigt - weder freigeb- noch
    kombinier- noch loeschbar, und ihre Positionen waeren verloren.

    Jede Quelle bekommt den Status von vor dem Zusammenfuehren zurueck
    (``status_vor_zusammenfuehrung``), fehlt er, ``rueckfall`` - einen Status
    oder einen Aggregationsausdruck (``ANGEBOT_RUECKFALL``). Gefunden wird
    ueber ``merged_into``, nicht ueber ``merged_from`` am Sammelbeleg. Eine
    Quelle, die nicht mehr ``merged`` ist (``PUT`` und Mailversand konnten den
    Status frueher verlassen), behaelt ihren Status und verliert nur den
    Verweis.

    Erst den Sammelbeleg loeschen, dann das hier: scheitert die Freigabe, sind
    die Quellen nur blockiert. Andersherum stuende dieselbe Ware zugleich im
    Sammelbeleg und in der Quelle im Ablauf.

    Gibt die Nummern der freigegebenen Quellen zurueck.
    """
    if not ziel_nummer:
        return []
    filter_ = {"merged_into": ziel_nummer}
    nummern = [q.get(nummer_feld) or q["id"] async for q in collection.find(
        filter_, {"_id": 0, "id": 1, nummer_feld: 1})]
    if nummern:
        await collection.update_many(filter_, [
            {"$set": {
                "status": status_nach_aufloesung(rueckfall),
                "merged_into": None,
                "updated_at": {"$literal": datetime.now(timezone.utc)},
            }},
            {"$unset": "status_vor_zusammenfuehrung"},
        ])
    return sorted(nummern)
