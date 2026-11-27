"""
`scripts/repair_preiszeilen_kalkulation` (CLAUDE.md 5.4, 2026-11-27) gegen
eine Wegwerf-Datenbank: Verschachtelung abschneiden, Text -> Zahl,
Kalkulationsnamen eindeutig zurueckfuehren (mehrdeutig/freigegeben nur
melden), Probelauf schreibt nicht, zweiter Lauf hat nichts zu tun.
"""
import asyncio
import copy
import json
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

braucht_mongo = pytest.mark.skipif(not os.environ.get("MONGO_URL"), reason="MONGO_URL fehlt")

ZUORDNUNG = [
    {"calc_type": "PE Reg.", "product_types": ["pe_recycled"]},
    {"calc_type": "Kraft Pap.", "product_types": ["paper"]},
    {"calc_type": "LDPE", "product_types": ["ldpe_natur"]},
]


def _wegwerf(ablauf):
    """``ablauf(db)`` gegen eine eigene, danach geloeschte Datenbank."""
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_preiszeilen_" + uuid.uuid4().hex[:8]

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


def _zeile(mat, dicke, menge, ek, **extra):
    z = {"id": uuid.uuid4().hex, "material": mat, "material_thickness": dicke,
         "compound_materials": [], "quantity": menge, "is_base": False,
         "supplier_id": "a", "purchase_price_per_1000": ek}
    z.update(extra)
    return z


VERSCHACHTELT = {"folientyp": "FLACHBEUTEL", "_itemIndex": 0,
                 "_variants": [{"price_calculation": {"_variants": [{"x": "y" * 50}]}}],
                 "result": {"program": "1,23"}}

EA_1 = {"id": "ea1", "inquiry_number": "EA-1", "status": "draft", "items": [{
    "position_number": 1, "material": "pe_recycled", "material_thickness": 50,
    "material_alternatives": [{"material": "paper", "material_thickness": 80,
                               "compound_materials": [{"material": "pe_recycled", "thickness": 20}]}],
    "price_calculation": dict(VERSCHACHTELT),
    "variants": [
        _zeile("PE Reg.", "50", "10000", "40", is_base=True, price_calculation=dict(VERSCHACHTELT)),
        _zeile("PE Reg.", "50", "20000", "35"),
        _zeile("Kraft Pap.", "80", "10000", "60", compound_materials=[{"material": "PE Reg.", "thickness": "20"}]),
        _zeile("Kraft Pap.", "80", "20000", "abc", compound_materials=[{"material": "PE Reg.", "thickness": "20"}]),
    ]}]}

# mehrdeutig („LDPE“ = ldpe und, ueber die Zuordnung, ldpe_natur, beide 50)
# und eine Staerke, die zu keinem Material passt
EA_2 = {"id": "ea2", "inquiry_number": "EA-2", "status": "draft", "items": [{
    "position_number": 1, "material": "ldpe", "material_thickness": 50,
    "material_alternatives": [{"material": "ldpe_natur", "material_thickness": 50},
                              {"material": "pe_recycled", "material_thickness": 30}],
    "variants": [
        _zeile("LDPE", 50, 10000, 40.0),
        _zeile("PE Reg.", 45, 10000, 40.0),
        _zeile("pe_recycled", 30, 10000, 42.0),
    ]}]}

# schon in Ordnung
EA_3 = {"id": "ea3", "inquiry_number": "EA-3", "status": "draft", "items": [{
    "position_number": 1, "material": "pe_recycled", "material_thickness": 50,
    "variants": [_zeile("pe_recycled", 50, 10000, 40.0, price_calculation={"result": {}, "eingaben": {}})]}]}

# freigegeben mit dem Hauptmaterial: die geltende Zeile wechselt durch die Reparatur
ANG_1 = {"id": "q1", "quote_number": "ANG-1", "status": "approved", "items": [{
    "position_number": 1, "material": "pe_recycled", "material_thickness": 50,
    "material_alternatives": [{"material": "paper", "material_thickness": 80}],
    "quantity": 10000, "selected_quantity": 20000, "approved": True, "selected_material_alt": -1,
    "variants": [
        _zeile("PE Reg.", 50, 10000, 40.0, is_base=True, selected_vk_per_1000=100.0),
        _zeile("Kraft Pap.", 80, 20000, 55.0, selected_vk_per_1000=110.0, supplier_id="b"),
        _zeile("PE Reg.", 50, 20000, 35.0, selected_vk_per_1000=90.0),
    ]}]}

# AB, freigegeben mit Alternative: Hauptfelder = paper, das Original ist weg
AB_1 = {"id": "ab1", "confirmation_number": "AB-1", "status": "draft", "items": [{
    "position_number": 1, "material": "paper", "material_thickness": 80,
    "material_alternatives": [{"material": "paper", "material_thickness": 80}],
    "quantity": 20000, "selected_quantity": 20000, "approved": True, "selected_material_alt": 0,
    "variants": [
        _zeile("PE Reg.", "50", "20000", 35.0, is_base=True, selected_vk_per_1000=90.0),
        _zeile("Kraft Pap.", "80", "20000", 55.0, selected_vk_per_1000=110.0),
    ]}]}


async def _einfuegen(db):
    await db.purchase_inquiries.insert_many([copy.deepcopy(d) for d in (EA_1, EA_2, EA_3)])
    await db.sales_quotes.insert_one(copy.deepcopy(ANG_1))
    await db.order_confirmations.insert_one(copy.deepcopy(AB_1))


async def _alle(db):
    aus = {}
    for sammlung in ("purchase_inquiries", "sales_quotes", "order_confirmations"):
        async for d in db[sammlung].find({}, {"_id": 0}):
            aus[d["id"]] = d
    return aus


@braucht_mongo
def test_probe_apply_und_zweiter_lauf():
    from scripts.repair_preiszeilen_kalkulation import reparieren

    async def ablauf(db):
        await _einfuegen(db)
        zeilen = []
        probe = await reparieren(db, ausgabe=zeilen.append, zuordnung=ZUORDNUNG)
        nach_probe = await _alle(db)
        erster = await reparieren(db, anwenden=True, ausgabe=lambda *_: None, zuordnung=ZUORDNUNG)
        docs = await _alle(db)
        zweiter_zeilen = []
        zweiter = await reparieren(db, anwenden=True, ausgabe=zweiter_zeilen.append, zuordnung=ZUORDNUNG)
        return probe, zeilen, nach_probe, erster, docs, zweiter, zweiter_zeilen

    probe, zeilen, nach_probe, erster, docs, zweiter, zweiter_zeilen = _wegwerf(ablauf)
    print("\n".join(zeilen))

    # Probelauf: meldet, schreibt nichts, ASCII-taugliche Ausgabe
    for quelle in (EA_1, EA_2, EA_3, ANG_1, AB_1):
        assert nach_probe[quelle["id"]] == quelle
    assert probe == erster
    assert all(z.isascii() for z in zeilen), zeilen
    ea1 = next(z for z in zeilen if z.startswith("  ~ purchase_inquiries EA-1"))
    assert "Bytes" in ea1 and '"PE Reg." 50.0 -> "pe_recycled" 50.0' in ea1, ea1

    # a/b/c an EA-1
    v = docs["ea1"]["items"][0]["variants"]
    assert [(z["material"], z["material_thickness"], z["quantity"]) for z in v] == [
        ("pe_recycled", 50.0, 10000), ("pe_recycled", 50.0, 20000),
        ("paper", 80.0, 10000), ("paper", 80.0, 20000)]
    assert [z["purchase_price_per_1000"] for z in v] == [40.0, 35.0, 60.0, "abc"]
    assert v[2]["compound_materials"] == [{"material": "pe_recycled", "thickness": 20}]
    assert v[2]["price_calculation"]["eingaben"] == {
        "material": "Kraft Pap.", "material_staerke": 80.0, "menge": 10000, "quotation": 60.0,
        "verbund_materialien": [{"material": "PE Reg.", "staerke": 20.0}]}
    assert v[0]["price_calculation"]["eingaben"]["material"] == "PE Reg."
    assert v[0]["price_calculation"]["result"] == {"program": "1,23"}
    text = json.dumps(docs["ea1"])
    assert "_variants" not in text and "_itemIndex" not in text
    assert docs["ea1"]["items"][0]["price_calculation"] == {"folientyp": "FLACHBEUTEL", "result": {"program": "1,23"}}
    assert any(g[1] == "EA-1" and "unlesbar" in g[3] for g in erster["gemeldet"])

    # EA-2: mehrdeutig und Staerke passt nicht - unveraendert, gemeldet
    assert docs["ea2"] == EA_2
    gruende = [g[3] for g in erster["gemeldet"] if g[1] == "EA-2"]
    assert any("mehrdeutig" in g for g in gruende) and any("Staerke" in g for g in gruende), gruende
    # EA-3: nichts zu tun
    assert docs["ea3"] == EA_3 and not [g for g in erster["geaendert"] if g[1] == "EA-3"]

    # ANG-1: freigegeben mit dem Hauptmaterial - repariert, geltende Zeile wechselt
    q = docs["q1"]["items"][0]["variants"]
    assert [z["material"] for z in q] == ["pe_recycled", "paper", "pe_recycled"]
    preis = [p for p in erster["preis"] if p[1] == "ANG-1"]
    assert preis == [("sales_quotes", "ANG-1", 1, (1, 2200.0), (2, 1800.0))], erster["preis"]
    assert any(z.startswith("  ! sales_quotes ANG-1") and "2200.00 -> 1800.00" in z for z in zeilen), zeilen

    # AB-1: mit Alternative freigegeben - Namen bleiben (gemeldet), Zahlen werden Zahlen
    a = docs["ab1"]["items"][0]["variants"]
    assert [(z["material"], z["material_thickness"], z["quantity"]) for z in a] == [
        ("PE Reg.", 50.0, 20000), ("Kraft Pap.", 80.0, 20000)]
    assert any(g[1] == "AB-1" and "freigegeben mit Material-Alternative" in g[3] for g in erster["gemeldet"])
    assert not [p for p in erster["preis"] if p[1] == "AB-1"]

    # zweiter Lauf: nichts mehr zu tun, nur die offenen Meldungen bleiben
    assert zweiter["geaendert"] == [] and zweiter["preis"] == [] and zweiter["uebersprungen"] == 0
    assert not [z for z in zweiter_zeilen if z.startswith(("  ~", "  !"))]
    assert {g[1] for g in zweiter["gemeldet"]} == {"EA-1", "EA-2", "AB-1"}


@braucht_mongo
def test_geaendert_zwischen_lesen_und_schreiben():
    from scripts import repair_preiszeilen_kalkulation as m

    async def ablauf(db):
        await _einfuegen(db)
        original = m._kandidaten

        async def dazwischen(db_, sammlung, nummernfeld, nur):
            docs = await original(db_, sammlung, nummernfeld, nur)
            if sammlung == "purchase_inquiries":
                await db_.purchase_inquiries.update_one(
                    {"id": "ea1"}, {"$set": {"items.0.variants.1.purchase_price_per_1000": 36.0}})
            return docs

        m._kandidaten = dazwischen
        try:
            ergebnis = await m.reparieren(db, anwenden=True, ausgabe=lambda *_: None,
                                          zuordnung=ZUORDNUNG, nur="EA-1")
        finally:
            m._kandidaten = original
        return ergebnis, await _alle(db)

    ergebnis, docs = _wegwerf(ablauf)
    assert ergebnis["uebersprungen"] == 1
    assert docs["ea1"]["items"][0]["variants"][0]["material"] == "PE Reg."


def test_rueckfuehrung_ohne_datenbank():
    from scripts.repair_preiszeilen_kalkulation import (materialien_der_position,
                                                        rueckfuehrung, umkehrung)
    zurueck = umkehrung(ZUORDNUNG)
    pos = {"material": "ldpe", "material_thickness": 50,
           "material_alternatives": [{"material": "pe_recycled", "material_thickness": 50}]}
    k = materialien_der_position(pos)
    # gleiche Schreibweise bis auf Gross/Klein: der Name des Dialogs
    assert rueckfuehrung({"material": "LDPE", "material_thickness": "50"}, k, zurueck)[0]["material"] == "ldpe"
    assert rueckfuehrung({"material": "PE Reg.", "material_thickness": 50}, k, zurueck)[0]["material"] == "pe_recycled"
    # ein Material der Position: nichts zu tun
    assert rueckfuehrung({"material": "ldpe", "material_thickness": 50}, k, zurueck) == (None, None)
    # ohne Zuordnung
    ziel, grund = rueckfuehrung({"material": "HDPE", "material_thickness": 50}, k, zurueck)
    assert ziel is None and "keine Zuordnung" in grund


def test_preis_je_kombination_bleibt_unberuehrt():
    """Zeilen aus „Preis je Kombination“ (Schritt D): ``key_version`` 2, ohne
    Menge, nicht angeboten/nicht zugeordnet und eine Position mit
    ``offered_spec`` - kein Absturz, keine falschen Meldungen, Optik und Druck
    nie veraendert, nicht angebotene Zeilen nie „zurueckgefuehrt“."""
    from scripts.repair_preiszeilen_kalkulation import position_reparieren, umkehrung
    zurueck = umkehrung(ZUORDNUNG)
    voll = dict(key_version=2, material_look="matt", print_sides="one_sided", color_count="2",
                print_motif="logo", selected_vk_per_1000=90.0)
    position = {
        "position_number": 1, "material": "paper", "material_thickness": 80,
        "print_sides": "two_sided", "color_count": "4",
        "material_alternatives": [{"material": "paper", "material_thickness": 80}],
        "approved": True, "selected_quantity": 10000, "selected_material_alt": 0,
        "offered_spec": {"material": "pe_recycled", "material_thickness": 50, "material_look": "matt",
                         "compound_materials": [], "print_sides": "one_sided", "color_count": "2",
                         "print_motif": "logo"},
        "variants": [
            _zeile("pe_recycled", 50, 10000, 40.0, **voll),
            _zeile("pe_recycled", 50, None, 40.0, **voll),                   # ohne Menge
            _zeile("paper", 80, 10000, 55.0, **{**voll, "is_offered": False}),
            # nicht zugeordnet (Kalkulationsname aus Altdaten, von der Maske abgelegt)
            _zeile("PE Reg.", 50, 10000, 40.0, is_offered=False),
        ]}
    for sammlung, doc in (("sales_quotes", {"status": "approved"}),
                          ("order_confirmations", {"status": "draft"}),
                          ("purchase_inquiries", {"status": "draft"})):
        neu, aenderungen, meldungen = position_reparieren(sammlung, doc, copy.deepcopy(position), zurueck)
        assert neu is None and aenderungen == [] and meldungen == [], (sammlung, aenderungen, meldungen)


def test_offered_spec_macht_das_angebotene_hauptmaterial_bekannt():
    """Freigegeben mit Alternative, aber mit ``offered_spec``: die Altzeile
    mit Kalkulationsnamen des angebotenen Hauptmaterials wird zurueckgefuehrt,
    statt „urspruengliches Hauptmaterial nicht mehr bekannt“ zu melden."""
    from scripts.repair_preiszeilen_kalkulation import position_reparieren, umkehrung
    position = {
        "position_number": 1, "material": "paper", "material_thickness": 80,
        "material_alternatives": [{"material": "paper", "material_thickness": 80}],
        "approved": True, "selected_quantity": 10000, "selected_material_alt": 0,
        "offered_spec": {"material": "pe_recycled", "material_thickness": 50},
        "variants": [_zeile("PE Reg.", 50, 10000, 40.0, print_sides="x"),
                     _zeile("paper", 80, 10000, 55.0)]}
    neu, aenderungen, meldungen = position_reparieren(
        "sales_quotes", {"status": "approved"}, position, umkehrung(ZUORDNUNG))
    assert meldungen == []
    assert neu["variants"][0]["material"] == "pe_recycled"
    assert neu["variants"][0]["print_sides"] == "x"                      # Druck unberuehrt
