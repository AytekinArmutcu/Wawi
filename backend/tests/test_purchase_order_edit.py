"""
Bestellung bearbeiten: Positionsfelder aendern - Lieferant, Menge, Preis,
Lieferzeit, Spezifikation - und die Summe folgt.

Bis 2026-09-28 bearbeitete die Datei BEST-2026-00002 der Emergent-Sandbox und
schrieb danach den alten Stand zurueck. Jetzt bekommt jeder Test eine eigene
Bestellung (Angebot -> Freigabe -> Bestellung). Entfallen sind die Tests fuer
Verarbeitung und Verpackung (`die_cut_type`, `box_type` ...) und
`material_finish`: diese Felder gibt es seit dem Legacy-Cleanup nicht mehr
(CLAUDE.md §5.1), `PUT` verwirft sie.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Bestellung_bearbeiten")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def lieferanten(daten):
    return [daten.lieferant(), daten.lieferant()]


@pytest.fixture
def bestellung(daten, lieferanten):
    l = lieferanten[0]
    angebot = daten.angebot(positionen=[daten.position(
        daten.artikel(), quantity=20000, purchase_price_per_1000=30.0,
        supplier_id=l["id"], supplier_name=l["name"],
        delivery_time_min=3, delivery_time_max=4)])
    daten.freigeben(angebot["id"])
    return daten.bestellen(angebot["id"])


def _speichern(daten, bestellung, item, total_amount=None) -> dict:
    """Wie die Detailseite: Status, Notiz, Positionen, Summe."""
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}", timeout=TIMEOUT, json={
        "status": bestellung["status"], "notes": bestellung.get("notes") or "",
        "items": [item],
        "total_amount": bestellung["total_amount"] if total_amount is None else total_amount,
    })
    assert r.status_code == 200, r.text
    return r.json()


class TestPurchaseOrderDetailPage:

    def test_get_purchase_order_detail(self, daten, bestellung):
        data = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
        assert data["order_number"].startswith("BEST-")
        item = data["items"][0]
        for feld in ("position_number", "article_name", "quantity", "price_per_1000", "total_price"):
            assert feld in item, feld

    def test_order_includes_supplier_info(self, daten, bestellung, lieferanten):
        item = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["items"][0]
        assert (item["supplier_id"], item["supplier_name"]) == (lieferanten[0]["id"], lieferanten[0]["name"])

    def test_order_includes_delivery_time(self, daten, bestellung):
        item = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["items"][0]
        assert "delivery_time_min" in item and "delivery_time_max" in item


class TestPurchaseOrderItemEdit:

    def test_update_quantity_recalculates_total(self, daten, bestellung):
        item = dict(bestellung["items"][0])
        erwartet = round(40000 * item["price_per_1000"] / 1000, 2)
        item.update(quantity=40000, total_price=erwartet)
        data = _speichern(daten, bestellung, item, total_amount=erwartet)
        assert data["items"][0]["quantity"] == 40000
        assert data["total_amount"] == pytest.approx(erwartet, abs=0.01)

    def test_update_price_per_1000_recalculates_total(self, daten, bestellung):
        item = dict(bestellung["items"][0])
        erwartet = round(item["quantity"] * 50.0 / 1000, 2)
        item.update(price_per_1000=50.0, unit_price=0.05, total_price=erwartet)
        data = _speichern(daten, bestellung, item, total_amount=erwartet)
        assert data["items"][0]["price_per_1000"] == 50.0
        assert data["total_amount"] == pytest.approx(erwartet, abs=0.01)

    def test_update_supplier(self, daten, bestellung, lieferanten):
        neu = lieferanten[1]
        item = {**bestellung["items"][0], "supplier_id": neu["id"], "supplier_name": neu["name"]}
        data = _speichern(daten, bestellung, item)
        assert (data["items"][0]["supplier_id"], data["items"][0]["supplier_name"]) == (neu["id"], neu["name"])

    def test_update_delivery_time(self, daten, bestellung):
        item = {**bestellung["items"][0], "delivery_time_min": 5, "delivery_time_max": 8}
        data = _speichern(daten, bestellung, item)
        assert (data["items"][0]["delivery_time_min"], data["items"][0]["delivery_time_max"]) == (5, 8)


class TestPurchaseOrderSpecifications:

    def test_update_material_specification(self, daten, bestellung):
        item = {**bestellung["items"][0], "material": "ldpe", "material_thickness": 50}
        data = _speichern(daten, bestellung, item)
        assert data["items"][0]["material"] == "ldpe"
        assert data["items"][0]["material_thickness"] == 50

    def test_update_print_specification(self, daten, bestellung):
        item = {**bestellung["items"][0], "print_sides": "one_sided", "color_count": "4",
                "print_motif": "custom"}
        data = _speichern(daten, bestellung, item)
        pos = data["items"][0]
        assert (pos["print_sides"], pos["color_count"], pos["print_motif"]) == ("one_sided", "4", "custom")


class TestTotalAmountRecalculation:

    def test_total_amount_field_updated_on_save(self, daten, bestellung):
        item = dict(bestellung["items"][0])
        erwartet = round(50000 * item["price_per_1000"] / 1000, 2)
        item.update(quantity=50000, total_price=erwartet)
        data = _speichern(daten, bestellung, item, total_amount=erwartet)
        assert data["total_amount"] == pytest.approx(erwartet, abs=0.01)
        gelesen = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
        assert gelesen["total_amount"] == pytest.approx(erwartet, abs=0.01)


class TestSuppliersEndpoint:

    def test_get_all_suppliers(self, daten, lieferanten):
        liste = daten.lesen("/api/suppliers")
        ids = {s["id"] for s in liste}
        assert {l["id"] for l in lieferanten} <= ids
        for s in liste:
            assert s.get("id") and s.get("name")
