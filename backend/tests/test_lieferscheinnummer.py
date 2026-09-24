"""
Lieferscheinnummern kommen aus dem Zaehler (AUDIT.md #66).

Bis 2026-09-24 zog der Lieferschein seine Nummer als "hoechste vorhandene
+ 1" aus dem Bestand - als letzte Belegart. Zwei gleichzeitige Anlagen
bekamen dieselbe Nummer, und nach dem Loeschen des juengsten Lieferscheins
wurde seine Nummer erneut vergeben.

Integrationstest gegen die laufende API. Den Quelltext-Sucher enthaelt
`test_nummern_aus_dem_zaehler.py`.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_LS_{uuid.uuid4().hex[:8]}"

#: So viele Lieferscheine entstehen gleichzeitig. Beim Lesen-dann-Schreiben
#: kollidieren schon zwei; zehn machen es praktisch sicher.
GLEICHZEITIG = 10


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
    for nid in ids:
        session.delete(f"{BASE_URL}/api/delivery-notes/{nid}", timeout=TIMEOUT)


def _lieferschein(session) -> dict:
    r = session.post(f"{BASE_URL}/api/delivery-notes", timeout=TIMEOUT, json={
        "recipient_name": MARKE,
        "recipient_address": "Teststrasse 1",
        "recipient_zip": "12345",
        "recipient_city": "Teststadt",
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_gleichzeitige_anlage_vergibt_keine_nummer_doppelt(session, aufraeumen):
    def eine(_):
        s = requests.Session()
        s.headers.update(session.headers)
        return _lieferschein(s)

    with ThreadPoolExecutor(max_workers=GLEICHZEITIG) as pool:
        notes = list(pool.map(eine, range(GLEICHZEITIG)))
    aufraeumen.extend(n["id"] for n in notes)

    nummern = [n["delivery_note_number"] for n in notes]
    doppelt = sorted({n for n in nummern if nummern.count(n) > 1})
    assert not doppelt, f"doppelt vergeben: {doppelt}"


def test_geloeschte_nummer_wird_nicht_wiederverwendet(session, aufraeumen):
    """Der juengste Lieferschein wird geloescht - beim Maximum-Verfahren war
    seine Nummer danach wieder "die naechste"."""
    erster = _lieferschein(session)
    aufraeumen.append(erster["id"])
    juengster = _lieferschein(session)

    r = session.delete(f"{BASE_URL}/api/delivery-notes/{juengster['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    neuer = _lieferschein(session)
    aufraeumen.append(neuer["id"])
    assert neuer["delivery_note_number"] != juengster["delivery_note_number"], (
        f"{juengster['delivery_note_number']} wurde nach dem Loeschen erneut vergeben")


def test_format_bleibt(session, aufraeumen):
    """Praefix, Jahr und fuenf Stellen - wie aus den Geschaeftsregeln."""
    note = _lieferschein(session)
    aufraeumen.append(note["id"])
    praefix, jahr, lfd = note["delivery_note_number"].split("-")
    assert praefix == "LS" and len(jahr) == 4 and jahr.isdigit()
    assert len(lfd) == 5 and lfd.isdigit()
