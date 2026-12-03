"""
Duplikaterkennung am Artikel-Endpunkt (CLAUDE.md 5.2).

Ueberfuehrt aus dem frueheren zweiten Testordner `tests/test_duplicate_variant.py`
(2026-09-25). Der alte Test stammte aus der Emergent-Zeit: er schickte die
seither entfernten statischen Felder (`die_cut_type`, `box_type` …) und
erwartete ein Feld `sku`, das es nicht mehr gibt, und raeumte nichts auf.

Die Hash-Regeln selbst prueft `test_fingerprint_gespiegelt.py`. Hier geht es
um das, was ein Nutzer sieht:

* `POST /articles/{id}/add-variant` legt eine neue Variante an - oder meldet
  mit `is_duplicate`, dass es sie schon gibt, und gibt **die bestehende**
  zurueck, ohne eine zweite anzulegen,
* `POST /articles/{id}/check-variant-duplicate` sagt dasselbe vorab,
* `POST /articles` legt gleiche Varianten beim Anlegen zusammen,
* was den Hash bestimmt (Spezifikation, Verbund, Template-Werte) trennt, der
  Name nicht.
"""
import os
import uuid

import pytest
import requests

from _testdaten import api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTVD{uuid.uuid4().hex[:8].upper()}"

pytestmark = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

SPEZ = {"material": "ldpe", "material_thickness": 50, "print_sides": "one_sided",
        "color_count": "2", "width": 250, "length": 400}


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    angelegt = []
    s.angelegt = angelegt
    yield s
    for artikel_id in angelegt:
        api_oder_direkt(s.delete(f"{BASE_URL}/api/articles/{artikel_id}", timeout=TIMEOUT), "articles", artikel_id)
    s.close()


def _artikel(session, varianten=()):
    r = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"{MARKE} {uuid.uuid4().hex[:6]}", "variants": list(varianten)})
    assert r.status_code == 200, r.text
    daten = r.json()
    session.angelegt.append(daten["article"]["id"])
    return daten


def _hinzu(session, artikel_id, **felder):
    r = session.post(f"{BASE_URL}/api/articles/{artikel_id}/add-variant",
                     json={**SPEZ, **felder}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _pruefen(session, artikel_id, **felder):
    r = session.post(f"{BASE_URL}/api/articles/{artikel_id}/check-variant-duplicate",
                     json={**SPEZ, **felder}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _varianten(session, artikel_id):
    r = session.get(f"{BASE_URL}/api/articles/{artikel_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["variants"]


def test_neue_variante_und_ihre_dublette(session):
    artikel = _artikel(session)["article"]
    erste = _hinzu(session, artikel["id"], name="Erste")
    assert erste["is_duplicate"] is False
    assert erste["variant"]["article_number_7"] and erste["variant"]["property_hash"]

    # Gleiche Spezifikation, anderer Name: dieselbe Variante.
    zweite = _hinzu(session, artikel["id"], name="Anderer Name")
    assert zweite["is_duplicate"] is True
    assert zweite["variant"]["id"] == erste["variant"]["id"]
    assert erste["variant"]["article_number_7"] in zweite["message"]
    assert len(_varianten(session, artikel["id"])) == 1, "die Dublette wurde trotzdem angelegt"


def test_die_vorabpruefung_sagt_dasselbe(session):
    artikel = _artikel(session)["article"]
    angelegt = _hinzu(session, artikel["id"])["variant"]
    treffer = _pruefen(session, artikel["id"])
    assert treffer["is_duplicate"] is True
    assert treffer["existing_variant"]["id"] == angelegt["id"]
    frei = _pruefen(session, artikel["id"], material_thickness=60)
    assert frei["is_duplicate"] is False and frei["existing_variant"] is None
    assert len(_varianten(session, artikel["id"])) == 1, "die Pruefung hat geschrieben"


@pytest.mark.parametrize("abweichung", [
    {"material_thickness": 60},
    {"width": 251},
    {"color_count": "3"},
    {"compound_materials": [{"material": "pet", "thickness": 12}]},
    {"template_values": {"verschluss": "zip"}},
], ids=["staerke", "breite", "farben", "verbund", "template"])
def test_jede_abweichung_der_spezifikation_ist_eine_neue_variante(session, abweichung):
    artikel = _artikel(session)["article"]
    _hinzu(session, artikel["id"])
    neu = _hinzu(session, artikel["id"], **abweichung)
    assert neu["is_duplicate"] is False, abweichung
    assert len(_varianten(session, artikel["id"])) == 2


def test_beim_anlegen_werden_gleiche_varianten_zusammengelegt(session):
    daten = _artikel(session, [dict(SPEZ, name="A"), dict(SPEZ, name="B"),
                               dict(SPEZ, name="C", width=300)])
    assert len(daten["article"]["variants"]) == 2
    assert daten["duplicate_variants_removed"], "die Zusammenlegung wird nicht gemeldet"


def test_unbekannter_artikel_ist_404(session):
    for pfad in ("add-variant", "check-variant-duplicate"):
        r = session.post(f"{BASE_URL}/api/articles/gibt-es-nicht/{pfad}", json=SPEZ,
                         timeout=TIMEOUT)
        assert r.status_code == 404, (pfad, r.text)
