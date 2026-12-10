"""
Der Produktionsplan hat seine Routen nur noch im Einkauf.

Bis 2026-09-25 standen sechs Routen unter `/production-plan` zusaetzlich in
`routes/settings.py`, fuenf davon auf der Altsammlung `production_plan`:

* `GET /production-plan`, `PUT /production-plan/{id}` und
  `GET /production-plan/{id}/order-items` gab es auch in `purchase.py`. Der
  Einkaufs-Router ist zuerst eingebunden, die Kopien in `settings.py` waren
  also nie erreichbar - toter Code, der beim Lesen in die Irre fuehrte.
* `GET` und `DELETE /production-plan/{id}` rief niemand auf.
* **`GET /production-plan/search` gab es nur dort** - und damit hing die Suche
  im Produktionsplan am Waechter `settings`. Ein Einkaeufer ohne Leserecht auf
  die Einstellungen sah den Plan, bekam in der Suche aber 403.

Jetzt liegt die Suche beim Rest des Plans, der Rest ist weg. Dazu ein Sucher
ueber die **ganze** App: keine zwei Routen mit derselben Methode und demselben
Muster (Platzhalternamen zaehlen nicht - `{po_id}` und `{entry_id}` sind
dasselbe).

Seit 2026-12-10 stehen alle Routen des Plans in `routes/production_plan.py`
statt in `purchase.py`, am selben Waechter `purchase`.
"""
import os
import re
import sys
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTPP{uuid.uuid4().hex[:8].upper()}"


def _muster(pfad: str) -> str:
    return re.sub(r"\{[^}]+\}", "{}", pfad)


def test_keine_route_ist_doppelt_oder_verdeckt():
    from server import app
    from _routen import api_routen

    gesehen = defaultdict(list)
    for route in api_routen(app):
        for methode in route.methods:
            gesehen[(methode, _muster(route.path))].append(
                f"{route.endpoint.__module__}.{route.endpoint.__name__}")
    doppelt = {k: v for k, v in gesehen.items() if len(v) > 1}
    assert not doppelt, doppelt


def test_der_sucher_haette_es_gesehen():
    """Selbsttest: die alten Paare waeren aufgefallen."""
    assert _muster("/api/production-plan/{po_id}/order-items") == \
        _muster("/api/production-plan/{entry_id}/order-items")


def test_die_einstellungen_haben_keinen_produktionsplan_mehr():
    quelle = (BACKEND / "routes" / "settings.py").read_text(encoding="utf-8")
    assert "/production-plan" not in quelle


def test_die_suche_haengt_am_einkauf():
    from server import app
    from _routen import api_routen
    from test_permissions import _waechter_modul

    suche = [r for r in api_routen(app) if r.path == "/api/production-plan/search"]
    assert len(suche) == 1
    assert suche[0].endpoint.__module__ == "routes.production_plan"
    assert _waechter_modul(suche[0]) == "purchase"


def test_der_plan_steht_nur_in_seinem_router():
    """Jede Route unter `/production-plan` kommt aus `routes.production_plan`,
    und dort steht keine andere."""
    from server import app
    from _routen import api_routen

    for route in api_routen(app):
        im_plan = route.path == "/api/production-plan" or route.path.startswith("/api/production-plan/")
        aus_dem_router = route.endpoint.__module__ == "routes.production_plan"
        assert im_plan == aus_dem_router, (route.path, route.endpoint.__module__)
    quelle = (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    assert "/production-plan" not in quelle


# ---------------------------------------------------------------------------
# Gegen die laufende API: ein Einkaeufer ohne Einstellungsrechte
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_ein_einkaeufer_kann_im_plan_suchen():
    from pymongo import MongoClient

    admin = requests.Session()
    r = admin.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    admin.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    email = f"einkauf-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "Einkauf-" + uuid.uuid4().hex[:12]
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "first_name": "Ein", "last_name": MARKE,
        "role": "employee", "permissions": {"can_view_purchase": True}})
    assert r.status_code in (200, 201), r.text
    einkauf = requests.Session()
    r = einkauf.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
                     timeout=TIMEOUT)
    einkauf.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    db = MongoClient(MONGO_URL)[os.environ.get("DB_NAME", "business_central")]
    bestellung = {"id": f"{MARKE}-po", "order_number": f"{MARKE}-BEST", "status": "ordered",
                  "customer_name": "Probe", "items": [{"quantity": 1000, "width": 100, "length": 200}],
                  "created_at": datetime.now(timezone.utc)}
    db.purchase_orders.insert_one(dict(bestellung))
    try:
        assert einkauf.get(f"{BASE_URL}/api/production-plan", timeout=TIMEOUT).status_code == 200
        r = einkauf.get(f"{BASE_URL}/api/production-plan/search", params={"q": MARKE},
                        timeout=TIMEOUT)
        assert r.status_code == 200, f"Suche fuer den Einkauf gesperrt: {r.status_code} {r.text}"
        assert [e["order_number"] for e in r.json()] == [f"{MARKE}-BEST"]
        assert r.json()[0]["quantity"] == 1000 and r.json()[0]["format"] == "100 x 200 mm"
    finally:
        db.purchase_orders.delete_one({"id": bestellung["id"]})
