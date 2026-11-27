"""
Freigabe einer Material-Alternative: eine Regel fuer die Preiszeile (2026-11-27).

Angebot mit vier Preiszeilen (Hauptmaterial und Alternative je 10.000 und
20.000 Stueck), freigegeben wird die **Alternative** mit 20.000 Stueck - so,
wie `ApprovalModal` es schickt: die Alternative wandert in die Hauptfelder der
Position, dazu ``selected_quantity`` (`PUT`), dann ``POST /approve``.

Bis 2026-11-27 (Nachstellung der Voruntersuchung):

* **Fall 1a** (LDPE 50 -> HDPE 30, VK 90 bzw. 70): Angebotssumme und
  gespeicherte AB-Summe 1.800 EUR statt 1.400 EUR, ``total_price`` der
  AB-Position 1.000 EUR (Basismenge x Basispreis); AB-PDF, Rechnung und
  Bestellung richtig.
* **Fall 1b** (LDPE 50 -> LDPE 30, VK 90 bzw. 75): alles falsch - Summe,
  AB-PDF und Rechnung zum Preis der 50-µ-Zeile, die Bestellung an deren
  Lieferanten zu deren EK.

Jetzt waehlen Summe, AB, Rechnung und Bestellung dieselbe Zeile
(`utils/preiszeilen.gewaehlte_zeile`). Kein ``send-email``.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Freigabe_Preiszeile")
    yield d
    d.aufraeumen()


def _zeile(mat, dicke, menge, vk, ek, lieferant, base=False):
    return {"label": f"{mat} {dicke} / {menge}", "material": mat, "material_thickness": dicke,
            "compound_materials": [], "quantity": menge, "is_base": base,
            "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
            "purchase_price_per_1000": ek, "delivery_time_min": 3, "delivery_time_max": 4,
            "selected_vk_per_1000": vk}


def _wie_approval_modal(item: dict, mat_idx: int, menge: int) -> dict:
    """Was `ApprovalModal.saveApproval` je Position schickt: die gewaehlte
    Material-Alternative in die Hauptfelder, dazu Menge und Indizes."""
    neu = dict(item)
    alt = item["material_alternatives"][mat_idx]
    for feld in ("material", "material_thickness", "material_look"):
        if feld in alt:
            neu[feld] = alt[feld]
    if isinstance(alt.get("compound_materials"), list):
        neu["compound_materials"] = alt["compound_materials"]
    neu.update({"approved": True, "selected_quantity": menge,
                "selected_material_alt": mat_idx, "selected_print_alt": -1})
    return neu


def _durchlaufen(daten, alternative: dict, zeilen_alternative: list) -> dict:
    """Angebot anlegen, die Alternative mit 20.000 freigeben, AB, Rechnungs-
    Vorbelegung und Bestellung erzeugen. Liefert alles, was geprueft wird."""
    from utils.pricing import invoice_position_price

    la, lb = daten.lieferant(), daten.lieferant()
    zeilen = [_zeile("ldpe", 50, 10000, 100.0, 70.0, la, base=True),
              _zeile("ldpe", 50, 20000, 90.0, 60.0, la),
              *[_zeile(*z, lb) for z in zeilen_alternative]]
    pos = daten.position(
        daten.artikel(), material="ldpe", material_thickness=50, quantity=10000,
        price_per_1000=100.0, staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
        material_alternatives=[alternative], cliche_costs=0,
        supplier_id=la["id"], supplier_name=la["name"], purchase_price_per_1000=70.0,
        variants=zeilen)
    angebot = daten.angebot(positionen=[pos])
    qid = angebot["id"]

    q = daten.lesen(f"/api/sales-quotes/{qid}")
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}",
                    json={"items": [_wie_approval_modal(q["items"][0], 0, 20000)]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{qid}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")

    ab = daten.auftragsbestaetigung(qid)
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    bestellung = daten.bestellen(qid)
    return {"lieferant_alt": lb, "angebot": angebot, "ab": ab, "ab_item": ab["items"][0],
            "ab_pdf": invoice_position_price(ab["items"][0]),
            "rechnung": (vorbelegung.get("items") or [{}])[0],
            "bestellung": bestellung["items"][0]}


@pytest.fixture(scope="module")
def fall_1a(daten):
    """Anderes Material: LDPE 50 -> HDPE 30 (VK 80 / 70, EK 50 / 40)."""
    return _durchlaufen(daten, {"material": "hdpe", "material_thickness": 30},
                        [("hdpe", 30, 10000, 80.0, 50.0), ("hdpe", 30, 20000, 70.0, 40.0)])


@pytest.fixture(scope="module")
def fall_1b(daten):
    """Gleiches Material, andere Staerke: LDPE 50 -> LDPE 30 (VK 85 / 75, EK 55 / 45)."""
    return _durchlaufen(daten, {"material": "ldpe", "material_thickness": 30},
                        [("ldpe", 30, 10000, 85.0, 55.0), ("ldpe", 30, 20000, 75.0, 45.0)])


# ---------------------------------------------------------------------------
# Fall 1a: anderes Material
# ---------------------------------------------------------------------------

def test_1a_angebotssumme(fall_1a):
    assert fall_1a["angebot"]["subtotal"] == pytest.approx(1400.0)        # vorher 1.800


def test_1a_gespeicherte_ab_summe(fall_1a):
    assert fall_1a["ab"]["subtotal"] == pytest.approx(1400.0)             # vorher 1.800


def test_1a_total_price_der_ab_position(fall_1a):
    """Die AB-Detailseite summiert beim Bearbeiten ``total_price``."""
    assert fall_1a["ab_item"]["quantity"] == 20000
    assert fall_1a["ab_item"]["total_price"] == pytest.approx(1400.0)     # vorher 1.000


def test_1a_ab_pdf_und_rechnung(fall_1a):
    assert fall_1a["ab_pdf"] == (70.0, 1400.0)
    rechnung = fall_1a["rechnung"]
    assert (rechnung.get("price_per_1000"), rechnung.get("total_price")) == (70.0, 1400.0)


def test_1a_bestellung(fall_1a):
    bp = fall_1a["bestellung"]
    assert (bp["material"], bp["material_thickness"], bp["quantity"]) == ("hdpe", 30, 20000)
    assert bp["supplier_id"] == fall_1a["lieferant_alt"]["id"]
    assert bp["purchase_price_per_1000"] == 40.0


# ---------------------------------------------------------------------------
# Fall 1b: gleiches Material, andere Staerke
# ---------------------------------------------------------------------------

def test_1b_angebotssumme(fall_1b):
    assert fall_1b["angebot"]["subtotal"] == pytest.approx(1500.0)        # vorher 1.800


def test_1b_gespeicherte_ab_summe(fall_1b):
    assert fall_1b["ab"]["subtotal"] == pytest.approx(1500.0)             # vorher 1.800


def test_1b_total_price_der_ab_position(fall_1b):
    assert fall_1b["ab_item"]["total_price"] == pytest.approx(1500.0)     # vorher 1.000


def test_1b_ab_pdf_und_rechnung(fall_1b):
    assert fall_1b["ab_pdf"] == (75.0, 1500.0)                            # vorher (90, 1.800)
    rechnung = fall_1b["rechnung"]
    assert (rechnung.get("price_per_1000"), rechnung.get("total_price")) == (75.0, 1500.0)


def test_1b_bestellung_an_den_lieferanten_der_staerke(fall_1b):
    bp = fall_1b["bestellung"]
    assert (bp["material"], bp["material_thickness"], bp["quantity"]) == ("ldpe", 30, 20000)
    assert bp["supplier_id"] == fall_1b["lieferant_alt"]["id"]            # vorher Lieferant A
    assert bp["purchase_price_per_1000"] == 45.0                          # vorher 60


# ---------------------------------------------------------------------------
# Altbestand: Druck-Alternative, Zeilen ohne Druck (Preis je Kombination, D)
# ---------------------------------------------------------------------------

def test_altangebot_druck_alternative_mit_zeilen_ohne_druck(daten):
    """Ein Angebot von vor 2026-11-27: Druck-Alternative, die Zeilen kennen
    nur Material und Menge (kein ``key_version``). Die Freigabe der
    Druck-Alternative geht wie bisher durch (`approve` prueft Altzeilen nicht
    auf die Kombination) und rechnet mit der Zeile von Material und Menge;
    die Klischeekosten folgen der Farbanzahl der Hauptfelder."""
    la = daten.lieferant()
    zeilen = [_zeile("ldpe", 50, 10000, 100.0, 70.0, la, base=True),
              _zeile("ldpe", 50, 20000, 90.0, 60.0, la)]
    pos = daten.position(
        daten.artikel(), material="ldpe", material_thickness=50, quantity=10000,
        print_sides="one_sided", color_count="1",
        print_alternatives=[{"print_sides": "two_sided", "color_count": "2"}],
        price_per_1000=100.0, staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
        cliche_costs=0, supplier_id=la["id"], supplier_name=la["name"],
        purchase_price_per_1000=70.0, variants=zeilen)
    qid = daten.angebot(positionen=[pos])["id"]
    q = daten.lesen(f"/api/sales-quotes/{qid}")
    assert all(not z.get("key_version") or z["key_version"] == 1 for z in q["items"][0]["variants"])
    item = dict(q["items"][0])
    item.update({"print_sides": "two_sided", "color_count": "2", "approved": True,
                 "selected_quantity": 20000, "selected_material_alt": -1, "selected_print_alt": 0})
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": [item]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{qid}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    angebot = daten.lesen(f"/api/sales-quotes/{qid}")
    assert angebot["subtotal"] == pytest.approx(1800.0)                  # 20.000 x 90
    ab = daten.auftragsbestaetigung(qid)
    assert ab["items"][0]["total_price"] == pytest.approx(1800.0)
    assert ab["items"][0]["color_count"] == "2"
