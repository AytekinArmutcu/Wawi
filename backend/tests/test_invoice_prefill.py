"""
Rechnung vorbelegen aus Auftragsbestaetigung und aus Lieferschein.

- GET /api/invoices/prefill-from-order-confirmation/{id}
- GET /api/invoices/prefill-from-delivery-note/{id}

Bis 2026-09-28 hing die Datei an AB-2026-00001 und einem Lieferschein der
Emergent-Sandbox. Jetzt entsteht die ganze Kette im Test
(`Testdaten.lieferkette`). Entfallen sind die Zusicherungen fuer Verarbeitung
und Verpackung (`die_cut_type`, `box_type` ...) und `material_finish`: die
Felder gibt es seit dem Legacy-Cleanup nicht mehr (CLAUDE.md §5.1). Den
Betrag selbst prueft test_rechnungsbetrag.py.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def kette():
    d = Testdaten(sitzung(), "TEST_Rechnung_Vorbelegung")
    lieferant = d.lieferant()
    k = d.lieferkette(positionen=[d.position(
        d.artikel(), quantity=5000, weight_per_1000=5.0, purchase_price_per_1000=80.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    k["d"] = d
    yield k
    d.aufraeumen()


def _ab(kette) -> dict:
    return kette["d"].lesen(f"/api/invoices/prefill-from-order-confirmation/{kette['ab']['id']}")


def _ls(kette) -> dict:
    return kette["d"].lesen(f"/api/invoices/prefill-from-delivery-note/{kette['lieferschein_id']}")


class TestInvoicePrefillEndpoints:

    # --- aus der Auftragsbestaetigung ---------------------------------------

    def test_prefill_from_order_confirmation_returns_customer_data(self, kette):
        data = _ab(kette)
        assert data["customer_id"] == kette["kunde"]["id"]
        assert "customer_vat_id" in data

    def test_prefill_from_order_confirmation_returns_confirmation_number(self, kette):
        assert _ab(kette)["confirmation_number"] == kette["ab"]["confirmation_number"]

    def test_prefill_from_order_confirmation_returns_delivery_address(self, kette):
        data = _ab(kette)
        for feld in ("delivery_address_name", "delivery_address_street",
                     "delivery_address_city", "delivery_address_country"):
            assert feld in data, feld
        # PLZ und Ort - bis 2026-10-21 las der Endpunkt `zip` statt
        # `postal_code`, und hier stand nur "Berlin".
        plz = kette["kunde"]["billing_address"]["postal_code"]
        assert data["delivery_address_city"] == f"{plz} Berlin"

    def test_prefill_from_order_confirmation_uses_delivery_address_postal_code(self, kette):
        """Mit Lieferadresse am Kunden gelten deren PLZ und Ort. Die Adresse
        geht mit dem Testkunden beim Aufraeumen; die Tests danach haengen
        nicht an der Anschrift."""
        d = kette["d"]
        r = d.s.post(f"{BASE_URL}/api/customers/{kette['kunde']['id']}/delivery-addresses", json={
            "street": "Lagerweg 2", "postal_code": "20457", "city": "Hamburg",
            "country": "Deutschland", "company": "Lager Nord"}, timeout=TIMEOUT)
        assert r.status_code in (200, 201), r.text
        data = _ab(kette)
        assert data["delivery_address_city"] == "20457 Hamburg"
        assert data["delivery_address_street"] == "Lagerweg 2"
        assert data["delivery_address_name"] == "Lager Nord"

    def test_prefill_from_order_confirmation_returns_items_with_all_fields(self, kette):
        item = _ab(kette)["items"][0]
        for feld in ("article_id", "article_name", "quantity", "price_per_1000", "total_price",
                     "width", "length", "weight_per_1000", "material", "material_thickness",
                     "print_sides", "color_count", "print_motif"):
            assert feld in item, feld
        assert item["quantity"] == 5000

    def test_prefill_from_order_confirmation_leaves_foil_weight_empty(self, kette):
        """Das Foliengewicht wird nicht vorbelegt (Entscheidung des Betreibers,
        CLAUDE.md 5.6f): das Rechnungs-PDF rechnet es aus den Positionen. Bis
        2026-10-22 rechnete die Vorbelegung selbst, mit dem Gewicht als Gramm
        ("0,025 kg" statt 25 kg)."""
        assert _ab(kette)["foil_weight"] == ""

    def test_prefill_from_order_confirmation_returns_transport_info(self, kette):
        data = _ab(kette)
        assert "transport_costs" in data and "transport_provider" in data

    def test_prefill_from_order_confirmation_not_found(self, kette):
        r = kette["d"].s.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/non-existent-id",
                             timeout=TIMEOUT)
        assert r.status_code == 404

    # --- aus dem Lieferschein -------------------------------------------------

    def test_prefill_from_delivery_note_returns_delivery_note_number(self, kette):
        ls = kette["d"].lesen(f"/api/delivery-notes/{kette['lieferschein_id']}")
        assert _ls(kette)["delivery_note_number"] == ls["delivery_note_number"]

    def test_prefill_from_delivery_note_returns_delivery_address(self, kette):
        data = _ls(kette)
        for feld in ("delivery_address_name", "delivery_address_street", "delivery_address_city"):
            assert feld in data, feld

    def test_prefill_from_delivery_note_links_the_confirmation(self, kette):
        """Der Vorgangsbezug muss mit (CLAUDE.md §5.6b)."""
        data = _ls(kette)
        assert data["order_confirmation_id"] == kette["ab"]["id"]
        assert data["items"] and data["items"][0]["quantity"] == 5000

    def test_prefill_from_delivery_note_not_found(self, kette):
        r = kette["d"].s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/non-existent-id",
                             timeout=TIMEOUT)
        assert r.status_code == 404

    # --- Liste der Auftragsbestaetigungen -------------------------------------

    def test_order_confirmations_list_returns_data(self, kette):
        r = kette["d"].s.get(f"{BASE_URL}/api/order-confirmations", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        ab = next(a for a in r.json() if a["id"] == kette["ab"]["id"])
        assert ab["confirmation_number"] and (ab.get("customer_id") or ab.get("customer_name"))
