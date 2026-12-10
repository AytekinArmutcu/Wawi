"""
Angebot -> Bestellung in benannten Schritten (`routes/helpers/bestellung_aus_angebot`,
2026-12-10).

`convert-to-purchase-order` war mit rund 390 Zeilen die laengste Funktion des
Systems. Seit dem Umbau steht der Endpunkt als Abfolge von Schritten da; der
Umbau hat kein Verhalten geaendert. Hier steht, was die reinen Schritte
zusagen - und ein Sucher, der die Reihenfolge haelt: **die Belegnummer erst
nach allem, was ablehnen kann** (CLAUDE.md 5.3, AUDIT.md #122).
`test_nummer_nach_pruefung.py` sieht nur, was direkt im Endpunkt steht; die
Absagen stehen jetzt in den Schritten.
"""
import ast
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

os.environ.setdefault("JWT_SECRET", "nur-fuer-den-testimport-0123456789abcdef")

from routes.helpers.bestellung_aus_angebot import (  # noqa: E402
    INDIVIDUELLE_EIGENSCHAFTEN, KEIN_LIEFERANT, antwort_bauen,
    assert_etwas_zu_bestellen, bestellposition, bestellungen_bauen, durchnummerieren,
    freigegebene_positionen, lager_deckung, nach_lieferant_gruppieren,
    positionen_aufbereiten, wunsch_kw,
)
from utils.pricing import bestellsumme  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent

POSITION = {
    "id": "angebot-pos-1", "position_number": 1,
    "article_id": "art-1", "article_name": "Flachbeutel", "variant_id": "var-1",
    "material": "pe", "material_thickness": 50, "print_sides": "one_sided",
    "color_count": "2", "width": 100, "length": 200,
    "quantity": 10000, "price_per_1000": 120.0, "purchase_price_per_1000": 80.0,
    "supplier_id": "lief-1", "supplier_name": "Lieferant Eins",
    "approved": True,
}


def _position(**felder):
    p = dict(POSITION)
    p.update(felder)
    return p


def _varianten():
    """Wie `Testdaten.varianten`: je Staffel EK, VK, Lieferant und Lieferzeit."""
    return [{
        "label": f"Staffel {menge}", "quantity": menge, "is_base": i == 0,
        "material": "pe", "material_thickness": 50,
        "supplier_id": lieferant, "supplier_name": f"Name {lieferant}",
        "purchase_price_per_1000": ek, "delivery_time_min": 3 + i, "delivery_time_max": 4 + i,
        "selected_vk_per_1000": round(ek * 1.3, 2),
        "price_calculation": {"result": {"preise": [{"k": "VK", "v": round(ek * 1.3, 2)}]}},
    } for i, (menge, ek, lieferant) in enumerate(
        [(10000, 90.0, "lief-1"), (25000, 80.0, "lief-2"), (50000, 70.0, "lief-1")])]


# ---------------------------------------------------------------------------
# Schritt 1 und 2
# ---------------------------------------------------------------------------

def test_freigegebene_positionen_lassen_nur_ausdruecklich_abgewaehlte_weg():
    quote = {"items": [_position(position_number=1), _position(position_number=2, approved=False),
                       _position(position_number=3, approved=None)]}
    assert [p["position_number"] for p in freigegebene_positionen(quote)] == [1, 3]


def test_freigegebene_positionen_fallen_auf_die_alten_positions_zurueck():
    assert freigegebene_positionen({"items": [], "positions": [{"position_number": 7}]}) \
        == [{"position_number": 7}]
    assert freigegebene_positionen({}) == []


def test_lager_deckung_voll_teilweise_und_ein_bestand_nur_einmal():
    lagerware = [
        _position(position_number=1, is_stock_item=True, variant_id="v", quantity=3000),
        _position(position_number=2, is_stock_item=True, variant_id="v", quantity=4000),
        _position(position_number=3, is_stock_item=True, variant_id="", quantity=1000,
                  supplier_id=None),
    ]
    meldung, fehlmengen = lager_deckung(lagerware, {("art-1", "v"): 5000, ("art-1", None): 1000})
    assert meldung == [
        {"position_number": 1, "article_name": "Flachbeutel", "quantity": 3000,
         "from_stock": 3000, "shortfall": 0},
        {"position_number": 2, "article_name": "Flachbeutel", "quantity": 4000,
         "from_stock": 2000, "shortfall": 2000},
        {"position_number": 3, "article_name": "Flachbeutel", "quantity": 1000,
         "from_stock": 1000, "shortfall": 0},
    ]
    # Die Fehlmenge ist eine Kopie mit der Positionsnummer des Angebots.
    assert len(fehlmengen) == 1
    assert fehlmengen[0]["position_number"] == 2
    assert fehlmengen[0]["quantity"] == 2000 and fehlmengen[0]["is_stock_shortfall"] is True
    assert lagerware[1]["quantity"] == 4000 and "is_stock_shortfall" not in lagerware[1]


def test_lager_deckung_rechnet_mit_der_freigegebenen_menge_und_ohne_bestand():
    lagerware = [_position(is_stock_item=True, quantity=1000, selected_quantity=25000)]
    meldung, fehlmengen = lager_deckung(lagerware, {})
    assert meldung[0]["quantity"] == 25000 and meldung[0]["from_stock"] == 0
    assert fehlmengen[0]["quantity"] == 25000
    # Ein negativer Bestand deckt nichts.
    meldung, _ = lager_deckung(lagerware, {("art-1", "var-1"): -5})
    assert meldung[0]["from_stock"] == 0


def test_nichts_zu_bestellen_wird_abgelehnt():
    assert_etwas_zu_bestellen([_position()], [])
    assert_etwas_zu_bestellen([_position()], [{"shortfall": 0}])
    with pytest.raises(HTTPException) as fehler:
        assert_etwas_zu_bestellen([], [])
    assert fehler.value.status_code == 400
    assert fehler.value.detail == "Keine freigegebenen Positionen vorhanden"
    with pytest.raises(HTTPException) as fehler:
        assert_etwas_zu_bestellen([], [{"shortfall": 0}])
    assert fehler.value.status_code == 400
    assert fehler.value.detail.startswith("Dieses Angebot besteht nur aus Lagerware")


# ---------------------------------------------------------------------------
# Schritt 3: die Position
# ---------------------------------------------------------------------------

def test_einzelwerte_kommen_in_die_position_und_die_auswahl_geht_raus():
    item = _position(
        selected_material="ldpe", selected_material_source=0,
        selected_color_count="4", selected_color_count_source=1,
        selected_material_look=None,
        material_alternatives=[{"material": "pp"}], print_alternatives=[],
        selected_material_alt=0, selected_print_alt=None,
        selected_bundling_type="alt", rpt_alternatives=[1],
        offered_spec={"material": "pe"},
        variants=[], staffed_prices=[{"quantity": 10000}])
    position, _ = bestellposition(item)
    assert position["material"] == "ldpe" and position["color_count"] == "4"
    # `selected_material_look` ist None - das Original bleibt.
    assert "material_look" not in position
    for weg in ("approved", "offered_spec", "variants", "staffed_prices",
                "material_alternatives", "print_alternatives", "rpt_alternatives"):
        assert weg not in position, weg
    assert not [k for k in position if k.startswith("selected_")]
    # Eine neue ID; die Angebotsposition bleibt unberuehrt.
    assert position["id"] != item["id"]
    assert item["material"] == "pe" and "selected_material" in item


def test_ohne_einzelauswahl_gilt_die_gewaehlte_alternative():
    item = _position(
        material_alternatives=[{"material": "pp", "material_thickness": 40},
                               {"material": "ldpe", "material_thickness": 60,
                                "material_look": "matt"}],
        selected_material_alt=1,
        print_alternatives=[{"print_sides": "two_sided", "color_count": None,
                             "print_motif": "logo"}],
        selected_print_alt=0)
    position, _ = bestellposition(item)
    assert (position["material"], position["material_thickness"]) == ("ldpe", 60)
    assert position["material_look"] == "matt"
    assert position["print_sides"] == "two_sided" and position["print_motif"] == "logo"
    assert position["color_count"] == "2"     # None in der Alternative: das Original


def test_eine_einzelauswahl_der_gruppe_schaltet_die_alternative_ab():
    item = _position(material_alternatives=[{"material": "pp"}], selected_material_alt=0,
                     selected_material_thickness=None,
                     print_alternatives=[{"print_sides": "two_sided"}], selected_print_alt=5)
    position, _ = bestellposition(item)
    # `selected_material_thickness` steht (wenn auch None) - keine Alternative.
    assert position["material"] == "pe"
    # Index ausserhalb der Liste: nichts.
    assert position["print_sides"] == "one_sided"


def test_menge_ohne_varianten_ist_die_freigegebene():
    position, _ = bestellposition(_position(selected_quantity=25000))
    assert position["quantity"] == 25000
    assert position["total_price"] == 2000.0      # 25.000 x 80 EK je 1.000
    assert position["supplier_id"] == "lief-1"


def test_mit_varianten_kommt_die_freigegebene_zeile_in_die_position():
    position, _ = bestellposition(_position(variants=_varianten(), selected_quantity=25000))
    assert position["quantity"] == 25000
    assert (position["supplier_id"], position["supplier_name"]) == ("lief-2", "Name lief-2")
    assert position["purchase_price_per_1000"] == 80.0
    assert position["price_per_1000"] == 104.0
    assert (position["delivery_time_min"], position["delivery_time_max"]) == (4, 5)
    assert position["price_calculation"]["result"]["preise"][0]["v"] == 104.0
    assert position["total_price"] == 2000.0
    assert "variants" not in position


def test_eine_unlesbare_staffelmenge_waehlt_keine_zeile():
    position, _ = bestellposition(_position(variants=_varianten(), selected_quantity="viel"))
    assert position["supplier_id"] == "lief-1" and position["purchase_price_per_1000"] == 80.0


def test_der_positionsbetrag_ist_nie_der_vk():
    position, _ = bestellposition(_position(purchase_price_per_1000=None, total_price=1200.0))
    assert position["total_price"] == 0.0


@pytest.mark.parametrize("felder,klischee,pruefen", [
    ({"cliche_costs": 100.0, "cliche_costs_original": 80.0}, 80.0, False),
    ({"cliche_costs": 100.0}, None, True),
    ({"cliche_costs": 0, "cliche_ek_pruefen": True}, 0, False),
])
def test_klischee_mit_dem_einkauf(felder, klischee, pruefen):
    position, _ = bestellposition(_position(**felder))
    assert position["cliche_costs"] == klischee
    assert position.get("cliche_ek_pruefen", False) is pruefen
    if not pruefen:
        assert "cliche_ek_pruefen" not in position


def test_umverknuepfen_nur_bei_geaenderter_spezifikation_mit_produkt():
    assert bestellposition(_position())[1] is False
    assert bestellposition(_position(selected_material="ldpe"))[1] is True
    # Lagerware nie, eine Position ohne Produkt auch nicht.
    assert bestellposition(_position(selected_material="ldpe", is_stock_item=True))[1] is False
    assert bestellposition(_position(selected_material="ldpe", article_id="unknown"))[1] is False


def test_positionen_aufbereiten_gibt_dieselben_objekte_zum_umverknuepfen():
    positionen, umverknuepfen = positionen_aufbereiten(
        [_position(position_number=1), _position(position_number=2, selected_material="ldpe")])
    assert [p["position_number"] for p in positionen] == [1, 2]
    assert len(umverknuepfen) == 1 and umverknuepfen[0] is positionen[1]


def test_individuelle_eigenschaften():
    assert INDIVIDUELLE_EIGENSCHAFTEN == ('material', 'material_thickness', 'material_look',
                                          'print_sides', 'color_count', 'print_motif')


# ---------------------------------------------------------------------------
# Schritt 4 und 5
# ---------------------------------------------------------------------------

def test_durchnummerieren_in_der_reihenfolge_des_angebots():
    positionen = [{"position_number": 3}, {"position_number": 1}, {"position_number": None},
                  {"position_number": 2}]
    ergebnis = durchnummerieren(positionen)
    assert ergebnis is positionen
    assert [(p["position_number"], p["quote_position_number"]) for p in positionen] == [
        (1, None), (2, 1), (3, 2), (4, 3)]


def test_wunsch_kw_aus_dem_laufzettel():
    assert wunsch_kw(None) == (None, None)
    assert wunsch_kw({"calendar_week_request": None}) == (None, None)
    assert wunsch_kw({"calendar_week_request": 12}) == (12, datetime.now(timezone.utc).year)


# ---------------------------------------------------------------------------
# Schritt 6: Bestellungen
# ---------------------------------------------------------------------------

QUOTE = {"id": "q1", "quote_number": "ANG-2026-00001", "project_number": "PRJ-2026-00001",
         "customer_id": "k1", "customer_name": "Kunde GmbH", "notes": "Bitte palettieren",
         "internal_notes": "intern"}

FELDFOLGE = ["id", "order_number", "project_number", "parent_order_number", "sales_quote_id",
             "quote_id", "quote_number", "customer_id", "customer_name", "supplier_id",
             "supplier_name", "items", "total_amount", "notes", "internal_notes", "status",
             "shipping_date", "delivery_date", "delivery_week", "delivery_year",
             "shipping_date_auto", "delivery_date_auto", "created_at", "created_by"]


def _bauen(positionen, herkunft=None, wunsch=(None, None)):
    return bestellungen_bauen(
        quote=QUOTE, quote_id="q1", positionen=positionen, order_number="BEST-2026-00042",
        multiplikatoren={"2": 3}, wunsch=wunsch,
        jetzt=datetime(2026, 12, 10, tzinfo=timezone.utc), angelegt_von="nutzer-1",
        herkunft=herkunft or {})


def test_gruppen_je_lieferant_in_der_reihenfolge_des_ersten_auftretens():
    gruppen = nach_lieferant_gruppieren([
        {"n": 1, "supplier_id": "b"}, {"n": 2, "supplier_id": None}, {"n": 3, "supplier_id": "a"},
        {"n": 4, "supplier_id": "b"}, {"n": 5, "supplier_id": ""}, {"n": 6}])
    assert list(gruppen) == ["b", KEIN_LIEFERANT, "a"]
    assert [i["n"] for i in gruppen[KEIN_LIEFERANT]] == [2, 5, 6]


def test_ein_lieferant_eine_bestellung_mit_der_basisnummer():
    positionen = [{"position_number": 1, "supplier_id": "l1", "supplier_name": "L1",
                   "total_price": 800.0, "cliche_costs": 10, "color_count": "2"},
                  {"position_number": 2, "supplier_id": "l1", "total_price": 200.0}]
    [bestellung] = _bauen(positionen, wunsch=(12, 2027))
    assert list(bestellung) == FELDFOLGE
    assert bestellung["order_number"] == "BEST-2026-00042"
    assert bestellung["parent_order_number"] is None
    assert (bestellung["supplier_id"], bestellung["supplier_name"]) == ("l1", "L1")
    assert bestellung["items"] is positionen
    assert bestellung["total_amount"] == bestellsumme(positionen, {"2": 3}) == 1030.0
    assert (bestellung["sales_quote_id"], bestellung["quote_id"]) == ("q1", "q1")
    assert bestellung["status"] == "draft" and bestellung["created_by"] == "nutzer-1"
    assert bestellung["internal_notes"] == "Aus Angebot: intern"
    assert bestellung["notes"] == "Bitte palettieren"
    assert bestellung["project_number"] == "PRJ-2026-00001"
    # Ohne Lieferzeit: Termine leer, KW aus dem Laufzettel.
    assert (bestellung["delivery_week"], bestellung["delivery_year"]) == (12, 2027)
    assert bestellung["shipping_date"] is None
    # `created_at` ist ein Datum, kein Text (AUDIT.md #88) - `test_beleg_datum`
    # sieht es hier nicht mehr, weil der Endpunkt nur noch speichert.
    assert isinstance(bestellung["created_at"], datetime)
    assert bestellung["created_at"].tzinfo is not None


def test_ohne_lieferant_eine_bestellung_ohne_lieferant():
    [bestellung] = _bauen([{"position_number": 1, "supplier_id": ""}])
    assert bestellung["supplier_id"] == "" and bestellung["supplier_name"] is None


def test_mehrere_lieferanten_unternummern_und_eigene_summen():
    positionen = [{"position_number": 1, "supplier_id": "l1", "supplier_name": "L1",
                   "total_price": 100.0},
                  {"position_number": 2, "total_price": 50.0},
                  {"position_number": 3, "supplier_id": "l1", "total_price": 25.0}]
    herkunft = {"copied_from_quote_id": "q0", "copied_from_quote_number": "ANG-0",
                "vorherige_bestellungen": ["BEST-1"]}
    eins, zwei = _bauen(positionen, herkunft=herkunft)
    assert (eins["order_number"], zwei["order_number"]) == ("BEST-2026-00042-1",
                                                            "BEST-2026-00042-2")
    assert eins["parent_order_number"] == zwei["parent_order_number"] == "BEST-2026-00042"
    assert [p["position_number"] for p in eins["items"]] == [1, 3]
    assert (eins["supplier_id"], zwei["supplier_id"], zwei["supplier_name"]) == ("l1", None, None)
    assert (eins["total_amount"], zwei["total_amount"]) == (125.0, 50.0)
    assert eins["id"] != zwei["id"]
    # Die Herkunft einer Kopie steht hinten an jeder Bestellung.
    assert list(eins)[-3:] == list(herkunft)
    assert zwei["vorherige_bestellungen"] == ["BEST-1"]


# ---------------------------------------------------------------------------
# Schritt 7: Antwort
# ---------------------------------------------------------------------------

def test_antwort_einer_bestellung_ohne_zusaetze():
    antwort = antwort_bauen([{"id": "b1", "order_number": "BEST-1", "supplier_name": "L",
                              "items": [{"position_number": 1}]}], "BEST-1", [])
    assert antwort == {"message": "Quote converted to purchase order", "order_id": "b1",
                       "order_number": "BEST-1"}


def test_antwort_mehrerer_bestellungen():
    antwort = antwort_bauen([
        {"id": "b1", "order_number": "BEST-1-1", "supplier_name": "L", "items": []},
        {"id": "b2", "order_number": "BEST-1-2", "supplier_name": None, "items": []},
    ], "BEST-1", [])
    assert antwort == {"message": "2 Bestellungen erstellt", "order_number": "BEST-1", "orders": [
        {"order_id": "b1", "order_number": "BEST-1-1", "supplier_name": "L"},
        {"order_id": "b2", "order_number": "BEST-1-2", "supplier_name": "Ohne Lieferant"}]}


def test_antwort_meldet_lagerware_und_offenen_klischee_einkauf():
    meldung = [{"from_stock": 3000, "shortfall": 0}, {"from_stock": 2000, "shortfall": 2000}]
    antwort = antwort_bauen([{"id": "b1", "order_number": "BEST-1", "items": [
        {"position_number": 1, "article_name": "A"},
        {"position_number": 2, "article_name": "B", "cliche_ek_pruefen": True}]}],
        "BEST-1", meldung)
    assert antwort["skipped_stock_items"] is meldung
    assert antwort["message"] == (
        "Quote converted to purchase order · Lagerware: 5000 Stk. aus dem Bestand "
        "(über die Auftragsbestätigung auslagern), 2000 Stk. fehlten und wurden mitbestellt")
    assert antwort["cliche_ek_offen"] == [
        {"order_number": "BEST-1", "position_number": 2, "article_name": "B"}]
    # Ohne Fehlmenge ohne den zweiten Teil.
    antwort = antwort_bauen([{"id": "b1", "order_number": "BEST-1", "items": []}], "BEST-1",
                            [{"from_stock": 10, "shortfall": 0}])
    assert antwort["message"].endswith("(über die Auftragsbestätigung auslagern)")
    assert "cliche_ek_offen" not in antwort


# ---------------------------------------------------------------------------
# Sucher: die Belegnummer erst nach allem, was ablehnen kann
# ---------------------------------------------------------------------------

#: Absagen, die eine Nummer nicht verbrauchen duerfen (wie
#: `test_nummer_nach_pruefung.PRUEFSTATUS`; 409 ist ein verlorener Wettlauf).
PRUEFSTATUS = {400, 404, 422}


def _definitionen() -> dict:
    """Alle Funktionen unter routes/, utils/ und services/ nach Namen."""
    index = {}
    for ordner in ("routes", "utils", "services"):
        for datei in sorted((BACKEND / ordner).rglob("*.py")):
            for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
                if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    index.setdefault(knoten.name, []).append(knoten)
    return index


def _absage_status(knoten) -> set:
    """Statuscodes der `raise HTTPException(...)` direkt in `knoten`."""
    gefunden = set()
    for k in ast.walk(knoten):
        if not (isinstance(k, ast.Raise) and isinstance(k.exc, ast.Call)
                and isinstance(k.exc.func, ast.Name) and k.exc.func.id == "HTTPException"):
            continue
        werte = [kw.value for kw in k.exc.keywords if kw.arg == "status_code"] + k.exc.args[:1]
        for wert in werte:
            gefunden.add(wert.value if isinstance(wert, ast.Constant) else "unbekannt")
    return gefunden


def _gerufene_namen(knoten) -> list:
    return [(k.lineno, k.func.id) for k in ast.walk(knoten)
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Name)]


def _kann_ablehnen(name: str, index: dict, gesehen=None) -> bool:
    """Lehnt eine Funktion dieses Namens - selbst oder ueber eine gerufene -
    mit 400/404/422 (oder einem nicht ablesbaren Status) ab? Konservativ:
    gibt es den Namen mehrfach, zaehlt jede Fassung."""
    gesehen = set() if gesehen is None else gesehen
    if name in gesehen:
        return False
    gesehen.add(name)
    for definition in index.get(name, []):
        if _absage_status(definition) & (PRUEFSTATUS | {"unbekannt"}):
            return True
        if any(_kann_ablehnen(n, index, gesehen) for _z, n in _gerufene_namen(definition)):
            return True
    return False


def _endpunkt():
    baum = ast.parse((BACKEND / "routes" / "sales.py").read_text(encoding="utf-8"))
    return next(k for k in ast.walk(baum) if isinstance(k, ast.AsyncFunctionDef)
                and k.name == "convert_quote_to_purchase_order")


def test_die_nummer_kommt_nach_dem_letzten_schritt_der_ablehnen_kann():
    index = _definitionen()
    endpunkt = _endpunkt()
    aufrufe = _gerufene_namen(endpunkt)
    nummer = [z for z, n in aufrufe if n == "generate_purchase_order_number"]
    assert len(nummer) == 1, "der Endpunkt zieht die Belegnummer selbst, genau einmal"
    nummer = nummer[0]

    ablehnend = sorted({(z, n) for z, n in aufrufe
                        if n != "generate_purchase_order_number" and _kann_ablehnen(n, index)})
    # Selbsttest: der Sucher sieht die Pruefschritte ueberhaupt.
    assert {"angebot_zum_bestellen", "assert_etwas_zu_bestellen"} <= {n for _z, n in ablehnend}
    danach = [f"{n} (Zeile {z})" for z, n in ablehnend if z > nummer]
    assert not danach, f"nach der Belegnummer kann noch abgelehnt werden: {danach}"

    # Und keine Absage direkt im Endpunkt hinter der Nummer.
    for k in ast.walk(endpunkt):
        if isinstance(k, ast.Raise) and k.lineno > nummer:
            assert not (_absage_status(k) & (PRUEFSTATUS | {"unbekannt"})), k.lineno


def test_die_schritte_nach_der_nummer_lehnen_nicht_ab():
    """Ausdruecklich fuer die Schritte, die der Endpunkt nach der Nummer ruft."""
    index = _definitionen()
    for schritt in ("bestellungen_bauen", "antwort_bauen", "nach_lieferant_gruppieren"):
        assert schritt in index, schritt
        assert not _kann_ablehnen(schritt, index), schritt


def test_der_sucher_sieht_eine_absage_ueber_einen_umweg():
    quelle = (
        "def innen():\n"
        "    raise HTTPException(status_code=422, detail='x')\n"
        "def aussen():\n"
        "    innen()\n"
        "def harmlos():\n"
        "    raise HTTPException(status_code=409, detail='Wettlauf')\n")
    index = {}
    for k in ast.walk(ast.parse(quelle)):
        if isinstance(k, ast.FunctionDef):
            index.setdefault(k.name, []).append(k)
    assert _kann_ablehnen("aussen", index)
    assert not _kann_ablehnen("harmlos", index)
