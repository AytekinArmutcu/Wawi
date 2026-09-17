"""Den Laufzettel eines Folgebelegs finden.

Der Laufzettel haengt am **Angebot** (`running_sheets.quote_id`), und jeder
Folgebeleg traegt die Angebots-ID mit: die Bestellung als `sales_quote_id`
(Pflichtfeld), die Auftragsbestaetigung und die Rechnung optional. Damit ist er
von ueberall erreichbar, ohne dass irgendetwas kopiert werden muesste
(CLAUDE.md 5.13).

**Gelesen wird je Beleg im eigenen Fachrouter**, nicht ueber den
`/running-sheets/`-Endpunkt aus `sales.py`. Der haengt am Modul `sales`; wer nur
Einkauf darf, saehe auf der Bestellseite sonst ein 403 statt des Laufzettels.
Dieselbe Ueberlegung wie beim Versandprotokoll (CLAUDE.md 5.9a).
"""
from __future__ import annotations

#: Woher ein Beleg seine Angebots-ID traegt. Die Bestellung nennt sie anders
#: als der Laufzettel selbst, deshalb die Liste statt eines festen Namens.
ANGEBOTSFELDER = ("sales_quote_id", "quote_id")


def angebots_id(beleg: dict | None) -> str | None:
    """Die Angebots-ID eines Belegs, egal unter welchem Namen sie dort steht."""
    for feld in ANGEBOTSFELDER:
        wert = (beleg or {}).get(feld)
        if wert:
            return wert
    return None


async def laufzettel_zu_angebot(db, quote_id: str | None) -> dict | None:
    """Der Laufzettel eines Angebots, oder ``None``."""
    if not quote_id:
        return None
    return await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})


async def laufzettel_zu_beleg(db, beleg: dict | None) -> dict | None:
    """Der Laufzettel zu einer Bestellung, AB oder Rechnung.

    Ohne Angebotsbezug oder ohne Laufzettel ``None`` — beides ist erlaubt und
    kein Fehler. Eine Bestellung darf ohne Laufzettel entstehen, und der
    Laufzettel darf danach noch kommen.
    """
    return await laufzettel_zu_angebot(db, angebots_id(beleg))
