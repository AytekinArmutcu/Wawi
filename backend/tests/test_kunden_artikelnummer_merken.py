"""Die Kunden-Artikelnummer wird je Kunde und Artikel gemerkt (seit 2026-11-11).

Vorher hing sie nur an der einzelnen Angebotsposition (CLAUDE.md 5.15): bei
jedem neuen Angebot desselben Kunden war sie neu einzutippen, auf dem Hauptweg
(Einkaufsanfrage -> Angebot) gab es dafuer beim Anlegen nicht einmal ein Feld.

Jetzt (``routes/helpers/kundenartikel.py``):

* **gemerkt** wird bei jedem Speichern einer Angebots- oder AB-Position mit
  Nummer, der letzte Stand gewinnt, eine leere Nummer loescht nichts;
* **ergaenzt** wird nur beim Entstehen einer Angebotsposition, in Positionen
  ohne Nummer - nie beim ``PUT``. Einzige Ausnahme (seit 2026-11-12): im
  ``PUT`` des Angebots folgt die unveraenderte Nummer einer Position, deren
  Artikel wegen einer geaenderten Spezifikation gewechselt hat
  (``nummern_nach_artikelwechsel``).

Teil 1: die beiden Helfer gegen eine Wegwerf-Datenbank bzw. eine Attrappe.
Teil 2: die Wege durch die API.
Teil 3: Sucher - jeder Weg ruft die Helfer, ein neuer faellt auf.
"""
import asyncio
import os
import re
import uuid
from pathlib import Path

import pytest
import requests

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

BACKEND = Path(__file__).resolve().parent.parent
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME", "business_central")


# ---------------------------------------------------------------------------
# Teil 1: die Helfer
# ---------------------------------------------------------------------------

def _helfer():
    import sys
    sys.path.insert(0, str(BACKEND))
    from routes.helpers import kundenartikel
    return kundenartikel


class _Cursor:
    def __init__(self, dokumente):
        self._dokumente = list(dokumente)

    def __aiter__(self):
        self._iter = iter(self._dokumente)
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration


class _Sammlung:
    """Attrappe einer Motor-Sammlung: zaehlt Zugriffe, kann einen
    DuplicateKeyError beim ersten Upsert werfen."""

    def __init__(self, dokumente=(), wettlauf=False):
        self.dokumente = [dict(d) for d in dokumente]
        self.finds = []
        self.updates = []
        self.wettlauf = wettlauf

    def find(self, filter_, projektion=None):
        self.finds.append(filter_)
        artikel = set(filter_.get("article_id", {}).get("$in", []))
        return _Cursor(d for d in self.dokumente
                       if d["customer_id"] == filter_["customer_id"] and d["article_id"] in artikel)

    async def update_one(self, filter_, update, upsert=False):
        self.updates.append((filter_, update, upsert))
        if upsert and self.wettlauf:
            self.wettlauf = False
            from pymongo.errors import DuplicateKeyError
            raise DuplicateKeyError("E11000 Attrappe")


class _Db(dict):
    def __getitem__(self, name):
        return dict.__getitem__(self, name)


def _db(sammlung):
    return _Db({"customer_article_numbers": sammlung})


def test_ergaenzen_ein_zugriff_fuer_alle_positionen_und_nur_leere():
    h = _helfer()
    sammlung = _Sammlung([
        # Ein Eintrag ohne Variante wird nie gelesen.
        {"customer_id": "k1", "article_id": "a1", "variant_id": None, "number": "KD-1"},
        {"customer_id": "k1", "article_id": "a2", "variant_id": "v2", "number": "KD-2"},
        {"customer_id": "k1", "article_id": "a3", "variant_id": "v3", "number": "KD-3"},
        {"customer_id": "k1", "article_id": "a4", "variant_id": "v4", "number": "KD-4"},
    ])
    items = [
        {"article_id": "a1", "variant_id": ""},            # ohne Variante: nie
        {"article_id": "a1"},                              # ohne Variante: nie
        {"article_id": "a2", "variant_id": "v2"},
        {"article_id": "a3", "variant_id": "andere"},      # andere Variante
        {"article_id": "a2", "variant_id": "v2", "customer_article_number": "EIGEN"},
        {"article_id": "unknown", "variant_id": "v2"},     # kein echtes Produkt
        {"article_id": "", "variant_id": "v2"},
        {"article_id": "a4", "variant_id": "v4"},
    ]
    anzahl = asyncio.run(h.ergaenze_kunden_artikelnummern(_db(sammlung), "k1", items))
    assert anzahl == 2
    assert len(sammlung.finds) == 1, "ein Zugriff fuer alle Positionen, nicht einer je Position"
    assert sammlung.finds[0]["article_id"]["$in"] == ["a2", "a3", "a4"]
    assert [i.get("customer_article_number") for i in items] == [
        None, None, "KD-2", None, "EIGEN", None, None, "KD-4"]


def test_ohne_variante_wird_nichts_gelesen_und_nichts_geschrieben():
    """Die Nummer gilt je Artikel mit eigener Artikelnummer (Variante). Ohne
    sie teilten sich alle Groessen eines Produkts eine Nummer."""
    h = _helfer()
    sammlung = _Sammlung([
        {"customer_id": "k1", "article_id": "a1", "variant_id": None, "number": "KD-1"}])
    ohne = [{"article_id": "a1", "variant_id": v} for v in ("", None, "  ")] + [{"article_id": "a1"}]
    assert asyncio.run(h.ergaenze_kunden_artikelnummern(_db(sammlung), "k1", ohne)) == 0
    assert all(not i.get("customer_article_number") for i in ohne)
    mit_nummer = [{**i, "customer_article_number": "NEU"} for i in ohne]
    assert asyncio.run(h.merke_kunden_artikelnummern(_db(sammlung), "k1", mit_nummer, "u1")) == 0
    assert not sammlung.finds and not sammlung.updates
    assert h.positionsschluessel({"article_id": "a1", "variant_id": ""}) is None


def test_ohne_kunden_wird_nichts_gelesen_und_nichts_geschrieben():
    h = _helfer()
    sammlung = _Sammlung()
    items = [{"article_id": "a1", "variant_id": "v1", "customer_article_number": "X"}]
    assert asyncio.run(h.ergaenze_kunden_artikelnummern(_db(sammlung), None, items)) == 0
    assert asyncio.run(h.merke_kunden_artikelnummern(_db(sammlung), "", items, "u1")) == 0
    assert not sammlung.finds and not sammlung.updates


def test_merken_schreibt_nur_geaenderte_und_ohne_leere():
    h = _helfer()
    sammlung = _Sammlung([
        {"customer_id": "k1", "article_id": "a1", "variant_id": "v1", "number": "GLEICH"},
    ])
    items = [
        {"article_id": "a1", "variant_id": "v1", "customer_article_number": " GLEICH "},
        {"article_id": "a2", "variant_id": "v2", "customer_article_number": "NEU"},
        {"article_id": "a2", "variant_id": "", "customer_article_number": "OHNE-VARIANTE"},
        {"article_id": "a3", "variant_id": "v3", "customer_article_number": ""},
        {"article_id": "unknown", "variant_id": "v9", "customer_article_number": "NIE"},
        {"article_id": "a4", "variant_id": "v4", "customer_article_number": "x" * 61},
    ]
    anzahl = asyncio.run(h.merke_kunden_artikelnummern(_db(sammlung), "k1", items, "u1"))
    assert anzahl == 1
    assert len(sammlung.finds) == 1
    (filter_, update, upsert), = sammlung.updates
    assert filter_ == {"customer_id": "k1", "article_id": "a2", "variant_id": "v2"}
    assert upsert
    assert update["$set"]["number"] == "NEU"
    assert update["$set"]["updated_by"] == "u1"
    assert update["$setOnInsert"]["variant_id"] == "v2"


def test_merken_wiederholt_nach_duplicate_key_als_update():
    h = _helfer()
    sammlung = _Sammlung(wettlauf=True)
    items = [{"article_id": "a1", "variant_id": "v1", "customer_article_number": "KD"}]
    assert asyncio.run(h.merke_kunden_artikelnummern(_db(sammlung), "k1", items, "u1")) == 1
    assert [u[2] for u in sammlung.updates] == [True, False]
    assert sammlung.updates[1][1] == {"$set": sammlung.updates[0][1]["$set"]}


def test_merken_laesst_einen_fehler_nicht_durch(caplog):
    h = _helfer()

    class Kaputt:
        def find(self, *a, **k):
            raise RuntimeError("Datenbank weg")

    items = [{"article_id": "a1", "variant_id": "v1", "customer_article_number": "KD"}]
    assert asyncio.run(h.merke_kunden_artikelnummern(
        {"customer_article_numbers": Kaputt()}, "k1", items, "u1")) == 0
    assert asyncio.run(h.ergaenze_kunden_artikelnummern(
        {"customer_article_numbers": Kaputt()}, "k1",
        [{"article_id": "a1", "variant_id": "v1"}])) == 0
    assert "nicht gemerkt" in caplog.text


def test_nach_artikelwechsel_folgt_die_unveraenderte_nummer_dem_artikel():
    """Die eine Ausnahme im PUT (seit 2026-11-12): wechselt eine Position den
    Artikel, gehoert eine unveraendert mitgeschickte Nummer zum alten."""
    h = _helfer()
    sammlung = _Sammlung([
        {"customer_id": "k1", "article_id": "a1", "variant_id": "neu", "number": "KD-NEU"},
    ])
    gemerkt = {"article_id": "a1", "variant_id": "neu", "customer_article_number": "KD-ALT"}
    ohne = {"article_id": "a1", "variant_id": "frisch", "customer_article_number": "KD-ALT"}
    geaendert = {"article_id": "a1", "variant_id": "frisch", "customer_article_number": "KD-EIGEN"}
    leer = {"article_id": "a1", "variant_id": "neu", "customer_article_number": ""}
    alt = {"article_id": "a1", "variant_id": "alt", "customer_article_number": " KD-ALT "}
    alt_leer = {"article_id": "a1", "variant_id": "alt"}
    anzahl = asyncio.run(h.nummern_nach_artikelwechsel(_db(sammlung), "k1", [
        (gemerkt, alt), (ohne, alt), (geaendert, alt), (leer, alt_leer)]))
    assert anzahl == 3
    assert len(sammlung.finds) == 1, "ein Zugriff fuer alle Positionen"
    assert gemerkt["customer_article_number"] == "KD-NEU", "die fuer den neuen Artikel gemerkte"
    assert ohne["customer_article_number"] is None, "keine gemerkte: geleert"
    assert geaendert["customer_article_number"] == "KD-EIGEN", "vom Nutzer geaendert: bleibt"
    assert leer["customer_article_number"] == "KD-NEU", "unveraendert leer: die gemerkte"
    assert not sammlung.updates


def test_nach_artikelwechsel_ohne_kunden_oder_bei_fehler_geleert(caplog):
    h = _helfer()

    class Kaputt:
        def find(self, *a, **k):
            raise RuntimeError("Datenbank weg")

    def paar():
        return ({"article_id": "a1", "variant_id": "neu", "customer_article_number": "KD"},
                {"article_id": "a1", "variant_id": "alt", "customer_article_number": "KD"})

    item, alt = paar()
    assert asyncio.run(h.nummern_nach_artikelwechsel(_db(_Sammlung()), None, [(item, alt)])) == 1
    assert item["customer_article_number"] is None
    item, alt = paar()
    assert asyncio.run(h.nummern_nach_artikelwechsel(
        {"customer_article_numbers": Kaputt()}, "k1", [(item, alt)])) == 1
    assert item["customer_article_number"] is None
    assert "nicht gelesen" in caplog.text
    assert asyncio.run(h.nummern_nach_artikelwechsel(_db(_Sammlung()), "k1", [])) == 0


@pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")
def test_gegen_echte_datenbank_index_und_wettlauf():
    """Unique-Index wie in server.py: zwei gleichzeitige Erstanlagen ergeben
    einen Eintrag; ohne Variante entsteht keiner."""
    h = _helfer()
    from motor.motor_asyncio import AsyncIOMotorClient

    async def lauf():
        client = AsyncIOMotorClient(MONGO_URL)
        db = client[f"ka_wegwerf_{uuid.uuid4().hex[:8]}"]
        try:
            await db.customer_article_numbers.create_index(
                [("customer_id", 1), ("article_id", 1), ("variant_id", 1)],
                unique=True, name="customer_article_number_key")
            items_a = [{"article_id": "a1", "variant_id": "v1", "customer_article_number": "A"}]
            items_b = [{"article_id": "a1", "variant_id": "v1", "customer_article_number": "B"}]
            ohne = [{"article_id": "a1", "variant_id": v, "customer_article_number": "C"}
                    for v in ("", None)]
            await asyncio.gather(*[
                h.merke_kunden_artikelnummern(db, "k1", items_a if i % 2 else items_b, "u1")
                for i in range(8)], h.merke_kunden_artikelnummern(db, "k1", ohne, "u1"))
            dokumente = await db.customer_article_numbers.find({}, {"_id": 0}).to_list(10)
            assert len(dokumente) == 1, dokumente
            assert dokumente[0]["variant_id"] == "v1"
            assert dokumente[0]["number"] in ("A", "B")
            assert dokumente[0]["id"]
            neu = [{"article_id": "a1", "variant_id": "v1"}, {"article_id": "a1"}]
            assert await h.ergaenze_kunden_artikelnummern(db, "k1", neu) == 1
            assert neu[0]["customer_article_number"] == dokumente[0]["number"]
            assert "customer_article_number" not in neu[1]
        finally:
            await client.drop_database(db.name)
            client.close()

    asyncio.run(lauf())


# ---------------------------------------------------------------------------
# Teil 2: Wege durch die API
# ---------------------------------------------------------------------------

def _mongo():
    from pymongo import MongoClient
    return MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)[DB_NAME]


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_KdArtNr")
    d.kunden_ids = []
    yield d
    d.aufraeumen()
    if MONGO_URL and d.kunden_ids:
        _mongo().customer_article_numbers.delete_many({"customer_id": {"$in": d.kunden_ids}})


def _kunde(daten):
    k = daten.kunde()
    daten.kunden_ids.append(k["id"])
    return k


def _angebot(daten, kunde, *positionen):
    a = daten.angebot(kunde=kunde, positionen=list(positionen))
    return daten.lesen(f"/api/sales-quotes/{a['id']}")


def _nummern(beleg):
    return [i.get("customer_article_number") for i in beleg["items"]]


def test_direktanlage_merkt_und_ergaenzt_nur_fuer_denselben_kunden_und_artikel(daten):
    kunde, anderer = _kunde(daten), _kunde(daten)
    produkt, anderes = daten.artikel(), daten.artikel()

    erstes = _angebot(daten, kunde, daten.position(produkt, customer_article_number="KD-100"))
    assert _nummern(erstes) == ["KD-100"]

    zweites = _angebot(daten, kunde, daten.position(produkt))
    assert _nummern(zweites) == ["KD-100"], "derselbe Kunde, derselbe Artikel"
    assert zweites["items"][0]["variant_id"] == erstes["items"][0]["variant_id"]

    # Anderer Kunde, anderes Produkt, andere Variante (andere Breite)
    assert _nummern(_angebot(daten, anderer, daten.position(produkt))) == [None]
    assert _nummern(_angebot(daten, kunde, daten.position(anderes))) == [None]
    andere_variante = _angebot(daten, kunde, daten.position(produkt, width=777))
    assert andere_variante["items"][0]["variant_id"] != erstes["items"][0]["variant_id"]
    assert _nummern(andere_variante) == [None]

    # Eine eingegebene Nummer bleibt und gilt danach.
    eigene = _angebot(daten, kunde, daten.position(produkt, customer_article_number="KD-200"))
    assert _nummern(eigene) == ["KD-200"]
    assert _nummern(_angebot(daten, kunde, daten.position(produkt))) == ["KD-200"]


def test_put_aendert_die_gemerkte_und_leeren_loescht_nichts(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, customer_article_number="ALT"))

    angebot["items"][0]["customer_article_number"] = "NEU"
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                    json={"items": angebot["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _nummern(_angebot(daten, kunde, daten.position(produkt))) == ["NEU"]

    angebot["items"][0]["customer_article_number"] = ""
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                    json={"items": angebot["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _nummern(daten.lesen(f"/api/sales-quotes/{angebot['id']}")) == [None], \
        "beim PUT geleert bleibt der Beleg leer - kein Ergaenzen beim PUT"
    assert _nummern(_angebot(daten, kunde, daten.position(produkt))) == ["NEU"]


def test_nachtragen_auf_der_ab_wird_gemerkt(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt))
    assert _nummern(angebot) == [None]
    ab = daten.auftragsbestaetigung(angebot["id"])
    ab["items"][0]["customer_article_number"] = "AB-NACHTRAG"
    r = daten.s.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}",
                    json={"items": ab["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _nummern(_angebot(daten, kunde, daten.position(produkt))) == ["AB-NACHTRAG"]


def test_verkaufsanfrage_zum_angebot_ergaenzt(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    _angebot(daten, kunde, daten.position(produkt, customer_article_number="VA-1"))
    anfrage = daten.verkaufsanfrage(kunde=kunde, positionen=[daten.position(produkt)])
    r = daten.s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-quote",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    assert _nummern(daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")) == ["VA-1"]


def test_einkaufsanfrage_zum_angebot_ergaenzt(daten):
    kunde, produkt, lieferant = _kunde(daten), daten.artikel(), daten.lieferant()
    erstes = _angebot(daten, kunde, daten.position(produkt, customer_article_number="EA-1"))
    variante = erstes["items"][0]["variant_id"]
    # Wie auf dem Hauptweg Verkaufsanfrage -> Einkaufsanfrage: die Position
    # traegt die Variante der Verkaufsanfrage.
    anfrage = daten.einkaufsanfrage(kunde=kunde, positionen=[daten.position(
        produkt, variant_id=variante, supplier_id=lieferant["id"],
        supplier_name=lieferant["name"], variants=Testdaten.varianten(lieferant))])
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/convert-to-quote",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    assert _nummern(daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")) == ["EA-1"]


@pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")
def test_einkaufsanfrage_ohne_variante_bekommt_artikel_und_nummer(daten):
    """Ohne gewaehlten Artikel (Variante) blieb die Position auf diesem Weg bis
    2026-11-12 ohne Artikel - und bekam nie eine gemerkte Nummer. Seitdem
    laeuft `auto_link_articles` (CLAUDE.md 5.1b): die Position bekommt den
    Artikel ihrer Spezifikation, die Nummer gilt je Artikel. Eine andere
    Groesse ist ein anderer Artikel und bekommt sie nicht."""
    kunde, produkt, lieferant = _kunde(daten), daten.artikel(), daten.lieferant()

    def angebot_aus_ea(**felder):
        anfrage = daten.einkaufsanfrage(kunde=kunde, positionen=[daten.position(
            produkt, supplier_id=lieferant["id"], supplier_name=lieferant["name"],
            variants=Testdaten.varianten(lieferant), **felder)])
        r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/convert-to-quote",
                         timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
        return daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")

    erstes = angebot_aus_ea()
    assert erstes["items"][0].get("variant_id")
    erstes["items"][0]["customer_article_number"] = "EA-OHNE"
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{erstes['id']}",
                    json={"items": erstes["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _mongo().customer_article_numbers.count_documents({"customer_id": kunde["id"]}) == 1

    # Andere Groesse: anderer Artikel, keine Nummer.
    zweites = angebot_aus_ea(width=333)
    assert zweites["items"][0]["variant_id"] != erstes["items"][0]["variant_id"]
    assert _nummern(zweites) == [None]
    # Dieselbe Spezifikation: derselbe Artikel, die gemerkte Nummer.
    drittes = angebot_aus_ea()
    assert drittes["items"][0]["variant_id"] == erstes["items"][0]["variant_id"]
    assert _nummern(drittes) == ["EA-OHNE"]


def test_position_hinzufuegen_ergaenzt_und_merkt(daten):
    kunde, produkt, zweites = _kunde(daten), daten.artikel(), daten.artikel()
    _angebot(daten, kunde, daten.position(produkt, customer_article_number="POS-1"))
    angebot = _angebot(daten, kunde, daten.position(zweites))
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/items",
                     json=daten.position(produkt), timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["item"]["customer_article_number"] == "POS-1"
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/items",
                     json=daten.position(zweites, customer_article_number="POS-2"),
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _nummern(_angebot(daten, kunde, daten.position(zweites))) == ["POS-2"]


def test_sammelangebot_behaelt_mitgebrachte_und_ergaenzt_fehlende(daten):
    kunde, produkt, zweites = _kunde(daten), daten.artikel(), daten.artikel()
    a = _angebot(daten, kunde, daten.position(produkt, customer_article_number="EIGEN-A"))
    # Erst danach gemerkt: das zweite Angebot entstand ohne Nummer.
    b = _angebot(daten, kunde, daten.position(zweites))
    _angebot(daten, kunde, daten.position(zweites, customer_article_number="GEMERKT-B"))
    # Die mitgebrachte Nummer bleibt, auch wenn inzwischen eine andere gemerkt ist.
    _angebot(daten, kunde, daten.position(produkt, customer_article_number="SPAETER-A"))
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/combine",
                     json={"quote_ids": [a["id"], b["id"]]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    sammel = daten.lesen(f"/api/sales-quotes/{r.json()['id']}")
    nach_quelle = {i["source_quote_id"]: i.get("customer_article_number") for i in sammel["items"]}
    assert nach_quelle == {a["id"]: "EIGEN-A", b["id"]: "GEMERKT-B"}


@pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")
def test_ohne_artikel_wird_nichts_gemerkt(daten):
    kunde = _kunde(daten)
    produkt = daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt))
    angebot["items"][0]["article_id"] = "unknown"
    angebot["items"][0]["customer_article_number"] = "OHNE-ARTIKEL"
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}",
                    json={"items": angebot["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _mongo().customer_article_numbers.count_documents({"customer_id": kunde["id"]}) == 0


@pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")
def test_auskunft_enthaelt_sie_und_der_kunde_nimmt_sie_mit(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, customer_article_number="DSGVO-1"))
    db = _mongo()
    eintrag = db.customer_article_numbers.find_one({"customer_id": kunde["id"]}, {"_id": 0})
    assert eintrag["number"] == "DSGVO-1"
    assert eintrag["article_id"] == produkt["id"]
    assert eintrag["variant_id"] == angebot["items"][0]["variant_id"]
    assert eintrag["updated_by"] and "@" not in eintrag["updated_by"], "Nutzer-ID, keine Adresse"

    r = daten.s.get(f"{BASE_URL}/api/customers/{kunde['id']}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "customer_article_numbers" in r.text and "DSGVO-1" in r.text
    # Auch in der Mitarbeiterauskunft, dort nur der Kopf.
    nutzer_id = eintrag["updated_by"]
    r = daten.s.get(f"{BASE_URL}/api/users/{nutzer_id}/export", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "customer_article_numbers" in r.text

    # Kunde loeschen: das Angebot haengt dran -> pseudonymisiert, die
    # gemerkten Nummern gehen ganz (`loeschen.GANZ_WEG`).
    r = daten.s.delete(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert db.customer_article_numbers.count_documents({"customer_id": kunde["id"]}) == 0


# ---------------------------------------------------------------------------
# Teil 3: Sucher
# ---------------------------------------------------------------------------

#: Wo eine Angebotsposition entsteht: dort wird ergaenzt **und** gemerkt.
#: `copy-for-new-order` laeuft ueber `create_sales_quote`.
ENTSTEHEN = {
    "routes/sales.py": ("create_sales_quote", "add_sales_quote_item",
                        "convert_inquiry_to_quote", "combine_sales_quotes"),
    "routes/purchase.py": ("convert_purchase_inquiry_to_sales_quote",
                           "quick_create_purchase_order"),
}

#: Wo eine bestehende Angebots- bzw. AB-Position gespeichert wird: nur merken.
SPEICHERN = {
    "routes/sales.py": ("update_sales_quote", "update_order_confirmation"),
}


def _funktion(quelle: str, name: str) -> str:
    """Der Rumpf einer Funktion, bis zur naechsten auf gleicher Ebene."""
    zeilen = quelle.splitlines()
    start = next(i for i, z in enumerate(zeilen)
                 if z.startswith("def " + name + "(") or z.startswith("async def " + name + "("))
    rumpf = []
    for zeile in zeilen[start + 1:]:
        if zeile and not zeile[0].isspace() and not zeile.startswith(")"):
            break
        rumpf.append(zeile)
    return "\n".join(z for z in rumpf if not z.lstrip().startswith("#"))


@pytest.mark.parametrize("datei,name", [(d, n) for d, ns in ENTSTEHEN.items() for n in ns])
def test_jeder_entstehungsweg_ergaenzt_und_merkt(datei, name):
    rumpf = _funktion((BACKEND / datei).read_text(encoding="utf-8"), name)
    assert "ergaenze_kunden_artikelnummern(" in rumpf, f"{datei}::{name} ergaenzt nicht"
    assert "merke_kunden_artikelnummern(" in rumpf, f"{datei}::{name} merkt nicht"
    assert rumpf.index("ergaenze_kunden_artikelnummern(") < rumpf.index("merke_kunden_artikelnummern("), \
        f"{datei}::{name}: erst ergaenzen, dann merken"


@pytest.mark.parametrize("datei,name", [(d, n) for d, ns in SPEICHERN.items() for n in ns])
def test_jedes_speichern_merkt_aber_ergaenzt_nicht(datei, name):
    rumpf = _funktion((BACKEND / datei).read_text(encoding="utf-8"), name)
    assert "merke_kunden_artikelnummern(" in rumpf, f"{datei}::{name} merkt nicht"
    assert "ergaenze_kunden_artikelnummern(" not in rumpf, \
        f"{datei}::{name}: beim PUT wird nicht ergaenzt - eine geleerte Nummer kaeme sonst zurueck"


#: Die eine begruendete Ausnahme (seit 2026-11-12): im PUT des Angebots folgt
#: die Nummer einer Position, deren Artikel wegen einer geaenderten
#: Spezifikation gewechselt hat (CLAUDE.md 5.15). Nur dort, nur fuer die
#: Positionen aus `_artikel_folgt_spezifikation`.
NACH_ARTIKELWECHSEL = ("routes/sales.py", "update_sales_quote")


def test_nummer_folgt_dem_artikel_nur_im_put_des_angebots():
    gefunden = set()
    for pfad in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = pfad.read_text(encoding="utf-8")
        datei = pfad.relative_to(BACKEND).as_posix()
        for treffer in re.finditer(r"^(?:async )?def (\w+)\(", quelle, re.M):
            if "nummern_nach_artikelwechsel(" in _funktion(quelle, treffer.group(1)):
                gefunden.add((datei, treffer.group(1)))
    assert gefunden == {NACH_ARTIKELWECHSEL}

    datei, name = NACH_ARTIKELWECHSEL
    rumpf = _funktion((BACKEND / datei).read_text(encoding="utf-8"), name)
    # Nur die Positionen, deren Artikel gewechselt hat - kein allgemeines Ergaenzen.
    aufruf = re.search(r"(\w+) = await _artikel_folgt_spezifikation\(", rumpf)
    assert aufruf, "der Wechsel kommt aus _artikel_folgt_spezifikation"
    assert re.search(r"nummern_nach_artikelwechsel\(\s*db,\s*\w+,\s*" + aufruf.group(1) + r"\)", rumpf)
    # Reihenfolge: neu verknuepfen -> Nummer folgt -> schreiben -> merken.
    stellen = [rumpf.index(s) for s in (
        "_artikel_folgt_spezifikation(", "nummern_nach_artikelwechsel(",
        "sales_quotes.update_one(", "merke_kunden_artikelnummern(")]
    assert stellen == sorted(stellen), "erst verknuepfen, dann die Nummer, dann schreiben und merken"


def test_ein_neuer_weg_zum_angebot_faellt_auf():
    """Jede Funktion unter routes/, die ein Angebot einfuegt oder eine Position
    anhaengt, steht in ENTSTEHEN."""
    bekannt = {(d, n) for d, ns in ENTSTEHEN.items() for n in ns}
    gefunden = set()
    for pfad in sorted((BACKEND / "routes").rglob("*.py")):
        quelle = pfad.read_text(encoding="utf-8")
        datei = pfad.relative_to(BACKEND).as_posix()
        for treffer in re.finditer(r"^(?:async )?def (\w+)\(", quelle, re.M):
            rumpf = _funktion(quelle, treffer.group(1))
            if ("sales_quotes.insert_one(" in rumpf
                    or re.search(r"sales_quotes\.update_one\(.{0,300}?\"\$push\"", rumpf, re.S)):
                gefunden.add((datei, treffer.group(1)))
    assert gefunden - bekannt == set(), f"neuer Weg ohne Kunden-Artikelnummer: {gefunden - bekannt}"
