"""
Zahlungen landen nur einmal und nur auf zahlbaren Rechnungen (AUDIT.md #68).

`POST /invoices/{id}/confirm-payment` hatte drei Luecken:

* **kein Statusblick** - eine stornierte Rechnung nahm Zahlungen an und stand
  danach auf `paid`, weil `is_full_payment` im Zweifel `True` war;
* **Read-Modify-Write** auf der Zahlungsliste - von zwei gleichzeitigen
  Teilzahlungen verschwand eine;
* **Gutschrift erst angerechnet, dann verrechnet** - ohne Blick darauf, ob die
  Verrechnung noch griff. Eine schon verrechnete Gutschrift zaehlte ein zweites
  Mal, dieselbe ID zweimal im Aufruf ebenfalls.

Integrationstest gegen die laufende API. Rechnungen in einem Endzustand lassen
sich nicht ueber die API loeschen (CLAUDE.md 5.6a); aufgeraeumt wird deshalb
direkt ueber die Datenbank, ausschliesslich ueber die Marke in `notes`.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_ZAHLUNG_{uuid.uuid4().hex[:8]}"

#: 1.000 netto, 19 % - brutto 1.190.
RECHNUNG_NETTO = 1000.0
#: 500 netto, 19 % - brutto 595.
GUTSCHRIFT_BRUTTO = 595.0


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen_direkt()


def _aufraeumen_direkt():
    try:
        from pymongo import MongoClient
    except ImportError:      # pragma: no cover
        return
    url = os.environ.get("MONGO_URL")
    if not url:
        return
    try:
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        ids += [r["id"] for r in db.invoices.find({"storno_of_invoice_id": {"$in": ids}}, {"id": 1})]
        db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf nie den Lauf kippen
        pass


def _rechnung(session) -> dict:
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "payment_terms": "net_30",
        "notes": f"{MARKE} - Zahlung",
        "items": [{"article_name": "TEST_Zahlung", "quantity": 10000,
                   "price_per_1000": RECHNUNG_NETTO / 10, "total_price": RECHNUNG_NETTO,
                   "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _gutschrift(session) -> str:
    """Eine offene Gutschrift ueber 595 EUR, an einer eigenen Rechnung."""
    traeger = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": traeger["id"], "reason": "complaint",
        "items": [{"article_name": "TEST_Zahlung", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _zahlen(session, invoice_id, **felder):
    return session.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment",
                        json={"notes": MARKE, **felder}, timeout=TIMEOUT)


def _lesen(session, invoice_id) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _gs(session, cn_id) -> dict:
    r = session.get(f"{BASE_URL}/api/credit-notes/{cn_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _parallel(n, aufruf):
    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(aufruf, range(n)))


def _zweite_session(session):
    s = requests.Session()
    s.headers.update(session.headers)
    return s


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def test_stornierte_rechnung_nimmt_keine_zahlung(session):
    """Der Kern von Punkt 1: vorher 200 und danach `paid`."""
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno",
                        timeout=TIMEOUT).status_code == 200

    r = _zahlen(session, rechnung["id"], amount=1190.0, is_full_payment=True)
    assert r.status_code == 409, r.text
    assert "storniert" in r.json()["detail"]
    nachher = _lesen(session, rechnung["id"])
    assert nachher["status"] == "storniert"
    assert not nachher.get("payments")


def test_storno_beleg_nimmt_keine_zahlung(session):
    rechnung = _rechnung(session)
    storno = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=TIMEOUT)
    assert storno.status_code == 200, storno.text
    r = _zahlen(session, storno.json()["id"], amount=10.0)
    assert r.status_code == 409, r.text


def test_ohne_kennzeichen_ist_es_eine_teilzahlung(session):
    """Der Default war `True`: jede Zahlung ohne das Feld schloss die Rechnung."""
    rechnung = _rechnung(session)
    r = _zahlen(session, rechnung["id"], amount=10.0)
    assert r.status_code == 200, r.text
    assert _lesen(session, rechnung["id"])["status"] != "paid"


def test_vollzahlung_bleibt_moeglich(session):
    """Bestandsverhalten - die Oberflaeche schickt das Kennzeichen immer mit."""
    rechnung = _rechnung(session)
    r = _zahlen(session, rechnung["id"], amount=1190.0, is_full_payment=True)
    assert r.status_code == 200, r.text
    nachher = _lesen(session, rechnung["id"])
    assert nachher["status"] == "paid"
    assert nachher["paid_amount"] == pytest.approx(1190.0)


# ---------------------------------------------------------------------------
# Gleichzeitige Zahlungen
# ---------------------------------------------------------------------------

def test_gleichzeitige_teilzahlungen_gehen_alle_ein(session):
    """Punkt 2: vier Teilzahlungen zugleich, keine darf verschwinden."""
    rechnung = _rechnung(session)

    antworten = _parallel(4, lambda i: _zahlen(
        _zweite_session(session), rechnung["id"], amount=100.0 + i, is_full_payment=False))
    assert [a.status_code for a in antworten] == [200] * 4, [a.text for a in antworten]

    nachher = _lesen(session, rechnung["id"])
    assert sorted(p["amount"] for p in nachher["payments"]) == [100.0, 101.0, 102.0, 103.0]
    assert nachher["paid_amount"] == pytest.approx(406.0)


# ---------------------------------------------------------------------------
# Gutschriften
# ---------------------------------------------------------------------------

def test_dieselbe_gutschrift_zweimal_im_aufruf_zaehlt_einmal(session):
    rechnung = _rechnung(session)
    gs = _gutschrift(session)
    r = _zahlen(session, rechnung["id"], amount=0, credit_note_ids=[gs, gs])
    assert r.status_code == 200, r.text
    nachher = _lesen(session, rechnung["id"])
    assert nachher["paid_amount"] == pytest.approx(GUTSCHRIFT_BRUTTO)
    assert nachher["payments"][0]["credit_note_ids"] == [gs]


def test_verrechnete_gutschrift_wird_abgelehnt(session):
    """Vorher 200: der Betrag fiel still auf 0, die ID stand trotzdem an der
    Zahlung - die Rechnung behauptete eine Verrechnung, die woanders lag."""
    erste, zweite = _rechnung(session), _rechnung(session)
    gs = _gutschrift(session)
    assert _zahlen(session, erste["id"], amount=0, credit_note_ids=[gs]).status_code == 200

    r = _zahlen(session, zweite["id"], amount=0, credit_note_ids=[gs])
    assert r.status_code == 409, r.text
    assert not _lesen(session, zweite["id"]).get("payments")
    assert _gs(session, gs)["settled_invoice_id"] == erste["id"]


def test_gleichzeitige_verrechnung_zaehlt_die_gutschrift_einmal(session):
    """Punkt 3: dieselbe Gutschrift auf zwei Rechnungen zugleich."""
    rechnungen = [_rechnung(session), _rechnung(session)]
    gs = _gutschrift(session)

    antworten = _parallel(2, lambda i: _zahlen(
        _zweite_session(session), rechnungen[i]["id"], amount=0, credit_note_ids=[gs]))
    assert sorted(a.status_code for a in antworten) == [200, 409], [a.text for a in antworten]

    angerechnet = sum((_lesen(session, r["id"]).get("paid_amount") or 0) for r in rechnungen)
    assert angerechnet == pytest.approx(GUTSCHRIFT_BRUTTO)
    gewinner = rechnungen[[a.status_code for a in antworten].index(200)]
    assert _gs(session, gs)["settled_invoice_id"] == gewinner["id"]


def test_abgelehnte_zahlung_gibt_die_gutschrift_frei(session):
    """Die erste Gutschrift ist schon verrechnet, bevor die zweite scheitert.
    Sie muss danach wieder offen sein - sonst hinge sie an einer Rechnung,
    auf der gar keine Zahlung steht."""
    rechnung = _rechnung(session)
    frei, weg = _gutschrift(session), _gutschrift(session)
    assert session.put(f"{BASE_URL}/api/credit-notes/{weg}/settle", timeout=TIMEOUT,
                       json={"settlement_type": "auszahlung"}).status_code == 200

    r = _zahlen(session, rechnung["id"], amount=0, credit_note_ids=[frei, weg])
    assert r.status_code == 409, r.text
    zurueck = _gs(session, frei)
    assert zurueck["settlement_status"] == "offen"
    assert zurueck.get("settled_invoice_id") is None
    assert not _lesen(session, rechnung["id"]).get("payments")


def test_verrechnete_gutschrift_laesst_sich_nicht_mehr_auszahlen(session):
    rechnung = _rechnung(session)
    gs = _gutschrift(session)
    assert _zahlen(session, rechnung["id"], amount=0, credit_note_ids=[gs]).status_code == 200
    r = session.put(f"{BASE_URL}/api/credit-notes/{gs}/settle", timeout=TIMEOUT,
                    json={"settlement_type": "auszahlung"})
    assert r.status_code == 400, r.text
    assert _gs(session, gs)["settlement_status"] == "verrechnet"
