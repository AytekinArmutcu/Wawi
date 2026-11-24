"""
Die Lieferantenliste meldet ihre Kappung (seit 2026-11-24, CLAUDE.md 5.10).

`GET /suppliers` las vorher `to_list(1000)` ohne jeden Hinweis: ab dem
1.001. Lieferanten fehlten die aeltesten in jeder Auswahl, und niemand sah
es. Jetzt wie die Kundenliste: `skip`/`limit` (Vorgabe `STANDARD_LISTE`,
hoechstens `MAX_LISTE`), `X-Total-Count` immer, `X-Truncated` bei Kappung.
Ein unlesbarer Lieferant faellt heraus und steht in `X-Unreadable-Count`,
statt die Liste mitzureissen.
"""
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _testdaten import BASE_URL, TIMEOUT, Testdaten, direkt_entfernen, sitzung  # noqa: E402

pytestmark = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

MARKE = f"TEST_LIEFKAPPUNG_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()
    direkt_entfernen("suppliers", filter_={"name": {"$regex": MARKE}})


def test_kappung_wird_gemeldet(daten):
    erster, zweiter = daten.lieferant(), daten.lieferant()

    r = daten.s.get(f"{BASE_URL}/api/suppliers", params={"limit": 1}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    gesamt = int(r.headers["X-Total-Count"])
    assert gesamt >= 2
    assert r.headers.get("X-Truncated") == "true"
    # Neueste zuerst - wie bisher.
    assert r.json()[0]["id"] == zweiter["id"]

    r = daten.s.get(f"{BASE_URL}/api/suppliers", params={"limit": 1, "skip": 1},
                    timeout=TIMEOUT)
    assert r.json()[0]["id"] == erster["id"]

    r = daten.s.get(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT)
    assert r.headers["X-Total-Count"] == str(gesamt)
    assert "X-Truncated" not in r.headers
    assert {erster["id"], zweiter["id"]} <= {l["id"] for l in r.json()}


def test_grenzen_werden_eingehalten(daten):
    daten.lieferant()
    r = daten.s.get(f"{BASE_URL}/api/suppliers", params={"limit": -3, "skip": -5},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    r = daten.s.get(f"{BASE_URL}/api/suppliers", params={"limit": 10 ** 9},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "X-Truncated" not in r.headers


@pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")
def test_unlesbarer_lieferant_reisst_die_liste_nicht_mit(daten):
    from pymongo import MongoClient

    gut = daten.lieferant()
    jetzt = datetime.now(timezone.utc)
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    try:
        client[os.environ.get("DB_NAME", "business_central")].suppliers.insert_one({
            "id": str(uuid.uuid4()), "supplier_number": f"L-{MARKE}",
            "name": f"{MARKE} kaputt", "payment_terms": "irgendwann",
            "geloescht_am": None, "created_at": jetzt, "updated_at": jetzt})
    finally:
        client.close()

    r = daten.s.get(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert gut["id"] in {l["id"] for l in r.json()}
    assert int(r.headers.get("X-Unreadable-Count", "0")) >= 1
    assert f"L-{MARKE}" in r.headers.get("X-Unreadable", "")
