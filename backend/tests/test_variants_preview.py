"""
Tests for VariantsPreview on Sales Inquiry (VA) detail page and compound_materials saving.

Features tested:
1. Frontend VA detail page: VariantsPreview table shows generated variants (material × quantity)
2. Frontend VA detail page: Variants show correct labels with compound materials
3. Frontend VA detail page: Basis variant is marked with 'Basis' badge
4. Frontend VA detail page: Alternative materials generate additional variant rows
5. Frontend EA detail page: Variants still display correctly (regression check)
6. Backend: Material alternatives compound_materials are included in save payload

Die Varianten-Vorschau rechnet das Frontend; hier wird geprueft, dass der
Server die Daten dafuer vollstaendig speichert und zurueckgibt.

Bringt Verkaufs- und Einkaufsanfrage selbst mit (`_testdaten`, CLAUDE.md §8).
Bis 2026-10-12 suchten die Tests die feste Nummer VA-2026-00005 bzw.
EA-2026-00005 - in der CI zufaellig die Anfrage, die
`test_conversion_material_look_print_motif` stehen liess -, druckten deren
Inhalt nur aus und sprangen ohne sie aus. `test_variants_generated_from_materials_and_quantities`
ist dabei entfallen: er zaehlte Materialien und Mengen nach und verlangte nur
"mindestens ein Material"; die Varianten selbst entstehen im Browser.
"""

import pytest

from _testdaten import Testdaten, sitzung

#: Basismaterial mit Verbund, eine Alternative mit eigenem Verbund
VERBUND = [{"material": "pet", "material_thickness": 12}]
ALTERNATIVE = {"material": "hdpe", "material_thickness": 40,
               "compound_materials": [{"material": "alu", "material_thickness": 9}]}
STAFFELN = [{"quantity": 10000}, {"quantity": 25000}]


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Variantenvorschau")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def anfrage(daten):
    """Verkaufsanfrage mit Verbund, Materialalternative und zwei Staffeln -
    alles, woraus die Vorschau ihre 2 x 3 Zeilen baut."""
    position = daten.position(daten.artikel(), compound_materials=VERBUND,
                              material_alternatives=[ALTERNATIVE], staffed_prices=STAFFELN)
    return daten.verkaufsanfrage(positionen=[position])


class TestSalesInquiryVariants:
    """Test sales inquiry (VA) variants generation and compound materials"""

    def test_get_sales_inquiries_list(self, daten, anfrage):
        """Die eigene Anfrage steht in der Uebersicht"""
        liste = daten.lesen(f"/api/sales-inquiries?q={anfrage['inquiry_number']}")
        assert [i["id"] for i in liste] == [anfrage["id"]]

    def test_get_va_details(self, daten, anfrage):
        """Detail mit Basismaterial, Verbund und Staffelmengen"""
        item = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]
        assert (item["material"], item["material_thickness"]) == ("pe", 50)
        assert item["compound_materials"] == VERBUND
        assert [s["quantity"] for s in item["staffed_prices"]] == [10000, 25000]

    def test_material_alternatives_with_compound_materials_saved(self, daten, anfrage):
        """Test that material_alternatives with compound_materials are saved correctly"""
        item = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]
        assert len(item["material_alternatives"]) == 1
        alt = item["material_alternatives"][0]
        assert (alt["material"], alt["material_thickness"]) == ("hdpe", 40)
        assert alt["compound_materials"] == ALTERNATIVE["compound_materials"], (
            "der Verbund der Alternative ging beim Speichern verloren")


class TestPurchaseInquiryVariantsRegression:
    """Regression test: EA detail page variants should still work"""

    def test_get_ea_details(self, daten):
        """Die Varianten der Einkaufsanfrage kommen mit Label, Menge und EK zurueck"""
        lieferant = daten.lieferant()
        varianten = Testdaten.varianten(lieferant)
        ea = daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), variants=varianten)])

        item = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]
        gelesen = [(v["label"], v["quantity"], v["purchase_price_per_1000"], v.get("is_base"))
                   for v in item["variants"]]
        assert gelesen == [(v["label"], v["quantity"], v["purchase_price_per_1000"], v["is_base"])
                           for v in varianten]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
