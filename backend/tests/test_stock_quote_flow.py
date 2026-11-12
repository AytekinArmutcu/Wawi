"""Tests für Lagerware in der Belegkette: Angebot → AB → Auslagern.

Lagerware ist der Sonderweg neben der normalen Kette: sie wird **nicht
bestellt**, sondern über die Auftragsbestätigung aus dem eigenen Lager
entnommen. Geprüft wird deshalb vor allem, dass

  * `is_stock_item` alle Konvertierungen überlebt (Pydantic verwirft
    Unbekanntes — ohne Modellfeld wäre die Markierung auf der Detailseite weg),
  * `convert-to-purchase-order` die Lagerware überspringt statt eine Bestellung
    ohne Lieferant zu erzeugen,
  * `_auto_link_articles` keine Geistervariante anlegt,
  * `pick-stock` den Bestand senkt, Teilmengen kann und bei Unterdeckung
    anteilig entnimmt statt abzubrechen.

**Es wird nie `send-email` aufgerufen** — Resend verschickt mit gültigem Key
echte Mails. Aufgeräumt wird nur über die selbst gesammelten IDs.
"""
import os
import uuid

import pytest
import requests

from _testdaten import artikelnummer, bestellungen_direkt_entfernen, api_oder_direkt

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
def scenario(headers, request):
    """Produkt mit Variante, Lagerware dazu, ein Testkunde — und ein Aufräumer.

    Die Kundennummer wird explizit gesetzt: eine gezogene `K-`-Nummer risse beim
    Löschen eine Lücke im Nummernkreis und ließe nachfolgende Tests an einem
    Duplicate-Key scheitern.

    Aufgeräumt wird über ``request.addfinalizer`` und **nicht** nach einem
    ``yield``: scheitert ein späterer Setup-Schritt, erreicht pytest das
    ``yield`` nie und alles davor bliebe als Leiche in der Datenbank stehen.
    """
    tag = uuid.uuid4().hex[:8]
    bag = {"quotes": [], "confirmations": [], "orders": [],
           "packing_items": [], "stock_articles": [], "articles": [], "customers": []}

    def _cleanup():
        for cid in bag["confirmations"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/order-confirmations/{cid}", headers=headers, timeout=TIMEOUT), "order_confirmations", cid)
        for oid in bag["orders"]:
            requests.delete(f"{BASE_URL}/api/purchase-orders/{oid}", headers=headers, timeout=TIMEOUT)
        bestellungen_direkt_entfernen(bag["orders"])
        for qid in bag["quotes"]:
            requests.delete(f"{BASE_URL}/api/sales-quotes/{qid}", headers=headers, timeout=TIMEOUT)
        # Nur Positionen der eigenen Testartikel — nie „alle Positionen des
        # Lagers". Auf einer Datenbank mit echtem Bestand wäre das Datenverlust.
        #
        # Über `GET /packing-items` und **nicht** über den Lagerbestand: dort
        # fehlen aufgebrauchte Positionen (Status `versendet`), weil sie
        # Historie und kein Bestand sind (§5.5a). Genau die blieben sonst nach
        # jedem Lauf liegen.
        if bag["articles"]:
            all_items = requests.get(f"{BASE_URL}/api/packing-items",
                                     headers=headers, timeout=TIMEOUT).json()
            for p in all_items:
                if p.get("article_id") in bag["articles"]:
                    requests.delete(f"{BASE_URL}/api/packing-items/{p['id']}",
                                    headers=headers, timeout=TIMEOUT)
        for pid in bag["packing_items"]:
            requests.delete(f"{BASE_URL}/api/packing-items/{pid}", headers=headers, timeout=TIMEOUT)
        for sid in bag["stock_articles"]:
            requests.delete(f"{BASE_URL}/api/stock-articles/{sid}", headers=headers, timeout=TIMEOUT)
        for cid in bag["customers"]:
            requests.delete(f"{BASE_URL}/api/customers/{cid}", headers=headers, timeout=TIMEOUT)
        for aid in bag["articles"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{aid}", headers=headers, timeout=TIMEOUT), "articles", aid)

    request.addfinalizer(_cleanup)

    article_payload = {
        "name": f"ZZ-Test Lagerware Flow {tag}",
        "article_type": "stock_item",
        "variants": [{
            "id": str(uuid.uuid4()),
            "article_number_7": artikelnummer("8"),
            "material": "PE", "material_thickness": 60.0,
            "width": 120.0, "length": 240.0,
        }],
    }
    r = requests.post(f"{BASE_URL}/api/articles", json=article_payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    article = r.json()["article"]
    bag["articles"].append(article["id"])

    r = requests.post(
        f"{BASE_URL}/api/stock-articles",
        json={"article_id": article["id"], "variant_id": article["variants"][0]["id"],
              "price_per_1000": 88.0, "purchase_price_per_1000": 55.0,
              "min_stock": 1000, "initial_quantity": 10000},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    stock_article = r.json()
    bag["stock_articles"].append(stock_article["id"])

    r = requests.post(
        f"{BASE_URL}/api/customers",
        json={"company": f"ZZ-Test Kunde {tag}", "customer_number": f"TMP-{tag}",
              "customer_type": "kunde", "first_name": "Test", "last_name": f"Kunde {tag}"},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    customer = r.json()
    bag["customers"].append(customer["id"])

    return {"article": article, "stock_article": stock_article, "customer": customer,
            "bag": bag, "tag": tag}


def _stock_position(scenario, quantity=4000, position_number=1):
    article = scenario["article"]
    return {
        "position_number": position_number,
        "article_id": article["id"],
        "article_name": article["name"],
        "variant_id": article["variants"][0]["id"],
        "variant_number": article["variants"][0]["article_number_7"],
        "quantity": quantity,
        "price_per_1000": 88.0,
        "purchase_price_per_1000": 55.0,
        "staffed_prices": [{"quantity": quantity}],
        "is_stock_item": True,
        "stock_article_id": scenario["stock_article"]["id"],
    }


def _normal_position(scenario, position_number=2):
    """Eine ganz gewöhnliche, zu produzierende Position — für den Mischfall."""
    return {
        "position_number": position_number,
        "article_id": scenario["article"]["id"],
        "article_name": scenario["article"]["name"],
        "quantity": 20000,
        "price_per_1000": 120.0,
        "purchase_price_per_1000": 70.0,
        "material": "PP", "material_thickness": 80.0,
        "width": 300.0, "length": 400.0,
        "staffed_prices": [{"quantity": 20000}],
    }


def _create_quote(headers, scenario, items):
    r = requests.post(
        f"{BASE_URL}/api/sales-quotes",
        json={"customer_id": scenario["customer"]["id"], "items": items},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    quote_id = r.json()["quote_id"]
    scenario["bag"]["quotes"].append(quote_id)
    return quote_id


def _get_quote(headers, quote_id):
    r = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _approve(headers, quote_id):
    """Freigabe ueber den dafuer vorgesehenen Endpunkt.

    Bis 2026-09-09 stand hier ein `PUT` mit `{"status": "approved",
    "approved": True}` - also genau die Abkuerzung, die AUDIT.md #4
    geschlossen hat. Ein freies `$set` auf dem Beleg konnte die Freigabe
    setzen, ohne dass `recalculate_quote_totals` gelaufen waere.
    """
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def _stock_row(headers, article_id):
    body = requests.get(f"{BASE_URL}/api/internal-warehouse-stock",
                        headers=headers, timeout=TIMEOUT).json()
    return next((i for i in body["items"] if i["article_id"] == article_id), None)


# ---------------------------------------------------------------- Angebot

@pytest.fixture(scope="module")
def lieferant():
    """Ein eigener Lieferant. Frueher nahm der Test den erstbesten vorhandenen;
    auf einer leeren Datenbank gab es keinen (IndexError)."""
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Nachbestellung")
    yield d.lieferant()
    d.aufraeumen()


def test_nachbestellung_erzeugt_eine_speicherbare_bestellung(headers, scenario, lieferant):
    """„Nachbestellen" legt über `quick-create` direkt eine Bestellung an — und
    die muss sich anschließend auch **bearbeiten** lassen.

    `PurchaseOrder.items` ist `List[QuoteItem]`, dort ist `unit_price` ein
    Pflichtfeld. `quick-create` setzte es nie, weshalb jeder PUT auf eine so
    angelegte Bestellung mit 422 scheiterte („items.0.unit_price: Field
    required") — auch bei den Bestellungen aus dem Produktionsplan.
    """
    warehouse = requests.get(f"{BASE_URL}/api/customers/internal-warehouse",
                             headers=headers, timeout=TIMEOUT).json()
    supplier = lieferant
    article = scenario["article"]

    r = requests.post(f"{BASE_URL}/api/purchase-orders/quick-create", headers=headers, timeout=TIMEOUT,
                      json={"customer_id": warehouse["id"], "supplier_id": supplier["id"],
                            "delivery_week": 40, "delivery_year": 2026, "status_target": "draft",
                            "items": [{"position_number": 1,
                                       "article_id": article["id"], "article_name": article["name"],
                                       "variant_id": article["variants"][0]["id"],
                                       "quantity": 5000,
                                       "purchase_price_per_1000": 9.0,
                                       "sales_price_per_1000": 17.0,
                                       "is_stock_item": True}]})
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    scenario["bag"]["orders"].append(order_id)

    order = requests.get(f"{BASE_URL}/api/purchase-orders/{order_id}",
                         headers=headers, timeout=TIMEOUT).json()
    item = order["items"][0]
    assert item.get("unit_price") is not None, "unit_price fehlt — der PUT würde mit 422 scheitern"
    # VK je Stück, wie in `build_quote_item`; `total_price` bleibt EK-basiert.
    assert item["unit_price"] == pytest.approx(17.0 / 1000)
    assert item["total_price"] == pytest.approx(5000 / 1000 * 9.0)

    # Der eigentliche Punkt: unverändert zurückspeichern muss gehen
    r = requests.put(f"{BASE_URL}/api/purchase-orders/{order_id}", json=order,
                     headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, f"Bestellung nicht speicherbar: {r.status_code} {r.text}"


def test_lagerware_ueberlebt_die_angebotsanlage(headers, scenario):
    """Ohne Modellfeld verwürfe Pydantic die Markierung beim `response_model`."""
    quote_id = _create_quote(headers, scenario, [_stock_position(scenario)])
    item = _get_quote(headers, quote_id)["items"][0]
    assert item["is_stock_item"] is True
    assert item["stock_article_id"] == scenario["stock_article"]["id"]
    # Festpreis ist VK, nicht EK (utils/pricing.calculate_item_total)
    assert item["price_per_1000"] == 88.0
    assert item["purchase_price_per_1000"] == 55.0
    assert item["total_price"] == pytest.approx(4000 * 88.0 / 1000, rel=1e-6)


def test_normale_position_bleibt_ohne_lagerware_markierung(headers, scenario):
    """Regressionsschutz: `is_stock_item` darf kein Angebot mit 422 abweisen."""
    quote_id = _create_quote(headers, scenario, [_normal_position(scenario, position_number=1)])
    item = _get_quote(headers, quote_id)["items"][0]
    assert not item.get("is_stock_item")


def test_lagerware_erzeugt_keine_neue_variante(headers, scenario):
    """`_auto_link_articles` muss Lagerware überspringen — sonst stünde die Ware
    unter zwei variant_ids und der Lager-Pick fände nichts."""
    article_id = scenario["article"]["id"]
    before = requests.get(f"{BASE_URL}/api/articles/{article_id}",
                          headers=headers, timeout=TIMEOUT).json()
    _create_quote(headers, scenario, [_stock_position(scenario)])
    after = requests.get(f"{BASE_URL}/api/articles/{article_id}",
                         headers=headers, timeout=TIMEOUT).json()
    assert len(after["variants"]) == len(before["variants"])


def test_lagerware_bekommt_keine_variantentabelle(headers, scenario):
    """Varianten brächten Lieferant und EK zurück — die Position sähe wieder
    bestellbar aus."""
    position = _stock_position(scenario)
    position["staffed_prices"] = [{"quantity": 4000}, {"quantity": 8000}]
    quote_id = _create_quote(headers, scenario, [position])
    assert _get_quote(headers, quote_id)["items"][0]["variants"] == []


# ------------------------------------------------------------- Bestellung

def test_reines_lagerware_angebot_erzeugt_keine_bestellung(headers, scenario):
    quote_id = _create_quote(headers, scenario, [_stock_position(scenario)])
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    assert "Lagerware" in r.json()["detail"]
    # Status darf nicht auf `ordered` springen — es gibt keine Bestellung.
    assert _get_quote(headers, quote_id)["status"] == "approved"


def test_gemischtes_angebot_bestellt_nur_die_produktionsposition(headers, scenario):
    quote_id = _create_quote(headers, scenario,
                             [_stock_position(scenario), _normal_position(scenario)])
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()
    assert len(data.get("skipped_stock_items") or []) == 1

    order_id = data.get("order_id") or data["orders"][0]["order_id"]
    scenario["bag"]["orders"].append(order_id)
    order = requests.get(f"{BASE_URL}/api/purchase-orders/{order_id}",
                         headers=headers, timeout=TIMEOUT).json()
    assert len(order["items"]) == 1
    assert not order["items"][0].get("is_stock_item")


def test_fehlmenge_der_lagerware_wird_mitbestellt(headers, scenario):
    """Deckt der Bestand die verkaufte Menge nicht, muss der Rest bestellt werden.

    Vorher wurde die Lagerware **immer** übersprungen — bei 15.000 verkauft und
    10.000 im Lager fielen 5.000 still unter den Tisch und der Kunde hätte
    weniger bekommen, als er gekauft hat.
    """
    quote_id = _create_quote(headers, scenario, [
        _stock_position(scenario, quantity=15000),
        _normal_position(scenario),
    ])
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    data = r.json()

    gemeldet = data["skipped_stock_items"][0]
    assert gemeldet["from_stock"] == 10000
    assert gemeldet["shortfall"] == 5000

    order_id = data.get("order_id") or data["orders"][0]["order_id"]
    scenario["bag"]["orders"].append(order_id)
    order = requests.get(f"{BASE_URL}/api/purchase-orders/{order_id}",
                         headers=headers, timeout=TIMEOUT).json()
    fehlmenge = [i for i in order["items"] if i.get("is_stock_shortfall")]
    assert len(fehlmenge) == 1, "Die Fehlmenge muss als Bestellposition auftauchen"
    assert fehlmenge[0]["quantity"] == 5000, "Nur der Rest, nicht die volle Menge"
    # Die Bestellung nummeriert fortlaufend (sonst begänne sie bei „Position 2",
    # wenn gedeckte Lagerware fehlt). Die Angebotsposition steht in
    # `quote_position_number` — daran hängt die Auflösung der AB.
    assert fehlmenge[0]["quote_position_number"] == 1
    assert [i["position_number"] for i in order["items"]] == [1, 2], \
        "Positionen müssen lückenlos bei 1 beginnen"


def test_lagerware_steht_in_der_auftragsbestaetigung(headers, scenario):
    """Der gemeldete Fehler: gemischtes Angebot, Bestand deckt die Lagerware —
    die Bestellung enthält sie zu Recht nicht, die **Auftragsbestätigung** aber
    sehr wohl. Ohne sie fehlt auch die Schaltfläche „Lagerware auslagern".

    Die AB entsteht hier auf dem Weg, den die Oberfläche geht: automatisch,
    sobald die Bestellung auf `ordered` gesetzt wird — ihre Positionen kommen
    also aus der **Bestellung**, nicht aus dem Angebot.
    """
    quote_id = _create_quote(headers, scenario, [
        _stock_position(scenario, quantity=4000),      # vom Bestand (10.000) gedeckt
        _normal_position(scenario),
    ])
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    order_id = r.json().get("order_id") or r.json()["orders"][0]["order_id"]
    scenario["bag"]["orders"].append(order_id)

    order = requests.get(f"{BASE_URL}/api/purchase-orders/{order_id}",
                         headers=headers, timeout=TIMEOUT).json()
    assert not any(i.get("is_stock_item") for i in order["items"]), \
        "Gedeckte Lagerware gehört nicht in die Bestellung"

    order["status"] = "ordered"
    r = requests.put(f"{BASE_URL}/api/purchase-orders/{order_id}", json=order,
                     headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    confs = [c for c in requests.get(f"{BASE_URL}/api/order-confirmations",
                                     headers=headers, timeout=TIMEOUT).json()
             if c.get("purchase_order_id") == order_id]
    assert len(confs) == 1, "Genau eine Auftragsbestätigung erwartet"
    scenario["bag"]["confirmations"].append(confs[0]["id"])

    lager = [i for i in confs[0]["items"] if i.get("is_stock_item")]
    assert len(lager) == 1, "Die Lagerware fehlte in der Auftragsbestätigung"
    assert lager[0]["quantity"] == 4000
    # und sie ist damit auch auslagerbar
    prev = requests.get(f"{BASE_URL}/api/order-confirmations/{confs[0]['id']}/stock-items",
                        headers=headers, timeout=TIMEOUT).json()["items"]
    assert len(prev) == 1 and prev[0]["open_quantity"] == 4000


def test_ohne_vorab_lieferung_keine_teilmenge(headers, scenario):
    """Ohne „Vorab-Lieferung" wartet die Position, bis sie vollständig lieferbar
    ist — eine Teilmenge hat der Kunde so nicht bestellt."""
    position = _stock_position(scenario, quantity=15000)   # Bestand 10.000
    position["advance_delivery"] = False
    confirmation_id = _confirmation_from(headers, scenario, [position])

    prev = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                        headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert prev["advance_delivery"] is False

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": prev["item_id"], "quantity": 10000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["success"] is False
    assert "Vorab" in r.json()["results"][0]["message"]
    # Bestand unangetastet
    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 10000


def test_mit_vorab_lieferung_geht_die_teilmenge_raus(headers, scenario):
    """Mit dem Haken darf die verfügbare Menge sofort raus, der Rest bleibt offen."""
    position = _stock_position(scenario, quantity=15000)
    position["advance_delivery"] = True
    confirmation_id = _confirmation_from(headers, scenario, [position])

    prev = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                        headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert prev["advance_delivery"] is True

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": prev["item_id"], "quantity": 10000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.json()["success"] is True
    assert r.json()["results"][0]["consumed_qty"] == 10000

    after = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert after["open_quantity"] == 5000, "Der Rest bleibt offen und kommt über die Bestellung"

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


def test_angebot_ohne_lagerware_meldet_keine_uebersprungenen(headers, scenario):
    """Die Antwortform darf sich für bestehende Aufrufer nicht ändern."""
    quote_id = _create_quote(headers, scenario, [_normal_position(scenario, position_number=1)])
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert "skipped_stock_items" not in r.json()
    order_id = r.json().get("order_id") or r.json()["orders"][0]["order_id"]
    scenario["bag"]["orders"].append(order_id)


# --------------------------------------------------------- Auslagern (AB)

def _confirmation_from(headers, scenario, items):
    quote_id = _create_quote(headers, scenario, items)
    _approve(headers, quote_id)
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    confirmation_id = r.json()["confirmation_id"]
    scenario["bag"]["confirmations"].append(confirmation_id)
    return confirmation_id


def test_lagerware_ueberlebt_die_auftragsbestaetigung(headers, scenario):
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    r = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                     headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["open_quantity"] == 4000
    assert items[0]["available"] == 10000


def test_auslagern_nach_freigabe_ueber_das_ganze_dokument(headers, scenario):
    """Der Weg, den die Oberfläche geht — und an dem das Auslagern scheiterte.

    Die Freigabe im UI lädt das Angebot (`response_model=SalesQuote`, füllt
    **alle** Modellfelder aus) und speichert es komplett zurück. Danach steht
    `stock_picks` als Schlüssel **mit dem Wert None** im Beleg und wandert so in
    die AB. `item.setdefault("stock_picks", [])` lieferte dann None statt einer
    Liste — ein 500, und zwar **nachdem** der Bestand schon entnommen war.

    Der schlanke `_approve`-Weg (nur Status-Feld) trifft das nicht: dort fehlt
    der Schlüssel ganz und `setdefault` funktionierte.

    Seit AUDIT.md #4 laufen die beiden Schritte getrennt: das Zurückschreiben
    des ganzen Dokuments erzeugt weiterhin `stock_picks: None` — genau die
    Vorbedingung dieses Tests —, die Freigabe selbst geht über ihren eigenen
    Endpunkt, weil ein `PUT` den Status nicht mehr auf `approved` setzen darf.
    """
    quote_id = _create_quote(headers, scenario, [_stock_position(scenario)])

    # Schritt 1: ganzes Dokument laden und zurückschreiben (wie das UI).
    # Das ist der Auslöser: `stock_picks` steht danach als None im Beleg.
    full = _get_quote(headers, quote_id)
    r = requests.put(f"{BASE_URL}/api/sales-quotes/{quote_id}", json=full,
                     headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    # Schritt 2: Freigabe über den dafür vorgesehenen Weg.
    _approve(headers, quote_id)

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    confirmation_id = r.json()["confirmation_id"]
    scenario["bag"]["confirmations"].append(confirmation_id)

    # Genau die Konstellation festhalten, die den Absturz auslöste
    conf = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}",
                        headers=headers, timeout=TIMEOUT).json()
    item = conf["items"][0]
    assert "stock_picks" in item and item["stock_picks"] is None, (
        "Vorbedingung des Regressionstests fehlt: stock_picks muss als None vorliegen")

    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    pick_item = preview["items"][0]

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": pick_item["item_id"], "quantity": 4000}],
                            "transport_provider": None},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, f"Auslagern scheiterte: {r.status_code} {r.text}"
    assert r.json()["success"] is True, r.text
    assert r.json()["results"][0]["consumed_qty"] == 4000

    # Und die Entnahme ist auch wirklich am Beleg vermerkt
    after = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert after["picked_quantity"] == 4000
    assert after["open_quantity"] == 0

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


def test_auslagern_senkt_den_bestand_und_legt_eine_kundenposition_an(headers, scenario):
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item_id = preview["items"][0]["item_id"]

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item_id, "quantity": 4000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["success"] is True
    assert r.json()["results"][0]["consumed_qty"] == 4000

    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 6000

    # Position liegt jetzt beim Kunden und damit in der Pickliste
    packing = requests.get(f"{BASE_URL}/api/packing-items",
                           headers=headers, timeout=TIMEOUT).json()
    mine = [p for p in packing
            if p.get("order_confirmation_id") == confirmation_id]
    assert len(mine) == 1
    scenario["bag"]["packing_items"].append(mine[0]["id"])
    assert mine[0]["customer_id"] == scenario["customer"]["id"]
    assert mine[0]["status"] == "in_verpackung"
    assert mine[0]["quantity_production"] == 4000


def test_entnommene_position_traegt_sofort_den_belegbezug(headers, scenario):
    """Die neue Pickliste-Position trägt ihren Beleg-Bezug.

    Ohne Zuordnung ist eine bereits entnommene Menge in der Pickliste nicht mehr
    auffindbar, während die AB weiter „nichts ausgelagert" anzeigt — wer dann
    erneut klickt, entnimmt sie ein zweites Mal. Genau so entstanden am
    2026-08-17 fünf Positionen für eine Bestellung über 2.000 Stück.

    Hinweis: Der Test prüft das **Ergebnis**, nicht die Reihenfolge der Schreib-
    vorgänge — er läuft auch mit der früheren Reihenfolge grün. Dass der
    Beleg-Bezug inzwischen *vor* der Buchführung geschrieben wird, verkleinert
    nur das Fenster, in dem ein Fehler dazwischen Schaden anrichten kann; das
    ist über die API nicht beobachtbar.
    """
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item = preview["items"][0]

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item["item_id"], "quantity": 4000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200 and r.json()["success"] is True, r.text

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    meine = [p for p in packing if p.get("article_id") == scenario["article"]["id"]
             and p.get("customer_id") == scenario["customer"]["id"]]
    for p in meine:
        scenario["bag"]["packing_items"].append(p["id"])

    assert len(meine) == 1, "Genau eine Position beim Kunden erwartet"
    pos = meine[0]
    assert pos["order_confirmation_id"] == confirmation_id, "Beleg-Bezug fehlt"
    assert pos["confirmation_number"], "Belegnummer fehlt an der Position"
    assert pos["position_number"] == item["position_number"]

    # und die Buchführung steht ebenfalls schon am Beleg
    after = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert after["picked_quantity"] == 4000


def test_fehlschlag_reisst_die_buchung_der_vorherigen_position_nicht_mit(headers, scenario):
    """Ein Fehlschlag darf die Buchung der erfolgreichen Position nicht kosten.

    Zwei Lagerware-Positionen in einem Aufruf, das Lager reicht nur für die
    erste: die zweite scheitert. Die Entnahme der ersten muss trotzdem am Beleg
    stehen — sonst wäre die Ware weg und die AB wüsste nichts davon.

    Hinweis: Auch dieser Test lief mit der früheren, gesammelten Schreibweise
    grün — eine fachliche Ablehnung (`HTTPException`) wird ja abgefangen und
    beendet den Aufruf nicht. Er sichert die Zusicherung, nicht den Umbau.
    """
    confirmation_id = _confirmation_from(headers, scenario, [
        _stock_position(scenario, quantity=4000, position_number=1),
        _stock_position(scenario, quantity=4000, position_number=2),
    ])

    # Lager auf 4000 korrigieren, damit nur die erste Position bedient werden kann
    row = _stock_row(headers, scenario["article"]["id"])
    assert row["offen"] == 10000
    r = requests.post(f"{BASE_URL}/api/packing-items/lager-correct",
                      json={"packing_item_id": row["positions"][0]["id"], "quantity": 4000,
                            "note": "Testaufbau"},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()["items"]
    assert len(preview) == 2

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": preview[0]["item_id"], "quantity": 4000},
                                      {"item_id": preview[1]["item_id"], "quantity": 4000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ergebnisse = r.json()["results"]
    assert ergebnisse[0]["ok"] is True, ergebnisse
    assert ergebnisse[1]["ok"] is False, "Zweite Position kann nicht bedient werden"

    nach = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                        headers=headers, timeout=TIMEOUT).json()["items"]
    erste = next(i for i in nach if i["position_number"] == 1)
    zweite = next(i for i in nach if i["position_number"] == 2)
    assert erste["picked_quantity"] == 4000, "Buchung der erfolgreichen Position ging verloren"
    assert erste["open_quantity"] == 0
    assert zweite["picked_quantity"] == 0
    assert zweite["open_quantity"] == 4000

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("article_id") == scenario["article"]["id"]:
            scenario["bag"]["packing_items"].append(p["id"])


def test_teilmengen_sind_wiederholbar(headers, scenario):
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item_id = preview["items"][0]["item_id"]

    for qty in (1500, 2500):
        r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                          json={"picks": [{"item_id": item_id, "quantity": qty}]},
                          headers=headers, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        assert r.json()["results"][0]["consumed_qty"] == qty

    after = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert after["picked_quantity"] == 4000
    assert after["open_quantity"] == 0

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


def test_mehr_als_offen_wird_abgelehnt(headers, scenario):
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item_id = preview["items"][0]["item_id"]

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item_id, "quantity": 9000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["success"] is False
    assert "offen" in r.json()["results"][0]["message"]
    # Bestand unangetastet
    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 10000


def test_vollstaendig_ausgelagert_laesst_keine_weitere_entnahme_zu(headers, scenario):
    """Ist die bestellte Menge erreicht, darf nichts mehr rausgehen — auch
    nicht, wenn im Lager noch reichlich liegt."""
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item_id = preview["items"][0]["item_id"]

    # Die vollen 4000 der Position entnehmen (Lager hat 10000)
    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item_id, "quantity": 4000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200 and r.json()["success"] is True, r.text

    after = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert after["picked_quantity"] == 4000
    assert after["open_quantity"] == 0, "Nichts mehr offen — der Dialog blendet die Position aus"

    # Noch im Lager, trotzdem keine weitere Entnahme
    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 6000
    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item_id, "quantity": 1000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["success"] is False, "Eine übererfüllte Position darf nichts mehr ziehen"
    assert "offen" in r.json()["results"][0]["message"]
    # und der Bestand ist unangetastet geblieben
    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 6000

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


def test_summe_mehrerer_entnahmen_bleibt_bei_der_bestellmenge(headers, scenario):
    """Auch in Teilschritten darf nie mehr als die bestellte Menge rausgehen."""
    confirmation_id = _confirmation_from(headers, scenario, [_stock_position(scenario)])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item_id = preview["items"][0]["item_id"]

    for qty in (1000, 2000, 1000):          # zusammen exakt die bestellten 4000
        r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                          json={"picks": [{"item_id": item_id, "quantity": qty}]},
                          headers=headers, timeout=TIMEOUT)
        assert r.json()["success"] is True, r.text

    # Der vierte Schritt muss abgelehnt werden
    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item_id, "quantity": 1}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.json()["success"] is False, "Ein Stück über der Bestellmenge muss abgelehnt werden"

    final = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                         headers=headers, timeout=TIMEOUT).json()["items"][0]
    assert final["picked_quantity"] == 4000
    assert _stock_row(headers, scenario["article"]["id"])["offen"] == 6000

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


def test_unterdeckung_entnimmt_anteilig_statt_abzubrechen(headers, scenario):
    """„Warnen, nicht blockieren": die Differenz wird nachbestellt.

    Setzt seit Einführung der **Vorab-Lieferung** deren Kennzeichen voraus:
    ohne den Haken wartet die Position auf vollständige Lieferbarkeit, statt
    eine erzwungene Teilmenge rauszuschicken.
    """
    position = _stock_position(scenario, quantity=15000)
    position["advance_delivery"] = True
    confirmation_id = _confirmation_from(headers, scenario, [position])
    preview = requests.get(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/stock-items",
                           headers=headers, timeout=TIMEOUT).json()
    item = preview["items"][0]
    assert item["open_quantity"] == 15000
    assert item["available"] == 10000

    r = requests.post(f"{BASE_URL}/api/order-confirmations/{confirmation_id}/pick-stock",
                      json={"picks": [{"item_id": item["item_id"], "quantity": 15000}]},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    result = r.json()["results"][0]
    assert result["consumed_qty"] == 10000
    assert result["shortfall"] == 5000
    assert _stock_row(headers, scenario["article"]["id"])["stock_level"] == "empty"

    packing = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()
    for p in packing:
        if p.get("order_confirmation_id") == confirmation_id:
            scenario["bag"]["packing_items"].append(p["id"])


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
