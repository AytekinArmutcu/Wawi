"""
Produkt → Reiter „Historie“: Belegverlauf und Kennzahlen.

Bis 2026-10-07 stand dort nur „In Entwicklung“. `GET /articles/{id}/history`
leitet den Verlauf aus Angeboten, ABs, Bestellungen und Rechnungen ab
(`services/article_history`). Geprüft werden die Preise je Belegart, die
Zählregel (Entwurf, Storno, zusammengeführt), der Filter auf einen Artikel
und die Kennzahlen - im Unit-Teil ohne Datenbank, im Integrationsteil über die
echte API gegen die Rechnungsliste.

**Es wird nie `send-email` aufgerufen.**
"""
import os
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

ALLES = {"quote": True, "confirmation": True, "purchase_order": True, "invoice": True}


def _pos(menge, **extra):
    return {"article_id": "a1", "variant_id": "v1", "variant_number": "1111111",
            "quantity": menge, "tax_rate": 19.0, **extra}


# ---------------------------------------------------------------------------
# Unit: services/article_history
# ---------------------------------------------------------------------------

def test_preise_je_belegart():
    from services.article_history import eintraege

    angebot = [{"id": "q", "quote_number": "ANG-1", "status": "approved",
                "created_at": "2026-03-01", "customer_id": "k1", "customer_name": "Kunde",
                "items": [_pos(10000, selected_quantity=20000, price_per_1000=50)]}]
    bestellung = [{"id": "b", "order_number": "BEST-1", "status": "ordered",
                   "created_at": "2026-03-02", "supplier_id": "l1", "supplier_name": "Lieferant",
                   "items": [_pos(20000, price_per_1000=0, purchase_price_per_1000=19)]}]
    rechnung = [{"id": "r", "invoice_number": "AR-1", "status": "sent",
                 "invoice_date": "2026-04-01", "customer_id": "k1", "customer_name": "Kunde",
                 "items": [{"article_id": "a1", "article_number": "1111111", "quantity": 20000,
                            "price_per_1000": 50, "tax_rate": 19.0,
                            "cliche_costs": 80, "color_count": "1"}]}]

    q = eintraege("quote", angebot, "a1")[0]
    assert (q["menge"], q["preis_je_1000"], q["netto"]) == (20000, 50, 1000)   # Freigabemenge
    b = eintraege("purchase_order", bestellung, "a1")[0]
    assert (b["preis_je_1000"], b["netto"], b["partner"]) == (19, 380, "Lieferant")  # EK
    r = eintraege("invoice", rechnung, "a1")[0]
    assert (r["netto"], r["artikelnummer"]) == (1000, "1111111")               # ohne Klischee
    assert r["datum"].startswith("2026-04-01")


def test_zaehlregel_und_zusammengefuehrt():
    from services.article_history import eintraege

    angebote = [
        {"id": "m", "status": "merged", "created_at": "2026-01-01", "items": [_pos(1, price_per_1000=1)]},
        {"id": "x", "status": "draft", "created_at": "2026-01-02", "items": [_pos(1, price_per_1000=1)]},
    ]
    assert [z["beleg_id"] for z in eintraege("quote", angebote, "a1")] == ["x"]
    rechnungen = [
        {"id": "e", "status": "draft", "invoice_date": "2026-01-01", "items": [_pos(1)]},
        {"id": "s", "status": "storniert", "invoice_date": "2026-01-01", "items": [_pos(1)]},
        {"id": "o", "status": "sent", "invoice_date": "2026-01-01", "items": [_pos(1)],
         "is_storno": True},
        {"id": "g", "status": "paid", "invoice_date": "2026-01-01", "items": [_pos(1)]},
    ]
    zaehlt = {z["beleg_id"]: z["zaehlt"] for z in eintraege("invoice", rechnungen, "a1")}
    assert zaehlt == {"e": False, "s": False, "o": False, "g": True}


def test_filter_auf_einen_artikel():
    from services.article_history import eintraege

    belege = [{"id": "r", "status": "sent", "invoice_date": "2026-01-01", "items": [
        {"article_id": "a1", "article_number": "1111111", "quantity": 1},
        {"article_id": "a1", "article_number": "2222222", "quantity": 2},
        {"article_id": "a1", "variant_id": "v1", "quantity": 3},
        {"article_id": "anders", "article_number": "1111111", "quantity": 4},
    ]}]
    variante = {"id": "v1", "nummer": "1111111"}
    assert [z["menge"] for z in eintraege("invoice", belege, "a1", variante)] == [1, 3]
    assert len(eintraege("invoice", belege, "a1")) == 3


def test_kennzahlen_und_rechte():
    from services.article_history import kennzahlen

    zeilen = [
        {"typ": "invoice", "zaehlt": True, "menge": 10000, "netto": 1000, "partner_id": "k1",
         "datum": "2026-01-01T00:00:00+00:00"},
        {"typ": "invoice", "zaehlt": True, "menge": 10000, "netto": 1200, "partner_id": "k2",
         "datum": "2026-02-01T00:00:00+00:00"},
        {"typ": "invoice", "zaehlt": False, "menge": 99999, "netto": 99999, "partner_id": "k3",
         "datum": "2026-02-01T00:00:00+00:00"},
        {"typ": "purchase_order", "zaehlt": True, "menge": 20000, "netto": 380,
         "partner_id": "l", "datum": "2026-01-01T00:00:00+00:00"},
        {"typ": "confirmation", "zaehlt": True, "menge": 1, "netto": 1, "partner_id": "k1",
         "datum": "2026-03-05T00:00:00+00:00"},
    ]
    k = kennzahlen(zeilen, ALLES)
    assert (k["menge_verkauft"], k["umsatz_netto"], k["vk_je_1000"], k["kunden"]) == (20000, 2200, 110, 2)
    assert (k["menge_eingekauft"], k["ek_je_1000"]) == (20000, 19)
    assert k["letzter_auftrag"].startswith("2026-03-05")

    nur_verkauf = kennzahlen(zeilen, {**ALLES, "invoice": False, "purchase_order": False})
    assert nur_verkauf["umsatz_netto"] is None and nur_verkauf["ek_je_1000"] is None
    assert nur_verkauf["letzter_auftrag"] is not None


# ---------------------------------------------------------------------------
# Integration: GET /articles/{id}/history
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        s = sitzung()
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    d = Testdaten(s, "TEST_ProduktHistorie")
    yield d
    d.aufraeumen()


def test_verlauf_und_kennzahlen_ueber_die_api(daten):
    produkt = daten.artikel()
    kunde = daten.kunde()
    angebot = daten.angebot(kunde=kunde, positionen=[
        daten.position(produkt),
        daten.position(produkt, position_number=2, width=333, length=444, quantity=2000),
    ])
    varianten = daten.lesen(f"/api/articles/{produkt['id']}")["variants"]
    assert len(varianten) == 2
    erste = next(v for v in varianten if v["width"] == 100)

    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "items": [{"article_id": produkt["id"], "article_name": produkt["name"],
                   "article_number": erste["article_number_7"], "quantity": 5000,
                   "price_per_1000": 120, "total_price": 600, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")
    assert daten.s.put(f"{BASE_URL}/api/invoices/{rechnung['id']}/status",
                       json={"status": "sent"}, timeout=TIMEOUT).status_code == 200

    h = daten.lesen(f"/api/articles/{produkt['id']}/history")
    typen = sorted(z["typ"] for z in h["eintraege"])
    assert typen == ["invoice", "quote", "quote"], h["eintraege"]
    assert h["kennzahlen"]["umsatz_netto"] == 600.0
    assert h["kennzahlen"]["menge_verkauft"] == 5000
    assert h["kennzahlen"]["kunden"] == 1
    assert {a["id"] for a in h["artikel"]} == {v["id"] for v in varianten}
    assert all(h["sichtbar"].values())                       # Admin sieht alles

    nur_erste = daten.lesen(f"/api/articles/{produkt['id']}/history?variant_id={erste['id']}")
    assert sorted(z["typ"] for z in nur_erste["eintraege"]) == ["invoice", "quote"]
    assert all(z["beleg_id"] in (angebot["id"], rechnung["id"]) for z in nur_erste["eintraege"])

    jahr = h["jahre"][0]
    assert daten.lesen(f"/api/articles/{produkt['id']}/history?jahr={jahr}")["eintraege"]
    assert daten.lesen(f"/api/articles/{produkt['id']}/history?jahr=1999")["eintraege"] == []


def test_falsche_angaben(daten):
    produkt = daten.artikel()
    s = daten.s
    assert s.get(f"{BASE_URL}/api/articles/gibt-es-nicht/history", timeout=TIMEOUT).status_code == 404
    assert s.get(f"{BASE_URL}/api/articles/{produkt['id']}/history?variant_id=x",
                 timeout=TIMEOUT).status_code == 404
    assert s.get(f"{BASE_URL}/api/articles/{produkt['id']}/history?jahr=26",
                 timeout=TIMEOUT).status_code == 422
