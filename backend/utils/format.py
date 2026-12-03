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


#: Die Woerter fuer ein einzelnes Mass, je Belegsprache. Tuerkisch wie die
#: Formatzeile des Angebots ("En x Boy", `services/templates/sales_quote.py`).
MASS_WOERTER = {
    "de": ("Breite", "Länge"),
    "en": ("Width", "Length"),
    "tr": ("En", "Boy"),
}


def mass_fehlt(value) -> bool:
    """Kein Mass: ``None``, leerer oder nur aus Leerraum bestehender Text, 0.

    Text, der keine Zahl ist, gilt als Angabe (er wird wie bei `masszahl`
    unveraendert gezeigt)."""
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    try:
        return float(value) == 0
    except (TypeError, ValueError):
        return False


def masse_text(breite, laenge, sprache: str = "de", zahl=masszahl,
               einheit: str = "mm", trenner: str = " x ") -> str:
    """Breite und Laenge eines Belegs, ohne Strich als Ersatz (seit 2026-11-26).

    * beide da: ``400 x 300 mm``
    * nur die Breite (Meterware, Folie auf Rolle): ``Breite 400 mm``
    * nur die Laenge: ``Länge 300 mm``
    * keins: leer

    Vorher stand ``400 x - mm``. Gespiegelt in
    ``frontend/src/components/shared/masse.js`` (CLAUDE.md §7);
    ``tests/test_masse_text.py`` ruft beide Seiten mit denselben Faellen auf.

    ``zahl`` formatiert jede Zahl (Vorgabe `masszahl`, deutsch; die Mails geben
    ihr ``_fmt_dim`` mit). ``einheit=""`` laesst die Einheit weg - die Mail
    haengt Zusatzmasse an und setzt sie einmal ans Ende. Das Ergebnis ist
    **nicht** escaped: wer es in HTML einsetzt, escaped es (ausser ``zahl``
    escaped schon selbst).
    """
    hat_breite, hat_laenge = not mass_fehlt(breite), not mass_fehlt(laenge)
    if hat_breite and hat_laenge:
        text = f"{zahl(breite)}{trenner}{zahl(laenge)}"
    elif hat_breite or hat_laenge:
        wort_breite, wort_laenge = MASS_WOERTER.get(sprache) or MASS_WOERTER["de"]
        text = (f"{wort_breite} {zahl(breite)}" if hat_breite
                else f"{wort_laenge} {zahl(laenge)}")
    else:
        return ""
    return f"{text} {einheit}" if einheit else text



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


#: Was JavaScripts ``String.prototype.trim`` als Leerraum entfernt
#: (WhiteSpace und LineTerminator nach ECMA-262). Pythons ``str.strip`` nimmt
#: mehr (``\x1c``-``\x1f``, ``\x85``) und kein ``﻿``; fuer ein Kuerzel,
#: das in beiden Welten gleich aussehen soll, zaehlt dieselbe Menge.
_JS_LEERRAUM = ("\t\n\v\f\r         "
                "         　﻿")


def _js_text(wert) -> str:
    """``(wert || '')`` aus dem Browser: nur Text zaehlt, sonst leer."""
    return wert if isinstance(wert, str) else ""


def vertreter_kuerzel(nutzer: dict | None) -> str:
    """Das Kuerzel eines Mitarbeiters - dieselbe Regel wie
    ``frontend/src/utils/vertreterKuerzel.js`` (CLAUDE.md 5.1a, 7: gespiegelt).

    * Vor- und Nachname: zwei Buchstaben des Vornamens und einer des
      Nachnamens, gross („Torben Andreas" -> „TOA");
    * nur Vorname: dessen erste drei Buchstaben;
    * ohne Vornamen: die ersten drei Zeichen vor dem „@" der E-Mail-Adresse
      (ein Nachname allein zaehlt nicht);
    * gar nichts: leer.

    Steht hier und nicht bei den Nutzer-Helfern unter ``routes/``, weil es
    eine reine Textregel ohne Datenbank ist und so auch ``services/`` sie
    nehmen kann (das darf nicht auf ``routes/`` zeigen). Bis 2026-11-25 bildete
    der Laufzettel als einzige Stelle „TA" aus je einem Buchstaben.
    ``tests/test_vertreter_kuerzel_gespiegelt.py`` ruft beide Seiten auf.
    """
    if not nutzer:
        return ""
    vorname = _js_text(nutzer.get("first_name")).strip(_JS_LEERRAUM)
    nachname = _js_text(nutzer.get("last_name")).strip(_JS_LEERRAUM)
    if vorname and nachname:
        return (vorname[:2] + nachname[:1]).upper()
    if vorname:
        return vorname[:3].upper()
    return _js_text(nutzer.get("email")).split("@")[0][:3].upper()
