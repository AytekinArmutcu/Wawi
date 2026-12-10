"""Der Artikel folgt der Spezifikation - auch an der Bestellung (2026-11-12).

Ein "Artikel" ist eine Variante im Produkt (``articles.variants[]``). Am
Angebot folgt er seit dem Basiszweig der Spezifikation
(``test_angebot_artikel_folgt_spezifikation.py``). Hier die uebrigen Wege
(CLAUDE.md 5.1b, 5.5d):

1. Einkaufsanfrage -> Bestellung aufs Lager: die Positionen laufen durch
   ``auto_link_articles`` (wie die Schnellanlage); eine veraltete
   ``variant_id`` heilt, Lagerware bleibt bei ihrem Artikel.
2. Einkaufsanfrage -> Angebot: dito; vorher blieb eine Position aus einer
   direkten Einkaufsanfrage fuer immer ohne Artikel (und ohne gemerkte
   Kunden-Artikelnummer).
3. Angebot -> Bestellung: aendern ``selected_*`` die Spezifikation, bekommt
   die Bestellposition den passenden Artikel; sonst den des Angebots.
4. ``PUT /purchase-orders/{id}``: nur Positionen, deren Spezifikation dieses
   Speichern geaendert hat, werden neu verknuepft. 409 bei Ware an der
   Position, bei Lagerware und in einer Sammelbestellung. Die AB bleibt.
5. ``scripts/pruefe_artikelverknuepfung.py`` liest nur.

Warum es zaehlt: der Wareneingang kopiert die ``variant_id`` der
Bestellposition in die Verpackungsposition, und der Lagerbestand haengt an
``(article_id, variant_id)`` (CLAUDE.md 5.5a). Die Lieferanten ordnen ueber
die Artikelnummer auf dem Bestell-PDF zu.
"""
import asyncio
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, bestellungen_direkt_entfernen, sitzung

MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME", "business_central")
BACKEND = Path(__file__).resolve().parents[1]

braucht_mongo = pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL fehlt")


def _mongo():
    from pymongo import MongoClient
    return MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)[DB_NAME]


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_BestArt")
    d.kunden_ids, d.bestellungen = [], []
    yield d
    d.aufraeumen()
    bestellungen_direkt_entfernen(d.bestellungen)
    if MONGO_URL and d.kunden_ids:
        _mongo().customer_article_numbers.delete_many({"customer_id": {"$in": d.kunden_ids}})


def _kunde(daten):
    k = daten.kunde()
    daten.kunden_ids.append(k["id"])
    return k


def _varianten(daten, produkt):
    return daten.lesen(f"/api/articles/{produkt['id']}")["variants"]


def _variante(daten, produkt, variant_id):
    return next(v for v in _varianten(daten, produkt) if v["id"] == variant_id)


def _lager(daten):
    r = daten.s.get(f"{BASE_URL}/api/customers", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return next(k for k in r.json() if k.get("is_internal_warehouse"))


def _artikel_aus_angebot(daten, produkt, **felder):
    """Eine Variante des Produkts mit dieser Spezifikation (ueber ein Angebot)."""
    angebot = daten.angebot(kunde=_kunde(daten), positionen=[daten.position(produkt, **felder)])
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"][0]


def _bestellung(daten, oid):
    daten.bestellungen.append(oid)
    return daten.lesen(f"/api/purchase-orders/{oid}")


def _put(daten, bestellung, **felder):
    nutzlast = {"items": bestellung["items"], **felder}
    return daten.s.put(f"{BASE_URL}/api/purchase-orders/{bestellung['id']}", json=nutzlast,
                       timeout=TIMEOUT)


def _speichern(daten, bestellung, **felder):
    r = _put(daten, bestellung, **felder)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/purchase-orders/{bestellung['id']}")


def _mit_lieferant(daten, produkt, **felder):
    lieferant = daten.lieferant()
    return daten.position(produkt, purchase_price_per_1000=80.0, supplier_id=lieferant["id"],
                          supplier_name=lieferant["name"], delivery_time_min=3,
                          delivery_time_max=4, **felder)


# ---------------------------------------------------------------------------
# Teil 1: Einkaufsanfrage -> Bestellung aufs Lager
# ---------------------------------------------------------------------------

def _ea_aufs_lager(daten, *positionen):
    anfrage = daten.einkaufsanfrage(kunde=_lager(daten), positionen=list(positionen))
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/convert-to-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/purchase-orders/{r.json()['order_id']}")
    return _bestellung(daten, r.json()["order_id"])


def test_ea_aufs_lager_bekommt_den_artikel_zur_spezifikation(daten):
    produkt = daten.artikel()
    bestellung = _ea_aufs_lager(daten, _mit_lieferant(daten, produkt, width=111))
    pos = bestellung["items"][0]
    assert pos["variant_id"] and pos["variant_number"]
    variante = _variante(daten, produkt, pos["variant_id"])
    assert variante["width"] == 111 and variante["article_number_7"] == pos["variant_number"]

    # Dieselbe Spezifikation noch einmal: derselbe Artikel, kein zweiter.
    zweite = _ea_aufs_lager(daten, _mit_lieferant(daten, produkt, width=111))
    assert zweite["items"][0]["variant_id"] == pos["variant_id"]
    assert len(_varianten(daten, produkt)) == 1


def test_ea_aufs_lager_heilt_eine_veraltete_variante(daten):
    produkt = daten.artikel()
    alt = _artikel_aus_angebot(daten, produkt, width=100)
    bestellung = _ea_aufs_lager(daten, _mit_lieferant(
        daten, produkt, width=150, variant_id=alt["variant_id"],
        variant_number=alt["variant_number"]))
    pos = bestellung["items"][0]
    assert pos["variant_id"] != alt["variant_id"]
    assert _variante(daten, produkt, pos["variant_id"])["width"] == 150


def test_ea_aufs_lager_laesst_lagerware_bei_ihrem_artikel(daten):
    """Nachbestellen aus dem Lagerbestand: die Einkaufsanfrage kennt
    `is_stock_item` nicht, die Position traegt die Variante des Stammsatzes -
    aber nicht zwingend dieselbe Spezifikation (das Formular belegt die
    Farbanzahl mit "0" vor). Ein neuer Artikel stuende im Lager neben der
    Lagerware."""
    produkt = daten.artikel()
    alt = _artikel_aus_angebot(daten, produkt, color_count=None, print_sides=None)
    daten._anlegen("/api/stock-articles", {
        "article_id": produkt["id"], "variant_id": alt["variant_id"],
        "variant_number": alt["variant_number"], "is_active": False})
    vorher = len(_varianten(daten, produkt))
    bestellung = _ea_aufs_lager(daten, _mit_lieferant(
        daten, produkt, color_count="0", print_sides="none",
        variant_id=alt["variant_id"], variant_number=alt["variant_number"]))
    assert bestellung["items"][0]["variant_id"] == alt["variant_id"]
    assert len(_varianten(daten, produkt)) == vorher


# ---------------------------------------------------------------------------
# Teil 2: Einkaufsanfrage -> Angebot
# ---------------------------------------------------------------------------

def _ea_zum_angebot(daten, kunde, **felder):
    lieferant = daten.lieferant()
    anfrage = daten.einkaufsanfrage(kunde=kunde, positionen=[daten.position(
        felder.pop("produkt"), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        variants=Testdaten.varianten(lieferant), **felder)])
    r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage['id']}/convert-to-quote",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    return daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")


@braucht_mongo
def test_ea_zum_angebot_bekommt_einen_artikel_und_die_nummer(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    erstes = _ea_zum_angebot(daten, kunde, produkt=produkt, width=210)
    pos = erstes["items"][0]
    assert pos["variant_id"] and pos["variant_number"]
    assert _variante(daten, produkt, pos["variant_id"])["width"] == 210

    # Die Nummer wird fuer diesen Artikel gemerkt ...
    erstes["items"][0]["customer_article_number"] = "EA-ART-1"
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{erstes['id']}",
                    json={"items": erstes["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _mongo().customer_article_numbers.count_documents(
        {"customer_id": kunde["id"], "variant_id": pos["variant_id"]}) == 1

    # ... und die zweite Umwandlung derselben Spezifikation findet denselben
    # Artikel und ergaenzt sie.
    zweites = _ea_zum_angebot(daten, kunde, produkt=produkt, width=210)
    assert zweites["items"][0]["variant_id"] == pos["variant_id"]
    assert zweites["items"][0]["customer_article_number"] == "EA-ART-1"
    assert len(_varianten(daten, produkt)) == 1

    # Andere Groesse: anderer Artikel, keine Nummer.
    drittes = _ea_zum_angebot(daten, kunde, produkt=produkt, width=333)
    assert drittes["items"][0]["variant_id"] != pos["variant_id"]
    assert drittes["items"][0].get("customer_article_number") is None


def test_ea_zum_angebot_heilt_eine_veraltete_variante(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    alt = _artikel_aus_angebot(daten, produkt, width=100)
    angebot = _ea_zum_angebot(daten, kunde, produkt=produkt, width=175,
                              variant_id=alt["variant_id"], variant_number=alt["variant_number"])
    assert angebot["items"][0]["variant_id"] != alt["variant_id"]
    assert _variante(daten, produkt, angebot["items"][0]["variant_id"])["width"] == 175


# ---------------------------------------------------------------------------
# Teil 3: Angebot -> Bestellung
# ---------------------------------------------------------------------------

def _freigegeben(daten, position, **ueber):
    angebot = daten.angebot(kunde=_kunde(daten), positionen=[position])
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    items = [{**it, "approved": True, **ueber} for it in angebot["items"]]
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json={"items": items},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


def test_angebot_zur_bestellung_mit_gewaehltem_material(daten):
    produkt = daten.artikel()
    angebot = _freigegeben(daten, _mit_lieferant(daten, produkt, material="pe"),
                           selected_material="pp", selected_material_thickness=40)
    quelle = angebot["items"][0]
    assert quelle["material"] == "pe"
    bestellung = daten.bestellen(angebot["id"])
    daten.bestellungen.append(bestellung["id"])
    pos = bestellung["items"][0]
    assert pos["material"] == "pp"
    assert pos["variant_id"] != quelle["variant_id"]
    variante = _variante(daten, produkt, pos["variant_id"])
    assert (variante["material"], variante["material_thickness"]) == ("pp", 40)
    assert pos["variant_number"] == variante["article_number_7"]


def test_angebot_zur_bestellung_ohne_auswahl_behaelt_den_artikel(daten):
    produkt = daten.artikel()
    angebot = _freigegeben(daten, _mit_lieferant(daten, produkt))
    bestellung = daten.bestellen(angebot["id"])
    daten.bestellungen.append(bestellung["id"])
    assert bestellung["items"][0]["variant_id"] == angebot["items"][0]["variant_id"]
    assert len(_varianten(daten, produkt)) == 1


# ---------------------------------------------------------------------------
# Teil 4: PUT /purchase-orders/{id}
# ---------------------------------------------------------------------------

def _entwurf(daten, **felder):
    produkt = daten.artikel()
    angebot = _freigegeben(daten, _mit_lieferant(daten, produkt, **felder))
    bestellung = daten.bestellen(angebot["id"])
    daten.bestellungen.append(bestellung["id"])
    return produkt, bestellung


def _bestellt(daten):
    produkt = daten.artikel()
    vorgang = daten.bestellt(positionen=[_mit_lieferant(daten, produkt)])
    daten.bestellungen.append(vorgang["bestellung"]["id"])
    return produkt, vorgang


def test_put_geaenderte_breite_im_entwurf(daten):
    produkt, bestellung = _entwurf(daten, width=100)
    alt = bestellung["items"][0]["variant_id"]
    bestellung["items"][0]["width"] = 130
    bestellung = _speichern(daten, bestellung)
    pos = bestellung["items"][0]
    assert pos["variant_id"] != alt
    assert _variante(daten, produkt, pos["variant_id"])["width"] == 130
    # Die Summe kommt weiter aus den Positionen (EK x Menge).
    assert bestellung["total_amount"] == pytest.approx(5000 / 1000 * 80.0)

    # Zurueck auf 100: wieder der alte Artikel, kein dritter.
    bestellung["items"][0]["width"] = 100
    bestellung = _speichern(daten, bestellung)
    assert bestellung["items"][0]["variant_id"] == alt
    assert len(_varianten(daten, produkt)) == 2


def test_put_an_bestellter_bestellung_ohne_ware_aendert_nur_die_bestellung(daten):
    produkt, vorgang = _bestellt(daten)
    bestellung, ab = vorgang["bestellung"], vorgang["ab"]
    assert bestellung["status"] == "ordered"
    alt = bestellung["items"][0]["variant_id"]
    bestellung["items"][0]["width"] = 260
    bestellung = _speichern(daten, bestellung)
    assert bestellung["items"][0]["variant_id"] != alt
    assert _variante(daten, produkt, bestellung["items"][0]["variant_id"])["width"] == 260
    # Die AB folgt dem Angebot, nicht der Bestellung.
    ab = daten.lesen(f"/api/order-confirmations/{ab['id']}")
    assert ab["items"][0]["variant_id"] == alt


def test_put_ohne_spezifikation_laesst_den_artikel(daten):
    produkt, bestellung = _entwurf(daten)
    vorher = dict(bestellung["items"][0])
    bestellung["items"][0].update(quantity=7000, purchase_price_per_1000=85.0,
                                  notes="Bitte Kartons beschriften", weight_per_1000=4.2)
    bestellung = _speichern(daten, bestellung)
    pos = bestellung["items"][0]
    assert (pos["variant_id"], pos["variant_number"]) == (vorher["variant_id"], vorher["variant_number"])
    assert pos["quantity"] == 7000 and pos["notes"] == "Bitte Kartons beschriften"
    assert len(_varianten(daten, produkt)) == 1


def test_put_verwirft_einen_veralteten_artikel_aus_dem_browser(daten):
    _, bestellung = _entwurf(daten)
    vorher = dict(bestellung["items"][0])
    bestellung["items"][0].update(variant_id=str(uuid.uuid4()), variant_number="0000000")
    bestellung = _speichern(daten, bestellung)
    assert bestellung["items"][0]["variant_id"] == vorher["variant_id"]
    assert bestellung["items"][0]["variant_number"] == vorher["variant_number"]


def test_put_neue_position_wird_verknuepft(daten):
    produkt, bestellung = _entwurf(daten)
    neu = {k: v for k, v in bestellung["items"][0].items()
           if k not in ("id", "variant_id", "variant_number", "quote_position_number")}
    neu.update(position_number=2, width=444)
    bestellung["items"].append(neu)
    bestellung = _speichern(daten, bestellung)
    assert len(bestellung["items"]) == 2
    zweite = bestellung["items"][1]
    assert zweite["variant_id"]
    assert _variante(daten, produkt, zweite["variant_id"])["width"] == 444


def _abgelehnt(daten, produkt, bestellung, *teile):
    """Breite aendern -> 409 mit den Teilen; nichts geschrieben, kein Artikel."""
    vorher = len(_varianten(daten, produkt))
    gespeichert = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    gespeichert["items"][0]["width"] = (gespeichert["items"][0].get("width") or 0) + 37
    r = _put(daten, gespeichert)
    assert r.status_code == 409, r.text
    for teil in teile:
        assert teil in r.json()["detail"], r.json()["detail"]
    danach = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    assert danach["items"][0]["width"] == bestellung["items"][0]["width"]
    assert danach["items"][0]["variant_id"] == bestellung["items"][0]["variant_id"]
    assert len(_varianten(daten, produkt)) == vorher
    return danach


def _erfassen(daten, oid, menge=5000):
    r = daten.s.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT, json={
        "items": [{"order_id": oid, "item_index": 0, "delivered_quantity": menge}]})
    assert r.status_code == 200, r.text


def test_put_nach_wareneingang_409_aber_menge_und_notiz_bleiben(daten):
    produkt, vorgang = _bestellt(daten)
    oid = vorgang["bestellung"]["id"]
    _erfassen(daten, oid)
    bestellung = _abgelehnt(daten, produkt, daten.lesen(f"/api/purchase-orders/{oid}"),
                            "Position 1: Die Spezifikation lässt sich nicht mehr ändern",
                            "(Wareneingang)", "Mengen, Preise und Notizen bleiben änderbar.")
    bestellung["items"][0].update(quantity=5200, notes="Rest folgt")
    bestellung = _speichern(daten, bestellung)
    assert bestellung["items"][0]["quantity"] == 5200
    assert bestellung["items"][0]["received_quantity"] == 5000


def test_put_nach_der_logistik_409(daten):
    produkt, vorgang = _bestellt(daten)
    oid = vorgang["bestellung"]["id"]
    _erfassen(daten, oid)
    r = daten.s.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                     json={"items": [{"order_id": oid, "item_index": 0}]})
    assert r.status_code == 200, r.text
    _abgelehnt(daten, produkt, daten.lesen(f"/api/purchase-orders/{oid}"), "(Wareneingang)")


@braucht_mongo
def test_put_mit_verpackungsposition_ohne_feld_an_der_bestellung_409(daten):
    produkt, bestellung = _entwurf(daten)
    _mongo().packing_items.insert_one({
        "id": str(uuid.uuid4()), "purchase_order_id": bestellung["id"],
        "position_number": bestellung["items"][0]["position_number"], "status": "offen"})
    _abgelehnt(daten, produkt, bestellung, "Position 1:", "(Logistik)")


@braucht_mongo
@pytest.mark.parametrize("kennzeichen", ["is_stock_item", "is_stock_shortfall"])
def test_put_lagerware_409(daten, kennzeichen):
    produkt, bestellung = _entwurf(daten)
    _mongo().purchase_orders.update_one({"id": bestellung["id"]},
                                        {"$set": {f"items.0.{kennzeichen}": True}})
    _abgelehnt(daten, produkt, daten.lesen(f"/api/purchase-orders/{bestellung['id']}"),
               "Position 1: Lagerware – die Spezifikation wird am Artikel gepflegt "
               "(Stammdaten → Produkte).")


@braucht_mongo
def test_put_zusammengefuehrte_bestellung_409(daten):
    produkt, bestellung = _entwurf(daten)
    _, sammel = _entwurf(daten)
    _mongo().purchase_orders.update_one({"id": bestellung["id"]},
                                        {"$set": {"status": "merged",
                                                  # die Nummer, wie `reserviere_quellen` sie setzt
                                                  "merged_into": sammel["order_number"]}})
    _abgelehnt(daten, produkt, bestellung, f"Sammelbestellung {sammel['order_number']}")
    # Ohne Aenderung der Spezifikation bleibt das Speichern erlaubt.
    gespeichert = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
    gespeichert["items"][0]["notes"] = "nur eine Notiz"
    assert _put(daten, gespeichert).status_code == 200


def test_ware_an_der_position():
    import sys
    sys.path.insert(0, str(BACKEND))
    os.environ.setdefault("JWT_SECRET", "test-" + "x" * 40)
    from routes import purchase

    assert purchase._ware_an_der_position({}) == []
    assert purchase._ware_an_der_position({"sent_to_logistics": True}) == ["Wareneingang"]
    assert purchase._ware_an_der_position(
        {"deliveries": [{"quantity": 1}], "received_quantity": 3, "sample_quantity": 1}) == [
        "Lieferungen im Produktionsplan", "Wareneingang", "Muster aus dem Wareneingang"]
    # Die Bestellung bleibt bei ihrer Meldung (test_bestellung_loeschen.py).
    assert purchase._ware_an_der_bestellung(
        {"items": [{"sample_quantity": 2}], "total_delivered": 5}) == [
        "Lieferungen im Produktionsplan", "Muster aus dem Wareneingang"]


# ---------------------------------------------------------------------------
# Sucher: wo die Verknuepfung sitzt
# ---------------------------------------------------------------------------

def _funktion(datei: str, name: str) -> str:
    zeilen = (BACKEND / datei).read_text(encoding="utf-8").splitlines()
    start = next(i for i, z in enumerate(zeilen)
                 if z.startswith(f"async def {name}(") or z.startswith(f"def {name}("))
    rumpf = []
    for zeile in zeilen[start + 1:]:
        if zeile and not zeile[0].isspace() and not zeile.startswith(")"):
            break
        rumpf.append(zeile)
    return "\n".join(z for z in rumpf if not z.lstrip().startswith("#"))


def _letzte_absage(rumpf: str) -> int:
    return max(m.start() for m in re.finditer(r"raise HTTPException", rumpf))


def test_put_der_bestellung_prueft_erst_und_verknuepft_direkt_vor_dem_schreiben():
    rumpf = _funktion("routes/purchase.py", "update_purchase_order")
    pruefen = rumpf.index("_spezifikation_der_bestellung(")
    verknuepfen = rumpf.index("auto_link_articles(")
    schreiben = rumpf.index("purchase_orders.update_one(")
    assert rumpf.index("bewahre_serverfelder(") < pruefen < verknuepfen < schreiben
    assert _letzte_absage(rumpf) < verknuepfen, "eine Absage nach dem Verknuepfen"
    for vorher in ("assert_ordner_zuweisbar(", "adopt_inline_attachments(", "ab_anlage_sperre("):
        assert rumpf.index(vorher) < verknuepfen, vorher
    # Keine Kunden-Artikelnummer an der Bestellung.
    assert "kunden_artikelnummer" not in rumpf.replace("kunden_artikelnummern_pruefen", "")


#: Angebot -> Bestellung prueft seit 2026-12-10 in eigenen Schritten
#: (`helpers/bestellung_aus_angebot.py`). Ihr Aufruf im Endpunkt zaehlt wie
#: ein `raise HTTPException` dort; dass sonst kein aufgerufener Schritt
#: ablehnt, haelt `test_bestellung_aus_angebot.py` fest.
ABSAGE_SCHRITTE = {
    ("routes/sales.py", "convert_quote_to_purchase_order"): (
        "routes/helpers/bestellung_aus_angebot.py",
        ("angebot_zum_bestellen", "assert_etwas_zu_bestellen")),
}


def _absagen(datei: str, name: str, rumpf: str) -> list:
    """Stellen im Rumpf, an denen abgelehnt werden kann: ein `raise
    HTTPException` oder der Aufruf eines Schritts aus `ABSAGE_SCHRITTE`."""
    stellen = [m.start() for m in re.finditer(r"raise HTTPException", rumpf)]
    modul, schritte = ABSAGE_SCHRITTE.get((datei, name), (None, ()))
    for schritt in schritte:
        assert "raise HTTPException" in _funktion(modul, schritt), \
            f"{schritt} lehnt nicht ab - dann gehoert er nicht in ABSAGE_SCHRITTE"
        stellen.append(rumpf.rindex(f"{schritt}("))
    return stellen


@pytest.mark.parametrize("datei,name,danach", [
    ("routes/purchase.py", "convert_purchase_inquiry_to_order", "generate_order_number("),
    ("routes/purchase.py", "convert_purchase_inquiry_to_sales_quote", "ergaenze_kunden_artikelnummern("),
    ("routes/sales.py", "convert_quote_to_purchase_order", "purchase_orders.insert_one("),
])
def test_umwandlungen_verknuepfen_nach_allen_pruefungen(datei, name, danach):
    rumpf = _funktion(datei, name)
    verknuepfen = rumpf.index("auto_link_articles(")
    assert max(_absagen(datei, name, rumpf)) < verknuepfen < rumpf.index(danach)


# ---------------------------------------------------------------------------
# Teil 5: Pruefskript (liest nur)
# ---------------------------------------------------------------------------

def _mit_db(ablauf):
    """`ablauf(db)` in einer eigenen Wegwerf-Datenbank, die danach verschwindet."""
    if not MONGO_URL:
        pytest.skip("MONGO_URL fehlt")
    import sys
    sys.path.insert(0, str(BACKEND))
    os.environ.setdefault("JWT_SECRET", "test-" + "x" * 40)
    from motor.motor_asyncio import AsyncIOMotorClient

    name = "wawi_artpruef_" + uuid.uuid4().hex[:8]

    async def rahmen():
        client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=4000)
        try:
            return await ablauf(client[name])
        finally:
            await client.drop_database(name)
            client.close()

    return asyncio.run(rahmen())


def _spez(**felder):
    basis = {"material": "pe", "material_thickness": 50, "width": 100, "length": 200,
             "print_sides": "one_sided", "color_count": "2"}
    basis.update(felder)
    return basis


async def _bestand(db) -> dict:
    """Anzahl und Inhalts-Hash je Sammlung."""
    stand = {}
    for name in sorted(await db.list_collection_names()):
        doks = [d async for d in db[name].find({}, {"_id": 0}).sort("id", 1)]
        stand[name] = (len(doks), hashlib.sha256(
            json.dumps(doks, sort_keys=True, default=str).encode()).hexdigest())
    return stand


async def _altbestand(db):
    await db.customers.insert_one({"id": "lager", "is_internal_warehouse": True})
    await db.articles.insert_one({"id": "prod", "name": "Beutel", "variants": [
        {"id": "va", "article_number_7": "1000001", **_spez(width=100)},
        {"id": "vb", "article_number_7": "1000002", **_spez(width=150)},
    ]})
    await db.sales_quotes.insert_many([
        {"id": "q1", "quote_number": "ANG-1", "status": "draft", "items": [
            {"position_number": 1, "article_id": "prod", "variant_id": "va", **_spez(width=100)},
            {"position_number": 2, "article_id": "prod", "variant_id": "va", **_spez(width=150)},
            {"position_number": 3, "article_id": "prod", "variant_id": "weg", **_spez()},
            {"position_number": 4, "article_id": "prod", **_spez()},
            {"position_number": 5, "article_id": "prod", "variant_id": "va",
             "is_stock_item": True, "width": 999},
            {"position_number": 6, "article_id": "unknown", **_spez()},
        ]},
    ])
    await db.order_confirmations.insert_one({"id": "ab1", "confirmation_number": "AB-1",
                                             "status": "confirmed", "items": [
        {"position_number": 1, "article_id": "prod", "variant_id": "vb", **_spez(width=150)}]})
    await db.purchase_orders.insert_many([
        # Pos. 1 passt nicht und hat Ware, Pos. 2 passt.
        {"id": "po1", "order_number": "BEST-1", "status": "ordered", "items": [
            {"position_number": 1, "article_id": "prod", "variant_id": "va",
             "received_quantity": 10, **_spez(width=150)},
            {"position_number": 2, "article_id": "prod", "variant_id": "va", **_spez(width=100)},
        ]},
        {"id": "po2", "order_number": "BEST-2", "status": "ordered", "items": [
            {"position_number": 1, "article_id": "prod", "variant_id": "va", **_spez(width=100)},
        ]},
    ])
    await db.packing_items.insert_many([
        # Aus BEST-1 Pos. 1 (Breite 150) unter Artikel va im Lager: passt nicht.
        {"id": "pi1", "purchase_order_id": "po1", "position_number": 1, "article_id": "prod",
         "variant_id": "va", "variant_number": "1000001", "customer_id": "lager",
         "status": "offen", "quantity_production": 10},
        # Aus BEST-2 (Breite 100) unter va: passt; zusammen mit pi1 gemischt.
        {"id": "pi2", "purchase_order_id": "po2", "position_number": 1, "article_id": "prod",
         "variant_id": "va", "customer_id": "lager", "status": "offen", "quantity_production": 5},
        # Andere variant_id als ihre Bestellposition, beim Kunden.
        {"id": "pi3", "purchase_order_id": "po1", "position_number": 2, "article_id": "prod",
         "variant_id": "vb", "customer_id": "k1", "status": "versendet"},
        # Zugangsbuchung ohne Bestellung: keine Spezifikation, nie auffaellig.
        {"id": "pi4", "article_id": "prod", "variant_id": "vb", "customer_id": "lager",
         "status": "offen", "quantity_production": 7},
    ])


def test_pruefskript_findet_jede_kategorie_und_schreibt_nichts():
    async def ablauf(db):
        from scripts.pruefe_artikelverknuepfung import pruefen

        await _altbestand(db)
        vorher = await _bestand(db)
        zeilen = []
        ergebnis = await pruefen(db, ausgabe=zeilen.append)
        return ergebnis, zeilen, vorher, await _bestand(db)

    ergebnis, zeilen, vorher, nachher = _mit_db(ablauf)
    assert nachher == vorher, "das Pruefskript hat geschrieben"

    assert ergebnis["belege"]["sales_quotes"] == {
        "ok": 1, "passt_nicht": 1, "variante_fehlt": 1, "ohne_variante": 1, "lagerware": 1}
    assert ergebnis["belege"]["order_confirmations"]["ok"] == 1
    assert ergebnis["belege"]["purchase_orders"] == {
        "ok": 2, "passt_nicht": 1, "variante_fehlt": 0, "ohne_variante": 0, "lagerware": 0}

    angebot = ergebnis["auffaellig"]["sales_quotes"]
    assert any("ANG-1 Pos. 2" in z and "passt_nicht" in z for z in angebot)
    assert any("ANG-1 Pos. 3" in z and "variante_fehlt" in z for z in angebot)
    assert ergebnis["auffaellig"]["purchase_orders"] == [
        "BEST-1 Pos. 1 | Status ordered | Artikel - | - | passt_nicht | Ware haengt: ja"]

    verpackung = ergebnis["verpackung"]
    assert len(verpackung) == 2
    assert any("BEST-1 Pos. 1" in z and "passt nicht zu ihrem Artikel" in z and "IM LAGER" in z
               for z in verpackung)
    assert any("BEST-1 Pos. 2" in z and "andere variant_id" in z and "IM LAGER" not in z
               for z in verpackung)

    [lagerzeile] = ergebnis["lagerzeilen"]
    assert "Artikel 1000001" in lagerzeile and "Beutel" in lagerzeile
    assert "Menge 15" in lagerzeile and "BEST-1, BEST-2" in lagerzeile
    assert "2 verschiedenen Spezifikationen" in lagerzeile
    assert "passt nicht zum Artikel" in lagerzeile
    assert ergebnis["auffaellig_gesamt"] == 2 + 1 + 2 + 1
    assert any("Gemischte Lagerzeilen (im Regal pruefen): 1" in z for z in zeilen)
    assert all(z.isascii() for z in zeilen if "Beutel" not in z)


def test_pruefskript_ohne_befund():
    async def ablauf(db):
        from scripts.pruefe_artikelverknuepfung import pruefen

        await db.articles.insert_one({"id": "prod", "name": "Beutel", "variants": [
            {"id": "va", "article_number_7": "1", **_spez()}]})
        await db.purchase_orders.insert_one({"id": "po", "order_number": "BEST-9", "items": [
            {"position_number": 1, "article_id": "prod", "variant_id": "va", **_spez(width="100,0")}]})
        return await pruefen(db, ausgabe=lambda _: None)

    ergebnis = _mit_db(ablauf)
    assert ergebnis["auffaellig_gesamt"] == 0
    assert ergebnis["belege"]["purchase_orders"]["ok"] == 1


def test_pruefskript_liest_nur():
    quelle = (BACKEND / "scripts" / "pruefe_artikelverknuepfung.py").read_text(encoding="utf-8")
    for schreiben in ("insert_one", "insert_many", "update_one", "update_many", "delete_one",
                      "delete_many", "replace_one", "bulk_write", "find_one_and_", "--apply",
                      "drop("):
        assert schreiben not in quelle, schreiben
