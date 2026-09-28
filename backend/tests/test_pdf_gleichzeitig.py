"""
Gleichzeitige Abrufe desselben Beleg-PDFs (AUDIT.md #103).

Das PDF lag unter `/tmp/quotes/quote_<nummer>.pdf`. Zwei Abrufe desselben
Angebots schrieben dieselbe Datei; der erste Leser bekam Bruchstuecke, und das
Aufraeumen des einen loeschte dem anderen die Datei weg. Integrationstest gegen
die laufende API - braucht ein funktionierendes WeasyPrint im Server.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 60
MARKE = f"TEST103_{uuid.uuid4().hex[:8]}"

pytestmark = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield s
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        kunden = [k["id"] for k in db.customers.find({"company": {"$regex": MARKE}}, {"id": 1})]
        db.sales_quotes.delete_many({"customer_id": {"$in": kunden}})
        db.customers.delete_many({"id": {"$in": kunden}})
        client.close()
    except Exception:  # pragma: no cover
        pass


def test_acht_gleichzeitige_abrufe_liefern_je_ein_ganzes_pdf(session):
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} GmbH", "first_name": "T", "last_name": "103"}).json()
    # Gross genug, dass die Antwort in mehreren Bloecken gestreamt wird - erst
    # dann ueberlappen Lesen des einen und Schreiben des naechsten Abrufs.
    # Die Notiz bleibt unter der Rumpfgrenze von 20.000 Zeichen (AUDIT.md #92).
    quote = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "notes": "Langtext " * 2000, "items": [{
            "position_number": i, "article_id": f"art-{MARKE}",
            "article_name": f"Beutel {i} " + "x" * 200,
            "quantity": 1000 + i, "price_per_1000": 50, "staffed_prices": [{"quantity": 1000 + i}]}
            for i in range(1, 121)]})
    assert quote.status_code in (200, 201), quote.text
    url = f"{BASE_URL}/api/sales-quotes/{quote.json()['id']}/pdf"

    # Einmal vorab: laeuft WeasyPrint hier ueberhaupt?
    probe = session.get(url, timeout=TIMEOUT)
    if probe.status_code == 500:
        pytest.skip("PDF-Erzeugung im Server nicht lauffaehig (Pango)")

    def abruf(_):
        try:
            r = session.get(url, timeout=TIMEOUT)
            return r.status_code, r.content
        except requests.RequestException as exc:
            return type(exc).__name__, b""

    with ThreadPoolExecutor(max_workers=12) as pool:
        ergebnisse = list(pool.map(abruf, range(12)))

    kaputt = [(status, len(inhalt)) for status, inhalt in ergebnisse
              if status != 200 or not inhalt.startswith(b"%PDF") or b"%%EOF" not in inhalt[-1024:]]
    assert not kaputt, f"{len(kaputt)} von 12 Abrufen ohne ganzes PDF: {kaputt}"
