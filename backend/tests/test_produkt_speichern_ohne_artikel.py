"""Produkt speichern laesst die Artikel stehen, ein Artikel geht einzeln
(seit 2026-11-25, CLAUDE.md 5.1a, 5.10).

Vorher schickte die Detailseite beim Speichern der Stammdaten die Artikel
(``variants``) mit, wie sie beim Oeffnen geladen waren, und
``PUT /articles/{id}`` ersetzte damit das ganze Array: ein inzwischen aus
einem Beleg angehaengter Artikel (``artikel_anhaengen``) war danach weg,
obwohl der Beleg auf ihn zeigte. Geloescht wurde ein Artikel ebenso - ueber
die Stelle in der geladenen Liste und ein ganzes Array per ``PUT``.

Jetzt:

* ``PUT`` **ohne** ``variants`` laesst die Artikel unberuehrt.
* ``PUT`` **mit** ``variants`` schreibt nur auf den gelesenen Stand, sonst 409.
* ``DELETE /articles/{id}/variants/{variant_id}`` loescht einen Artikel ueber
  seine ID (Admin, ``can_delete_master_data``), mit derselben Verweispruefung.
"""
import os
import threading
import uuid

import pytest
import requests

os.environ.setdefault("JWT_SECRET", "test-secret")

from _testdaten import BASE_URL, Testdaten, artikelnummer, sitzung  # noqa: E402

TIMEOUT = 30
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
GEAENDERT = "Das Produkt wurde inzwischen geändert"


@pytest.fixture
def daten():
    d = Testdaten(sitzung(), f"TEST_ProduktOhneArtikel_{uuid.uuid4().hex[:6]}")
    yield d
    d.aufraeumen()


def _variante(**felder):
    v = {"id": str(uuid.uuid4()), "article_number_7": artikelnummer("5"),
         "material": "PE", "material_thickness": 50.0, "width": 100.0,
         "length": float(200 + uuid.uuid4().int % 5000)}
    v.update(felder)
    return v


def _produkt(daten, anzahl=3):
    return daten.artikel(variants=[_variante() for _ in range(anzahl)],
                         customs_tariff_number="PE 3923 21 00")


def _lesen(daten, produkt):
    return daten.lesen(f"/api/articles/{produkt['id']}")


def _stammdaten(produkt: dict, **felder) -> dict:
    """Was die Detailseite seit 2026-11-25 schickt: alles ausser den Artikeln
    und den Systemfeldern (`useArticleDetail.NICHT_STAMMDATEN`)."""
    rumpf = {k: v for k, v in produkt.items()
             if k not in ("variants", "id", "created_at", "updated_at")}
    rumpf.update(felder)
    return rumpf


def _artikel_kern(produkt: dict) -> list:
    return [(v["id"], v.get("article_number_7"), v.get("property_hash"))
            for v in produkt["variants"]]


def _put(s, produkt_id, rumpf):
    return s.put(f"{BASE_URL}/api/articles/{produkt_id}", json=rumpf, timeout=TIMEOUT)


def _sitzung_wie(s: requests.Session) -> requests.Session:
    """Eigene Sitzung je Thread mit demselben Token."""
    neu = requests.Session()
    neu.headers["Authorization"] = s.headers["Authorization"]
    return neu


def _parallel_anhaengen(daten, produkt, anzahl, nebenher):
    """``anzahl`` gleichzeitige ``add-variant`` (verschiedene Spezifikationen),
    dazu ``nebenher(sitzung)`` in einer Schleife, bis alle durch sind.
    Liefert die IDs der angehaengten Artikel und die Antworten von nebenher."""
    start = threading.Barrier(anzahl + 1)
    angehaengt, fehler, antworten = [], [], []
    fertig = threading.Event()

    def anhaengen(i):
        s = _sitzung_wie(daten.s)
        v = {"material": "PE", "material_thickness": 50.0, "width": 300.0 + i,
             "length": 777.0}
        start.wait()
        r = s.post(f"{BASE_URL}/api/articles/{produkt['id']}/add-variant", json=v,
                   timeout=TIMEOUT)
        if r.status_code == 200 and not r.json().get("is_duplicate"):
            angehaengt.append(r.json()["variant"]["id"])
        else:
            fehler.append((r.status_code, r.text[:200]))

    def schleife():
        s = _sitzung_wie(daten.s)
        start.wait()
        while not fertig.is_set():
            antworten.append(nebenher(s))
        antworten.append(nebenher(s))

    threads = [threading.Thread(target=anhaengen, args=(i,)) for i in range(anzahl)]
    loop = threading.Thread(target=schleife)
    loop.start()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    fertig.set()
    loop.join()
    assert not fehler, fehler
    assert len(angehaengt) == anzahl
    return angehaengt, antworten


# ---------------------------------------------------------------------------
# PUT ohne variants
# ---------------------------------------------------------------------------

@braucht_api
def test_put_ohne_variants_aendert_den_namen_und_laesst_die_artikel(daten):
    produkt = _produkt(daten)
    vorher = _lesen(daten, produkt)
    neuer_name = f"{daten.marke} umbenannt"
    r = _put(daten.s, produkt["id"], _stammdaten(vorher, name=neuer_name))
    assert r.status_code == 200, r.text
    antwort = r.json()
    assert set(antwort) == {"article", "duplicate_variants_removed", "message"}
    assert antwort["duplicate_variants_removed"] == []
    assert antwort["article"]["name"] == neuer_name
    assert _artikel_kern(antwort["article"]) == _artikel_kern(vorher)
    nachher = _lesen(daten, produkt)
    assert nachher["name"] == neuer_name
    assert nachher["customs_tariff_number"] == "PE 3923 21 00"
    assert _artikel_kern(nachher) == _artikel_kern(vorher)
    assert nachher["variants"] == vorher["variants"]


@braucht_api
def test_put_mit_leerem_variants_entfernt_weiter_alle(daten):
    produkt = _produkt(daten)
    vorher = _lesen(daten, produkt)
    r = _put(daten.s, produkt["id"], {**_stammdaten(vorher), "variants": []})
    assert r.status_code == 200, r.text
    assert r.json()["article"]["variants"] == []
    assert _lesen(daten, produkt)["variants"] == []


@braucht_api
def test_put_mit_aktuellen_variants_wie_bisher(daten):
    produkt = _produkt(daten)
    vorher = _lesen(daten, produkt)
    bleibt = vorher["variants"][:2]
    # Eine Dublette der ersten (gleiche Spezifikation, neue ID) wird zusammengelegt.
    dublette = {**{k: v for k, v in bleibt[0].items() if k not in ("id", "article_number_7")},
                "id": str(uuid.uuid4()), "name": "Dublette"}
    r = _put(daten.s, produkt["id"], {**vorher, "variants": bleibt + [dublette]})
    assert r.status_code == 200, r.text
    assert len(r.json()["duplicate_variants_removed"]) == 1
    assert [v["id"] for v in _lesen(daten, produkt)["variants"]] == [v["id"] for v in bleibt]


@braucht_api
def test_put_mit_veralteten_variants_gibt_409_und_schreibt_nichts(daten):
    produkt = _produkt(daten, anzahl=2)
    gelesen = _lesen(daten, produkt)
    r = daten.s.post(f"{BASE_URL}/api/articles/{produkt['id']}/add-variant", timeout=TIMEOUT,
                     json={"material": "PE", "material_thickness": 50.0, "width": 999.0,
                           "length": 111.0})
    assert r.status_code == 200, r.text
    neu_id = r.json()["variant"]["id"]

    r = _put(daten.s, produkt["id"], {**gelesen, "name": f"{daten.marke} veraltet"})
    assert r.status_code == 409, r.text
    assert GEAENDERT in r.json()["detail"]
    jetzt = _lesen(daten, produkt)
    assert jetzt["name"] == gelesen["name"]
    assert neu_id in [v["id"] for v in jetzt["variants"]]
    assert len(jetzt["variants"]) == 3


@braucht_api
def test_put_mit_veralteter_artikelnummer_gibt_409(daten):
    """Auch eine inzwischen geaenderte Nummer bricht die Bedingung."""
    produkt = _produkt(daten, anzahl=2)
    gelesen = _lesen(daten, produkt)
    erste = gelesen["variants"][0]
    neu = artikelnummer("4")
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}/variants/{erste['id']}/number",
                    json={"article_number_7": neu}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = _put(daten.s, produkt["id"], gelesen)
    assert r.status_code == 409, r.text
    assert _lesen(daten, produkt)["variants"][0]["article_number_7"] == neu


# ---------------------------------------------------------------------------
# Gleichzeitigkeit
# ---------------------------------------------------------------------------

N_PARALLEL = 10


@braucht_api
def test_stammdaten_speichern_waehrend_artikel_entstehen_verliert_keinen(daten):
    produkt = _produkt(daten, anzahl=2)
    gelesen = _lesen(daten, produkt)
    rumpf = _stammdaten(gelesen, name=f"{daten.marke} nebenher")

    angehaengt, antworten = _parallel_anhaengen(
        daten, produkt, N_PARALLEL, lambda s: _put(s, produkt["id"], rumpf).status_code)
    assert antworten and set(antworten) == {200}, antworten
    jetzt = _lesen(daten, produkt)
    ids = [v["id"] for v in jetzt["variants"]]
    for v in gelesen["variants"]:
        assert v["id"] in ids
    assert set(angehaengt) <= set(ids), (angehaengt, ids)
    assert len(ids) == 2 + N_PARALLEL
    assert jetzt["name"] == rumpf["name"]


@braucht_api
def test_alter_rumpf_ueberschreibt_nie_still(daten):
    """Der Rumpf von vor dem Umbau (die beim Oeffnen gelesenen ``variants``)
    waehrend gleichzeitiger Anlagen: 409 oder nichts verloren - auf dem
    Ausgangsstand gingen hier Artikel verloren."""
    produkt = _produkt(daten, anzahl=2)
    gelesen = _lesen(daten, produkt)
    rumpf = {**gelesen, "name": f"{daten.marke} alt"}

    angehaengt, antworten = _parallel_anhaengen(
        daten, produkt, N_PARALLEL, lambda s: _put(s, produkt["id"], rumpf).status_code)
    assert set(antworten) <= {200, 409}, antworten
    ids = [v["id"] for v in _lesen(daten, produkt)["variants"]]
    verloren = sorted(set(angehaengt) - set(ids))
    assert not verloren, f"{len(verloren)} von {N_PARALLEL} Artikeln verloren"
    assert len(ids) == 2 + N_PARALLEL


@braucht_api
def test_artikel_loeschen_waehrend_artikel_entstehen_nimmt_nur_den_einen(daten):
    produkt = _produkt(daten, anzahl=2)
    weg, bleibt = produkt["variants"]
    geloescht = []

    def loeschen(s):
        if geloescht:
            return 0
        r = s.delete(f"{BASE_URL}/api/articles/{produkt['id']}/variants/{weg['id']}",
                     timeout=TIMEOUT)
        geloescht.append(r.status_code)
        return r.status_code

    angehaengt, _ = _parallel_anhaengen(daten, produkt, N_PARALLEL, loeschen)
    assert geloescht == [200], geloescht
    ids = [v["id"] for v in _lesen(daten, produkt)["variants"]]
    assert weg["id"] not in ids
    assert bleibt["id"] in ids
    assert set(angehaengt) <= set(ids)


# ---------------------------------------------------------------------------
# DELETE /articles/{id}/variants/{variant_id}
# ---------------------------------------------------------------------------

def _mongo():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


def _loeschen(s, produkt_id, variant_id):
    return s.delete(f"{BASE_URL}/api/articles/{produkt_id}/variants/{variant_id}",
                    timeout=TIMEOUT)


@braucht_api
def test_artikel_ohne_verweis_geht_die_uebrigen_bleiben(daten):
    produkt = _produkt(daten)
    erste, weg, dritte = produkt["variants"]
    r = _loeschen(daten.s, produkt["id"], weg["id"])
    assert r.status_code == 200, r.text
    antwort = r.json()
    assert [v["id"] for v in antwort["article"]["variants"]] == [erste["id"], dritte["id"]]
    assert weg["article_number_7"] in antwort["message"]
    jetzt = _lesen(daten, produkt)
    assert [v["id"] for v in jetzt["variants"]] == [erste["id"], dritte["id"]]
    assert [v["article_number_7"] for v in jetzt["variants"]] == [
        erste["article_number_7"], dritte["article_number_7"]]
    # Ein zweites Mal: weg.
    assert _loeschen(daten.s, produkt["id"], weg["id"]).status_code == 404


@braucht_api
def test_artikel_loeschen_nimmt_die_gemerkte_kundennummer_mit(daten):
    produkt = _produkt(daten, anzahl=2)
    weg, bleibt = produkt["variants"]
    client, db = _mongo()
    try:
        db.customer_article_numbers.insert_many([
            {"id": str(uuid.uuid4()), "customer_id": daten.marke, "article_id": produkt["id"],
             "variant_id": weg["id"], "number": "KD-1"},
            {"id": str(uuid.uuid4()), "customer_id": daten.marke, "article_id": produkt["id"],
             "variant_id": bleibt["id"], "number": "KD-2"},
        ])
        r = _loeschen(daten.s, produkt["id"], weg["id"])
        assert r.status_code == 200, r.text
        rest = list(db.customer_article_numbers.find({"customer_id": daten.marke}))
        assert [d["variant_id"] for d in rest] == [bleibt["id"]]
    finally:
        db.customer_article_numbers.delete_many({"customer_id": daten.marke})
        client.close()


@braucht_api
def test_artikel_im_angebot_gibt_409_mit_den_verweisen(daten):
    produkt = _produkt(daten, anzahl=2)
    variante = produkt["variants"][0]
    position = {"position_number": 1, "article_id": produkt["id"],
                "article_name": produkt["name"], "variant_id": variante["id"],
                "variant_number": variante["article_number_7"], "quantity": 4000,
                "price_per_1000": 88.0, "staffed_prices": [{"quantity": 4000}],
                "is_stock_item": True}
    daten.angebot(positionen=[position])
    vorher = _lesen(daten, produkt)
    r = _loeschen(daten.s, produkt["id"], variante["id"])
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert f"Artikel {variante['article_number_7']} lässt sich nicht löschen" in detail
    assert "1 Angebot" in detail, detail
    assert _lesen(daten, produkt)["variants"] == vorher["variants"]


@braucht_api
def test_unbekannte_ids_geben_404(daten):
    produkt = _produkt(daten, anzahl=1)
    assert _loeschen(daten.s, produkt["id"], str(uuid.uuid4())).status_code == 404
    assert _loeschen(daten.s, str(uuid.uuid4()), produkt["variants"][0]["id"]).status_code == 404
    assert len(_lesen(daten, produkt)["variants"]) == 1


def _mitarbeiter(daten, **rechte):
    email = f"artikel-loeschen-{uuid.uuid4().hex[:8]}@example.com"
    passwort = "ArtikelLoeschen-" + uuid.uuid4().hex[:10]
    r = daten.s.post(f"{BASE_URL}/api/auth/register", timeout=TIMEOUT, json={
        "email": email, "password": passwort, "role": "employee",
        "first_name": "A", "last_name": "L", "permissions": rechte})
    assert r.status_code in (200, 201), r.text
    daten.merken(f"/api/users/{r.json()['id']}")
    m = requests.Session()
    login = m.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": passwort},
                   timeout=TIMEOUT)
    assert login.status_code == 200, login.text
    m.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    return m


@braucht_api
def test_nur_admin_loescht_artikel(daten):
    produkt = _produkt(daten, anzahl=2)
    variante = produkt["variants"][0]
    # Ohne Loeschrecht haelt schon der Waechter am Router.
    ohne = _mitarbeiter(daten, can_view_master_data=True, can_edit_master_data=True)
    r = _loeschen(ohne, produkt["id"], variante["id"])
    assert r.status_code == 403, r.text
    # Mit allen Rechten, aber nicht Admin: wie beim Produkt.
    mit = _mitarbeiter(daten, can_view_master_data=True, can_edit_master_data=True,
                       can_delete_master_data=True)
    r = _loeschen(mit, produkt["id"], variante["id"])
    assert r.status_code == 403, r.text
    assert len(_lesen(daten, produkt)["variants"]) == 2
    # Stammdaten speichern darf der Mitarbeiter mit Bearbeiten-Recht weiter.
    r = _put(ohne, produkt["id"], _stammdaten(_lesen(daten, produkt), name=f"{daten.marke} MA"))
    assert r.status_code == 200, r.text
    assert len(_lesen(daten, produkt)["variants"]) == 2


@braucht_api
def test_routen_neuer_pfad_und_nummer_aendern_greifen(daten):
    produkt = _produkt(daten, anzahl=2)
    erste, zweite = produkt["variants"]
    neu = artikelnummer("3")
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}/variants/{erste['id']}/number",
                    json={"article_number_7": neu}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["article_number_7"] == neu
    # Der neue Pfad ist kein 405 (fiele auf ein anderes Muster durch).
    r = _loeschen(daten.s, produkt["id"], zweite["id"])
    assert r.status_code == 200, r.text
    jetzt = _lesen(daten, produkt)
    assert [(v["id"], v["article_number_7"]) for v in jetzt["variants"]] == [(erste["id"], neu)]


def test_die_route_gibt_es_genau_einmal():
    from server import app
    from _routen import api_routen
    treffer = [r for r in api_routen(app)
               if r.path == "/api/articles/{article_id}/variants/{variant_id}"
               and "DELETE" in r.methods]
    assert len(treffer) == 1


# ---------------------------------------------------------------------------
# Die Bedingung im Filter: ein Schreiber zwischen Lesen und Schreiben
# ---------------------------------------------------------------------------

def _im_prozess(lauf):
    """``lauf(db)`` gegen die Datenbank des Backends, im Testprozess."""
    import asyncio

    from motor.motor_asyncio import AsyncIOMotorClient

    from routes.helpers import set_database

    async def rahmen():
        client = AsyncIOMotorClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            set_database(db)
            return await lauf(db)
        finally:
            client.close()
    return asyncio.run(rahmen())


@braucht_api
def test_put_ohne_stand_schuetzt_die_zeit_zwischen_lesen_und_schreiben(daten, monkeypatch):
    """Ohne ``updated_at`` im Rumpf haelt allein die Bedingung im Filter: ein
    Artikel, der waehrend der Pruefungen angehaengt wird, bricht sie."""
    from fastapi import HTTPException

    from models import User
    from routes import articles

    produkt = _produkt(daten, anzahl=2)
    gelesen = _lesen(daten, produkt)
    neu_id = str(uuid.uuid4())
    echt = articles._varianten_absichern

    async def mit_gleichzeitigem_anhaengen(db, article_id, gespeichert, neu):
        ergebnis = await echt(db, article_id, gespeichert, neu)
        await db.articles.update_one({"id": article_id}, {"$push": {"variants": {
            "id": neu_id, "article_number_7": artikelnummer("2"), "width": 55.0}}})
        return ergebnis

    monkeypatch.setattr(articles, "_varianten_absichern", mit_gleichzeitigem_anhaengen)
    rumpf = articles.ArticleUpdate(**{k: v for k, v in gelesen.items() if k != "updated_at"})
    admin = User(email="admin@example.com", first_name="A", last_name="B", role="admin")

    async def lauf(db):
        try:
            await articles.update_article(produkt["id"], rumpf, admin)
        except HTTPException as fehler:
            return fehler
        return None

    fehler = _im_prozess(lauf)
    assert fehler is not None and fehler.status_code == 409
    assert GEAENDERT in fehler.detail
    ids = [v["id"] for v in _lesen(daten, produkt)["variants"]]
    assert ids == [v["id"] for v in gelesen["variants"]] + [neu_id]


@braucht_api
def test_delete_mit_gleichzeitig_geaenderter_nummer_gibt_409(daten, monkeypatch):
    from fastapi import HTTPException

    from models import User
    from routes import articles

    produkt = _produkt(daten, anzahl=2)
    variante = produkt["variants"][0]
    neu = artikelnummer("1")
    echt = articles.verweise_auf_varianten

    async def mit_umnummerieren(db, article_id, ids, varianten=None):
        ergebnis = await echt(db, article_id, ids, varianten)
        await db.articles.update_one(
            {"id": article_id}, {"$set": {"variants.$[v].article_number_7": neu}},
            array_filters=[{"v.id": variante["id"]}])
        return ergebnis

    monkeypatch.setattr(articles, "verweise_auf_varianten", mit_umnummerieren)
    admin = User(email="admin@example.com", first_name="A", last_name="B", role="admin")

    async def lauf(db):
        try:
            await articles.delete_variant(produkt["id"], variante["id"], admin)
        except HTTPException as fehler:
            return fehler
        return None

    fehler = _im_prozess(lauf)
    assert fehler is not None and fehler.status_code == 409
    jetzt = _lesen(daten, produkt)["variants"]
    assert [(v["id"], v["article_number_7"]) for v in jetzt][0] == (variante["id"], neu)
    assert len(jetzt) == 2
