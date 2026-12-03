"""
Das Dashboard zeigt jede Kennzahl nur mit ihrem Leserecht (AUDIT.md #131).

`GET /dashboard` haengt bewusst an keinem Modul-Waechter - es fasst Zahlen aus
mehreren Modulen zusammen. Dadurch sah ein Mitarbeiter **ohne jedes**
Leserecht die Zahl der Kunden und Rechnungen, die ueberfaelligen Rechnungen
und die Provisionssumme des Monats.

Jetzt haengt jede Kennzahl an einem Recht (`dashboard.KENNZAHLEN`). Ohne das
Recht wird sie nicht ausgerechnet und fehlt in der Antwort; die Oberflaeche
zeigt nur Kacheln, deren Wert ankommt.

Die API-Tests legen je Lauf zwei Mitarbeiter an (einer ganz ohne Rechte, einer
nur mit Buchhaltung) und pseudonymisieren sie danach wieder.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
PASSWORT = "Dashboard-Test-" + uuid.uuid4().hex[:10]
BUCHHALTUNG = {"total_invoices", "pending_invoices", "overdue_invoices", "total_credit_notes"}
ALLE = BUCHHALTUNG | {"total_articles", "total_suppliers", "total_customers",
                      "total_commissions", "warehouse_stock_quantity",
                      "critical_stock_articles"}


def test_jedes_recht_gibt_es():
    from models.user import UserPermissions
    from routes import dashboard

    for feld, recht in dashboard.KENNZAHLEN.items():
        assert recht in UserPermissions.model_fields, f"{feld}: {recht} gibt es nicht"
        assert recht.startswith("can_view_"), f"{feld}: nur Leserechte"


def test_ohne_recht_wird_nichts_ausgerechnet():
    """Die Berechnung laeuft nur hinter der Rechtepruefung."""
    import inspect

    from routes import dashboard

    quelle = inspect.getsource(dashboard.get_dashboard_stats)
    assert "user_has_permission" in quelle
    pruefung, rechnung = quelle.index("user_has_permission"), quelle.index("BERECHNUNG[")
    assert pruefung < rechnung


def test_die_oberflaeche_zeigt_nur_gelieferte_kacheln():
    """Die Oberflaeche kennt keine feste Kennzahlenliste: sie zeigt, was der
    Server je Bereich liefert (`dashboard/Kennzahlen.jsx`, seit 2026-12-02)."""
    quelle = (BACKEND.parent / "frontend" / "src" / "components" / "dashboard"
              / "Kennzahlen.jsx").read_text(encoding="utf-8")
    assert "kennzahlen.map(" in quelle


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=30)


def _mitarbeiter(admin, rechte: dict) -> requests.Session:
    s, angelegt = admin
    email = f"dash-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Dash", "last_name": "Test", "permissions": rechte,
    }, timeout=30)
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=30)
    assert r.status_code == 200, r.text
    m.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return m


def _kennzahlen(s) -> set:
    r = s.get(f"{BASE_URL}/api/dashboard", timeout=60)
    assert r.status_code == 200, r.text
    return set(r.json())


@braucht_api
def test_ohne_jedes_recht_gibt_es_keine_kennzahl(admin):
    assert _kennzahlen(_mitarbeiter(admin, {})) == set()


@braucht_api
def test_nur_buchhaltung_sieht_nur_die_rechnungen(admin):
    assert _kennzahlen(_mitarbeiter(admin, {"can_view_accounting": True})) == BUCHHALTUNG


@braucht_api
def test_der_admin_sieht_alles(admin):
    s, _ = admin
    assert _kennzahlen(s) == ALLE
