"""
Rechnung aus dem Lieferschein vorbelegen - was alles mitkommen muss:

1. Kunde und Auftragsbestaetigung (ueber die Verpackungspositionen)
2. Preise aus der AB, nicht aus dem Lieferschein
3. ein vollstaendiger Beschreibungstext, nicht nur die Masse
4. die 7-stellige Artikelnummer der Variante
5. USt-ID des Kunden, Lieferbedingungen und Zahlungstext (aus dem Laufzettel)

Bis 2026-09-28 hing die Datei an LS-2026-00001/-00002 und AB-2026-00001 der
Emergent-Sandbox (Preis 47,87, Artikelnummer 3147378, USt-ID DE987654321).
Jetzt baut sie denselben Fall selbst: `Testdaten.lieferkette` plus Laufzettel.

Der Laufzettel entsteht hier vor der Bestellung. Die Vorbelegung aus dem
Lieferschein findet ihn nur ueber die beim Wareneingang kopierte
`running_sheet_id` - ein spaeter angelegter fehlt ihr (die aus der AB leitet
ihn ueber das Angebot ab). Offener Befund, siehe Aenderungs-Log 2026-09-28.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

UST_ID = "DE987654321"


@pytest.fixture(scope="module")
def kette():
    d = Testdaten(sitzung(), "TEST_Rechnung_aus_LS")
    lieferant = d.lieferant()
    lief = {"supplier_id": lieferant["id"], "supplier_name": lieferant["name"]}
    k = d.lieferkette(kunde=d.kunde(vat_id=UST_ID), positionen=[
        d.position(d.artikel(name="TEST_Flachbeutel"), position_number=1, quantity=5000,
                   price_per_1000=47.87, purchase_price_per_1000=30.0, material="ldpe",
                   material_thickness=50, weight_per_1000=4.2, width=200, length=300, **lief),
        d.position(d.artikel(name="TEST_Headerbeutel"), position_number=2, quantity=2000,
                   price_per_1000=60.0, purchase_price_per_1000=40.0, **lief),
    ], laufzettel={"delivery_terms": "TEST Lieferbedingung",
                   "payment_terms": "TEST 30 Tage netto"})
    k["d"] = d
    k["artikelnummern"] = {i["position_number"]: i.get("variant_number")
                           for i in d.lesen(f"/api/sales-quotes/{k['angebot']['id']}")["items"]}
    yield k
    d.aufraeumen()


def _ls(kette) -> dict:
    return kette["d"].lesen(f"/api/invoices/prefill-from-delivery-note/{kette['lieferschein_id']}")


def _ab(kette) -> dict:
    return kette["d"].lesen(f"/api/invoices/prefill-from-order-confirmation/{kette['ab']['id']}")


def _flachbeutel(items) -> dict:
    return next(i for i in items if i.get("article_name") == "TEST_Flachbeutel")


class TestPrefillFromDeliveryNote:

    def test_prefill_resolves_customer_id(self, kette):
        assert _ls(kette)["customer_id"] == kette["kunde"]["id"]

    def test_prefill_resolves_order_confirmation_id(self, kette):
        assert _ls(kette)["order_confirmation_id"] == kette["ab"]["id"]

    def test_prefill_returns_prices_from_ab_items(self, kette):
        item = _flachbeutel(_ls(kette)["items"])
        assert item["price_per_1000"] == pytest.approx(47.87)
        assert item["total_price"] == pytest.approx(5000 * 47.87 / 1000, abs=0.01)

    def test_prefill_returns_full_description(self, kette):
        text = _flachbeutel(_ls(kette)["items"])["description"]
        assert "\n" in text, "mehrzeilig"
        assert "mm" in text and "kg/1.000" in text
        assert "LDPE" in text.upper()

    def test_prefill_returns_article_number_of_the_variant(self, kette):
        item = _flachbeutel(_ls(kette)["items"])
        assert item["article_number"] == kette["artikelnummern"][1]
        assert len(item["article_number"]) == 7

    def test_prefill_returns_customer_vat_id(self, kette):
        assert _ls(kette)["customer_vat_id"] == UST_ID

    def test_prefill_returns_delivery_terms(self, kette):
        assert _ls(kette)["delivery_terms"] == "TEST Lieferbedingung"

    def test_prefill_returns_payment_method_text(self, kette):
        assert _ls(kette)["payment_method_text"] == "TEST 30 Tage netto"

    def test_prefill_returns_delivery_note_number(self, kette):
        ls = kette["d"].lesen(f"/api/delivery-notes/{kette['lieferschein_id']}")
        assert _ls(kette)["delivery_note_number"] == ls["delivery_note_number"]


class TestPrefillFromOrderConfirmation:

    def test_prefill_from_ab_returns_customer_id(self, kette):
        assert _ab(kette)["customer_id"] == kette["kunde"]["id"]

    def test_prefill_from_ab_returns_prices(self, kette):
        items = _ab(kette)["items"]
        assert len(items) == 2
        item = _flachbeutel(items)
        assert item["price_per_1000"] == pytest.approx(47.87)
        assert item["article_number"] == kette["artikelnummern"][1]

    def test_prefill_from_ab_returns_full_description(self, kette):
        for item in _ab(kette)["items"]:
            assert "\n" in (item.get("description") or ""), item.get("article_name")

    def test_prefill_from_ab_returns_customer_vat_id(self, kette):
        assert _ab(kette)["customer_vat_id"] == UST_ID

    def test_prefills_leave_foil_weight_empty(self, kette):
        """Kein vorbelegtes Foliengewicht, weder aus der AB noch aus dem
        Lieferschein (Entscheidung des Betreibers, CLAUDE.md 5.6f): das
        Rechnungs-PDF rechnet es aus den Positionen, ein von Hand
        eingetragener Wert geht vor."""
        assert _ab(kette).get("foil_weight") == ""
        assert _ls(kette).get("foil_weight") == ""


class TestPrefillNotFound:

    def test_prefill_delivery_note_not_found(self, kette):
        r = kette["d"].s.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/non-existent-id",
                             timeout=TIMEOUT)
        assert r.status_code == 404

    def test_prefill_order_confirmation_not_found(self, kette):
        r = kette["d"].s.get(f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/non-existent-id",
                             timeout=TIMEOUT)
        assert r.status_code == 404
