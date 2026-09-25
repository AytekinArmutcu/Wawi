"""
Geld und Mengen sind nie negativ (AUDIT.md #77).

Kein Modell unter `backend/models/` trug eine Untergrenze. Die
Eingabemodelle bekommen sie als `Field(ge=0)`; die Endpunkte, die ihren
Rumpf als rohes `dict` nehmen (Angebot, AB, Rechnung bearbeiten, Bestellung,
Einkaufsanfrage), pruefen ihn mit :func:`assert_keine_negativen_betraege`.

Bewusst **nicht** an den Lesemodellen (`QuoteItem`, `InvoiceItem`, ...): ein
Altbeleg mit negativem Wert risse sonst beim Lesen die ganze Uebersicht mit.
Und bewusst nicht beim Storno: dessen Positionen **sind** negativ; sie
entstehen serverseitig, nicht ueber diese Endpunkte.

`NaN`/`Infinity` faengt schon die Middleware in `utils/strenges_json.py`.
"""
from __future__ import annotations

from fastapi import HTTPException

#: Felder, die in keinem Beleg negativ sein duerfen - wo immer sie stehen
#: (Position, Variante, Staffel, Kopf).
NICHT_NEGATIV = frozenset({
    "quantity", "selected_quantity", "delivered_quantity", "received_quantity",
    "price_per_1000", "unit_price", "total_price",
    "purchase_price_per_1000", "sales_price_per_1000",
    "vk_per_1000", "ek_per_1000", "selected_vk_per_1000",
    "cliche_costs", "transport_costs",
    "subtotal", "tax_amount", "total_amount",
    "amount", "price", "dunning_fee",
})

#: Prozentsaetze: zwischen 0 und 100.
PROZENT = frozenset({"tax_rate", "skonto_percentage", "commission_rate"})


def _zahl(wert) -> bool:
    return isinstance(wert, (int, float)) and not isinstance(wert, bool)


def negative_betraege(daten, pfad: str = "") -> list:
    """Alle Fundstellen ``pfad: wert`` mit einem unzulaessigen Wert."""
    funde = []
    if isinstance(daten, dict):
        for schluessel, wert in daten.items():
            hier = f"{pfad}.{schluessel}" if pfad else str(schluessel)
            if _zahl(wert):
                if schluessel in NICHT_NEGATIV and wert < 0:
                    funde.append(f"{hier}: {wert}")
                elif schluessel in PROZENT and not 0 <= wert <= 100:
                    funde.append(f"{hier}: {wert}")
            else:
                funde += negative_betraege(wert, hier)
    elif isinstance(daten, list):
        for i, wert in enumerate(daten):
            funde += negative_betraege(wert, f"{pfad}[{i}]")
    return funde


def assert_keine_negativen_betraege(daten) -> None:
    """422, wenn ein Betrag oder eine Menge negativ bzw. ein Prozentsatz
    ausserhalb 0-100 ist. Die Meldung nennt bis zu fuenf Fundstellen."""
    funde = negative_betraege(daten)
    if funde:
        raise HTTPException(
            status_code=422,
            detail=("Betraege und Mengen duerfen nicht negativ sein, Prozentsaetze "
                    "liegen zwischen 0 und 100: " + ", ".join(funde[:5])),
        )
