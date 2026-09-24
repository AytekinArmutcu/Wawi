"""
Ein abgelehnter Versuch verbraucht keine Belegnummer (AUDIT.md #122).

`convert-to-purchase-order` zog die BEST-Nummer ganz oben, **vor** Freigabe-
und Doppelbestellungspruefung. Jeder abgelehnte Klick hinterliess eine Luecke
im Nummernkreis - und die liess sich, anders als nach einer Loeschung, nicht
erklaeren (CLAUDE.md 5.3). Dasselbe Muster stand in `convert-to-order` der
Einkaufsanfrage (Position ohne Menge) und im Sammelangebot.

Sucher ueber alle Routen und ein Integrationstest mit dem Zaehlerstand.
"""
import ast
import os
import uuid
from pathlib import Path

import pytest
import requests

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30
MARKE = f"TEST122_{uuid.uuid4().hex[:8]}"

#: Pruef-Absagen. 409 bleibt erlaubt: das sind verlorene Wettlaeufe (Storno,
#: Schlussrechnung), die die Nummer bewusst erst im Moment der Anlage sichern.
PRUEFSTATUS = {400, 404, 422}


def _nummer_vor_absage(quelle: str) -> list:
    funde = []
    for funktion in ast.walk(ast.parse(quelle)):
        if not isinstance(funktion, ast.AsyncFunctionDef):
            continue
        zeilen = [k.lineno for k in ast.walk(funktion)
                  if isinstance(k, ast.Call) and isinstance(k.func, ast.Name)
                  and k.func.id.startswith("generate_") and k.func.id.endswith("_number")]
        if not zeilen:
            continue
        erste = min(zeilen)
        for k in ast.walk(funktion):
            if not (isinstance(k, ast.Raise) and k.lineno > erste and isinstance(k.exc, ast.Call)):
                continue
            status = next((kw.value.value for kw in k.exc.keywords
                           if kw.arg == "status_code" and isinstance(kw.value, ast.Constant)), None)
            if status in PRUEFSTATUS:
                funde.append(f"{funktion.name}: Nummer Zeile {erste}, Absage {status} Zeile {k.lineno}")
    return funde


def test_keine_route_zieht_die_nummer_vor_einer_absage():
    funde = []
    for datei in sorted((BACKEND / "routes").glob("*.py")):
        funde += [f"{datei.name} {f}" for f in _nummer_vor_absage(datei.read_text(encoding="utf-8"))]
    assert not funde, "\n".join(funde)


def test_der_sucher_sieht_das_muster():
    quelle = (
        "async def f():\n"
        "    n = await generate_order_number()\n"
        "    if x:\n"
        "        raise HTTPException(status_code=400, detail='nein')\n"
        "async def g():\n"
        "    n = await generate_order_number()\n"
        "    raise HTTPException(status_code=409, detail='Wettlauf')\n")
    assert [f.split(":")[0] for f in _nummer_vor_absage(quelle)] == ["f"]


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def umgebung():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from pymongo import MongoClient
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    yield s, db
    kunden = [k["id"] for k in db.customers.find({"company": {"$regex": MARKE}}, {"id": 1})]
    db.sales_quotes.delete_many({"customer_id": {"$in": kunden}})
    db.customers.delete_many({"id": {"$in": kunden}})
    client.close()


def _zaehler(db, art: str) -> int:
    return sum(int(d.get("counter") or 0)
               for d in db.number_counters.find({"key": {"$regex": f"^{art}"}}))


def test_nicht_freigegebenes_angebot_verbraucht_keine_bestellnummer(umgebung):
    s, db = umgebung
    kunde = s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} GmbH", "first_name": "T", "last_name": "122"}).json()
    q = s.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [{
            "position_number": 1, "article_id": f"art-{MARKE}", "article_name": "Beutel",
            "quantity": 1000, "price_per_1000": 50, "staffed_prices": [{"quantity": 1000}]}]})
    assert q.status_code in (200, 201), q.text
    # Einmal ziehen lassen, damit der Zaehler sicher existiert (Erstbefuellung).
    s.post(f"{BASE_URL}/api/sales-quotes/{q.json()['id']}/convert-to-purchase-order", timeout=TIMEOUT)
    vorher = _zaehler(db, "purchase_order")
    for _ in range(3):
        r = s.post(f"{BASE_URL}/api/sales-quotes/{q.json()['id']}/convert-to-purchase-order",
                   timeout=TIMEOUT)
        assert r.status_code == 400, r.text
    assert _zaehler(db, "purchase_order") == vorher, "abgelehnte Versuche haben Nummern verbraucht"


def test_leeres_sammelangebot_verbraucht_keine_angebotsnummer(umgebung):
    s, db = umgebung
    kunde = s.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} Zwei GmbH", "first_name": "T", "last_name": "122"}).json()
    ids = []
    for _ in range(2):
        q = s.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
            "customer_id": kunde["id"], "items": [{
                "position_number": 1, "article_id": f"art-{MARKE}", "article_name": "Beutel",
                "quantity": 1000, "price_per_1000": 50, "staffed_prices": [{"quantity": 1000}]}]})
        ids.append(q.json()["id"])
    # Positionen direkt entfernen: ueber die API laesst sich ein Angebot nicht leeren.
    db.sales_quotes.update_many({"id": {"$in": ids}}, {"$set": {"items": []}})
    vorher = _zaehler(db, "sales_quote")
    r = s.post(f"{BASE_URL}/api/sales-quotes/combine", timeout=TIMEOUT, json={"quote_ids": ids})
    assert r.status_code == 400, r.text
    assert _zaehler(db, "sales_quote") == vorher
