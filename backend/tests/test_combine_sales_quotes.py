"""Sammelangebot: mehrere Angebote zu einem zusammenführen.

Das Gegenstück zu `POST /purchase-orders/combine`, mit einem entscheidenden
Unterschied: dort ist der gemeinsame Nenner der Lieferant (eine
Sammelbestellung darf bewusst die Ware mehrerer Kunden bündeln), hier ist es der
**Kunde** — ein Angebot geht an genau eine Adresse.

Geprüft werden die vier Entscheidungen hinter dem Endpunkt:

  * nur derselbe Kunde,
  * nur Entwurf und Versendet (freigegebene Angebote halten je Position die
    gewählte Staffelmenge fest),
  * eigene Angebots- **und** Projektnummer,
  * die Quellen fallen auf `merged` und zeigen auf den Sammelbeleg.

**Es wird nie `send-email` aufgerufen** — Resend verschickt mit gültigem Key
echte Mails. Aufgeräumt wird nur über die selbst gesammelten IDs.
"""
import os
import uuid

import pytest
import requests

from _testdaten import api_oder_direkt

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
    """Ein Produkt und zwei Kunden — plus Aufräumer.

    Die Kundennummern werden explizit gesetzt: eine gezogene `K-`-Nummer risse
    beim Löschen eine Lücke im Nummernkreis und ließe nachfolgende Tests an
    einem Duplicate-Key scheitern.
    """
    tag = uuid.uuid4().hex[:8]
    bag = {"quotes": [], "articles": [], "customers": []}

    def _cleanup():
        # Rueckwaerts: das Sammelangebot vor seinen Quellen - es gibt sie beim
        # Loeschen frei, vorher ist eine Quelle nicht loeschbar (§5.1c).
        for qid in reversed(bag["quotes"]):
            requests.delete(f"{BASE_URL}/api/sales-quotes/{qid}", headers=headers, timeout=TIMEOUT)
        for cid in bag["customers"]:
            requests.delete(f"{BASE_URL}/api/customers/{cid}", headers=headers, timeout=TIMEOUT)
        for aid in bag["articles"]:
            api_oder_direkt(requests.delete(f"{BASE_URL}/api/articles/{aid}", headers=headers, timeout=TIMEOUT), "articles", aid)

    request.addfinalizer(_cleanup)

    r = requests.post(f"{BASE_URL}/api/articles",
                      json={"name": f"ZZ-Test Sammelangebot {tag}", "variants": []},
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    article = r.json()["article"]
    bag["articles"].append(article["id"])

    kunden = []
    for nr in (1, 2):
        r = requests.post(f"{BASE_URL}/api/customers",
                          json={"company": f"ZZ-Test Kunde {nr} {tag}",
                                "customer_number": f"TMP-{tag}-{nr}",
                                "customer_type": "kunde",
                                "first_name": "Test", "last_name": f"Kunde{nr} {tag}"},
                          headers=headers, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        kunden.append(r.json())
        bag["customers"].append(r.json()["id"])

    return {"article": article, "customer": kunden[0], "customer2": kunden[1],
            "bag": bag, "tag": tag}


def _create_quote(scenario, headers, *, customer=None, quantity=5000, positions=1, notes=None):
    article = scenario["article"]
    customer = customer or scenario["customer"]
    items = [{
        "position_number": i + 1,
        "article_id": article["id"],
        "article_name": article["name"],
        "quantity": quantity + i * 1000,
        "price_per_1000": 50.0,
        "purchase_price_per_1000": 30.0,
        "width": 100, "length": 200,
        "staffed_prices": [{"quantity": quantity + i * 1000}],
    } for i in range(positions)]

    r = requests.post(f"{BASE_URL}/api/sales-quotes", json={
        "customer_id": customer["id"], "items": items, "notes": notes,
    }, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    created = r.json()
    scenario["bag"]["quotes"].append(created["quote_id"])
    return created


def _quote(quote_id, headers):
    r = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _combine(quote_ids, headers):
    return requests.post(f"{BASE_URL}/api/sales-quotes/combine",
                         json={"quote_ids": quote_ids}, headers=headers, timeout=TIMEOUT)


def test_zwei_angebote_werden_ein_sammelangebot(scenario, headers):
    """Der Normalfall: Positionen wandern durch, die Quellen fallen auf merged."""
    a = _create_quote(scenario, headers, quantity=5000, positions=2, notes="Bitte eilig")
    b = _create_quote(scenario, headers, quantity=9000, positions=1)

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    res = r.json()
    scenario["bag"]["quotes"].append(res["quote_id"])

    sammel = _quote(res["quote_id"], headers)
    assert sammel["status"] == "draft"
    assert sammel["approved"] is False
    assert len(sammel["items"]) == 3, "alle Positionen beider Angebote"

    # Fortlaufend neu nummeriert, Herkunft je Position erhalten.
    assert [i["position_number"] for i in sammel["items"]] == [1, 2, 3]
    herkunft = {i["source_quote_number"] for i in sammel["items"]}
    assert herkunft == {a["quote_number"], b["quote_number"]}
    aus_b = next(i for i in sammel["items"] if i["source_quote_number"] == b["quote_number"])
    assert aus_b["source_position_number"] == 1, "Nummer im Quellangebot"

    # Herkunft am Beleg …
    assert set(sammel["merged_from"]) == {a["quote_number"], b["quote_number"]}
    assert sammel["merged_into"] is None
    # … und die Quellen zeigen zurück.
    for quelle in (a, b):
        alt = _quote(quelle["quote_id"], headers)
        assert alt["status"] == "merged"
        assert alt["merged_into"] == res["quote_number"]

    # Die Notiz der Quelle bleibt, mit Herkunftsmarke.
    assert f"[{a['quote_number']}] Bitte eilig" in (sammel["notes"] or "")


def test_eigene_angebots_und_projektnummer(scenario, headers):
    """Das Sammelangebot ist ein eigener Vorgang, kein Anhängsel der Quelle."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    res = r.json()
    scenario["bag"]["quotes"].append(res["quote_id"])

    assert res["quote_number"] not in (a["quote_number"], b["quote_number"])
    assert res["project_number"] not in (a["project_number"], b["project_number"])
    # Die Projekte der Quellen bleiben unberührt.
    assert _quote(a["quote_id"], headers)["project_number"] == a["project_number"]


def test_positions_ids_werden_neu_vergeben(scenario, headers):
    """Zwei Belege dürfen nicht dieselben Positions-IDs tragen (§5.1b)."""
    a = _create_quote(scenario, headers, positions=2)
    b = _create_quote(scenario, headers)
    alte_ids = {i["id"] for i in _quote(a["quote_id"], headers)["items"]}
    alte_ids |= {i["id"] for i in _quote(b["quote_id"], headers)["items"]}

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    scenario["bag"]["quotes"].append(r.json()["quote_id"])

    neue_ids = {i["id"] for i in _quote(r.json()["quote_id"], headers)["items"]}
    assert neue_ids and not (neue_ids & alte_ids)


def test_verschiedene_kunden_werden_abgelehnt(scenario, headers):
    """Ein Angebot geht an genau eine Adresse."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers, customer=scenario["customer2"])

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 400, r.text
    assert "Kunden" in r.json().get("detail", "")
    # Nichts angefasst.
    assert _quote(a["quote_id"], headers)["status"] == "draft"


def test_freigegebenes_angebot_wird_abgelehnt(scenario, headers):
    """Die Freigabe hält je Position die gewählte Staffelmenge fest."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)

    # Freigabe ueber den eigenen Endpunkt - per PUT laesst sich der Status
    # seit AUDIT.md #4 nicht mehr direkt auf "approved" setzen.
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{a['quote_id']}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 400, r.text
    detail = r.json().get("detail", "")
    assert a["quote_number"] in detail


def test_versendetes_angebot_ist_erlaubt(scenario, headers):
    """„Versendet" heißt nur: der Kunde hat es gesehen — noch nichts zugesagt."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)
    r = requests.put(f"{BASE_URL}/api/sales-quotes/{a['quote_id']}",
                     json={"status": "sent"}, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    scenario["bag"]["quotes"].append(r.json()["quote_id"])


def test_bereits_zusammengefuehrtes_angebot_wird_abgelehnt(scenario, headers):
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)
    c = _create_quote(scenario, headers)

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    scenario["bag"]["quotes"].append(r.json()["quote_id"])

    # `a` steht jetzt auf merged — ein zweiter Griff darauf muss scheitern.
    r = _combine([a["quote_id"], c["quote_id"]], headers)
    assert r.status_code == 400, r.text


def test_ein_einzelnes_angebot_ist_keine_zusammenfuehrung(scenario, headers):
    a = _create_quote(scenario, headers)
    r = _combine([a["quote_id"]], headers)
    assert r.status_code == 400, r.text
    assert "Mindestens 2" in r.json().get("detail", "")


def test_unbekanntes_angebot_meldet_404(scenario, headers):
    a = _create_quote(scenario, headers)
    r = _combine([a["quote_id"], str(uuid.uuid4())], headers)
    assert r.status_code == 404, r.text
    assert _quote(a["quote_id"], headers)["status"] == "draft"


def test_summen_werden_neu_gerechnet(scenario, headers):
    """Der Sammelbeleg rechnet seine Summe selbst — nicht die der Quellen addiert."""
    a = _create_quote(scenario, headers, quantity=5000)
    b = _create_quote(scenario, headers, quantity=9000)
    summe_quellen = (_quote(a["quote_id"], headers)["total_amount"]
                     + _quote(b["quote_id"], headers)["total_amount"])

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    scenario["bag"]["quotes"].append(r.json()["quote_id"])

    sammel = _quote(r.json()["quote_id"], headers)
    assert sammel["total_amount"] == pytest.approx(summe_quellen, abs=0.02)
    assert sammel["subtotal"] > 0


def test_zusammengefuehrtes_angebot_laesst_sich_nicht_freigeben(scenario, headers):
    """Freigegeben wird der Sammelbeleg — sonst liefen beide Wege weiter."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    sammel_id = r.json()["quote_id"]
    scenario["bag"]["quotes"].append(sammel_id)

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{a['quote_id']}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    assert r.json()["detail"].startswith("Dieses Angebot wurde in")

    # Der Sammelbeleg dagegen schon.
    r = requests.post(f"{BASE_URL}/api/sales-quotes/{sammel_id}/approve",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _quote(sammel_id, headers)["approved"] is True


def test_zusammengefuehrtes_angebot_erzeugt_keine_ab(scenario, headers):
    """`convert-to-confirmation` prüft keinen Status — hier muss es abbrechen."""
    a = _create_quote(scenario, headers)
    b = _create_quote(scenario, headers)

    r = _combine([a["quote_id"], b["quote_id"]], headers)
    assert r.status_code == 200, r.text
    scenario["bag"]["quotes"].append(r.json()["quote_id"])

    r = requests.post(f"{BASE_URL}/api/sales-quotes/{a['quote_id']}/convert-to-confirmation",
                      headers=headers, timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    assert "zusammengeführt" in r.json()["detail"]
