"""
Ein Passwortwechsel beendet alle bisherigen Sitzungen (AUDIT.md #80).

Das Anmelde-Token trug nur `sub` und `exp`. `change-password` und
`set-password` schrieben `password_changed_at`, aber niemand las es: ein
abgegriffenes Token blieb bis zu 24 Stunden gueltig - auch nach einem
Admin-Reset, also genau in dem Moment, in dem jemand einen Missbrauch beenden
will.

Jetzt traegt jedes Token die `token_version` des Nutzers, und ein
Passwortwechsel zaehlt sie hoch. Die Unit-Tests pruefen `get_current_user`
direkt (auch das Token von vor der Einfuehrung), die Integrationstests den
Weg durch die API.
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import jwt
import pytest
import requests
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import auth as auth_helfer  # noqa: E402
from routes.helpers import _state  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30


# ---------------------------------------------------------------------------
# Unit: get_current_user
# ---------------------------------------------------------------------------

class _Nutzer:
    def __init__(self, dokument):
        self._dokument = dokument

    async def find_one(self, filter_=None, projektion=None):
        return dict(self._dokument) if self._dokument.get("id") == filter_.get("id") else None


class _DB:
    def __init__(self, dokument):
        self.users = _Nutzer(dokument)


class _Anfrage:
    class url:
        path = "/api/irgendwas"


def _pruefen(token: str, nutzer: dict):
    alt = _state.db
    _state.set_database(_DB(nutzer))
    try:
        return asyncio.new_event_loop().run_until_complete(auth_helfer.get_current_user(
            _Anfrage(), HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), None))
    finally:
        _state.set_database(alt)


NUTZER = {"id": "u1", "email": "a@example.com", "role": "employee", "is_active": True}


def test_token_von_vor_der_einfuehrung_bleibt_gueltig():
    """Kein Massen-Logout beim Deploy: ohne `tv` im Token und ohne
    `token_version` am Nutzer ist beides 0."""
    alt = jwt.encode({"sub": "u1", "exp": 9999999999}, auth_helfer.JWT_SECRET,
                     algorithm=auth_helfer.JWT_ALGORITHM)
    assert _pruefen(alt, NUTZER).id == "u1"


def test_nach_dem_wechsel_ist_das_alte_token_ungueltig():
    alt = auth_helfer.create_access_token({"sub": "u1"}, version=0)
    with pytest.raises(HTTPException) as fehler:
        _pruefen(alt, {**NUTZER, "token_version": 1})
    assert fehler.value.status_code == 401
    assert "Passwort" in fehler.value.detail


def test_das_neue_token_gilt():
    neu = auth_helfer.create_access_token({"sub": "u1"}, version=1)
    assert _pruefen(neu, {**NUTZER, "token_version": 1}).id == "u1"


def test_das_token_traegt_ausstellungszeit_und_version():
    payload = jwt.decode(auth_helfer.create_access_token({"sub": "u1"}, version=3),
                         auth_helfer.JWT_SECRET, algorithms=[auth_helfer.JWT_ALGORITHM])
    assert payload["tv"] == 3 and payload["iat"] <= payload["exp"]


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

def _anmelden(email, passwort) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _angemeldet(s, uid) -> int:
    return s.get(f"{BASE_URL}/api/users/{uid}", timeout=TIMEOUT).status_code


@pytest.fixture
def admin():
    return _anmelden(ADMIN["email"], ADMIN["password"])


@pytest.fixture
def mitarbeiter(admin, request):
    email = f"pw-{uuid.uuid4().hex[:8]}@example.com"
    passwort = f"Start-{uuid.uuid4().hex[:12]}"
    r = admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee",
        "first_name": "Passwort", "last_name": "Wechsel"})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    request.addfinalizer(lambda: admin.delete(f"{BASE_URL}/api/users/{uid}", timeout=TIMEOUT))
    return {"id": uid, "email": email, "passwort": passwort}


@braucht_api
def test_eigener_wechsel_beendet_die_anderen_sitzungen(mitarbeiter):
    """Der Kern des Befunds - hier mit dem eigenen Wechsel."""
    laptop = _anmelden(mitarbeiter["email"], mitarbeiter["passwort"])
    fremd = _anmelden(mitarbeiter["email"], mitarbeiter["passwort"])
    neu = f"Neu-{uuid.uuid4().hex[:12]}"

    r = laptop.post(f"{BASE_URL}/api/auth/change-password", timeout=TIMEOUT,
                    json={"current_password": mitarbeiter["passwort"], "new_password": neu})
    assert r.status_code == 200, r.text

    assert _angemeldet(fremd, mitarbeiter["id"]) == 401
    # Wer gewechselt hat, bleibt mit dem mitgeschickten Token angemeldet.
    assert _angemeldet(laptop, mitarbeiter["id"]) == 401, "das alte Token dieser Sitzung auch"
    laptop.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    assert _angemeldet(laptop, mitarbeiter["id"]) == 200


@braucht_api
def test_admin_reset_sperrt_den_mitarbeiter_aus(admin, mitarbeiter):
    """Genau der Fall, in dem jemand einen Missbrauch beenden will."""
    sitzung = _anmelden(mitarbeiter["email"], mitarbeiter["passwort"])
    assert _angemeldet(sitzung, mitarbeiter["id"]) == 200

    neu = f"Reset-{uuid.uuid4().hex[:12]}"
    r = admin.post(f"{BASE_URL}/api/users/{mitarbeiter['id']}/set-password",
                   json={"new_password": neu}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "access_token" not in r.json(), "fremdes Passwort: kein Token fuer den Admin"

    assert _angemeldet(sitzung, mitarbeiter["id"]) == 401
    # Eine Anmeldung direkt danach - in derselben Sekunde - geht durch.
    assert _angemeldet(_anmelden(mitarbeiter["email"], neu), mitarbeiter["id"]) == 200


@braucht_api
def test_download_token_von_vorher_ist_ebenfalls_ungueltig(admin, mitarbeiter):
    sitzung = _anmelden(mitarbeiter["email"], mitarbeiter["passwort"])
    pfad = f"/api/users/{mitarbeiter['id']}"
    r = sitzung.post(f"{BASE_URL}/api/auth/download-token", json={"path": pfad}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    download = r.json()["token"]
    assert requests.get(f"{BASE_URL}{pfad}", params={"token": download},
                        timeout=TIMEOUT).status_code == 200

    admin.post(f"{BASE_URL}/api/users/{mitarbeiter['id']}/set-password",
               json={"new_password": f"Reset-{uuid.uuid4().hex[:12]}"}, timeout=TIMEOUT)
    assert requests.get(f"{BASE_URL}{pfad}", params={"token": download},
                        timeout=TIMEOUT).status_code == 401


@braucht_api
def test_die_uebrigen_mitarbeiter_bleiben_angemeldet(admin, mitarbeiter):
    """Der Wechsel betrifft nur den einen Zugang."""
    sitzung = _anmelden(mitarbeiter["email"], mitarbeiter["passwort"])
    admin.post(f"{BASE_URL}/api/users/{mitarbeiter['id']}/set-password",
               json={"new_password": f"Reset-{uuid.uuid4().hex[:12]}"}, timeout=TIMEOUT)
    assert _angemeldet(sitzung, mitarbeiter["id"]) == 401
    assert admin.get(f"{BASE_URL}/api/users", timeout=TIMEOUT).status_code == 200
