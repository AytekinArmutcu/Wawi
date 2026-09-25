"""
Lagerpositionen und Bestandsbewegungen tragen die Nutzer-ID (AUDIT.md #141).

Abspalten, Auslagern, Zugangsbuchung und Bestandskorrektur schrieben den
**Namen** des Mitarbeiters (`nutzer_label`) in drei strukturierte Felder:
`packing_items.created_by`, `packing_items.stock_movements[].user` und
`order_confirmations.items[].stock_picks[].picked_by`. Ueberall sonst steht
dort die ID (CLAUDE.md 5.11, AUDIT.md #35). Die Auskunft suchte nach ID und
Adresse und fand die Namen nie; nach der Pseudonymisierung eines Mitarbeiters
(#90) blieben sie stehen.

Geprueft wird:

* ein **Sucher**: kein `nutzer_label`/`user_label` in einem dieser Felder,
  und jeder Aufruf aus den Routen reicht `user_id` durch,
* der **Dienst** auf einer Wegwerf-Datenbank: jeder Weg schreibt die ID, der
  Freitext behaelt den Namen,
* **Auskunft und Loeschen** finden die neuen Fundstellen,
* die **Migration** fuer den Altbestand (nur eindeutige Namen),
* die **API**: die Bewegungsliste liefert den Namen als `user_name` daneben.
"""
import ast
import asyncio
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
MONGO_URL = os.environ["MONGO_URL"]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

NUTZER_ID = "u-" + uuid.uuid4().hex[:8]
NAME = "Hans Lagermann"


# ---------------------------------------------------------------------------
# Sucher
# ---------------------------------------------------------------------------

_NAME_IM_FELD = re.compile(r'"(created_by|user|picked_by)"\s*:\s*(user_label|nutzer_label)')


def test_sucher_findet_die_alten_zeilen():
    assert _NAME_IM_FELD.search('        "created_by": user_label,')
    assert _NAME_IM_FELD.search('            "picked_by": user_label,')
    assert not _NAME_IM_FELD.search('        f"abgespalten durch {user_label}"')


def test_kein_name_in_einem_kennungsfeld():
    offen = []
    for datei in [*(BACKEND / "routes").glob("*.py"), *(BACKEND / "services").glob("*.py")]:
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if _NAME_IM_FELD.search(zeile):
                offen.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not offen, "Name statt ID:\n  " + "\n  ".join(offen)


DIENSTE = ("split_off_quantity", "perform_lager_pick", "book_stock_in", "correct_stock_quantity")


def test_jeder_aufruf_aus_den_routen_reicht_die_id_durch():
    """Ohne `user_id` schriebe der Dienst still `None` - wer war das, waere weg."""
    gefunden, ohne = 0, []
    for datei in (BACKEND / "routes").glob("*.py"):
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if isinstance(knoten, ast.Call) and getattr(knoten.func, "id", None) in DIENSTE:
                gefunden += 1
                if "user_id" not in {k.arg for k in knoten.keywords}:
                    ohne.append(f"{datei.name}:{knoten.lineno} {knoten.func.id}")
    assert gefunden >= 6, f"nur {gefunden} Aufrufe gefunden - Sucher pruefen"
    assert not ohne, f"ohne user_id: {ohne}"


# ---------------------------------------------------------------------------
# Dienst auf einer Wegwerf-Datenbank
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    async def _lauf():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        name = "wawi_nutzerid_test_" + uuid.uuid4().hex[:8]
        try:
            try:
                await client.admin.command("ping")
            except Exception as exc:  # pragma: no cover
                pytest.skip(f"Keine MongoDB erreichbar: {exc}")
            return await ablauf(client[name])
        finally:
            await client.drop_database(name)
            client.close()
    return asyncio.run(_lauf())


def test_jeder_lagerweg_schreibt_die_id():
    from services.logistics_service import (
        book_stock_in, correct_stock_quantity, ensure_warehouse_customer,
        perform_lager_pick, split_off_quantity,
    )

    async def ablauf(db):
        lager = await ensure_warehouse_customer(db)
        art = "art-" + uuid.uuid4().hex[:8]
        kunde = {"id": "k-" + uuid.uuid4().hex[:6], "company": "Kunde", "customer_number": "K-1"}
        await db.customers.insert_one(dict(kunde))
        wer = {"user_label": NAME, "user_id": NUTZER_ID}

        zugang = await book_stock_in(db, article_id=art, variant_id=None, quantity=1000,
                                     note=None, **wer)
        await correct_stock_quantity(db, packing_item_id=zugang["packing_item_id"],
                                     quantity=900, note=None, **wer)
        auslagerung = await perform_lager_pick(db, article_id=art, variant_id=None,
                                               quantity=300, customer_id=kunde["id"],
                                               transport_provider=None, **wer)
        kundenlos = {"id": "p-" + uuid.uuid4().hex[:6], "customer_id": kunde["id"],
                     "article_id": art, "status": "offen", "quantity_production": 500,
                     "quantity_packed": 500, "created_at": datetime.now(timezone.utc)}
        await db.packing_items.insert_one(dict(kundenlos))
        await split_off_quantity(db, packing_item_id=kundenlos["id"], quantity=200,
                                 target="lager", note=None, **wer)
        return (await db.packing_items.find({}, {"_id": 0}).to_list(100),
                zugang["packing_item_id"], auslagerung.get("new_item_id"))

    positionen, zugang_id, auslagerung_id = _mit_db(ablauf)
    nach_id = {p["id"]: p for p in positionen}
    zugang = nach_id[zugang_id]
    assert zugang["created_by"] == NUTZER_ID, "Zugangsbuchung"
    arten = {m["type"]: m for m in zugang["stock_movements"]}
    assert arten["correction"]["user"] == NUTZER_ID, "Korrektur"
    assert arten["out"]["user"] == NUTZER_ID, "Abgang beim Auslagern"
    assert nach_id[auslagerung_id]["created_by"] == NUTZER_ID, "neue Position beim Kunden"
    neu_im_lager = [p for p in positionen
                    if p["id"] not in (zugang_id, auslagerung_id)
                    and p.get("customer_id") == zugang["customer_id"]]
    assert neu_im_lager and neu_im_lager[0]["created_by"] == NUTZER_ID, "Abspalten ins Lager"
    # Der Freitext behaelt den Namen - dort gehoert er hin.
    assert any(NAME in (p.get("warehouse_notes") or "") for p in positionen)
    alles = repr(positionen)
    assert f"'created_by': '{NAME}'" not in alles and f"'user': '{NAME}'" not in alles


# ---------------------------------------------------------------------------
# Auskunft und Loeschen
# ---------------------------------------------------------------------------

def test_auskunft_und_loeschen_finden_die_neuen_fundstellen():
    from routes.helpers import auskunft, loeschen

    adresse = "hans.lager@firma-test.example.com"
    nutzer = {"id": NUTZER_ID, "email": adresse, "first_name": "Hans",
              "last_name": "Lagermann", "role": "employee", "is_active": True,
              "password_hash": "x"}

    async def ablauf(db):
        await db.users.insert_one(dict(nutzer))
        await db.packing_items.insert_one({
            "id": "p1", "created_by": "u-anders",
            "stock_movements": [{"type": "out", "quantity": -5, "user": NUTZER_ID}]})
        await db.order_confirmations.insert_one({
            "id": "ab1", "items": [
                {"id": "i1", "stock_picks": [{"quantity": 5, "picked_by": adresse},
                                             {"quantity": 1, "picked_by": "u-anders"}]},
                {"id": "i2"}]})
        daten, _ = await auskunft.sammle(db, auskunft.MITARBEITER, [NUTZER_ID, adresse])
        await loeschen.loesche_mitarbeiter(db, dict(nutzer))
        return daten, await db.order_confirmations.find_one({"id": "ab1"}, {"_id": 0})

    daten, ab = _mit_db(ablauf)
    assert "packing_items" in daten, "Bestandsbewegung fehlt in der Auskunft"
    assert "order_confirmations" in daten, "Auslagerung der AB fehlt in der Auskunft"
    entnahmen = ab["items"][0]["stock_picks"]
    assert entnahmen[0]["picked_by"] == NUTZER_ID, "Adresse im verschachtelten Verlauf blieb"
    assert entnahmen[1]["picked_by"] == "u-anders"


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------

def test_migration_stellt_nur_eindeutige_namen_um():
    from scripts.migrate_nutzer_namen import migriere

    async def ablauf(db):
        await db.users.insert_many([
            {"id": NUTZER_ID, "first_name": "Hans", "last_name": "Lagermann", "email": "h@x.example.com"},
            {"id": "u-a", "first_name": "Max", "last_name": "Doppel", "email": "a@x.example.com"},
            {"id": "u-b", "first_name": "Max", "last_name": "Doppel", "email": "b@x.example.com"},
        ])
        await db.packing_items.insert_many([
            {"id": "p1", "created_by": NAME,
             "stock_movements": [{"user": NAME}, {"user": "Max Doppel"}, {"user": "u-a"}]},
            {"id": "p2", "created_by": "Unbekannte Person"},
            {"id": "p3", "created_by": "u-b"},
        ])
        await db.order_confirmations.insert_one(
            {"id": "ab1", "items": [{"stock_picks": [{"picked_by": NAME}]}]})
        probe = await migriere(db, probelauf=True)
        unveraendert = await db.packing_items.find_one({"id": "p1"}, {"_id": 0})
        erster = await migriere(db, probelauf=False)
        zweiter = await migriere(db, probelauf=False)
        return (probe, unveraendert, erster, zweiter,
                await db.packing_items.find({}, {"_id": 0}).to_list(10),
                await db.order_confirmations.find_one({"id": "ab1"}, {"_id": 0}))

    probe, unveraendert, erster, zweiter, positionen, ab = _mit_db(ablauf)
    assert unveraendert["created_by"] == NAME, "der Probelauf hat geschrieben"
    assert erster["geaendert"] == {"packing_items": 1, "order_confirmations": 1}
    assert zweiter["geaendert"] == {"packing_items": 0, "order_confirmations": 0}
    p = {x["id"]: x for x in positionen}
    assert p["p1"]["created_by"] == NUTZER_ID
    assert [m["user"] for m in p["p1"]["stock_movements"]] == [NUTZER_ID, "Max Doppel", "u-a"]
    assert p["p2"]["created_by"] == "Unbekannte Person"
    assert p["p3"]["created_by"] == "u-b"
    assert ab["items"][0]["stock_picks"][0]["picked_by"] == NUTZER_ID
    assert set(erster["offen"]) == {"Max Doppel", "Unbekannte Person"}


# ---------------------------------------------------------------------------
# API: der Name kommt beim Lesen dazu
# ---------------------------------------------------------------------------

@braucht_api
def test_die_bewegungsliste_nennt_den_namen():
    from pymongo import MongoClient

    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=30)
    assert r.status_code == 200, r.text
    ich = r.json()["user"]
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    erwartet = f"{ich.get('first_name') or ''} {ich.get('last_name') or ''}".strip()

    client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    lager = db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
    if not lager:
        s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=30)
        lager = db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
    art = "art-TEST141" + uuid.uuid4().hex[:6]
    los_id = "p-TEST141" + uuid.uuid4().hex[:6]
    db.packing_items.insert_one({
        "id": los_id, "customer_id": lager["id"], "customer_name": "Eigenes Lager",
        "article_id": art, "variant_id": None, "article_name": "Testbeutel 141",
        "status": "offen", "quantity_production": 90, "quantity_packed": 90,
        "created_by": ich["id"], "created_at": datetime.now(timezone.utc),
        "stock_movements": [{"type": "correction", "quantity": -10, "text": "Test",
                             "user": ich["id"], "created_at": datetime.now(timezone.utc)}],
    })
    try:
        r = s.get(f"{BASE_URL}/api/internal-warehouse-stock", timeout=60)
        assert r.status_code == 200, r.text
        zeile = next(z for z in r.json()["items"] if z.get("article_id") == art)
        bewegungen = zeile["movements"]
        assert bewegungen and all(b["user"] == ich["id"] for b in bewegungen)
        assert all(b.get("user_name") == erwartet for b in bewegungen), bewegungen
    finally:
        db.packing_items.delete_one({"id": los_id})
        client.close()
