"""
`created_at` der Belege ist ein echtes Datum (AUDIT.md #88).

Ein Teil der Erzeuger schrieb `created_at` als ISO-Text, der andere als
datetime. Die Uebersichten sortieren in MongoDB absteigend nach `created_at`,
und MongoDB sortiert erst nach BSON-Typ: jedes Datum steht ueber jedem Text.
Ein Beleg aus der Schnellanlage (datetime) stand damit dauerhaft ueber allen
direkt angelegten Angeboten (Text), egal wie alt er war.

Drei Teile: ein Sucher ueber alle Einfuegestellen der Belegsammlungen, die
Migration gegen eine Wegwerf-Datenbank, und ein Integrationstest gegen die
laufende API.
"""
import ast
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
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30
MARKE = f"TEST88_{uuid.uuid4().hex[:8]}"

SAMMLUNGEN = {
    "sales_inquiries", "sales_quotes", "order_confirmations", "purchase_inquiries",
    "purchase_orders", "invoices", "incoming_invoices", "credit_notes",
    "dunning_processes", "delivery_notes",
    # Mahnlauf je Kunde (CLAUDE.md 5.6c) - sortiert neueste zuerst.
    "dunning_runs",
}


# ---------------------------------------------------------------------------
# Sucher
# ---------------------------------------------------------------------------

def _ist_text(wert: ast.AST, textnamen=frozenset()) -> bool:
    """`….isoformat()`, `str(…)`, ein Name wie `now_str`/`jetzt_iso` oder ein
    Name, dem in derselben Funktion ein Text-Datum zugewiesen wurde
    (`now = datetime.now(…).isoformat()`, seit 2026-11-24)."""
    if isinstance(wert, ast.Call):
        f = wert.func
        if isinstance(f, ast.Attribute) and f.attr in ("isoformat", "strftime"):
            return True
        if isinstance(f, ast.Name) and f.id == "str":
            return True
    if isinstance(wert, ast.Name) and (wert.id.endswith(("_str", "_iso"))
                                       or wert.id in textnamen):
        return True
    return isinstance(wert, ast.Constant) and isinstance(wert.value, str)


def _textnamen(funktion) -> set:
    """Namen, denen in der Funktion ein Text-Datum zugewiesen wird."""
    namen = set()
    for knoten in ast.walk(funktion):
        if (isinstance(knoten, ast.Assign) and len(knoten.targets) == 1
                and isinstance(knoten.targets[0], ast.Name)
                and isinstance(knoten.value, ast.Call) and _ist_text(knoten.value)):
            namen.add(knoten.targets[0].id)
    return namen


def _felder_im_dict(knoten, felder) -> list:
    if not isinstance(knoten, ast.Dict):
        return []
    return [v for k, v in zip(knoten.keys, knoten.values)
            if isinstance(k, ast.Constant) and k.value in felder]


def _text_datum_an_einfuegestellen(wurzel: Path = BACKEND, felder=("created_at",),
                                    sammlungen=SAMMLUNGEN, verzeichnisse=("routes",),
                                    mit_aenderungen=False):
    """Einfuegestellen, die eines der `felder` als Text in eine der
    `sammlungen` schreiben. Vorgabe: `created_at` der Belege (AUDIT.md #88);
    die Rechnungsdaten prueft `test_rechnung_entsteht_ohne_text_datum`.

    Gesehen werden `insert_one` (Dict direkt oder ueber einen Namen) und
    `insert_many` (Liste von Dicts, direkt oder ueber einen Namen); mit
    `mit_aenderungen` auch das `$set` von `update_one`/`update_many`
    (Stammdaten, seit 2026-11-24)."""
    funde = []
    methoden = {"insert_one", "insert_many"}
    if mit_aenderungen:
        methoden |= {"update_one", "update_many"}
    dateien = sorted(d for v in verzeichnisse for d in (wurzel / v).rglob("*.py"))
    for datei in dateien:
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for funktion in ast.walk(baum):
            if not isinstance(funktion, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            textnamen = _textnamen(funktion)
            # Was in dieser Funktion an `created_at` eines Namens geht.
            werte = {}
            for knoten in ast.walk(funktion):
                if isinstance(knoten, ast.Assign) and len(knoten.targets) == 1:
                    ziel = knoten.targets[0]
                    if isinstance(ziel, ast.Name) and isinstance(knoten.value, ast.Dict):
                        for v in _felder_im_dict(knoten.value, felder):
                            werte.setdefault(ziel.id, []).append(v)
                    if isinstance(ziel, ast.Name) and isinstance(knoten.value, ast.List):
                        for element in knoten.value.elts:
                            for v in _felder_im_dict(element, felder):
                                werte.setdefault(ziel.id, []).append(v)
                    if (isinstance(ziel, ast.Subscript) and isinstance(ziel.value, ast.Name)
                            and isinstance(ziel.slice, ast.Constant)
                            and ziel.slice.value in felder):
                        werte.setdefault(ziel.value.id, []).append(knoten.value)
            for knoten in ast.walk(funktion):
                if not (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                        and knoten.func.attr in methoden and knoten.args):
                    continue
                sammlung = knoten.func.value
                if not (isinstance(sammlung, ast.Attribute) and sammlung.attr in sammlungen):
                    continue
                if knoten.func.attr.startswith("update"):
                    if len(knoten.args) < 2 or not isinstance(knoten.args[1], ast.Dict):
                        continue
                    setzen = [v for k, v in zip(knoten.args[1].keys, knoten.args[1].values)
                              if isinstance(k, ast.Constant) and k.value == "$set"]
                    arg = setzen[0] if setzen else None
                else:
                    arg = knoten.args[0]
                kandidaten = []
                if isinstance(arg, ast.Dict):
                    kandidaten = _felder_im_dict(arg, felder)
                elif isinstance(arg, ast.List):
                    kandidaten = [v for e in arg.elts for v in _felder_im_dict(e, felder)]
                elif isinstance(arg, ast.Name):
                    kandidaten = werte.get(arg.id, [])
                if any(_ist_text(v, textnamen) for v in kandidaten):
                    funde.append(f"{datei.name}:{knoten.lineno} {funktion.name} -> {sammlung.attr}")
    return funde


def test_kein_beleg_entsteht_mit_text_datum():
    funde = _text_datum_an_einfuegestellen()
    assert not funde, "created_at als Text an einer Einfuegestelle:\n  " + "\n  ".join(funde)


#: Rechnungsdaten, mit denen MongoDB vergleicht (CLAUDE.md 5.10): Mahnwesen,
#: Mahnlauf und Dashboard filtern `due_date` per `$lt` gegen ein Datum - einen
#: Text findet der Vergleich nie. Die automatische Rechnung beim Warenausgang
#: schrieb beide bis 2026-11-10 als Text und fehlte damit im Mahnwesen.
RECHNUNGSDATEN = ("invoice_date", "due_date", "updated_at")


def test_rechnung_entsteht_ohne_text_datum():
    funde = _text_datum_an_einfuegestellen(felder=RECHNUNGSDATEN, sammlungen={"invoices"})
    assert not funde, ("Rechnungsdatum/Faelligkeit als Text an einer Einfuegestelle:\n  "
                       + "\n  ".join(funde))


def test_der_sucher_sieht_das_muster(tmp_path):
    """Direkt als Dict, ueber einen Namen, ueber eine Zuweisung - und eine
    Zahlung, die nur in ein Array geht, bleibt aussen vor."""
    quelle = '''
async def f(db):
    order = {"id": "x", "created_at": datetime.now(timezone.utc).isoformat()}
    await db.purchase_orders.insert_one(order)
async def g(db, now_str):
    doc = {"id": "y"}
    doc["created_at"] = now_str
    await db.invoices.insert_one(doc)
async def h(db):
    zahlung = {"created_at": datetime.now(timezone.utc).isoformat()}
    await db.invoices.update_one({}, {"$push": {"payments": zahlung}})
async def k(db):
    await db.sales_quotes.insert_one({"id": "z", "created_at": "2026-01-01"})
'''
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes" / "beispiel.py").write_text(quelle, encoding="utf-8")
    funde = _text_datum_an_einfuegestellen(tmp_path)
    assert [f.split(" ")[1] for f in funde] == ["f", "g", "k"], funde


def test_der_sucher_sieht_rechnungsdaten(tmp_path):
    """Der Stand der automatischen Rechnung vor 2026-11-10: `now_str` und
    `due.isoformat()` im Dokument. Ein datetime bleibt unbeanstandet, ebenso
    ein Text-Datum in einer anderen Sammlung."""
    quelle = '''
async def alt(db):
    now_str = datetime.now(timezone.utc).isoformat()
    due = datetime.now(timezone.utc)
    doc = {"id": "a", "invoice_date": now_str, "due_date": due.isoformat()}
    await db.invoices.insert_one(doc)
async def neu(db):
    jetzt = datetime.now(timezone.utc)
    await db.invoices.insert_one({"id": "b", "invoice_date": jetzt, "due_date": jetzt})
async def fremd(db):
    await db.incoming_invoices.insert_one({"id": "c", "due_date": "2026-01-01"})
'''
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes" / "beispiel.py").write_text(quelle, encoding="utf-8")
    funde = _text_datum_an_einfuegestellen(tmp_path, felder=RECHNUNGSDATEN,
                                          sammlungen={"invoices"})
    assert [f.split(" ")[1] for f in funde] == ["alt"], funde


#: Stammdaten (seit 2026-11-24, CLAUDE.md 5.10): die Kundenliste sortiert
#: `created_at` absteigend; ein Interessent aus `quick-create` (Text) stand
#: hinter allen anderen Kunden und fiel ab 2.000 Kunden aus der Liste.
#: Gesucht wird auch in `services/` (Lager-Kunde), in `insert_many`
#: (Seed des DB-Resets) und im `$set` (Interessent wird Kunde).
STAMMDATEN = {"customers", "suppliers"}
STAMMDATEN_FELDER = ("created_at", "updated_at")


def test_stammdaten_entstehen_ohne_text_datum():
    funde = _text_datum_an_einfuegestellen(
        felder=STAMMDATEN_FELDER, sammlungen=STAMMDATEN,
        verzeichnisse=("routes", "services"), mit_aenderungen=True)
    assert not funde, ("Datum der Stammdaten als Text an einer Schreibstelle:" + chr(10)
                       + "  " + (chr(10) + "  ").join(funde))


def test_der_sucher_sieht_stammdaten(tmp_path):
    """Die Staende vor 2026-11-24: `quick-create` ueber einen Namen `now`,
    der Seed als Liste, das `$set` beim Umwandeln zum Kunden. Ein datetime
    bleibt unbeanstandet, ebenso `$push` und eine fremde Sammlung."""
    quelle = '''
async def quick(db):
    now = datetime.now(timezone.utc).isoformat()
    kunde = {"id": "a", "created_at": now, "updated_at": now}
    await db.customers.insert_one(kunde)
async def seed(db):
    now = datetime.now(timezone.utc).isoformat()
    kunden = [{"id": "b", "created_at": now}, {"id": "c", "created_at": now}]
    await db.customers.insert_many(kunden)
    await db.suppliers.insert_many([{"id": "d", "updated_at": now}])
async def umwandeln(db):
    await db.customers.update_one({"id": "e"}, {"$set": {
        "customer_type": "kunde", "updated_at": datetime.now(timezone.utc).isoformat()}})
async def gut(db):
    now = datetime.now(timezone.utc)
    await db.customers.insert_one({"id": "f", "created_at": now, "updated_at": now})
    await db.suppliers.update_one({"id": "g"}, {"$set": {"updated_at": now}})
    await db.customers.update_one({"id": "h"}, {"$push": {"notes": {"updated_at": "x"}}})
async def fremd(db):
    await db.articles.insert_one({"id": "i", "created_at": "2026-01-01"})
'''
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "beispiel.py").write_text(quelle, encoding="utf-8")
    funde = _text_datum_an_einfuegestellen(
        tmp_path, felder=STAMMDATEN_FELDER, sammlungen=STAMMDATEN,
        verzeichnisse=("routes", "services"), mit_aenderungen=True)
    assert [f.split(" ")[1] for f in funde] == ["quick", "seed", "seed", "umwandeln"], funde


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def test_migration_stellt_um_und_ist_idempotent():
    from motor.motor_asyncio import AsyncIOMotorClient
    from scripts.migrate_beleg_dates import umstellen

    db_name = "wawi_beleg_datum_" + uuid.uuid4().hex[:8]

    async def ablauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=4000)
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            db = client[db_name]
            echt = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
            await db.sales_quotes.insert_many([
                {"id": "q1", "quote_number": "ANG-1", "created_at": "2026-03-01T10:00:00+00:00"},
                {"id": "q2", "quote_number": "ANG-2", "created_at": echt},
                {"id": "q3", "quote_number": "ANG-3", "created_at": "gestern"},
                {"id": "q4", "quote_number": "ANG-4", "created_at": "2026-03-02T10:00:00Z"},
            ])
            await db.invoices.insert_one({"id": "r1", "created_at": "2026-02-01T09:00:00.123456"})
            erster = await umstellen(db, ausgabe=lambda *_: None)
            zweiter = await umstellen(db, ausgabe=lambda *_: None)
            docs = {d["id"]: d async for d in db.sales_quotes.find({}, {"_id": 0})}
            rechnung = await db.invoices.find_one({"id": "r1"})
            # Nach der Umstellung sortiert Mongo wieder nach dem Alter.
            reihe = [d["id"] async for d in db.sales_quotes.find(
                {"created_at": {"$type": "date"}}).sort("created_at", -1)]
            await client.drop_database(db_name)
            return erster, zweiter, docs, rechnung, reihe
        finally:
            client.close()

    erster, zweiter, docs, rechnung, reihe = asyncio.run(ablauf())
    assert erster["sales_quotes"]["umgestellt"] == 2
    assert erster["invoices"]["umgestellt"] == 1
    assert [d["id"] for d in erster["sales_quotes"]["unlesbar"]] == ["q3"]
    assert isinstance(docs["q1"]["created_at"], datetime)
    assert isinstance(docs["q4"]["created_at"], datetime)
    assert docs["q3"]["created_at"] == "gestern"
    assert isinstance(rechnung["created_at"], datetime)
    assert reihe == ["q4", "q1", "q2"]
    assert sum(e["umgestellt"] for e in zweiter.values()) == 0


# ---------------------------------------------------------------------------
# Gegen die laufende API
# ---------------------------------------------------------------------------

braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    yield s
    try:
        from pymongo import MongoClient
        client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        kunden = [k["id"] for k in db.customers.find({"company": {"$regex": MARKE}}, {"id": 1})]
        for sammlung in ("sales_quotes", "purchase_orders", "order_confirmations"):
            db[sammlung].delete_many({"customer_id": {"$in": kunden}})
        db.customers.delete_many({"id": {"$in": kunden}})
        db.suppliers.delete_many({"name": {"$regex": MARKE}})
        client.close()
    except Exception:  # pragma: no cover
        pass


def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@braucht_api
def test_juengeres_angebot_steht_oben(session):
    """Erst ein Angebot aus der Schnellanlage (schrieb schon immer datetime),
    danach eines direkt angelegt (schrieb Text) - das juengere gehoert oben hin."""
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"{MARKE} GmbH", "first_name": "T", "last_name": "88"}).json()
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-{MARKE}", "name": f"{MARKE} Lieferant"}).json()
    alt = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "create_sales_quote": True,
        "items": [{"article_id": f"art-{MARKE}", "article_name": "Beutel alt", "quantity": 1000,
                   "purchase_price_per_1000": 10, "price_per_1000": 20}]})
    assert alt.status_code == 200, alt.text
    neu = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "items": [{
            "position_number": 1, "article_id": f"art-{MARKE}", "article_name": "Beutel neu",
            "quantity": 1000, "price_per_1000": 50, "staffed_prices": [{"quantity": 1000}]}]})
    assert neu.status_code in (200, 201), neu.text

    client, db = _mongo()
    try:
        gespeichert = db.sales_quotes.find_one({"id": neu.json()["id"]}, {"created_at": 1})
    finally:
        client.close()
    assert isinstance(gespeichert["created_at"], datetime), type(gespeichert["created_at"])

    liste = session.get(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT,
                        params={"q": MARKE}).json()
    assert len(liste) == 2, [q.get("quote_number") for q in liste]
    assert liste[0]["id"] == neu.json()["id"], "das juengere Angebot steht nicht oben"
