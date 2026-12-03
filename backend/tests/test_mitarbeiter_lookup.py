"""
Die schlanke Mitarbeiterliste `GET /users/lookup` (seit 2026-11-26, CLAUDE.md
5.8 und 5.11).

`GET /users` ist Admins vorbehalten. Fuer jeden anderen zeigte die Spalte
„Vertreter“ der Belegübersichten „–“, der Ersteller-Filter kannte niemanden,
und im Feld „Verkaeufer“ standen nur der bisherige Verkaeufer und man selbst.
Die neue Liste gibt jedem Angemeldeten je Zugang genau ``id``,
``first_name``, ``last_name``, ``is_active`` und das fertige ``kuerzel`` -
keine E-Mail-Adresse, keine Rolle, keine Rechte.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Lookup-Test-" + uuid.uuid4().hex[:10]
FELDER = {"id", "first_name", "last_name", "is_active", "kuerzel"}
_LAUF = uuid.uuid4().hex[:6]


def test_lookup_steht_vor_der_einzelabfrage_und_einmal():
    """Sonst fange `/users/{user_id}` den Pfad ab (404 bzw. 403)."""
    from server import app
    from _routen import api_routen

    get = [r.path for r in api_routen(app) if "GET" in (getattr(r, "methods", None) or ())]
    assert get.count("/api/users/lookup") == 1
    assert get.index("/api/users/lookup") < get.index("/api/users/{user_id}")


def test_lookup_hat_keinen_modulwaechter():
    """Wie die Nachschlagedaten (CLAUDE.md 5.8): jeder Angemeldete."""
    from server import app
    from _routen import api_routen
    from routes.helpers.auth import get_current_user

    route = next(r for r in api_routen(app) if r.path == "/api/users/lookup")
    abhaengig = [d.call for d in route.dependant.dependencies]
    assert get_current_user in abhaengig
    assert not any("modul" in getattr(d, "__qualname__", "").lower() for d in abhaengig)


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

def _anmelden(email, passwort):
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def admin():
    s = _anmelden(ADMIN["email"], ADMIN["password"])
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _zugang(admin, vorname, nachname, **rechte):
    s, angelegt = admin
    email = f"lookup-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", timeout=30, json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": vorname, "last_name": nachname,
        "permissions": {"can_view_sales": True, "can_edit_sales": True, **rechte},
    })
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    return {**r.json(), "email": email}


@pytest.fixture(scope="module")
def kollegen(admin):
    s, _ = admin
    verkauf = _zugang(admin, "Torben", f"Andreas{_LAUF}")
    still = _zugang(admin, "Inge", f"Inaktiv{_LAUF}")
    weg = _zugang(admin, "Gerd", f"Geloescht{_LAUF}")
    ohne_name = _zugang(admin, None, None)
    assert s.put(f"{BASE_URL}/api/users/{still['id']}", json={"is_active": False},
                 timeout=30).status_code == 200
    assert s.delete(f"{BASE_URL}/api/users/{weg['id']}", timeout=30).status_code == 200
    return {"verkauf": verkauf, "still": still, "weg": weg, "ohne_name": ohne_name,
            "sitzung": _anmelden(verkauf["email"], PASSWORT)}


def _liste(s):
    r = s.get(f"{BASE_URL}/api/users/lookup", timeout=30)
    assert r.status_code == 200, r.text
    return {m["id"]: m for m in r.json()}


@braucht_api
def test_nicht_admin_bekommt_die_liste_genau_mit_diesen_feldern(kollegen):
    liste = _liste(kollegen["sitzung"])
    assert liste, "leere Liste"
    for eintrag in liste.values():
        assert set(eintrag) == FELDER, eintrag
    roh = kollegen["sitzung"].get(f"{BASE_URL}/api/users/lookup", timeout=30).text
    for verboten in ("@", "email", "role", "permissions", "can_", "password", "phone"):
        assert verboten not in roh, verboten
    torben = liste[kollegen["verkauf"]["id"]]
    assert torben == {"id": kollegen["verkauf"]["id"], "first_name": "Torben",
                      "last_name": f"Andreas{_LAUF}", "is_active": True, "kuerzel": "TOA"}


@braucht_api
def test_die_volle_liste_bleibt_dem_admin(kollegen):
    assert kollegen["sitzung"].get(f"{BASE_URL}/api/users", timeout=30).status_code == 403


@braucht_api
def test_ohne_anmeldung_401():
    assert requests.get(f"{BASE_URL}/api/users/lookup", timeout=30).status_code == 401


@braucht_api
def test_deaktiviert_mit_kuerzel_aber_nicht_aktiv(kollegen):
    eintrag = _liste(kollegen["sitzung"])[kollegen["still"]["id"]]
    assert eintrag["is_active"] is False and eintrag["kuerzel"] == "INI"


@braucht_api
def test_pseudonymisiert_fehlt(kollegen):
    """Nur noch der Platzhalter „Geloeschter Nutzer“ - im Filter stuende er
    dutzendfach gleich lautend, als Kuerzel saehe er aus wie eine Person."""
    liste = _liste(kollegen["sitzung"])
    assert kollegen["weg"]["id"] not in liste
    assert not any(m["first_name"] == "Geloeschter" and m["last_name"] == "Nutzer"
                   for m in liste.values())


@braucht_api
def test_ohne_namen_kuerzel_aus_dem_adressanfang(kollegen):
    """Wie auf dem Laufzettel und bisher fuer Admins: drei Zeichen vor dem @ -
    die Adresse selbst geht nicht hinaus."""
    eintrag = _liste(kollegen["sitzung"])[kollegen["ohne_name"]["id"]]
    assert eintrag["kuerzel"] == "LOO"
    assert eintrag["first_name"] is None and eintrag["last_name"] is None
