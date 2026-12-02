"""
Die fuenf Ordnerverwaltungen laufen ueber eine Stelle (Backlog, CLAUDE.md 10).

Bis 2026-09-25 standen Anlegen, Auflisten, Aendern und Loeschen fuenfmal fast
wortgleich in `sales.py` und `purchase.py` - 20 Endpunkte, die bei jeder
Aenderung einzeln nachzuziehen waren (so kam der Admin-Fall aus #30 an fuenf
Stellen hinein). Jetzt haengt `helpers.folders.ordner_routen` sie je Ordnerart
an den Fachrouter, die Modelle erben von `OrdnerBasis`/`OrdnerAnlegen`/
`OrdnerAendern`.

Dieser Test haelt das **Verhalten** fest, fuer alle fuenf Arten gleich:
Rechte (Ersteller, Admin, Kollege), Sichtbarkeit, Teilaenderung, Loeschen mit
Aufraeumen der Belege, 404 - und die zwei Eigenheiten, die es vorher schon gab
(Bestellordner neueste zuerst, Angebote ohne `folder_name`). Dazu ein Sucher,
dass keine Ordnerroute mehr von Hand geschrieben wird.
"""
import os
import re
import sys
import uuid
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
MARKE = f"TESTORD{uuid.uuid4().hex[:8].upper()}"

#: (Pfad, Ordner-Sammlung, Beleg-Sammlung, Beleg traegt folder_name)
ARTEN = [
    ("sales-folders", "sales_folders", "sales_inquiries", True),
    ("quote-folders", "quote_folders", "sales_quotes", False),
    ("confirmation-folders", "confirmation_folders", "order_confirmations", True),
    ("purchase-folders", "purchase_folders", "purchase_inquiries", True),
    ("order-folders", "order_folders", "purchase_orders", True),
]


# ---------------------------------------------------------------------------
# Sucher
# ---------------------------------------------------------------------------

def test_keine_ordnerroute_mehr_von_hand():
    von_hand = []
    for datei in (BACKEND / "routes").glob("*.py"):
        for zeile in datei.read_text(encoding="utf-8").splitlines():
            if re.search(r"@router\.\w+\(\s*[\"']/[a-z-]*-folders", zeile):
                von_hand.append(f"{datei.name}: {zeile.strip()}")
    assert not von_hand, von_hand


def test_jede_art_kommt_aus_der_fabrik():
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8") + \
        (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    for pfad, sammlung, belege, _ in ARTEN:
        assert re.search(rf'ordner_routen\(router, Ordnerart\(\s*pfad="{pfad}"', quelle), pfad
        assert f'sammlung="{sammlung}"' in quelle and f'belege="{belege}"' in quelle, pfad


def test_die_ordnerrouten_haengen_am_richtigen_waechter():
    """Je Art fuenf: anlegen, auflisten, aendern, loeschen und seit 2026-12-02
    die Sammelzuordnung `PUT /<pfad>/zuordnung`."""
    from server import app
    from _routen import abhaengigkeiten, api_routen

    gefunden = {}
    for route in api_routen(app):
        if route.path.endswith("-folders") or "-folders/" in route.path:
            for methode in route.methods:
                gefunden[(methode, route.path)] = abhaengigkeiten(route)
    assert len(gefunden) == 25, sorted(gefunden)
    assert all("_dep" in namen for namen in gefunden.values()), "Ordnerroute ohne Modul-Waechter"


# ---------------------------------------------------------------------------
# Verhalten gegen die laufende API
# ---------------------------------------------------------------------------

braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


def _anmelden(email, passwort):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


@pytest.fixture(scope="module")
def admin():
    return _anmelden(ADMIN["email"], ADMIN["password"])


@pytest.fixture(scope="module")
def kollege(admin):
    """Ein Mitarbeiter mit allen Rechten in Verkauf und Einkauf - ein 403 kommt
    dann aus der Ordnerregel, nicht vom Modul-Waechter."""
    email = f"ordner-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "Ordner-Kollege-" + uuid.uuid4().hex[:8]
    rechte = {f"can_{h}_{m}": True for h in ("view", "create", "edit", "delete")
              for m in ("sales", "purchase")}
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "first_name": "Ordner", "last_name": MARKE,
        "role": "employee", "permissions": rechte})
    assert r.status_code in (200, 201), r.text
    return _anmelden(email, passwort)


@pytest.fixture(scope="module")
def db():
    from pymongo import MongoClient
    client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)
    datenbank = client[os.environ.get("DB_NAME", "business_central")]
    yield datenbank
    for _pfad, sammlung, belege, _ in ARTEN:
        datenbank[sammlung].delete_many({"name": {"$regex": f"^{MARKE}"}})
        datenbank[belege].delete_many({"id": {"$regex": f"^{MARKE}"}})
    client.close()


def _anlegen(session, pfad, **mehr):
    r = session.post(f"{BASE_URL}/api/{pfad}", timeout=TIMEOUT,
                     json={"name": f"{MARKE} {uuid.uuid4().hex[:6]}", "color": "#123456", **mehr})
    assert r.status_code == 200, r.text
    return r.json()


def _ids(session, pfad):
    r = session.get(f"{BASE_URL}/api/{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [o["id"] for o in r.json()]


@braucht_api
@pytest.mark.parametrize("pfad,sammlung,belege,name_am_beleg", ARTEN)
def test_anlegen_und_teilaenderung(admin, db, pfad, sammlung, belege, name_am_beleg):
    ordner = _anlegen(admin, pfad, is_public=False)
    assert ordner["created_by"] and ordner["is_public"] is False
    r = admin.put(f"{BASE_URL}/api/{pfad}/{ordner['id']}", json={"name": f"{MARKE} neu"},
                  timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == f"{MARKE} neu"
    assert r.json()["color"] == "#123456", "eine Teilaenderung hat andere Felder geleert"
    assert r.json()["created_by"] == ordner["created_by"]


@braucht_api
@pytest.mark.parametrize("pfad,sammlung,belege,name_am_beleg", ARTEN)
def test_sichtbarkeit_und_rechte(admin, kollege, db, pfad, sammlung, belege, name_am_beleg):
    privat = _anlegen(admin, pfad, is_public=False)
    oeffentlich = _anlegen(admin, pfad, is_public=True)
    sieht = _ids(kollege, pfad)
    assert privat["id"] not in sieht and oeffentlich["id"] in sieht

    for methode in ("put", "delete"):
        r = getattr(kollege, methode)(f"{BASE_URL}/api/{pfad}/{oeffentlich['id']}",
                                      json={"name": "fremd"} if methode == "put" else None,
                                      timeout=TIMEOUT)
        assert r.status_code == 403 and "Ersteller oder ein Admin" in r.text, (methode, r.text)

    # Der Admin verwaltet auch fremde Ordner (AUDIT.md #30).
    fremd = _anlegen(kollege, pfad, is_public=False)
    assert fremd["id"] not in _ids(admin, pfad), "fremde Privatordner stehen nicht in der Liste"
    r = admin.put(f"{BASE_URL}/api/{pfad}/{fremd['id']}", json={"name": f"{MARKE} admin"},
                  timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert admin.delete(f"{BASE_URL}/api/{pfad}/{fremd['id']}", timeout=TIMEOUT).status_code == 200


@braucht_api
@pytest.mark.parametrize("pfad,sammlung,belege,name_am_beleg", ARTEN)
def test_loeschen_nimmt_die_belege_aus_dem_ordner(admin, db, pfad, sammlung, belege, name_am_beleg):
    ordner = _anlegen(admin, pfad)
    beleg_id, fremder_id = f"{MARKE}-{uuid.uuid4().hex[:6]}", f"{MARKE}-{uuid.uuid4().hex[:6]}"
    db[belege].insert_many([
        {"id": beleg_id, "folder_id": ordner["id"], "folder_name": ordner["name"]},
        {"id": fremder_id, "folder_id": "anderer-ordner", "folder_name": "Anderer"},
    ])
    r = admin.delete(f"{BASE_URL}/api/{pfad}/{ordner['id']}", timeout=TIMEOUT)
    assert r.status_code == 200 and r.json() == {"message": "Folder deleted successfully"}
    assert db[sammlung].count_documents({"id": ordner["id"]}) == 0

    beleg = db[belege].find_one({"id": beleg_id})
    assert beleg["folder_id"] is None
    if name_am_beleg:
        assert beleg["folder_name"] is None
    else:
        assert beleg["folder_name"] == ordner["name"], "Angebote fuehren folder_name nicht - wie vorher"
    assert db[belege].find_one({"id": fremder_id})["folder_id"] == "anderer-ordner"


@braucht_api
@pytest.mark.parametrize("pfad,sammlung,belege,name_am_beleg", ARTEN)
def test_unbekannter_ordner_ist_404(admin, pfad, sammlung, belege, name_am_beleg):
    for methode in ("put", "delete"):
        r = getattr(admin, methode)(f"{BASE_URL}/api/{pfad}/gibt-es-nicht",
                                    json={"name": "x"} if methode == "put" else None,
                                    timeout=TIMEOUT)
        assert r.status_code == 404 and "Folder not found" in r.text, (methode, r.text)


@braucht_api
def test_bestellordner_neueste_zuerst(admin, db):
    erster = _anlegen(admin, "order-folders")
    zweiter = _anlegen(admin, "order-folders")
    ids = _ids(admin, "order-folders")
    assert ids.index(zweiter["id"]) < ids.index(erster["id"])
