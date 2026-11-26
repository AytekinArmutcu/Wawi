"""Was das AB-PDF ueber die Auftragsbestaetigung hinaus braucht (CLAUDE.md 5.5h).

Der Renderer (`PDFService.generate_order_confirmation_html`) bekommt die
Werte roh und escaped selbst; hier werden sie nur zusammengesucht - aus dem
Laufzettel, dem Kunden, der Bestellung zur AB und den Produkten. Abruf
(`GET /order-confirmations/{id}/pdf`) und Mailanhang bauen das PDF ueber
denselben Helfer `sales.ab_pdf_html`, also auch ueber diesen Kontext.
"""
from __future__ import annotations

from utils.kalenderwoche import liefer_kw

from .business import zahlungsart_text
from .laufzettel import laufzettel_zu_beleg, rechnungsangaben

#: Sprachen, in denen es die AB gibt (`services/templates/order_confirmation.LANG`).
AB_SPRACHEN = ("de", "en", "tr")


def belegsprache(gewuenscht, kunde: dict | None = None) -> str:
    """Die Sprache des AB- und des Angebots-PDFs.

    Eine ausdruecklich gewaehlte (Mail-Dialog, ``?language=``) geht vor,
    sonst die Kundensprache (`customer.language`), sonst Deutsch. Beide
    Vorlagen tragen de/en/tr.
    """
    for wert in (gewuenscht, (kunde or {}).get("language")):
        text = str(getattr(wert, "value", wert) or "").strip().lower()
        if text in AB_SPRACHEN:
            return text
    return "de"


def lieferanschrift_der_ab(ab: dict, kunde: dict | None):
    """Die Lieferanschrift der AB, sonst die erste Lieferadresse des Kunden.

    Bewusst **ohne** Rueckfall auf die Rechnungsanschrift: die steht links
    daneben, ein zweites Mal als "Lieferanschrift" waere eine Behauptung, die
    niemand gemacht hat. (Eine AB, die schon beim Anlegen die
    Rechnungsanschrift als Lieferadresse bekam, zeigt sie - so steht es an
    ihr.)
    """
    if ab.get("delivery_address"):
        return ab["delivery_address"]
    for adresse in (kunde or {}).get("delivery_addresses") or []:
        if isinstance(adresse, dict):
            return adresse
    return None


def versand_kw(laufzettel: dict | None, bestellung: dict | None) -> int | None:
    """Die KW fuer "Versandstart in ca. KW n".

    Die Wunsch-KW des Laufzettels (`calendar_week_request`) geht vor - sie ist
    mit dem Kunden vereinbart. Sonst die Liefer-KW der Bestellung zur AB
    (`utils/kalenderwoche.liefer_kw`: Versanddatum, sonst KW im Bestellkopf),
    sonst keine.
    """
    try:
        wunsch = int((laufzettel or {}).get("calendar_week_request") or 0)
    except (TypeError, ValueError):
        wunsch = 0
    if 1 <= wunsch <= 53:
        return wunsch
    if bestellung:
        kw, _jahr = liefer_kw(bestellung)
        return kw
    return None


async def _referenz_des_angebots(db, ab: dict) -> str:
    """Die Kundenreferenz des Angebots hinter der AB (CLAUDE.md 5.5i), sonst
    leer."""
    angebots_id = ab.get("sales_quote_id")
    if not angebots_id:
        return ""
    angebot = await db.sales_quotes.find_one(
        {"id": angebots_id}, {"_id": 0, "customer_reference": 1})
    return str((angebot or {}).get("customer_reference") or "").strip()


async def ab_pdf_kontext(db, ab: dict, kunde: dict | None, sprache: str) -> dict:
    """Kontext fuer `PDFService.generate_order_confirmation_html`.

    * ``bestellt_von``/``referenz``: Laufzettel (`rechnungsangaben`, dieselbe
      Regel wie Rechnung und Lieferschein);
    * ``lieferanschrift``: `lieferanschrift_der_ab`;
    * ``lieferung``: Laufzettel, sonst Kundenstamm - die der AB selbst setzt
      der Renderer davor;
    * ``liefer_kw``: `versand_kw` mit der Bestellung der AB
      (`purchase_order_id`);
    * ``zahlungsart``: aus der Zahlungsbedingung der AB, sonst der des Kunden
      (`zahlungsart_text`); eine Vorkasse-AB (`is_vorkasse`) heisst "Vorkasse";
    * ``produkte``: nach ID, fuer Warennummer und Uebersetzung des Namens.
    """
    laufzettel = await laufzettel_zu_beleg(db, ab)
    angaben = rechnungsangaben(laufzettel, kunde)

    bestellung = None
    if ab.get("purchase_order_id"):
        bestellung = await db.purchase_orders.find_one(
            {"id": ab["purchase_order_id"]},
            {"_id": 0, "id": 1, "shipping_date": 1, "delivery_week": 1, "delivery_year": 1})

    produkt_ids = sorted({i.get("article_id") for i in ab.get("items") or []
                          if isinstance(i, dict) and i.get("article_id")})
    produkte = {}
    if produkt_ids:
        async for produkt in db.articles.find(
                {"id": {"$in": produkt_ids}},
                {"_id": 0, "id": 1, "customs_tariff_number": 1, "translations": 1}):
            produkte[produkt["id"]] = produkt

    return {
        "bestellt_von": angaben["ordered_by"],
        # Laufzettel vor Angebot (seit 2026-11-26): die AB entsteht oft vor
        # dem Laufzettel, die Kundenreferenz steht dann nur am Angebot.
        "referenz": (laufzettel or {}).get("customer_reference")
                    or await _referenz_des_angebots(db, ab) or "",
        "lieferanschrift": lieferanschrift_der_ab(ab, kunde),
        "lieferung": angaben["delivery_terms"],
        "liefer_kw": versand_kw(laufzettel, bestellung),
        "zahlungsart": zahlungsart_text(
            ab.get("payment_terms") or (kunde or {}).get("payment_terms"), sprache,
            vorkasse=bool(ab.get("is_vorkasse"))),
        "produkte": produkte,
    }
