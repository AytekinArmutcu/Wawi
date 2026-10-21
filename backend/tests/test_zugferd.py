"""ZUGFeRD 2.0 BASIC: XML-Inhalt, Steuerfälle und PDF/A-3-Hülle.

Reine Modultests — der Generator hat keinen DB-Zugriff. Die PDF-Tests
brauchen ein funktionsfähiges WeasyPrint (im Container gegeben) und
überspringen sich, wo es fehlt.
"""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from einvoice_generator import (  # noqa: E402
    PROFILE_URN, TYPE_CODE_CREDIT_NOTE, TYPE_CODE_INVOICE, create_einvoice_generator,
)
from utils.tax import resolve_tax_case, tax_hints  # noqa: E402

COMPANY = {
    "company_name": "ENOL GmbH", "street": "Musterweg 1", "postal_code": "40210",
    "city": "Düsseldorf", "country": "Deutschland", "vat_id": "DE123456789",
    "tax_number": "133/8150/1234", "iban": "DE02120300000000202051",
    "bic": "BYLADEM1001", "bank_name": "Testbank",
}

CUSTOMER_DE = {
    "id": "c1", "company": "Müller Verpackungen GmbH", "vat_id": "DE111111111",
    "billing_address": {"street": "Hauptstr. 3", "postal_code": "50667",
                        "city": "Köln", "country": "Deutschland"},
}
CUSTOMER_NL = {
    "id": "c2", "company": "Van den Berg BV", "is_vat_free": True, "vat_id": "NL987654321B01",
    "billing_address": {"street": "Kade 9", "postal_code": "1011AA",
                        "city": "Amsterdam", "country": "Niederlande"},
}
CUSTOMER_TR = {
    "id": "c3", "company": "Özdemir Plastik", "is_vat_free": True,
    "billing_address": {"street": "Cad 5", "postal_code": "34000",
                        "city": "Istanbul", "country": "Türkei"},
}

MULTIPLIERS = {"fz2": 2}


def _invoice(**overrides):
    invoice = {
        "invoice_number": "AR-2026-00042",
        "invoice_date": "2026-08-12T00:00:00",
        "due_date": "2026-09-11T00:00:00",
        "order_number": "BEST-2026-00007",
        "items": [
            {"article_name": "Flachbeutel", "quantity": 10000, "price_per_1000": 88.0,
             "total_price": 880.0, "tax_rate": 19, "cliche_costs": 100.0, "color_count": "fz2"},
            {"article_name": "Standbodenbeutel", "quantity": 5000, "price_per_1000": 20.0,
             "total_price": 100.0, "tax_rate": 7},
        ],
    }
    invoice.update(overrides)
    return invoice


def _xml(customer=CUSTOMER_DE, invoice=None, **kwargs):
    return create_einvoice_generator().build_xml(
        invoice or _invoice(), company=COMPANY, customer=customer,
        cliche_multipliers=MULTIPLIERS, **kwargs,
    ).decode("utf-8")


def _values(xml: str, tag: str) -> list:
    return re.findall(rf"<ram:{tag}[^>]*>([^<]*)</ram:{tag}>", xml)


# --------------------------------------------------------------- Beträge

def test_klischee_ist_eine_eigene_position():
    """Ohne Klischeezeile wiese die XML weniger aus als das PDF daneben."""
    xml = _xml()
    assert _values(xml, "LineTotalAmount")[:3] == ["880.00", "200.00", "100.00"]
    # 100,00 Grundbetrag × Faktor 2 der Farbanzahl
    assert "Klischeekosten pro Farbe zu Flachbeutel (Faktor 2)" in xml


def test_preis_je_1000_statt_gerundetem_stueckpreis():
    """88,00 € je 1.000 würde als Stückpreis zu 0,09 € und die Summe zu 900 €."""
    xml = _xml()
    assert "<ram:ChargeAmount>88.00</ram:ChargeAmount>" in xml
    basis = re.search(r'<ram:BasisQuantity unitCode="H87">([\d.]+)</ram:BasisQuantity>', xml)
    assert basis and float(basis.group(1)) == 1000.0


def test_summen_stimmen_mit_den_positionen_ueberein():
    xml = _xml()
    assert _values(xml, "TaxBasisTotalAmount") == ["1180.00"]
    # 19 % auf 1.080,00 (880 + 200 Klischee) + 7 % auf 100,00
    assert _values(xml, "TaxTotalAmount") == ["212.20"]
    assert _values(xml, "GrandTotalAmount") == ["1392.20"]
    assert _values(xml, "DuePayableAmount") == ["1392.20"]


# ----------------------------------------------------------- Steuerfälle

def test_inland_zwei_steuergruppen():
    xml = _xml(CUSTOMER_DE)
    rates = _values(xml, "RateApplicablePercent")
    # drei Positionen + zwei Kopfgruppen
    assert rates.count("19.00") == 3 and rates.count("7.00") == 2
    assert set(_values(xml, "CategoryCode")) == {"S"}


def test_innergemeinschaftliche_lieferung():
    xml = _xml(CUSTOMER_NL)
    assert set(_values(xml, "CategoryCode")) == {"K"}
    assert _values(xml, "TaxTotalAmount") == ["0.00"]
    assert _values(xml, "GrandTotalAmount") == ["1180.00"]
    assert "VATEX-EU-IC" in xml
    assert "innergemeinschaftliche Lieferung" in xml


def test_ausfuhr_drittland():
    xml = _xml(CUSTOMER_TR)
    assert set(_values(xml, "CategoryCode")) == {"G"}
    assert "VATEX-EU-G" in xml
    assert _values(xml, "GrandTotalAmount") == ["1180.00"]


def test_unbekanntes_land_wird_nicht_zu_deutschland_geraten():
    """Ein stillschweigend auf DE geratenes Land kippt die Steuerbefreiung."""
    case = resolve_tax_case(0, {"is_vat_free": True, "billing_address": {"country": "Absurdistan"}})
    assert case.category_code == "E"
    errors = create_einvoice_generator().validate(
        _invoice(), company=COMPANY,
        customer={"company": "X", "billing_address": {"postal_code": "1", "city": "Y", "country": "Absurdistan"}},
    )
    assert any("Land" in e for e in errors)


def test_hinweis_bei_eu_kunde_ohne_mwst_frei():
    hints = tax_hints(_invoice()["items"], {**CUSTOMER_NL, "is_vat_free": False})
    assert any("nicht als MwSt-frei" in h for h in hints)


# ---------------------------------------------------------------- Parteien

def test_kaeufer_traegt_den_firmennamen():
    """Das Kundenmodell führt die Firma unter `company`, nicht `company_name`."""
    xml = _xml(CUSTOMER_DE)
    buyer = xml.split("<ram:BuyerTradeParty>")[1]
    assert "Müller Verpackungen GmbH" in buyer
    assert "DE111111111" in buyer


def test_profil_ist_zugferd_basic():
    """Die Kennung des Profils BASIC (BT-24) - bis 2026-10-21 stand dort
    ``urn:factur-x.eu:1p0:basic``, die der Mustang-Validator ablehnte
    ("Unsupported profile type", FX-SCH-A-000493)."""
    xml = _xml()
    assert PROFILE_URN == "urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic"
    assert f"<ram:ID>{PROFILE_URN}</ram:ID>" in xml
    assert "xrechnung" not in xml.lower()


def test_nur_elemente_des_profils_basic():
    """Das Schema von BASIC kennt weder Produktbeschreibung (BT-154),
    Lieferscheinnummer (BT-16), Kontoname (BT-85) noch BIC (BT-86) - mit
    einem davon war jede E-Rechnung schemawidrig (Mustang, CLAUDE.md 5.6)."""
    invoice = _invoice(delivery_note_number="LS-2026-00001")
    invoice["items"][0]["description"] = "Beschreibung abweichend vom Namen"
    xml = _xml(invoice=invoice)
    for tag in ("Description>Beschreibung", "DeliveryNoteReferencedDocument",
                "AccountName", "BICID", "PayeeSpecifiedCreditorFinancialInstitution"):
        assert f"ram:{tag}" not in xml, tag
    assert "<ram:IBANID>DE02120300000000202051</ram:IBANID>" in xml


def test_typecodes():
    assert f"<ram:TypeCode>{TYPE_CODE_INVOICE}</ram:TypeCode>" in _xml()
    storno = _xml(invoice=_invoice(is_storno=True, storno_of_invoice_number="AR-2026-00041"))
    assert "<ram:TypeCode>384</ram:TypeCode>" in storno
    assert "AR-2026-00041" in storno
    gutschrift = _xml(type_code=TYPE_CODE_CREDIT_NOTE)
    assert "<ram:TypeCode>381</ram:TypeCode>" in gutschrift


# --------------------------------------------------------------- Validierung

def test_validierung_meldet_fehlende_stammdaten():
    errors = create_einvoice_generator().validate(_invoice(), company={}, customer={})
    joined = " ".join(errors)
    assert "USt-IdNr" in joined and "IBAN" in joined
    assert "Name des Kunden" in joined


def test_vollstaendige_daten_ohne_fehler():
    assert create_einvoice_generator().validate(_invoice(), COMPANY, CUSTOMER_DE) == []


# ------------------------------------------------------- Lieferanschrift

def _ship_to(xml: str) -> str:
    """Der ``ShipToTradeParty``-Block, leer ohne."""
    m = re.search(r"<ram:ShipToTradeParty>.*?</ram:ShipToTradeParty>", xml, re.S)
    return m.group(0) if m else ""


def test_lieferland_immer_auch_im_inland():
    """BT-80 steht immer in der XML (BR-IC-12 verlangt es fuer die
    innergemeinschaftliche Lieferung), ohne Lieferadresse aus der
    Rechnungsanschrift - vor `ActualDeliverySupplyChainEvent`, wie das
    Schema es verlangt."""
    xml = _xml()
    block = _ship_to(xml)
    assert "<ram:CountryID>DE</ram:CountryID>" in block
    assert "<ram:Name>Müller Verpackungen GmbH</ram:Name>" in block
    assert "<ram:PostcodeCode>50667</ram:PostcodeCode>" in block
    assert "<ram:LineOne>Hauptstr. 3</ram:LineOne>" in block
    assert "<ram:CityName>Köln</ram:CityName>" in block
    assert xml.index("ShipToTradeParty") < xml.index("ActualDeliverySupplyChainEvent")


def test_lieferland_bei_innergemeinschaftlicher_lieferung():
    block = _ship_to(_xml(customer=CUSTOMER_NL))
    assert "<ram:CountryID>NL</ram:CountryID>" in block


def test_lieferadresse_der_rechnung_vor_der_des_kunden():
    """Reihenfolge wie Laufzettel und Rechnung (CLAUDE.md 5.13): Rechnung,
    erste Lieferadresse des Kunden, Rechnungsanschrift."""
    kunde = {**CUSTOMER_NL, "delivery_addresses": [
        {"company": "Lager Graz", "street": "Lagerweg 2", "postal_code": "8010",
         "city": "Graz", "country": "Österreich"},
        {"company": "Zweitlager", "street": "X", "postal_code": "1", "city": "Y",
         "country": "Frankreich"},
    ]}
    block = _ship_to(_xml(customer=kunde))
    assert "<ram:CountryID>AT</ram:CountryID>" in block
    assert "<ram:Name>Lager Graz</ram:Name>" in block and "8010" in block

    rechnung = _invoice(delivery_address_name="Filiale Lüttich",
                        delivery_address_street="Rue 1", delivery_address_city="4000 Liège",
                        delivery_address_country="Belgien")
    block = _ship_to(_xml(customer=kunde, invoice=rechnung))
    assert "<ram:CountryID>BE</ram:CountryID>" in block
    assert "<ram:CityName>4000 Liège</ram:CityName>" in block      # PLZ und Ort in einem Feld
    assert "PostcodeCode" not in block

    # eine Quelle ohne Land zaehlt nicht
    ohne_land = _invoice(delivery_address_name="Nur Name")
    assert "<ram:CountryID>AT</ram:CountryID>" in _ship_to(_xml(customer=kunde, invoice=ohne_land))


def test_unbekanntes_lieferland_wird_nicht_geraten():
    """Ein Land, das `country_code` nicht kennt, faellt nicht auf die
    Rechnungsanschrift zurueck - kein Lieferland. Bei der
    innergemeinschaftlichen Lieferung meldet `validate` das (BR-IC-12),
    im Inland nicht (dort ist BT-80 freiwillig)."""
    rechnung = _invoice(delivery_address_country="Atlantis")
    assert _ship_to(_xml(customer=CUSTOMER_NL, invoice=rechnung)) == ""
    gen = create_einvoice_generator()
    assert any("Lieferadresse" in e for e in gen.validate(rechnung, COMPANY, CUSTOMER_NL))
    assert gen.validate(rechnung, COMPANY, CUSTOMER_DE) == []
    assert gen.validate(_invoice(), COMPANY, CUSTOMER_NL) == []


def test_steuerfreier_eu_kunde_ohne_land_kommt_nicht_durch():
    """Ohne auflösbares Land gibt es keinen Fall K (`resolve_tax_case`) -
    `validate` haelt die Rechnung schon an der Rechnungsanschrift an."""
    kunde = {**CUSTOMER_NL, "billing_address": {**CUSTOMER_NL["billing_address"],
                                                "country": "Atlantis"}}
    fehler = create_einvoice_generator().validate(_invoice(), COMPANY, kunde)
    assert any("Land der Rechnungsanschrift" in e for e in fehler)


# ---------------------------------------------------------------------- PDF

@pytest.fixture(scope="module")
def zugferd_pdf():
    weasyprint = pytest.importorskip("weasyprint")
    html = "<html><head><title>Rechnung</title></head><body><h1>Rechnung</h1></body></html>"
    try:
        return create_einvoice_generator().build_zugferd_pdf_bytes(
            _invoice(), html, company=COMPANY, customer=CUSTOMER_DE,
            cliche_multipliers=MULTIPLIERS,
        )
    except (OSError, AttributeError) as exc:
        # Ohne passende Pango/GTK-Bibliotheken kann WeasyPrint nicht rendern —
        # unter Windows meldet sich das als AttributeError aus cffi. Im Container
        # laufen diese Tests.
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")


def test_pdf_ist_pdfa3_mit_eingebetteter_xml(zugferd_pdf):
    import io

    from PyPDF2 import PdfReader

    root = PdfReader(io.BytesIO(zugferd_pdf)).trailer["/Root"]
    assert root.get("/OutputIntents"), "PDF/A braucht einen OutputIntent"
    assert root.get("/AF"), "Anhang muss im /AF des Katalogs stehen"
    assert len(root["/AF"]) == 1, "kein doppelter /AF-Eintrag"

    names = root["/Names"]["/EmbeddedFiles"].get_object()["/Names"]
    assert names[0] == "factur-x.xml"
    spec = names[1].get_object()
    assert spec["/AFRelationship"] == "/Data"
    assert b"CrossIndustryInvoice" in spec["/EF"]["/F"].get_object().get_data()


def test_xmp_traegt_die_facturx_angaben(zugferd_pdf):
    import io
    import zlib

    xmp = b""
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", zugferd_pdf, re.S):
        blob = match.group(1)
        for candidate in (blob, None):
            data = candidate
            if data is None:
                try:
                    data = zlib.decompress(blob)
                except zlib.error:
                    continue
            if b"xpacket" in data:
                xmp = data
                break
        if xmp:
            break

    assert xmp, "kein XMP-Paket im PDF"
    # Wohlgeformt: keine XML-Deklaration mitten im Paket (bis 2026-10-21 -
    # veraPDF las die Metadaten nicht und pruefte als PDF/A-1b).
    assert b"<?xml" not in xmp
    from lxml import etree
    paket = xmp[xmp.index(b"<x:xmpmeta"):xmp.index(b"</x:xmpmeta>") + len(b"</x:xmpmeta>")]
    etree.fromstring(paket)
    assert b'part="3"' in xmp or b"part='3'" in xmp
    assert b"ConformanceLevel" in xmp and b"BASIC" in xmp
    assert b"pdfaExtension" in xmp, "ohne Extension-Schema ist der fx-Namensraum PDF/A-widrig"
    io  # noqa: B018 - Import bleibt für Symmetrie mit dem Test darüber


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
