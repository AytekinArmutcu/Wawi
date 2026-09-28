"""
Sammelbestellung: POST /api/purchase-orders/combine (CLAUDE.md §5.1c, Tabelle).

Bis 2026-09-28 las die Datei BEST-2026-00002/-00003/-00004 der Emergent-Sandbox;
fast alles uebrige lief ueber "was gerade in der Datenbank liegt" und wurde
sonst uebersprungen, die Lieferantenregel stand nur als Text im Log. Jetzt
baut die Datei ihr Szenario selbst:

    A1, A2  Entwuerfe bei Lieferant A  -> werden zusammengefuehrt
    A3      bei A, bereits bestellt    -> darf nicht mit
    B1      Entwurf bei Lieferant B    -> anderer Lieferant

Status und merged_into der Quellen prueft auch test_combine_reservation.py.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Sammelbestellung")
    yield d
    d.aufraeumen()


def _bestellung(daten, lieferant) -> dict:
    angebot = daten.angebot(positionen=[daten.position(
        daten.artikel(), purchase_price_per_1000=30.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    daten.freigeben(angebot["id"])
    return daten.bestellen(angebot["id"])


def _kombinieren(daten, *bestellungen):
    return daten.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                        json={"order_ids": [b["id"] for b in bestellungen]})


@pytest.fixture(scope="module")
def szenario(daten):
    a, b = daten.lieferant(), daten.lieferant()
    a1, a2 = _bestellung(daten, a), _bestellung(daten, a)
    r = _kombinieren(daten, a1, a2)
    assert r.status_code == 200, r.text
    sammel = r.json()
    daten.merken(f"/api/purchase-orders/{sammel['id']}")
    return {"a": a, "b": b, "a1": a1, "a2": a2, "sammel": sammel}


class TestCombinedOrder:

    def test_combined_order_exists(self, daten, szenario):
        sammel = daten.lesen(f"/api/purchase-orders/{szenario['sammel']['id']}")
        assert sammel["status"] == "pending"
        assert set(sammel["merged_from"]) == {szenario["a1"]["order_number"],
                                              szenario["a2"]["order_number"]}

    def test_merged_orders_have_merged_status(self, daten, szenario):
        for quelle in (szenario["a1"], szenario["a2"]):
            aktuell = daten.lesen(f"/api/purchase-orders/{quelle['id']}")
            assert aktuell["status"] == "merged"
            assert aktuell["merged_into"] == szenario["sammel"]["order_number"]

    def test_combined_order_has_items_with_source_info(self, daten, szenario):
        items = daten.lesen(f"/api/purchase-orders/{szenario['sammel']['id']}")["items"]
        assert {i["source_order_number"] for i in items} == {szenario["a1"]["order_number"],
                                                              szenario["a2"]["order_number"]}
        assert all(i.get("source_customer_name") for i in items)


class TestCombineEndpointValidation:

    def test_combine_requires_minimum_2_orders(self, daten, szenario):
        for liste in ((), (szenario["a1"],)):
            r = _kombinieren(daten, *liste)
            assert r.status_code == 400
            assert "Mindestens 2 Bestellungen" in r.json()["detail"]

    def test_combine_rejects_already_merged_orders(self, daten, szenario):
        r = _kombinieren(daten, szenario["a1"], szenario["a2"])
        assert r.status_code == 400
        detail = r.json()["detail"]
        assert "bereits zusammengeführt" in detail or "können nicht kombiniert werden" in detail

    def test_combine_rejects_sent_orders(self, daten, szenario):
        a3 = _bestellung(daten, szenario["a"])
        r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{a3['id']}", json={"status": "ordered"},
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        r = _kombinieren(daten, a3, _bestellung(daten, szenario["a"]))
        assert r.status_code == 400
        assert "können nicht kombiniert werden" in r.json()["detail"]


class TestCombineEndpointSupplierValidation:

    def test_combine_requires_same_supplier(self, daten, szenario):
        r = _kombinieren(daten, _bestellung(daten, szenario["a"]), _bestellung(daten, szenario["b"]))
        assert r.status_code == 400
        assert "denselben Lieferanten" in r.json()["detail"]


class TestPurchaseOrdersListEndpoint:

    def _liste(self, daten, nummer):
        r = daten.s.get(f"{BASE_URL}/api/purchase-orders", params={"q": nummer}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        return {o["id"]: o for o in r.json()}

    def test_list_includes_merged_into_field(self, daten, szenario):
        quelle = self._liste(daten, szenario["a1"]["order_number"])[szenario["a1"]["id"]]
        assert quelle["merged_into"] == szenario["sammel"]["order_number"]

    def test_list_includes_merged_from_field(self, daten, szenario):
        sammel = self._liste(daten, szenario["sammel"]["order_number"])[szenario["sammel"]["id"]]
        assert len(sammel["merged_from"]) == 2
