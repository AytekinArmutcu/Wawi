"""Liefer-KW einer Bestellung.

Eine Stelle für die Frage „in welcher Kalenderwoche kommt diese Bestellung?“.
Der Produktionsplan (`routes/production_plan.py`, beide Ansichten) und der Zulauf im
Lagerbestand (`services/logistics_service.zulauf_je_artikel`) fragen beide hier
— zwei Antworten auf dieselbe Frage zeigten dieselbe Bestellung in zwei
verschiedenen Wochen.
"""
from __future__ import annotations

from datetime import date


def _als_ganzzahl(wert) -> int | None:
    if wert in (None, ""):
        return None
    try:
        return int(wert)
    except (TypeError, ValueError):
        return None


def liefer_kw(order: dict) -> tuple[int | None, int | None]:
    """``(kw, jahr)`` einer Bestellung, ``(None, None)`` ohne jede Angabe.

    Reihenfolge wie im Produktionsplan seit jeher: ein lesbares
    ``shipping_date`` geht vor, seine ISO-Woche ist die Liefer-KW. Sonst gelten
    ``delivery_week``/``delivery_year`` aus dem Bestellkopf. Im Normalfall
    stimmen beide ohnehin überein — `PUT /purchase-orders/{id}` schreibt die KW
    aus dem Versanddatum mit.

    Bewusst **ohne** Rückfall auf die laufende Woche: den braucht nur der
    Produktionsplan, damit eine Bestellung ohne Termin dort überhaupt
    auftaucht, und er setzt ihn selbst. Für den Zulauf hieße eine erfundene KW
    „kommt diese Woche“, obwohl niemand einen Termin kennt.
    """
    raw = order.get("shipping_date")
    if raw:
        try:
            jahr, kw, _ = date.fromisoformat(str(raw)[:10]).isocalendar()
            return kw, jahr
        except (ValueError, TypeError):
            pass
    return _als_ganzzahl(order.get("delivery_week")), _als_ganzzahl(order.get("delivery_year"))
