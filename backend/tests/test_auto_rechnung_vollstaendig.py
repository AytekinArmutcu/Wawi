"""
Die automatische Rechnung beim Warenausgang traegt, was die aus dem
Lieferschein angelegte traegt (2026-12-09).

Bis dahin fehlten auf ihr und auf ihrem PDF fuenf Angaben: die Template-Werte
der Position, das Skonto aus dem Zahlungsziel, die Lieferschein-Nummer,
"Bestellt am" und - weil ihre Positionen keine ID bekamen - die Zeile
"Bestellmenge". Sie baute eine kuerzere Position und schrieb ihr Dokument am
Weg des Formulars vorbei. Seitdem entstehen ihre Positionen genau wie in der
Vorbelegung aus dem Lieferschein, und sie traegt dieselbe Lieferadresse.

Ein Vorgang bis zur Fracht, dann beide Wege: die Rechnung aus der
Vorbelegung "Aus Lieferschein" und die automatische beim Status "Abgeholt".
"""
import io

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

API = f"{BASE_URL}/api"
STANZUNG = {"stanzung": "euroloch_rund", "buendelung": "100er"}


@pytest.fixture(scope="module")
def vorgang():
    s = sitzung()
    daten = Testdaten(s, "TEST_AutoRechnung")
    try:
        # 30 Tage netto: dazu gehoeren 14 Tage 2 % Skonto (`get_skonto_config`).
        kunde = daten.kunde(payment_terms="net_30")
        lieferant = daten.lieferant()
        position = daten.position(
            daten.artikel(), quantity=10000, price_per_1000=120.0, purchase_price_per_1000=80.0,
            supplier_id=lieferant["id"], supplier_name=lieferant["name"],
            template_values=dict(STANZUNG))
        kette = daten.lieferkette(kunde=kunde, positionen=[position])

        r = s.get(f"{API}/invoices/prefill-from-delivery-note/{kette['lieferschein_id']}", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        vorbelegung = r.json()
        rumpf = {k: v for k, v in vorbelegung.items()
                 if k not in ("positions_without_price", "fracht_bereits_berechnet")}
        r = s.post(f"{API}/invoices", json={**rumpf, "invoice_type": "outgoing"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        formular = r.json()
        daten.merken(f"/api/invoices/{formular['id']}")

        for status in ("labeled", "ready", "picked_up"):
            r = s.put(f"{API}/warehouse/outgoing/update-status", timeout=60,
                      json={"freight_id": kette["fracht"]["id"], "new_status": status})
            assert r.status_code == 200, (status, r.text)
        auto_id = r.json().get("invoice_id")
        assert auto_id, r.json()
        daten.merken(f"/api/invoices/{auto_id}")

        def lesen(rechnung_id):
            antwort = s.get(f"{API}/invoices/{rechnung_id}", timeout=TIMEOUT)
            assert antwort.status_code == 200, antwort.text
            return antwort.json()

        yield {"s": s, "kette": kette, "vorbelegung": vorbelegung,
               "formular": lesen(formular["id"]), "auto": lesen(auto_id)}
    finally:
        daten.aufraeumen()


def test_skonto_steht_an_der_automatischen_rechnung(vorgang):
    auto, formular = vorgang["auto"], vorgang["formular"]
    assert (auto["skonto_days"], auto["skonto_percentage"]) == (14, 2.0)
    assert auto["skonto_deadline"], "ohne Frist bietet der Zahlungsdialog kein Skonto an"
    assert (auto["skonto_days"], auto["skonto_percentage"]) == (
        formular["skonto_days"], formular["skonto_percentage"])


def test_zahlungsdialog_bietet_das_skonto_an(vorgang):
    r = vorgang["s"].get(f"{API}/invoices/{vorgang['auto']['id']}/payment-info", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    info = r.json()
    assert info.get("within_skonto") is True, info
    assert info.get("skonto_amount", 0) > 0, info


def test_lieferschein_nummer_und_bestellt_am(vorgang):
    auto, formular = vorgang["auto"], vorgang["formular"]
    assert auto["delivery_note_number"], "Lieferschein-Nr. fehlt"
    assert auto["delivery_note_number"] == formular["delivery_note_number"]
    assert auto["delivery_note_number"] == vorgang["vorbelegung"]["delivery_note_number"]
    assert auto["ordered_date"], "Bestellt am fehlt"
    assert str(auto["ordered_date"])[:10] == str(formular["ordered_date"])[:10]


def test_position_traegt_template_werte_und_eine_id(vorgang):
    auto, formular = vorgang["auto"]["items"][0], vorgang["formular"]["items"][0]
    assert auto["template_values"] == STANZUNG == formular["template_values"]
    assert auto["id"] and auto["id"] != formular["id"]
    # Betrag und Menge waren schon vorher gleich - und bleiben es.
    for feld in ("quantity", "price_per_1000", "total_price", "tax_rate", "quote_position_number"):
        assert auto[feld] == formular[feld], feld


def test_position_wie_aus_dem_lieferschein(vorgang):
    """Dieselben Bausteine, also dieselben Angaben: Name, Artikelnummer,
    Beschreibung, Masse, Material, Druck. Und keine Schmueckung."""
    auto, formular = vorgang["auto"]["items"][0], vorgang["formular"]["items"][0]
    for feld in ("article_id", "article_name", "article_number", "variant_number", "description",
                 "width", "length", "material", "material_thickness", "print_sides", "color_count"):
        assert auto.get(feld) == formular.get(feld), feld
    assert not auto.get("decorations")


def test_lieferadresse_wie_aus_dem_lieferschein(vorgang):
    """Die Test-Fracht traegt keine Lieferadresse: beide Wege nehmen die des
    Kunden, wie das Lieferschein-PDF. Vorher stand im Formular "None None",
    und die automatische Rechnung setzte die Felder gar nicht."""
    auto, formular = vorgang["auto"], vorgang["formular"]
    for feld in ("delivery_address_name", "delivery_address_street",
                 "delivery_address_city", "delivery_address_country"):
        assert auto.get(feld) == formular.get(feld), feld
        assert "None" not in str(auto.get(feld) or ""), feld
    assert auto["delivery_address_name"], "der Name des Empfaengers fehlt"


def test_das_pdf_zeigt_skonto_lieferschein_und_bestellmenge(vorgang):
    """Dasselbe am fertigen Beleg. Unter Windows ohne Pango rendert WeasyPrint
    nicht - dann antwortet die Route mit einem Fehler, und der Test wird
    uebersprungen wie die uebrigen PDF-Tests ueber die API."""
    PyPDF2 = pytest.importorskip("PyPDF2")
    auto = vorgang["auto"]
    r = vorgang["s"].get(f"{API}/invoices/{auto['id']}/pdf", timeout=120)
    if r.status_code != 200:
        pytest.skip(f"PDF nicht gerendert ({r.status_code})")
    text = "\n".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    assert auto["delivery_note_number"] in text
    assert "Skonto" in text and "Skontobetrag" in text
    assert "Bestellmenge" in text
