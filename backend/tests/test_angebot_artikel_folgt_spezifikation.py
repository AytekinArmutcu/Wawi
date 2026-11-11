"""Am Angebot folgt der Artikel der Spezifikation (seit 2026-11-12).

Vorher speicherte ``PUT /sales-quotes/{id}`` geaenderte Positionen, ohne
``_auto_link_articles`` zu rufen: wer auf der Detailseite Breite, Material,
Druck oder Template-Werte aenderte, behielt den **alten** Artikel
(``variant_id``/``variant_number``). Angebot, AB, Lieferschein und Rechnung
druckten danach die Artikelnummer einer anderen Ware, die Produkthistorie
rechnete den Vorgang dem alten Artikel zu, und die gemerkte
Kunden-Artikelnummer landete beim alten Artikel.

Jetzt (``routes/sales._artikel_folgt_spezifikation``, CLAUDE.md 5.1b):

1. Nur Positionen, deren Spezifikation (Fingerprint, ``ARTIKEL_SPEZ_FELDER``)
   in diesem Speichern geaendert wurde, werden neu verknuepft - passender
   Artikel oder ein neuer. Unveraenderte bleiben unberuehrt, auch Altbestand,
   dessen Spezifikation schon nicht mehr zum Artikel passt. Lagerware nie,
   Positionen ohne Produkt nie.
2. Erst nach allen Pruefungen: ein abgelehntes ``PUT`` legt keinen Artikel an.
3. Die Kunden-Artikelnummer folgt dem Artikel: unveraendert mitgeschickt wird
   sie durch die fuer den neuen Artikel gemerkte ersetzt oder geleert; im
   selben Speichern geaendert gilt die des Nutzers.
"""
import os
import uuid

import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung

MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME", "business_central")


def _mongo():
    from pymongo import MongoClient
    return MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000)[DB_NAME]


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    d = Testdaten(sitzung(), "TEST_ArtFolgt")
    d.kunden_ids = []
    yield d
    d.aufraeumen()
    if MONGO_URL and d.kunden_ids:
        _mongo().customer_article_numbers.delete_many({"customer_id": {"$in": d.kunden_ids}})


def _kunde(daten):
    k = daten.kunde()
    daten.kunden_ids.append(k["id"])
    return k


def _angebot(daten, kunde, *positionen, **felder):
    a = daten.angebot(kunde=kunde, positionen=list(positionen), **felder)
    return daten.lesen(f"/api/sales-quotes/{a['id']}")


def _put(daten, angebot, **felder):
    nutzlast = {"items": angebot["items"], **felder}
    return daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=nutzlast, timeout=TIMEOUT)


def _speichern(daten, angebot, **felder):
    r = _put(daten, angebot, **felder)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


def _varianten(daten, produkt):
    return daten.lesen(f"/api/articles/{produkt['id']}")["variants"]


def _variante(daten, produkt, variant_id):
    return next(v for v in _varianten(daten, produkt) if v["id"] == variant_id)


# ---------------------------------------------------------------------------
# Regel 1: geaenderte Spezifikation -> anderer Artikel
# ---------------------------------------------------------------------------

def test_geaenderte_breite_verknuepft_neu_und_zurueck(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    a = angebot["items"][0]
    assert a["variant_id"] and a["variant_number"]
    assert len(_varianten(daten, produkt)) == 1

    angebot["items"][0]["width"] = 150
    angebot = _speichern(daten, angebot)
    b = angebot["items"][0]
    assert b["variant_id"] != a["variant_id"], "neue Breite, neuer Artikel"
    assert b["variant_number"] != a["variant_number"]
    neu = _variante(daten, produkt, b["variant_id"])
    assert neu["width"] == 150
    assert neu["article_number_7"] == b["variant_number"]
    assert len(_varianten(daten, produkt)) == 2

    # Zurueck auf die alte Breite: wieder Artikel A, kein dritter.
    angebot["items"][0]["width"] = 100
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["variant_id"] == a["variant_id"]
    assert angebot["items"][0]["variant_number"] == a["variant_number"]
    assert len(_varianten(daten, produkt)) == 2

    # Ein weiteres Angebot mit der Spezifikation von B findet B.
    zweites = _angebot(daten, kunde, daten.position(produkt, width=150))
    assert zweites["items"][0]["variant_id"] == b["variant_id"]
    assert len(_varianten(daten, produkt)) == 2


def test_material_und_template_wert_zaehlen_auch(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt))
    a = angebot["items"][0]["variant_id"]

    angebot["items"][0]["material_thickness"] = 70
    angebot = _speichern(daten, angebot)
    b = angebot["items"][0]["variant_id"]
    assert b != a

    angebot["items"][0]["template_values"] = {"stanzung": "euroloch"}
    angebot = _speichern(daten, angebot)
    c = angebot["items"][0]["variant_id"]
    assert c not in (a, b)
    assert _variante(daten, produkt, c)["template_values"] == {"stanzung": "euroloch"}


def test_unbeteiligte_aenderung_laesst_den_artikel(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt))
    vorher = dict(angebot["items"][0])
    anzahl = len(_varianten(daten, produkt))

    angebot["items"][0].update(quantity=7000, price_per_1000=130.0, notes="Bitte sauber stapeln")
    angebot = _speichern(daten, angebot, notes="Kopfnotiz")
    item = angebot["items"][0]
    assert (item["variant_id"], item["variant_number"]) == (vorher["variant_id"], vorher["variant_number"])
    assert item["quantity"] == 7000
    assert len(_varianten(daten, produkt)) == anzahl


def test_typrauschen_ist_keine_aenderung(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, width=89))
    vorher = angebot["items"][0]["variant_id"]
    anzahl = len(_varianten(daten, produkt))

    angebot["items"][0].update(width="89", length="200.0", material_look="", print_motif=None,
                               template_values={})
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["variant_id"] == vorher
    assert len(_varianten(daten, produkt)) == anzahl


def test_altbestand_bleibt_bei_unbeteiligter_aenderung(daten):
    if not MONGO_URL:
        pytest.skip("MONGO_URL fehlt")
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    alt = angebot["items"][0]
    # Gespeicherte Spezifikation passt nicht mehr zum Artikel (Altbestand
    # aus der Zeit, als das PUT nicht verknuepfte).
    _mongo().sales_quotes.update_one({"id": angebot["id"]}, {"$set": {"items.0.width": 333}})
    angebot = daten.lesen(f"/api/sales-quotes/{angebot['id']}")
    anzahl = len(_varianten(daten, produkt))

    angebot["items"][0]["notes"] = "nur eine Notiz"
    angebot = _speichern(daten, angebot)
    item = angebot["items"][0]
    assert (item["variant_id"], item["variant_number"]) == (alt["variant_id"], alt["variant_number"])
    assert item["width"] == 333
    assert len(_varianten(daten, produkt)) == anzahl


def test_veralteter_artikel_aus_dem_browser_gilt_nicht(daten):
    """Unveraenderte Spezifikation, aber eine andere variant_id im Rumpf
    (veralteter Stand): es gilt die gespeicherte. Am Angebot gibt es keine
    bewusste Artikelwahl."""
    kunde, produkt = _kunde(daten), daten.artikel()
    anderes = _angebot(daten, kunde, daten.position(produkt, width=444))["items"][0]
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    richtig = dict(angebot["items"][0])

    angebot["items"][0].update(variant_id=anderes["variant_id"], variant_number=anderes["variant_number"])
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["variant_id"] == richtig["variant_id"]
    assert angebot["items"][0]["variant_number"] == richtig["variant_number"]


def test_neue_position_im_put_wird_verknuepft(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    erste = angebot["items"][0]

    neu = daten.position(produkt, width=100, position_number=2, id=str(uuid.uuid4()),
                         unit_price=0.12, total_price=600.0)
    angebot["items"].append(neu)
    angebot = _speichern(daten, angebot)
    assert angebot["items"][1]["variant_id"] == erste["variant_id"]
    assert angebot["items"][1]["variant_number"] == erste["variant_number"]


def test_lagerware_bleibt_verknuepft(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    variante = _angebot(daten, kunde, daten.position(produkt, width=100))["items"][0]
    angebot = _angebot(daten, kunde, daten.position(
        produkt, width=100, is_stock_item=True,
        variant_id=variante["variant_id"], variant_number=variante["variant_number"]))
    assert angebot["items"][0]["variant_id"] == variante["variant_id"]
    anzahl = len(_varianten(daten, produkt))

    angebot["items"][0]["width"] = 120
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["variant_id"] == variante["variant_id"]
    assert len(_varianten(daten, produkt)) == anzahl


def test_position_ohne_produkt_bleibt(daten):
    kunde = _kunde(daten)
    angebot = _angebot(daten, kunde, {
        "position_number": 1, "article_id": "", "article_name": "Freitext-Beutel",
        "width": 100, "length": 200, "quantity": 1000, "price_per_1000": 50.0})
    item = angebot["items"][0]
    assert item["article_id"] == "unknown" and not item.get("variant_id")

    angebot["items"][0]["width"] = 180
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["article_id"] == "unknown"
    assert not angebot["items"][0].get("variant_id")
    assert not angebot["items"][0].get("variant_number")


# ---------------------------------------------------------------------------
# Regel 2: erst nach allen Pruefungen
# ---------------------------------------------------------------------------

def test_abgelehntes_put_legt_keinen_artikel_an(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt),
                       daten.position(produkt, position_number=2, width=300))
    anzahl = len(_varianten(daten, produkt))

    angebot["items"][0]["width"] = 555
    angebot["items"][1]["quantity"] = "sehr viel"
    r = _put(daten, angebot)
    assert r.status_code == 422, r.text
    assert len(_varianten(daten, produkt)) == anzahl, "abgelehnt, aber Artikel angelegt"

    angebot["items"][1]["quantity"] = 5000
    angebot["items"][0]["customer_article_number"] = "X" * 61
    r = _put(daten, angebot)
    assert r.status_code == 422, r.text
    assert len(_varianten(daten, produkt)) == anzahl


# ---------------------------------------------------------------------------
# Regel 3: die Kunden-Artikelnummer folgt dem Artikel
# ---------------------------------------------------------------------------

def test_kunden_artikelnummer_folgt_dem_artikel(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    _angebot(daten, kunde, daten.position(produkt, width=100, customer_article_number="KD-A"))
    _angebot(daten, kunde, daten.position(produkt, width=200, customer_article_number="KD-B"))

    # Breite 100 -> 200, Nummer unveraendert: die fuer B gemerkte gilt.
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    assert angebot["items"][0]["customer_article_number"] == "KD-A"
    angebot["items"][0]["width"] = 200
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["customer_article_number"] == "KD-B"

    # Breite 100 -> 300 (neuer Artikel ohne gemerkte Nummer): geleert.
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    angebot["items"][0]["width"] = 300
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0].get("customer_article_number") in (None, "")
    # ... und fuer den neuen Artikel ist nicht die alte Nummer gemerkt.
    assert _angebot(daten, kunde, daten.position(produkt, width=300))["items"][0] \
        .get("customer_article_number") in (None, "")
    # A behaelt seine.
    assert _angebot(daten, kunde, daten.position(produkt, width=100))["items"][0] \
        ["customer_article_number"] == "KD-A"

    # Nummer im selben Speichern geaendert: sie gilt und wird fuer den neuen
    # Artikel gemerkt.
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    angebot["items"][0].update(width=400, customer_article_number="KD-D")
    angebot = _speichern(daten, angebot)
    assert angebot["items"][0]["customer_article_number"] == "KD-D"
    assert _angebot(daten, kunde, daten.position(produkt, width=400))["items"][0] \
        ["customer_article_number"] == "KD-D"
    assert _angebot(daten, kunde, daten.position(produkt, width=100))["items"][0] \
        ["customer_article_number"] == "KD-A"


def test_versendetes_angebot_folgt_ebenfalls(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _angebot(daten, kunde, daten.position(produkt, width=100))
    angebot = _speichern(daten, angebot, status="sent")
    assert angebot["status"] == "sent"
    a = angebot["items"][0]["variant_id"]

    angebot["items"][0]["width"] = 160
    angebot = _speichern(daten, angebot)
    assert angebot["status"] == "sent"
    assert angebot["items"][0]["variant_id"] != a
    assert _variante(daten, produkt, angebot["items"][0]["variant_id"])["width"] == 160


# ---------------------------------------------------------------------------
# Freigabe: die gewaehlte Alternative ist eine geaenderte Spezifikation
# ---------------------------------------------------------------------------
#
# Das `ApprovalModal` (frontend/src/components/sales/quote/ApprovalModal.js,
# `saveApproval`) schreibt die gewaehlte Material- bzw. Druck-Alternative und
# die aufgeloesten Template-Alternativen (`{primary, alternatives}` ->
# Einzelwert) in die Positionsfelder, speichert per `PUT` und ruft danach
# `approve`. Bis 2026-11-12 blieb dabei der Artikel der Basis stehen, und
# Bestellung, AB, Wareneingang und Lager erbten ihn zur Spezifikation der
# Alternative.

def _freigeben_wie_modal(daten, angebot, material_alt=-1, template_wahl=None):
    """Baut den `PUT` so, wie `ApprovalModal.saveApproval` ihn schickt."""
    template_wahl = template_wahl or {}
    items = []
    for item in angebot["items"]:
        werte = {}
        for k, v in (item.get("template_values") or {}).items():
            if isinstance(v, dict) and "primary" in v:
                werte[k] = template_wahl.get(k, v["primary"])
            else:
                werte[k] = v
        ueber = {}
        alternativen = item.get("material_alternatives") or []
        if 0 <= material_alt < len(alternativen):
            alt = alternativen[material_alt]
            for feld in ("material", "material_thickness", "material_look"):
                if alt.get(feld) is not None:
                    ueber[feld] = alt[feld]
            if isinstance(alt.get("compound_materials"), list):
                ueber["compound_materials"] = alt["compound_materials"]
        items.append({**item, **ueber, "approved": True,
                      "selected_quantity": item.get("quantity"),
                      "selected_material_alt": material_alt, "selected_print_alt": -1,
                      "template_values": werte})
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", timeout=TIMEOUT,
                    json={"items": items, "subtotal": angebot.get("subtotal"),
                          "tax_amount": angebot.get("tax_amount"),
                          "total_amount": angebot.get("total_amount")})
    assert r.status_code == 200, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{angebot['id']}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return daten.lesen(f"/api/sales-quotes/{angebot['id']}")


def _mit_alternativen(daten, kunde, produkt, **felder):
    lieferant = daten.lieferant()
    return _angebot(daten, kunde, daten.position(
        produkt, material="pe", material_thickness=50,
        material_alternatives=[{"material": "pp", "material_thickness": 40}],
        template_values={"farbe": {"primary": "rot", "alternatives": ["blau"]}},
        purchase_price_per_1000=80.0, supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        **felder))


def test_freigabe_mit_material_alternative_folgt_bis_in_bestellung_und_ab(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _mit_alternativen(daten, kunde, produkt)
    basis = angebot["items"][0]["variant_id"]
    assert _variante(daten, produkt, basis)["material"] == "pe"

    angebot = _freigeben_wie_modal(daten, angebot, material_alt=0)
    item = angebot["items"][0]
    assert angebot["status"] == "approved"
    assert (item["material"], item["material_thickness"]) == ("pp", 40)
    assert item["variant_id"] != basis, "die Alternative ist ein anderer Artikel"
    variante = _variante(daten, produkt, item["variant_id"])
    assert (variante["material"], variante["material_thickness"]) == ("pp", 40)
    assert variante["article_number_7"] == item["variant_number"]

    kette = daten.bestellt(kunde=kunde, angebot=angebot)
    assert kette["angebot"]["items"][0]["variant_id"] == item["variant_id"]
    assert kette["bestellung"]["items"][0]["variant_id"] == item["variant_id"]
    assert kette["bestellung"]["items"][0]["material"] == "pp"
    assert kette["ab"]["items"][0]["variant_id"] == item["variant_id"]


def test_freigabe_mit_template_alternative_folgt(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _mit_alternativen(daten, kunde, produkt)
    basis = angebot["items"][0]["variant_id"]

    angebot = _freigeben_wie_modal(daten, angebot, template_wahl={"farbe": "blau"})
    item = angebot["items"][0]
    assert item["template_values"] == {"farbe": "blau"}
    assert item["variant_id"] != basis
    assert _variante(daten, produkt, item["variant_id"])["template_values"] == {"farbe": "blau"}


def test_freigabe_mit_original_laesst_den_artikel(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    angebot = _mit_alternativen(daten, kunde, produkt)
    basis = angebot["items"][0]["variant_id"]
    anzahl = len(_varianten(daten, produkt))

    # "Original" bei Material, bei der Template-Alternative `primary`: das
    # Objekt wird zum Einzelwert mit demselben Wert - keine Aenderung.
    angebot = _freigeben_wie_modal(daten, angebot, material_alt=-1)
    item = angebot["items"][0]
    assert item["template_values"] == {"farbe": "rot"}
    assert item["material"] == "pe"
    assert item["variant_id"] == basis
    assert len(_varianten(daten, produkt)) == anzahl

    kette = daten.bestellt(kunde=kunde, angebot=angebot)
    assert kette["bestellung"]["items"][0]["variant_id"] == basis
    assert kette["ab"]["items"][0]["variant_id"] == basis


def test_freigabe_laesst_lagerware_verknuepft(daten):
    kunde, produkt = _kunde(daten), daten.artikel()
    variante = _angebot(daten, kunde, daten.position(produkt, width=100))["items"][0]
    angebot = _angebot(daten, kunde, daten.position(
        produkt, width=100, is_stock_item=True,
        variant_id=variante["variant_id"], variant_number=variante["variant_number"],
        material_alternatives=[{"material": "pp", "material_thickness": 40}]))
    anzahl = len(_varianten(daten, produkt))

    angebot = _freigeben_wie_modal(daten, angebot, material_alt=0)
    assert angebot["items"][0]["variant_id"] == variante["variant_id"]
    assert len(_varianten(daten, produkt)) == anzahl
