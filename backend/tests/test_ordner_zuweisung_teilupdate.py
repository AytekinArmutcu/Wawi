"""
Der Ordner-Klick schickt nur den Ordner (AUDIT.md #38).

`assignToFolder` in `useSalesInquiries.js` schickte das komplette, lokal
zwischengespeicherte Anfrage-Objekt als PUT zurueck:

    await apiClient.put(`/sales-inquiries/${id}`, { ...inquiry, folder_id })

Hatte ein Kollege die Anfrage inzwischen geaendert, ueberschrieb der
**Ordner-Klick seine Positionen** mit dem alten Stand - lautlos, denn der
Aufruf endete auf `catch {}`.

Dafuer gibt es jetzt `PATCH /sales-inquiries/{id}/folder`. Die Einkaufsanfrage
schickte schon vorher nur das eine Feld; dort fehlte nur die Fehlermeldung.

Integrationstest: der Kern ist, dass eine parallele Aenderung erhalten bleibt.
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


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def anfrage(session):
    suffix = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-LOST-{suffix}", "company": f"LOSTUPDATE GmbH {suffix}",
        "first_name": "Lost", "last_name": "Update",
    })
    assert kunde.status_code == 200, kunde.text
    kunde = kunde.json()

    r = session.post(f"{BASE_URL}/api/sales-inquiries", timeout=TIMEOUT, json={
        "customer_id": kunde["id"],
        "items": [{"position_number": 1, "article_id": f"art-{suffix}",
                   "article_name": "LOSTUPDATE_Artikel",
                   "quantity": 1000, "width": 100, "length": 200}],
    })
    assert r.status_code in (200, 201), r.text
    inquiry = r.json()

    ordner = session.post(f"{BASE_URL}/api/sales-folders", timeout=TIMEOUT,
                          json={"name": f"Ordner_{suffix}"})
    assert ordner.status_code in (200, 201), ordner.text

    yield {"inquiry": inquiry, "ordner": ordner.json(), "kunde": kunde}

    session.delete(f"{BASE_URL}/api/sales-inquiries/{inquiry['id']}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/sales-folders/{ordner.json()['id']}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)


def _laden(session, inquiry_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_ordner_wird_gesetzt(session, anfrage):
    r = session.patch(
        f"{BASE_URL}/api/sales-inquiries/{anfrage['inquiry']['id']}/folder",
        json={"folder_id": anfrage["ordner"]["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    aktuell = _laden(session, anfrage["inquiry"]["id"])
    assert aktuell["folder_id"] == anfrage["ordner"]["id"]
    assert aktuell["folder_name"] == anfrage["ordner"]["name"]


def test_parallele_aenderung_ueberlebt_den_ordner_klick(session, anfrage):
    """Der Kern des Befunds.

    Der Klick kommt mit einem **veralteten** Stand im Kopf - genau so, wie die
    Oberflaeche ihn im Cache haelt.
    """
    inquiry_id = anfrage["inquiry"]["id"]
    veraltet = _laden(session, inquiry_id)          # der Stand im Browser-Cache

    # Der Kollege aendert die Anfrage.
    geaendert = dict(veraltet)
    geaendert["items"] = [dict(veraltet["items"][0], quantity=99999,
                               article_name="Vom Kollegen geaendert")]
    r = session.put(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}",
                    json=geaendert, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    # Jetzt der Ordner-Klick mit dem alten Stand.
    r = session.patch(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}/folder",
                      json={"folder_id": anfrage["ordner"]["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    danach = _laden(session, inquiry_id)
    assert danach["folder_id"] == anfrage["ordner"]["id"]
    assert danach["items"][0]["quantity"] == 99999, (
        "die Aenderung des Kollegen wurde vom Ordner-Klick ueberschrieben")
    assert danach["items"][0]["article_name"] == "Vom Kollegen geaendert"


def test_ordner_entfernen_geht(session, anfrage):
    inquiry_id = anfrage["inquiry"]["id"]
    session.patch(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}/folder",
                  json={"folder_id": anfrage["ordner"]["id"]}, timeout=TIMEOUT)
    r = session.patch(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}/folder",
                      json={"folder_id": None}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert not _laden(session, inquiry_id).get("folder_id")


def test_fremder_ordner_wird_abgelehnt(session, anfrage):
    """Auch der neue Weg prueft die Sichtbarkeit (AUDIT.md #30)."""
    r = session.patch(f"{BASE_URL}/api/sales-inquiries/{anfrage['inquiry']['id']}/folder",
                      json={"folder_id": "gibt-es-nicht"}, timeout=TIMEOUT)
    assert r.status_code == 404, r.text


def test_unbekannte_anfrage_bleibt_404(session):
    r = session.patch(f"{BASE_URL}/api/sales-inquiries/gibt-es-nicht/folder",
                      json={"folder_id": None}, timeout=TIMEOUT)
    assert r.status_code == 404, r.text


def test_keine_stummen_catches_mehr_an_den_gemeldeten_stellen():
    """Die acht Stellen aus dem Befund."""
    from pathlib import Path

    frontend = Path(__file__).resolve().parents[2] / "frontend" / "src"
    stumm = []
    for datei in frontend.rglob("*.js"):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if "catch {}" in zeile or "catch { }" in zeile:
                stumm.append(f"{datei.name}:{nr}")
    assert not stumm, "stummer catch: " + ", ".join(stumm)
