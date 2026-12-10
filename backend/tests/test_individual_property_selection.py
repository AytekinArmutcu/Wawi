"""
Einzelauswahl von Eigenschaften im Angebot.

Statt einer ganzen Alternativgruppe laesst sich je Eigenschaft waehlen, woher
der Wert kommt (`selected_<prop>` plus `selected_<prop>_source`: -1 = Original,
0.. = Index der Alternative). `convert-to-purchase-order` setzt die gewaehlten
Werte in die Bestellposition und entfernt Alternativen und Auswahl-Metadaten
(routes/helpers/bestellung_aus_angebot.py, `INDIVIDUELLE_EIGENSCHAFTEN`).

Bis 2026-09-28 hing die Datei an einem festen Angebot der Emergent-Sandbox und
pruefte dazu Felder, die mit dem Legacy-Cleanup entfallen sind
(`selected_bundling_type`, `selected_box_type`, `selected_roll_type`,
`selected_die_cut_type`, Verarbeitungs- und Verpackungsalternativen). Der
Umwandlungstest legte ein Angebot zusammen und schickte es nie ab. Jetzt:
eigene Daten, die heutigen Felder, und die Umwandlung wird wirklich geprueft.
"""
import pytest

from _testdaten import BASE_URL, TIMEOUT, Testdaten, sitzung


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Einzelauswahl")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def lieferant(daten):
    return daten.lieferant()


def _angebot_mit_alternativen(daten, lieferant) -> dict:
    position = daten.position(
        daten.artikel(),
        print_sides="two_sided", color_count="4", print_motif="foto",
        material="pe", material_thickness=50,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        purchase_price_per_1000=80.0,
        print_alternatives=[{"print_sides": "one_sided", "color_count": "2",
                             "print_motif": "logo"}],
        material_alternatives=[{"material": "pp", "material_thickness": 40}],
    )
    return daten.angebot(positionen=[position])


def _lesen(daten, quote_id) -> dict:
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _auswahl_speichern(daten, quote_id, **auswahl) -> dict:
    """Wie die Oberflaeche: das ganze Angebot zurueckschicken."""
    angebot = _lesen(daten, quote_id)
    angebot["items"][0].update(auswahl)
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{quote_id}", json=angebot, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return _lesen(daten, quote_id)["items"][0]


def test_angebot_fuehrt_die_auswahlfelder(daten, lieferant):
    item = _lesen(daten, _angebot_mit_alternativen(daten, lieferant)["id"])["items"][0]
    for feld in ("selected_print_sides", "selected_color_count", "selected_print_motif",
                 "selected_material", "selected_material_thickness"):
        assert feld in item, feld
    assert item["print_alternatives"] and item["material_alternatives"]


def test_auswahl_wird_gespeichert(daten, lieferant):
    quote_id = _angebot_mit_alternativen(daten, lieferant)["id"]
    item = _auswahl_speichern(daten, quote_id,
                              selected_print_sides="one_sided", selected_print_sides_source=0,
                              selected_color_count="2", selected_color_count_source=0)
    assert item["selected_print_sides"] == "one_sided"
    assert item["selected_print_sides_source"] == 0
    assert item["selected_color_count"] == "2"


def test_eigenschaften_aus_verschiedenen_quellen(daten, lieferant):
    """Druckseiten aus der Alternative, Material aus dem Original."""
    quote_id = _angebot_mit_alternativen(daten, lieferant)["id"]
    item = _auswahl_speichern(daten, quote_id,
                              selected_print_sides="one_sided", selected_print_sides_source=0,
                              selected_material="pe", selected_material_source=-1)
    assert (item["selected_print_sides"], item["selected_print_sides_source"]) == ("one_sided", 0)
    assert (item["selected_material"], item["selected_material_source"]) == ("pe", -1)


def test_bestellung_uebernimmt_die_auswahl(daten, lieferant):
    quote_id = _angebot_mit_alternativen(daten, lieferant)["id"]
    _auswahl_speichern(daten, quote_id, approved=True,
                       selected_print_sides="one_sided", selected_print_sides_source=0,
                       selected_color_count="2", selected_color_count_source=0,
                       selected_material="pp", selected_material_source=0,
                       selected_material_thickness=40, selected_material_thickness_source=0)
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    daten.merken(f"/api/purchase-orders/{order_id}")

    r = daten.s.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    pos = r.json()["items"][0]
    # Gewaehlt: Druck und Material aus der Alternative, Motiv bleibt Original.
    assert pos["print_sides"] == "one_sided"
    assert pos["color_count"] == "2"
    assert pos["print_motif"] == "foto"
    assert pos["material"] == "pp"
    assert pos["material_thickness"] == 40
    # Alternativen und Auswahl gehoeren nicht in die Bestellung.
    uebrig = [k for k in pos if k.startswith("selected_") or k.endswith("_alternatives")]
    assert not [k for k in uebrig if pos[k] not in (None, [], -1)], uebrig
