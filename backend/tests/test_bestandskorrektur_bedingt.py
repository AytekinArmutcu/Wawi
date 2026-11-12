"""
Die Bestandskorrektur schreibt nur auf den Stand, den sie gesehen hat (AUDIT.md #69).

`POST /packing-items/lager-correct` nimmt eine **absolute** Menge - bei einer
Inventur zaehlt man den Ist-Bestand. Geschrieben wurde sie ohne jede Bedingung:
10.000 im Dialog, 9.500 eingegeben, dazwischen 8.000 ausgelagert - danach
behauptete der Bestand 9.500, im Regal lagen 1.500. Ausserdem liess sich eine
fuer eine geplante Auslagerung reservierte Position "korrigieren".

Integrationstest gegen die laufende API, mit echtem Lagerbestand.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
import requests

from _testdaten import artikelnummer, nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
BESTAND = 10000


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def lager(session, request):
    """Lagerware mit einem Los ueber 10.000 Stk. und ein Zielkunde."""
    tag = uuid.uuid4().hex[:8]
    bag = {"articles": [], "stock_articles": [], "customers": []}

    def aufraeumen():
        alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                           timeout=TIMEOUT).json()
        for p in alle:
            if p.get("article_id") in bag["articles"]:
                session.delete(f"{BASE_URL}/api/packing-items/{p['id']}", timeout=TIMEOUT)
        for art, pfad in (("stock_articles", "stock-articles"), ("customers", "customers"),
                          ("articles", "articles")):
            for x in bag[art]:
                nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{x}", timeout=TIMEOUT), f"/api/{pfad}/{x}")

    request.addfinalizer(aufraeumen)

    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"ZZ-Test Korrektur {tag}", "article_type": "stock_item",
        "variants": [{"id": str(uuid.uuid4()), "article_number_7": artikelnummer("7"),
                      "material": "PE", "material_thickness": 60.0,
                      "width": 120.0, "length": 240.0}]})
    assert artikel.status_code == 200, artikel.text
    artikel = artikel.json()["article"]
    bag["articles"].append(artikel["id"])
    variante = artikel["variants"][0]

    stamm = session.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": artikel["id"], "variant_id": variante["id"],
        "price_per_1000": 88.0, "min_stock": 0, "initial_quantity": BESTAND})
    assert stamm.status_code == 200, stamm.text
    bag["stock_articles"].append(stamm.json()["id"])

    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"ZZ-Test Korrektur-Kunde {tag}", "customer_number": f"TMP-KB-{tag}",
        "customer_type": "kunde", "first_name": "Korrektur", "last_name": f"Kunde {tag}"})
    assert kunde.status_code == 200, kunde.text
    bag["customers"].append(kunde.json()["id"])

    return {"article_id": artikel["id"], "variant_id": variante["id"],
            "customer_id": kunde.json()["id"]}


def _lagerpositionen(session, lager) -> list:
    """Die eingelagerten Lose dieser Lagerware, ohne Reservierungen."""
    alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                       timeout=TIMEOUT).json()
    return [p for p in alle if p.get("article_id") == lager["article_id"]
            and p.get("status") == "offen" and not p.get("planned_customer_id")
            and p.get("customer_id") != lager["customer_id"]]


def _los(session, lager) -> dict:
    lose = _lagerpositionen(session, lager)
    assert len(lose) == 1, lose
    return lose[0]


def _menge(session, pid) -> int:
    alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                       timeout=TIMEOUT).json()
    return int(next(p for p in alle if p["id"] == pid)["quantity_production"])


def _korrigieren(s, pid, menge, vorher=None):
    rumpf = {"packing_item_id": pid, "quantity": menge, "note": "ZZ-Test"}
    if vorher is not None:
        rumpf["quantity_before"] = vorher
    return s.post(f"{BASE_URL}/api/packing-items/lager-correct", json=rumpf, timeout=TIMEOUT)


def _auslagern(session, lager, menge, **extra):
    r = session.post(f"{BASE_URL}/api/packing-items/lager-pick", timeout=TIMEOUT, json={
        "article_id": lager["article_id"], "variant_id": lager["variant_id"],
        "quantity": menge, "customer_id": lager["customer_id"], **extra})
    assert r.status_code == 200, r.text
    return r


def test_korrektur_auf_ueberholten_stand_wird_abgelehnt(session, lager):
    """Der Kern des Befunds: Dialog mit 10.000 offen, dazwischen 8.000 raus."""
    los = _los(session, lager)
    assert los["quantity_production"] == BESTAND

    _auslagern(session, lager, 8000)
    assert _menge(session, los["id"]) == 2000

    r = _korrigieren(session, los["id"], 9500, vorher=BESTAND)
    assert r.status_code == 409, r.text
    assert "2.000 Stk." in r.json()["detail"]
    assert _menge(session, los["id"]) == 2000


def test_korrektur_auf_den_gesehenen_stand_geht_durch(session, lager):
    """Bestandsverhalten - die Inventur selbst muss weiter funktionieren."""
    los = _los(session, lager)
    r = _korrigieren(session, los["id"], 9500, vorher=BESTAND)
    assert r.status_code == 200, r.text
    assert _menge(session, los["id"]) == 9500


def test_ohne_vorher_menge_bleibt_es_beim_alten_vertrag(session, lager):
    """Aeltere Aufrufer schicken `quantity_before` nicht - fuer sie aendert
    sich nur die Luecke innerhalb eines einzelnen Aufrufs."""
    los = _los(session, lager)
    assert _korrigieren(session, los["id"], 9000).status_code == 200
    assert _menge(session, los["id"]) == 9000


def test_gleichzeitige_korrekturen_schreiben_nur_eine(session, lager):
    """Vier Dialoge mit demselben Stand, vier verschiedene Zahlen. Vorher
    gewann die letzte, und die Bewegungsliste zeigte vier Korrekturen auf
    denselben Ausgangswert."""
    los = _los(session, lager)

    def klick(i):
        s = requests.Session()
        s.headers.update(session.headers)
        return _korrigieren(s, los["id"], 9001 + i, vorher=BESTAND)

    with ThreadPoolExecutor(max_workers=4) as pool:
        antworten = list(pool.map(klick, range(4)))

    codes = sorted(a.status_code for a in antworten)
    assert codes == [200, 409, 409, 409], [a.text for a in antworten]
    gewonnen = next(a for a in antworten if a.status_code == 200).json()["quantity"]
    assert _menge(session, los["id"]) == gewonnen


def test_reservierte_position_ist_nicht_korrigierbar(session, lager):
    """Eine geplante Auslagerung ist zugesagte Ware (CLAUDE.md 5.5a)."""
    termin = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    _auslagern(session, lager, 3000, scheduled_at=termin)
    alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                       timeout=TIMEOUT).json()
    reserviert = [p for p in alle if p.get("article_id") == lager["article_id"]
                  and p.get("planned_customer_id")]
    assert len(reserviert) == 1, reserviert

    r = _korrigieren(session, reserviert[0]["id"], 5000, vorher=3000)
    assert r.status_code == 400, r.text
    assert "Planung aufheben" in r.json()["detail"]
    assert _menge(session, reserviert[0]["id"]) == 3000
