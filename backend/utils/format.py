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


def betrag(value, sprache: str = "de") -> str:
    """Ein Eurobetrag im Beleg, in der Schreibweise der Belegsprache.

    Deutsch und Tuerkisch ``1.234,50 €``, Englisch ``1,234.50 €``. Angebot, AB,
    Bestellung, Gutschrift und Laufzettel schrieben bis 2026-09-28
    ``{wert:.2f} €`` - "1234.50 €" auf einem deutschen Beleg, ohne
    Tausenderpunkt; nur die Rechnung formatierte deutsch (``money_de``).
    """
    if sprache == "en":
        try:
            return f"{float(value or 0):,.2f} €"
        except (TypeError, ValueError):
            return "0.00 €"
    return f"{number_de(value)} €"


def masszahl(value) -> str:
    """Mass, Staerke oder Gewicht fuer einen deutschen Beleg.

    ``89.0`` → ``89``, ``12.5`` → ``12,5``, hoechstens drei Nachkommastellen.
    Das Datenmodell fuehrt Masse als Kommazahl; roh eingesetzt stand
    "89.0 x 67.0 mm" auf Rechnung und Angebot (bis 2026-09-28). Text, der
    keine Zahl ist, bleibt wie er ist; ``None`` und ``""`` werden leer.
    """
    if value is None or value == "":
        return ""
    try:
        zahl = float(value)
    except (TypeError, ValueError):
        return str(value)
    if zahl.is_integer():
        return str(int(zahl))
    return f"{zahl:.3f}".rstrip("0").rstrip(".").replace(".", ",")



def komma_text(value, decimals: int = 2) -> str:
    """12.5 → ``12,50`` - ohne Tausenderpunkt, wie der Transport-Dialog im
    Browser (``toFixed(2).replace('.', ',')``) es an den Make-Webhook schickt."""
    try:
        zahl = float(value or 0)
    except (TypeError, ValueError):
        zahl = 0.0
    return f"{zahl:.{decimals}f}".replace(".", ",")


def money_de(value, currency: str = "EUR") -> str:
    """1234.5 → ``1.234,50 EUR``"""
    return f"{number_de(value)} {currency}".strip()


def kunden_anzeige(kunde: dict | None, rueckfall: str = "") -> str:
    """Der Klartextname eines Kunden — Firma, sonst Vor- und Nachname.

    **Ein Kunde hat kein Feld `name`** (CLAUDE.md §5.1a): er hat `company`
    oder Vor-/Nachname. Wer `kunde["name"]` liest, rendert stillschweigend
    nichts — genau das war bis 2026-08-17 im Kunden-Dropdown der
    Einkaufsanfrage der Fall.

    Steht hier und nicht je Aufrufer, weil die Regel sonst mit jeder neuen
    Fundstelle ein Stueck weiter auseinanderlaeuft. ``rueckfall`` ist der Text
    fuer „kein Kunde bekannt"; leer heisst leer.
    """
    if not kunde:
        return rueckfall
    return (
        kunde.get("company")
        or " ".join(filter(None, [kunde.get("first_name"), kunde.get("last_name")])).strip()
        or rueckfall
    )
