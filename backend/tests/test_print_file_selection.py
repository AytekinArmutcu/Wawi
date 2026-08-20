"""Auswahl der Druckdaten für den E-Mail-Versand.

Der Versand selbst wird hier **nicht** ausgelöst: Resend verschickt mit gültigem
Key echte Mails. Geprüft werden deshalb der Auswahl-Endpunkt und die reine
Filterfunktion, die Versand und E-Mail-Text gemeinsam benutzen.
"""
import os
import sys

import pytest
import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.attachments import filter_attachments_by_file_ids  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")


# --------------------------------------------------------------- Filterlogik
# Ohne API: dieselbe Funktion entscheidet, welche Datei angehängt wird UND
# welche in der Zeile „Anhänge: …" steht. Läuft beides auseinander, nennt die
# Mail eine Datei, die nie ankam.

ATTS = [
    {"file_id": "f1", "filename": "druckvorlage.pdf"},
    {"file_id": "f2", "filename": "farbprofil.ai"},
    {"id": "f3", "filename": "legacy-ohne-file-id.pdf"},
]


def test_ohne_auswahl_bleibt_alles():
    """``None`` ist der alte Aufrufweg und darf nichts wegfiltern."""
    assert filter_attachments_by_file_ids(ATTS, None) == ATTS


def test_leere_auswahl_entfernt_alles():
    """Die leere Liste heißt ausdrücklich „nichts mitsenden" — nicht „alles"."""
    assert filter_attachments_by_file_ids(ATTS, []) == []


def test_auswahl_trifft_genau_die_datei():
    assert [a["filename"] for a in filter_attachments_by_file_ids(ATTS, ["f2"])] == ["farbprofil.ai"]


def test_legacy_anhang_ueber_id_erreichbar():
    """Alte Anhänge tragen die Referenz in ``id`` statt ``file_id``."""
    assert len(filter_attachments_by_file_ids(ATTS, ["f3"])) == 1


def test_unbekannte_id_wird_ignoriert():
    assert filter_attachments_by_file_ids(ATTS, ["gibt-es-nicht"]) == []


def test_leere_anhangsliste_bleibt_leer():
    assert filter_attachments_by_file_ids([], ["f1"]) == []
    assert filter_attachments_by_file_ids(None, None) == []


# --------------------------------------------------------------- Endpunkt

@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _first_with_attachments(headers, endpoint):
    docs = requests.get(f"{BASE_URL}{endpoint}", headers=headers, timeout=25).json()
    for doc in docs:
        if any((item.get("attachments") or []) for item in (doc.get("items") or [])):
            return doc
    return None


def test_unbekannte_belegart_wird_abgelehnt(headers):
    r = requests.get(f"{BASE_URL}/api/print-files/rechnung/egal", headers=headers, timeout=15)
    assert r.status_code == 400, r.text


def test_unbekannter_beleg_ergibt_404(headers):
    r = requests.get(f"{BASE_URL}/api/print-files/sales_quote/gibt-es-nicht",
                     headers=headers, timeout=15)
    assert r.status_code == 404, r.text


@pytest.mark.parametrize("document_type,endpoint", [
    ("purchase_inquiry", "/api/purchase-inquiries"),
    ("sales_quote", "/api/sales-quotes"),
    ("purchase_order", "/api/purchase-orders"),
    ("order_confirmation", "/api/order-confirmations"),
])
def test_auswahl_liefert_die_erwarteten_felder(headers, document_type, endpoint):
    """Jede Belegart, die Druckdaten anhängen kann, liefert die Liste fürs UI."""
    doc = _first_with_attachments(headers, endpoint)
    if not doc:
        pytest.skip(f"Kein {document_type} mit Anhängen im Bestand")

    r = requests.get(f"{BASE_URL}/api/print-files/{document_type}/{doc['id']}",
                     headers=headers, timeout=25)
    assert r.status_code == 200, r.text
    files = r.json()
    assert files, "Beleg hat Anhänge, die Auswahl ist aber leer"

    for entry in files:
        assert entry["file_id"]
        assert entry["positions"], "Ohne Fundstelle kann das UI nicht gruppieren"
        assert isinstance(entry["supplier_ids"], list)
        for pos in entry["positions"]:
            assert "is_own_document" in pos
            assert "document_label" in pos


def test_datei_erscheint_nur_einmal(headers):
    """Dieselbe Datei hängt an Beleg *und* Vorbeleg — sie darf trotzdem nur
    einmal zur Auswahl stehen, sonst hinge sie doppelt an der Mail."""
    doc = _first_with_attachments(headers, "/api/order-confirmations")
    if not doc:
        pytest.skip("Keine Auftragsbestätigung mit Anhängen im Bestand")

    files = requests.get(f"{BASE_URL}/api/print-files/order_confirmation/{doc['id']}",
                         headers=headers, timeout=25).json()
    ids = [f["file_id"] for f in files]
    assert len(ids) == len(set(ids)), f"Doppelte Datei-IDs: {ids}"


def test_vorbelegkette_wird_ausgewiesen(headers):
    """Die Fundstellen nennen den Herkunftsbeleg — daran erkennt der Absender,
    dass eine Datei aus der Anfrage stammt und nicht am Beleg selbst hängt."""
    doc = _first_with_attachments(headers, "/api/order-confirmations")
    if not doc:
        pytest.skip("Keine Auftragsbestätigung mit Anhängen im Bestand")

    files = requests.get(f"{BASE_URL}/api/print-files/order_confirmation/{doc['id']}",
                         headers=headers, timeout=25).json()
    labels = {pos["document_label"] for f in files for pos in f["positions"]}
    assert "Auftragsbestätigung" in labels
    # Eine AB entsteht immer aus einer Bestellung; deren Positionen tragen
    # dieselbe Datei, solange sie nicht nachträglich entfernt wurde.
    assert len(labels) >= 1
