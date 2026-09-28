"""
Versand-Dialog der Einkaufsanfrage: Positionen und RPT-Infos einzeln waehlen.

POST /api/purchase-inquiries/{id}/email-preview nimmt `selected_item_ids` und
`rpt_selections` ({item_id: [index, ...]}) und zeigt nur das Gewaehlte
(services/email_service.py, `_build_rpt_line`).

Bis 2026-09-28 hing die Datei an EA-2026-00009/-00011 der Emergent-Sandbox.
Jetzt legt sie ihre Anfragen selbst an. Die RPT-Infos tragen eindeutige
Bestellnummern, damit "steht drin" und "steht nicht drin" wirklich trennen -
die alten Zusicherungen ("BEST-2026-00005 oder 20.000") waren zu weich.
Kein Test verschickt etwas (test_tests_versenden_nicht.py).
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_EA_Versanddialog")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def mit_rpt(daten):
    l1, l2 = daten.lieferant(), daten.lieferant()

    def rpt(nr, lieferant, menge, preis, tag):
        return {"order_number": nr, "date": f"2026-03-{tag:02d}T00:00:00", "quantity": menge,
                "price_per_1000": preis, "supplier_id": lieferant["id"],
                "supplier_name": lieferant["name"]}

    # Die RPT-Infos stehen an der Verkaufsanfrage; die Vorschau der
    # Einkaufsanfrage holt sie dort ab (Zuordnung ueber Artikel/Variante).
    va = daten.verkaufsanfrage(positionen=[
        daten.position(daten.artikel(name="TEST_Headerbeutel"), position_number=1,
                       rpt_infos=[rpt("RPT-A-0001", l1, 20000, 30.0, 6),
                                  rpt("RPT-A-0002", l2, 10000, 32.0, 9)]),
        daten.position(daten.artikel(name="TEST_Banderole"), position_number=2,
                       rpt_infos=[rpt("RPT-B-0001", l1, 5000, 40.0, 7),
                                  rpt("RPT-B-0002", l2, 8000, 41.0, 8)]),
    ])
    r = daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ea_id = r.json()["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    ids = [i["id"] for i in sorted(ea["items"], key=lambda i: i["position_number"])]
    return ea_id, ids


@pytest.fixture(scope="module")
def ohne_rpt(daten):
    ea = daten.einkaufsanfrage(positionen=[
        daten.position(daten.artikel(name="TEST_Flachbeutel"), position_number=1),
        daten.position(daten.artikel(name="TEST_Headerbeutel2"), position_number=2),
    ])
    ea = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")
    return ea["id"], [i["id"] for i in ea["items"]]


def _vorschau(daten, ea_id, **rumpf) -> dict:
    rumpf.setdefault("language", "de")
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                     json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


class TestEmailPreviewWithSelections:

    def test_email_preview_with_all_items_selected(self, daten, mit_rpt):
        ea_id, ids = mit_rpt
        data = _vorschau(daten, ea_id, selected_item_ids=ids,
                         rpt_selections={ids[0]: [0, 1], ids[1]: [0, 1]})
        assert "subject" in data and data["language"] == "de"
        html = data["positions_html"]
        for teil in ("Position 1", "Position 2", "TEST_Headerbeutel", "TEST_Banderole",
                     "RPT-A-0001", "RPT-A-0002", "RPT-B-0001", "RPT-B-0002"):
            assert teil in html, teil

    def test_email_preview_with_single_item_selected(self, daten, mit_rpt):
        ea_id, ids = mit_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=[ids[0]],
                         rpt_selections={ids[0]: [0, 1]})["positions_html"]
        assert "TEST_Headerbeutel" in html
        assert "TEST_Banderole" not in html

    def test_email_preview_with_partial_rpt_selection(self, daten, mit_rpt):
        ea_id, ids = mit_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=[ids[0]],
                         rpt_selections={ids[0]: [0]})["positions_html"]
        assert "RPT-A-0001" in html
        assert "RPT-A-0002" not in html

    def test_email_preview_with_no_rpt_selections(self, daten, mit_rpt):
        ea_id, ids = mit_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=[ids[0]],
                         rpt_selections={ids[0]: []})["positions_html"]
        assert "TEST_Headerbeutel" in html
        assert "RPT-" not in html

    def test_email_preview_with_no_items_selected(self, daten, mit_rpt):
        ea_id, _ = mit_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=[], rpt_selections={})["positions_html"]
        assert "Position 1" not in html and "Position 2" not in html

    def test_email_preview_inquiry_without_rpt_infos(self, daten, ohne_rpt):
        ea_id, ids = ohne_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=ids, rpt_selections={})["positions_html"]
        assert "Position 1" in html and "Position 2" in html
        assert "RPT-" not in html

    def test_email_preview_language_change(self, daten, mit_rpt):
        ea_id, ids = mit_rpt
        assert _vorschau(daten, ea_id, language="de", selected_item_ids=ids)["language"] == "de"
        assert _vorschau(daten, ea_id, language="en", selected_item_ids=ids)["language"] == "en"


class TestEmailPreviewRptInfoContent:

    def test_rpt_info_displays_all_fields(self, daten, mit_rpt):
        """Bestellnummer, Datum, Menge, Preis je 1.000."""
        ea_id, ids = mit_rpt
        html = _vorschau(daten, ea_id, selected_item_ids=[ids[0]],
                         rpt_selections={ids[0]: [0]})["positions_html"]
        assert "RPT-A-0001" in html
        assert "06.03.2026" in html
        assert "20.000" in html
        assert "30.00 €/1000" in html


class TestSendEmailWithSelections:

    def test_send_email_accepts_selection_parameters(self, daten, mit_rpt):
        """Die Auswahlparameter werden angenommen (kein 422). Ohne Empfaenger
        lehnt der Endpunkt mit 400 ab, bevor er etwas rendert oder verschickt.
        Bis 2026-09-28 stand hier test@example.com - mit gesetztem
        RESEND_API_KEY ging das raus."""
        ea_id, ids = mit_rpt
        r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/send-email", timeout=TIMEOUT,
                         json={"language": "de", "selected_item_ids": [ids[0]],
                               "rpt_selections": {ids[0]: [0]}})
        assert r.status_code == 400, r.text
