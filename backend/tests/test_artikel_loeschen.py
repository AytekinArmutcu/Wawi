"""Artikel (Variante) und Produkt loeschen - nur ohne Verweise (seit 2026-11-12).

Vorher liessen sich beide loeschen, obwohl Belege, Lagerbestand,
Lagerware-Stammsatz oder Muster auf sie zeigten: ein Artikel ueber
``PUT /articles/{id}`` ohne die Variante, ein Produkt ueber
``DELETE /articles/{id}`` und ``POST /articles/bulk-delete``, und still
ueber das Zusammenlegen doppelter Varianten (``process_variants_for_duplicates``
warf die spaeter stehende weg). Jeder Verweis sperrt, auch aus einem alten
oder abgelehnten Beleg (CLAUDE.md 5.1a).

Teile:
1. Die Fundstellen-Tabelle gegen alle Sammlungen im Code (Sucher).
2. Der Helfer gegen eine Wegwerf-Datenbank (ein Zugriff je Sammlung).
3. Die Endpunkte ueber die API mit eigenen Daten (`_testdaten`).
"""
import asyncio
import itertools
import os
import re
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, Testdaten, artikelnummer, direkt_entfernen, sitzung  # noqa: E402
from routes.helpers import artikel_verweise  # noqa: E402
from routes.helpers.artikel_verweise import FUNDSTELLEN  # noqa: E402

TIMEOUT = 30
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. Keine Sammlung vergessen
# ---------------------------------------------------------------------------

#: Sammlungen, die keinen Artikel festhalten - mit Grund. Wer eine neue
#: Sammlung anlegt, traegt sie hier oder in `artikel_verweise.FUNDSTELLEN` ein.
OHNE_ARTIKELBEZUG = {
    # Das Produkt selbst.
    "articles": "der Stammsatz selbst",
    # Gehen mit, sperren nicht (`gemerkte_nummern_entfernen`).
    "customer_article_numbers": "gemerkte Kunden-Artikelnummern, nur Komfort - werden abgeraeumt",
    # Das Formular des Produkts (1:1, `article_id`) ist Einstellung, kein
    # Beleg; es haengt am Produkt und nicht umgekehrt.
    "product_templates": "Formular des Produkts, Einstellung",
    "product_template_versions": "Versionen des Formulars",
    # Haengen am Muster, das selbst sperrt.
    "sample_movements": "Bewegungen je Muster (sample_id)",
    # Tragen nur Verpackungspositionen, die selbst sperren.
    "registered_freight": "packing_item_ids, keine article_id",
    # Laufzettel: nur Artikelnamen (RunningSheetArticle).
    "running_sheets": "nur Artikelnamen",
    # Ohne jede Artikelangabe.
    "business_rules": "Regeln (Gewichtsformel haengt am Produktnamen und wird abgeraeumt)",
    "company_settings": "-", "commission_partners": "-", "commissions": "-",
    "confirmation_folders": "-", "customer_files": "-", "customer_history": "-",
    "customers": "-", "dunning_processes": "-", "dunning_runs": "-",
    "email_attachments": "-", "field_library": "-", "incoming_invoices": "-",
    "mail_signaturen": "-",
    "demo_seed": "Marke des Demobestands (Version, Datum, Mengen)",
    "note_templates": "-", "number_counters": "-", "order_folders": "-",
    "product_settings": "-", "purchase_folders": "-", "quote_folders": "-",
    "sales_folders": "-", "sent_emails": "-", "settings": "-", "suppliers": "-",
    "transport_providers": "-", "users": "-",
}


def _sammlungen_im_code() -> set:
    benutzt = set()
    for datei in list((BACKEND / "routes").rglob("*.py")) + list((BACKEND / "services").rglob("*.py")):
        text = datei.read_text(encoding="utf-8")
        benutzt.update(re.findall(r"\bdb\.([a-z_]+)\.", text))
        benutzt.update(re.findall(r"\bdb\[\"([a-z_]+)\"\]", text))
    # Zugriffe ueber eine Konstante (`db[SAMMLUNG]` in `kundenartikel`) und
    # der alte Produktionsplan, den nur noch Auskunft und Reset kennen.
    benutzt.add(artikel_verweise.GEMERKTE_NUMMERN)
    benutzt.add("production_plan")
    return benutzt


def test_jede_sammlung_ist_zugeordnet():
    erfasst = {f.sammlung for f in FUNDSTELLEN}
    offen = sorted(_sammlungen_im_code() - erfasst - set(OHNE_ARTIKELBEZUG))
    assert not offen, (
        "Sammlung weder in artikel_verweise.FUNDSTELLEN noch in OHNE_ARTIKELBEZUG: "
        + ", ".join(offen))


def test_der_sucher_findet_ueberhaupt_etwas():
    benutzt = _sammlungen_im_code()
    for pflicht in ("sales_quotes", "packing_items", "stock_articles", "production_plan",
                    "customer_article_numbers"):
        assert pflicht in benutzt, pflicht
    erfasst = {f.sammlung for f in FUNDSTELLEN}
    for pflicht in ("sales_inquiries", "purchase_inquiries", "sales_quotes",
                    "order_confirmations", "purchase_orders", "invoices", "credit_notes",
                    "delivery_notes", "packing_items", "stock_articles", "sample_articles",
                    "decorated_articles"):
        assert pflicht in erfasst, pflicht
    assert not erfasst & set(OHNE_ARTIKELBEZUG)


def test_jede_sammlung_mit_artikel_im_modell_steht_in_der_tabelle():
    """Ein Modell mit `article_id`/`variant_id` gehoert zu einer Fundstelle -
    hier ueber den Klassennamen, gegen die Zuordnung unten."""
    modelle = {
        "InvoiceItem": "invoices", "PackingItem": "packing_items",
        "PurchaseInquiryItem": "purchase_inquiries", "InquiryItem": "sales_inquiries",
        "QuoteItem": "sales_quotes", "DecoratedArticle": "decorated_articles",
        "SampleArticle": "sample_articles", "StockArticle": "stock_articles",
        "ProductTemplate": "product_templates",
    }
    gefunden = set()
    for datei in (BACKEND / "models").glob("*.py"):
        klasse = None
        for zeile in datei.read_text(encoding="utf-8").splitlines():
            m = re.match(r"class (\w+)\(", zeile)
            if m:
                klasse = m.group(1)
            elif klasse and re.match(r"\s+(article_id|variant_id)\s*:", zeile):
                gefunden.add(klasse)
    erwartet = {k for k in gefunden if not k.endswith(("Create", "Update"))}
    unbekannt = sorted(erwartet - set(modelle))
    assert not unbekannt, f"Neues Modell mit Artikelbezug, bitte zuordnen: {unbekannt}"
    erfasst = {f.sammlung for f in FUNDSTELLEN} | set(OHNE_ARTIKELBEZUG)
    for klasse, sammlung in modelle.items():
        assert sammlung in erfasst, (klasse, sammlung)


def test_meldung_in_der_reihenfolge_der_tabelle():
    text = artikel_verweise.verweise_text(
        {"Pickliste/Lagerbestand": 2, "Bestellungen": 1, "Angebote": 3})
    assert text == "3 Angeboten, 1 Bestellung, Pickliste/Lagerbestand (2 Positionen)"
    assert artikel_verweise.verweise_text({"Angebote": 1}) == "1 Angebot"


# ---------------------------------------------------------------------------
# 2. Der Helfer gegen eine Wegwerf-Datenbank
# ---------------------------------------------------------------------------

class _Zaehler:
    """Zaehlt die Zugriffe je Sammlung."""

    def __init__(self, db):
        self.db = db
        self.zugriffe = []

    def __getitem__(self, name):
        self.zugriffe.append(name)
        return self.db[name]


def _wegwerf_db():
    url = os.environ.get("MONGO_URL", "")
    if not BASE_URL or not url:
        pytest.skip("keine Datenbank")
    from motor.motor_asyncio import AsyncIOMotorClient
    client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=3000)
    return client, client[f"test_artikelverweise_{uuid.uuid4().hex[:8]}"]


def test_helfer_findet_jede_fundstelle_mit_einem_zugriff_je_sammlung():
    async def lauf():
        client, db = _wegwerf_db()
        try:
            A = "prod-a"
            await db.sales_quotes.insert_many([
                {"id": "q1", "items": [{"article_id": A, "variant_id": "v1"},
                                       {"article_id": A, "variant_id": "v2"}]},
                {"id": "q2", "items": [{"article_id": A, "variant_id": "v1"}]},
                # Produkt und Variante an verschiedenen Positionen: kein Treffer
                {"id": "q3", "items": [{"article_id": A, "variant_id": "fremd"},
                                       {"article_id": "anderes", "variant_id": "v3"}]},
            ])
            await db.invoices.insert_one(
                {"id": "r1", "items": [{"article_id": A, "article_number": "NR-3"}]})
            await db.packing_items.insert_many([
                {"id": "p1", "article_id": A, "variant_id": "v1"},
                {"id": "p2", "article_id": A, "variant_id": None},
            ])
            await db.production_plan.insert_one({"id": "pp", "article_id": A, "variant_id": "v2"})
            await db.stock_articles.insert_one({"id": "s1", "article_id": "anderes",
                                                "variant_id": "v1"})

            varianten = [{"id": "v1", "article_number_7": "NR-1"},
                         {"id": "v2", "article_number_7": "NR-2"},
                         {"id": "v3", "article_number_7": "NR-3"},
                         {"id": "v4", "article_number_7": "NR-4"}]
            zaehler = _Zaehler(db)
            ergebnis = await artikel_verweise.verweise_auf_varianten(
                zaehler, A, ["v1", "v2", "v3", "v4"], varianten)
            assert sorted(zaehler.zugriffe) == sorted(f.sammlung for f in FUNDSTELLEN)
            assert ergebnis == {
                "v1": {"Angebote": 2, "Pickliste/Lagerbestand": 1},
                "v2": {"Angebote": 1, "alter Produktionsplan": 1},
                "v3": {"Rechnungen": 1},
            }

            zaehler = _Zaehler(db)
            produkte = await artikel_verweise.verweise_auf_produkte(
                zaehler, [A, "anderes", "leer"])
            assert sorted(zaehler.zugriffe) == sorted(f.sammlung for f in FUNDSTELLEN)
            assert produkte[A] == {"Angebote": 3, "Rechnungen": 1,
                                   "alter Produktionsplan": 1, "Pickliste/Lagerbestand": 2}
            assert produkte["anderes"] == {"Angebote": 1, "Lagerware": 1}
            assert "leer" not in produkte

            await db.customer_article_numbers.insert_many([
                {"customer_id": "k", "article_id": A, "variant_id": "v1", "number": "x"},
                {"customer_id": "k", "article_id": A, "variant_id": "v2", "number": "y"},
                {"customer_id": "k", "article_id": "anderes", "variant_id": "v1", "number": "z"},
            ])
            assert await artikel_verweise.gemerkte_nummern_entfernen(db, A, ["v1"]) == 1
            assert await artikel_verweise.gemerkte_nummern_entfernen(db, A) == 1
            assert await db.customer_article_numbers.count_documents({}) == 1
        finally:
            await client.drop_database(db.name)
            client.close()

    asyncio.run(lauf())


# ---------------------------------------------------------------------------
# 3. Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture
def daten():
    d = Testdaten(sitzung(), f"TEST_ArtikelLoeschen_{uuid.uuid4().hex[:6]}")
    yield d
    d.aufraeumen()


#: Fortlaufend, damit zwei Varianten eines Produkts nie dieselbe Laenge
#: bekommen. Vorher war sie zufaellig aus 500 Werten: bei drei Varianten traf
#: es gelegentlich zwei gleiche, das Backend legte sie als Dublette zusammen,
#: und der Test bekam zwei statt drei Varianten (in der CI aufgefallen).
_LAENGE = itertools.count(200)


def _variante(**felder):
    v = {"id": str(uuid.uuid4()), "article_number_7": artikelnummer("6"),
         "material": "PE", "material_thickness": 50.0, "width": 100.0,
         "length": float(next(_LAENGE))}
    v.update(felder)
    return v


def _produkt(daten, anzahl=2):
    return daten.artikel(variants=[_variante() for _ in range(anzahl)])


def _ohne(daten, produkt, variant_id):
    """``PUT /articles/{id}`` ohne diese Variante - der Weg der Oberflaeche."""
    aktuell = daten.lesen(f"/api/articles/{produkt['id']}")
    aktuell["variants"] = [v for v in aktuell["variants"] if v["id"] != variant_id]
    return daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=aktuell,
                       timeout=TIMEOUT)


def _variant_ids(daten, produkt):
    return [v["id"] for v in daten.lesen(f"/api/articles/{produkt['id']}")["variants"]]


def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _beleg_position(produkt, variante, **felder):
    item = {"position_number": 1, "article_id": produkt["id"], "article_name": produkt["name"],
            "variant_id": variante["id"], "variant_number": variante["article_number_7"],
            "quantity": 4000, "price_per_1000": 88.0, "staffed_prices": [{"quantity": 4000}],
            "is_stock_item": True}
    item.update(felder)
    return item


def _sperrt(daten, produkt, variante, bezeichnung):
    vorher = _variant_ids(daten, produkt)
    r = _ohne(daten, produkt, variante["id"])
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert f"Artikel {variante['article_number_7']} lässt sich nicht löschen" in detail
    assert bezeichnung in detail, detail
    assert _variant_ids(daten, produkt) == vorher


@braucht_api
def test_variante_ohne_verweis_geht_samt_gemerkter_nummer(daten):
    produkt = _produkt(daten)
    weg, bleibt = produkt["variants"]
    client, db = _mongo()
    try:
        db.customer_article_numbers.insert_many([
            {"id": str(uuid.uuid4()), "customer_id": daten.marke, "article_id": produkt["id"],
             "variant_id": weg["id"], "number": "KD-1"},
            {"id": str(uuid.uuid4()), "customer_id": daten.marke, "article_id": produkt["id"],
             "variant_id": bleibt["id"], "number": "KD-2"},
        ])
        r = _ohne(daten, produkt, weg["id"])
        assert r.status_code == 200, r.text
        assert _variant_ids(daten, produkt) == [bleibt["id"]]
        rest = list(db.customer_article_numbers.find({"customer_id": daten.marke}))
        assert [d["variant_id"] for d in rest] == [bleibt["id"]]
    finally:
        db.customer_article_numbers.delete_many({"customer_id": daten.marke})
        client.close()


@braucht_api
def test_variante_im_angebot_sperrt(daten):
    produkt = _produkt(daten)
    variante = produkt["variants"][0]
    daten.angebot(positionen=[_beleg_position(produkt, variante)])
    _sperrt(daten, produkt, variante, "1 Angebot")


@braucht_api
def test_variante_im_abgelehnten_angebot_sperrt(daten):
    produkt = _produkt(daten)
    variante = produkt["variants"][0]
    angebot = daten.angebot(positionen=[_beleg_position(produkt, variante)])
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json={"status": "rejected"},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["status"] == "rejected"
    _sperrt(daten, produkt, variante, "1 Angebot")


@braucht_api
def test_variante_in_bestellung_sperrt(daten):
    produkt = _produkt(daten)
    variante = produkt["variants"][0]
    kunde, lieferant = daten.kunde(), daten.lieferant()
    r = daten.s.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde["id"], "supplier_id": lieferant["id"], "status_target": "draft",
        "items": [_beleg_position(produkt, variante, purchase_price_per_1000=9.0,
                                  sales_price_per_1000=17.0)]})
    assert r.status_code == 200, r.text
    daten.merken(f"/api/purchase-orders/{r.json()['order_id']}")
    _sperrt(daten, produkt, variante, "1 Bestellung")


@braucht_api
def test_variante_in_rechnung_sperrt_ueber_die_artikelnummer(daten):
    """Das Rechnungsmodell fuehrt keine `variant_id` - die Nummer genuegt."""
    produkt = _produkt(daten)
    variante = produkt["variants"][0]
    kunde = daten.kunde()
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "items": [{"article_id": produkt["id"], "article_name": produkt["name"],
                   "article_number": variante["article_number_7"],
                   "quantity": 1000, "price_per_1000": 10.0}]})
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/invoices/{r.json()['id']}")
    _sperrt(daten, produkt, variante, "1 Rechnung")


@braucht_api
def test_variante_im_lagerbestand_und_als_lagerware_sperrt(daten):
    produkt = _produkt(daten, anzahl=3)
    bestand, stamm, frei = produkt["variants"]
    try:
        # Lagerbestand ohne Stammsatz: Zugang buchen, Stammsatz wieder weg -
        # die Lagerposition bleibt (CLAUDE.md 5.5c).
        r = daten.s.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
            "article_id": produkt["id"], "variant_id": bestand["id"], "initial_quantity": 500})
        assert r.status_code == 200, r.text
        assert daten.s.delete(f"{BASE_URL}/api/stock-articles/{r.json()['id']}",
                              timeout=TIMEOUT).status_code == 200
        _sperrt(daten, produkt, bestand, "Pickliste/Lagerbestand (1 Position)")

        r = daten.s.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
            "article_id": produkt["id"], "variant_id": stamm["id"]})
        assert r.status_code == 200, r.text
        daten.merken(f"/api/stock-articles/{r.json()['id']}")
        _sperrt(daten, produkt, stamm, "Lagerware (Stammsatz)")

        assert _ohne(daten, produkt, frei["id"]).status_code == 200
    finally:
        direkt_entfernen("packing_items", filter_={"article_id": produkt["id"]})


@braucht_api
def test_variante_im_musterlager_sperrt(daten):
    produkt = _produkt(daten)
    variante = produkt["variants"][0]
    client, db = _mongo()
    muster_id = f"{daten.marke}-muster"
    try:
        db.sample_articles.insert_one({"id": muster_id, "article_id": produkt["id"],
                                       "variant_id": variante["id"], "property_hash": muster_id,
                                       "quantity": 3})
        _sperrt(daten, produkt, variante, "Musterlager (1 Muster)")
    finally:
        db.sample_articles.delete_many({"id": muster_id})
        client.close()


@braucht_api
def test_produkt_mit_verweis_bleibt_ohne_geht(daten):
    benutzt, frei = _produkt(daten), _produkt(daten)
    daten.angebot(positionen=[_beleg_position(benutzt, benutzt["variants"][0])])

    r = daten.s.delete(f"{BASE_URL}/api/articles/{benutzt['id']}", timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert f"Produkt {benutzt['name']} lässt sich nicht löschen" in r.json()["detail"]
    assert "1 Angebot" in r.json()["detail"]
    assert "stilllegen" in r.json()["detail"]
    daten.lesen(f"/api/articles/{benutzt['id']}")

    r = daten.s.delete(f"{BASE_URL}/api/articles/{frei['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert daten.s.get(f"{BASE_URL}/api/articles/{frei['id']}", timeout=TIMEOUT).status_code == 404


@braucht_api
def test_mehrfach_loeschen_loescht_die_freien(daten):
    benutzt, frei1, frei2 = _produkt(daten), _produkt(daten), _produkt(daten)
    daten.angebot(positionen=[_beleg_position(benutzt, benutzt["variants"][0])])

    r = daten.s.post(f"{BASE_URL}/api/articles/bulk-delete", timeout=TIMEOUT,
                     json=[benutzt["id"], frei1["id"], frei2["id"]])
    assert r.status_code == 200, r.text
    antwort = r.json()
    assert antwort["deleted_count"] == 2
    assert [n["id"] for n in antwort["nicht_geloescht"]] == [benutzt["id"]]
    assert antwort["nicht_geloescht"][0]["name"] == benutzt["name"]
    assert "1 Angebot" in antwort["nicht_geloescht"][0]["grund"]
    assert "2 Produkte gelöscht" in antwort["message"]
    assert "1 nicht gelöscht" in antwort["message"]
    daten.lesen(f"/api/articles/{benutzt['id']}")
    for p in (frei1, frei2):
        assert daten.s.get(f"{BASE_URL}/api/articles/{p['id']}", timeout=TIMEOUT).status_code == 404


@braucht_api
def test_doppelte_variante_mit_verweis_bleibt_stehen(daten):
    """Zwei Varianten mit gleichem Fingerprint: frueher blieb immer die erste,
    jetzt die mit Verweisen - auch wenn sie spaeter steht."""
    produkt = _produkt(daten)
    erste, zweite = produkt["variants"]
    daten.angebot(positionen=[_beleg_position(produkt, zweite)])

    aktuell = daten.lesen(f"/api/articles/{produkt['id']}")
    erste_neu = next(v for v in aktuell["variants"] if v["id"] == erste["id"])
    erste_neu["length"] = zweite["length"]   # jetzt gleiche Spezifikation
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=aktuell, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert len(r.json()["duplicate_variants_removed"]) == 1
    assert _variant_ids(daten, produkt) == [zweite["id"]]


@braucht_api
def test_doppelte_varianten_mit_verweisen_lassen_sich_nicht_zusammenlegen(daten):
    produkt = _produkt(daten)
    erste, zweite = produkt["variants"]
    daten.angebot(positionen=[_beleg_position(produkt, erste)])
    daten.angebot(positionen=[_beleg_position(produkt, zweite)])

    aktuell = daten.lesen(f"/api/articles/{produkt['id']}")
    next(v for v in aktuell["variants"] if v["id"] == erste["id"])["length"] = zweite["length"]
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=aktuell, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert "nicht zusammenlegen" in detail
    assert erste["article_number_7"] in detail and zweite["article_number_7"] in detail
    assert _variant_ids(daten, produkt) == [erste["id"], zweite["id"]]


@braucht_api
def test_doppelte_ohne_verweis_wie_bisher(daten):
    produkt = _produkt(daten)
    erste, zweite = produkt["variants"]
    aktuell = daten.lesen(f"/api/articles/{produkt['id']}")
    next(v for v in aktuell["variants"] if v["id"] == zweite["id"])["length"] = erste["length"]
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", json=aktuell, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _variant_ids(daten, produkt) == [erste["id"]]


@braucht_api
def test_nur_admin_loescht_produkte(daten):
    produkt = _produkt(daten)
    email = f"produkt-loeschen-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "ProduktLoeschen-" + uuid.uuid4().hex[:10]
    r = daten.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee",
        "first_name": "P", "last_name": "L",
        "permissions": {"can_view_master_data": True, "can_delete_master_data": True}})
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/users/{r.json()['id']}")
    m = requests.Session()
    login = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
                   timeout=TIMEOUT)
    m.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    assert m.delete(f"{BASE_URL}/api/articles/{produkt['id']}", timeout=TIMEOUT).status_code == 403
    assert m.post(f"{BASE_URL}/api/articles/bulk-delete", json=[produkt["id"]],
                  timeout=TIMEOUT).status_code == 403
