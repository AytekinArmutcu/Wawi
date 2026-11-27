"""
Preiszeile und Position: die Felder fuer „Preis je Kombination“ (CLAUDE.md 5.4,
Fundament 2026-11-27).

`ItemVariant` kennt seitdem `material_look`, `print_motif`, `is_offered`
(Vorgabe True), `key_version` (Vorgabe 1 = Altbestand, Optik und Druck Joker)
und eine Menge, die fehlen darf (`None` = „ohne Menge“). `QuoteItem` traegt
`offered_spec`, die urspruengliche Hauptauswahl vor der Freigabe.

Bis dahin verwarf das Modell `material_look` und `print_motif` an der Zeile,
und jedes `response_model` strippte, was es nicht kannte - ein GET -> PUT
verlor es dann endgueltig. Geprueft wird deshalb:

1. die Vorgaben und dass Unbekanntes weiter verworfen wird (Unit);
2. ein Durchlauf GET -> PUT -> GET von Angebot und Einkaufsanfrage, bei dem
   nichts davon verloren geht (Integration, braucht die laufende API).

Kein send-email.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from models.common import ItemVariant  # noqa: E402
from models.sales import QuoteItem  # noqa: E402


# ---------------------------------------------------------------------------
# Unit
# ---------------------------------------------------------------------------

def test_vorgaben():
    zeile = ItemVariant().model_dump()
    assert zeile["quantity"] is None
    assert zeile["is_offered"] is True
    assert zeile["key_version"] == 1
    assert zeile["material_look"] is None and zeile["print_motif"] is None


def test_altzeile_bleibt_wie_sie_ist():
    """Eine gespeicherte Altzeile: Menge bleibt, Joker und angeboten."""
    zeile = ItemVariant(material="pe", material_thickness=50, quantity=20000).model_dump()
    assert zeile["quantity"] == 20000
    assert (zeile["key_version"], zeile["is_offered"]) == (1, True)


def test_neue_felder_und_ohne_menge():
    zeile = ItemVariant(material="pe", material_look="matt", print_sides="two_sided",
                        color_count="4", print_motif="Logo", quantity=None,
                        is_offered=False, key_version=2).model_dump()
    assert zeile["material_look"] == "matt" and zeile["print_motif"] == "Logo"
    assert zeile["quantity"] is None
    assert zeile["is_offered"] is False and zeile["key_version"] == 2


def test_unbekanntes_feld_wird_weiter_verworfen():
    assert "foo" not in ItemVariant(foo="bar").model_dump()


def test_offered_spec_an_der_angebotsposition():
    spez = {"material": "ldpe", "material_thickness": 50, "material_look": None,
            "compound_materials": [], "print_sides": "one_sided", "color_count": "2",
            "print_motif": None}
    item = QuoteItem(position_number=1, article_id="a", article_name="A", quantity=1,
                     unit_price=0, total_price=0, offered_spec=spez).model_dump()
    assert item["offered_spec"] == spez
    assert QuoteItem(position_number=1, article_id="a", article_name="A", quantity=1,
                     unit_price=0, total_price=0).model_dump()["offered_spec"] is None


# ---------------------------------------------------------------------------
# Integration: GET -> PUT -> GET
# ---------------------------------------------------------------------------

NEUE_FELDER = ("material_look", "print_motif", "print_sides", "color_count",
               "is_offered", "key_version", "quantity")

OFFERED_SPEC = {"material": "ldpe", "material_thickness": 50.0, "material_look": "transparent",
                "compound_materials": [], "print_sides": "one_sided", "color_count": "2",
                "print_motif": "Logo A"}


def _zeilen():
    return [
        {"material": "pe", "material_thickness": 50, "quantity": 10000, "is_base": True,
         "selected_vk_per_1000": 120.0},
        {"material": "pe", "material_thickness": 50, "material_look": "matt",
         "print_sides": "two_sided", "color_count": "4", "print_motif": "Logo B",
         "quantity": None, "is_offered": False, "key_version": 2, "selected_vk_per_1000": 130.0,
         "foo": "verworfen"},
        {"material": "pe", "material_thickness": 50, "material_look": "matt",
         "print_sides": "none", "color_count": "0", "quantity": 20000, "key_version": 2,
         "selected_vk_per_1000": 110.0},
    ]


def _pruefe_zeilen(zeilen):
    assert len(zeilen) == 3
    alt, aus, voll = zeilen
    assert (alt["quantity"], alt["key_version"], alt["is_offered"]) == (10000, 1, True)
    assert alt["material_look"] is None and alt["print_motif"] is None
    assert aus["material_look"] == "matt" and aus["print_motif"] == "Logo B"
    assert (aus["print_sides"], aus["color_count"]) == ("two_sided", "4")
    assert aus["quantity"] is None and aus["is_offered"] is False and aus["key_version"] == 2
    assert "foo" not in aus
    assert (voll["quantity"], voll["key_version"], voll["print_sides"]) == (20000, 2, "none")


@pytest.fixture(scope="module")
def daten():
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_PreiszeileModell")
    yield d
    d.aufraeumen()


def _put(daten, pfad, rumpf):
    from _testdaten import BASE_URL, TIMEOUT
    r = daten.s.put(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:500]


def test_angebot_get_put_get(daten):
    pos = daten.position(daten.artikel(), quantity=10000,
                         staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
                         variants=_zeilen())
    angebot = daten.angebot(positionen=[pos])
    pfad = f"/api/sales-quotes/{angebot['id']}"

    erst = daten.lesen(pfad)
    _pruefe_zeilen(erst["items"][0]["variants"])
    assert erst["items"][0]["offered_spec"] is None

    # offered_spec kommt (spaeter) ueber die Freigabe per PUT an die Position
    erst["items"][0]["offered_spec"] = OFFERED_SPEC
    _put(daten, pfad, erst)
    zweit = daten.lesen(pfad)
    _pruefe_zeilen(zweit["items"][0]["variants"])
    assert zweit["items"][0]["offered_spec"] == OFFERED_SPEC

    # Unveraendert zurueck: nichts geht verloren, nichts kommt dazu
    _put(daten, pfad, zweit)
    dritt = daten.lesen(pfad)
    assert dritt["items"][0]["variants"] == zweit["items"][0]["variants"]
    assert dritt["items"][0]["offered_spec"] == OFFERED_SPEC
    assert [v["id"] for v in dritt["items"][0]["variants"]] == \
        [v["id"] for v in erst["items"][0]["variants"]]


def test_einkaufsanfrage_get_put_get(daten):
    pos = daten.position(daten.artikel(), quantity=10000,
                         staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
                         variants=_zeilen())
    ea = daten.einkaufsanfrage(positionen=[pos])
    pfad = f"/api/purchase-inquiries/{ea['id']}"

    erst = daten.lesen(pfad)
    _pruefe_zeilen(erst["items"][0]["variants"])
    _put(daten, pfad, erst)
    zweit = daten.lesen(pfad)
    _pruefe_zeilen(zweit["items"][0]["variants"])
    assert zweit["items"][0]["variants"] == erst["items"][0]["variants"]


def test_einkaufsanfrage_put_mit_neuen_feldern(daten):
    """Die Maske (Schritt B) schickt die Felder per PUT - der Server nimmt
    sie an (`filter_update`/`validiere_gegen` lassen sie durch)."""
    ea = daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), quantity=10000)])
    pfad = f"/api/purchase-inquiries/{ea['id']}"
    erst = daten.lesen(pfad)
    erst["items"][0]["variants"] = _zeilen()
    _put(daten, pfad, erst)
    _pruefe_zeilen(daten.lesen(pfad)["items"][0]["variants"])
