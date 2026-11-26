"""Produktauswahl, Artikelsuche und Artikel per ID ohne die Artikel aller
Produkte; neue Artikel werden angehaengt (seit 2026-11-24, CLAUDE.md §5.10).

Anlass: Aus einem Altsystem kommen etwa 1.000 Produkte mit zusammen bis zu
100.000 Artikeln. `GET /articles` liefert jedes Produkt samt allen Artikeln,
14 Stellen im Frontend luden das.

* `GET /articles/lookup` - alle Produkte ohne Artikel, mit `variant_count` und
  den Kennzeichen der Positionsformulare.
* `GET /articles/variant-search` - die treffenden Artikel ueber alle Produkte
  (Nummer oder Name), wie `matchArticles` im Browser.
* `GET /articles/variants/{id}` - ein Artikel samt Produktzeile.
* `auto_link_articles` und `add-variant` haengen einen neuen Artikel per
  `$push` an, statt das ganze Array zu schreiben: zwei gleichzeitige
  Speicherungen verloren vorher einen Artikel.
"""
import asyncio
import os
import re
import sys
import threading
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung  # noqa: E402

MARKE = "TEST_Produktauswahl"
AUSWAHL_FELDER = {
    "id", "name", "is_active", "variant_count",
    "has_material", "has_printing", "has_length", "has_bottom_width", "has_bottom_fold",
    "has_header", "has_side_pocket", "has_folds", "has_flap",
}
TREFFER_FELDER = {"id", "article_number_7", "name", "material", "material_thickness",
                  "width", "length"}
PASSWORT = "Produktauswahl-Test-2026!"


def _produkte():
    from routes.helpers import produkte
    return produkte


# ---------------------------------------------------------------------------
# Unit
# ---------------------------------------------------------------------------

def test_auswahl_zeile_vorgaben_wie_das_modell():
    zeile = _produkte().auswahl_zeile({
        "id": "p", "name": "Beutel", "variant_count": 3,
        "has_header": 1, "has_flap": None, "description": "geheim",
    })
    assert set(zeile) == AUSWAHL_FELDER
    # Altbestand ohne Feld: wie `models/article.py` (Material/Druck/Laenge an, Rest aus).
    assert zeile["has_material"] is True and zeile["has_printing"] is True
    assert zeile["has_length"] is True
    assert zeile["has_header"] is True and zeile["has_flap"] is False
    assert zeile["is_active"] is True and zeile["variant_count"] == 3
    assert _produkte().auswahl_zeile({"id": "x", "is_active": False})["is_active"] is False


def test_sortierung_deutsch_und_ohne_namen_unten():
    p = _produkte()
    zeilen = [{"id": str(i), "name": n} for i, n in
              enumerate(["zebra", "Zange", "Äpfel", "", "ameise", "Birne"])]
    assert [z["name"] for z in p.auswahl_sortiert(zeilen)] == [
        "ameise", "Äpfel", "Birne", "Zange", "zebra", ""]


def test_sortierschluessel_steht_neutral_und_bleibt_bei_den_kunden():
    from routes.helpers import kunden, suche
    assert kunden.sortierschluessel is suche.sortierschluessel
    assert suche.sortierschluessel("Élan") == "elan"


def test_suche_ergebnis_gruppiert_je_produkt():
    p = _produkte()
    zeilen = [
        {"id": "b", "name": "Zelt", "is_active": True, "v": {"id": "3", "article_number_7": "X1"}},
        {"id": "a", "name": "Äpfel", "is_active": False, "v": {"id": "2", "article_number_7": "x2"}},
        {"id": "a", "name": "Äpfel", "is_active": False, "v": {"id": "1", "article_number_7": "X1"}},
    ]
    erg = p.suche_ergebnis(zeilen)
    assert [g["article"]["id"] for g in erg] == ["a", "b"]
    assert erg[0]["article"] == {"id": "a", "name": "Äpfel", "is_active": False}
    assert [v["id"] for v in erg[0]["variants"]] == ["1", "2"]
    assert set(erg[0]["variants"][0]) == TREFFER_FELDER


# ---------------------------------------------------------------------------
# Routen
# ---------------------------------------------------------------------------

def _erste_route(pfad: str, methode: str = "GET") -> str:
    """Das Muster der ersten Route, die ``pfad`` faengt - in der Reihenfolge,
    in der FastAPI sie prueft."""
    from server import app
    from _routen import api_routen

    for r in api_routen(app):
        if methode not in (getattr(r, "methods", None) or ()):
            continue
        muster = "^" + re.sub(r"\{[^}]+\}", "[^/]+", r.path) + "$"
        if re.match(muster, pfad):
            return r.path
    return ""


@pytest.mark.parametrize("pfad, erwartet", [
    ("/api/articles/lookup", "/api/articles/lookup"),
    ("/api/articles/variant-search", "/api/articles/variant-search"),
    (f"/api/articles/variants/{uuid.uuid4()}", "/api/articles/variants/{variant_id}"),
    (f"/api/articles/{uuid.uuid4()}", "/api/articles/{article_id}"),
])
def test_die_neuen_pfade_kommen_vor_der_produkt_id(pfad, erwartet):
    assert _erste_route(pfad) == erwartet


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def s():
    return sitzung()


@pytest.fixture(scope="module")
def daten(s):
    d = Testdaten(s, MARKE)
    yield d
    d.aufraeumen()


def _get(s, pfad, status=200, **params):
    r = s.get(f"{BASE_URL}/api{pfad}", params=params, timeout=TIMEOUT)
    assert r.status_code == status, r.text
    return r


def _variante(nummer=None, **felder):
    v = {"material": "pe", "material_thickness": 50, "width": 100, "length": 200,
         "template_values": {"verschluss": "zip", "farbe": "blau"}}
    if nummer:
        v["article_number_7"] = nummer
    v.update(felder)
    return v


def test_lookup_felder_ohne_artikel(s, daten):
    produkt = daten.artikel(
        description="Beschreibung geheim", article_text="Langtext geheim",
        translations={"en": {"name": "Uebersetzt geheim"}}, has_header=True,
        variants=[_variante(width=101), _variante(width=102), _variante(width=103)])
    r = _get(s, "/articles/lookup", q=produkt["name"])
    zeilen = [z for z in r.json() if z["id"] == produkt["id"]]
    assert len(zeilen) == 1, r.json()
    zeile = zeilen[0]
    assert set(zeile) == AUSWAHL_FELDER
    assert zeile["variant_count"] == 3
    assert zeile["has_header"] is True and zeile["has_material"] is True
    assert zeile["has_flap"] is False and zeile["is_active"] is True
    for geheim in ("geheim", "variants", "template_values"):
        assert geheim not in r.text
    assert r.headers["X-Total-Count"] == str(len(r.json()))


def test_lookup_ohne_q_vollstaendig_inaktive_dabei(s, daten):
    inaktiv = daten.artikel(is_active=False)
    r = _get(s, "/articles/lookup")
    alle = r.json()
    zeile = next((z for z in alle if z["id"] == inaktiv["id"]), None)
    assert zeile is not None and zeile["is_active"] is False
    assert zeile["variant_count"] == 0
    assert int(r.headers["X-Total-Count"]) == len(alle)
    assert "X-Truncated" not in r.headers
    assert [z["id"] for z in _produkte().auswahl_sortiert(alle)] == [z["id"] for z in alle]


def test_lookup_sortiert_deutsch(s, daten):
    zusatz = uuid.uuid4().hex[:6]
    for name in ("zebra", "Zange", "Äpfel", "ameise"):
        daten.artikel(name=f"{MARKE} {zusatz} {name}")
    namen = [z["name"] for z in _get(s, "/articles/lookup", q=f"{MARKE} {zusatz}").json()]
    assert namen == [f"{MARKE} {zusatz} {n}" for n in ("ameise", "Äpfel", "Zange", "zebra")]


def test_lookup_limit_kappt_mit_kopfzeilen(s, daten):
    daten.artikel()
    daten.artikel()
    r = _get(s, "/articles/lookup", limit=1)
    assert len(r.json()) == 1
    assert r.headers.get("X-Truncated") == "true"
    assert int(r.headers["X-Total-Count"]) >= 2


@pytest.fixture(scope="module")
def suchdaten(daten):
    """Zwei Produkte mit Artikeln, deren Nummer oder Name einen gemeinsamen
    Teil traegt, und eines, das nur im **Produktnamen** trifft."""
    teil = "zq" + uuid.uuid4().hex[:6]
    eins = daten.artikel(name=f"{MARKE} Suche B", variants=[
        _variante(f"{teil.upper()}-A2", width=1), _variante(f"{teil}-a1", width=2),
        _variante(f"XY{uuid.uuid4().hex[:6]}", width=3)])
    zwei = daten.artikel(name=f"{MARKE} Suche A", variants=[
        _variante(f"{teil}-B1", width=4),
        _variante(f"N{uuid.uuid4().hex[:6]}", name=f"Sonder {teil} Name", width=5)])
    drei = daten.artikel(name=f"{MARKE} {teil} nur im Produktnamen",
                         variants=[_variante(f"K{uuid.uuid4().hex[:6]}", width=6)])
    return {"teil": teil, "eins": eins, "zwei": zwei, "drei": drei}


def _nummern(antwort):
    return [(g["article"]["id"], [v["article_number_7"] for v in g["variants"]])
            for g in antwort.json()]


def test_suche_teilstring_nur_treffende_artikel(s, suchdaten):
    t = suchdaten["teil"]
    r = _get(s, "/articles/variant-search", q=t)
    # Produktname A vor B; je Produkt nach Nummer; das dritte Produkt trifft
    # nur im Produktnamen - das bildet das Frontend selbst aus dem Lookup.
    zwei_nummern = [v["article_number_7"] for v in suchdaten["zwei"]["variants"]]
    assert _nummern(r) == [
        (suchdaten["zwei"]["id"], [zwei_nummern[1], f"{t}-B1"]),
        (suchdaten["eins"]["id"], [f"{t}-a1", f"{t.upper()}-A2"]),
    ]
    assert r.headers["X-Total-Count"] == "4"
    assert "X-Truncated" not in r.headers
    gruppe = r.json()[0]
    assert gruppe["article"] == {"id": suchdaten["zwei"]["id"],
                                 "name": suchdaten["zwei"]["name"], "is_active": True}
    for v in gruppe["variants"]:
        assert set(v) == TREFFER_FELDER
    # Der Namenstreffer (Artikelname, nicht Nummer) ist dabei - wie `matchArticles`.
    assert gruppe["variants"][0]["name"] == f"Sonder {t} Name"


def test_suche_ohne_gross_klein(s, suchdaten):
    t = suchdaten["teil"]
    assert _nummern(_get(s, "/articles/variant-search", q=t.upper())) == \
        _nummern(_get(s, "/articles/variant-search", q=t))


def test_suche_kappt_nach_artikeln(s, suchdaten):
    r = _get(s, "/articles/variant-search", q=suchdaten["teil"], limit=1)
    assert sum(len(g["variants"]) for g in r.json()) == 1
    assert r.headers["X-Total-Count"] == "4"
    assert r.headers.get("X-Truncated") == "true"
    r = _get(s, "/articles/variant-search", q=suchdaten["teil"], limit=1000)
    assert sum(len(g["variants"]) for g in r.json()) == 4  # Deckel 100, hier egal


@pytest.mark.parametrize("q", ["", "   "])
def test_suche_leerer_begriff(s, q):
    r = _get(s, "/articles/variant-search", q=q)
    assert r.json() == [] and r.headers["X-Total-Count"] == "0"


def test_suche_zu_langer_begriff(s):
    _get(s, "/articles/variant-search", status=422, q="x" * 101)


def test_suche_sonderzeichen_sind_text(s, daten):
    z = uuid.uuid4().hex[:6]
    produkt = daten.artikel(variants=[_variante(f"A.B(*){z}", width=7),
                                      _variante(f"A1B(*){z}", width=8),
                                      _variante(f"AxB{z}", width=9)])
    r = _get(s, "/articles/variant-search", q=f"A.B(*){z}")
    assert _nummern(r) == [(produkt["id"], [f"A.B(*){z}"])]
    r = _get(s, "/articles/variant-search", q=f"(*){z}")
    assert _nummern(r) == [(produkt["id"], [f"A.B(*){z}", f"A1B(*){z}"])]
    assert _get(s, "/articles/variant-search", q="$where").json() == []


def test_artikel_per_id(s, suchdaten):
    produkt = suchdaten["eins"]
    variante = produkt["variants"][1]
    r = _get(s, f"/articles/variants/{variante['id']}")
    daten_ = r.json()
    assert set(daten_) == {"article", "variant"}
    assert set(daten_["article"]) == AUSWAHL_FELDER
    assert daten_["article"]["id"] == produkt["id"]
    assert daten_["article"]["variant_count"] == 3
    assert daten_["variant"]["id"] == variante["id"]
    assert daten_["variant"]["article_number_7"] == variante["article_number_7"]
    assert daten_["variant"]["template_values"] == {"verschluss": "zip", "farbe": "blau"}
    _get(s, f"/articles/variants/{uuid.uuid4()}", status=404)
    # Ein Operator als ID ist Text, kein Feldpfad.
    _get(s, "/articles/variants/$$v.id", status=404)


# ---------------------------------------------------------------------------
# Indizes
# ---------------------------------------------------------------------------

def _mongo():
    from pymongo import MongoClient

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@pytest.mark.skipif(not os.environ.get("REACT_APP_BACKEND_URL"), reason="Backend fehlt")
def test_indizes_auf_artikel_id_und_nummer(suchdaten):
    client, db = _mongo()
    try:
        info = db.articles.index_information()
        assert info["articles_variants_id"]["key"] == [("variants.id", 1)]
        assert info["articles_variants_article_number_7"]["key"] == [
            ("variants.article_number_7", 1)]
        assert not info["articles_variants_article_number_7"].get("unique")
        vid = suchdaten["eins"]["variants"][0]["id"]
        for filter_ in ({"variants.id": vid},
                        {"variants.article_number_7": suchdaten["eins"]["variants"][0][
                            "article_number_7"]}):
            plan = db.articles.find(filter_).explain()["queryPlanner"]["winningPlan"]
            assert "IXSCAN" in str(plan), plan
    finally:
        client.close()


class _Fund:
    def __init__(self):
        self.filter = None

    def find(self, filter_, projektion=None):
        self.filter = filter_

        async def leer():
            for _ in ():
                yield _
        return leer()


@pytest.mark.parametrize("nummer, gleichheit", [
    ("1234567", True), (" 2026-001 ", True), ("A.B-1", False), ("straße", False),
])
def test_nummernpruefung_trifft_den_index_gezielt(nummer, gleichheit):
    """Ohne Buchstaben mit Gross-/Kleinschreibung sucht `vergeben_an` auf
    Gleichheit (IXSCAN mit festen Grenzen), sonst ueber den Regex ohne
    Gross-/Kleinschreibung."""
    from routes.helpers.artikelnummer import vergeben_an

    class Db:
        articles = _Fund()

    asyncio.run(vergeben_an(Db, nummer))
    wert = Db.articles.filter["variants.article_number_7"]
    if gleichheit:
        assert wert == nummer.strip()
    else:
        assert wert == {"$regex": "^" + re.escape(nummer.strip()) + "$", "$options": "i"}


# ---------------------------------------------------------------------------
# Rechte
# ---------------------------------------------------------------------------

def _mitarbeiter(s, angelegt, **rechte):
    email = f"produktauswahl-{uuid.uuid4().hex[:8]}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": PASSWORT, "role": "employee",
        "first_name": "Produkt", "last_name": "Auswahl",
        "permissions": {"can_view_sales": True, **rechte}})
    assert r.status_code in (200, 201), r.text
    angelegt.append(r.json()["id"])
    m = requests.Session()
    r = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": PASSWORT},
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    m.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return m


@pytest.fixture(scope="module")
def mitarbeiter(s):
    angelegt = []
    yield lambda **rechte: _mitarbeiter(s, angelegt, **rechte)
    for nutzer_id in angelegt:
        s.delete(f"{BASE_URL}/api/users/{nutzer_id}", timeout=TIMEOUT)


def test_rechte_folgen_den_stammdaten(mitarbeiter, suchdaten):
    ohne = mitarbeiter(can_view_master_data=False)
    mit = mitarbeiter(can_view_master_data=True)
    vid = suchdaten["eins"]["variants"][0]["id"]
    for pfad, params in (("/articles/lookup", {}),
                         ("/articles/variant-search", {"q": suchdaten["teil"]}),
                         (f"/articles/variants/{vid}", {})):
        assert ohne.get(f"{BASE_URL}/api{pfad}", params=params, timeout=TIMEOUT).status_code == 403
        assert mit.get(f"{BASE_URL}/api{pfad}", params=params, timeout=TIMEOUT).status_code == 200


# ---------------------------------------------------------------------------
# Angehaengt statt ueberschrieben: gleichzeitige Aufrufe
# ---------------------------------------------------------------------------

PARALLEL = 12


def _gleichzeitig(s, aufrufe):
    """Jeden Aufruf ``(methode, pfad, json)`` in einem eigenen Thread mit
    eigener Sitzung, alle auf ein Startsignal."""
    start = threading.Barrier(len(aufrufe))
    antworten = [None] * len(aufrufe)

    def lauf(i, methode, pfad, json_):
        sitzung_ = requests.Session()
        sitzung_.headers.update(s.headers)
        start.wait()
        antworten[i] = sitzung_.request(methode, f"{BASE_URL}{pfad}", json=json_, timeout=60)

    threads = [threading.Thread(target=lauf, args=(i, *a)) for i, a in enumerate(aufrufe)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return antworten


def _varianten(s, produkt_id):
    return _get(s, f"/articles/{produkt_id}").json()["variants"]


def test_parallel_add_variant_verschieden_verliert_keinen(s, daten):
    produkt = daten.artikel()
    antworten = _gleichzeitig(s, [
        ("POST", f"/api/articles/{produkt['id']}/add-variant", _variante(width=300 + i))
        for i in range(PARALLEL)])
    assert all(r.status_code == 200 for r in antworten), [r.text for r in antworten]
    varianten = _varianten(s, produkt["id"])
    assert sorted(v["width"] for v in varianten) == [300.0 + i for i in range(PARALLEL)]
    assert {r.json()["variant"]["id"] for r in antworten} == {v["id"] for v in varianten}
    assert len({v["article_number_7"] for v in varianten}) == PARALLEL


def test_parallel_add_variant_gleich_legt_einen_an(s, daten):
    produkt = daten.artikel()
    antworten = _gleichzeitig(s, [
        ("POST", f"/api/articles/{produkt['id']}/add-variant", _variante(width=400))
        for _ in range(PARALLEL)])
    assert all(r.status_code == 200 for r in antworten), [r.text for r in antworten]
    varianten = _varianten(s, produkt["id"])
    assert len(varianten) == 1, varianten
    assert {r.json()["variant"]["id"] for r in antworten} == {varianten[0]["id"]}
    assert sum(not r.json()["is_duplicate"] for r in antworten) == 1


def test_parallel_add_variant_mit_derselben_nummer(s, daten):
    """Eine mitgebrachte Nummer bleibt eindeutig, auch gleichzeitig: wer nach
    dem Schreiben nicht allein ist, nimmt seinen Artikel zurueck (409)."""
    produkt = daten.artikel()
    nummer = f"PA-{uuid.uuid4().hex[:8]}"
    antworten = _gleichzeitig(s, [
        ("POST", f"/api/articles/{produkt['id']}/add-variant",
         _variante(nummer, width=500 + i)) for i in range(6)])
    assert all(r.status_code in (200, 409) for r in antworten), [r.text for r in antworten]
    angelegt = [r.json()["variant"]["id"] for r in antworten if r.status_code == 200]
    varianten = _varianten(s, produkt["id"])
    mit_nummer = [v["id"] for v in varianten if v.get("article_number_7") == nummer]
    assert len(mit_nummer) <= 1
    assert sorted(mit_nummer) == sorted(angelegt)


def _angebot_json(kunde, produkt, *breiten):
    return {"customer_id": kunde["id"], "items": [
        {"position_number": i + 1, "article_id": produkt["id"], "article_name": produkt["name"],
         "material": "pe", "material_thickness": 50, "print_sides": "one_sided",
         "color_count": "2", "width": b, "length": 200, "quantity": 5000,
         "price_per_1000": 120.0} for i, b in enumerate(breiten)]}


def _positionen(s, antwort):
    """`POST /sales-quotes` antwortet nur mit der ID - die Positionen liest
    das Angebot."""
    return _get(s, f"/sales-quotes/{antwort.json()['id']}").json()["items"]


def _angebote_merken(daten, antworten):
    for r in antworten:
        if r.status_code == 200:
            daten.merken(f"/api/sales-quotes/{r.json()['id']}")


def test_parallel_angebote_verlieren_keinen_artikel(s, daten):
    kunde = daten.kunde()
    produkt = daten.artikel()
    antworten = _gleichzeitig(s, [
        ("POST", "/api/sales-quotes", _angebot_json(kunde, produkt, 600 + i))
        for i in range(PARALLEL)])
    _angebote_merken(daten, antworten)
    assert all(r.status_code == 200 for r in antworten), [r.text[:200] for r in antworten]
    varianten = {v["id"]: v for v in _varianten(s, produkt["id"])}
    assert sorted(v["width"] for v in varianten.values()) == [600.0 + i for i in range(PARALLEL)]
    for r in antworten:
        pos = _positionen(s, r)[0]
        assert pos["variant_id"] in varianten, pos
        assert varianten[pos["variant_id"]]["width"] == pos["width"]
        assert pos["variant_number"] == varianten[pos["variant_id"]]["article_number_7"]


def test_parallel_angebote_gleiche_spezifikation_ein_artikel(s, daten):
    kunde = daten.kunde()
    produkt = daten.artikel()
    antworten = _gleichzeitig(s, [
        ("POST", "/api/sales-quotes", _angebot_json(kunde, produkt, 700))
        for _ in range(PARALLEL)])
    _angebote_merken(daten, antworten)
    assert all(r.status_code == 200 for r in antworten), [r.text[:200] for r in antworten]
    varianten = _varianten(s, produkt["id"])
    assert len(varianten) == 1, varianten
    assert {_positionen(s, r)[0]["variant_id"] for r in antworten} == {varianten[0]["id"]}


def test_zwei_gleiche_positionen_in_einem_angebot_ein_artikel(s, daten):
    """Der Cache in `auto_link_articles` kennt den eben angehaengten Artikel -
    die zweite gleiche Position legt keinen zweiten an."""
    kunde = daten.kunde()
    produkt = daten.artikel()
    r = s.post(f"{BASE_URL}/api/sales-quotes", json=_angebot_json(kunde, produkt, 800, 800, 801),
               timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['id']}")
    varianten = _varianten(s, produkt["id"])
    assert sorted(v["width"] for v in varianten) == [800.0, 801.0]
    ids = [p["variant_id"] for p in _positionen(s, r)]
    assert ids[0] == ids[1] != ids[2]


def test_veralteter_hash_im_bestand_blockiert_nicht(s, daten):
    """Ein Altbestand mit veraltetem `property_hash` (gleich dem Hash der
    neuen Spezifikation, aber andere Werte) haelt das Anhaengen nicht auf."""
    from routes.helpers.variants import generate_variant_property_hash

    neu = _variante(width=901)
    produkt = daten.artikel(variants=[_variante(width=900)])
    client, db = _mongo()
    try:
        db.articles.update_one({"id": produkt["id"]}, {"$set": {
            "variants.0.property_hash": generate_variant_property_hash(neu)}})
    finally:
        client.close()
    r = s.post(f"{BASE_URL}/api/articles/{produkt['id']}/add-variant", json=neu, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["is_duplicate"] is False
    assert sorted(v["width"] for v in _varianten(s, produkt["id"])) == [900.0, 901.0]


# ---------------------------------------------------------------------------
# Rechnungs-PDF: Uebersetzung nur aus den Produkten des Belegs
# ---------------------------------------------------------------------------

def test_rechnungs_pdf_laedt_nur_die_produkte_des_belegs(s, daten):
    from motor.motor_asyncio import AsyncIOMotorClient

    from routes.helpers import set_database
    from routes.invoices import _prepare_pdf_service
    from services.pdf_service import pdf_service

    produkt = daten.artikel(translations={"en": {"name": "Translated bag"}},
                            variants=[_variante(width=950)])
    daten.artikel(translations={"en": {"name": "Other product"}})

    async def lauf():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            set_database(db)
            await _prepare_pdf_service(db, [{"article_id": produkt["id"]},
                                            {"article_id": None}, "kaputt"])
            return list(pdf_service._articles_cache), pdf_service._build_article_translations("en")
        finally:
            client.close()

    cache, uebersetzt = asyncio.run(lauf())
    assert cache == [{"id": produkt["id"], "translations": {"en": {"name": "Translated bag"}}}]
    assert uebersetzt == {produkt["id"]: "Translated bag"}


def test_rechnungs_pdf_entsteht_weiter(s, daten):
    kunde = daten.kunde()
    produkt = daten.artikel(translations={"en": {"name": "Translated bag"}})
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "items": [{"article_id": produkt["id"], "article_name": produkt["name"],
                   "quantity": 1000, "price_per_1000": 50.0, "tax_rate": 19.0}]})
    assert r.status_code == 200, r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")
    pdf = s.get(f"{BASE_URL}/api/invoices/{rechnung['id']}/pdf", timeout=60)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content[:5] == b"%PDF-"
