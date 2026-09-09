"""
Skonto gehoert zur Zahlung, nicht zur Rechnung (AUDIT.md #31).

`confirm-payment` berechnete den Skonto als ``brutto * satz`` - also auf den
**vollen** Rechnungsbetrag - und das **je Zahlung**. Danach summierte

    total_paid = sum(amount + credit_amount) + sum(skonto_amount wenn angewandt)

alle diese Betraege auf. Zwei Teilzahlungen mit Skonto zaehlten den Skonto
damit doppelt: die Rechnung galt als bezahlt oder sogar ueberzahlt, obwohl
Geld fehlte. Im Mahnwesen taucht sie danach nie wieder auf.

Richtig ist die Sicht der einzelnen Zahlung: wer 2 % Skonto zieht, ueberweist
98 % der Forderung. Die Zahlung tilgt also ``betrag / (1 - satz)``, und die
Differenz ist der gewaehrte Skonto.

Integrationstest gegen die laufende API.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_SKONTO_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen()


def _aufraeumen():
    """Bezahlte Rechnungen sind seit #13 nicht mehr ueber die API loeschbar."""
    try:
        from pymongo import MongoClient
        url = os.environ.get("MONGO_URL")
        if not url:
            return
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        db.invoices.delete_many({"notes": {"$regex": MARKE}})
        client.close()
    except Exception:
        pass


def _rechnung(session, netto: float = 1000.0) -> dict:
    """Brutto = netto * 1,19. `net_30` bringt Skonto mit."""
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing",
        "customer_id": "",
        "payment_terms": "net_30",
        "notes": f"{MARKE} - Skonto",
        "items": [{"article_name": "TEST_Skonto", "quantity": 10000,
                   "price_per_1000": netto / 10, "total_price": netto,
                   "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _info(session, invoice_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _zahlen(session, invoice_id: str, betrag: float, skonto: bool, voll: bool = False):
    return session.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment",
                        timeout=TIMEOUT, json={
                            "amount": betrag, "skonto_applied": skonto,
                            "is_full_payment": voll, "notes": MARKE})


def _stand(session, invoice_id: str) -> dict:
    return session.get(f"{BASE_URL}/api/invoices/{invoice_id}", timeout=TIMEOUT).json()


def test_skonto_richtet_sich_nach_der_zahlung(session):
    """Der Kern: nicht mehr `brutto * satz`, sondern der Anteil dieser Zahlung."""
    rechnung = _rechnung(session)
    brutto = _info(session, rechnung["id"])["gross_total"]
    satz = (_stand(session, rechnung["id"]).get("skonto_percentage") or 0) / 100
    if not satz:
        pytest.skip("keine Skonto-Konfiguration fuer net_30")

    r = _zahlen(session, rechnung["id"], 300.0, skonto=True)
    assert r.status_code == 200, r.text

    erwartet = round((300.0 / (1 - satz)) - 300.0, 2)
    zahlung = _stand(session, rechnung["id"])["payments"][0]
    assert abs(zahlung["skonto_amount"] - erwartet) < 0.02, (
        f"{zahlung['skonto_amount']} statt {erwartet} - Skonto auf den vollen "
        f"Rechnungsbetrag von {brutto} gerechnet?")
    assert zahlung["skonto_amount"] < brutto * satz, "immer noch der volle Rechnungsskonto"


def test_zwei_teilzahlungen_tilgen_nur_ihren_eigenen_anteil(session):
    """Vorher bekam **jede** Zahlung den Skonto der *ganzen* Rechnung gutgeschrieben.

    Zwei Teilzahlungen tilgten damit weit mehr, als der Kunde ueberwiesen hat.
    """
    rechnung = _rechnung(session)
    brutto = _info(session, rechnung["id"])["gross_total"]
    satz = (_stand(session, rechnung["id"]).get("skonto_percentage") or 0) / 100
    if not satz:
        pytest.skip("keine Skonto-Konfiguration fuer net_30")

    betraege = [300.0, 300.0]
    for betrag in betraege:
        assert _zahlen(session, rechnung["id"], betrag, skonto=True).status_code == 200

    stand = _stand(session, rechnung["id"])
    erwartet = round(sum(b / (1 - satz) for b in betraege), 2)
    voller_rechnungsskonto = round(brutto * satz, 2)

    assert abs(stand["paid_amount"] - erwartet) < 0.05, (
        f"getilgt {stand['paid_amount']} statt {erwartet}; mit dem alten Fehler "
        f"waeren es {round(sum(betraege) + 2 * voller_rechnungsskonto, 2)} "
        f"(zweimal der volle Rechnungsskonto von {voller_rechnungsskonto})")
    assert stand["paid_amount"] < brutto, "600 EUR koennen 1190 EUR nicht tilgen"


def test_ohne_skonto_bleibt_alles_beim_alten(session):
    """Bestandsverhalten."""
    rechnung = _rechnung(session)
    assert _zahlen(session, rechnung["id"], 500.0, skonto=False).status_code == 200
    stand = _stand(session, rechnung["id"])
    assert stand["paid_amount"] == 500.0
    assert stand["payments"][0]["skonto_amount"] == 0


def test_volle_zahlung_mit_skonto_tilgt_genau(session):
    """Die uebliche Buchung: der Kunde zieht Skonto und die Forderung ist weg."""
    rechnung = _rechnung(session)
    info = _info(session, rechnung["id"])
    if not info.get("within_skonto_period", True) or not info.get("skonto_amount"):
        pytest.skip("keine Skonto-Frist aktiv")

    betrag = info["expected_with_skonto"]
    assert _zahlen(session, rechnung["id"], betrag, skonto=True, voll=True).status_code == 200

    stand = _stand(session, rechnung["id"])
    assert abs(stand["paid_amount"] - info["gross_total"]) < 0.05, (
        "die Forderung ist nicht genau getilgt")


def test_skonto_kann_die_forderung_nicht_ueberschreiten(session):
    """Deckel: auch eine ueberhoehte Zahlung mit Skonto tilgt hoechstens brutto."""
    rechnung = _rechnung(session)
    brutto = _info(session, rechnung["id"])["gross_total"]
    assert _zahlen(session, rechnung["id"], brutto, skonto=True, voll=True).status_code == 200
    assert _stand(session, rechnung["id"])["paid_amount"] <= brutto + 0.02
