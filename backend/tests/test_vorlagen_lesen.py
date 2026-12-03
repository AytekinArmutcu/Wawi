"""
Die Template-Definition darf jeder Angemeldete lesen, aendern nur der Admin.

Bis 2026-10-12 hing der ganze Router `product_templates` am Waechter
`settings`. Am Beleg und am Artikel stehen aber nur Schluessel
(`stanzung: "euroloch_rund"`); Feldnamen, Optionstexte und das Formular kommen
aus der Definition. Ein Mitarbeiter ohne "Einstellungen ansehen" bekam beim
Laden ein 403:
- Angebot, Bestellung, Anfragen und der Artikel-Reiter zeigten Rohschluessel,
- die Anfrage-Formulare fingen den Fehler still ab und zeigten gar keine
  Template-Felder - die Position entstand ohne Template-Werte.

Seitdem stehen die vier Lesepfade an `product_templates.lese_router`, ohne
Modul-Waechter, aber mit Anmeldung. Alles andere bleibt am `router` mit
Waechter `settings` - auch die GETs der Verwaltung (Feld-Bibliothek,
Feldverwendung, Kalk-Werte), die nur die Template-Verwaltung braucht.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

from _testdaten import nach_409_direkt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Vorlagen-Test-" + uuid.uuid4().hex[:10]

#: Was ohne "Einstellungen ansehen" lesbar ist - genau das, nicht mehr.
FREI_LESBAR = {
    ("GET", "/api/product-templates"),
    ("GET", "/api/product-templates/{template_id}"),
    ("GET", "/api/product-templates/{template_id}/versions/{version}"),
    ("GET", "/api/articles/{article_id}/template"),
}


def _template_routen():
    """(Methode, Pfad) -> Abhaengigkeiten, fuer alle Routen aus product_templates."""
    from _routen import abhaengigkeiten, api_routen
    from server import app

    ergebnis = {}
    for route in api_routen(app):
        if getattr(route.endpoint, "__module__", "") != "routes.product_templates":
            continue
        for methode in route.methods or ():
            if methode != "HEAD":
                ergebnis[(methode, route.path)] = abhaengigkeiten(route)
    return ergebnis


def test_lese_router_kennt_nur_get():
    from routes.product_templates import lese_router

    methoden = {m for r in lese_router.routes for m in r.methods}
    assert methoden <= {"GET", "HEAD"}, methoden
    assert {("GET", "/api" + r.path) for r in lese_router.routes} == FREI_LESBAR


def test_nur_die_lesepfade_sind_ohne_waechter():
    routen = _template_routen()
    # Selbstprobe: der Sucher sieht den ganzen Router, nicht nur ein paar Routen.
    assert len(routen) >= 15, len(routen)
    assert ("POST", "/api/product-templates") in routen

    ohne_waechter = {k for k, abh in routen.items() if "_dep" not in abh}
    assert ohne_waechter == FREI_LESBAR
    # Angemeldet sein muss man trotzdem.
    for schluessel in FREI_LESBAR:
        assert "get_current_user" in routen[schluessel], schluessel


# ---------------------------------------------------------------------------
# Gegen die laufende API: ein Mitarbeiter ohne jedes Einstellungsrecht
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    angelegt = {"nutzer": [], "pfade": []}
    yield s, angelegt
    for pfad in reversed(angelegt["pfade"]):
        nach_409_direkt(s.delete(f"{BASE_URL}{pfad}", timeout=30), f"{pfad}")
    for nutzer_id in angelegt["nutzer"]:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


@pytest.fixture(scope="module")
def vorlage(admin):
    """Ein Produkt mit aktivem Template und einem Auswahlfeld."""
    s, angelegt = admin
    zusatz = uuid.uuid4().hex[:6]
    r = s.post(f"{BASE_URL}/api/articles", json={"name": f"TEST_Vorlage {zusatz}"}, timeout=30)
    assert r.status_code in (200, 201), r.text
    artikel = r.json()["article"]
    angelegt["pfade"].append(f"/api/articles/{artikel['id']}")
    r = s.post(f"{BASE_URL}/api/product-templates", json={
        "name": f"TEST_Vorlage {zusatz}", "article_id": artikel["id"],
        "fields": [{"label": "Stanzung", "type": "select",
                    "options": [{"label": "Euroloch rund"}, {"label": "Ohne"}]}],
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    template = r.json()
    angelegt["pfade"].append(f"/api/product-templates/{template['id']}?hard=true")
    return artikel, template


@pytest.fixture(scope="module")
def mitarbeiter(admin):
    """Darf Verkauf ansehen, aber keine Einstellungen."""
    s, angelegt = admin
    email = f"vorlage-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Vorlage", "last_name": "Test",
        "permissions": {"can_view_sales": True, "can_view_settings": False,
                        "can_edit_settings": False},
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt["nutzer"].append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


@braucht_api
def test_mitarbeiter_liest_die_definition(vorlage, mitarbeiter):
    artikel, template = vorlage
    tid = template["id"]

    r = mitarbeiter.get(f"{BASE_URL}/api/product-templates", timeout=30)
    assert r.status_code == 200, r.text
    assert tid in {t["id"] for t in r.json()}

    r = mitarbeiter.get(f"{BASE_URL}/api/product-templates/{tid}", timeout=30)
    assert r.status_code == 200, r.text
    feld = r.json()["fields"][0]
    assert feld["label"] == "Stanzung"
    assert {o["label"] for o in feld["options"]} == {"Euroloch rund", "Ohne"}

    r = mitarbeiter.get(f"{BASE_URL}/api/product-templates/{tid}/versions/1", timeout=30)
    assert r.status_code == 200, r.text

    r = mitarbeiter.get(f"{BASE_URL}/api/articles/{artikel['id']}/template", timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == tid


@braucht_api
def test_mitarbeiter_aendert_nichts(vorlage, mitarbeiter):
    _, template = vorlage
    tid = template["id"]
    versuche = [
        ("post", "/api/product-templates", {"name": "TEST_verboten", "fields": []}),
        ("put", f"/api/product-templates/{tid}", {"name": "TEST_umbenannt"}),
        ("post", f"/api/product-templates/{tid}/fields", {"label": "x", "type": "text"}),
        ("put", f"/api/product-templates/{tid}/reorder", {"field_ids": []}),
        ("delete", f"/api/product-templates/{tid}", None),
    ]
    for methode, pfad, rumpf in versuche:
        r = getattr(mitarbeiter, methode)(f"{BASE_URL}{pfad}", json=rumpf, timeout=30)
        assert r.status_code == 403, f"{methode.upper()} {pfad}: {r.status_code} {r.text}"


@braucht_api
def test_verwaltung_und_einstellungen_bleiben_zu(vorlage, mitarbeiter):
    """Gegenprobe: freigegeben sind nur die vier Lesepfade."""
    _, template = vorlage
    feld_id = template["fields"][0]["id"]
    for pfad in ("/api/field-library", "/api/price-calc/mapping-options",
                 f"/api/product-templates/{template['id']}/fields/{feld_id}/usage",
                 "/api/settings/business-rules"):
        r = mitarbeiter.get(f"{BASE_URL}{pfad}", timeout=30)
        assert r.status_code == 403, f"{pfad}: {r.status_code}"


@braucht_api
def test_admin_aendert_weiter(admin, vorlage):
    s, _ = admin
    _, template = vorlage
    r = s.put(f"{BASE_URL}/api/product-templates/{template['id']}",
              json={"description": "geaendert"}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["description"] == "geaendert"
