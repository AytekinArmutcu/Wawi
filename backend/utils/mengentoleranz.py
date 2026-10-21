"""Mengentoleranz der Produktionsware - eine Regel fuer Wareneingang und AB.

Der Wareneingang prueft die gelieferte Menge dagegen
(`routes/warehouse.check_tolerance`, CLAUDE.md 5.5), und die
Auftragsbestaetigung sagt dem Kunden dieselben Grenzen zu (Block
"Mengentoleranzen", CLAUDE.md 5.5h). Stuenden die Zahlen an beiden Stellen
von Hand, liefe die Zusage an den Kunden irgendwann an der Pruefung vorbei.
"""
from __future__ import annotations

#: Ab dieser Bestellmenge (Stueck je Abmessung) gilt die engere Toleranz.
GRENZE = 20000

#: ``(min_pct, max_pct)`` unterhalb der Grenze.
UNTER_GRENZE = (-10, 20)

#: ``(min_pct, max_pct)`` ab der Grenze.
AB_GRENZE = (-10, 10)


def toleranz(menge) -> tuple[int, int]:
    """``(min_pct, max_pct)`` fuer eine Bestellmenge in Stueck."""
    try:
        zahl = float(menge or 0)
    except (TypeError, ValueError):
        zahl = 0.0
    return UNTER_GRENZE if zahl < GRENZE else AB_GRENZE
