"""
Produkthistorie: in welchen Belegen ein Produkt vorkommt, und Kennzahlen dazu.

Rein, ohne Datenbank - wie ``customer_analytics``. Die Route
(``routes/articles.get_article_history``) laedt die Belege, und zwar je
Belegart nur mit dem passenden Leserecht (``BELEGARTEN[...]["recht"]``).

Abgeleitet, nicht gespeichert: am Produkt gibt es kein Aenderungsprotokoll,
der Verlauf entsteht bei jedem Aufruf aus den Belegen. Damit ist er auch fuer
den Altbestand sofort da.

Preise kommen aus denselben Funktionen wie Rechnung und Rechnungsvorbelegung:
Angebot und AB ueber ``invoice_position_price`` (freigegebene Variante und
Menge), die Rechnung ueber ``invoice_line_amounts`` (ohne Klischee - das
gehoert nicht zum Artikel). Die Bestellung fuehrt den **Einkauf** in
``purchase_price_per_1000``; ihr ``price_per_1000`` ist dort meist 0.
"""
from typing import Iterable, List

from services.customer_analytics import belegdatum, rechnung_zaehlt
from utils.pricing import effective_quantity, invoice_line_amounts, invoice_position_price

#: Je Belegart: Sammlung, Nummern-, Datums- und Partnerfeld, Leserecht.
BELEGARTEN = {
    "quote": {"sammlung": "sales_quotes", "nummer": "quote_number", "datum": "created_at",
              "partner": "customer", "recht": "can_view_sales"},
    "confirmation": {"sammlung": "order_confirmations", "nummer": "confirmation_number",
                     "datum": "created_at", "partner": "customer", "recht": "can_view_sales"},
    "purchase_order": {"sammlung": "purchase_orders", "nummer": "order_number",
                       "datum": "created_at", "partner": "supplier", "recht": "can_view_purchase"},
    "invoice": {"sammlung": "invoices", "nummer": "invoice_number", "datum": "invoice_date",
                "partner": "customer", "recht": "can_view_accounting"},
}

#: Was die Historie je Beleg braucht.
FELDER = {
    "_id": 0, "id": 1, "status": 1, "is_storno": 1, "created_at": 1, "invoice_date": 1,
    "quote_number": 1, "confirmation_number": 1, "order_number": 1, "invoice_number": 1,
    "customer_id": 1, "customer_name": 1, "supplier_id": 1, "supplier_name": 1, "items": 1,
}

#: Belege dieser Status zaehlen nicht in die Kennzahlen. Ein zusammengefuehrtes
#: Angebot wird gar nicht gelistet - seine Positionen stehen im Sammelangebot.
NICHT_GEZAEHLT = ("cancelled", "merged", "storniert")


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def passt(item: dict, artikel_id: str, variante: dict | None = None) -> bool:
    """Gehoert die Position zum Produkt (und zum gewaehlten Artikel)?

    Die Rechnung fuehrt keine ``variant_id`` zuverlaessig, nur die Nummer
    (``article_number``); deshalb zaehlt auch die gleiche Nummer."""
    if item.get("article_id") != artikel_id:
        return False
    if not variante:
        return True
    if variante.get("id") and item.get("variant_id") == variante["id"]:
        return True
    nummer = item.get("article_number") or item.get("variant_number")
    return bool(nummer) and nummer == variante.get("nummer")


def _zaehlt(typ: str, beleg: dict) -> bool:
    if typ == "invoice":
        return rechnung_zaehlt(beleg)
    return beleg.get("status") not in NICHT_GEZAEHLT


def eintraege(typ: str, belege: Iterable[dict], artikel_id: str,
              variante: dict | None = None, multiplikatoren: dict | None = None) -> List[dict]:
    """Je passender Position eine Zeile des Verlaufs."""
    art = BELEGARTEN[typ]
    zeilen = []
    for beleg in belege:
        if typ == "quote" and beleg.get("status") == "merged":
            continue
        dt = belegdatum(beleg, art["datum"])
        for item in beleg.get("items") or []:
            if not passt(item, artikel_id, variante):
                continue
            if typ == "invoice":
                menge = _zahl(item.get("quantity"))
                preis = _zahl(item.get("price_per_1000"))
                netto = invoice_line_amounts(item, multiplikatoren)[0]
            elif typ == "purchase_order":
                menge = float(effective_quantity(item) or 0)
                preis = _zahl(item.get("purchase_price_per_1000")) or _zahl(item.get("price_per_1000"))
                netto = round(menge * preis / 1000, 2)
            else:
                menge = float(effective_quantity(item) or 0)
                preis, netto = invoice_position_price(item)
            zeilen.append({
                "typ": typ,
                "beleg_id": beleg.get("id"),
                "nummer": beleg.get(art["nummer"]),
                "datum": dt.isoformat() if dt else None,
                "partner_id": beleg.get(f"{art['partner']}_id"),
                "partner": beleg.get(f"{art['partner']}_name"),
                "artikelnummer": item.get("variant_number") or item.get("article_number"),
                "menge": menge,
                "preis_je_1000": round(preis, 2),
                "netto": round(netto, 2),
                "status": beleg.get("status"),
                "zaehlt": _zaehlt(typ, beleg),
            })
    return zeilen


def sortiert(zeilen: List[dict]) -> List[dict]:
    """Neueste zuerst; ohne Datum unten. Die Daten sind einheitlich UTC
    (``belegdatum``), der ISO-Text sortiert deshalb wie das Datum."""
    return sorted(zeilen, key=lambda z: z["datum"] or "", reverse=True)


def kennzahlen(zeilen: Iterable[dict], sichtbar: dict) -> dict:
    """Kennzahlen ueber die (gefilterten) Zeilen.

    Verkauf und Umsatz kommen aus zaehlenden Rechnungen, der Einkauf aus
    zaehlenden Bestellungen, der letzte Auftrag aus den ABs. Was die Person
    nicht sehen darf (``sichtbar``), steht auf ``None`` - wie beim Dashboard
    (AUDIT.md #131): die Zahl wird gar nicht erst geliefert.
    """
    zeilen = [z for z in zeilen if z["zaehlt"]]
    rechnung = [z for z in zeilen if z["typ"] == "invoice"]
    bestellung = [z for z in zeilen if z["typ"] == "purchase_order"]
    auftrag = [z for z in zeilen if z["typ"] == "confirmation" and z["datum"]]

    menge_vk = sum(z["menge"] for z in rechnung)
    umsatz = round(sum(z["netto"] for z in rechnung), 2)
    menge_ek = sum(z["menge"] for z in bestellung)
    einkauf = round(sum(z["netto"] for z in bestellung), 2)

    werte = {
        "menge_verkauft": menge_vk,
        "umsatz_netto": umsatz,
        "vk_je_1000": round(umsatz / menge_vk * 1000, 2) if menge_vk else None,
        "kunden": len({z["partner_id"] for z in rechnung if z["partner_id"]}),
        "menge_eingekauft": menge_ek,
        "ek_je_1000": round(einkauf / menge_ek * 1000, 2) if menge_ek else None,
        "letzter_auftrag": max((z["datum"] for z in auftrag), default=None),
    }
    braucht = {
        "menge_verkauft": "invoice", "umsatz_netto": "invoice", "vk_je_1000": "invoice",
        "kunden": "invoice", "menge_eingekauft": "purchase_order",
        "ek_je_1000": "purchase_order", "letzter_auftrag": "confirmation",
    }
    return {feld: (wert if sichtbar.get(braucht[feld]) else None)
            for feld, wert in werte.items()}
