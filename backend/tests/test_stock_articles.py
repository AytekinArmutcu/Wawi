"""Tests für Lagerartikel-Stammsätze (Lagerware).

Der Stammsatz führt bewusst **keine Menge** — die bleibt abgeleitet aus den
`packing_items` des Lager-Kunden (CLAUDE.md §5.5a). Getestet wird deshalb vor
allem das Zusammenspiel: Stammsatz + Bestand ergeben die Warnstufe, und ein
Stammsatz ohne Bestand muss trotzdem sichtbar bleiben.

Aufräum-Regel wie in den anderen Lager-Suiten: **nur** die selbst angelegten
IDs werden entfernt, nie „alle Positionen des Lager-Kunden". Auf einer Datenbank
mit echtem Bestand wäre das Datenverlust.
"""
import os
import uuid

import pytest
import requests

from _testdaten import artikelnummer, api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
TIMEOUT = 20


@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}",
            "Content-Type": "application/json"}


@pytest.fixture
def test_article(headers, request):
    """Ein echtes Produkt mit einer Variante — `POST /stock-articles` prüft
    beides gegen den Artikelstamm.

    Aufgeräumt wird über ``request.addfinalizer`` statt nach einem ``yield``:
    scheitert eine spätere Zusicherung im Setup, erreicht pytest das ``yield``
    nie und das Produkt bliebe in der Datenbank stehen.
    """
    tag = uuid.uuid4().hex[:8]
    variant_id = str(uuid.uuid4())
    payload = {
        "name": f"ZZ-Test Lagerware {tag}",
        "article_type": "stock_item",
        "variants": [{
            "id": variant_id,
            "article_number_7": artikelnummer("9"),
            "material": "PE",
            "material_thickness": 50.0,
            "width": 100.0,
            "length": 200.0,
        }],
    }
    r = requests.post(f"{BASE_URL}/api/articles", json=payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    # `POST /articles` antwortet mit {"article": {...}, "duplicate_warning": ...}
    article = r.json()["article"]
    request.addfinalizer(
        lambda: api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{article['id']}",
                                                headers=headers, timeout=TIMEOUT),
                                "articles", article["id"])
    )
    assert article["variants"], "Variante wurde nicht mit angelegt"
    return article


@pytest.fixture
def cleanup(headers, request):
    """Sammelt Stammsätze und Positionen und räumt sie am Ende weg — Positionen
    zuerst, damit kein Bestand ohne Stammsatz zurückbleibt."""
    bag = {"stock_articles": [], "packing_items": []}

    def _cleanup():
        for item_id in bag["packing_items"]:
            requests.delete(f"{BASE_URL}/api/packing-items/{item_id}", headers=headers, timeout=TIMEOUT)
        for sa_id in bag["stock_articles"]:
            requests.delete(f"{BASE_URL}/api/stock-articles/{sa_id}", headers=headers, timeout=TIMEOUT)

    request.addfinalizer(_cleanup)
    return bag


def _create_stock_article(headers, cleanup, article, **overrides):
    payload = {
        "article_id": article["id"],
        "variant_id": article["variants"][0]["id"],
        "price_per_1000": 88.0,
        "purchase_price_per_1000": 55.0,
        "min_stock": 0,
        **overrides,
    }
    r = requests.post(f"{BASE_URL}/api/stock-articles", json=payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    sa = r.json()
    cleanup["stock_articles"].append(sa["id"])
    return sa


def _stock(headers) -> dict:
    r = requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _row_for(headers, article_id):
    return next((i for i in _stock(headers)["items"] if i["article_id"] == article_id), None)


# ------------------------------------------------------------------ Stammsatz

def test_anlegen_uebernimmt_produkt_und_preise(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article)
    assert sa["article_id"] == test_article["id"]
    assert sa["variant_id"] == test_article["variants"][0]["id"]
    assert sa["price_per_1000"] == 88.0
    assert sa["purchase_price_per_1000"] == 55.0
    assert sa["is_active"] is True


def test_zweiter_stammsatz_fuer_dieselbe_ware_wird_abgelehnt(headers, cleanup, test_article):
    """Zwei Festpreise für denselben Bestand wären nicht auflösbar."""
    _create_stock_article(headers, cleanup, test_article)
    r = requests.post(
        f"{BASE_URL}/api/stock-articles",
        json={"article_id": test_article["id"], "variant_id": test_article["variants"][0]["id"],
              "price_per_1000": 99.0},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 409, r.text


def test_variante_leer_und_none_sind_derselbe_schluessel(headers, cleanup, test_article):
    """`""` und `null` müssen zu einem Satz führen — sonst findet der Bestand
    seinen Stammsatz nicht (Spiegel von `normalize_variant_id`)."""
    r = requests.post(
        f"{BASE_URL}/api/stock-articles",
        json={"article_id": test_article["id"], "variant_id": "", "price_per_1000": 10.0},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    cleanup["stock_articles"].append(r.json()["id"])
    assert r.json()["variant_id"] is None

    dupe = requests.post(
        f"{BASE_URL}/api/stock-articles",
        json={"article_id": test_article["id"], "variant_id": None, "price_per_1000": 20.0},
        headers=headers, timeout=TIMEOUT,
    )
    assert dupe.status_code == 409, dupe.text


def test_unbekanntes_produkt_wird_abgelehnt(headers):
    r = requests.post(
        f"{BASE_URL}/api/stock-articles",
        json={"article_id": f"art-nicht-da-{uuid.uuid4().hex[:6]}", "price_per_1000": 1.0},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 404, r.text


def test_preis_und_mindestbestand_sind_aenderbar(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article)
    r = requests.put(
        f"{BASE_URL}/api/stock-articles/{sa['id']}",
        json={"price_per_1000": 120.5, "min_stock": 5000, "is_active": False},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["price_per_1000"] == 120.5
    assert r.json()["min_stock"] == 5000
    assert r.json()["is_active"] is False


def test_bestandszeile_traegt_produkt_und_artikel(headers, cleanup, test_article):
    """Der Bearbeiten-Dialog liest Produkt und Artikel von der **Zeile**, nicht
    aus `stock_article` — dort stehen nur die Stammsatz-Felder. Fehlten sie an
    der Zeile, wüsste der Dialog nicht, welche Ware er bearbeitet."""
    _create_stock_article(headers, cleanup, test_article)
    row = _row_for(headers, test_article["id"])
    assert row["article_id"] == test_article["id"]
    assert row["variant_id"] == test_article["variants"][0]["id"]
    assert row["article_name"]
    # Der Stammsatz-Block bleibt bewusst schlank: keine doppelte Identität.
    assert "article_id" not in row["stock_article"]


def test_festpreis_laesst_sich_wieder_leeren(headers, cleanup, test_article):
    """Ein mitgeschicktes `null` ist eine Aussage. Würde der Endpunkt alle
    `None` verwerfen, ließe sich ein einmal gesetzter Preis nie mehr entfernen."""
    sa = _create_stock_article(headers, cleanup, test_article)
    r = requests.put(
        f"{BASE_URL}/api/stock-articles/{sa['id']}",
        json={"price_per_1000": None, "purchase_price_per_1000": None},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["price_per_1000"] is None
    assert r.json()["purchase_price_per_1000"] is None
    # und es ist wirklich gespeichert
    fresh = next(x for x in requests.get(f"{BASE_URL}/api/stock-articles",
                                         headers=headers, timeout=TIMEOUT).json()
                 if x["id"] == sa["id"])
    assert fresh["price_per_1000"] is None


def test_active_only_filtert_inaktive(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article, is_active=False)
    active = requests.get(f"{BASE_URL}/api/stock-articles?active_only=true",
                          headers=headers, timeout=TIMEOUT).json()
    assert sa["id"] not in {x["id"] for x in active}
    alle = requests.get(f"{BASE_URL}/api/stock-articles", headers=headers, timeout=TIMEOUT).json()
    assert sa["id"] in {x["id"] for x in alle}


# --------------------------------------------------------------------- Zugang

def test_anfangsbestand_wird_als_zugang_gebucht(headers, cleanup, test_article):
    _create_stock_article(headers, cleanup, test_article, initial_quantity=5000)
    row = _row_for(headers, test_article["id"])
    assert row is not None
    assert row["offen"] == 5000
    for p in row["positions"]:
        cleanup["packing_items"].append(p["id"])


def test_zugang_erhoeht_den_bestand_und_schreibt_historie(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article)
    r = requests.post(f"{BASE_URL}/api/stock-articles/{sa['id']}/booking",
                      json={"quantity": 2500, "note": "Restmenge aus Produktion"},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    cleanup["packing_items"].append(r.json()["packing_item_id"])

    row = _row_for(headers, test_article["id"])
    assert row["offen"] == 2500
    # Audit-Zeile landet in warehouse_notes und damit in der Historie
    assert any("Zugang" in e["text"] and "Restmenge aus Produktion" in e["text"]
               for e in row["history"])


def test_zweiter_zugang_legt_eine_zweite_position_an(headers, cleanup, test_article):
    """Nie eine bestehende Position auffüllen — sonst verwischt die Herkunft."""
    sa = _create_stock_article(headers, cleanup, test_article)
    for qty in (1000, 4000):
        r = requests.post(f"{BASE_URL}/api/stock-articles/{sa['id']}/booking",
                          json={"quantity": qty}, headers=headers, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        cleanup["packing_items"].append(r.json()["packing_item_id"])

    row = _row_for(headers, test_article["id"])
    assert row["offen"] == 5000
    assert row["item_count"] == 2


def test_zugang_ohne_menge_wird_abgelehnt(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article)
    r = requests.post(f"{BASE_URL}/api/stock-articles/{sa['id']}/booking",
                      json={"quantity": 0}, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------- Warnstufen

def test_lagerware_ohne_bestand_bleibt_sichtbar_und_meldet_leer(headers, cleanup, test_article):
    """Der eigentliche Zweck des Stammsatzes: ohne ihn verschwände die Zeile
    mit der letzten Position und niemand wüsste, dass nachbestellt werden muss."""
    _create_stock_article(headers, cleanup, test_article, min_stock=1000)
    row = _row_for(headers, test_article["id"])
    assert row is not None, "Lagerware ohne Bestand fehlt in der Übersicht"
    assert row["offen"] == 0
    assert row["stock_level"] == "empty"
    assert row["stock_article"]["min_stock"] == 1000


def test_bestand_unter_mindestbestand_meldet_fast_leer(headers, cleanup, test_article):
    sa = _create_stock_article(headers, cleanup, test_article, min_stock=10000,
                               initial_quantity=3000)
    row = _row_for(headers, test_article["id"])
    for p in row["positions"]:
        cleanup["packing_items"].append(p["id"])
    assert row["stock_level"] == "low"
    assert row["stock_article"]["id"] == sa["id"]


def test_ausreichender_bestand_meldet_ok(headers, cleanup, test_article):
    _create_stock_article(headers, cleanup, test_article, min_stock=1000,
                          initial_quantity=9000)
    row = _row_for(headers, test_article["id"])
    for p in row["positions"]:
        cleanup["packing_items"].append(p["id"])
    assert row["stock_level"] == "ok"


def test_inaktive_lagerware_warnt_nicht(headers, cleanup, test_article):
    """Eine stillgelegte Lagerware ist kein Versorgungsproblem. Wichtig für die
    Migration: sie legt bewusst inaktive Sätze ohne Preis an, und die dürfen
    nicht alle als „leer" schreien."""
    _create_stock_article(headers, cleanup, test_article, is_active=False, min_stock=5000)
    row = _row_for(headers, test_article["id"])
    assert row is not None
    assert row["offen"] == 0
    assert row["stock_level"] == "unmanaged"
    # Der Stammsatz kommt trotzdem mit – Preis und Mindestbestand bleiben sichtbar.
    assert row["stock_article"]["is_active"] is False


def test_bestand_ohne_stammsatz_ist_unmanaged(headers, cleanup, test_article):
    """Ein Restposten aus einem Split ist keine Lagerware — ihn als „leer" zu
    melden wäre Lärm."""
    warehouse = requests.get(f"{BASE_URL}/api/customers/internal-warehouse",
                             headers=headers, timeout=TIMEOUT).json()
    r = requests.post(
        f"{BASE_URL}/api/packing-items",
        json={"customer_id": warehouse["id"], "customer_name": warehouse.get("company"),
              "article_id": test_article["id"], "article_name": test_article["name"],
              "variant_id": test_article["variants"][0]["id"],
              "quantity_production": 700, "quantity_packed": 0, "status": "offen"},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    cleanup["packing_items"].append(r.json()["id"])

    row = _row_for(headers, test_article["id"])
    assert row["stock_article"] is None
    assert row["stock_level"] == "unmanaged"


def test_totals_bleiben_abwaertskompatibel(headers, cleanup, test_article):
    """Die Schlüssel von `totals` sind Vertrag — es dürfen nur welche
    hinzukommen, nie welche wegfallen oder umbenannt werden."""
    _create_stock_article(headers, cleanup, test_article, min_stock=100)
    totals = _stock(headers)["totals"]
    for key in ("offen", "in_verpackung", "fertig", "geplant"):
        assert key in totals
    assert "versendet" not in totals
    assert totals["kritisch"] >= 1


# --------------------------------------------------------------------- Löschen

def test_loeschen_entfernt_nur_den_stammsatz_nicht_den_bestand(headers, cleanup, test_article):
    """Den Bestand mitzulöschen wäre ein Warenverlust per Mausklick."""
    sa = _create_stock_article(headers, cleanup, test_article, initial_quantity=4000)
    row = _row_for(headers, test_article["id"])
    for p in row["positions"]:
        cleanup["packing_items"].append(p["id"])

    r = requests.delete(f"{BASE_URL}/api/stock-articles/{sa['id']}", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 4000
    cleanup["stock_articles"].remove(sa["id"])

    after = _row_for(headers, test_article["id"])
    assert after["offen"] == 4000, "Der Bestand darf nicht mitgelöscht werden"
    assert after["stock_article"] is None
    assert after["stock_level"] == "unmanaged"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
