"""Die Produktliste blaettert (seit 2026-11-25, CLAUDE.md §5.1a, §5.10).

Stammdaten -> Produkte lud `GET /articles`: alle Produkte samt allen Artikeln
(bei 1.000 Produkten mit 100.000 Artikeln 68 MB, 2-3 s). Sie blaettert jetzt
ueber `GET /articles/lookup` wie die Kundenliste. Der Lookup kennt dafuer,
ohne seine bisherigen Antworten zu aendern:

* `skip` (kleiner 0 gilt als 0); `X-Total-Count` bleibt die Zahl aller
  Treffer, `X-Truncated` steht, wenn hinter `skip + limit` noch etwas liegt;
* `beschreibung=true` - je Zeile zusaetzlich `description`;
* `aktiv=true|false` - nur aktive bzw. nur stillgelegte.

Die Reihenfolge ist stabil: Seiten ergeben zusammen alle Treffer, auch bei
gleichen Namen ohne Ueberlappung.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

MARKE = "TEST_Produktliste"
#: Die Zeile der Auswahl ohne Schalter (wie `test_produktauswahl.AUSWAHL_FELDER`).
AUSWAHL_FELDER = {
    "id", "name", "is_active", "variant_count",
    "has_material", "has_printing", "has_length", "has_bottom_width", "has_bottom_fold",
    "has_header", "has_side_pocket", "has_folds", "has_flap",
}


def _produkte():
    from routes.helpers import produkte
    return produkte


# ---------------------------------------------------------------------------
# Unit
# ---------------------------------------------------------------------------

def test_zeile_mit_beschreibung_nur_auf_wunsch():
    p = _produkte()
    produkt = {"id": "p", "name": "Beutel", "description": "Text", "variant_count": 2}
    assert set(p.auswahl_zeile(produkt)) == AUSWAHL_FELDER
    mit = p.auswahl_zeile(produkt, mit_beschreibung=True)
    assert set(mit) == AUSWAHL_FELDER | {"description"}
    assert mit["description"] == "Text"
    # Fehlt oder ist kein Text: leer, nie `None` oder ein fremder Typ.
    assert p.auswahl_zeile({"id": "x"}, mit_beschreibung=True)["description"] == ""
    assert p.auswahl_zeile({"id": "x", "description": 5}, mit_beschreibung=True)["description"] == ""


def test_filter_name_und_aktiv():
    p = _produkte()
    assert p.auswahl_filter("") == {}
    assert p.auswahl_filter("  ", None) == {}
    assert p.auswahl_filter("", True) == {"is_active": {"$ne": False}}
    assert p.auswahl_filter("", False) == {"is_active": False}
    mit_name = p.auswahl_filter("beu", True)
    assert set(mit_name) == {"$and"}
    assert mit_name["$and"][1] == {"is_active": {"$ne": False}}
    assert "$regex" in mit_name["$and"][0]["name"]


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def s():
    return sitzung()


@pytest.fixture(scope="module")
def liste(s):
    """Sieben Produkte unter einem eigenen Praefix: drei mit **gleichem**
    Namen, zwei stillgelegte (eins ohne Feld-Angabe gilt als aktiv), je eins
    mit und ohne Beschreibung."""
    d = Testdaten(s, MARKE)
    praefix = f"{MARKE} {uuid.uuid4().hex[:6]}"
    produkte = [
        d.artikel(name=f"{praefix} Anton", description="Erste Beschreibung"),
        d.artikel(name=f"{praefix} gleich"),
        d.artikel(name=f"{praefix} gleich"),
        d.artikel(name=f"{praefix} gleich", is_active=False),
        d.artikel(name=f"{praefix} Ärmel"),
        d.artikel(name=f"{praefix} Zange", is_active=False),
        d.artikel(name=f"{praefix} berta"),
    ]
    yield {"praefix": praefix, "produkte": produkte}
    d.aufraeumen()


def _lookup(s, **params):
    r = s.get(f"{BASE_URL}/api/articles/lookup", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r


def test_seiten_ergeben_alle_ohne_ueberlappung(s, liste):
    q = liste["praefix"]
    alle = [z["id"] for z in _lookup(s, q=q).json()]
    assert len(alle) == 7 and len(set(alle)) == 7
    for _ in range(2):  # zweimal: die Reihenfolge ist stabil
        gesehen = []
        for skip in (0, 2, 4, 6):
            r = _lookup(s, q=q, skip=skip, limit=2)
            assert r.headers["X-Total-Count"] == "7"
            assert (r.headers.get("X-Truncated") == "true") == (skip + 2 < 7), (skip, r.headers)
            gesehen += [z["id"] for z in r.json()]
        assert gesehen == alle


def test_gleiche_namen_nach_id(s, liste):
    zeilen = _lookup(s, q=f"{liste['praefix']} gleich").json()
    ids = [z["id"] for z in zeilen]
    assert len(ids) == 3 and ids == sorted(ids)


def test_reihenfolge_deutsch(s, liste):
    namen = [z["name"].removeprefix(liste["praefix"] + " ")
             for z in _lookup(s, q=liste["praefix"]).json()]
    assert namen == ["Anton", "Ärmel", "berta", "gleich", "gleich", "gleich", "Zange"]


def test_negativer_skip_gilt_als_null(s, liste):
    q = liste["praefix"]
    null = _lookup(s, q=q, skip=0, limit=3)
    negativ = _lookup(s, q=q, skip=-5, limit=3)
    assert [z["id"] for z in negativ.json()] == [z["id"] for z in null.json()]
    assert negativ.headers.get("X-Truncated") == "true"
    assert negativ.headers["X-Total-Count"] == "7"


def test_hinter_dem_ende_leer_mit_gesamtzahl(s, liste):
    r = _lookup(s, q=liste["praefix"], skip=50, limit=50)
    assert r.json() == []
    assert r.headers["X-Total-Count"] == "7"
    assert "X-Truncated" not in r.headers


def test_ohne_skip_wie_bisher(s, liste):
    r = _lookup(s, q=liste["praefix"], limit=7)
    assert len(r.json()) == 7 and "X-Truncated" not in r.headers
    assert all(set(z) == AUSWAHL_FELDER for z in r.json())


def test_beschreibung_nur_mit_schalter(s, liste):
    q = liste["praefix"]
    ohne = _lookup(s, q=q).json()
    assert all("description" not in z for z in ohne)
    mit = _lookup(s, q=q, beschreibung="true").json()
    assert all(set(z) == AUSWAHL_FELDER | {"description"} for z in mit)
    nach_id = {z["id"]: z["description"] for z in mit}
    assert nach_id[liste["produkte"][0]["id"]] == "Erste Beschreibung"
    assert nach_id[liste["produkte"][1]["id"]] == ""
    # Ausdruecklich aus: wie ohne Schalter.
    assert all("description" not in z for z in _lookup(s, q=q, beschreibung="false").json())


def test_aktiv_filtert_am_server_samt_zahlen(s, liste):
    q = liste["praefix"]
    aktiv = _lookup(s, q=q, aktiv="true")
    assert aktiv.headers["X-Total-Count"] == "5"
    assert all(z["is_active"] for z in aktiv.json()) and len(aktiv.json()) == 5
    still = _lookup(s, q=q, aktiv="false")
    assert still.headers["X-Total-Count"] == "2"
    assert sorted(z["name"].rsplit(" ", 1)[-1] for z in still.json()) == ["Zange", "gleich"]
    assert not any(z["is_active"] for z in still.json())
    seite = _lookup(s, q=q, aktiv="true", skip=4, limit=2)
    assert len(seite.json()) == 1 and "X-Truncated" not in seite.headers


def test_altbestand_ohne_feld_ist_aktiv(s, liste):
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    pid = str(uuid.uuid4())
    try:
        db.articles.insert_one({"id": pid, "name": f"{liste['praefix']} Altbestand"})
        q = f"{liste['praefix']} Altbestand"
        assert [z["id"] for z in _lookup(s, q=q, aktiv="true").json()] == [pid]
        assert _lookup(s, q=q, aktiv="false").json() == []
    finally:
        db.articles.delete_one({"id": pid})
        client.close()


def test_ungueltiger_aktiv_wert(s):
    r = s.get(f"{BASE_URL}/api/articles/lookup", params={"aktiv": "vielleicht"}, timeout=TIMEOUT)
    assert r.status_code == 422
