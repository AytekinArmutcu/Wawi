"""Der Rechnungsentwurf aus einem Vorgangsbeleg - eine Stelle fuer drei Wege.

Drei Stellen bauen eine Rechnung aus Auftragsbestaetigung und versandter Ware
(CLAUDE.md 5.6b):

* Buchhaltung -> "Aus Auftragsbestaetigung" (``invoices.prefill_invoice_from_order_confirmation``)
* Buchhaltung -> "Aus Lieferschein" (``invoices.prefill_invoice_from_delivery_note``)
* automatisch beim Warenausgang (``warehouse._auto_create_outgoing_invoice``)

Bis 2026-12-09 schrieb jede ihre Rechnungsposition von Hand, zusammen fuenfmal
dieselbe Feldliste. Die Kopien liefen auseinander: ein Feld, das an einer
Stelle dazukam, fehlte an den anderen (Preis, USt-ID, Angaben aus dem
Laufzettel - jeweils erst an einer Stelle gemerkt). Hier steht die Liste
einmal.

Der Umbau selbst hat kein Verhalten geaendert. Danach (ebenfalls 2026-12-09)
ist die automatische Rechnung in fuenf Punkten an die Vorbelegungen
angeglichen worden, die auf ihrem PDF fehlten: Template-Werte, Skonto,
Lieferschein-Nummer, "Bestellt am" und die Positions-ID, an der die Zeile
"Bestellmenge" haengt. Ihre uebrigen Eigenheiten (``position_automatisch``:
``unit``/``unit_price``, Spezifikation zuerst aus dem Angebot, eigene Regel
fuer die Artikelnummer) sind geblieben - jede ist eine eigene Entscheidung.

Der Preis kommt in jedem Fall aus ``utils/pricing.invoice_position_price`` -
``tests/test_rechnungsbetrag.py`` haelt das fest.
"""
from datetime import datetime, timedelta

from models.enums import PaymentTerms
from utils.pricing import effective_quantity, invoice_position_price

from .business import get_skonto_config
from .confirmations import angebotsposition, versandte_menge
from .laufzettel import kundenreferenz, rechnungsangaben
from .pricing import rechnungsfracht

#: Was eine Rechnungsposition von der Ware beschreibt. **Die eine Liste** -
#: wer ein Feld ergaenzt, tut es hier, und alle Wege haben es.
SPEZIFIKATION = (
    "width", "length", "weight_per_1000", "material", "material_thickness",
    "material_look", "compound_materials", "print_sides", "color_count",
    "print_motif", "bottom_width", "bottom_fold", "header_size",
    "side_pocket", "folds", "flap", "cliche_costs",
)

#: Der Steuersatz der Rechnungsposition. Das Angebot fuehrt ihn nur auf
#: Belegebene (CLAUDE.md 5.6b); bis das entschieden ist, steht er wenigstens
#: an einer Stelle statt an sechs.
STEUERSATZ = 19.0


def _beschreibung_der_ware(quelle: dict) -> dict:
    """Spezifikation und Template-Werte einer Position, fuers Formular."""
    return {
        **{feld: quelle.get(feld) for feld in SPEZIFIKATION},
        # Produkt-Template (dynamisch)
        "template_id": quelle.get("template_id"),
        "template_version": quelle.get("template_version"),
        "template_values": quelle.get("template_values") or {},
    }


def position_aus_ab(ab_position: dict) -> dict:
    """Eine Rechnungsposition aus einer AB-Position: die **freigegebene**
    Menge (``effective_quantity``) zum Preis der AB."""
    preis, betrag = invoice_position_price(ab_position)
    return {
        "article_id": ab_position.get("article_id", ""),
        "article_name": ab_position.get("article_name", ""),
        "article_number": ab_position.get("article_number", ""),
        "variant_id": ab_position.get("variant_id", ""),
        "variant_number": ab_position.get("variant_number", ""),
        "quantity": effective_quantity(ab_position),
        "price_per_1000": preis,
        "total_price": betrag,
        "tax_rate": STEUERSATZ,
        **_beschreibung_der_ware(ab_position),
        # Nicht auf dem Rechnungs-PDF; die Gutschrift liest sie von der
        # Rechnungsposition (CLAUDE.md 5.6d).
        "customer_article_number": ab_position.get("customer_article_number"),
        # Angebots-Positionsnummer der AB-Position: darueber finden Storno-
        # und Gutschrift-PDF die Bestellmenge (CLAUDE.md 5.6e).
        "quote_position_number": angebotsposition(ab_position),
    }


def position_aus_versand(verpackung: dict, ab_position: dict | None) -> dict:
    """Eine Rechnungsposition aus versandter Ware: die **versandte** Menge
    (``versandte_menge``) zum Preis ihrer AB-Position.

    Ohne eindeutige AB-Position (``ab_position_zur_verpackung``, AUDIT.md #67)
    bleibt der Preis 0 und ``positions_without_price`` meldet die Zeile -
    geraten wird nicht. Die Beschreibung kommt dann von der
    Verpackungsposition, die nur Masse und Artikel traegt.
    """
    ab = ab_position or {}
    menge = versandte_menge(verpackung)
    preis, betrag = invoice_position_price(ab_position, menge) if ab_position else (0, 0)
    return {
        "article_id": verpackung.get("article_id", ""),
        "article_name": verpackung.get("article_name", ""),
        "article_number": verpackung.get("article_number") or ab.get("article_number", ""),
        "variant_id": verpackung.get("variant_id") or ab.get("variant_id", ""),
        "variant_number": verpackung.get("variant_number") or ab.get("variant_number", ""),
        "quantity": menge,
        "price_per_1000": preis,
        "total_price": betrag,
        "tax_rate": STEUERSATZ,
        **_beschreibung_der_ware(ab_position or verpackung),
        # Nur aus der AB-Position (CLAUDE.md 5.6d).
        "customer_article_number": ab.get("customer_article_number"),
        "quote_position_number": angebotsposition(ab_position) if ab_position else None,
    }


def position_aus_lieferschein(lieferschein_position: dict) -> dict:
    """Letzter Rueckfall: ein Lieferschein ohne Verpackungspositionen und ohne
    AB. Es gibt dann weder Preis noch Spezifikation."""
    return {
        "article_id": lieferschein_position.get("article_id", ""),
        "article_name": lieferschein_position.get("article_name", ""),
        "article_number": lieferschein_position.get("article_number", ""),
        "quantity": lieferschein_position.get("quantity", 0),
        "price_per_1000": 0,
        "total_price": 0,
        "tax_rate": STEUERSATZ,
    }


def kunden_artikelnummer(ab_position: dict, angebot_position: dict) -> dict:
    """Die Kunden-Artikelnummer fuer die Rechnungsposition - ``{}`` ohne.

    **Die AB vor dem Angebot**, anders als die Spezifikation: die Nummer
    laesst sich auf der AB nachtragen (CLAUDE.md 5.15), die spaetere Angabe
    gilt. Nicht auf dem Rechnungs-PDF; die Gutschrift liest sie von der
    Rechnungsposition (CLAUDE.md 5.6d).
    """
    nummer = ((ab_position or {}).get("customer_article_number")
              or (angebot_position or {}).get("customer_article_number"))
    return {"customer_article_number": nummer} if nummer else {}


def position_automatisch(*, ab_position: dict | None, verpackung: dict | None = None,
                         angebot_position: dict | None = None,
                         artikel: dict | None = None) -> dict:
    """Die Position der **automatischen** Rechnung beim Warenausgang, in ihrer
    bisherigen Form.

    Mit ``verpackung`` die versandte Menge, ohne die freigegebene der AB
    (Rueckfall fuer eine Fracht ohne Verpackungspositionen).

    Sie weicht von den beiden Vorbelegungen ab, und zwar so wie vor dem Umbau:

    * die Spezifikation zuerst aus der **Angebots**position, dann aus der AB,
      und nur gesetzte Felder; dazu ``decorations``;
    * keine ``variant_id``/``variant_number``;
    * ``unit`` und ``unit_price``;
    * die Artikelnummer nach eigener Regel (Artikel der AB, Produktstamm).
    """
    ab = ab_position or {}
    angebot = angebot_position or {}
    produkt = artikel or {}
    if verpackung is not None:
        artikel_id = verpackung.get("article_id")
        name = verpackung.get("article_name") or ab.get("article_name") or produkt.get("name", "Artikel")
        # Kommissionierte Menge, sonst die Menge der Position - nie ein
        # Feld `quantity`, das es an der Verpackungsposition nicht gibt.
        menge = versandte_menge(verpackung)
    else:
        artikel_id = ab.get("article_id")
        name = ab.get("article_name") or produkt.get("name", "Artikel")
        menge = effective_quantity(ab)
    # Ohne eindeutige AB-Position bleibt der Preis leer und
    # `positions_without_price` meldet die Zeile - geraten wird nicht.
    preis, betrag = invoice_position_price(ab, menge)
    position = {
        "article_id": artikel_id,
        "article_name": name,
        "article_number": (ab.get("variant_number") or produkt.get("article_number")
                           or ab.get("article_number")),
        "quantity": menge,
        "unit": "Stk.",
        "unit_price": preis / 1000 if preis else 0,
        "price_per_1000": preis,
        "total_price": betrag,
        "tax_rate": STEUERSATZ,
        # Angebots-Positionsnummer der AB-Position: darueber findet das
        # Storno-PDF die Bestellmenge (CLAUDE.md 5.6e).
        "quote_position_number": angebotsposition(ab),
    }
    for feld in (*SPEZIFIKATION, "decorations"):
        wert = angebot.get(feld) or ab.get(feld)
        if wert is not None:
            position[feld] = wert
    # Die Template-Werte (Stanzung, Buendelung ...) samt Template und Version,
    # aus derselben Quelle wie die Spezifikation: Angebot vor AB. Bis
    # 2026-12-09 fehlten sie - die automatische Rechnung zeigte auf dem PDF
    # nur Masse, Material und Druck, die aus dem Lieferschein angelegte
    # dagegen jedes Merkmal.
    quelle = angebot if angebot.get("template_values") else ab
    if quelle.get("template_values"):
        position["template_id"] = quelle.get("template_id")
        position["template_version"] = quelle.get("template_version")
        position["template_values"] = quelle["template_values"]
    position.update(kunden_artikelnummer(ab, angebot))
    return position


def skonto_angaben(zahlungsziel, rechnungsdatum: datetime) -> dict:
    """``skonto_days``, ``skonto_percentage`` und ``skonto_deadline`` einer
    Rechnung - die Regel aus ``get_skonto_config``, die Frist ab dem
    Rechnungsdatum als ISO-Text, wie ``create_invoice`` sie schreibt.

    Fuer die automatische Rechnung beim Warenausgang: sie schreibt ihr
    Dokument selbst und liess das Skonto bis 2026-12-09 weg. Dem Kunden stand
    damit "zahlbar bis" ohne sein Skonto auf der Rechnung, und der
    Zahlungsdialog bot es nicht an (``skonto_gilt`` liest diese Felder).
    Ein unbekanntes Zahlungsziel heisst: kein Skonto.
    """
    try:
        regel = get_skonto_config(PaymentTerms(zahlungsziel))
    except ValueError:
        regel = {"skonto_days": None, "skonto_percentage": None}
    tage = regel.get("skonto_days")
    return {
        "skonto_days": tage,
        "skonto_percentage": regel.get("skonto_percentage"),
        "skonto_deadline": (rechnungsdatum + timedelta(days=tage)).isoformat() if tage else None,
    }


def bestellt_am(ab: dict | None):
    """"Bestellt am" einer Rechnung: das Datum der AB, wie in
    ``kopfangaben``. Als ``datetime`` oder ``None`` - ein Datum als Text aus
    Altbestand wird gelesen, ein unlesbares faellt weg (das Feld ist ein
    Datum, CLAUDE.md 5.10)."""
    wert = (ab or {}).get("confirmation_date") or (ab or {}).get("created_at")
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert.replace("Z", "+00:00"))
        except ValueError:
            return None
    return wert if isinstance(wert, datetime) else None


async def kopfangaben(db, *, ab: dict | None, kunde: dict | None,
                      laufzettel: dict | None, referenzbelege=()) -> dict:
    """Was beide Vorbelegungen ueber den Positionen gleich fuellen.

    * Lieferbedingung, Zahlungstext, "Bestellt von", USt-ID und Referenz aus
      ``rechnungsangaben`` - **Laufzettel vor Kundenstamm** (CLAUDE.md 5.13).
      Die Referenz sucht ``kundenreferenz`` im Laufzettel, sonst in den
      ``referenzbelege``.
    * Der Vorgangsbezug. Ohne ihn ist die Rechnung ein Beleg ohne
      Vorgeschichte: der Laufzettel wird ueber ``sales_quote_id`` gefunden,
      und die Suche der Uebersicht greift auf den Kundennamen zu.
    * Die Fracht als **Vorschlag**, nur auf der ersten Rechnung des Auftrags
      (``rechnungsfracht``). Nicht ``ab["transport_costs"]``: ab der
      Freigrenze liefert das Haus frei (CLAUDE.md 5.6b).
    * Das Zahlungsziel des Kunden - es entscheidet ueber Faelligkeit **und**
      Skontofrist.
    * Kein Foliengewicht: das PDF rechnet es aus den Positionen (Entscheidung
      des Betreibers, CLAUDE.md 5.6f).
    """
    beleg = ab or {}
    angaben = rechnungsangaben(
        laufzettel, kunde, referenz=await kundenreferenz(db, laufzettel, *referenzbelege))
    fracht, fracht_schon = await rechnungsfracht(db, ab)
    return {
        "ordered_by": angaben["ordered_by"],
        "ordered_date": beleg.get("confirmation_date") or beleg.get("created_at"),
        "customer_vat_id": angaben["customer_vat_id"],
        "delivery_terms": angaben["delivery_terms"],
        "payment_method_text": angaben["payment_method_text"],
        "foil_weight": "",
        "internal_reference": angaben["internal_reference"],
        "order_confirmation_number": beleg.get("confirmation_number", ""),
        "sales_quote_id": beleg.get("sales_quote_id") or beleg.get("quote_id") or "",
        "quote_number": beleg.get("quote_number", ""),
        "order_number": beleg.get("order_number", ""),
        "transport_costs": fracht,
        "fracht_bereits_berechnet": fracht_schon,
        "transport_provider": beleg.get("transport_provider"),
        "payment_terms": (kunde or {}).get("payment_terms") or "net_30",
    }
