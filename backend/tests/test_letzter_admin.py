"""
Der letzte Admin laesst sich nicht entfernen (AUDIT.md #22).

`delete_user` schuetzte nur das eigene Konto, `update_user` gar nichts. Ein
Admin konnte sich selbst auf `employee` setzen, sich deaktivieren oder den
einzigen anderen Admin loeschen.

Danach kommt niemand mehr an die Nutzerverwaltung, die Geschaeftsregeln oder
die Registrierung - und **es gibt keinen Weg zurueck ueber die Oberflaeche**:
`create_admin.py` legt nur an, solange *kein* Admin existiert, und
`POST /auth/register` verlangt selbst einen Admin-Token. Uebrig bliebe der
Direktzugriff auf die Datenbank.

Dazu der zweite Teil des Befunds: die Profilseite schickte den eigenen Namen
per `PUT /users/{id}` - Admin-only, fuer jeden Mitarbeiter also ein 403 bei
jedem Speichern. Dafuer gibt es jetzt `PATCH /users/me`.

Integrationstest gegen die laufende API: der Waechter zaehlt echte Konten.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

#: Lang genug fuer MIN_PASSWORD_LENGTH (12).
PASSWORT = "TestPasswort2026!"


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
    ids = []
    yield ids
    for uid in ids:
        session.delete(f"{BASE_URL}/api/users/{uid}", timeout=TIMEOUT)


def _nutzer(session, aufraeumen, rolle: str = "employee") -> dict:
    r = session.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": f"letzteradmin_{uuid.uuid4().hex[:8]}@test.de",
        "password": PASSWORT,
        "first_name": "Test", "last_name": "Nutzer",
        "role": rolle,
    })
    assert r.status_code in (200, 201), r.text
    nutzer = r.json()
    aufraeumen.append(nutzer["id"])
    return nutzer


def _rolle(session, user_id: str) -> str:
    r = session.get(f"{BASE_URL}/api/users/{user_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["role"]


def _admins(session) -> list:
    r = session.get(f"{BASE_URL}/api/users", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [u for u in r.json() if u.get("role") == "admin" and u.get("is_active") is not False]


# ---------------------------------------------------------------------------
# Solange es einen zweiten Admin gibt, ist alles erlaubt
# ---------------------------------------------------------------------------

def test_zweiter_admin_darf_herabgestuft_werden(session, aufraeumen):
    """Bestandsverhalten - der Waechter darf den Normalfall nicht treffen."""
    zweiter = _nutzer(session, aufraeumen, rolle="admin")
    r = session.put(f"{BASE_URL}/api/users/{zweiter['id']}",
                    json={"role": "employee"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _rolle(session, zweiter["id"]) == "employee"


def test_zweiter_admin_darf_deaktiviert_werden(session, aufraeumen):
    zweiter = _nutzer(session, aufraeumen, rolle="admin")
    r = session.put(f"{BASE_URL}/api/users/{zweiter['id']}",
                    json={"is_active": False}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_zweiter_admin_darf_geloescht_werden(session, aufraeumen):
    zweiter = _nutzer(session, aufraeumen, rolle="admin")
    r = session.delete(f"{BASE_URL}/api/users/{zweiter['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aufraeumen.remove(zweiter["id"])


def test_mitarbeiter_bleibt_unberuehrt(session, aufraeumen):
    """Der Waechter greift nur bei Admins."""
    mitarbeiter = _nutzer(session, aufraeumen)
    assert session.put(f"{BASE_URL}/api/users/{mitarbeiter['id']}",
                       json={"is_active": False}, timeout=TIMEOUT).status_code == 200
    assert session.delete(f"{BASE_URL}/api/users/{mitarbeiter['id']}",
                          timeout=TIMEOUT).status_code == 200
    aufraeumen.remove(mitarbeiter["id"])


# ---------------------------------------------------------------------------
# Der letzte Admin
# ---------------------------------------------------------------------------

def _letzten_admin_herstellen(session):
    """Alle Admins **ausser dem eigenen Konto** voruebergehend herabstufen.

    Das eigene bleibt Admin - wuerde es herabgestuft, verloere der Test seinen
    eigenen Zugang und alles danach liefe in ein 403.
    """
    admins = _admins(session)
    eigenes = next((a for a in admins if a["email"] == ADMIN["email"]), None)
    assert eigenes, "eigenes Admin-Konto nicht in der Liste"

    herabgestuft = []
    for weiterer in admins:
        if weiterer["id"] == eigenes["id"]:
            continue
        r = session.put(f"{BASE_URL}/api/users/{weiterer['id']}",
                        json={"role": "employee"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        herabgestuft.append(weiterer["id"])
    return eigenes, herabgestuft


@pytest.fixture
def letzter_admin(session):
    """Sorgt dafuer, dass das eigene Konto der einzige aktive Admin ist."""
    eigenes, herabgestuft = _letzten_admin_herstellen(session)
    yield eigenes
    for uid in herabgestuft:
        session.put(f"{BASE_URL}/api/users/{uid}", json={"role": "admin"}, timeout=TIMEOUT)


def test_letzter_admin_kann_sich_nicht_selbst_herabstufen(session, letzter_admin):
    """Der Kern des Befunds - und der einzige Weg, der ueber die Oberflaeche
    wirklich erreichbar ist (siehe unten)."""
    r = session.put(f"{BASE_URL}/api/users/{letzter_admin['id']}",
                    json={"role": "employee"}, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "letzte aktive Admin" in r.json()["detail"]
    assert _rolle(session, letzter_admin["id"]) == "admin"


def test_letzter_admin_kann_sich_nicht_deaktivieren(session, letzter_admin):
    r = session.put(f"{BASE_URL}/api/users/{letzter_admin['id']}",
                    json={"is_active": False}, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert len(_admins(session)) == 1


def test_letzter_admin_darf_sich_selbst_behalten(session, letzter_admin):
    """Ein `role: admin` auf sich selbst ist kein Herabstufen."""
    r = session.put(f"{BASE_URL}/api/users/{letzter_admin['id']}",
                    json={"role": "admin", "first_name": "Immer"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_deaktivierter_admin_zaehlt_nicht_als_rueckweg(session, aufraeumen):
    """Ein deaktivierter Zugang kommt seit #23 nicht mehr hinein.

    Er darf deshalb nicht als „es gibt ja noch einen Admin" durchgehen.
    """
    zweiter = _nutzer(session, aufraeumen, rolle="admin")
    assert session.put(f"{BASE_URL}/api/users/{zweiter['id']}",
                       json={"is_active": False}, timeout=TIMEOUT).status_code == 200

    eigenes, herabgestuft = _letzten_admin_herstellen(session)
    try:
        r = session.put(f"{BASE_URL}/api/users/{eigenes['id']}",
                        json={"role": "employee"}, timeout=TIMEOUT)
        assert r.status_code == 409, (
            "ein deaktivierter Admin wurde als Rueckweg gezaehlt: " + r.text)
    finally:
        for uid in herabgestuft:
            session.put(f"{BASE_URL}/api/users/{uid}", json={"role": "admin"}, timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Loeschen: der Waechter sitzt dort, ist ueber die API aber nicht erreichbar
# ---------------------------------------------------------------------------
#
# Wer loeschen darf, ist selbst Admin, und das eigene Konto ist ohnehin
# gesperrt - es gibt also immer einen zweiten aktiven Admin, und der Waechter
# schlaegt nie an. Erreichbar wird er erst, wenn ein bereits deaktivierter
# Admin mit einem noch gueltigen Token loescht (Tokens ueberleben das
# Deaktivieren, CLAUDE.md 5.8). Deshalb steht er trotzdem dort, und geprueft
# wird er hier direkt.

def test_waechter_zaehlt_nur_aktive_admins():
    import asyncio
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("JWT_SECRET", "test-secret")
    os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
    from fastapi import HTTPException

    from routes.auth import assert_nicht_letzter_admin

    class FakeUsers:
        def __init__(self, ziel, weitere):
            self._ziel, self._weitere = ziel, weitere
            self.filter = None

        async def find_one(self, *_args, **_kwargs):
            return self._ziel

        async def count_documents(self, filt):
            self.filter = filt
            return self._weitere

    class FakeDb:
        def __init__(self, users):
            self.users = users

    # Letzter Admin -> 409
    users = FakeUsers({"role": "admin"}, 0)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(assert_nicht_letzter_admin(FakeDb(users), "u1", "Loeschen"))
    assert exc.value.status_code == 409
    assert "Loeschen" in exc.value.detail
    # Gezaehlt werden nur aktive, und das Ziel selbst zaehlt nicht mit.
    assert users.filter["is_active"] == {"$ne": False}
    assert users.filter["id"] == {"$ne": "u1"}
    assert users.filter["role"] == "admin"

    # Es gibt noch einen -> geht durch
    asyncio.run(assert_nicht_letzter_admin(FakeDb(FakeUsers({"role": "admin"}, 1)), "u1", "Loeschen"))

    # Kein Admin -> gar nicht erst pruefen
    asyncio.run(assert_nicht_letzter_admin(FakeDb(FakeUsers({"role": "employee"}, 0)), "u1", "Loeschen"))
    asyncio.run(assert_nicht_letzter_admin(FakeDb(FakeUsers(None, 0)), "u1", "Loeschen"))


# ---------------------------------------------------------------------------
# Eigenes Profil
# ---------------------------------------------------------------------------

def test_eigener_name_ohne_adminrecht(session, aufraeumen):
    """Der zweite Teil des Befunds: `PUT /users/{id}` war Admin-only."""
    mitarbeiter = _nutzer(session, aufraeumen)

    eigene = requests.Session()
    eigene.headers.update({"Content-Type": "application/json"})
    r = eigene.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                    json={"email": mitarbeiter["email"], "password": PASSWORT})
    assert r.status_code == 200, r.text
    eigene.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})

    # Der alte Weg bleibt gesperrt ...
    alt = eigene.put(f"{BASE_URL}/api/users/{mitarbeiter['id']}",
                     json={"first_name": "Neu"}, timeout=TIMEOUT)
    assert alt.status_code == 403, alt.text

    # ... der neue funktioniert.
    neu = eigene.patch(f"{BASE_URL}/api/users/me",
                       json={"first_name": "Neu", "last_name": "Name"}, timeout=TIMEOUT)
    assert neu.status_code == 200, neu.text
    assert neu.json()["first_name"] == "Neu"


def test_eigenes_profil_hebt_keine_rechte(session, aufraeumen):
    """Der Kern der Feldliste: nur Vor- und Nachname."""
    mitarbeiter = _nutzer(session, aufraeumen)

    eigene = requests.Session()
    eigene.headers.update({"Content-Type": "application/json"})
    r = eigene.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                    json={"email": mitarbeiter["email"], "password": PASSWORT})
    eigene.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})

    antwort = eigene.patch(f"{BASE_URL}/api/users/me", timeout=TIMEOUT, json={
        "first_name": "Klaus",
        "role": "admin",
        "is_active": True,
        "permissions": {"can_delete_accounting": True},
        "email": "gekapert@test.de",
    })
    assert antwort.status_code == 200, antwort.text

    aktuell = session.get(f"{BASE_URL}/api/users/{mitarbeiter['id']}", timeout=TIMEOUT).json()
    assert aktuell["first_name"] == "Klaus"
    assert aktuell["role"] == "employee", "Rolle liess sich ueber das Profil setzen"
    assert aktuell["email"] == mitarbeiter["email"], "E-Mail liess sich ueber das Profil setzen"


def test_leeres_profil_update_wird_abgelehnt(session, aufraeumen):
    mitarbeiter = _nutzer(session, aufraeumen)
    eigene = requests.Session()
    eigene.headers.update({"Content-Type": "application/json"})
    r = eigene.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT,
                    json={"email": mitarbeiter["email"], "password": PASSWORT})
    eigene.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})

    assert eigene.patch(f"{BASE_URL}/api/users/me", json={"role": "admin"},
                        timeout=TIMEOUT).status_code == 400
