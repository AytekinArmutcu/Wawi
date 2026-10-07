"""
Kunde → Reiter „Umsätze“: Beträge wie in der Rechnungsliste.

Bis 2026-10-07 las `GET /customers/{id}/sales` das Feld `gross_total`, das an
keiner Rechnung gespeichert wird - der Umsatz war immer 0. `/products`
gruppierte nach Beschreibungstext und rechnete mit `unit_price`, das
Rechnungspositionen nicht führen. Entwürfe zählten mit.

Geprüft über die echte API: eine gestellte Rechnung und ein Entwurf; Umsatz,
Brutto (= `gross_total` der Rechnungsliste), offener Betrag und die
Produktzeile müssen stimmen, der Entwurf erscheint nur als Hinweis.

**Es wird nie `send-email` aufgerufen.**
"""
import pytest
import requests

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_KundenUmsatz")
    yield d
    d.aufraeumen()


def _rechnung(daten, kunde, produkt, menge, preis_je_1000, status=None):
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "payment_terms": "net_30", "notes": "TEST_KundenUmsatz",
        "items": [{"article_id": produkt["id"], "article_name": produkt["name"],
                   "article_number": "7654321", "quantity": menge,
                   "price_per_1000": preis_je_1000,
                   "total_price": menge * preis_je_1000 / 1000, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")
    if status:
        r = daten.s.put(f"{BASE_URL}/api/invoices/{rechnung['id']}/status",
                        json={"status": status}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
    return rechnung


def test_umsatz_und_produkte_wie_die_rechnungsliste(daten):
    kunde = daten.kunde()
    produkt = daten.artikel()
    gestellt = _rechnung(daten, kunde, produkt, 10000, 100, status="sent")
    _rechnung(daten, kunde, produkt, 20000, 999)          # bleibt Entwurf

    liste = daten.s.get(f"{BASE_URL}/api/invoices", timeout=TIMEOUT).json()
    brutto_liste = next(i for i in liste if i["id"] == gestellt["id"])["gross_total"]

    umsatz = daten.lesen(f"/api/customers/{kunde['id']}/sales")
    assert umsatz["umsatz_netto"] == 1000.0, umsatz
    assert umsatz["umsatz_brutto"] == pytest.approx(brutto_liste)
    assert umsatz["invoice_count"] == 1
    assert umsatz["entwuerfe"] == 1
    assert umsatz["offen_brutto"] == pytest.approx(brutto_liste)
    assert sum(umsatz["monthly_sales"].values()) == 1000.0

    produkte = daten.lesen(f"/api/customers/{kunde['id']}/products")["products"]
    assert len(produkte) == 1, produkte
    p = produkte[0]
    assert p["article_id"] == produkt["id"] and p["variant_number"] == "7654321"
    assert p["total_quantity"] == 10000
    assert p["total_value"] == 1000.0
    assert p["average_price_per_1000"] == 100.0

    belege = daten.lesen(f"/api/customers/{kunde['id']}/documents")["documents"]
    beleg = next(b for b in belege if b["id"] == gestellt["id"])
    assert beleg["amount"] == pytest.approx(brutto_liste), beleg


def test_unbekannter_kunde(daten):
    assert daten.s.get(f"{BASE_URL}/api/customers/gibt-es-nicht/sales",
                       timeout=TIMEOUT).status_code == 404
