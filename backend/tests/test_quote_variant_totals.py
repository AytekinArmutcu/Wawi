"""
Summen bei Varianten: Angebot nach VK der gewaehlten Staffel, Bestellung nach EK.

1. Vor der Freigabe rechnet das Angebot mit der Basisvariante, danach mit der
   Variante zur freigegebenen Menge (`selected_quantity`, CLAUDE.md §5.4).
2. Die Bestellung rechnet je Position mit dem Einkaufspreis, nie mit dem VK.

Bis 2026-09-28 las die Datei ANG-2026-00001 und BEST-2026-00001 der
Emergent-Sandbox. Jetzt baut sie denselben Fall selbst nach - die erwarteten
Betraege sind die von damals.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


def _variante(lieferant, menge, vk, ek, basis=False):
    return {"label": f"Staffel {menge}", "quantity": menge, "is_base": basis,
            "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
            "purchase_price_per_1000": ek, "selected_vk_per_1000": vk,
            "delivery_time_min": 3, "delivery_time_max": 4}


@pytest.fixture(scope="module")
def fall():
    d = Testdaten(sitzung(), "TEST_Variantensummen")
    lieferant = d.lieferant()
    lief = {"supplier_id": lieferant["id"], "supplier_name": lieferant["name"]}
    angebot = d.angebot(positionen=[
        d.position(d.artikel(name="TEST_Headerbeutel"), position_number=1, quantity=10000,
                   price_per_1000=65.0, purchase_price_per_1000=31.0, **lief,
                   variants=[_variante(lieferant, 10000, 65.0, 31.0, basis=True),
                             _variante(lieferant, 20000, 59.53, 29.0)]),
        d.position(d.artikel(name="TEST_Flachbeutel"), position_number=2, quantity=10000,
                   price_per_1000=78.75, purchase_price_per_1000=30.0, **lief,
                   variants=[_variante(lieferant, 10000, 78.75, 30.0, basis=True),
                             _variante(lieferant, 20000, 70.0, 27.0)]),
    ])
    entwurf = d.lesen(f"/api/sales-quotes/{angebot['id']}")

    # Freigabe wie im ApprovalModal: Staffel je Position waehlen, dann freigeben.
    for item, menge in zip(entwurf["items"], (20000, 10000)):
        item["selected_quantity"] = menge
    r = d.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=entwurf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    freigegeben = d.freigeben(angebot["id"])
    bestellung = d.bestellen(angebot["id"])
    yield {"entwurf": entwurf, "freigegeben": freigegeben, "bestellung": bestellung, "d": d}
    d.aufraeumen()


class TestSalesQuoteVariantTotals:

    def test_entwurf_rechnet_mit_der_basisvariante(self, fall):
        """Vor der Freigabe: 10.000 x 65,00 + 10.000 x 78,75."""
        assert fall["entwurf"]["subtotal"] == pytest.approx(650.0 + 787.5, abs=0.01)

    def test_ordered_quote_uses_selected_variant_only(self, fall):
        """Nach der Freigabe: 20.000 x 59,53 + 10.000 x 78,75 - nicht die Summe aller Varianten."""
        angebot = fall["d"].lesen(f"/api/sales-quotes/{fall['freigegeben']['id']}")
        # Seit 2026-10-12 bleibt das Angebot beim Bestellentwurf "Freigegeben";
        # "Bestellt" wird es erst beim echten Bestellen (tests/test_vorgang.py).
        assert angebot["status"] == "approved"
        assert angebot["subtotal"] == pytest.approx(1978.1, abs=0.01)
        assert angebot["tax_amount"] == pytest.approx(375.84, abs=0.01)
        assert angebot["total_amount"] == pytest.approx(2353.94, abs=0.01)

    def test_quote_detail_endpoint_returns_correct_totals(self, fall):
        angebot = fall["d"].lesen(f"/api/sales-quotes/{fall['freigegeben']['id']}")
        assert [i["selected_quantity"] for i in angebot["items"]] == [20000, 10000]
        assert [len(i["variants"]) for i in angebot["items"]] == [2, 2]


class TestPurchaseOrderEKTotals:

    def test_purchase_order_total_uses_ek(self, fall):
        """20.000 x 29,00 EK + 10.000 x 30,00 EK = 880,00."""
        bestellung = fall["d"].lesen(f"/api/purchase-orders/{fall['bestellung']['id']}")
        assert bestellung["total_amount"] == pytest.approx(880.0, abs=0.01)
        items = sorted(bestellung["items"], key=lambda i: i.get("position_number") or 0)
        assert [(i["quantity"], i["purchase_price_per_1000"], i["total_price"]) for i in items] == [
            (20000, 29.0, pytest.approx(580.0)), (10000, 30.0, pytest.approx(300.0))]

    def test_purchase_order_detail_uses_ek(self, fall):
        for item in fall["d"].lesen(f"/api/purchase-orders/{fall['bestellung']['id']}")["items"]:
            erwartet = item["quantity"] * item["purchase_price_per_1000"] / 1000
            assert item["total_price"] == pytest.approx(erwartet, abs=0.01), item.get("article_name")
