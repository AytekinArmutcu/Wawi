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

Der Umbau selbst hat kein Verhalten geaendert. Danach (ebenfalls 2026-12-09,
mit dem Nutzer entschieden) ist die automatische Rechnung in zwei Schritten
angeglichen worden:

* Auf ihrem PDF fehlten Template-Werte, Skonto, Lieferschein-Nummer,
  "Bestellt am" und die Positions-ID, an der die Zeile "Bestellmenge" haengt.
* Sie baut ihre Positionen seitdem **genau wie die Vorbelegung aus dem
  Lieferschein** (``position_aus_versand``, sonst ``position_aus_ab``). Ihre
  eigene Form gibt es nicht mehr: die Spezifikation kam zuerst aus dem
  Angebot, die Artikelnummer nach eigener Regel, dazu ``unit``/``unit_price``
  und die Schmueckungen.

**Schmueckungen stehen auf keiner Rechnung** (Entscheidung des Nutzers). Das
Formular kannte sie nie; nur die automatische Rechnung uebernahm sie.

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


def _plz_ort(adresse: dict, plz_feld: str = "postal_code", ort_feld: str = "city") -> str:
    """"20457 Hamburg" - ohne ein woertliches "None", wenn eines fehlt."""
    plz = adresse.get(plz_feld) or (adresse.get("zip") if plz_feld == "postal_code" else None)
    return " ".join(str(teil) for teil in (plz, adresse.get(ort_feld)) if teil).strip()


def lieferadresse_des_kunden(kunde: dict | None) -> dict:
    """Die Lieferadresse einer Rechnung aus dem Kundenstamm: die **erste
    Lieferadresse**, sonst die Rechnungsanschrift (CLAUDE.md 5.13).

    Die PLZ heisst im Adressmodell ``postal_code``; ``zip`` bleibt als
    Rueckfall fuer Altbestand.
    """
    leer = {"delivery_address_name": "", "delivery_address_street": "",
            "delivery_address_city": "", "delivery_address_country": ""}
    if not kunde:
        return leer
    adressen = kunde.get("delivery_addresses") or []
    if adressen:
        adresse = adressen[0]
        name = adresse.get("company") or adresse.get("name") or kunde.get("company") or ""
    else:
        adresse = kunde.get("billing_address") or {}
        name = (kunde.get("company")
                or f'{kunde.get("first_name", "")} {kunde.get("last_name", "")}'.strip())
    return {
        "delivery_address_name": name,
        "delivery_address_street": adresse.get("street", ""),
        "delivery_address_city": _plz_ort(adresse),
        "delivery_address_country": adresse.get("country", ""),
    }


def lieferadresse_des_lieferscheins(lieferschein: dict, kunde: dict | None) -> dict:
    """Die Lieferadresse einer Rechnung aus ihrem Lieferschein - **dieselbe
    Regel wie auf dem Lieferschein-PDF** (``logistics._lieferschein_empfaenger``).

    Traegt der Lieferschein eine Anschrift, gilt sie. Steht dort gar keine
    (eine Fracht ohne Lieferadresse), gilt die des Kunden. Bis 2026-12-09
    schrieb die Vorbelegung dann woertlich "None None" als Lieferort.
    """
    if any(lieferschein.get(f) for f in ("recipient_address", "recipient_zip", "recipient_city")):
        return {
            "delivery_address_name": lieferschein.get("recipient_name") or "",
            "delivery_address_street": lieferschein.get("recipient_address") or "",
            "delivery_address_city": _plz_ort(lieferschein, "recipient_zip", "recipient_city"),
            "delivery_address_country": lieferschein.get("recipient_country") or "",
        }
    adresse = lieferadresse_des_kunden(kunde)
    if lieferschein.get("recipient_name"):
        adresse["delivery_address_name"] = lieferschein["recipient_name"]
    if not adresse["delivery_address_country"]:
        adresse["delivery_address_country"] = lieferschein.get("recipient_country") or ""
    return adresse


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
