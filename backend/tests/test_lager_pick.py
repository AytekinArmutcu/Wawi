"""Tests für den Lager-Pick (Auslagern aus Lager mit Mengen-/Kunden-Auswahl)."""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def headers():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}, timeout=15)
    return {"Authorization": f"Bearer {r.json()['access_token']}", "Content-Type": "application/json"}


# Artikel-IDs dieser Suite. Echte Artikel tragen UUIDs, sind also von den
# Aufräumfiltern nie betroffen.
TEST_ARTICLE_PREFIX = "art-"

#: Kunden, die ein Test angelegt hat – werden nach jedem Test entfernt.
_created_customers: list = []


def _create_customer(headers, **overrides):
    # Nummer explizit setzen: `generate_customer_number` zählt Dokumente, eine
    # gezogene und dann gelöschte Nummer risse eine Lücke und der nächste echte
    # Kunde liefe in einen Duplicate-Key.
    payload = {
        "first_name": "X",
        "last_name": f"Y_{uuid.uuid4().hex[:6]}",
        "customer_number": f"TMP-{uuid.uuid4().hex[:8]}",
    }
    payload.update(overrides)
    r = requests.post(f"{BASE_URL}/api/customers", json=payload, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    created = r.json()
    _created_customers.append(created["id"])
    return created


def _warehouse(headers):
    """Das eigene Lager. Existiert immer – es legt sich selbst an."""
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def _cleanup_test_data(headers):
    """Positionen mit Test-Artikel-ID wegräumen, dazu die eigenen Testkunden.

    Früher löschte diese Suite **alle** Positionen des Lager-Kunden und den
    Lager-Kunden gleich mit. Auf einer Datenbank mit echtem Bestand war das
    Datenverlust — genau so ist am 2026-08-12 eine geplante Auslagerung
    verschwunden. Gefiltert wird jetzt über die Artikel-ID: echte Artikel tragen
    UUIDs, `art-…` kommt ausschließlich aus Tests. Damit räumt der Lauf auch
    Reste anderer Suiten mit auf — gewollt, denn liegengebliebene Testware
    verfälscht sonst den FIFO.
    """
    items = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=30).json()
    for item in items:
        if str(item.get("article_id") or "").startswith(TEST_ARTICLE_PREFIX):
            requests.delete(f"{BASE_URL}/api/packing-items/{item['id']}", headers=headers, timeout=15)
    while _created_customers:
        requests.delete(f"{BASE_URL}/api/customers/{_created_customers.pop()}", headers=headers, timeout=15)


@pytest.fixture(autouse=True)
def reset_warehouse(headers):
    _cleanup_test_data(headers)
    yield
    _cleanup_test_data(headers)


def _create_lager_item(headers, wc, article_id, variant_id, qty):
    r = requests.post(
        f"{BASE_URL}/api/packing-items",
        json={
            "customer_id": wc["id"],
            "customer_name": wc.get("company") or wc["last_name"],
            "customer_number": wc["customer_number"],
            "article_id": article_id,
            "article_name": f"Artikel {article_id}",
            "variant_id": variant_id,
            "variant_number": variant_id or "",
            "quantity_production": qty,
            "quantity_packed": 0,
            "status": "offen",
            "width": 200, "length": 300,
        },
        headers=headers, timeout=15,
    )
    return r.json()


def test_lager_pick_fifo_consumes_oldest_first(headers):
    wc = _warehouse(headers)
    target = _create_customer(headers, company="Echter Kunde")

    a1 = _create_lager_item(headers, wc, "art-X", "var-X", 1000)  # älter
    a2 = _create_lager_item(headers, wc, "art-X", "var-X", 1500)  # neuer

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-X", "variant_id": "var-X", "quantity": 700,
              "customer_id": target["id"], "transport_provider": "DPD"},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["consumed_qty"] == 700
    assert body["shortfall"] == 0

    # a1 sollte 300 übrig haben, a2 unverändert
    fresh_a1 = requests.get(f"{BASE_URL}/api/packing-items/{a1['id']}", headers=headers, timeout=15).json()
    fresh_a2 = requests.get(f"{BASE_URL}/api/packing-items/{a2['id']}", headers=headers, timeout=15).json()
    assert fresh_a1["quantity_production"] == 300
    assert fresh_a2["quantity_production"] == 1500

    # Neues Pick-Item beim Zielkunden mit status=in_verpackung
    new = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert new["customer_id"] == target["id"]
    assert new["status"] == "in_verpackung"
    assert new["quantity_production"] == 700
    assert new.get("transport_provider") == "DPD"
    # Maße müssen vererbt sein
    assert new.get("width") == 200
    assert new.get("length") == 300


def test_lager_pick_consumes_across_multiple_items(headers):
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-Y", "var-Y", 500)
    _create_lager_item(headers, wc, "art-Y", "var-Y", 800)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Y", "variant_id": "var-Y", "quantity": 1000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["consumed_qty"] == 1000
    assert len(body["consumed"]) == 2  # Beide Items wurden angefasst


def test_lager_pick_partial_shortfall(headers):
    """Wenn weniger Bestand als gefordert, wird so viel wie möglich entnommen + Hinweis."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-Z", "var-Z", 300)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Z", "variant_id": "var-Z", "quantity": 1000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["consumed_qty"] == 300
    assert body["shortfall"] == 700


def test_lager_pick_rejects_invalid_input(headers):
    _warehouse(headers)
    # quantity = 0
    r = requests.post(f"{BASE_URL}/api/packing-items/lager-pick",
                      json={"article_id": "x", "quantity": 0, "customer_id": "y"},
                      headers=headers, timeout=15)
    assert r.status_code == 400


def test_lager_pick_rejects_warehouse_as_target(headers):
    wc = _warehouse(headers)
    _create_lager_item(headers, wc, "art-A", "var-A", 100)
    r = requests.post(f"{BASE_URL}/api/packing-items/lager-pick",
                      json={"article_id": "art-A", "variant_id": "var-A",
                            "quantity": 50, "customer_id": wc["id"]},
                      headers=headers, timeout=15)
    assert r.status_code == 400


def test_lager_pick_marks_fully_consumed_as_versendet(headers):
    """Lager-Item, das auf 0 reduziert wird, bekommt Status 'versendet' (raus aus dem Bestand)."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-Q", "var-Q", 500)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Q", "variant_id": "var-Q", "quantity": 500,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    fresh = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh["status"] == "versendet"
    assert fresh["quantity_production"] == 0
    assert fresh["quantity_packed"] == 0


def test_lager_pick_reduces_packed_quantity_too(headers):
    """`quantity_packed` muss beim Entnehmen mitsinken, sonst kann es die
    Gesamtmenge übersteigen (Anzeige "900/800" in der Packliste)."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-P", "var-P", 1000)
    requests.put(
        f"{BASE_URL}/api/packing-items/{src['id']}",
        json={"quantity_packed": 1000},
        headers=headers, timeout=15,
    )

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-P", "variant_id": "var-P", "quantity": 200,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200

    fresh = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh["quantity_production"] == 800
    assert fresh["quantity_packed"] == 800
    assert fresh["quantity_packed"] <= fresh["quantity_production"]


def test_lager_pick_scheduled_reserves_now_and_stays_open(headers):
    """Geplanter Pick: Bestand wird sofort entnommen (reserviert), die neue
    Position bleibt `offen` mit `scheduled_send_at` – und zunaechst beim
    Lager-Kunden, der Empfaenger steht in `planned_customer_id`."""
    from datetime import datetime, timedelta, timezone as _tz

    wc = _warehouse(headers)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-S", "var-S", 5000)

    when = (datetime.now(_tz.utc) + timedelta(days=14)).replace(microsecond=0)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-S", "variant_id": "var-S", "quantity": 2000,
              "customer_id": target["id"], "scheduled_at": when.isoformat()},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scheduled_at"] is not None

    # Bestand ist sofort weg (Reservierung)
    fresh_src = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh_src["quantity_production"] == 3000

    # Neue Position wartet auf den Termin
    new_item = requests.get(
        f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15
    ).json()
    assert new_item["status"] == "offen"
    assert new_item["scheduled_send_at"]
    assert new_item["customer_id"] == wc["id"], "bleibt bis zur Uebergabe im Lager"
    assert new_item["planned_customer_id"] == target["id"]
    assert new_item["quantity_production"] == 2000


def test_lager_pick_without_schedule_goes_straight_to_packaging(headers):
    """Regression: ohne `scheduled_at` bleibt das bisherige Verhalten."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-T", "var-T", 1000)

    body = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-T", "variant_id": "var-T", "quantity": 400,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    ).json()

    new_item = requests.get(
        f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15
    ).json()
    assert new_item["status"] == "in_verpackung"
    assert not new_item.get("scheduled_send_at")
    assert body["scheduled_at"] is None


def test_lager_pick_rejects_past_schedule(headers):
    from datetime import datetime, timedelta, timezone as _tz

    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-U", "var-U", 1000)

    past = (datetime.now(_tz.utc) - timedelta(days=1)).isoformat()
    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-U", "variant_id": "var-U", "quantity": 100,
              "customer_id": target["id"], "scheduled_at": past},
        headers=headers, timeout=15,
    )
    assert r.status_code == 400
    assert "Zukunft" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Geplante Auslagerung bleibt bis kurz vor dem Termin im Lagerbestand
# ---------------------------------------------------------------------------

def _stock(headers):
    return requests.get(f"{BASE_URL}/api/internal-warehouse-stock", headers=headers, timeout=15).json()


def _plan(headers, article_id, variant_id, qty, customer_id, days_ahead):
    from datetime import datetime, timedelta, timezone as _tz
    when = (datetime.now(_tz.utc) + timedelta(days=days_ahead)).replace(microsecond=0)
    return requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": article_id, "variant_id": variant_id, "quantity": qty,
              "customer_id": customer_id, "scheduled_at": when.isoformat()},
        headers=headers, timeout=15,
    )


def test_planned_pick_stays_in_stock_as_own_position(headers):
    """Die reservierte Menge bleibt beim Lager-Kunden, erscheint als eigene
    geplante Zeile und faellt NICHT in die Bestandszeile des Artikels."""
    wc = _warehouse(headers)
    target = _create_customer(headers, company="Ziel GmbH")
    _create_lager_item(headers, wc, "art-PL", "var-PL", 5000)

    body = _plan(headers, "art-PL", "var-PL", 2000, target["id"], 30).json()

    item = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert item["customer_id"] == wc["id"], "bleibt beim Lager-Kunden"
    assert item["planned_customer_id"] == target["id"]
    assert item["status"] == "offen"

    stock = _stock(headers)
    row = next(r for r in stock["items"] if r["article_id"] == "art-PL")
    assert row["offen"] == 3000, "freier Bestand ohne die reservierte Menge"

    pl = [p for p in stock["planned"] if p["id"] == body["new_item_id"]]
    assert len(pl) == 1, "geplante Position als eigene Zeile"
    assert pl[0]["quantity"] == 2000
    assert pl[0]["planned_customer_name"] == "Ziel GmbH"
    assert pl[0]["calendar_week"]
    # `totals.geplant` ist die Summe **aller** reservierten Positionen des
    # Lagers, nicht nur der eigenen. Ein Gleichheitstest gegen 2000 hielt
    # deshalb nur auf einer leeren Datenbank und schlug fehl, sobald irgendeine
    # andere Reservierung existierte — auch eine aus einem früheren Lauf.
    # Geprüft wird jetzt die eigentliche Zusage: die eigene Menge steht drin,
    # und die Summe passt zu den gelieferten Zeilen.
    eigene = sum(p["quantity"] for p in stock["planned"] if p["article_id"] == "art-PL")
    assert eigene == 2000
    assert stock["totals"]["geplant"] == sum(p["quantity"] for p in stock["planned"])


def test_planned_pick_not_in_packlist_before_handover(headers):
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-PL2", "var-PL2", 4000)
    body = _plan(headers, "art-PL2", "var-PL2", 1000, target["id"], 30).json()

    packlist = requests.get(
        f"{BASE_URL}/api/packing-items?for_packlist=true", headers=headers, timeout=15
    ).json()
    assert body["new_item_id"] not in {i["id"] for i in packlist}


def test_fifo_skips_reserved_positions(headers):
    """Eine neue Auslagerung darf reservierte Mengen nicht aufzehren."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-PL3", "var-PL3", 1000)
    plan = _plan(headers, "art-PL3", "var-PL3", 400, target["id"], 30).json()

    # Nach der Reservierung sind noch 600 frei -> 700 muessen shortfall geben
    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-PL3", "variant_id": "var-PL3", "quantity": 700,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    ).json()
    assert r["consumed_qty"] == 600
    assert r["shortfall"] == 100

    reserved = requests.get(
        f"{BASE_URL}/api/packing-items/{plan['new_item_id']}", headers=headers, timeout=15
    ).json()
    assert reserved["quantity_production"] == 400, "Reservierung unangetastet"
    assert src["id"] != plan["new_item_id"]


def test_handover_moves_planned_position_to_packlist(headers):
    """Innerhalb des Vorlaufs (7 Tage) wandert die Position zum Zielkunden."""
    wc = _warehouse(headers)
    target = _create_customer(headers, company="Ziel GmbH")
    _create_lager_item(headers, wc, "art-PL4", "var-PL4", 3000)

    # Termin in 3 Tagen -> Uebergabeschwelle (T-7) ist bereits ueberschritten
    body = _plan(headers, "art-PL4", "var-PL4", 1200, target["id"], 3).json()
    r = requests.post(f"{BASE_URL}/api/packing-items/run-scheduled", headers=headers, timeout=15)
    assert r.status_code == 200
    assert r.json().get("handed_over", 0) >= 1

    item = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert item["customer_id"] == target["id"], "jetzt beim Zielkunden"
    assert not item.get("planned_customer_id")
    assert item["status"] == "offen", "Versand erst zum Termin"
    assert item["scheduled_send_at"], "Termin bleibt fuer den Status-Flip"

    stock = _stock(headers)
    assert body["new_item_id"] not in {p["id"] for p in stock["planned"]}


def test_handover_leaves_far_future_plan_in_stock(headers):
    """Ausserhalb des Vorlaufs bleibt die Position im Lager."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-PL5", "var-PL5", 3000)
    body = _plan(headers, "art-PL5", "var-PL5", 900, target["id"], 30).json()

    requests.post(f"{BASE_URL}/api/packing-items/run-scheduled", headers=headers, timeout=15)

    item = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert item["customer_id"] == wc["id"]
    assert item["planned_customer_id"] == target["id"]


def test_cancel_plan_returns_quantity_to_free_stock(headers):
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-PL6", "var-PL6", 5000)
    body = _plan(headers, "art-PL6", "var-PL6", 2000, target["id"], 30).json()

    assert next(r for r in _stock(headers)["items"] if r["article_id"] == "art-PL6")["offen"] == 3000

    r = requests.post(
        f"{BASE_URL}/api/packing-items/cancel-lager-plan",
        json={"packing_item_id": body["new_item_id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text

    stock = _stock(headers)
    assert next(x for x in stock["items"] if x["article_id"] == "art-PL6")["offen"] == 5000
    assert stock["planned"] == [] or body["new_item_id"] not in {p["id"] for p in stock["planned"]}

    item = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert not item.get("planned_customer_id")
    assert not item.get("scheduled_send_at")


def test_cancel_plan_rejects_unplanned_position(headers):
    wc = _warehouse(headers)
    src = _create_lager_item(headers, wc, "art-PL7", "var-PL7", 1000)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/cancel-lager-plan",
        json={"packing_item_id": src["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 400
    assert "nicht verplant" in r.json()["detail"]


# ── Bewegungen (Zugang / Abgang / Korrektur) ─────────────────────────
#
# Die Entnahme hinterließ bis 2026-08-18 keine Spur am Lager-Los: die Menge sank
# still, und im Lagerbestand-Tab war nicht zu sehen, dass etwas rausgegangen ist.
# Der Zugang wird nicht mitgeschrieben, sondern zurückgerechnet — deshalb prüfen
# die Tests immer beides zusammen.

def _movements(headers, article_id):
    row = next(r for r in _stock(headers)["items"] if r["article_id"] == article_id)
    return row["movements"]


def test_auslagerung_erscheint_als_abgang(headers):
    wc = _warehouse(headers)
    target = _create_customer(headers, company="Bewegungskunde")
    _create_lager_item(headers, wc, "art-MV1", "var-MV1", 5000)

    requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-MV1", "variant_id": "var-MV1", "quantity": 2000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )

    moves = _movements(headers, "art-MV1")
    abgang = next(m for m in moves if m["type"] == "out")
    assert abgang["quantity"] == -2000
    assert "Bewegungskunde" in abgang["text"]

    # Der Zugang bleibt die **ursprüngliche** Menge, nicht der Restbestand.
    zugang = next(m for m in moves if m["type"] == "in")
    assert zugang["quantity"] == 5000
    assert sum(m["quantity"] for m in moves) == 3000, "Summe = heutiger Bestand"


def test_leergelaufenes_los_behaelt_seine_bewegungen(headers):
    """Ein vollständig entnommenes Los fällt auf `versendet` und damit aus der
    Bestands-Aggregation. Seine Bewegungen müssen trotzdem stehen bleiben —
    sonst verschwände ausgerechnet die Entnahme, die es aufgebraucht hat."""
    wc = _warehouse(headers)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-MV2", "var-MV2", 1000)   # wird geleert
    _create_lager_item(headers, wc, "art-MV2", "var-MV2", 500)    # hält die Zeile am Leben

    requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-MV2", "variant_id": "var-MV2", "quantity": 1000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )

    moves = _movements(headers, "art-MV2")
    assert sorted(m["quantity"] for m in moves) == [-1000, 500, 1000]
    assert sum(m["quantity"] for m in moves) == 500


def test_korrektur_erscheint_vorzeichenbehaftet(headers):
    wc = _warehouse(headers)
    src = _create_lager_item(headers, wc, "art-MV3", "var-MV3", 4000)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-correct",
        json={"packing_item_id": src["id"], "quantity": 3500, "note": "Inventur"},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text

    moves = _movements(headers, "art-MV3")
    korrektur = next(m for m in moves if m["type"] == "correction")
    assert korrektur["quantity"] == -500
    assert "Inventur" in korrektur["text"]
    assert next(m for m in moves if m["type"] == "in")["quantity"] == 4000


def test_geplante_auslagerung_erscheint_als_reservierung(headers):
    """Auch die geplante Entnahme nimmt den Bestand sofort weg — sie muss als
    Abgang sichtbar sein, sonst sähe das Los unverändert voll aus."""
    wc = _warehouse(headers)
    target = _create_customer(headers, company="Planziel")
    _create_lager_item(headers, wc, "art-MV4", "var-MV4", 6000)
    _plan(headers, "art-MV4", "var-MV4", 1500, target["id"], 30)

    moves = _movements(headers, "art-MV4")
    abgang = next(m for m in moves if m["type"] == "out")
    assert abgang["quantity"] == -1500
    assert "Reserviert" in abgang["text"] and "Planziel" in abgang["text"]
    # Die reservierte Position selbst ist **kein** eigener Zugang.
    assert [m["quantity"] for m in moves if m["type"] == "in"] == [6000]
