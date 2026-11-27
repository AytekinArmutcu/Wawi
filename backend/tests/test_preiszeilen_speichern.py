"""
Preiszeilen aus der Kalkulation speichern (CLAUDE.md 5.4, 2026-11-27).

`PUT /purchase-inquiries/{id}/items/{i}/variants` (Dialog „Alle kalkulieren“)
nahm die Zeilen bis 2026-11-27 roh: Kalkulationsnamen („PE Reg.“) in
`material`, Staerke/Menge/EK als Text, und in `price_calculation` eine Kopie
aller Zeilen des vorigen Laufs. Danach traf das Angebots-PDF das Hauptmaterial
ohne Preis, und die Freigabe der Alternative ging an die falsche Zeile samt
Lieferant und EK. Seitdem prueft der Endpunkt gegen `ItemVariant`, speichert
typisiert, schneidet die Verschachtelung ab und behaelt Material, Staerke,
Verbund und Menge einer schon gespeicherten Zeile.

Prueft roh in der Datenbank (die API-Antwort typisiert ohnehin ueber das
Modell). Kein send-email, kein Webhook.
"""
import json
import os
import re

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_PreiszeilenSpeichern")
    yield d
    d.aufraeumen()


def _roh_zeilen(ea_id: str, index: int = 0) -> list:
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"])
    try:
        doc = client[os.environ.get("DB_NAME", "business_central")].purchase_inquiries.find_one(
            {"id": ea_id}, {"_id": 0, "items": 1})
    finally:
        client.close()
    return doc["items"][index].get("variants") or []


def _put(daten, ea_id, rumpf, index=0):
    return daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/items/{index}/variants",
                       json=rumpf, timeout=TIMEOUT)


def _zeile(mat, dicke, menge, ek, lieferant, base=False, **extra):
    z = {"label": f"{mat} {dicke} µ – {menge} Stk", "material": mat, "material_thickness": dicke,
         "compound_materials": [], "quantity": menge, "is_base": base,
         "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
         "purchase_price_per_1000": ek, "delivery_time_min": 3, "delivery_time_max": 4}
    z.update(extra)
    return z


def _anfrage(daten, la):
    pos = daten.position(
        daten.artikel(), material="pe_recycled", material_thickness=50, quantity=10000,
        staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
        material_alternatives=[{"material": "paper", "material_thickness": 80}],
        supplier_id=la["id"], supplier_name=la["name"], price_per_1000=0)
    return daten.einkaufsanfrage(kunde=daten.kunde(), positionen=[pos])


def _richtige_zeilen(la, lb):
    """Was der Dialog seit 2026-11-27 schickt: Identitaet aus der Anfrage,
    Kalkulationswerte unter `price_calculation.eingaben`."""
    def kalk(material):
        return {"folientyp": "FLACHBEUTEL", "result": {"program": "1,23"},
                "eingaben": {"material": material, "material_staerke": None, "menge": None,
                             "quotation": None, "verbund_materialien": []}}
    return [
        _zeile("pe_recycled", 50, 10000, 40.0, la, base=True, price_calculation=kalk("PE Reg.")),
        _zeile("pe_recycled", 50, 20000, 35.0, la, price_calculation=kalk("PE Reg.")),
        _zeile("paper", 80, 10000, 60.0, lb, delivery_time_min=5, delivery_time_max=6,
               price_calculation=kalk("Kraft Pap.")),
        _zeile("paper", 80, 20000, 55.0, lb, delivery_time_min=5, delivery_time_max=6,
               price_calculation=kalk("Kraft Pap.")),
    ]


def _wie_alter_dialog(zeilen: list) -> list:
    """So schrieb `AllCalcModal` bis 2026-11-27: Kalkulationsnamen in Material
    und Verbund, Staerke/Menge/EK als Text aus den <Input>-Feldern, dazu
    `form._variants` (alle Zeilen) in jeder Kalkulation."""
    namen = {"pe_recycled": "PE Reg.", "paper": "Kraft Pap."}
    form = {"position_number": 1, "folientyp": "FLACHBEUTEL", "material": "PE Reg.",
            "_variants": zeilen, "_itemIndex": 0}
    return [{**v, "material": namen.get(v["material"], v["material"]),
             "material_thickness": str(v["material_thickness"]), "quantity": str(v["quantity"]),
             "purchase_price_per_1000": str(v["purchase_price_per_1000"]),
             "price_calculation": {**form, "result": {"program": "9,99"}}}
            for v in zeilen]


# ---------------------------------------------------------------------------
# Typen, Verschachtelung, erste Speicherung
# ---------------------------------------------------------------------------

def test_erste_speicherung_typisiert_und_ohne_verschachtelung(daten):
    la = daten.lieferant()
    ea = _anfrage(daten, la)
    verschachtelt = {"folientyp": "FLACHBEUTEL", "_itemIndex": 0,
                     "_variants": [{"price_calculation": {"_variants": [{"x": 1}]}}],
                     "result": {"program": "1", "_variants": ["tief"]}}
    rumpf = [
        _zeile("pe_recycled", "50", "10000", "40", la, base=True,
               selected_vk_per_1000="52,5", delivery_time_min="3", price_calculation=verschachtelt),
        _zeile("pe_recycled", "50,5", "20000", "1.234,5", la),
    ]
    r = _put(daten, ea["id"], rumpf)
    assert r.status_code == 200, r.text

    roh = _roh_zeilen(ea["id"])
    assert [(z["material"], z["material_thickness"], z["quantity"]) for z in roh] == [
        ("pe_recycled", 50.0, 10000), ("pe_recycled", 50.5, 20000)]
    assert isinstance(roh[0]["quantity"], int) and isinstance(roh[0]["material_thickness"], float)
    assert roh[0]["purchase_price_per_1000"] == 40.0 and roh[1]["purchase_price_per_1000"] == 1234.5
    assert roh[0]["selected_vk_per_1000"] == 52.5 and roh[0]["delivery_time_min"] == 3
    # Verschachtelung weg, in jeder Tiefe; der Rest der Kalkulation bleibt
    assert "_variants" not in json.dumps(roh) and "_itemIndex" not in json.dumps(roh)
    assert roh[0]["price_calculation"] == {"folientyp": "FLACHBEUTEL", "result": {"program": "1"}}
    # feste IDs: zwei Abrufe liefern dieselben
    assert all(isinstance(z["id"], str) and z["id"] for z in roh)
    ids = [z["id"] for z in daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]["variants"]]
    assert ids == [z["id"] for z in roh]
    assert ids == [z["id"] for z in daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]["variants"]]


@pytest.mark.parametrize("feld,wert,wort", [
    ("quantity", "zehntausend", "Menge"),
    ("quantity", "10000,5", "ganze Zahl"),
    ("purchase_price_per_1000", "abc", "EK"),
    ("material_thickness", True, "Stärke"),
])
def test_unlesbares_gibt_422_und_schreibt_nichts(daten, feld, wert, wort):
    la = daten.lieferant()
    ea = _anfrage(daten, la)
    assert _put(daten, ea["id"], [_zeile("pe_recycled", 50, 10000, 40.0, la, base=True)]).status_code == 200
    vorher = _roh_zeilen(ea["id"])

    r = _put(daten, ea["id"], [_zeile("pe_recycled", 50, 10000, 40.0, la, base=True, **{feld: wert})])
    assert r.status_code == 422, r.text
    assert "Preiszeile 1" in r.json()["detail"] and wort in r.json()["detail"], r.text
    assert _roh_zeilen(ea["id"]) == vorher


def test_negative_menge_als_text_gibt_422(daten):
    la = daten.lieferant()
    ea = _anfrage(daten, la)
    r = _put(daten, ea["id"], [_zeile("pe_recycled", 50, "-5", 40.0, la)])
    assert r.status_code == 422, r.text


# ---------------------------------------------------------------------------
# Identitaet einer gespeicherten Zeile
# ---------------------------------------------------------------------------

def test_identitaet_bleibt_bei_abweichendem_rumpf(daten):
    la, lb = daten.lieferant(), daten.lieferant()
    ea = _anfrage(daten, la)
    assert _put(daten, ea["id"], _richtige_zeilen(la, lb)).status_code == 200
    gespeichert = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]["variants"]

    # (a) mit IDs: ein alter Tab schreibt Kalkulationsnamen, Text, eine andere
    # Staerke, Menge und einen Verbund - die Zeile bleibt, EK und Kalkulation gehen durch
    alt = _wie_alter_dialog(gespeichert)
    alt[1] = {**alt[1], "material_thickness": "45", "quantity": "15000", "purchase_price_per_1000": "33",
              "compound_materials": [{"material": "LDPE", "thickness": "20"}]}
    assert _put(daten, ea["id"], alt).status_code == 200
    roh = _roh_zeilen(ea["id"])
    assert [(z["id"], z["material"], z["material_thickness"], z["quantity"], z["compound_materials"])
            for z in roh] == [(g["id"], g["material"], g["material_thickness"], g["quantity"], [])
                              for g in gespeichert]
    assert roh[1]["purchase_price_per_1000"] == 33.0
    assert roh[1]["price_calculation"] == {"position_number": 1, "folientyp": "FLACHBEUTEL",
                                           "material": "PE Reg.", "result": {"program": "9,99"}}

    # (b) ohne IDs, gleiche Zeilenzahl: Zuordnung ueber die Stelle
    ohne_ids = [{k: v for k, v in z.items() if k != "id"} for z in _wie_alter_dialog(gespeichert)]
    assert _put(daten, ea["id"], ohne_ids).status_code == 200
    roh = _roh_zeilen(ea["id"])
    assert [(z["material"], z["material_thickness"], z["quantity"]) for z in roh] == [
        (g["material"], g["material_thickness"], g["quantity"]) for g in gespeichert]

    # (c) andere Zeilenzahl, unbekannte IDs: neue Zeilen behalten ihre Angaben
    neu = [_zeile("paper", 80, 30000, 50.0, lb, id="unbekannt-1")]
    assert _put(daten, ea["id"], neu).status_code == 200
    roh = _roh_zeilen(ea["id"])
    assert [(z["id"], z["material"], z["quantity"]) for z in roh] == [("unbekannt-1", "paper", 30000)]

    # (d) leer: die Zeilen gehen (wie bisher)
    assert _put(daten, ea["id"], []).status_code == 200
    assert _roh_zeilen(ea["id"]) == []


# ---------------------------------------------------------------------------
# Die Kette aus der Untersuchung (2.2), jetzt mit richtigem Ergebnis
# ---------------------------------------------------------------------------

def _preiszeilen_im_pdf(html: str) -> list:
    aus = []
    for m in re.finditer(r'<tr[^>]*><td class="l">(Preis / 1\.000[^<]*)</td>(.*?)</tr>', html, re.S):
        zellen = [re.sub(r"<[^>]+>", "", z).strip() for z in re.findall(r"<td[^>]*>(.*?)</td>", m.group(2), re.S)]
        aus.append([m.group(1), zellen])
    return aus


def _wie_approval_modal(item: dict, mat_idx: int, menge: int) -> dict:
    """Was `ApprovalModal.saveApproval` je Position schickt."""
    neu = dict(item)
    if mat_idx >= 0:
        alt = item["material_alternatives"][mat_idx]
        for feld in ("material", "material_thickness", "material_look"):
            if feld in alt:
                neu[feld] = alt[feld]
        if isinstance(alt.get("compound_materials"), list):
            neu["compound_materials"] = alt["compound_materials"]
    neu.update({"approved": True, "selected_quantity": menge,
                "selected_material_alt": mat_idx, "selected_print_alt": -1})
    return neu


def test_kette_alter_tab_mit_kalkulationsnamen_bis_zur_bestellung(daten):
    from services.pdf_service import PDFService
    from utils.pricing import selected_variant

    la, lb = daten.lieferant(), daten.lieferant()
    ea = _anfrage(daten, la)
    assert _put(daten, ea["id"], _richtige_zeilen(la, lb)).status_code == 200
    gespeichert = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]["variants"]
    # ein alter Tab kalkuliert noch einmal - mit Kalkulationsnamen und Text
    assert _put(daten, ea["id"], _wie_alter_dialog(gespeichert)).status_code == 200

    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    qid = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{qid}")
    q = daten.lesen(f"/api/sales-quotes/{qid}")
    items = q["items"]
    for v, vk in zip(items[0]["variants"], (100.0, 90.0, 120.0, 110.0)):
        v["selected_vk_per_1000"] = vk
    assert daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": items},
                       timeout=TIMEOUT).status_code == 200
    q = daten.lesen(f"/api/sales-quotes/{qid}")

    zeilen = _preiszeilen_im_pdf(PDFService().generate_sales_quote_html(q))
    texte = " ".join(z[0] for z in zeilen).lower()
    assert "pe reg." not in texte and "kraft pap." not in texte, zeilen
    haupt = next(z for z in zeilen if "pe_recycled" in z[0])
    assert haupt[1] == ["100,00 €", "90,00 €"], zeilen
    alternative = next(z for z in zeilen if "paper" in z[0])
    assert alternative[1] == ["120,00 €", "110,00 €"], zeilen

    # Freigabe der Alternative paper x 20.000, wie die Oberflaeche
    item = _wie_approval_modal(q["items"][0], 0, 20000)
    assert daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": [item]},
                       timeout=TIMEOUT).status_code == 200
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{qid}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    q = daten.lesen(f"/api/sales-quotes/{qid}")
    sv = selected_variant(q["items"][0]) or {}
    assert (sv.get("material"), sv.get("selected_vk_per_1000"), sv.get("supplier_id")) == ("paper", 110.0, lb["id"])
    assert q["subtotal"] == pytest.approx(2200.0)

    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{qid}/convert-to-purchase-order", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [o["order_id"] for o in body.get("orders") or []] or [body["order_id"]]
    for oid in ids:
        daten.merken(f"/api/purchase-orders/{oid}")
    bp = daten.lesen(f"/api/purchase-orders/{ids[0]}")["items"][0]
    assert (bp.get("material"), bp.get("supplier_id"), bp.get("purchase_price_per_1000")) == ("paper", lb["id"], 55.0)
