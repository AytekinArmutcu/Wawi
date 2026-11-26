"""
Interessent wird Kunde, wenn eine Sammelbestellung mit seiner Position bestellt wird.

`PUT /purchase-orders/{id}` mit status "ordered" legt die AB an und stuft jeden
beteiligten Interessenten zum Kunden hoch - auch die, die nur ueber
`source_customer_id` an einer Position der Sammelbestellung haengen
(routes/purchase.py, "Auto-upgrade: Interessent -> Kunde").

Bis 2026-09-28 sah die Datei nur nach, was in der Datenbank lag
(BEST-2026-00004, "mindestens ein Interessent"), und uebersprang sonst fast
alles. Jetzt spielt sie den Ablauf selbst durch.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def ablauf():
    d = Testdaten(sitzung(), "TEST_Interessent_Sammel")
    lieferant = d.lieferant()
    interessent = d.interessent()
    kunde = d.kunde()

    def bestellung(fuer):
        angebot = d.angebot(kunde=fuer, positionen=[d.position(
            d.artikel(), purchase_price_per_1000=30.0,
            supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
        d.freigeben(angebot["id"])
        return d.bestellen(angebot["id"])

    quellen = [bestellung(interessent), bestellung(kunde)]
    r = d.s.post(f"{BASE_URL}/api/purchase-orders/combine", timeout=TIMEOUT,
                 json={"order_ids": [q["id"] for q in quellen]})
    assert r.status_code == 200, r.text
    sammel = r.json()
    d.merken(f"/api/purchase-orders/{sammel['id']}")
    vorher = d.lesen(f"/api/customers/{interessent['id']}")

    r = d.s.put(f"{BASE_URL}/api/purchase-orders/{sammel['id']}", json={"status": "ordered"},
                timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    yield {"d": d, "interessent": interessent, "kunde": kunde, "vorher": vorher,
           "sammel": sammel}
    d.aufraeumen()


def test_interessent_ist_vorher_interessent(ablauf):
    assert ablauf["vorher"]["customer_type"] == "interessent"
    assert ablauf["vorher"]["customer_number"].startswith("INT-")


def test_combined_order_items_have_source_fields(ablauf):
    items = ablauf["d"].lesen(f"/api/purchase-orders/{ablauf['sammel']['id']}")["items"]
    assert {i.get("source_customer_id") for i in items} == {ablauf["interessent"]["id"],
                                                             ablauf["kunde"]["id"]}
    assert all(i.get("source_order_number") and i.get("source_customer_name") for i in items)


def test_ordered_order_triggers_confirmation(ablauf):
    """"Bestellt" der Sammelbestellung legt die ABs an. Seit 2026-11-26 je
    Angebot dahinter eine (jeder Kunde seine, CLAUDE.md 5.5e), die
    Sammelbestellung steht in ``purchase_order_ids``; vorher eine AB mit
    ``purchase_order_id`` = Sammelbestellung ueber die Positionen aller."""
    d = ablauf["d"]
    r = d.s.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 2000}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    sid = ablauf["sammel"]["id"]
    abs_ = [ab for ab in r.json() if sid in (ab.get("purchase_order_ids") or [])]
    for ab in abs_:
        d.merken(f"/api/order-confirmations/{ab['id']}")
    assert {ab.get("customer_id") for ab in abs_} == {ablauf["interessent"]["id"],
                                                      ablauf["kunde"]["id"]}
    assert len(abs_) == 2


def test_verify_prospect_was_converted_via_combined_order(ablauf):
    """Der Interessent haengt nur ueber source_customer_id an der Sammelbestellung."""
    nachher = ablauf["d"].lesen(f"/api/customers/{ablauf['interessent']['id']}")
    assert nachher["customer_type"] == "kunde"
    assert nachher["customer_number"].startswith("K-")
    assert nachher["customer_number"] != ablauf["vorher"]["customer_number"]


def test_regulaerer_kunde_bleibt_unveraendert(ablauf):
    nachher = ablauf["d"].lesen(f"/api/customers/{ablauf['kunde']['id']}")
    assert nachher["customer_number"] == ablauf["kunde"]["customer_number"]


def test_edit_items_preserves_source_customer_id(ablauf):
    d = ablauf["d"]
    sammel = d.lesen(f"/api/purchase-orders/{ablauf['sammel']['id']}")
    items = sammel["items"]
    items[0]["notes"] = "TEST bearbeitet"
    r = d.s.put(f"{BASE_URL}/api/purchase-orders/{sammel['id']}", timeout=TIMEOUT,
                json={"status": sammel["status"], "items": items,
                      "total_amount": sammel["total_amount"]})
    assert r.status_code == 200, r.text
    gespeichert = d.lesen(f"/api/purchase-orders/{sammel['id']}")["items"]
    assert [i.get("source_customer_id") for i in gespeichert] == [i.get("source_customer_id") for i in items]
