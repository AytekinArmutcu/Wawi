"""
Das Musterlager in Auskunft und Loeschen (2026-12-09).

Am Muster stehen Name und Kennung des Kunden und des Lieferanten, an den
Bewegungen der Kunde, an den ein Muster ging. Bis dahin kannten weder die
Auskunft nach Art. 15 noch das Loeschen diese Stellen: die Auskunft fuer
Kunde und Lieferant nannte ihre Muster nicht, und ein geloeschter Kunde stand
am Muster weiter mit Namen.

Entschieden vom Nutzer:

* beim Loeschen gehen Name und Kennung, **das Muster und sein Bestand
  bleiben**; es haelt die Person nicht fest;
* die Auskunft nennt die Ware und die Buchungen, ohne Lagerplatz, Notiz und
  ohne Angaben ueber andere;
* fuer frueher Geloeschte gibt es `scripts/repair_muster_geloeschte.py`.

Geprueft gegen eine eigene Wegwerf-Datenbank, nie gegen `DB_NAME`. Die Wege
ueber die API stehen in `test_samples.py`.
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-testimport-0123456789abcdef")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import SampleMovement  # noqa: E402
from routes.helpers import auskunft, loeschen  # noqa: E402
from scripts.repair_muster_geloeschte import reparieren  # noqa: E402
from services.sample_service import herkunft_entfernen  # noqa: E402

JETZT = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_muster_dsgvo_" + uuid.uuid4().hex[:8]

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


async def _bestand(db):
    """Zwei Muster. Das erste stammt aus Ware von Alpha (erste Buchung) und
    Beta, von zwei Lieferanten; eines davon ging an Gamma."""
    await db.sample_articles.insert_many([
        {"id": "m-1", "property_hash": "h1", "article_name": "Flachbeutel", "variant_number": "1234567",
         "width": 200.0, "length": 300.0, "material": "ldpe", "quantity": 280,
         "customer_id": "k-alpha", "customer_name": "Alpha GmbH", "customer_ids": ["k-alpha", "k-beta"],
         "supplier_id": "l-eins", "supplier_name": "Folien Eins", "supplier_ids": ["l-eins", "l-zwei"],
         "source_order_numbers": ["BEST-1", "BEST-2"], "location": "Regal B", "notes": "fuer Herrn Meier",
         "created_at": JETZT, "updated_at": JETZT},
        {"id": "m-2", "property_hash": "h2", "article_name": "Versandtasche", "quantity": 50,
         "customer_id": "k-beta", "customer_name": "Beta KG", "customer_ids": ["k-beta"],
         "supplier_id": "l-zwei", "supplier_name": "Folien Zwei", "supplier_ids": ["l-zwei"],
         "source_order_numbers": ["BEST-3"], "created_at": JETZT, "updated_at": JETZT},
    ])
    await db.sample_movements.insert_many([
        {"id": "b-1", "sample_id": "m-1", "movement_type": "in", "quantity": 200, "quantity_after": 200,
         "source_order_number": "BEST-1", "supplier_id": "l-eins", "supplier_name": "Folien Eins",
         "origin_customer_id": "k-alpha", "note": "Messe", "created_at": JETZT},
        {"id": "b-2", "sample_id": "m-1", "movement_type": "in", "quantity": 100, "quantity_after": 300,
         "source_order_number": "BEST-2", "supplier_id": "l-zwei", "supplier_name": "Folien Zwei",
         "origin_customer_id": "k-beta", "created_at": JETZT},
        {"id": "b-3", "sample_id": "m-1", "movement_type": "out", "quantity": 20, "quantity_after": 280,
         "customer_id": "k-gamma", "customer_name": "Gamma AG", "note": "nach Telefonat", "created_at": JETZT},
    ])


def _alles(wert) -> str:
    return repr(wert)


# ---------------------------------------------------------------------------
# Die Auskunft
# ---------------------------------------------------------------------------

def test_tabellen_fuehren_das_musterlager_als_verweis():
    for tabelle, felder in ((auskunft.KUNDE, {"sample_articles": ("customer_id", "customer_ids"),
                                              "sample_movements": ("customer_id", "origin_customer_id")}),
                            (auskunft.LIEFERANT, {"sample_articles": ("supplier_id", "supplier_ids"),
                                                  "sample_movements": ("supplier_id",)})):
        for sammlung, erwartet in felder.items():
            stelle = next(f for f in tabelle if f.sammlung == sammlung)
            assert stelle.felder == erwartet
            # Ein Muster haelt die Person nicht fest und wird beim Loeschen
            # nicht wie ein Beleg bereinigt - das macht `herkunft_entfernen`.
            assert stelle.verweis is True
            assert stelle.nur, "ohne Positivliste ginge jedes Feld des Musters hinaus"


def test_positivlisten_nennen_keine_namen_und_nichts_internes():
    verboten = {"customer_id", "customer_name", "customer_ids", "supplier_id", "supplier_name",
                "supplier_ids", "origin_customer_id", "location", "notes", "note",
                "created_by", "created_by_email", "property_hash"}
    assert not verboten & set(auskunft.MUSTER_IN_DER_AUSKUNFT)
    assert not verboten & set(auskunft.MUSTERBEWEGUNG_IN_DER_AUSKUNFT)


def test_kundenauskunft_nennt_die_muster_ohne_andere():
    """Beta ist der **zweite** Kunde des ersten Musters: `customer_name` dort
    ist Alpha. Der Name eines anderen Kunden gehoert nicht in seine Auskunft."""
    async def ablauf(db):
        await _bestand(db)
        return await auskunft.sammle(db, auskunft.KUNDE, ["k-beta"])

    daten, unvollstaendig = _mit_db(ablauf)
    assert not unvollstaendig
    muster = daten["sample_articles"]["eintraege"]
    assert sorted(m["id"] for m in muster) == ["m-1", "m-2"]
    assert muster[0]["article_name"] and "quantity" in muster[0]
    # Aus seiner Ware zugebucht - gefunden ueber `origin_customer_id`.
    assert [b["id"] for b in daten["sample_movements"]["eintraege"]] == ["b-2"]
    text = _alles(daten)
    for fremd in ("Alpha", "Gamma", "Folien", "Regal B", "Herrn Meier", "k-alpha", "l-eins", "Telefonat"):
        assert fremd not in text, fremd


def test_kundenauskunft_nennt_muster_die_an_ihn_gingen():
    async def ablauf(db):
        await _bestand(db)
        return await auskunft.sammle(db, auskunft.KUNDE, ["k-gamma"])

    daten, _ = _mit_db(ablauf)
    assert "sample_articles" not in daten, "aus seiner Ware stammt kein Muster"
    bewegung = daten["sample_movements"]["eintraege"]
    assert [(b["id"], b["movement_type"], b["quantity"]) for b in bewegung] == [("b-3", "out", 20)]
    assert "note" not in bewegung[0] and "customer_name" not in bewegung[0]


def test_lieferantenauskunft_nennt_muster_ohne_kunden():
    async def ablauf(db):
        await _bestand(db)
        return await auskunft.sammle(db, auskunft.LIEFERANT, ["l-zwei"])

    daten, _ = _mit_db(ablauf)
    assert sorted(m["id"] for m in daten["sample_articles"]["eintraege"]) == ["m-1", "m-2"]
    assert [b["id"] for b in daten["sample_movements"]["eintraege"]] == ["b-2"]
    text = _alles(daten)
    for fremd in ("Alpha", "Beta", "Gamma", "k-beta", "Folien Eins", "Regal B"):
        assert fremd not in text, fremd


# ---------------------------------------------------------------------------
# Das Loeschen
# ---------------------------------------------------------------------------

def test_kunde_verschwindet_vom_muster_das_muster_bleibt():
    async def ablauf(db):
        await _bestand(db)
        erster = await herkunft_entfernen(db, kunde_id="k-alpha")
        zweiter = await herkunft_entfernen(db, kunde_id="k-alpha")
        return (erster, zweiter,
                await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10),
                await db.sample_movements.find({}, {"_id": 0}).sort("id", 1).to_list(10))

    erster, zweiter, muster, bewegungen = _mit_db(ablauf)
    assert erster == {"muster": 1, "bewegungen": 1}
    assert zweiter == {"muster": 0, "bewegungen": 0}, "idempotent"
    m1, m2 = muster
    assert (m1["customer_id"], m1["customer_name"]) == (None, None)
    assert m1["customer_ids"] == ["k-beta"], "der andere Kunde bleibt"
    assert m1["quantity"] == 280 and m1["source_order_numbers"] == ["BEST-1", "BEST-2"]
    assert m1["supplier_name"] == "Folien Eins", "der Lieferant ist nicht geloescht worden"
    assert m2["customer_name"] == "Beta KG"
    assert bewegungen[0]["origin_customer_id"] is None and bewegungen[0]["quantity"] == 200
    assert bewegungen[1]["origin_customer_id"] == "k-beta"
    assert bewegungen[2]["customer_name"] == "Gamma AG"


def test_kunde_nur_in_der_liste_und_als_empfaenger():
    async def ablauf(db):
        await _bestand(db)
        beta = await herkunft_entfernen(db, kunde_id="k-beta")
        gamma = await herkunft_entfernen(db, kunde_id="k-gamma")
        return (beta, gamma,
                await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10),
                await db.sample_movements.find_one({"id": "b-3"}, {"_id": 0}))

    beta, gamma, muster, entnahme = _mit_db(ablauf)
    assert beta == {"muster": 2, "bewegungen": 1}
    assert gamma == {"muster": 0, "bewegungen": 1}
    assert muster[0]["customer_ids"] == ["k-alpha"] and muster[0]["customer_name"] == "Alpha GmbH"
    assert (muster[1]["customer_id"], muster[1]["customer_name"], muster[1]["customer_ids"]) == (None, None, [])
    # Die Entnahme bleibt als Buchung stehen, nur ohne Empfaenger.
    assert (entnahme["customer_id"], entnahme["customer_name"]) == (None, None)
    assert entnahme["quantity"] == 20 and entnahme["quantity_after"] == 280


def test_lieferant_verschwindet_vom_muster():
    async def ablauf(db):
        await _bestand(db)
        ergebnis = await herkunft_entfernen(db, lieferant_id="l-zwei")
        return (ergebnis,
                await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10),
                await db.sample_movements.find_one({"id": "b-2"}, {"_id": 0}))

    ergebnis, muster, zubuchung = _mit_db(ablauf)
    assert ergebnis == {"muster": 2, "bewegungen": 1}
    assert muster[0]["supplier_ids"] == ["l-eins"] and muster[0]["supplier_name"] == "Folien Eins"
    assert (muster[1]["supplier_id"], muster[1]["supplier_name"]) == (None, None)
    assert (zubuchung["supplier_id"], zubuchung["supplier_name"]) == (None, None)
    assert zubuchung["origin_customer_id"] == "k-beta", "der Kunde ist nicht geloescht worden"


def test_ohne_kennung_geschieht_nichts():
    async def ablauf(db):
        await _bestand(db)
        ergebnis = await herkunft_entfernen(db)
        return ergebnis, await db.sample_articles.count_documents({"customer_name": {"$ne": None}})

    assert _mit_db(ablauf) == ({"muster": 0, "bewegungen": 0}, 2)


def test_ein_muster_haelt_den_kunden_nicht_fest():
    """Ein Kunde, an dem nur ein Muster haengt, wird wirklich geloescht - und
    das Muster verliert seinen Namen, bleibt aber im Bestand."""
    async def ablauf(db):
        await _bestand(db)
        kunde = {"id": "k-alpha", "customer_number": "K-1", "company": "Alpha GmbH"}
        await db.customers.insert_one(dict(kunde))
        antwort = await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde, fundstellen=auskunft.KUNDE,
            werte=["k-alpha", "K-1"], pseudonym=loeschen.kunde_pseudonym)
        return (antwort, await db.customers.count_documents({"id": "k-alpha"}),
                await db.sample_articles.find_one({"id": "m-1"}, {"_id": 0}))

    antwort, noch_da, muster = _mit_db(ablauf)
    assert antwort["art"] == "geloescht" and noch_da == 0
    assert antwort["muster"] == {"muster": 1, "bewegungen": 1}
    assert muster["customer_name"] is None and muster["quantity"] == 280


def test_auch_ein_gesperrter_kunde_verschwindet_vom_muster():
    """Haengt ein Beleg an ihm, bleibt der Stammsatz gesperrt stehen. Am
    Muster gibt es keine Aufbewahrungspflicht - dort geht der Name trotzdem."""
    async def ablauf(db):
        await _bestand(db)
        kunde = {"id": "k-alpha", "customer_number": "K-1", "company": "Alpha GmbH"}
        await db.customers.insert_one(dict(kunde))
        await db.invoices.insert_one({"id": "r-1", "customer_id": "k-alpha", "created_at": JETZT})
        antwort = await loeschen.loesche_geschaeftspartner(
            db, sammlung="customers", satz=kunde, fundstellen=auskunft.KUNDE,
            werte=["k-alpha", "K-1"], pseudonym=loeschen.kunde_pseudonym)
        return antwort, await db.sample_articles.find_one({"id": "m-1"}, {"_id": 0})

    antwort, muster = _mit_db(ablauf)
    assert antwort["art"] == "pseudonymisiert"
    assert "sample_articles" not in antwort["belege"], "ein Muster zaehlt nicht als Beleg"
    assert antwort["muster"] == {"muster": 1, "bewegungen": 1}
    assert (muster["customer_id"], muster["customer_name"]) == (None, None)


def test_lieferant_loeschen_raeumt_das_muster_auf():
    async def ablauf(db):
        await _bestand(db)
        lieferant = {"id": "l-eins", "name": "Folien Eins"}
        await db.suppliers.insert_one(dict(lieferant))
        antwort = await loeschen.loesche_geschaeftspartner(
            db, sammlung="suppliers", satz=lieferant, fundstellen=auskunft.LIEFERANT,
            werte=["l-eins"], pseudonym=loeschen.lieferant_pseudonym)
        return antwort, await db.sample_articles.find_one({"id": "m-1"}, {"_id": 0})

    antwort, muster = _mit_db(ablauf)
    assert antwort["art"] == "geloescht"
    assert antwort["muster"] == {"muster": 1, "bewegungen": 1}
    assert (muster["supplier_id"], muster["supplier_name"], muster["supplier_ids"]) == (None, None, ["l-zwei"])


# ---------------------------------------------------------------------------
# Neue Zubuchungen merken sich die Herkunft
# ---------------------------------------------------------------------------

def test_zubuchung_fuehrt_den_kunden_als_kennung():
    """Darueber findet die Auskunft die Zubuchung. Nur die ID - `customer_id`
    bleibt das Ziel einer Entnahme."""
    import inspect
    from services import sample_service
    assert "origin_customer_id" in SampleMovement.model_fields
    assert "origin_customer_id=customer_id," in inspect.getsource(sample_service.book_sample_in)


# ---------------------------------------------------------------------------
# Der Altbestand
# ---------------------------------------------------------------------------

async def _mit_staemmen(db):
    """Alpha gibt es noch, Beta ist gesperrt, Gamma und der Lieferant Eins
    sind ganz geloescht."""
    await _bestand(db)
    await db.customers.insert_many([
        {"id": "k-alpha", "company": "Alpha GmbH", "geloescht_am": None},
        {"id": "k-beta", "company": "Beta KG", "geloescht_am": JETZT},
    ])
    await db.suppliers.insert_one({"id": "l-zwei", "name": "Folien Zwei"})


def test_probelauf_schreibt_nichts_und_nennt_keinen_namen():
    zeilen = []

    async def ablauf(db):
        await _mit_staemmen(db)
        vorher = await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10)
        ergebnis = await reparieren(db, anwenden=False, ausgabe=zeilen.append)
        return ergebnis, vorher == await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10)

    ergebnis, unveraendert = _mit_db(ablauf)
    assert unveraendert
    assert (ergebnis["kunden"], ergebnis["lieferanten"]) == (2, 1)   # Beta, Gamma; Eins
    protokoll = "\n".join(zeilen)
    assert "k-beta (Stammsatz gesperrt)" in protokoll and "k-gamma (Stammsatz geloescht)" in protokoll
    assert "l-eins (Stammsatz geloescht)" in protokoll
    assert "k-alpha" not in protokoll and "l-zwei" not in protokoll
    for name in ("Beta KG", "Gamma AG", "Folien Eins", "Alpha"):
        assert name not in protokoll, "das Protokoll nennt nur Kennungen"


def test_apply_bereinigt_und_ist_idempotent():
    async def ablauf(db):
        await _mit_staemmen(db)
        erster = await reparieren(db, anwenden=True, ausgabe=lambda _z: None)
        zweiter = await reparieren(db, anwenden=True, ausgabe=lambda _z: None)
        return (erster, zweiter,
                await db.sample_articles.find({}, {"_id": 0}).sort("id", 1).to_list(10),
                await db.sample_movements.find({}, {"_id": 0}).sort("id", 1).to_list(10))

    erster, zweiter, muster, bewegungen = _mit_db(ablauf)
    assert erster["kunden"] == 2 and erster["lieferanten"] == 1
    assert zweiter == {"kunden": 0, "lieferanten": 0, "muster": 0, "bewegungen": 0}
    m1, m2 = muster
    # Alpha und der Lieferant Zwei gibt es noch - sie bleiben stehen.
    assert (m1["customer_name"], m1["customer_ids"]) == ("Alpha GmbH", ["k-alpha"])
    assert (m1["supplier_id"], m1["supplier_ids"]) == (None, ["l-zwei"])
    assert (m2["customer_id"], m2["customer_name"]) == (None, None)
    assert m2["supplier_name"] == "Folien Zwei"
    assert [m["quantity"] for m in muster] == [280, 50], "der Bestand bleibt"
    assert bewegungen[2]["customer_name"] is None and bewegungen[2]["quantity"] == 20
