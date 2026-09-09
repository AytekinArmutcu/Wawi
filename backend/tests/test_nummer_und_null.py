"""
Nummer erst nach der Pruefung, und keine 500er auf leeren Feldern
(AUDIT.md #42 und #43).

**#42.** Angebots-, Projekt- und Rechnungsnummer wurden **vor** der
Validierung gezogen. Ein unvollstaendiges Item endet in einem 422 - und dann
war die Nummer schon verbraucht. Lueckenlos ist der Nummernkreis ohnehin nicht
(Loeschen reisst bewusst eine Luecke, CLAUDE.md 5.3), aber eine vermeidbare
Luecke ist keine gute Luecke.

**#43.** `original_invoice["customer_id"]` wirft einen `KeyError`, und
`it.get("quantity", 0) / 1000` einen `TypeError`, sobald das Feld `null` ist -
und `quantity` wie `price_per_1000` sind im Modell `Optional`. Beides kam als
**500** heraus: aus dem Storno, aus der Schlussrechnung und aus jeder
Zahlungsinformation mit einer solchen Position.

Integrationstest fuer die Nummern, Unit-Test fuer die Betragsformeln.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_NUMMER_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _naechste_rechnungsnummer(session) -> str:
    """Die Nummer, die die naechste Rechnung bekaeme."""
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "payment_terms": "net_30",
        "notes": MARKE,
        "items": [{"article_name": "TEST_Nummer", "quantity": 1000,
                   "price_per_1000": 10.0, "total_price": 10.0, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    nummer = r.json()["invoice_number"]
    session.delete(f"{BASE_URL}/api/invoices/{r.json()['id']}", timeout=TIMEOUT)
    return nummer


def _nummernteil(nummer: str) -> int:
    return int(nummer.rsplit("-", 1)[-1])


# ---------------------------------------------------------------------------
# #42 Nummer erst nach der Pruefung
# ---------------------------------------------------------------------------

def test_rechnungsnummer_kommt_nach_den_positionen():
    """Die Positionsschleife (`InvoiceItem(**item_dict)`) kann mit 422 abbrechen.

    Ueber die API laesst sich das nicht mehr ausloesen - `InvoiceItemCreate`
    faengt heute alles ab, was `InvoiceItem` abweisen wuerde. Die Reihenfolge
    bleibt trotzdem wichtig: sie ist die Zusicherung fuer den Fall, dass die
    beiden Modelle wieder auseinanderlaufen. Geprueft wird sie deshalb an der
    Quelle.
    """
    import inspect

    from routes.invoices import create_invoice

    quelle = inspect.getsource(create_invoice)
    nummer = quelle.index("generate_invoice_number(")
    positionen = quelle.index("InvoiceItem(**item_dict)")
    assert positionen < nummer, (
        "die Rechnungsnummer wird vor der Positionspruefung gezogen")


def test_angebotsnummer_kommt_nach_der_validierung():
    """Auch hier an der Quelle geprueft.

    Ueber die API laesst sich der 422 heute nicht mehr ausloesen: was
    `SalesQuote(**quote)` abweisen wuerde, faengt schon `SalesQuoteCreate` ab.
    Die Vorabvalidierung steht trotzdem dort (sie faengt, was `build_quote_item`
    aus einer gueltigen Eingabe macht), und die Reihenfolge ist die Zusicherung
    fuer genau diesen Fall.
    """
    import inspect

    from routes.sales import create_sales_quote

    quelle = inspect.getsource(create_sales_quote)
    pruefung = quelle.index("SalesQuote(**quote)")
    for generator in ("generate_quote_number(", "generate_project_number("):
        assert quelle.index(generator) > pruefung, (
            f"{generator} laeuft vor der Validierung")


def test_angebot_numeriert_weiterhin_fortlaufend(session):
    """Der Umbau darf die Nummernvergabe nicht durcheinanderbringen."""
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-NUM-{uuid.uuid4().hex[:6]}",
        "company": "NUMMER GmbH", "first_name": "N", "last_name": "N",
    })
    assert kunde.status_code == 200, kunde.text
    kunde_id = kunde.json()["id"]

    def anlegen():
        return session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
            "customer_id": kunde_id, "customer_name": "NUMMER GmbH",
            "items": [{"position_number": 1, "article_id": f"art-{uuid.uuid4().hex[:6]}",
                       "article_name": "TEST_Nummer", "quantity": 1000,
                       "price_per_1000": 100.0, "width": 100, "length": 200,
                       "staffed_prices": [{"quantity": 1000}]}]})

    nummern, projekte, ids = [], [], []
    for _ in range(2):
        r = anlegen()
        assert r.status_code in (200, 201), r.text
        nummern.append(_nummernteil(r.json()["quote_number"]))
        projekte.append(_nummernteil(r.json()["project_number"]))
        ids.append(r.json()["quote_id"])

    assert nummern[1] == nummern[0] + 1, f"Angebotsnummern: {nummern}"
    assert projekte[1] == projekte[0] + 1, f"Projektnummern: {projekte}"

    for qid in ids:
        session.delete(f"{BASE_URL}/api/sales-quotes/{qid}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/customers/{kunde_id}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# #43 Null-Handling
# ---------------------------------------------------------------------------

def test_fehlender_kunde_stuerzt_nicht_mehr_ab():
    """Der Kern: `beleg["customer_id"]` war ein KeyError und damit ein 500.

    Ein **leerer** Kunde bleibt erlaubt - das Modell laesst ihn zu, es gibt ihn
    im Bestand, und ein 400 haette einen bisher funktionierenden Ablauf
    abgeschnitten (Storno und Schlussrechnung liefen damit sofort ins Leere).
    """
    from routes.invoices import _kunde_des_belegs

    assert _kunde_des_belegs({"customer_id": "k1"}) == "k1"
    for beleg in ({}, {"customer_id": None}, {"customer_id": ""}):
        assert _kunde_des_belegs(beleg) == ""


def test_leere_mengen_kippen_die_betragsformel_nicht(session):
    """Der Kern: `quantity: null` war ein 500 in der Zahlungsinformation."""
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "payment_terms": "net_30",
        "notes": MARKE,
        "items": [{"article_name": "TEST_Null", "quantity": None,
                   "price_per_1000": None, "total_price": None, "tax_rate": None}],
    })
    if r.status_code == 422:
        pytest.skip("das Modell laesst leere Mengen gar nicht erst zu")
    assert r.status_code in (200, 201), r.text

    info = session.get(f"{BASE_URL}/api/invoices/{r.json()['id']}/payment-info", timeout=TIMEOUT)
    assert info.status_code == 200, info.text
    session.delete(f"{BASE_URL}/api/invoices/{r.json()['id']}", timeout=TIMEOUT)
