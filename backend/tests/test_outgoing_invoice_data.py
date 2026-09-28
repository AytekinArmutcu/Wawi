"""
Automatische Rechnung beim Warenausgang: was an ihr stehen muss.

Beim Wechsel der Fracht auf "Abgeholt" entsteht die Ausgangsrechnung
(`warehouse._auto_create_outgoing_invoice`). Sie traegt Kunde, AB- und
Angebotsnummer, die Fracht und je Position Produktname, Beschreibung mit
Spezifikation und die Kernfelder; der Betrag kommt aus der AB.

Bis 2026-09-28 las die Datei AR-2026-00001 der Emergent-Sandbox ("Mueller
Verpackungen GmbH", AB-2026-00001, ANG-2026-00001). Jetzt entsteht dieselbe
Rechnung im Test: Lieferkette, dann Warenausgang bis "Abgeholt". Dass dabei
nur eine Rechnung entsteht, prueft test_warenausgang_eine_rechnung.py.
"""
import re

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def rechnung():
    d = Testdaten(sitzung(), "TEST_Auto_Rechnung")
    lieferant = d.lieferant()
    lief = {"supplier_id": lieferant["id"], "supplier_name": lieferant["name"]}
    k = d.lieferkette(positionen=[
        d.position(d.artikel(name="TEST_Headerbeutel"), position_number=1, quantity=20000,
                   price_per_1000=56.55, purchase_price_per_1000=30.0, material="hdpe",
                   material_thickness=78, width=89, length=67, **lief),
        d.position(d.artikel(name="TEST_Flachbeutel"), position_number=2, quantity=10000,
                   price_per_1000=78.75, purchase_price_per_1000=40.0, material="ldpe",
                   material_thickness=50, width=200, length=300, **lief),
    ])
    fracht_id = k["fracht"]["id"]
    for status in ("packed", "labeled", "ready", "picked_up"):
        r = d.s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                    json={"freight_id": fracht_id, "new_status": status})
        assert r.status_code == 200, f"{status}: {r.text}"
    r = d.s.get(f"{BASE_URL}/api/invoices", params={"q": k["kunde"]["company"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    treffer = [i for i in r.json() if i.get("freight_id") == fracht_id]
    assert len(treffer) == 1, treffer
    d.merken(f"/api/invoices/{treffer[0]['id']}")
    yield treffer[0], k
    d.aufraeumen()


def _positionen(rechnung) -> list:
    return sorted(rechnung[0]["items"], key=lambda i: i.get("article_name") or "")


class TestOutgoingInvoiceDataFix:

    def test_invoice_is_outgoing_with_number(self, rechnung):
        inv, _ = rechnung
        assert inv["invoice_type"] == "outgoing"
        assert inv["invoice_number"].startswith("AR-")

    def test_invoice_has_customer_name(self, rechnung):
        inv, k = rechnung
        assert inv["customer_name"] == k["kunde"]["company"]

    def test_invoice_has_order_confirmation_number(self, rechnung):
        inv, k = rechnung
        assert inv["order_confirmation_number"] == k["ab"]["confirmation_number"]

    def test_invoice_has_quote_number(self, rechnung):
        inv, k = rechnung
        assert inv["quote_number"] == k["angebot"]["quote_number"]

    def test_invoice_items_have_article_names(self, rechnung):
        assert [i["article_name"] for i in _positionen(rechnung)] == ["TEST_Flachbeutel",
                                                                     "TEST_Headerbeutel"]

    def test_invoice_items_have_descriptions_with_specs(self, rechnung):
        """Masse, Material und Staerke im Text. Das Zahlenformat bleibt offen:
        `build_article_description` setzt die Werte roh ein, aus dem Modell
        kommen sie als Kommazahl ("89.0 x 67.0 mm") - offene Beobachtung,
        Aenderungs-Log 2026-09-28. Ohne Produkteinstellungen (leere Datenbank)
        steht das Material als Rohwert ("hdpe") statt als Label."""
        flach, header = _positionen(rechnung)
        assert re.search(r"89(\.0)? x 67(\.0)? mm", header["description"]), header["description"]
        assert "HDPE" in header["description"].upper() and "78" in header["description"]
        assert re.search(r"200(\.0)? x 300(\.0)? mm", flach["description"]), flach["description"]
        assert "LDPE" in flach["description"].upper() and "50" in flach["description"]

    def test_invoice_items_have_material_fields(self, rechnung):
        flach, header = _positionen(rechnung)
        assert (header["material"], header["width"], header["length"], header["material_thickness"]) \
            == ("hdpe", 89.0, 67.0, 78.0)
        assert (flach["material"], flach["width"], flach["length"]) == ("ldpe", 200.0, 300.0)

    def test_invoice_gross_total_calculation(self, rechnung):
        """(20.000 x 56,55 + 10.000 x 78,75) / 1.000 x 1,19."""
        assert rechnung[0]["gross_total"] == pytest.approx((1131.0 + 787.5) * 1.19, abs=0.02)

    def test_invoice_has_freight_id(self, rechnung):
        inv, k = rechnung
        assert inv["freight_id"] == k["fracht"]["id"]
