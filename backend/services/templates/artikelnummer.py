"""Produktname und Artikelnummer am Anfang der Positionsbezeichnung (CLAUDE.md
7, Entscheidung des Betreibers vom 2026-10-22).

Auf allen sieben Belegen mit Positionstabelle - Rechnung, Gutschrift, Storno,
Lieferschein, Auftragsbestaetigung, Bestellung und Angebot - beginnt die
Bezeichnung einer Position gleich: der Produktname fett, direkt darunter die
Artikelnummer als eigene Zeile - fett, etwa 85 % der Schriftgroesse,
dunkelgrau, mit Vorsatz je Sprache ("Art.-Nr. 4329663", "Item No. 4329663",
"Ürün No 4329663"). Eine eigene Spalte "Art.-Nr." gibt es nicht mehr. Ohne
Nummer (Altbestand, Freitextposition, Klischee- und Frachtzeilen) gibt es keine
Nummernzeile. Die Spezifikation darunter bleibt normal.

**Einmal hier:** Vorsatz je Sprache, Escaping der Nummer und das CSS beider
Zeilen. Jede Vorlage setzt `ARTIKELNUMMER_CSS` in ihren Stil, `PDFService`
baut den Anfang ueber `name_mit_nummer`. Die Nummer selbst kommt wie bisher
aus der Quelle des Belegs (`variant_number`, `article_number`, die Zuordnung
des Lieferscheins) - hier aendert sich nur die Darstellung.
"""
from services.pdf_security import esc

#: Der Vorsatz vor der Nummer, je Sprache. Unbekannte Sprache heisst Deutsch.
VORSATZ = {
    "de": "Art.-Nr.",
    "en": "Item No.",
    "tr": "Ürün No",
}

#: CSS des Produktnamens (fett) und der Nummernzeile. Die Groesse der
#: Nummer ist relativ (``em``), damit sie 85 % der Schrift ihrer Zelle hat -
#: im Angebot steht sie in der groesseren Kopfzeile des Blocks. Dunkelgrau,
#: nicht die Markenfarbe. Eine lange Nummer ohne Leerzeichen (bis 40 Zeichen,
#: CLAUDE.md 5.3) bricht um, statt in die Preisspalte zu laufen.
ARTIKELNUMMER_CSS = """
                .produktname { font-weight: 700; }
                .artikelnummer { font-weight: 700; font-size: 0.85em; color: #444; overflow-wrap: break-word; }
"""


def vorsatz(sprache: str = "de") -> str:
    """"Art.-Nr.", "Item No." bzw. "Ürün No"; unbekannt heisst Deutsch."""
    return VORSATZ.get(sprache) or VORSATZ["de"]


def zeile(nummer, sprache: str = "de") -> str:
    """Die Zeile unter dem Produktnamen, ``<div class="artikelnummer">Art.-Nr.
    4329663</div>`` - escaped. Ohne Nummer (``None``, leer, nur Leerzeichen)
    leer: dann gibt es keine Zeile."""
    text = "" if nummer is None else str(nummer).strip()
    if not text:
        return ""
    return f'<div class="artikelnummer">{vorsatz(sprache)} {esc(text)}</div>'


def name_mit_nummer(name: str, nummer, sprache: str = "de") -> list:
    """Der Anfang der Bezeichnung einer Position, als Liste von Zeilen: der
    Produktname fett (``<div class="produktname">``) und direkt darunter die
    Artikelnummer (`zeile`). Ohne Name keine Namenszeile, ohne Nummer keine
    Nummernzeile.

    ``name`` kommt **schon escaped** (und uebersetzt) vom Aufrufer - er
    braucht ihn auch fuer die Klischeezeile; ``nummer`` roh, escaped wird hier.
    """
    teile = [f'<div class="produktname">{name}</div>'] if name else []
    nummer_html = zeile(nummer, sprache)
    if nummer_html:
        teile.append(nummer_html)
    return teile
