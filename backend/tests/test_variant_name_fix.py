"""
Artikelnummer der Variante an der Anfrageposition (`variant_number`, 7-stellig).

`_auto_link_articles` verknuepft eine neue Position mit ihrer Variante (oder
legt sie an) und traegt deren 7-stellige Nummer ein. Anzeige und Liste
liefern sie mit, und sie bleibt ueber mehrere Abrufe gleich.

Bis 2026-09-28 pruefte die Datei `variant_name` - das Feld heisst seit
2026-04-06 `variant_number` (Aenderungs-Log Nr. 106, "Rename: variant_name ->
variant_number"), kein Code liest den alten Namen noch. Dazu hing sie an einer
festen Anfrage der Emergent-Sandbox ("9673681").
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Variantennummer")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def anfrage(daten):
    return daten.verkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=1000, material="PE", material_thickness=50, width=100, length=200)])


def _siebenstellig(wert) -> bool:
    return isinstance(wert, str) and len(wert) == 7 and wert.isdigit()


class TestAutoLinkArticles:

    def test_new_inquiry_creates_variant_with_7digit_number(self, anfrage):
        item = anfrage["items"][0]
        assert item.get("variant_id"), "Position mit Produkt bekommt eine Variante"
        assert _siebenstellig(item.get("variant_number")), item.get("variant_number")


class TestVariantNumber:

    def test_get_single_inquiry_has_variant_number(self, daten, anfrage):
        item = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]
        assert item["variant_id"] == anfrage["items"][0]["variant_id"]
        assert item["variant_number"] == anfrage["items"][0]["variant_number"]

    def test_get_inquiries_list_has_variant_number(self, daten, anfrage):
        r = daten.s.get(f"{BASE_URL}/api/sales-inquiries", params={"q": anfrage["inquiry_number"]},
                        timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        eintrag = next(i for i in r.json() if i["id"] == anfrage["id"])
        assert eintrag["items"][0]["variant_number"] == anfrage["items"][0]["variant_number"]

    def test_variant_number_matches_the_article(self, daten, anfrage):
        """Die Nummer an der Position ist die der verknuepften Variante am Produkt."""
        item = anfrage["items"][0]
        artikel = daten.lesen(f"/api/articles/{item['article_id']}")
        variante = next(v for v in artikel["variants"] if v["id"] == item["variant_id"])
        assert variante["article_number_7"] == item["variant_number"]

    def test_variant_number_is_stable(self, daten, anfrage):
        erste = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]["variant_number"]
        zweite = daten.lesen(f"/api/sales-inquiries/{anfrage['id']}")["items"][0]["variant_number"]
        assert erste == zweite
