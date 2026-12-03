"""
Sammelbelege reservieren ihre Quellen, bevor sie entstehen (AUDIT.md #15).

Beide Kombinier-Endpunkte liefen bis 2026-09-09 in dieser Reihenfolge: Quellen
lesen und pruefen, Sammelbeleg **einfuegen**, danach die Quellen per
``update_many`` auf ``merged`` setzen - ohne Status und ohne ``merged_into``
im Filter.

Zwischen Pruefung und Markierung liegt ein Fenster. Kombinieren zwei Nutzer
ueberlappende Belege gleichzeitig, laufen dieselben Positionen in **zwei**
Sammelbelege, beide mit verbrauchter Beleg- und Projektnummer, und die
gemeinsame Quelle zeigt am Ende nur auf einen davon. Fachlich heisst das:
dieselbe Ware zweimal angeboten bzw. zweimal bestellt.

Die Reihenfolge ist jetzt umgedreht - erst reservieren, dann einfuegen - und
die Bedingung steht im Filter statt in einer vorgelagerten Pruefung.

Integrationstest gegen die laufende API; der Kern braucht echte
Gleichzeitigkeit, deshalb Threads.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen, nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def aufraeumen(session):
    ids = {"sales-quotes": [], "purchase-orders": [], "customers": [],
           "suppliers": [], "articles": []}
    yield ids
    for pfad in ("purchase-orders", "sales-quotes", "articles", "customers", "suppliers"):
        # Rueckwaerts: die Sammelbestellung vor ihren Quellen - sie gibt sie
        # beim Loeschen frei, vorher ist eine Quelle nicht loeschbar.
        for oid in reversed(ids[pfad]):
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{oid}", timeout=TIMEOUT), f"/api/{pfad}/{oid}")
        if pfad == "purchase-orders":
            bestellungen_direkt_entfernen(ids[pfad])


@pytest.fixture
def stammdaten(session, aufraeumen):
    suffix = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-COMB-{suffix}",
        "company": f"COMBINE GmbH {suffix}",
        "first_name": "Kombi", "last_name": f"Kunde_{suffix}",
    })
    assert kunde.status_code == 200, kunde.text
    aufraeumen["customers"].append(kunde.json()["id"])

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-COMB-{suffix}", "name": f"COMBINE Lieferant {suffix}",
    })
    assert lieferant.status_code == 200, lieferant.text
    aufraeumen["suppliers"].append(lieferant.json()["id"])

    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT,
                           json={"name": f"COMBINE_Artikel_{suffix}"})
    assert artikel.status_code in (200, 201), artikel.text
    artikel = artikel.json()["article"]
    aufraeumen["articles"].append(artikel["id"])

    return {"kunde": kunde.json(), "lieferant": lieferant.json(), "artikel": artikel}


# ---------------------------------------------------------------------------
# Angebote
# ---------------------------------------------------------------------------

def _angebot(session, stammdaten, aufraeumen, status: str = "draft") -> dict:
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": stammdaten["kunde"]["id"],
        "customer_name": stammdaten["kunde"]["company"],
        "items": [{
            "position_number": 1,
            "article_id": stammdaten["artikel"]["id"],
            "article_name": stammdaten["artikel"]["name"],
            "quantity": 1000,
            "price_per_1000": 100.0,
            "purchase_price_per_1000": 60.0,
            "width": 100, "length": 200,
            "staffed_prices": [{"quantity": 1000}],
            "supplier_id": stammdaten["lieferant"]["id"],
            "supplier_name": stammdaten["lieferant"]["name"],
        }],
    })
    assert r.status_code in (200, 201), r.text
    quote = r.json()
    quote["id"] = quote.get("id") or quote["quote_id"]
    aufraeumen["sales-quotes"].append(quote["id"])

    if status != "draft":
        u = session.put(f"{BASE_URL}/api/sales-quotes/{quote['id']}",
                        json={"status": status}, timeout=TIMEOUT)
        assert u.status_code == 200, u.text
    return quote


def _lade_angebot(session, quote_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _kombiniere_angebote(sess, ids):
    return sess.post(f"{BASE_URL}/api/sales-quotes/combine",
                     json={"quote_ids": ids}, timeout=TIMEOUT)


def test_kombinieren_funktioniert_weiter(session, stammdaten, aufraeumen):
    """Bestandsverhalten - der Umbau darf den Normalfall nicht treffen."""
    a = _angebot(session, stammdaten, aufraeumen)
    b = _angebot(session, stammdaten, aufraeumen, status="sent")

    r = _kombiniere_angebote(session, [a["id"], b["id"]])
    assert r.status_code == 200, r.text
    sammel = r.json()
    aufraeumen["sales-quotes"].append(sammel["id"])
    assert len(sammel["items"]) == 2

    for quelle in (a, b):
        aktuell = _lade_angebot(session, quelle["id"])
        assert aktuell["status"] == "merged"
        assert aktuell["merged_into"] == sammel["quote_number"]


def test_zweiter_versuch_ueber_dieselbe_quelle_wird_abgelehnt(session, stammdaten, aufraeumen):
    """Nacheinander greift schon die Vorpruefung - hier nur abgesichert, dass
    sie weiter greift und keine zweite Nummer verbraucht wird."""
    a = _angebot(session, stammdaten, aufraeumen)
    b = _angebot(session, stammdaten, aufraeumen)
    c = _angebot(session, stammdaten, aufraeumen)

    erste = _kombiniere_angebote(session, [a["id"], b["id"]])
    assert erste.status_code == 200, erste.text
    aufraeumen["sales-quotes"].append(erste.json()["id"])

    zweite = _kombiniere_angebote(session, [b["id"], c["id"]])
    assert zweite.status_code in (400, 409), zweite.text
    assert _lade_angebot(session, c["id"])["status"] == "draft"


def test_gleichzeitiges_kombinieren_ueber_dieselbe_quelle(session, stammdaten, aufraeumen):
    """Der Kern des Befunds.

    Zwei Aufrufe teilen sich das Angebot B. Genau einer darf durchkommen; das
    Angebot der Verlierer-Seite muss **seinen urspruenglichen Status behalten**
    und darf nicht als `merged` auf einen Sammelbeleg zeigen, den es nicht gibt.
    """
    a = _angebot(session, stammdaten, aufraeumen, status="sent")
    b = _angebot(session, stammdaten, aufraeumen)
    c = _angebot(session, stammdaten, aufraeumen, status="sent")

    def kombiniere(ids):
        s = requests.Session()
        s.headers.update(session.headers)
        r = _kombiniere_angebote(s, ids)
        return r.status_code, (r.json() if r.status_code == 200 else r.text)

    with ThreadPoolExecutor(max_workers=2) as pool:
        ergebnisse = list(pool.map(kombiniere, [[a["id"], b["id"]], [b["id"], c["id"]]]))

    codes = [c_ for c_, _ in ergebnisse]
    erfolgreich = [d for c_, d in ergebnisse if c_ == 200]
    for daten in erfolgreich:
        aufraeumen["sales-quotes"].append(daten["id"])

    assert len(erfolgreich) == 1, f"genau ein Sammelangebot erwartet, Codes: {codes}"
    assert set(codes) - {200} <= {400, 409}, codes

    sammel_nummer = erfolgreich[0]["quote_number"]
    verloren = c if a["id"] in [i["source_quote_id"] for i in erfolgreich[0]["items"]] else a

    # Kein Angebot darf `merged` sein und dabei auf etwas zeigen, das es nicht gibt.
    aktuell = _lade_angebot(session, verloren["id"])
    assert aktuell["status"] == "sent", (
        f"Status der Verlierer-Seite ist {aktuell['status']} statt 'sent' - "
        f"Reservierung nicht zurueckgenommen oder auf 'draft' gesetzt")
    assert not aktuell.get("merged_into")

    assert _lade_angebot(session, b["id"])["merged_into"] == sammel_nummer


def test_freigegebenes_angebot_bleibt_aussen_vor(session, stammdaten, aufraeumen):
    """Bestandsverhalten: die Freigabe haelt die gewaehlte Staffelmenge fest."""
    a = _angebot(session, stammdaten, aufraeumen)
    b = _angebot(session, stammdaten, aufraeumen)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{b['id']}/approve",
                        timeout=TIMEOUT).status_code == 200

    r = _kombiniere_angebote(session, [a["id"], b["id"]])
    assert r.status_code == 400, r.text
    assert _lade_angebot(session, a["id"])["status"] == "draft"


# ---------------------------------------------------------------------------
# Bestellungen
# ---------------------------------------------------------------------------

def _bestellung(session, stammdaten, aufraeumen) -> dict:
    r = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": stammdaten["kunde"]["id"],
        "supplier_id": stammdaten["lieferant"]["id"],
        "status_target": "draft",
        "items": [{
            "article_id": stammdaten["artikel"]["id"],
            "article_name": stammdaten["artikel"]["name"],
            "quantity": 5000,
            "purchase_price_per_1000": 80,
            "width": 150, "length": 250,
        }],
    })
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    aufraeumen["purchase-orders"].append(order_id)
    return session.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT).json()


def _lade_bestellung(session, order_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _kombiniere_bestellungen(sess, ids):
    return sess.post(f"{BASE_URL}/api/purchase-orders/combine",
                     json={"order_ids": ids}, timeout=TIMEOUT)


def test_sammelbestellung_funktioniert_weiter(session, stammdaten, aufraeumen):
    a = _bestellung(session, stammdaten, aufraeumen)
    b = _bestellung(session, stammdaten, aufraeumen)

    r = _kombiniere_bestellungen(session, [a["id"], b["id"]])
    assert r.status_code == 200, r.text
    sammel = r.json()
    aufraeumen["purchase-orders"].append(sammel["id"])

    for quelle in (a, b):
        aktuell = _lade_bestellung(session, quelle["id"])
        assert aktuell["status"] == "merged"
        assert aktuell["merged_into"] == sammel["order_number"]


def test_gleichzeitige_sammelbestellung_ueber_dieselbe_quelle(session, stammdaten, aufraeumen):
    """Dasselbe im Einkauf - dort ist der gemeinsame Nenner der Lieferant."""
    a = _bestellung(session, stammdaten, aufraeumen)
    b = _bestellung(session, stammdaten, aufraeumen)
    c = _bestellung(session, stammdaten, aufraeumen)

    def kombiniere(ids):
        s = requests.Session()
        s.headers.update(session.headers)
        r = _kombiniere_bestellungen(s, ids)
        return r.status_code, (r.json() if r.status_code == 200 else r.text)

    with ThreadPoolExecutor(max_workers=2) as pool:
        ergebnisse = list(pool.map(kombiniere, [[a["id"], b["id"]], [b["id"], c["id"]]]))

    codes = [code for code, _ in ergebnisse]
    erfolgreich = [d for code, d in ergebnisse if code == 200]
    for daten in erfolgreich:
        aufraeumen["purchase-orders"].append(daten["id"])

    assert len(erfolgreich) == 1, f"genau eine Sammelbestellung erwartet, Codes: {codes}"

    quellen_der_gewinnerin = set(erfolgreich[0]["merged_from"])
    verloren = c if a["order_number"] in quellen_der_gewinnerin else a
    aktuell = _lade_bestellung(session, verloren["id"])
    assert aktuell["status"] != "merged", "Reservierung nicht zurueckgenommen"
    assert not aktuell.get("merged_into")


def test_bestellte_bestellung_bleibt_aussen_vor(session, stammdaten, aufraeumen):
    """Bestandsverhalten: `ordered` ist beim Lieferanten."""
    a = _bestellung(session, stammdaten, aufraeumen)
    b = _bestellung(session, stammdaten, aufraeumen)
    session.put(f"{BASE_URL}/api/purchase-orders/{b['id']}",
                json={"status": "ordered"}, timeout=TIMEOUT)

    r = _kombiniere_bestellungen(session, [a["id"], b["id"]])
    assert r.status_code == 400, r.text
    assert _lade_bestellung(session, a["id"])["status"] != "merged"
