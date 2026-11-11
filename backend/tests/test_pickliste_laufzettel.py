"""
Laufzettel-Knopf in der Pickliste (2026-11-11, CLAUDE.md 5.13).

Vorher oeffnete der Knopf `/running-sheets/{id}/pdf` bzw.
`/running-sheets/by-quote/{quote_id}/pdf` aus `routes/sales.py`:
- ohne Laufzettel zum Angebot zeigte der neue Tab rohes JSON
  ("Running sheet not found for this quote");
- wer nur Logistik darf, bekam im Tab ein 403 (Modul `sales`), auch wenn der
  Laufzettel existierte.

Jetzt:
- `GET /packing-items` traegt je Position `has_running_sheet`, beim Lesen
  abgeleitet (zuerst ueber das Angebot, sonst ueber eine noch vorhandene
  `running_sheet_id`); ein spaeter angelegter Laufzettel zaehlt sofort.
- `GET /packing-items/{id}/running-sheet/pdf` im Logistik-Router, dieselbe
  Regel, dasselbe PDF wie im Verkauf, sonst 404 mit deutschem Text.
"""
import asyncio
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, Testdaten, sitzung  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
PASSWORT = "Laufzettel-" + uuid.uuid4().hex[:10]
TIMEOUT = 60


# ---------------------------------------------------------------------------
# Teil 1: die Regel, ohne Datenbank
# ---------------------------------------------------------------------------

class _Cursor:
    def __init__(self, docs):
        self.docs = docs

    async def to_list(self, _n):
        return self.docs


class _Sammlung:
    def __init__(self, docs):
        self.docs = docs
        self.aufrufe = 0

    def find(self, filter_, _projektion=None):
        self.aufrufe += 1
        ((feld, bedingung),) = filter_.items()
        werte = set(bedingung["$in"])
        return _Cursor([dict(d) for d in self.docs if d.get(feld) in werte])


class _Db:
    def __init__(self, docs):
        self.running_sheets = _Sammlung(docs)


def test_regel_angebot_vor_kopierter_id():
    from routes.helpers.laufzettel import laufzettel_der_position, laufzettel_der_positionen

    db = _Db([{"id": "rs-angebot", "quote_id": "q1"}, {"id": "rs-alt", "quote_id": "q-alt"}])
    positionen = [
        {"id": "a", "quote_id": "q1", "running_sheet_id": "rs-alt"},  # Angebot gewinnt
        {"id": "b", "quote_id": "q-ohne"},                          # kein Laufzettel
        {"id": "c", "running_sheet_id": "rs-alt"},                   # nur die ID
        {"id": "d", "running_sheet_id": "rs-geloescht"},             # ID ins Leere
        {"id": "e"},                                                 # kein Vorgang
        {"id": "f", "quote_id": "q-ohne", "running_sheet_id": "rs-alt"},  # Rueckfall
    ]
    kennzeichen = asyncio.run(laufzettel_der_positionen(db, positionen))
    assert kennzeichen == {"a": True, "b": False, "c": True, "d": False, "e": False, "f": True}
    assert db.running_sheets.aufrufe == 2  # zwei Zugriffe fuer alle, nicht je Position

    assert asyncio.run(laufzettel_der_position(db, positionen[0]))["id"] == "rs-angebot"
    assert asyncio.run(laufzettel_der_position(db, positionen[5]))["id"] == "rs-alt"
    assert asyncio.run(laufzettel_der_position(db, positionen[1])) is None
    assert asyncio.run(laufzettel_der_position(db, None)) is None


def test_abruf_im_logistik_router_ueber_den_gemeinsamen_weg():
    """Sucher: der Abruf liegt in `logistics.py`, nutzt dieselbe Regel wie das
    Kennzeichen und dasselbe HTML wie der Verkauf, `inline`."""
    quelle = (BACKEND / "routes" / "logistics.py").read_text(encoding="utf-8")
    start = quelle.index('"/packing-items/{item_id}/running-sheet/pdf"')
    rumpf = quelle[start:quelle.index("\n\n\n", start)]
    assert "laufzettel_der_position(db, position)" in rumpf
    assert "await laufzettel_pdf_html(db, sheet)" in rumpf
    assert "inline_pdf(" in rumpf and "laufzettel_dateiname(sheet)" in rumpf
    assert "laufzettel_der_positionen(db, items)" in quelle
    # Kein zweites Layout und kein Import quer aus dem Verkaufsrouter.
    assert "from .sales" not in quelle and "generate_running_sheet_html" not in quelle


# ---------------------------------------------------------------------------
# Teil 2: durch die API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_PicklisteLZ")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def admin():
    s = sitzung()
    angelegt = []
    yield s, angelegt
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)


def _mitarbeiter(admin, rechte: dict) -> requests.Session:
    s, angelegt = admin
    email = f"pickliste-lz-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Pickliste", "last_name": "Laufzettel", "permissions": rechte,
    })
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    m.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return m


@pytest.fixture(scope="module")
def nur_logistik(admin):
    return _mitarbeiter(admin, {"can_view_logistics": True, "can_view_sales": False})


@pytest.fixture(scope="module")
def ohne_logistik(admin):
    return _mitarbeiter(admin, {"can_view_sales": True, "can_view_logistics": False})


@pytest.fixture(scope="module")
def vorgaenge(daten):
    """Ein Vorgang mit Laufzettel, einer ohne."""
    mit = daten.lieferkette(laufzettel={"customer_reference": "LZ-Pickliste"})
    ohne = daten.lieferkette()
    return {"mit": mit, "ohne": ohne}


def _positionen(s, vorgang) -> list:
    r = s.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ids = {p["id"] for p in vorgang["verpackung"]}
    gefunden = [p for p in r.json() if p["id"] in ids]
    assert len(gefunden) == len(ids), "Positionen nicht in der Liste"
    return gefunden


def _pdf(s, position_id):
    return s.get(f"{BASE_URL}/api/packing-items/{position_id}/running-sheet/pdf", timeout=TIMEOUT)


@braucht_api
def test_kennzeichen_mit_und_ohne_laufzettel(daten, vorgaenge):
    assert all(p["has_running_sheet"] is True for p in _positionen(daten.s, vorgaenge["mit"]))
    assert all(p["has_running_sheet"] is False for p in _positionen(daten.s, vorgaenge["ohne"]))


@braucht_api
def test_abruf_mit_laufzettel_liefert_das_pdf(daten, vorgaenge):
    position = vorgaenge["mit"]["verpackung"][0]
    r = _pdf(daten.s, position["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    assert r.headers["content-disposition"].startswith("inline")
    assert "Laufzettel_" in r.headers["content-disposition"]
    assert r.content[:5] == b"%PDF-"


@braucht_api
def test_abruf_ohne_laufzettel_ist_404_auf_deutsch(daten, vorgaenge):
    r = _pdf(daten.s, vorgaenge["ohne"]["verpackung"][0]["id"])
    assert r.status_code == 404, r.text
    assert r.json()["detail"] == "Zu dieser Position gibt es keinen Laufzettel."

    r = _pdf(daten.s, "gibt-es-nicht-" + uuid.uuid4().hex)
    assert r.status_code == 404, r.text
    assert r.json()["detail"] == "Position nicht gefunden"


@braucht_api
def test_nur_logistik_bekommt_den_laufzettel(nur_logistik, vorgaenge):
    """Kein 403 mehr: der Abruf haengt am Modul `logistics`."""
    r = _pdf(nur_logistik, vorgaenge["mit"]["verpackung"][0]["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
    r = _pdf(nur_logistik, vorgaenge["ohne"]["verpackung"][0]["id"])
    assert r.status_code == 404, r.text
    # Gegenprobe: der Weg ueber den Verkauf bleibt fuer ihn zu.
    quote_id = vorgaenge["mit"]["angebot"]["id"]
    r = nur_logistik.get(f"{BASE_URL}/api/running-sheets/by-quote/{quote_id}/pdf", timeout=TIMEOUT)
    assert r.status_code == 403, r.text
    assert all("has_running_sheet" in p for p in _positionen(nur_logistik, vorgaenge["mit"]))


@braucht_api
def test_ohne_logistikrecht_403(ohne_logistik, vorgaenge):
    r = _pdf(ohne_logistik, vorgaenge["mit"]["verpackung"][0]["id"])
    assert r.status_code == 403, r.text


@braucht_api
def test_nachtraeglich_angelegter_laufzettel_zaehlt_sofort(daten):
    """Abgeleitet, nicht kopiert (5.13): die Position traegt keine
    `running_sheet_id`, der Laufzettel kommt nach dem Wareneingang."""
    vorgang = daten.lieferkette()
    positionen = _positionen(daten.s, vorgang)
    assert all(not p.get("running_sheet_id") for p in positionen)
    assert all(p["has_running_sheet"] is False for p in positionen)

    kunde = vorgang["kunde"]
    r = daten.s.post(f"{BASE_URL}/api/running-sheets", timeout=TIMEOUT, json={
        "quote_id": vorgang["angebot"]["id"],
        "customer_name": kunde.get("company") or kunde.get("last_name")})
    assert r.status_code == 200, r.text

    assert all(p["has_running_sheet"] is True for p in _positionen(daten.s, vorgang))
    r = _pdf(daten.s, positionen[0]["id"])
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/pdf")
