"""
Neue Passwoerter duerfen hoechstens 72 Byte lang sein (AUDIT.md #102).

bcrypt verarbeitet nur die ersten 72 Byte und kuerzte den Rest still: ein
Passwort aus 80 Zeichen galt schon mit den ersten 72 als richtig, und der
Nutzer hielt es fuer staerker, als es war. bcrypt 5 wirft an dieser Stelle
einen Fehler statt zu kuerzen.

Die Regel steht einmal in `routes/auth.passwort_fehler`. Die Anmeldung prueft
sie bewusst nicht - ein bestehendes langes Passwort bleibt gueltig.

Unit-Teil ohne Datenbank, dazu ein Integrationsteil gegen die laufende API.
"""
import os
import sys
import uuid
from pathlib import Path

import bcrypt
import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.auth import MAX_PASSWORD_BYTES, passwort_fehler  # noqa: E402
from routes.helpers.auth import verify_password  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

ZU_LANG = "x" * (MAX_PASSWORD_BYTES + 1)
UMLAUTE = "ä" * 40            # 40 Zeichen, aber 80 Byte


# ---------------------------------------------------------------------------
# Die Regel
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("passwort, ok", [
    ("kurz", False),
    ("x" * 12, True),
    ("x" * MAX_PASSWORD_BYTES, True),
    (ZU_LANG, False),
    (UMLAUTE, False),
    ("ä" * 36, True),         # genau 72 Byte
])
def test_passwort_fehler(passwort, ok):
    assert (passwort_fehler(passwort) is None) is ok


def test_meldung_nennt_die_grenze():
    assert "72 Byte" in passwort_fehler(ZU_LANG)


def test_bestehendes_langes_passwort_bleibt_gueltig():
    """So hat bcrypt 4 ein langes Passwort gehasht: die ersten 72 Byte."""
    lang = "y" * 90
    alter_hash = bcrypt.hashpw(lang.encode()[:72], bcrypt.gensalt()).decode()
    assert verify_password(lang, alter_hash)
    assert not verify_password("y" * 71, alter_hash)


# ---------------------------------------------------------------------------
# Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _anlegen(admin, passwort):
    return admin.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": f"lang-{uuid.uuid4().hex[:8]}@example.com", "password": passwort,
        "first_name": "Lang", "last_name": "Passwort", "role": "employee",
    })


def test_registrierung_lehnt_zu_lang_ab(admin):
    r = _anlegen(admin, ZU_LANG)
    if r.ok:
        admin.delete(f"{BASE_URL}/api/users/{r.json()['id']}", timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    assert "72 Byte" in r.json()["detail"]


def test_passwort_setzen_lehnt_zu_lang_ab(admin):
    r = _anlegen(admin, "Start-" + uuid.uuid4().hex[:12])
    assert r.status_code == 200, r.text
    nutzer_id = r.json()["id"]
    try:
        r = admin.post(f"{BASE_URL}/api/users/{nutzer_id}/set-password", timeout=TIMEOUT,
                       json={"new_password": UMLAUTE})
        assert r.status_code == 422, r.text
    finally:
        admin.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)
