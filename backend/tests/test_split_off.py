"""Tests für das Abspalten einer Teilmenge aus der Packliste.

`POST /api/packing-items/split-off` löst die frühere Split-Logik im
Send-to-Warehouse ab. Kernregel: das **Original bleibt bestehen und behält den
Rest**, abgespalten wird die eingegebene Menge als neue Position — bei
`target="lager"` beim Lager-Kunden (Status `offen` = eingelagert), bei
`target="teilbestellung"` beim selben Kunden im Status `in_verpackung`.

Deckt ab:
- Lagerware: neue Position beim Lager-Kunden, Original behält den Rest.
- Teilbestellung: neue Position in der Verpackung, Rest bleibt offen beim Kunden.
- Vererbung der Bezüge; Frachtgruppen-Felder werden NICHT vererbt.
- `quantity_packed` sinkt am Original mit (Invariante verpackt <= Gesamtmenge).
- Validierung: Menge, Status, Frachtgruppe, unbekannte ID, ungültiges Ziel,
  fehlender Lager-Kunde.
- Regression: `send-to-warehouse` nimmt keinen `split`-Parameter mehr entgegen
  und sendet die komplette Menge.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 20


@pytest.fixture(scope="module")
def headers():
    r = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {
        "Authorization": f"Bearer {r.json()['access_token']}",
        "Content-Type": "application/json",
    }


def _create_item(headers, **overrides):
    payload = {
        "customer_id": f"cust-{uuid.uuid4().hex[:8]}",
        "customer_name": f"SPLITOFF_{uuid.uuid4().hex[:6]}",
        "customer_number": "K-SPLITOFF",
        "article_id": "art-splitoff",
        "article_name": "SPLITOFF_ART",
        "order_number": f"SO-{uuid.uuid4().hex[:6]}",
        "quantity_production": 10000,
        "quantity_packed": 0,
        "status": "offen",
        "width": 400, "length": 600,
    }
    payload.update(overrides)
    r = requests.post(f"{BASE_URL}/api/packing-items", json=payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _put(headers, item_id, **fields):
    r = requests.put(
        f"{BASE_URL}/api/packing-items/{item_id}", json=fields, headers=headers, timeout=TIMEOUT
    )
    assert r.status_code == 200, r.text
    return r.json()


def _split_off(headers, item_id, quantity, target, note=None):
    return requests.post(
        f"{BASE_URL}/api/packing-items/split-off",
        json={"packing_item_id": item_id, "quantity": quantity, "target": target, "note": note},
        headers=headers, timeout=TIMEOUT,
    )


def _all_items(headers):
    return requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()


def _items_of_customer(headers, customer_name):
    return [i for i in _all_items(headers) if i.get("customer_name") == customer_name]


def _create_warehouse_customer(headers):
    """Das eigene Lager. Seit 2026-08-12 ein fester Systemdatensatz, der sich
    selbst anlegt — die Suite legt (und löscht) hier keinen mehr an."""
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(autouse=True)
def cleanup_split_items(headers):
    """Positionen dieser Suite hinterher wegräumen.

    Ohne das sammelten sich die `SPLITOFF_ART`-Positionen im Lagerbestand an und
    verfälschten die Anzeige. Gefiltert wird über den Artikelnamen — echte
    Artikel heißen nie so.
    """
    yield
    items = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=30).json()
    for item in items:
        if item.get("article_name") == "SPLITOFF_ART":
            requests.delete(f"{BASE_URL}/api/packing-items/{item['id']}", headers=headers, timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Lagerware
# ---------------------------------------------------------------------------

def test_split_off_to_lager_creates_stock_item_and_keeps_rest(headers):
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=10000)

    r = _split_off(headers, item["id"], 2000, "lager", note="Rest wartet auf Freigabe")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["quantity"] == 2000
    assert body["remaining_quantity"] == 8000

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 8000
    assert original["status"] == "offen"
    assert original["customer_id"] == item["customer_id"]

    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])
    assert new_item["quantity_production"] == 2000
    assert new_item["status"] == "offen"
    assert new_item["customer_id"] == wc["id"]
    assert "Lagerware" in (new_item.get("warehouse_notes") or "")
    assert "Rest wartet auf Freigabe" in (new_item.get("warehouse_notes") or "")



def test_split_off_to_lager_funktioniert_ohne_einrichtung(headers):
    """Früher scheiterte das Abspalten, solange kein Lager-Kunde markiert war.
    Das Lager legt sich jetzt selbst an — es gibt keinen Zustand mehr, in dem
    das Ziel fehlt."""
    item = _create_item(headers)
    r = _split_off(headers, item["id"], 100, "lager")
    assert r.status_code == 200, r.text
    new_item = next(i for i in _all_items(headers) if i["id"] == r.json()["new_item_id"])
    assert new_item["customer_id"] == _create_warehouse_customer(headers)["id"]


# ---------------------------------------------------------------------------
# Teilbestellung
# ---------------------------------------------------------------------------

def test_split_off_partial_order_goes_to_packaging(headers):
    item = _create_item(headers, quantity_production=10000)

    r = _split_off(headers, item["id"], 3000, "teilbestellung")
    assert r.status_code == 200, r.text
    body = r.json()

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])

    # Original bleibt offen beim Kunden und behaelt den Rest
    assert original["quantity_production"] == 7000
    assert original["status"] == "offen"
    assert original["customer_id"] == item["customer_id"]

    # Teilbestellung geht an die Verpackung, gleicher Kunde
    assert new_item["quantity_production"] == 3000
    assert new_item["quantity_packed"] == 3000
    assert new_item["status"] == "in_verpackung"
    assert new_item["customer_id"] == item["customer_id"]


def test_split_off_inherits_references_but_not_freight_group(headers):
    item = _create_item(
        headers,
        quantity_production=10000,
        confirmation_number="AB-SPLITOFF",
        delivery_week_customer=17,
        delivery_year_customer=2026,
        notes="interne Notiz",
    )
    _put(headers, item["id"], is_urgent=True)

    body = _split_off(headers, item["id"], 4000, "teilbestellung").json()
    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])

    assert new_item["order_number"] == item["order_number"]
    assert new_item["confirmation_number"] == "AB-SPLITOFF"
    assert new_item["delivery_week_customer"] == 17
    assert new_item["article_name"] == item["article_name"]
    assert new_item["width"] == 400
    assert new_item["is_urgent"] is True
    assert new_item["notes"] == "interne Notiz"
    # Frachtgruppen-Zugehoerigkeit darf NICHT mitwandern
    assert not new_item.get("freight_group_id")


def test_split_off_reduces_packed_quantity_on_original(headers):
    """Invariante: verpackte Menge darf die Gesamtmenge nie uebersteigen."""
    item = _create_item(headers, quantity_production=10000)
    _put(headers, item["id"], quantity_packed=10000)

    r = _split_off(headers, item["id"], 2500, "teilbestellung")
    assert r.status_code == 200, r.text

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 7500
    assert original["quantity_packed"] == 7500
    assert original["quantity_packed"] <= original["quantity_production"]


def test_split_off_full_quantity_leaves_position_empty(headers):
    item = _create_item(headers, quantity_production=5000)
    r = _split_off(headers, item["id"], 5000, "teilbestellung")
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 0
    assert "keine offene Menge" in r.json()["message"]

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 0


# ---------------------------------------------------------------------------
# Validierung
# ---------------------------------------------------------------------------

def test_split_off_beyond_available_rejected(headers):
    item = _create_item(headers, quantity_production=1000)
    r = _split_off(headers, item["id"], 1001, "teilbestellung")
    assert r.status_code == 400
    assert "verfügbar" in r.json()["detail"]


def test_split_off_zero_rejected(headers):
    item = _create_item(headers)
    assert _split_off(headers, item["id"], 0, "teilbestellung").status_code == 400
    assert _split_off(headers, item["id"], -10, "teilbestellung").status_code == 400


def test_split_off_invalid_target_rejected(headers):
    item = _create_item(headers)
    r = _split_off(headers, item["id"], 100, "muster")
    assert r.status_code == 400
    assert "Ziel" in r.json()["detail"]


def test_split_off_non_open_position_rejected(headers):
    item = _create_item(headers)
    _put(headers, item["id"], status="in_verpackung")
    r = _split_off(headers, item["id"], 100, "teilbestellung")
    assert r.status_code == 400
    assert "offene Positionen" in r.json()["detail"]


def test_split_off_grouped_position_rejected(headers):
    """Frachtgruppen gehen als komplette Palette raus - nicht teilbar."""
    item = _create_item(headers)
    _put(headers, item["id"], freight_group_id="grp-splitoff-001")
    r = _split_off(headers, item["id"], 100, "teilbestellung")
    assert r.status_code == 400
    assert "Frachtgruppe" in r.json()["detail"]


def test_split_off_unknown_item_returns_404(headers):
    r = _split_off(headers, "does-not-exist", 100, "lager")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Regression: send-to-warehouse kennt keinen Split mehr
# ---------------------------------------------------------------------------

def test_send_to_warehouse_sends_full_quantity_without_split(headers):
    item = _create_item(headers, quantity_production=9000)
    _put(headers, item["id"], quantity_packed=6000)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={"packing_item_ids": [item["id"]]},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert "split_count" not in r.json()

    mine = _items_of_customer(headers, item["customer_name"])
    assert len(mine) == 1, "kein Restposten mehr - die volle Menge geht raus"
    assert mine[0]["status"] == "in_verpackung"
    assert mine[0]["quantity_production"] == 9000


# ---------------------------------------------------------------------------
# Packlisten-Sicht: Lagerware und erledigte Positionen ausblenden
# ---------------------------------------------------------------------------

def _packlist_view(headers):
    return requests.get(
        f"{BASE_URL}/api/packing-items?for_packlist=true", headers=headers, timeout=TIMEOUT
    ).json()


def test_packlist_view_hides_warehouse_items(headers):
    """Lagerware gehört in den Lagerbestand-Tab, nicht in die Packliste."""
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=10000)
    body = _split_off(headers, item["id"], 2000, "lager").json()

    ids_default = {i["id"] for i in _all_items(headers)}
    ids_packlist = {i["id"] for i in _packlist_view(headers)}

    # Ohne Parameter weiterhin sichtbar (Endpunkt bleibt allgemein nutzbar)
    assert body["new_item_id"] in ids_default
    # In der Packlisten-Sicht ausgeblendet, das Original bleibt drin
    assert body["new_item_id"] not in ids_packlist
    assert item["id"] in ids_packlist



def test_packlist_view_hides_positions_without_open_quantity(headers):
    """Vollstaendig abgespaltene Positionen sind erledigt – der Datensatz bleibt
    aber bestehen, weil `send_to_logistics` an ihm erkennt, dass die
    Bestellposition schon an die Logistik ging."""
    item = _create_item(headers, quantity_production=3000)
    _split_off(headers, item["id"], 3000, "teilbestellung")

    assert item["id"] in {i["id"] for i in _all_items(headers)}
    assert item["id"] not in {i["id"] for i in _packlist_view(headers)}


def test_packlist_view_keeps_normal_positions(headers):
    item = _create_item(headers, quantity_production=5000)
    visible = [i for i in _packlist_view(headers) if i["id"] == item["id"]]
    assert len(visible) == 1
    assert visible[0]["quantity_production"] == 5000


# ---------------------------------------------------------------------------
# Bestandskorrektur im Lagerbestand
# ---------------------------------------------------------------------------

def _correct(headers, item_id, quantity, note=None):
    return requests.post(
        f"{BASE_URL}/api/packing-items/lager-correct",
        json={"packing_item_id": item_id, "quantity": quantity, "note": note},
        headers=headers, timeout=TIMEOUT,
    )


def test_lager_correct_sets_absolute_quantity_with_audit(headers):
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=10000)
    new_id = _split_off(headers, item["id"], 2000, "lager").json()["new_item_id"]

    r = _correct(headers, new_id, 1800, note="Inventur 08/2026")
    assert r.status_code == 200, r.text
    assert r.json()["quantity_before"] == 2000
    assert r.json()["quantity"] == 1800

    fresh = requests.get(f"{BASE_URL}/api/packing-items/{new_id}", headers=headers, timeout=TIMEOUT).json()
    assert fresh["quantity_production"] == 1800
    notes = fresh.get("warehouse_notes") or ""
    assert "2000 → 1800" in notes or "2000 -> 1800" in notes
    assert "Inventur 08/2026" in notes



def test_lager_correct_rejects_non_warehouse_item(headers):
    """Der Weg ist bewusst auf Lagerware beschraenkt – normale Kundenpositionen
    werden ueber die Packliste gepflegt."""
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=5000)

    r = _correct(headers, item["id"], 100)
    assert r.status_code == 400
    assert "Lagerware" in r.json()["detail"]



def test_lager_correct_rejects_zero(headers):
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=4000)
    new_id = _split_off(headers, item["id"], 1000, "lager").json()["new_item_id"]

    r = _correct(headers, new_id, 0)
    assert r.status_code == 400
    assert "löschen" in r.json()["detail"].lower()



def test_stock_aggregation_exposes_positions_for_correction(headers):
    """Der Tab braucht die Einzelpositionen, um korrigieren zu koennen."""
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=9000)
    new_id = _split_off(headers, item["id"], 3000, "lager").json()["new_item_id"]

    stock = requests.get(
        f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=TIMEOUT
    ).json()
    row = next(r for r in stock["items"] if r["article_name"] == item["article_name"])
    ids = [p["id"] for p in row["positions"]]
    assert new_id in ids
    pos = next(p for p in row["positions"] if p["id"] == new_id)
    assert pos["quantity_production"] == 3000
    assert pos["status"] == "offen"



def test_send_to_warehouse_ignores_legacy_split_param(headers):
    """Ein alter Client mit `split` im Body darf keinen 500er ausloesen."""
    item = _create_item(headers, quantity_production=4000)
    _put(headers, item["id"], quantity_packed=1000)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Teilbestellung", "inherit_fields": []},
        },
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    mine = _items_of_customer(headers, item["customer_name"])
    assert len(mine) == 1
    assert mine[0]["quantity_production"] == 4000


# ---------------------------------------------------------------------------
# Herkunftskunde (seit 2026-08-19)
# ---------------------------------------------------------------------------

def _stock_row(headers, article_id):
    """Bestandszeile einer Ware aus dem Lagerbestand-Endpunkt."""
    r = requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return next((row for row in r.json()["items"] if row["article_id"] == article_id), None)


def test_lager_split_merkt_sich_den_herkunftskunden(headers):
    """Der Kunde wird durch den Lager-Kunden ersetzt — er muss als Herkunft bleiben.

    Vorher war er nach dem Einlagern nicht mehr auffindbar, und beim Auslagern
    musste man ihn im ganzen Kundenstamm neu suchen.
    """
    _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=8000,
                        customer_name="SPLITOFF_HERKUNFT", customer_number="K-HERK")

    r = _split_off(headers, item["id"], 3000, "lager")
    assert r.status_code == 200, r.text
    neu_id = r.json()["new_item_id"]

    neu = requests.get(f"{BASE_URL}/api/packing-items/{neu_id}",
                       headers=headers, timeout=TIMEOUT).json()
    assert neu["origin_customer_id"] == item["customer_id"]
    assert neu["origin_customer_name"] == "SPLITOFF_HERKUNFT"
    assert neu["origin_customer_number"] == "K-HERK"
    # Der Kunde der Position ist trotzdem das Lager — sonst zählte die Menge
    # nicht zum Bestand.
    assert neu["customer_id"] != item["customer_id"]
    # Und die Notiz nennt die Herkunft.
    assert "SPLITOFF_HERKUNFT" in (neu.get("warehouse_notes") or "")


def test_teilbestellung_bekommt_keine_herkunft(headers):
    """Sie bleibt beim Kunden — eine Herkunft wäre eine Verdopplung."""
    item = _create_item(headers, quantity_production=8000)

    r = _split_off(headers, item["id"], 3000, "teilbestellung")
    assert r.status_code == 200, r.text
    neu = requests.get(f"{BASE_URL}/api/packing-items/{r.json()['new_item_id']}",
                       headers=headers, timeout=TIMEOUT).json()

    assert neu["customer_id"] == item["customer_id"]
    assert not neu.get("origin_customer_id")


def test_eindeutige_herkunft_wird_gemeldet(headers):
    """Ein einziger Herkunftskunde → der Auslager-Dialog kann vorbelegen."""
    _create_warehouse_customer(headers)
    article_id = f"art-herk-{uuid.uuid4().hex[:6]}"
    item = _create_item(headers, quantity_production=8000, article_id=article_id,
                        customer_name="SPLITOFF_EINDEUTIG")

    assert _split_off(headers, item["id"], 3000, "lager").status_code == 200

    row = _stock_row(headers, article_id)
    assert row is not None
    assert row["origin_customer"]["customer_name"] == "SPLITOFF_EINDEUTIG"
    assert row["origin_customer"]["quantity"] == 3000
    assert len(row["origin_customers"]) == 1


def test_gemischte_herkunft_belegt_nicht_vor(headers):
    """Zwei Kunden in einer Bestandszeile: kein Vorschlag, aber beide gelistet.

    Die Entnahme läuft per FIFO über alle Lose — ein Vorschlag wäre schlicht
    falsch, sobald mehr als eine Herkunft im Spiel ist.
    """
    _create_warehouse_customer(headers)
    article_id = f"art-herk-{uuid.uuid4().hex[:6]}"
    a = _create_item(headers, quantity_production=5000, article_id=article_id,
                     customer_name="SPLITOFF_KUNDE_A")
    b = _create_item(headers, quantity_production=5000, article_id=article_id,
                     customer_name="SPLITOFF_KUNDE_B")

    assert _split_off(headers, a["id"], 2000, "lager").status_code == 200
    assert _split_off(headers, b["id"], 3000, "lager").status_code == 200

    row = _stock_row(headers, article_id)
    assert row["origin_customer"] is None, "nicht vorbelegen"
    namen = {o["customer_name"]: o["quantity"] for o in row["origin_customers"]}
    assert namen == {"SPLITOFF_KUNDE_A": 2000, "SPLITOFF_KUNDE_B": 3000}


def test_los_ohne_herkunft_macht_die_zeile_uneindeutig(headers):
    """Echte Lagerware neben einem Restposten: auch das ist kein klarer Fall."""
    _create_warehouse_customer(headers)
    wc = _create_warehouse_customer(headers)
    article_id = f"art-herk-{uuid.uuid4().hex[:6]}"

    # Los ohne Herkunft: direkt beim Lager-Kunden angelegt (wie eine Zugangsbuchung).
    _create_item(headers, quantity_production=10000, article_id=article_id,
                 customer_id=wc["id"], customer_name=wc.get("company") or "ENOL Lager")
    mit_kunde = _create_item(headers, quantity_production=5000, article_id=article_id,
                             customer_name="SPLITOFF_KUNDE_C")
    assert _split_off(headers, mit_kunde["id"], 2000, "lager").status_code == 200

    row = _stock_row(headers, article_id)
    assert row["origin_customer"] is None
    ohne = [o for o in row["origin_customers"] if o["customer_id"] is None]
    assert ohne and ohne[0]["quantity"] == 10000
