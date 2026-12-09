"""
Der Rechnungsentwurf aus einem Vorgangsbeleg: eine Feldliste fuer drei Wege
(`routes/helpers/rechnungsentwurf`, 2026-12-09).

Vorher schrieben die Vorbelegung aus der AB, die aus dem Lieferschein und die
automatische Rechnung beim Warenausgang ihre Position je selbst hin, zusammen
fuenfmal. Seit dem Umbau bauen alle drei ueber dieselben Bausteine; die
automatische Rechnung entsteht genau wie die Vorbelegung aus dem Lieferschein.

Hier steht, was die Bausteine zusagen - und Sucher, die eine weitere Kopie
der Feldliste, einen zweiten Steuersatz oder eine eigene Form der
automatischen Rechnung melden.
"""
import ast
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "nur-fuer-den-testimport-0123456789abcdef")

from routes.helpers import rechnungsentwurf  # noqa: E402
from routes.helpers.rechnungsentwurf import (  # noqa: E402
    SPEZIFIKATION, STEUERSATZ, bestellt_am, lieferadresse_des_kunden,
    lieferadresse_des_lieferscheins, position_aus_ab, position_aus_lieferschein,
    position_aus_versand, skonto_angaben,
)

BACKEND = Path(__file__).resolve().parent.parent

AB_POSITION = {
    "id": "ab-pos-1", "position_number": 1, "quote_position_number": 2,
    "article_id": "art-1", "article_name": "Flachbeutel", "article_number": "",
    "variant_id": "var-1", "variant_number": "1234567",
    "quantity": 10000, "price_per_1000": 95.0,
    "width": 200.0, "length": 300.0, "flap": 50.0, "material": "ldpe",
    "material_thickness": 50.0, "material_look": "transparent",
    "print_sides": "one_sided", "color_count": "fz", "print_motif": "logo",
    "cliche_costs": 120.0, "compound_materials": [{"material": "pet", "thickness": 12}],
    "template_id": "tpl-1", "template_version": 2, "template_values": {"stanzung": "euroloch"},
    "customer_article_number": "KA-77",
    "decorations": {"material": "lebensmittelecht"},
}
VERPACKUNG = {"article_id": "art-1", "article_name": "Flachbeutel 200x300", "width": 1.0,
              "quantity_production": 9500, "quantity_packed": 9000}


# ---------------------------------------------------------------------------
# Die Positionen
# ---------------------------------------------------------------------------

def test_position_aus_ab_nimmt_die_freigegebene_menge_und_alle_angaben():
    p = position_aus_ab(dict(AB_POSITION, selected_quantity=20000))
    assert p["quantity"] == 20000, "die freigegebene Menge, nicht die angebotene"
    assert p["price_per_1000"] == 95.0 and p["total_price"] == 1900.0
    assert p["tax_rate"] == STEUERSATZ == 19.0
    for feld in SPEZIFIKATION:
        assert p[feld] == AB_POSITION.get(feld), feld
    assert p["template_id"] == "tpl-1" and p["template_version"] == 2
    assert p["template_values"] == {"stanzung": "euroloch"}
    assert p["customer_article_number"] == "KA-77"
    assert p["quote_position_number"] == 2
    assert (p["variant_id"], p["variant_number"]) == ("var-1", "1234567")


def test_position_aus_versand_nimmt_die_versandte_menge_zum_preis_der_ab():
    p = position_aus_versand(VERPACKUNG, AB_POSITION)
    assert p["quantity"] == 9000, "kommissioniert, nicht bestellt"
    assert p["price_per_1000"] == 95.0 and p["total_price"] == 855.0
    # Name von der Verpackungsposition, die Beschreibung der Ware aus der AB.
    assert p["article_name"] == "Flachbeutel 200x300"
    assert p["width"] == 200.0 and p["template_values"] == {"stanzung": "euroloch"}
    assert p["variant_number"] == "1234567"
    assert p["customer_article_number"] == "KA-77" and p["quote_position_number"] == 2


def test_position_aus_versand_ohne_ab_position_raet_keinen_preis():
    """Ohne eindeutige AB-Position (AUDIT.md #67) bleibt der Preis 0 - die
    Zeile wird gemeldet, statt einen Preis zu raten."""
    p = position_aus_versand(VERPACKUNG, None)
    assert (p["price_per_1000"], p["total_price"]) == (0, 0)
    assert p["quantity"] == 9000 and p["width"] == 1.0
    assert p["customer_article_number"] is None and p["quote_position_number"] is None
    assert p["template_values"] == {}


def test_beide_wege_haben_dieselben_felder():
    assert set(position_aus_ab(AB_POSITION)) == set(position_aus_versand(VERPACKUNG, AB_POSITION))


def test_position_aus_lieferschein_ist_der_letzte_rueckfall():
    p = position_aus_lieferschein({"article_id": "a", "article_name": "X", "quantity": 7})
    assert p == {"article_id": "a", "article_name": "X", "article_number": "", "quantity": 7,
                 "price_per_1000": 0, "total_price": 0, "tax_rate": STEUERSATZ}


def test_keine_schmueckung_auf_der_rechnung():
    """Entscheidung des Nutzers (2026-12-09): Schmueckungen stehen auf keiner
    Rechnung. Das Formular kannte sie nie; nur die automatische Rechnung
    uebernahm sie bis dahin von der Angebotsposition."""
    assert "decorations" not in SPEZIFIKATION
    for position in (position_aus_ab(AB_POSITION), position_aus_versand(VERPACKUNG, AB_POSITION)):
        assert "decorations" not in position


# ---------------------------------------------------------------------------
# Die automatische Rechnung entsteht wie die aus dem Lieferschein
# ---------------------------------------------------------------------------

def _rumpf(datei: str, funktion: str) -> str:
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    knoten = next(k for k in ast.walk(ast.parse(quelle))
                  if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name == funktion)
    return ast.get_source_segment(quelle, knoten)


def test_automatische_rechnung_hat_keine_eigene_form_mehr():
    """Bis 2026-12-09 baute sie ihre Position selbst: Spezifikation zuerst aus
    dem Angebot, eigene Regel fuer Artikelnummer und Name, `unit`,
    `unit_price`, Schmueckungen - und ohne Template-Werte. Jetzt dieselben
    Bausteine und derselbe Abschluss wie im Formular."""
    rumpf = _rumpf("routes/warehouse.py", "_auto_create_outgoing_invoice")
    assert "position_aus_versand(" in rumpf and "position_aus_ab(" in rumpf
    assert "await positionen_abschliessen(db, invoice_items)" in rumpf
    for alt in ("position_automatisch", "sales_quotes", "articles_map", "unit_price", "decorations"):
        assert alt not in rumpf, f"die automatische Rechnung fuehrt wieder {alt}"
    assert not hasattr(rechnungsentwurf, "position_automatisch")
    # Das Kennzeichen "Preis fehlt" ist fuers Formular, nicht fuer den Beleg.
    assert 'inv_item.pop("price_missing", None)' in rumpf


def test_vorbelegungen_und_automatik_schliessen_an_derselben_stelle_ab():
    for funktion in ("prefill_invoice_from_delivery_note", "prefill_invoice_from_order_confirmation"):
        assert "await positionen_abschliessen(db, invoice_items)" in _rumpf("routes/invoices.py", funktion)
    abschluss = _rumpf("routes/invoices.py", "positionen_abschliessen")
    assert "build_article_description(item, db)" in abschluss
    assert "resolve_article_number(item, db)" in abschluss


# ---------------------------------------------------------------------------
# Die Lieferadresse
# ---------------------------------------------------------------------------

KUNDE = {
    "company": "Nordwind Feinkost GmbH",
    "billing_address": {"street": "Großer Burstah 21", "postal_code": "20457", "city": "Hamburg",
                        "country": "Deutschland"},
    "delivery_addresses": [{"company": "Zentrallager Billbrook", "street": "Pinkertweg 18",
                            "postal_code": "22113", "city": "Hamburg", "country": "Deutschland"}],
}


def test_lieferadresse_des_kunden_erste_lieferadresse_sonst_rechnungsanschrift():
    assert lieferadresse_des_kunden(KUNDE) == {
        "delivery_address_name": "Zentrallager Billbrook", "delivery_address_street": "Pinkertweg 18",
        "delivery_address_city": "22113 Hamburg", "delivery_address_country": "Deutschland"}
    ohne = {k: v for k, v in KUNDE.items() if k != "delivery_addresses"}
    assert lieferadresse_des_kunden(ohne) == {
        "delivery_address_name": "Nordwind Feinkost GmbH", "delivery_address_street": "Großer Burstah 21",
        "delivery_address_city": "20457 Hamburg", "delivery_address_country": "Deutschland"}
    privat = {"first_name": "Carla", "last_name": "Klein", "billing_address": {"city": "Kiel"}}
    assert lieferadresse_des_kunden(privat)["delivery_address_name"] == "Carla Klein"
    assert lieferadresse_des_kunden(privat)["delivery_address_city"] == "Kiel"
    assert set(lieferadresse_des_kunden(None).values()) == {""}


def test_altbestand_mit_zip_statt_postal_code():
    kunde = {"company": "Alt GmbH", "billing_address": {"zip": "10115", "city": "Berlin"}}
    assert lieferadresse_des_kunden(kunde)["delivery_address_city"] == "10115 Berlin"


def test_lieferschein_mit_anschrift_gilt():
    lieferschein = {"recipient_name": "Filiale Nord", "recipient_address": "Hafenstraße 1",
                    "recipient_zip": "24103", "recipient_city": "Kiel", "recipient_country": "Deutschland"}
    assert lieferadresse_des_lieferscheins(lieferschein, KUNDE) == {
        "delivery_address_name": "Filiale Nord", "delivery_address_street": "Hafenstraße 1",
        "delivery_address_city": "24103 Kiel", "delivery_address_country": "Deutschland"}


def test_lieferschein_ohne_anschrift_nimmt_die_des_kunden():
    """Eine Fracht ohne Lieferadresse: bis 2026-12-09 stand als Lieferort
    woertlich "None None" auf der Rechnung. Jetzt die Regel des
    Lieferschein-PDFs (`logistics._lieferschein_empfaenger`)."""
    lieferschein = {"recipient_name": "Nordwind Feinkost GmbH", "recipient_address": None,
                    "recipient_zip": None, "recipient_city": None, "recipient_country": "Deutschland"}
    adresse = lieferadresse_des_lieferscheins(lieferschein, KUNDE)
    assert adresse == {
        "delivery_address_name": "Nordwind Feinkost GmbH", "delivery_address_street": "Pinkertweg 18",
        "delivery_address_city": "22113 Hamburg", "delivery_address_country": "Deutschland"}
    assert "None" not in " ".join(adresse.values())


def test_kein_woertliches_none_bei_halber_anschrift():
    lieferschein = {"recipient_address": "Hafenstraße 1", "recipient_zip": None, "recipient_city": "Kiel"}
    adresse = lieferadresse_des_lieferscheins(lieferschein, None)
    assert adresse["delivery_address_city"] == "Kiel"
    assert "None" not in " ".join(adresse.values())
    assert set(lieferadresse_des_lieferscheins({}, None).values()) == {""}


def test_dieselbe_regel_wie_das_lieferschein_pdf():
    """Beide entscheiden an denselben drei Feldern, ob der Lieferschein eine
    Anschrift traegt."""
    felder = '("recipient_address", "recipient_zip", "recipient_city")'
    assert felder in _rumpf("routes/logistics.py", "_lieferschein_empfaenger")
    assert felder in _rumpf("routes/helpers/rechnungsentwurf.py", "lieferadresse_des_lieferscheins")


# ---------------------------------------------------------------------------
# Skonto und "Bestellt am" der automatischen Rechnung
# ---------------------------------------------------------------------------

JETZT = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


def test_skonto_aus_dem_zahlungsziel():
    """Dieselbe Regel wie beim Anlegen ueber das Formular (`get_skonto_config`):
    14 Tage 2 % bei 30 und 60 Tagen netto."""
    for ziel in ("net_30", "net_60"):
        angaben = skonto_angaben(ziel, JETZT)
        assert (angaben["skonto_days"], angaben["skonto_percentage"]) == (14, 2.0), ziel
        assert angaben["skonto_deadline"] == "2026-12-23T10:00:00+00:00"


def test_kein_skonto_bei_kurzem_ziel_vorkasse_und_unbekanntem_wert():
    for ziel in ("net_14", "net_7", "immediate", "prepayment", "30 Tage netto", "", None):
        assert skonto_angaben(ziel, JETZT) == {
            "skonto_days": None, "skonto_percentage": None, "skonto_deadline": None}, ziel


def test_skonto_stimmt_mit_dem_formularweg_ueberein():
    """`create_invoice` rechnet die Frist selbst; liefe das auseinander, stuende
    auf zwei Rechnungen desselben Kunden ein verschiedenes Skonto."""
    from models.enums import PaymentTerms
    from routes.helpers import get_skonto_config
    for ziel in PaymentTerms:
        regel = get_skonto_config(ziel)
        frist = (JETZT + timedelta(days=regel["skonto_days"])).isoformat() if regel["skonto_days"] else None
        assert skonto_angaben(ziel.value, JETZT) == {**regel, "skonto_deadline": frist}, ziel


def test_bestellt_am_ist_das_datum_der_ab():
    tag = datetime(2026, 12, 1, 8, 0)
    assert bestellt_am({"confirmation_date": tag, "created_at": JETZT}) == tag
    assert bestellt_am({"created_at": JETZT}) == JETZT
    # Altbestand mit einem Datum als Text wird gelesen, Unlesbares faellt weg.
    assert bestellt_am({"created_at": "2026-12-01T08:00:00"}) == tag
    assert bestellt_am({"created_at": "irgendwann"}) is None
    assert bestellt_am(None) is None and bestellt_am({}) is None


# ---------------------------------------------------------------------------
# Eine Liste, nicht sechs
# ---------------------------------------------------------------------------

AUFRUFER = (("routes/invoices.py", "prefill_invoice_from_delivery_note"),
            ("routes/invoices.py", "prefill_invoice_from_order_confirmation"),
            ("routes/warehouse.py", "_auto_create_outgoing_invoice"))


def test_kein_weg_fuehrt_eine_eigene_feldliste():
    """Wer ein Feld der Ware ergaenzt, tut es in `SPEZIFIKATION`. Steht eines
    davon wieder woertlich in einem der drei Wege, ist eine Kopie entstanden."""
    for datei, funktion in AUFRUFER:
        rumpf = _rumpf(datei, funktion)
        kopiert = [f for f in SPEZIFIKATION if f'"{f}"' in rumpf or f"'{f}'" in rumpf]
        assert not kopiert, f"{funktion} nennt {kopiert} neben dem Baustein"
        assert "19.0" not in rumpf, f"{funktion} setzt den Steuersatz selbst"


def test_der_steuersatz_steht_einmal():
    baustein = (BACKEND / "routes/helpers/rechnungsentwurf.py").read_text(encoding="utf-8")
    assert baustein.count("19.0") == 1
    assert baustein.count('"tax_rate": STEUERSATZ') == 3   # je Baustein einmal


def test_der_sucher_erkennt_eine_kopie():
    """Der Sucher oben an einem Rumpf, wie er vor dem Umbau aussah."""
    alt = 'item = {"width": src.get("width"), "tax_rate": 19.0}'
    assert [f for f in SPEZIFIKATION if f'"{f}"' in alt] == ["width"] and "19.0" in alt
