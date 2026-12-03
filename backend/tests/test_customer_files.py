"""
Integrationstests für die zentrale Kundendatei-Ablage (`customer_files`).

Deckt ab:
* Upload inkl. Anzeigename, Validierung (Kunde, Größe, Dateityp)
* Download mit kurzlebigem ``?token=`` (AUDIT.md #9) inkl. RFC-5987-Header
* Drucksachen-Liste: Fundstellen, Suche, Belegart-Filter
* Konvertierung VA -> Angebot: eine Datei, zwei Fundstellen
* Regression: ``PUT /purchase-orders`` darf mit Referenz-Anhängen keinen 422er
  werfen (``Attachment.file_data`` musste dafür optional werden)
* Löschschutz: 409 solange eine Fundstelle existiert

Benötigt ein laufendes Backend (``REACT_APP_BACKEND_URL``) und eine DB.
Alle angelegten Datensätze werden am Ende über ihre IDs wieder entfernt.
"""
import base64
import os
import uuid

import pytest
import requests

from _testdaten import nach_409_direkt

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 30

PDF_BYTES = b"%PDF-1.4\n% Testdatei fuer customer_files\n%%EOF\n"
PDF_B64 = base64.b64encode(PDF_BYTES).decode()


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    body = r.json()
    s.headers.update({"Authorization": f"Bearer {body['access_token']}"})
    s.jwt = body["access_token"]
    return s


@pytest.fixture(scope="module")
def customer(session):
    tag = uuid.uuid4().hex[:8]
    r = session.post(f"{BASE_URL}/api/customers", json={
        "company": f"Dateitest GmbH {tag}",
        "first_name": "Test", "last_name": "Kunde",
        "customer_type": "kunde",
    }, timeout=TIMEOUT)
    assert r.status_code in (200, 201), f"Kunde anlegen fehlgeschlagen: {r.text}"
    doc = r.json()
    yield doc
    session.delete(f"{BASE_URL}/api/customers/{doc['id']}", timeout=TIMEOUT)


@pytest.fixture
def cleanup(session):
    """Sammelt (Pfad, ID)-Paare und räumt sie am Testende ab."""
    created = []
    yield created
    for path, obj_id in reversed(created):
        try:
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{path}/{obj_id}", timeout=TIMEOUT), f"/api/{path}/{obj_id}")
        except requests.RequestException:
            pass


def upload_file(session, customer_id, *, filename="Druckdaten.pdf", display_name=None, data=PDF_B64):
    payload = {
        "customer_id": customer_id,
        "filename": filename,
        "file_type": "application/pdf",
        "file_size": len(base64.b64decode(data)) if data else 0,
        "file_data": data,
    }
    if display_name is not None:
        payload["display_name"] = display_name
    return session.post(f"{BASE_URL}/api/customer-files", json=payload, timeout=TIMEOUT)


def make_inquiry(session, customer_id, attachment_ref, *, article_name="Testbeutel"):
    return session.post(f"{BASE_URL}/api/sales-inquiries", json={
        "customer_id": customer_id,
        "items": [{
            "position_number": 1,
            "article_id": "test-article",
            "article_name": article_name,
            "quantity": 1000,
            "attachments": [attachment_ref],
        }],
    }, timeout=TIMEOUT)


def ref_from(meta):
    """Referenz-Attachment aus der Upload-Antwort — so schickt es das Frontend."""
    return {
        "id": str(uuid.uuid4()),
        "file_id": meta["id"],
        "display_name": meta["display_name"],
        "filename": meta["filename"],
        "file_type": meta["file_type"],
        "file_size": meta["file_size"],
    }


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

def test_upload_returns_metadata_with_display_name(session, customer, cleanup):
    r = upload_file(session, customer["id"], display_name="Logo 2026")
    assert r.status_code == 200, r.text
    body = r.json()
    cleanup.append(("customer-files", body["id"]))

    assert body["display_name"] == "Logo 2026"
    assert body["filename"] == "Druckdaten.pdf"
    assert body["file_size"] == len(PDF_BYTES)
    assert body["customer_id"] == customer["id"]
    assert "file_data" not in body, "Base64 darf nicht in der Metadaten-Antwort stehen"


def test_upload_without_display_name_uses_filename_stem(session, customer, cleanup):
    r = upload_file(session, customer["id"], filename="Zeichnung Rev2.pdf",
                    data=base64.b64encode(PDF_BYTES + b"x").decode())
    assert r.status_code == 200, r.text
    body = r.json()
    cleanup.append(("customer-files", body["id"]))
    assert body["display_name"] == "Zeichnung Rev2"


def test_upload_rejects_unknown_customer(session):
    r = upload_file(session, "gibt-es-nicht")
    assert r.status_code == 404, r.text


def test_upload_rejects_disallowed_extension(session, customer):
    r = upload_file(session, customer["id"], filename="malware.exe")
    assert r.status_code == 400, r.text


def test_upload_rejects_oversized_file(session, customer):
    oversized = base64.b64encode(b"\0" * (11 * 1024 * 1024)).decode()
    r = upload_file(session, customer["id"], filename="gross.pdf", data=oversized)
    assert r.status_code == 413, r.text


def test_upload_deduplicates_identical_content(session, customer, cleanup):
    payload = base64.b64encode(b"%PDF-1.4 dedupe-probe").decode()
    first = upload_file(session, customer["id"], filename="a.pdf", data=payload).json()
    second = upload_file(session, customer["id"], filename="b.pdf", data=payload).json()
    cleanup.append(("customer-files", first["id"]))
    assert first["id"] == second["id"], "Gleicher Inhalt beim gleichen Kunden -> ein Dokument"


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

def download_token(session, pfad: str) -> str:
    """Kurzlebiges, pfadgebundenes Token holen (AUDIT.md #9).

    Bis 2026-09-09 hing hier das Anmelde-Token als `?token=` an der URL. Der
    Weg ist geschlossen: als Query-Parameter nimmt `get_current_user` nur noch
    ein Download-Token.
    """
    r = session.post(f"{BASE_URL}/api/auth/download-token", json={"path": pfad}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def test_download_returns_original_bytes_with_token_query(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Logo 2026").json()
    cleanup.append(("customer-files", meta["id"]))

    # Bewusst ohne Authorization-Header: der Download läuft über window.open,
    # das keinen Header setzen kann.
    pfad = f"/api/customer-files/{meta['id']}/download"
    r = requests.get(
        f"{BASE_URL}{pfad}",
        params={"token": download_token(session, pfad)}, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.content == PDF_BYTES
    assert r.headers["Content-Type"].startswith("application/pdf")
    # PDF wird im neuen Tab angezeigt, nicht heruntergeladen.
    assert r.headers["Content-Disposition"].startswith("inline;")


def test_download_without_browser_view_stays_attachment(session, customer, cleanup):
    """Was der Browser nicht anzeigt (hier ein ZIP), bleibt ein Download."""
    zip_bytes = b"PK\x03\x04" + b"zip-probe" + uuid.uuid4().hex.encode()
    meta = upload_file(session, customer["id"], filename="Druckdaten.zip",
                       data=base64.b64encode(zip_bytes).decode())
    assert meta.status_code == 200, meta.text
    meta = meta.json()
    cleanup.append(("customer-files", meta["id"]))

    pfad = f"/api/customer-files/{meta['id']}/download"
    r = requests.get(
        f"{BASE_URL}{pfad}",
        params={"token": download_token(session, pfad)}, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.content == zip_bytes
    assert r.headers["Content-Type"].startswith("application/octet-stream")
    assert r.headers["Content-Disposition"].startswith("attachment;")


def test_download_without_token_is_unauthorized(session, customer, cleanup):
    meta = upload_file(session, customer["id"],
                       data=base64.b64encode(b"%PDF ohne-token").decode()).json()
    cleanup.append(("customer-files", meta["id"]))
    r = requests.get(f"{BASE_URL}/api/customer-files/{meta['id']}/download", timeout=TIMEOUT)
    assert r.status_code in (401, 403), r.status_code


def test_download_header_encodes_umlauts(session, customer, cleanup):
    meta = upload_file(session, customer["id"], filename="Zeichnung Größe.pdf",
                       data=base64.b64encode(b"%PDF umlaut").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    pfad = f"/api/customer-files/{meta['id']}/download"
    r = requests.get(
        f"{BASE_URL}{pfad}",
        params={"token": download_token(session, pfad)}, timeout=TIMEOUT,
    )
    assert r.status_code == 200
    assert "filename*=UTF-8''" in r.headers["Content-Disposition"]


def test_download_of_unknown_file_is_404(session):
    pfad = "/api/customer-files/gibt-es-nicht/download"
    r = requests.get(f"{BASE_URL}{pfad}",
                     params={"token": download_token(session, pfad)}, timeout=TIMEOUT)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Drucksachen-Liste
# ---------------------------------------------------------------------------

def test_file_appears_with_usage_after_inquiry_save(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Druckvorlage",
                       data=base64.b64encode(b"%PDF usage-probe").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    inquiry = make_inquiry(session, customer["id"], ref_from(meta)).json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    r = session.get(f"{BASE_URL}/api/customers/{customer['id']}/files", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    entry = next(f for f in r.json()["files"] if f["id"] == meta["id"])
    assert entry["usage_count"] == 1
    usage = entry["usages"][0]
    assert usage["document_type"] == "sales_inquiry"
    assert usage["document_number"] == inquiry["inquiry_number"]
    assert usage["position_number"] == 1


def test_inquiry_list_no_longer_carries_base64(session, customer, cleanup):
    """Der eigentliche Grund für die Umstellung: Belege bleiben schlank."""
    meta = upload_file(session, customer["id"],
                       data=base64.b64encode(b"%PDF slim-probe").decode()).json()
    cleanup.append(("customer-files", meta["id"]))
    inquiry = make_inquiry(session, customer["id"], ref_from(meta)).json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    stored = session.get(f"{BASE_URL}/api/sales-inquiries/{inquiry['id']}", timeout=TIMEOUT).json()
    att = stored["items"][0]["attachments"][0]
    assert att["file_id"] == meta["id"]
    assert not att.get("file_data")


def test_conversion_yields_one_file_with_two_usages(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Konvertierungsprobe",
                       data=base64.b64encode(b"%PDF convert-probe").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    inquiry = make_inquiry(session, customer["id"], ref_from(meta)).json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    conv = session.post(f"{BASE_URL}/api/sales-inquiries/{inquiry['id']}/convert-to-quote",
                        json={}, timeout=TIMEOUT)
    assert conv.status_code == 200, conv.text
    quote = conv.json()
    quote_id = quote.get("id") or quote.get("quote", {}).get("id")
    cleanup.append(("sales-quotes", quote_id))

    r = session.get(f"{BASE_URL}/api/customers/{customer['id']}/files", timeout=TIMEOUT)
    matches = [f for f in r.json()["files"] if f["id"] == meta["id"]]
    assert len(matches) == 1, "Die Datei darf nur EINMAL in der Liste stehen"
    types = {u["document_type"] for u in matches[0]["usages"]}
    assert types == {"sales_inquiry", "sales_quote"}


def test_search_matches_document_number_and_filters_by_type(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Suchprobe",
                       data=base64.b64encode(b"%PDF search-probe").decode()).json()
    cleanup.append(("customer-files", meta["id"]))
    inquiry = make_inquiry(session, customer["id"], ref_from(meta)).json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    base = f"{BASE_URL}/api/customers/{customer['id']}/files"

    hit = session.get(base, params={"q": inquiry["inquiry_number"]}, timeout=TIMEOUT).json()
    assert any(f["id"] == meta["id"] for f in hit["files"])

    by_name = session.get(base, params={"q": "suchprobe"}, timeout=TIMEOUT).json()
    assert any(f["id"] == meta["id"] for f in by_name["files"])

    wrong_type = session.get(base, params={"document_type": "purchase_order"}, timeout=TIMEOUT).json()
    assert not any(f["id"] == meta["id"] for f in wrong_type["files"])

    right_type = session.get(base, params={"document_type": "sales_inquiry"}, timeout=TIMEOUT).json()
    assert any(f["id"] == meta["id"] for f in right_type["files"])


def test_unused_filter_finds_file_without_document(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Ohne Beleg",
                       data=base64.b64encode(b"%PDF unused-probe").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    r = session.get(f"{BASE_URL}/api/customers/{customer['id']}/files",
                    params={"document_type": "unused"}, timeout=TIMEOUT).json()
    assert any(f["id"] == meta["id"] for f in r["files"])


# ---------------------------------------------------------------------------
# Adoption von Legacy-Anhängen
# ---------------------------------------------------------------------------

def test_inline_attachment_is_adopted_on_save(session, customer, cleanup):
    """Alte Clients schicken Base64 inline — das muss serverseitig umgeschrieben werden."""
    inline = base64.b64encode(b"%PDF legacy-inline").decode()
    r = session.post(f"{BASE_URL}/api/sales-inquiries", json={
        "customer_id": customer["id"],
        "items": [{
            "position_number": 1, "article_id": "test-article", "article_name": "Legacy",
            "quantity": 500,
            "attachments": [{
                "filename": "Alt.pdf", "file_type": "application/pdf",
                "file_size": len(base64.b64decode(inline)), "file_data": inline,
            }],
        }],
    }, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    inquiry = r.json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    stored = session.get(f"{BASE_URL}/api/sales-inquiries/{inquiry['id']}", timeout=TIMEOUT).json()
    att = stored["items"][0]["attachments"][0]
    assert att["file_id"], "Inline-Anhang wurde nicht adoptiert"
    assert not att.get("file_data")
    cleanup.append(("customer-files", att["file_id"]))

    listing = session.get(f"{BASE_URL}/api/customers/{customer['id']}/files", timeout=TIMEOUT).json()
    assert any(f["id"] == att["file_id"] for f in listing["files"])


# ---------------------------------------------------------------------------
# Kopie zu einem anderen Kunden (RPT-Import aus fremder Bestellung)
# ---------------------------------------------------------------------------

def test_copy_to_same_customer_returns_the_same_file(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Selber Kunde",
                       data=base64.b64encode(b"%PDF copy-same").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    r = session.post(f"{BASE_URL}/api/customer-files/{meta['id']}/copy",
                     json={"customer_id": customer["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == meta["id"], "Gleicher Kunde darf kein Duplikat erzeugen"


def test_copy_to_other_customer_creates_own_entry(session, customer, cleanup):
    """Beim RPT-Import aus der Bestellung eines anderen Kunden muss die Datei
    auch beim Zielkunden hinterlegt sein — sonst fehlt sie in dessen Drucksachen."""
    tag = uuid.uuid4().hex[:8]
    other = session.post(f"{BASE_URL}/api/customers", json={
        "company": f"Zielkunde {tag}", "first_name": "Z", "last_name": "K",
        "customer_type": "kunde"}, timeout=TIMEOUT).json()
    cleanup.append(("customers", other["id"]))

    meta = upload_file(session, customer["id"], display_name="Druckvorlage A",
                       data=base64.b64encode(b"%PDF copy-cross").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    r = session.post(f"{BASE_URL}/api/customer-files/{meta['id']}/copy",
                     json={"customer_id": other["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    copy = r.json()
    cleanup.append(("customer-files", copy["id"]))

    assert copy["id"] != meta["id"]
    assert copy["customer_id"] == other["id"]
    assert copy["display_name"] == "Druckvorlage A"

    # Beim Zielkunden auffindbar
    listing = session.get(f"{BASE_URL}/api/customers/{other['id']}/files", timeout=TIMEOUT).json()
    assert any(f["id"] == copy["id"] for f in listing["files"])

    # Zweiter Aufruf dedupliziert über den Inhalts-Hash
    again = session.post(f"{BASE_URL}/api/customer-files/{meta['id']}/copy",
                         json={"customer_id": other["id"]}, timeout=TIMEOUT).json()
    assert again["id"] == copy["id"], "Wiederholtes Kopieren darf nicht duplizieren"


def test_copy_rejects_unknown_target_and_missing_id(session, customer, cleanup):
    meta = upload_file(session, customer["id"],
                       data=base64.b64encode(b"%PDF copy-invalid").decode()).json()
    cleanup.append(("customer-files", meta["id"]))

    r404 = session.post(f"{BASE_URL}/api/customer-files/{meta['id']}/copy",
                        json={"customer_id": "gibt-es-nicht"}, timeout=TIMEOUT)
    assert r404.status_code == 404

    r400 = session.post(f"{BASE_URL}/api/customer-files/{meta['id']}/copy",
                        json={}, timeout=TIMEOUT)
    assert r400.status_code == 400


# ---------------------------------------------------------------------------
# Löschschutz
# ---------------------------------------------------------------------------

def test_delete_is_blocked_while_referenced_and_works_afterwards(session, customer, cleanup):
    meta = upload_file(session, customer["id"], display_name="Loeschprobe",
                       data=base64.b64encode(b"%PDF delete-probe").decode()).json()
    inquiry = make_inquiry(session, customer["id"], ref_from(meta)).json()
    cleanup.append(("sales-inquiries", inquiry["id"]))

    blocked = session.delete(f"{BASE_URL}/api/customer-files/{meta['id']}", timeout=TIMEOUT)
    assert blocked.status_code == 409, blocked.text
    assert inquiry["inquiry_number"] in blocked.json()["detail"]

    # Referenz entfernen -> Datei bleibt beim Kunden, ist aber löschbar
    session.delete(f"{BASE_URL}/api/sales-inquiries/{inquiry['id']}", timeout=TIMEOUT)
    still_there = session.get(f"{BASE_URL}/api/customers/{customer['id']}/files", timeout=TIMEOUT).json()
    assert any(f["id"] == meta["id"] for f in still_there["files"]), \
        "Datei muss beim Kunden hinterlegt bleiben, auch wenn der Beleg weg ist"

    ok = session.delete(f"{BASE_URL}/api/customer-files/{meta['id']}", timeout=TIMEOUT)
    assert ok.status_code == 200, ok.text


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
