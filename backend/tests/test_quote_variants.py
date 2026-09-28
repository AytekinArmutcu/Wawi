"""
Varianten im Angebot (Staffelmengen mit eigenem EK und Kalkulation).

- Einkaufsanfrage -> Angebot kopiert die Varianten (Hauptweg, CLAUDE.md §5.1b)
- GET /api/sales-quotes/{id} liefert sie mit price_calculation
- PUT /api/sales-quotes/{id} speichert selected_vk_per_1000 je Variante

Bis 2026-09-28 las die Datei ANG-2026-00008 aus der Emergent-Sandbox und
setzte dort einen VK von 125,5 aus einem frueheren Lauf voraus. Jetzt entsteht
das Angebot aus einer eigenen Einkaufsanfrage mit drei Varianten.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Angebotsvarianten")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def ea_und_angebot(daten):
    lieferant = daten.lieferant()
    varianten = daten.varianten(lieferant)
    varianten[0]["selected_vk_per_1000"] = 125.5
    ea = daten.einkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, variants=varianten,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                     json={}, timeout=TIMEOUT)
    assert r.status_code in (200, 201), r.text
    angebot_id = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{angebot_id}")
    return ea["id"], angebot_id


def _varianten(daten, angebot_id) -> list:
    angebot = daten.lesen(f"/api/sales-quotes/{angebot_id}")
    assert angebot["items"], "Angebot ohne Positionen"
    return angebot["items"][0].get("variants", [])


class TestSalesQuoteVariants:

    def test_get_quote_returns_variants(self, daten, ea_und_angebot):
        assert len(_varianten(daten, ea_und_angebot[1])) == 3

    def test_variants_have_required_fields(self, daten, ea_und_angebot):
        varianten = _varianten(daten, ea_und_angebot[1])
        for i, v in enumerate(varianten):
            for feld in ("id", "label", "quantity"):
                assert feld in v, f"Variante {i} ohne {feld}"
            assert v["quantity"] > 0
        assert [v["quantity"] for v in varianten] == [10000, 25000, 50000]

    def test_variants_have_price_calculation(self, daten, ea_und_angebot):
        mit_kalkulation = [v for v in _varianten(daten, ea_und_angebot[1])
                           if any(p.get("v") for p in
                                  ((v.get("price_calculation") or {}).get("result") or {}).get("preise", []))]
        assert len(mit_kalkulation) == 3

    def test_variant_selected_vk_persisted(self, daten, ea_und_angebot):
        """Der VK aus der Einkaufsanfrage kommt im Angebot an."""
        assert _varianten(daten, ea_und_angebot[1])[0].get("selected_vk_per_1000") == 125.5

    def test_update_variant_vk(self, daten, ea_und_angebot):
        angebot_id = ea_und_angebot[1]
        angebot = daten.lesen(f"/api/sales-quotes/{angebot_id}")
        angebot["items"][0]["variants"][1]["selected_vk_per_1000"] = 95.35
        r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot_id}", json=angebot, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        assert _varianten(daten, angebot_id)[1].get("selected_vk_per_1000") == 95.35

    def test_variant_structure_matches_model(self, daten, ea_und_angebot):
        """Felder aus ItemVariant (models/common.py). material_finish stand
        hier bis 2026-09-28 - es ist mit dem Legacy-Cleanup entfallen."""
        variante = _varianten(daten, ea_und_angebot[1])[0]
        for feld in ("id", "material", "material_thickness", "compound_materials", "quantity",
                     "is_base", "label", "supplier_id", "supplier_name",
                     "purchase_price_per_1000", "delivery_time_min", "delivery_time_max",
                     "price_calculation", "selected_vk_per_1000"):
            assert feld in variante, f"Feld fehlt: {feld}"


class TestConversionVariantsCopied:

    def test_purchase_inquiry_has_variants(self, daten, ea_und_angebot):
        ea_id, angebot_id = ea_und_angebot
        angebot = daten.lesen(f"/api/sales-quotes/{angebot_id}")
        assert angebot.get("purchase_inquiry_id") == ea_id
        ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
        assert len(angebot["items"][0]["variants"]) == len(ea["items"][0]["variants"]) == 3
