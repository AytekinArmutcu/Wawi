"""
Rechnung mit Gutschrift bezahlen: payment-info, Skonto, Verrechnung, Status.

Ablauf wie im Zahlungs-Dialog: payment-info zeigt offene Gutschriften des
Kunden und rechnet Skonto vor; confirm-payment mit credit_note_ids verrechnet
die Gutschrift, danach steht sie unter settled_credits und die Rechnung ist
bezahlt (CLAUDE.md §5.6a).

Bis 2026-09-28 hing die Datei an AR-2026-00004 und GS-2026-00001 der
Emergent-Sandbox, und fast jede Pruefung stand in einem "if ...", das ohne
diese Daten nichts pruefte. Randfaelle (fremde Gutschrift, zweimal
verrechnen, gleichzeitige Zahlungen) pruefen test_gutschrift_verrechnung.py
und test_zahlung_bedingt.py.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

NETTO = 1000.0        # Rechnung: 1.190,00 brutto, net_30 -> 2 % Skonto
GS_NETTO = 200.0      # Gutschrift: 238,00 brutto


@pytest.fixture(scope="module")
def fall():
    d = Testdaten(sitzung(), "TEST_Zahlung_mit_GS")
    kunde = d.kunde()

    def rechnung(netto):
        r = d.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
            "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
            "notes": f"{d.marke}",
            "items": [{"article_name": "TEST_Beutel", "quantity": 10000,
                       "price_per_1000": netto / 10, "total_price": netto, "tax_rate": 19.0}]})
        assert r.status_code in (200, 201), r.text
        d.merken(f"/api/invoices/{r.json()['id']}")
        return r.json()

    ziel, traeger = rechnung(NETTO), rechnung(GS_NETTO)
    r = d.s.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": traeger["id"], "reason": "complaint",
        "items": [{"article_name": "TEST_Beutel", "quantity": 10000,
                   "price_per_1000": GS_NETTO / 10, "total_price": GS_NETTO, "tax_rate": 19.0}]})
    assert r.status_code in (200, 201), r.text
    gutschrift = r.json()
    vorher = d.lesen(f"/api/invoices/{ziel['id']}/payment-info")
    yield {"d": d, "rechnung": ziel, "gutschrift": gutschrift, "vorher": vorher}
    d.aufraeumen()


class TestCreditNotePayment:

    def test_01_payment_info_returns_open_credits(self, fall):
        info = fall["vorher"]
        for feld in ("open_credits", "settled_credits", "settled_credit_total",
                     "remaining_amount", "expected_with_skonto"):
            assert feld in info, feld
        assert [c["id"] for c in info["open_credits"]] == [fall["gutschrift"]["id"]]

    def test_02_open_credit_has_correct_structure(self, fall):
        gs = fall["vorher"]["open_credits"][0]
        for feld in ("id", "credit_note_number", "amount"):
            assert feld in gs, feld

    def test_03_skonto_calculation_correct(self, fall):
        info = fall["vorher"]
        assert info["skonto_percentage"] == 2.0
        assert info["skonto_amount"] == pytest.approx(round(1190.0 * 0.02, 2), abs=0.01)
        assert info["expected_with_skonto"] == pytest.approx(
            info["remaining_amount"] - info["skonto_amount"], abs=0.01)

    def test_04_credit_note_amount_calculation(self, fall):
        """Die Gutschrift zaehlt brutto: 200 netto x 1,19."""
        assert fall["vorher"]["open_credits"][0]["amount"] == pytest.approx(GS_NETTO * 1.19, abs=0.01)

    def test_05_confirm_payment_with_credit_note(self, fall):
        d, info = fall["d"], fall["vorher"]
        gs = info["open_credits"][0]
        r = d.s.post(f"{BASE_URL}/api/invoices/{fall['rechnung']['id']}/confirm-payment",
                     timeout=TIMEOUT, json={
                         "amount": round(info["expected_with_skonto"] - gs["amount"], 2),
                         "skonto_applied": True, "date": "2026-04-06",
                         "notes": "TEST Zahlung mit Gutschrift",
                         "credit_note_ids": [gs["id"]], "is_full_payment": True})
        assert r.status_code == 200, r.text

    def test_06_credit_note_marked_as_settled(self, fall):
        gs = fall["d"].lesen(f"/api/credit-notes/{fall['gutschrift']['id']}")
        assert gs["settlement_status"] == "verrechnet"
        assert gs["settled_invoice_id"] == fall["rechnung"]["id"]

    def test_07_settled_credits_in_payment_info(self, fall):
        info = fall["d"].lesen(f"/api/invoices/{fall['rechnung']['id']}/payment-info")
        assert info["open_credits"] == []
        assert [c["id"] for c in info["settled_credits"]] == [fall["gutschrift"]["id"]]
        for feld in ("credit_note_number", "amount", "settled_date"):
            assert feld in info["settled_credits"][0], feld
        assert info["settled_credit_total"] == pytest.approx(GS_NETTO * 1.19, abs=0.01)

    def test_08_invoice_status_is_paid(self, fall):
        assert fall["d"].lesen(f"/api/invoices/{fall['rechnung']['id']}")["status"] == "paid"
