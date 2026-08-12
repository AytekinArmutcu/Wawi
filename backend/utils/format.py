"""Zahlenformate für deutsche Belege.

Das Rechnungs-PDF schrieb Beträge bis 2026-08-12 mit ``{wert:,.2f}`` und damit
englisch — „3,300.00 EUR" auf einer deutschen Rechnung. Angebot und
Auftragsbestätigung drehten die Trennzeichen bereits von Hand; hier steht die
Umrechnung einmal.
"""


def number_de(value, decimals: int = 2) -> str:
    """1234.5 → ``1.234,50``"""
    try:
        formatted = f"{float(value or 0):,.{decimals}f}"
    except (TypeError, ValueError):
        formatted = f"{0:,.{decimals}f}"
    # Erst Komma parken, dann Punkt zu Komma, dann geparktes zu Punkt.
    return formatted.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def money_de(value, currency: str = "EUR") -> str:
    """1234.5 → ``1.234,50 EUR``"""
    return f"{number_de(value)} {currency}".strip()
