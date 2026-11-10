"""
Rechnungsdatum und Faelligkeit sind echte Daten (CLAUDE.md 5.10, 2026-11-10).

Mahnwesen (Arbeitsliste, Zusammenfassung, Mahnlauf) und die Dashboard-Kachel
filtern ``due_date`` per ``$lt`` gegen ein datetime. MongoDB vergleicht Text nie
mit einem Datum: eine Rechnung mit ``due_date`` als ISO-Text faellt aus jedem
dieser Filter. Genau so schrieb die **automatische Rechnung beim Warenausgang**
(``warehouse._auto_create_outgoing_invoice``) beide Felder bis 2026-11-10 - der
Normalweg im Betrieb. Ueber ``PUT /invoices/{id}`` kam ein Text-Datum aus dem
Rumpf ebenfalls roh in die Datenbank.

Teile:
* die automatische Rechnung ueber die ganze Kette bis "Abgeholt" - Daten in
  der Datenbank, danach im Mahnwesen;
* ``PUT /invoices/{id}`` mit Text-Daten, Unsinn und leerem "Bestellt am";
* die Migration ``scripts.migrate_rechnungsdaten`` gegen eine Wegwerf-Datenbank
  und gegen die laufende API.

Der Sucher ueber die Einfuegestellen steht in ``test_beleg_datum.py``.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

MARKE = f"TEST_RGDATUM_{uuid.uuid4().hex[:8]}"

braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
braucht_mongo = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")


def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), MARKE)
    yield d
    d.aufraeumen()


def _ueberfaellige_ids(s) -> set:
    r = s.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {z["invoice_id"] for z in r.json()}


# ---------------------------------------------------------------------------
# Automatische Rechnung beim Warenausgang
# ---------------------------------------------------------------------------

@braucht_api
@braucht_mongo
def test_automatische_rechnung_traegt_daten_und_erscheint_im_mahnwesen(daten):
    s = daten.s
    kette = daten.lieferkette()
    fracht_id = kette["fracht"]["id"]
    antwort = None
    for status in ("labeled", "ready", "picked_up"):
        antwort = s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                        json={"freight_id": fracht_id, "new_status": status})
        assert antwort.status_code == 200, antwort.text
    rid = antwort.json().get("invoice_id")
    assert rid, antwort.json()
    try:
        client, db = _mongo()
        try:
            doc = db.invoices.find_one({"id": rid})
            for feld in ("invoice_date", "due_date", "updated_at", "created_at"):
                assert isinstance(doc[feld], datetime), (feld, type(doc[feld]), doc[feld])
        finally:
            client.close()

        r = s.put(f"{BASE_URL}/api/invoices/{rid}/status", json={"status": "sent"},
                  timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        # Faellig seit gestern - als Datum, wie es die Anwendung jetzt schreibt.
        client, db = _mongo()
        try:
            db.invoices.update_one(
                {"id": rid},
                {"$set": {"due_date": datetime.now(timezone.utc) - timedelta(days=1)}})
        finally:
            client.close()
        assert rid in _ueberfaellige_ids(s), "automatische Rechnung fehlt im Mahnwesen"
    finally:
        s.delete(f"{BASE_URL}/api/invoices/{rid}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# PUT /invoices/{id}
# ---------------------------------------------------------------------------

@braucht_api
@braucht_mongo
def test_put_speichert_daten_als_datum(daten):
    s = daten.s
    kunde = daten.kunde()
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "items": [{"article_name": f"{MARKE} Beutel", "quantity": 1000,
                   "price_per_1000": 10, "total_price": 10}]})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    daten.merken(f"/api/invoices/{rid}")

    def gespeichert():
        client, db = _mongo()
        try:
            return db.invoices.find_one({"id": rid})
        finally:
            client.close()

    r = s.put(f"{BASE_URL}/api/invoices/{rid}", timeout=TIMEOUT, json={
        "due_date": "2026-12-01", "invoice_date": "2026-11-10T10:00:00+02:00",
        "ordered_date": "2026-10-13"})
    assert r.status_code == 200, r.text
    doc = gespeichert()
    assert doc["due_date"] == datetime(2026, 12, 1)            # 00:00 UTC
    assert doc["invoice_date"] == datetime(2026, 11, 10, 8, 0)  # nach UTC umgerechnet
    assert doc["ordered_date"] == datetime(2026, 10, 13)
    assert isinstance(doc["updated_at"], datetime)

    # Auch beim Anlegen: das Formular schickte ein leeres "Bestellt am" als "",
    # und jede neue Rechnung ohne dieses Datum scheiterte mit 422.
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "ordered_date": "",
        "items": [{"article_name": f"{MARKE} Beutel", "quantity": 1000,
                   "price_per_1000": 10, "total_price": 10}]})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/invoices/{r.json()['id']}")
    assert r.json().get("ordered_date") is None

    # Das Formular schickt ein leeres "Bestellt am" als "" - das heisst "keins".
    r = s.put(f"{BASE_URL}/api/invoices/{rid}", timeout=TIMEOUT, json={"ordered_date": ""})
    assert r.status_code == 200, r.text
    assert gespeichert()["ordered_date"] is None

    for feld, wert in (("due_date", "morgen"), ("invoice_date", "13.10.2026"),
                       ("due_date", ""), ("ordered_date", "irgendwann")):
        r = s.put(f"{BASE_URL}/api/invoices/{rid}", timeout=TIMEOUT, json={feld: wert})
        assert r.status_code == 422, (feld, wert, r.status_code, r.text)
    doc = gespeichert()
    assert doc["due_date"] == datetime(2026, 12, 1), "abgelehnter Wert wurde geschrieben"
    assert detail_ist_liste(r)


def detail_ist_liste(r) -> bool:
    detail = r.json().get("detail")
    return isinstance(detail, list) and detail and "loc" in detail[0]


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def _wegwerf(ablauf):
    """``ablauf(db)`` gegen eine eigene, danach geloeschte Datenbank."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_rgdatum_" + uuid.uuid4().hex[:8]

    async def lauf():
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

    return asyncio.run(lauf())


@braucht_mongo
def test_migration_stellt_um_und_ist_idempotent():
    from scripts.migrate_rechnungsdaten import im_mahnwesen, umstellen
    from routes.invoices import _ueberfaellig_filter

    echt = datetime(2026, 1, 5, 8, 0)

    async def ablauf(db):
        await db.invoices.insert_many([
            # Altbestand der automatischen Rechnung: beides Text, faellig
            {"id": "r1", "invoice_number": "AR-1", "status": "sent",
             "invoice_date": "2026-09-01T10:00:00.123456+00:00",
             "due_date": "2026-10-01T10:00:00+00:00",
             "updated_at": "2026-09-01T10:00:00+00:00", "created_at": echt},
            # reines Datum, Z-Endung, noch nicht faellig
            {"id": "r2", "invoice_number": "AR-2", "status": "sent",
             "invoice_date": "2026-09-01", "due_date": "2999-01-01T00:00:00Z",
             "ordered_date": "2026-08-30"},
            # Entwurf: faellig, aber nicht im Mahnwesen
            {"id": "r3", "invoice_number": "AR-3", "status": "draft",
             "invoice_date": "2026-09-01", "due_date": "2026-09-30"},
            # Storno: nie im Mahnwesen
            {"id": "r4", "invoice_number": "SR-4", "status": "sent", "is_storno": True,
             "invoice_date": "2026-09-01", "due_date": "2026-09-30"},
            # schon ein Datum - bleibt unberuehrt
            {"id": "r5", "invoice_number": "AR-5", "status": "sent",
             "invoice_date": echt, "due_date": echt},
            # unlesbar - bleibt stehen und wird gemeldet
            {"id": "r6", "invoice_number": "AR-6", "status": "overdue",
             "invoice_date": "gestern", "due_date": "2026-09-30"},
        ])
        zeilen = []
        probe = await umstellen(db, ausgabe=zeilen.append)
        nach_probe = await db.invoices.find_one({"id": "r1"})
        erster = await umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        zweiter = await umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        docs = {d["id"]: d async for d in db.invoices.find({}, {"_id": 0})}
        jetzt = datetime.now(timezone.utc)
        im_filter = sorted([d["id"] async for d in db.invoices.find(_ueberfaellig_filter(jetzt))])
        return probe, zeilen, nach_probe, erster, zweiter, docs, im_filter

    probe, zeilen, nach_probe, erster, zweiter, docs, im_filter = _wegwerf(ablauf)

    # Probelauf: meldet, schreibt nichts.
    assert nach_probe["due_date"] == "2026-10-01T10:00:00+00:00"
    assert probe["felder"] == erster["felder"]
    assert any("AR-1" in z and "due_date" in z for z in zeilen), zeilen

    # Je Feld umgestellt, reines Datum = 00:00 UTC.
    assert erster["felder"] == 11, erster  # r1: 3, r2: 3, r3: 2, r4: 2, r6: nur due_date
    assert docs["r1"]["due_date"] == datetime(2026, 10, 1, 10, 0)
    assert docs["r1"]["invoice_date"] == datetime(2026, 9, 1, 10, 0, 0, 123000)
    assert docs["r2"]["invoice_date"] == datetime(2026, 9, 1)
    assert docs["r2"]["ordered_date"] == datetime(2026, 8, 30)
    assert docs["r2"]["due_date"] == datetime(2999, 1, 1)
    assert docs["r5"]["due_date"] == echt

    # Unlesbar bleibt stehen und wird gemeldet; das lesbare Feld daneben wird umgestellt.
    assert docs["r6"]["invoice_date"] == "gestern"
    assert docs["r6"]["due_date"] == datetime(2026, 9, 30)
    assert [(u["nummer"], u["feld"]) for u in erster["unlesbar"]] == [("AR-6", "invoice_date")]

    # Im Mahnwesen sichtbar werden genau die faelligen, versendeten, keine Stornos -
    # dieselbe Menge wie der Filter des Mahnwesens nach der Umstellung.
    assert sorted(erster["sichtbar"]) == ["AR-1", "AR-6"]
    assert probe["sichtbar"] == erster["sichtbar"]
    assert sorted(docs[i]["invoice_number"] for i in im_filter if i != "r5") == ["AR-1", "AR-6"]

    # Zweiter Lauf: nichts mehr zu tun (der unlesbare Wert bleibt gemeldet).
    assert zweiter["felder"] == 0 and zweiter["sichtbar"] == []
    assert [(u["nummer"], u["feld"]) for u in zweiter["unlesbar"]] == [("AR-6", "invoice_date")]

    # Die Regel fuer "sichtbar" ist die des Mahnwesens.
    jetzt = datetime.now(timezone.utc)
    assert im_mahnwesen({"status": "overdue", "due_date": datetime(2026, 1, 1)}, jetzt)
    assert not im_mahnwesen({"status": "paid", "due_date": datetime(2026, 1, 1)}, jetzt)
    assert not im_mahnwesen({"status": "sent", "due_date": datetime(2999, 1, 1)}, jetzt)


@braucht_mongo
def test_migration_schreibt_nur_auf_den_gelesenen_text():
    """Aendert jemand das Feld zwischen Lesen und Schreiben, bleibt sein Wert."""
    from scripts import migrate_rechnungsdaten as m

    async def ablauf(db):
        await db.invoices.insert_one({"id": "r1", "invoice_number": "AR-1", "status": "sent",
                                      "due_date": "2026-10-01"})
        echte_suche = m._kandidaten

        async def dazwischen(db_, nur):
            docs = await echte_suche(db_, nur)
            await db_.invoices.update_one({"id": "r1"}, {"$set": {"due_date": "2026-12-24"}})
            return docs

        m._kandidaten = dazwischen
        try:
            ergebnis = await m.umstellen(db, anwenden=True, ausgabe=lambda *_: None)
        finally:
            m._kandidaten = echte_suche
        return ergebnis, await db.invoices.find_one({"id": "r1"})

    ergebnis, doc = _wegwerf(ablauf)
    assert doc["due_date"] == "2026-12-24"
    assert ergebnis["felder"] == 0
    assert ergebnis["uebersprungen"] == 1


@braucht_api
@braucht_mongo
def test_migration_holt_rechnung_ins_mahnwesen(daten):
    """Gegen die laufende API: eine Rechnung im Stand vor 2026-11-10 fehlt im
    Mahnwesen; nach der Migration steht sie dort."""
    from scripts.migrate_rechnungsdaten import umstellen

    kunde = daten.kunde()
    rid = str(uuid.uuid4())
    nummer = f"{MARKE}-ALT"
    client, db = _mongo()
    try:
        db.invoices.insert_one({
            "id": rid, "invoice_number": nummer, "invoice_type": "outgoing",
            "customer_id": kunde["id"], "customer_name": kunde["company"],
            "status": "sent", "payment_terms": "net_30",
            "items": [{"id": str(uuid.uuid4()), "article_name": f"{MARKE} Beutel",
                       "quantity": 1000, "price_per_1000": 100, "total_price": 100,
                       "tax_rate": 19}],
            "invoice_date": "2026-09-01T10:00:00+00:00",
            "due_date": "2026-10-01T10:00:00+00:00",
            "updated_at": "2026-09-01T10:00:00+00:00",
            "created_at": datetime(2026, 9, 1, 10, 0),
            "notes": MARKE,
        })
    finally:
        client.close()

    async def migrieren(anwenden):
        from motor.motor_asyncio import AsyncIOMotorClient
        mc = AsyncIOMotorClient(os.environ["MONGO_URL"])
        try:
            return await umstellen(mc[os.environ.get("DB_NAME", "business_central")],
                                   anwenden=anwenden, ausgabe=lambda *_: None,
                                   nur={"id": rid})
        finally:
            mc.close()

    try:
        assert rid not in _ueberfaellige_ids(daten.s), "Ausgangslage: Text-Datum ist unsichtbar"
        probe = asyncio.run(migrieren(False))
        assert probe["sichtbar"] == [nummer]
        assert rid not in _ueberfaellige_ids(daten.s), "der Probelauf hat geschrieben"

        erster = asyncio.run(migrieren(True))
        assert erster["felder"] == 3 and erster["sichtbar"] == [nummer]
        assert rid in _ueberfaellige_ids(daten.s)

        zweiter = asyncio.run(migrieren(True))
        assert zweiter["felder"] == 0 and zweiter["sichtbar"] == []
    finally:
        client, db = _mongo()
        try:
            db.invoices.delete_one({"id": rid})
        finally:
            client.close()


# ---------------------------------------------------------------------------
# Dashboard-Kachel "Ueberfaellig"
# ---------------------------------------------------------------------------

def test_dashboard_kachel_nutzt_die_regel_des_mahnwesens():
    """Eine Regel, nicht zwei: die Kachel ruft `_ueberfaellig_filter`."""
    quelle = (Path(__file__).resolve().parents[1] / "routes" / "dashboard.py").read_text(
        encoding="utf-8")
    rumpf = quelle.split("async def _ueberfaellige_rechnungen", 1)[1].split("\nasync def ", 1)[0]
    assert "_ueberfaellig_filter(" in rumpf
    assert '"status"' not in rumpf, "eigene Statusliste in der Kachel"


@braucht_api
@braucht_mongo
def test_dashboard_kachel_zaehlt_gemahnte_und_keine_stornos(daten):
    """Bis 2026-11-10 zaehlte die Kachel nur ``sent``: eine gemahnte Rechnung
    (``overdue``) fehlte, ein Storno-Beleg zaehlte mit."""
    kunde = daten.kunde()

    def kachel() -> int:
        r = daten.s.get(f"{BASE_URL}/api/dashboard", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        return r.json()["overdue_invoices"]

    def beleg(**felder) -> dict:
        return {"id": str(uuid.uuid4()), "invoice_number": f"{MARKE}-{uuid.uuid4().hex[:6]}",
                "invoice_type": "outgoing", "customer_id": kunde["id"],
                "payment_terms": "net_30", "items": [], "notes": MARKE,
                "invoice_date": datetime(2026, 9, 1, 10, 0),
                "due_date": datetime(2026, 10, 1, 10, 0),
                "created_at": datetime(2026, 9, 1, 10, 0), **felder}

    ids = []
    client, db = _mongo()
    try:
        vorher = kachel()
        for felder in ({"status": "overdue"}, {"status": "sent"}):
            doc = beleg(**felder)
            ids.append(doc["id"])
            db.invoices.insert_one(doc)
        assert kachel() == vorher + 2, "gemahnte Rechnung fehlt in der Kachel"
        for felder in ({"status": "sent", "is_storno": True}, {"status": "paid"},
                       {"status": "draft"}):
            doc = beleg(**felder)
            ids.append(doc["id"])
            db.invoices.insert_one(doc)
        assert kachel() == vorher + 2, "Storno, bezahlt oder Entwurf zaehlt als ueberfaellig"
    finally:
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
