"""
Ein geloeschtes Sammelangebot gibt seine Quellen frei (2026-10-12, CLAUDE.md §5.1c).

Bis dahin loeschte `DELETE /sales-quotes/{id}` ein Sammelangebot, ohne seine
Quellen anzufassen. Die blieben fuer immer `merged`, `merged_into` zeigte auf
eine Nummer, die es nicht mehr gab: Freigabe, AB und erneutes Kombinieren
waren gesperrt, ihre Positionen verloren. Jetzt gilt:

* **Ein Sammelangebot** gibt beim Loeschen seine Quellen frei, jede in den
  Status von vor dem Zusammenfuehren (`status_vor_zusammenfuehrung`).
  Altbestand ohne gemerkten Status wird "Versendet", wenn `sent_at` den
  Versand belegt, sonst Entwurf.
* **Eine Quelle** (`merged_into`) ist nicht loeschbar und wechselt ihren Status
  nicht per `PUT` - beides gaebe dieselben Positionen ein zweites Mal frei.
* `scripts/repair_verwaiste_quellen.py` holt die Quellen zurueck, deren
  Sammelbeleg (Angebot oder Bestellung) schon vorher geloescht wurde.

Zwei Ebenen: Freigabe und Reparatur gegen eine echte Wegwerf-MongoDB, der
Endpunkt gegen die laufende API. Es wird nie `send-email` aufgerufen; ein
versendetes Angebot entsteht ueber `PUT {"status": "sent"}`.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.merging import (  # noqa: E402
    ANGEBOT_RUECKFALL,
    BESTELLUNG_RUECKFALL,
    loese_sammelbeleg_auf,
    reserviere_quellen,
)
from scripts import repair_verwaiste_quellen as reparatur  # noqa: E402

KOMBINIERBAR = {"status": {"$in": ["draft", "sent"]}}


# ---------------------------------------------------------------------------
# Gegen eine echte MongoDB
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_sammelloesch_" + uuid.uuid4().hex[:8]

    async def rahmen():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            try:
                return await ablauf(client[name])
            finally:
                await client.drop_database(name)
        finally:
            client.close()

    return asyncio.run(rahmen())


async def _alle(coll) -> dict:
    return {d["id"]: d async for d in coll.find({}, {"_id": 0})}


def test_zusammenfuehren_merkt_den_status_und_das_loeschen_stellt_ihn_her():
    async def ablauf(db):
        await db.sales_quotes.insert_many([
            {"id": "a", "quote_number": "ANG-A", "status": "draft", "merged_into": None},
            {"id": "b", "quote_number": "ANG-B", "status": "sent", "merged_into": None,
             "sent_at": datetime(2026, 9, 1, tzinfo=timezone.utc)},
            # Quelle eines anderen Sammelangebots - bleibt, wo sie ist.
            {"id": "x", "quote_number": "ANG-X", "status": "merged", "merged_into": "ANG-Y"},
        ])
        quellen = await db.sales_quotes.find({"id": {"$in": ["a", "b"]}}).to_list(10)
        await reserviere_quellen(db.sales_quotes, quellen, "ANG-S", KOMBINIERBAR,
                                 "quote_number", "Angebot")
        reserviert = await _alle(db.sales_quotes)
        frei = await loese_sammelbeleg_auf(db.sales_quotes, "ANG-S", "quote_number",
                                           ANGEBOT_RUECKFALL)
        return reserviert, frei, await _alle(db.sales_quotes)

    reserviert, frei, danach = _mit_db(ablauf)
    assert reserviert["a"]["status_vor_zusammenfuehrung"] == "draft"
    assert reserviert["b"]["status_vor_zusammenfuehrung"] == "sent"
    assert {reserviert[k]["status"] for k in "ab"} == {"merged"}

    assert frei == ["ANG-A", "ANG-B"]
    assert {k: danach[k]["status"] for k in "abx"} == {"a": "draft", "b": "sent", "x": "merged"}
    for k in "ab":
        assert danach[k]["merged_into"] is None
        assert "status_vor_zusammenfuehrung" not in danach[k]
        assert isinstance(danach[k]["updated_at"], datetime)
    assert danach["x"]["merged_into"] == "ANG-Y"


def test_altbestand_ohne_gemerkten_status():
    """Zusammengefuehrt vor 2026-10-12: "Versendet" nur mit `sent_at`."""
    async def ablauf(db):
        await db.sales_quotes.insert_many([
            {"id": "ohne", "quote_number": "ANG-1", "status": "merged", "merged_into": "ANG-S"},
            {"id": "null", "quote_number": "ANG-2", "status": "merged", "merged_into": "ANG-S",
             "sent_at": None},
            {"id": "versendet", "quote_number": "ANG-3", "status": "merged",
             "merged_into": "ANG-S", "sent_at": datetime(2026, 8, 1, tzinfo=timezone.utc)},
            {"id": "als_text", "quote_number": "ANG-4", "status": "merged",
             "merged_into": "ANG-S", "sent_at": "2026-08-01T10:00:00+00:00"},
            # Ueber PUT oder Versand frueher aus `merged` geholt: der Status bleibt.
            {"id": "abgelehnt", "quote_number": "ANG-5", "status": "rejected",
             "merged_into": "ANG-S"},
            {"id": "gemerkt", "quote_number": "ANG-6", "status": "merged",
             "merged_into": "ANG-S", "status_vor_zusammenfuehrung": "draft",
             "sent_at": datetime(2026, 8, 1, tzinfo=timezone.utc)},
        ])
        frei = await loese_sammelbeleg_auf(db.sales_quotes, "ANG-S", "quote_number",
                                           ANGEBOT_RUECKFALL)
        return frei, await _alle(db.sales_quotes)

    frei, danach = _mit_db(ablauf)
    assert len(frei) == 6
    assert {k: d["status"] for k, d in danach.items()} == {
        "ohne": "draft", "null": "draft", "versendet": "sent", "als_text": "sent",
        "abgelehnt": "rejected",
        # Der gemerkte Status geht vor - auch wenn `sent_at` daneben steht.
        "gemerkt": "draft",
    }
    assert all(d["merged_into"] is None for d in danach.values())


def test_bestellung_faellt_auf_entwurf_zurueck():
    async def ablauf(db):
        await db.purchase_orders.insert_many([
            {"id": "alt", "order_number": "BEST-1", "status": "merged", "merged_into": "BEST-S",
             "sent_at": datetime(2026, 8, 1, tzinfo=timezone.utc)},
            {"id": "neu", "order_number": "BEST-2", "status": "merged", "merged_into": "BEST-S",
             "status_vor_zusammenfuehrung": "pending"},
        ])
        await loese_sammelbeleg_auf(db.purchase_orders, "BEST-S", "order_number",
                                    BESTELLUNG_RUECKFALL)
        return await _alle(db.purchase_orders)

    danach = _mit_db(ablauf)
    assert (danach["alt"]["status"], danach["neu"]["status"]) == ("draft", "pending")


def test_ohne_nummer_wird_nichts_freigegeben():
    """Ein Sammelbeleg ohne Nummer gibt es nicht - `merged_into: None` darf
    nicht jeden freien Beleg treffen."""
    async def ablauf(db):
        await db.sales_quotes.insert_one({"id": "a", "quote_number": "ANG-A", "status": "draft",
                                          "merged_into": None})
        frei = [await loese_sammelbeleg_auf(db.sales_quotes, nummer, "quote_number",
                                            ANGEBOT_RUECKFALL) for nummer in (None, "")]
        return frei, await db.sales_quotes.find_one({"id": "a"}, {"_id": 0})

    frei, a = _mit_db(ablauf)
    assert frei == [[], []]
    assert "updated_at" not in a


def test_reparatur_holt_verwaiste_quellen_zurueck():
    jetzt = datetime(2026, 10, 12, 12, 0, tzinfo=timezone.utc)
    alt = (jetzt - timedelta(days=3)).isoformat()
    frisch = (jetzt - timedelta(seconds=5)).isoformat()

    async def ablauf(db):
        await db.sales_quotes.insert_many([
            # Waisen von ANG-WEG: Sammelangebot gibt es nicht mehr.
            {"id": "w1", "quote_number": "ANG-W1", "status": "merged", "merged_into": "ANG-WEG",
             "updated_at": alt, "sent_at": datetime(2026, 8, 1, tzinfo=timezone.utc)},
            {"id": "w2", "quote_number": "ANG-W2", "status": "merged", "merged_into": "ANG-WEG",
             "updated_at": datetime(2026, 9, 1, tzinfo=timezone.utc)},
            # Quellen eines vorhandenen Sammelangebots - unberuehrt.
            {"id": "s", "quote_number": "ANG-DA", "status": "draft", "merged_into": None,
             "merged_from": ["ANG-Q"]},
            {"id": "q", "quote_number": "ANG-Q", "status": "merged", "merged_into": "ANG-DA",
             "updated_at": alt},
            # Eben erst reserviert: vielleicht laeuft das Zusammenfuehren noch.
            {"id": "j1", "quote_number": "ANG-J1", "status": "merged", "merged_into": "ANG-NEU",
             "updated_at": alt},
            {"id": "j2", "quote_number": "ANG-J2", "status": "merged", "merged_into": "ANG-NEU",
             "updated_at": frisch},
        ])
        await db.purchase_orders.insert_many([
            {"id": "b1", "order_number": "BEST-B1", "status": "merged", "merged_into": "BEST-WEG",
             "status_vor_zusammenfuehrung": "pending", "updated_at": alt},
            {"id": "b2", "order_number": "BEST-B2", "status": "merged", "merged_into": "BEST-WEG"},
        ])
        vorher = (await _alle(db.sales_quotes), await _alle(db.purchase_orders))
        probe = await reparatur.reparieren(db, jetzt=jetzt, ausgabe=lambda _: None)
        nach_probe = (await _alle(db.sales_quotes), await _alle(db.purchase_orders))
        echt = await reparatur.reparieren(db, anwenden=True, jetzt=jetzt,
                                          ausgabe=lambda _: None)
        danach = (await _alle(db.sales_quotes), await _alle(db.purchase_orders))
        zweiter = await reparatur.reparieren(db, anwenden=True, jetzt=jetzt,
                                             ausgabe=lambda _: None)
        return vorher, probe, nach_probe, echt, danach, zweiter

    vorher, probe, nach_probe, echt, danach, zweiter = _mit_db(ablauf)

    assert nach_probe == vorher, "der Probelauf schreibt nichts"
    assert probe == echt, "der Probelauf sagt voraus, was geschrieben wird"
    assert echt["sales_quotes"] == {
        "frei": [("ANG-WEG", "ANG-W1", "merged", "sent"),
                 ("ANG-WEG", "ANG-W2", "merged", "draft")],
        "uebersprungen": ["ANG-NEU"],
    }
    assert echt["purchase_orders"] == {
        "frei": [("BEST-WEG", "BEST-B1", "merged", "pending"),
                 ("BEST-WEG", "BEST-B2", "merged", "draft")],
        "uebersprungen": [],
    }

    angebote, bestellungen = danach
    for k, status in (("w1", "sent"), ("w2", "draft")):
        assert (angebote[k]["status"], angebote[k]["merged_into"]) == (status, None)
    assert angebote["q"]["merged_into"] == "ANG-DA"
    assert {angebote[k]["merged_into"] for k in ("j1", "j2")} == {"ANG-NEU"}
    assert (bestellungen["b1"]["status"], bestellungen["b2"]["status"]) == ("pending", "draft")
    assert "status_vor_zusammenfuehrung" not in bestellungen["b1"]

    assert zweiter["sales_quotes"]["frei"] == []
    assert zweiter["purchase_orders"]["frei"] == []


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    from _testdaten import BASE_URL, Testdaten, sitzung

    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    d = Testdaten(sitzung(), "TEST_SammelLoesch")
    yield d
    d.aufraeumen()


def _url(pfad: str) -> str:
    from _testdaten import BASE_URL
    return f"{BASE_URL}{pfad}"


def _timeout() -> int:
    from _testdaten import TIMEOUT
    return TIMEOUT


def _loeschen(daten, quote_id):
    return daten.s.delete(_url(f"/api/sales-quotes/{quote_id}"), timeout=_timeout())


def _kombinieren(daten, *ids):
    r = daten.s.post(_url("/api/sales-quotes/combine"), timeout=_timeout(),
                     json={"quote_ids": list(ids)})
    assert r.status_code == 200, r.text
    sammel = r.json()
    daten.merken(f"/api/sales-quotes/{sammel['id']}")
    return sammel


def _angebot(daten, kunde, status="draft", **felder):
    angebot = daten.angebot(kunde=kunde, **felder)
    if status != "draft":
        r = daten.s.put(_url(f"/api/sales-quotes/{angebot['id']}"), json={"status": status},
                        timeout=_timeout())
        assert r.status_code == 200, r.text
    return angebot


def _gibt_es(daten, quote_id) -> bool:
    return daten.s.get(_url(f"/api/sales-quotes/{quote_id}"),
                       timeout=_timeout()).status_code == 200


def test_sammelangebot_gibt_seine_quellen_frei(daten):
    kunde = daten.kunde()
    a = _angebot(daten, kunde)
    b = _angebot(daten, kunde, status="sent")
    sammel = _kombinieren(daten, a["id"], b["id"])

    # Die Quelle selbst geht nicht - nur ueber das Sammelangebot.
    r = _loeschen(daten, a["id"])
    assert r.status_code == 409, r.text
    assert sammel["quote_number"] in r.json()["detail"]
    assert daten.lesen(f"/api/sales-quotes/{a['id']}")["status"] == "merged"

    r = _loeschen(daten, sammel["id"])
    assert r.status_code == 200, r.text
    assert r.json()["freigegeben"] == sorted([a["quote_number"], b["quote_number"]])
    assert not _gibt_es(daten, sammel["id"])

    quelle_a = daten.lesen(f"/api/sales-quotes/{a['id']}")
    quelle_b = daten.lesen(f"/api/sales-quotes/{b['id']}")
    assert (quelle_a["status"], quelle_b["status"]) == ("draft", "sent")
    assert quelle_a["merged_into"] is None and quelle_b["merged_into"] is None

    # Wieder im Ablauf: erneut kombinierbar, freigebbar, loeschbar.
    zweites = _kombinieren(daten, a["id"], b["id"])
    assert _loeschen(daten, zweites["id"]).status_code == 200
    r = daten.s.post(_url(f"/api/sales-quotes/{a['id']}/approve"), timeout=_timeout())
    assert r.status_code == 200, r.text
    assert _loeschen(daten, b["id"]).status_code == 200


def test_gewoehnliches_angebot_meldet_keine_freigabe(daten):
    angebot = daten.angebot()
    r = _loeschen(daten, angebot["id"])
    assert r.status_code == 200, r.text
    assert r.json()["freigegeben"] == []


def test_quelle_wechselt_ihren_status_nicht_per_put(daten):
    kunde = daten.kunde()
    a = _angebot(daten, kunde)
    b = _angebot(daten, kunde)
    sammel = _kombinieren(daten, a["id"], b["id"])

    for status in ("rejected", "draft", "sent"):
        r = daten.s.put(_url(f"/api/sales-quotes/{a['id']}"), json={"status": status},
                        timeout=_timeout())
        assert r.status_code == 409, (status, r.text)
        assert sammel["quote_number"] in r.json()["detail"]
    assert daten.lesen(f"/api/sales-quotes/{a['id']}")["status"] == "merged"

    # Unveraendert mitgeschickt (so speichert die Detailseite) bleibt erlaubt.
    voll = daten.lesen(f"/api/sales-quotes/{a['id']}")
    voll["notes"] = "Notiz an der Quelle"
    r = daten.s.put(_url(f"/api/sales-quotes/{a['id']}"), json=voll, timeout=_timeout())
    assert r.status_code == 200, r.text


def test_verschachtelt_wird_schrittweise_aufgeloest(daten):
    kunde = daten.kunde()
    a, b, c = (_angebot(daten, kunde) for _ in range(3))
    innen = _kombinieren(daten, a["id"], b["id"])
    aussen = _kombinieren(daten, innen["id"], c["id"])

    assert _loeschen(daten, innen["id"]).status_code == 409

    r = _loeschen(daten, aussen["id"])
    assert r.status_code == 200, r.text
    assert r.json()["freigegeben"] == sorted([innen["quote_number"], c["quote_number"]])
    assert daten.lesen(f"/api/sales-quotes/{innen['id']}")["status"] == "draft"
    assert daten.lesen(f"/api/sales-quotes/{a['id']}")["merged_into"] == innen["quote_number"]

    r = _loeschen(daten, innen["id"])
    assert r.status_code == 200, r.text
    assert r.json()["freigegeben"] == sorted([a["quote_number"], b["quote_number"]])


def test_bestelltes_sammelangebot_bleibt_samt_quellen(daten):
    kunde = daten.kunde()
    lieferant = daten.lieferant()

    def mit_lieferant():
        return [daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                               supplier_id=lieferant["id"], supplier_name=lieferant["name"])]

    a = _angebot(daten, kunde, positionen=mit_lieferant())
    b = _angebot(daten, kunde, positionen=mit_lieferant())
    sammel = _kombinieren(daten, a["id"], b["id"])
    daten.freigeben(sammel["id"])
    daten.bestellen(sammel["id"])

    r = _loeschen(daten, sammel["id"])
    assert r.status_code == 409, r.text
    for quelle in (a, b):
        q = daten.lesen(f"/api/sales-quotes/{quelle['id']}")
        assert (q["status"], q["merged_into"]) == ("merged", sammel["quote_number"])
