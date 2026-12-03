"""
Ordner mit Regel, Ausblenden und Sammelzuordnung (seit 2026-12-02).

Drei Dinge sind an die fuenf Ordnerarten gekommen (`helpers/folders.py`):

* **Regel**: `regel_art` ("status" oder "vorgang") und `regel_werte` sagen,
  welche Belege der Ordner von selbst zeigt. Ausgewertet wird im Frontend beim
  Anzeigen; der Server prueft nur die Werte (`regel_normalisieren`) und dass
  Buchhaltungsstufen nur setzt, wer Buchhaltung lesen darf
  (`assert_regel_erlaubt`) - aber nur fuer Werte, die der Ordner noch nicht hat.
* **Ausblenden**: `ausblenden` nimmt die Belege des Ordners aus der Hauptliste.
* **Sammelzuordnung**: `PUT /<pfad>/zuordnung` legt viele Belege auf einmal in
  einen Ordner oder nimmt sie heraus. Die Route steht vor `PUT /<pfad>/{id}`,
  sonst fiele "zuordnung" dort als Ordner-ID hinein.

Beim Aendern zaehlt fuer die drei neuen Felder "mitgeschickt" statt "nicht
None": nur so laesst sich eine Regel per `null` wieder entfernen.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTREGEL{uuid.uuid4().hex[:8].upper()}"

#: (Pfad, Ordner-Sammlung, Beleg-Sammlung, Beleg traegt folder_name)
ARTEN = [
    ("sales-folders", "sales_folders", "sales_inquiries", True),
    ("quote-folders", "quote_folders", "sales_quotes", False),
    ("confirmation-folders", "confirmation_folders", "order_confirmations", True),
    ("purchase-folders", "purchase_folders", "purchase_inquiries", True),
    ("order-folders", "order_folders", "purchase_orders", True),
]


# ---------------------------------------------------------------------------
# Ohne laufende API: Pruefregeln und Routenreihenfolge
# ---------------------------------------------------------------------------

def _folders():
    from routes.helpers import folders
    return folders


def _nutzer(**rechte):
    from models import User, UserPermissions, UserRole
    return User(id="u1", email="m@example.com", role=UserRole.EMPLOYEE,
                permissions=UserPermissions(**rechte))


def test_normalisieren_entdoppelt_und_behaelt_reihenfolge():
    f = _folders()
    assert f.regel_normalisieren("vorgang", ["geliefert", "angefragt", "geliefert"]) == \
        ("vorgang", ["geliefert", "angefragt"])
    assert f.regel_normalisieren("status", ["sent", "draft", "sent"]) == ("status", ["sent", "draft"])


@pytest.mark.parametrize("art, werte", [(None, ["draft"]), ("status", []), ("vorgang", None),
                                        (None, None)])
def test_ohne_art_oder_werte_keine_regel(art, werte):
    assert _folders().regel_normalisieren(art, werte) == (None, [])


@pytest.mark.parametrize("art, werte", [
    ("vorgang", ["geliefert", "gibts_nicht"]),
    ("vorgang", ["Geliefert"]),
    ("status", ["Draft"]),
    ("status", ["in-verpackung"]),
    ("status", ["a" * 41]),
    ("status", [""]),
    ("status", [f"s_{chr(97 + i % 26)}{'x' * (i // 26)}" for i in range(21)]),
])
def test_ungueltige_werte_sind_422(art, werte):
    with pytest.raises(HTTPException) as fehler:
        _folders().regel_normalisieren(art, werte)
    assert fehler.value.status_code == 422


def test_zwanzig_werte_gehen_noch():
    werte = [f"s_{chr(97 + i)}" for i in range(20)]
    assert _folders().regel_normalisieren("status", werte) == ("status", werte)


def test_buchhaltungsstufen_nur_mit_recht():
    f = _folders()
    ohne = _nutzer(can_view_sales=True)
    mit = _nutzer(can_view_sales=True, can_view_accounting=True)
    with pytest.raises(HTTPException) as fehler:
        f.assert_regel_erlaubt(ohne, "vorgang", ["geliefert", "bezahlt"])
    assert fehler.value.status_code == 403 and "bezahlt" in fehler.value.detail
    f.assert_regel_erlaubt(mit, "vorgang", ["bezahlt", "ueberfaellig", "berechnet"])
    f.assert_regel_erlaubt(ohne, "vorgang", ["geliefert", "in_bestellung"])
    # Ein Status "bezahlt" waere keine Vorgangsstufe - die Sperre gilt nur dort.
    f.assert_regel_erlaubt(ohne, "status", ["paid"])


def test_bestehende_buchhaltungsstufe_darf_mit():
    f = _folders()
    ohne = _nutzer(can_view_sales=True)
    f.assert_regel_erlaubt(ohne, "vorgang", ["bezahlt", "geliefert"],
                           bisher_art="vorgang", bisher_werte=["bezahlt"])
    with pytest.raises(HTTPException):     # eine weitere kommt hinzu
        f.assert_regel_erlaubt(ohne, "vorgang", ["bezahlt", "berechnet"],
                               bisher_art="vorgang", bisher_werte=["bezahlt"])
    with pytest.raises(HTTPException):     # vorher war es ein Status, keine Stufe
        f.assert_regel_erlaubt(ohne, "vorgang", ["bezahlt"],
                               bisher_art="status", bisher_werte=["bezahlt"])


def test_zuordnung_steht_vor_der_ordnerroute():
    from server import app
    from _routen import abhaengigkeiten, api_routen

    routen = [(r.path, m) for r in api_routen(app) for m in sorted(r.methods)]
    for pfad, *_ in ARTEN:
        sammel = routen.index((f"/api/{pfad}/zuordnung", "PUT"))
        einzeln = routen.index((f"/api/{pfad}/{{folder_id}}", "PUT"))
        assert sammel < einzeln, f"{pfad}: PUT /{{folder_id}} faengt /zuordnung ab"
    for route in api_routen(app):
        if route.path.endswith("/zuordnung") and "-folders/" in route.path:
            assert "_dep" in abhaengigkeiten(route), f"{route.path} ohne Modul-Waechter"


def test_zuordnung_ist_bearbeiten():
    from routes.helpers.permissions import action_for
    for pfad, *_ in ARTEN:
        assert action_for("PUT", f"/api/{pfad}/zuordnung") == "edit"


def test_altbestand_ohne_felder_bleibt_lesbar():
    from models.sales import QuoteFolder
    ordner = QuoteFolder(id="x", name="alt", created_by="u1")
    assert ordner.regel_art is None and ordner.regel_werte == [] and ordner.ausblenden is False


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


def _anmelden(email, passwort):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


def _mitarbeiter(admin, rechte):
    email = f"{MARKE.lower()}-{uuid.uuid4().hex[:6]}@example.com"
    passwort = "Regel-Kollege-" + uuid.uuid4().hex[:8]
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "first_name": "Regel", "last_name": MARKE,
        "role": "employee", "permissions": rechte})
    assert r.status_code in (200, 201), r.text
    return _anmelden(email, passwort)


@pytest.fixture(scope="module")
def admin():
    return _anmelden(ADMIN["email"], ADMIN["password"])


@pytest.fixture(scope="module")
def kollege(admin):
    """Alle Rechte in Verkauf und Einkauf, **keine** Buchhaltung."""
    return _mitarbeiter(admin, {f"can_{h}_{m}": True for h in ("view", "create", "edit", "delete")
                                for m in ("sales", "purchase")})


@pytest.fixture(scope="module")
def db():
    from pymongo import MongoClient
    client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)
    datenbank = client[os.environ.get("DB_NAME", "business_central")]
    yield datenbank
    for _pfad, sammlung, belege, _ in ARTEN:
        datenbank[sammlung].delete_many({"name": {"$regex": f"^{MARKE}"}})
        datenbank[belege].delete_many({"id": {"$regex": f"^{MARKE}"}})
    datenbank.users.delete_many({"email": {"$regex": f"^{MARKE.lower()}-"}})
    client.close()


def _anlegen(session, pfad, erwartet=200, **mehr):
    r = session.post(f"{BASE_URL}/api/{pfad}", timeout=TIMEOUT,
                     json={"name": f"{MARKE} {uuid.uuid4().hex[:6]}", **mehr})
    assert r.status_code == erwartet, r.text
    return r.json()


def _aendern(session, pfad, ordner_id, erwartet=200, **felder):
    r = session.put(f"{BASE_URL}/api/{pfad}/{ordner_id}", json=felder, timeout=TIMEOUT)
    assert r.status_code == erwartet, r.text
    return r.json()


def _liste(session, pfad):
    r = session.get(f"{BASE_URL}/api/{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {o["id"]: o for o in r.json()}


@braucht_api
@pytest.mark.parametrize("pfad", [a[0] for a in ARTEN])
def test_felder_speichern_und_lesen(admin, db, pfad):
    ordner = _anlegen(admin, pfad, regel_art="vorgang",
                      regel_werte=["geliefert", "bezahlt", "geliefert"], ausblenden=True)
    assert ordner["regel_art"] == "vorgang"
    assert ordner["regel_werte"] == ["geliefert", "bezahlt"], "nicht entdoppelt"
    assert ordner["ausblenden"] is True
    gelesen = _liste(admin, pfad)[ordner["id"]]
    assert (gelesen["regel_art"], gelesen["regel_werte"], gelesen["ausblenden"]) == \
        ("vorgang", ["geliefert", "bezahlt"], True)

    ohne = _anlegen(admin, pfad)
    assert (ohne["regel_art"], ohne["regel_werte"], ohne["ausblenden"]) == (None, [], False)
    # Art ohne Werte ist keine Regel.
    leer = _anlegen(admin, pfad, regel_art="status", regel_werte=[])
    assert (leer["regel_art"], leer["regel_werte"]) == (None, [])


@braucht_api
def test_altbestand_in_der_liste(admin, db):
    ordner_id = f"{MARKE}-alt-{uuid.uuid4().hex[:6]}"
    db.quote_folders.insert_one({"id": ordner_id, "name": f"{MARKE} alt", "is_public": True,
                                 "created_by": "irgendwer"})
    gelesen = _liste(admin, "quote-folders")[ordner_id]
    assert (gelesen["regel_art"], gelesen["regel_werte"], gelesen["ausblenden"]) == (None, [], False)


@braucht_api
def test_unbekannte_werte_sind_422(admin, db):
    _anlegen(admin, "quote-folders", erwartet=422, regel_art="vorgang", regel_werte=["fertig"])
    _anlegen(admin, "quote-folders", erwartet=422, regel_art="status", regel_werte=["Draft"])
    _anlegen(admin, "quote-folders", erwartet=422, regel_art="irgendwas", regel_werte=["draft"])
    ordner = _anlegen(admin, "quote-folders", regel_art="status", regel_werte=["draft"])
    _aendern(admin, "quote-folders", ordner["id"], erwartet=422, regel_art="vorgang")
    _aendern(admin, "quote-folders", ordner["id"], erwartet=422,
             regel_werte=[f"s_{chr(97 + i)}" for i in range(21)])
    gelesen = _liste(admin, "quote-folders")[ordner["id"]]
    assert (gelesen["regel_art"], gelesen["regel_werte"]) == ("status", ["draft"])


@braucht_api
def test_buchhaltungsstufe_nur_mit_recht(admin, kollege, db):
    pfad = "confirmation-folders"
    _anlegen(kollege, pfad, erwartet=403, regel_art="vorgang", regel_werte=["bezahlt"])
    ordner = _anlegen(kollege, pfad, regel_art="vorgang", regel_werte=["geliefert"])
    _aendern(kollege, pfad, ordner["id"], erwartet=403, regel_werte=["geliefert", "ueberfaellig"])

    # Der Admin legt die Stufe hinein ...
    _aendern(admin, pfad, ordner["id"], regel_werte=["geliefert", "bezahlt"])
    # ... und der Ersteller darf den Ordner weiter speichern, samt der Stufe.
    gespeichert = _aendern(kollege, pfad, ordner["id"], name=f"{MARKE} umbenannt",
                           regel_art="vorgang", regel_werte=["bezahlt", "geliefert"],
                           ausblenden=True)
    assert gespeichert["regel_werte"] == ["bezahlt", "geliefert"]
    assert gespeichert["name"] == f"{MARKE} umbenannt"
    # Eine weitere kommt nicht hinzu, und der Ordner bleibt dabei unberuehrt.
    _aendern(kollege, pfad, ordner["id"], erwartet=403, name=f"{MARKE} nicht",
             regel_werte=["bezahlt", "geliefert", "berechnet"])
    gelesen = _liste(kollege, pfad)[ordner["id"]]
    assert gelesen["name"] == f"{MARKE} umbenannt"
    assert gelesen["regel_werte"] == ["bezahlt", "geliefert"]
    # Entfernen geht immer.
    assert _aendern(kollege, pfad, ordner["id"], regel_werte=["geliefert"])["regel_werte"] == \
        ["geliefert"]


@braucht_api
def test_regel_entfernen_per_null(admin, db):
    pfad = "order-folders"
    ordner = _anlegen(admin, pfad, color="#123456", regel_art="status",
                      regel_werte=["ordered", "draft"], ausblenden=True)
    # Ein anderes Feld laesst die Regel stehen.
    nur_name = _aendern(admin, pfad, ordner["id"], name=f"{MARKE} neu")
    assert (nur_name["regel_art"], nur_name["regel_werte"], nur_name["ausblenden"]) == \
        ("status", ["ordered", "draft"], True)
    # Nur die Werte aendern, die Art bleibt.
    assert _aendern(admin, pfad, ordner["id"], regel_werte=["delivered"])["regel_art"] == "status"
    # `null` nimmt Regel und Ausblenden weg; alte Felder bleiben bei `null` stehen.
    weg = _aendern(admin, pfad, ordner["id"], regel_art=None, ausblenden=None, color=None)
    assert (weg["regel_art"], weg["regel_werte"], weg["ausblenden"]) == (None, [], False)
    assert weg["color"] == "#123456", "color=null darf wie bisher nichts aendern"
    roh = db.order_folders.find_one({"id": ordner["id"]})
    assert roh["regel_art"] is None and roh["regel_werte"] == [] and roh["ausblenden"] is False
    # Und die leere Werteliste tut dasselbe.
    _aendern(admin, pfad, ordner["id"], regel_art="status", regel_werte=["draft"])
    leer = _aendern(admin, pfad, ordner["id"], regel_werte=[])
    assert (leer["regel_art"], leer["regel_werte"]) == (None, [])


def _belege(db, belege, anzahl=2):
    ids = [f"{MARKE}-{uuid.uuid4().hex[:8]}" for _ in range(anzahl)]
    db[belege].insert_many([{"id": i, "folder_id": None} for i in ids])
    return ids


@braucht_api
@pytest.mark.parametrize("pfad,sammlung,belege,name_am_beleg", ARTEN)
def test_sammelzuordnung_hinein_und_heraus(admin, db, pfad, sammlung, belege, name_am_beleg):
    ordner = _anlegen(admin, pfad)
    ids = _belege(db, belege)
    fehlt = f"{MARKE}-gibt-es-nicht"
    unbeteiligt = _belege(db, belege, 1)[0]

    r = admin.put(f"{BASE_URL}/api/{pfad}/zuordnung", timeout=TIMEOUT,
                  json={"beleg_ids": ids + [fehlt, ids[0]], "folder_id": ordner["id"]})
    assert r.status_code == 200, r.text
    assert r.json() == {"verschoben": 2, "nicht_gefunden": [fehlt]}
    for beleg_id in ids:
        beleg = db[belege].find_one({"id": beleg_id})
        assert beleg["folder_id"] == ordner["id"]
        if name_am_beleg:
            assert beleg["folder_name"] == ordner["name"]
        else:
            assert "folder_name" not in beleg, "Angebote fuehren folder_name nicht"
    assert db[belege].find_one({"id": unbeteiligt})["folder_id"] is None

    r = admin.put(f"{BASE_URL}/api/{pfad}/zuordnung", timeout=TIMEOUT,
                  json={"beleg_ids": ids, "folder_id": None})
    assert r.status_code == 200, r.text
    assert r.json() == {"verschoben": 2, "nicht_gefunden": []}
    for beleg_id in ids:
        beleg = db[belege].find_one({"id": beleg_id})
        assert beleg["folder_id"] is None
        if name_am_beleg:
            assert beleg["folder_name"] is None
        else:
            assert "folder_name" not in beleg


@braucht_api
def test_sammelzuordnung_in_fremden_privatordner_ist_404(admin, kollege, db):
    privat = _anlegen(admin, "sales-folders", is_public=False)
    ids = _belege(db, "sales_inquiries")
    r = kollege.put(f"{BASE_URL}/api/sales-folders/zuordnung", timeout=TIMEOUT,
                    json={"beleg_ids": ids, "folder_id": privat["id"]})
    assert r.status_code == 404, r.text
    assert all(db.sales_inquiries.find_one({"id": i})["folder_id"] is None for i in ids)
    oeffentlich = _anlegen(admin, "sales-folders", is_public=True)
    r = kollege.put(f"{BASE_URL}/api/sales-folders/zuordnung", timeout=TIMEOUT,
                    json={"beleg_ids": ids, "folder_id": oeffentlich["id"]})
    assert r.status_code == 200 and r.json()["verschoben"] == 2, r.text


@braucht_api
@pytest.mark.parametrize("rumpf", [
    {"beleg_ids": []},
    {"beleg_ids": [f"x{i}" for i in range(501)]},
    {"beleg_ids": [{"$ne": None}]},
    {"beleg_ids": ["  "]},
    {"beleg_ids": ["a"], "folder_id": {"$ne": None}},
    {"folder_id": None},
])
def test_sammelzuordnung_prueft_den_rumpf(admin, rumpf):
    r = admin.put(f"{BASE_URL}/api/quote-folders/zuordnung", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 422, r.text


@braucht_api
def test_sammelzuordnung_braucht_bearbeiten(admin, db):
    nur_lesen = _mitarbeiter(admin, {"can_view_sales": True})
    ordner = _anlegen(admin, "quote-folders", is_public=True)
    ids = _belege(db, "sales_quotes", 1)
    r = nur_lesen.put(f"{BASE_URL}/api/quote-folders/zuordnung", timeout=TIMEOUT,
                      json={"beleg_ids": ids, "folder_id": ordner["id"]})
    assert r.status_code == 403, r.text
    assert db.sales_quotes.find_one({"id": ids[0]})["folder_id"] is None
