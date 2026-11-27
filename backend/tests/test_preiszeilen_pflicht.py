"""
Pflichtangaben „Einkaufsanfrage -> Angebot“ je Preiszeile (Preis je
Kombination, Schritt B, CLAUDE.md 5.4, ``utils/preiszeilen_pflicht``).

Reine Unit-Tests; den Endpunkt prueft ``test_ea_preis_je_kombination.py``.
"""
from utils.preiszeilen_pflicht import fehlende_angaben, zeilen_text

POSITION = {
    "material": "ldpe", "material_thickness": 50, "print_sides": "one_sided", "color_count": "2",
    "material_alternatives": [{"material": "hdpe", "material_thickness": 30}],
    "print_alternatives": [{"print_sides": "none"}],
    "quantity": 10000, "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}],
}


def _zeile(material, staerke, druck, menge, **extra):
    zeile = {"material": material, "material_thickness": staerke, "print_sides": druck,
             "color_count": "2" if druck == "one_sided" else None, "quantity": menge,
             "key_version": 2, "purchase_price_per_1000": 50, "supplier_id": "L",
             "delivery_time_min": 3, "delivery_time_max": 4}
    zeile.update(extra)
    return zeile


def _alle(**extra):
    return [_zeile(m, s, d, q, **extra) for m, s in (("ldpe", 50), ("hdpe", 30))
            for d in ("one_sided", "none") for q in (10000, 20000)]


def test_vollstaendig():
    assert fehlende_angaben({**POSITION, "variants": _alle()}) == []


def test_fehlende_angabe_nennt_material_druck_und_menge():
    zeilen = _alle()
    zeilen[3]["purchase_price_per_1000"] = None
    zeilen[3]["supplier_id"] = None
    assert fehlende_angaben({**POSITION, "variants": zeilen}) == [
        "ldpe 50 µ, Druck unbedruckt, 20.000 Stk: EK/1.000, Lieferant"]


def test_nicht_angeboten_ohne_preis_geht_durch():
    zeilen = _alle()
    for z in zeilen[4:]:
        z.update(is_offered=False, purchase_price_per_1000=None, supplier_id=None,
                 delivery_time_min=None, delivery_time_max=None)
    assert fehlende_angaben({**POSITION, "variants": zeilen}) == []


def test_keine_zeile_angeboten():
    meldungen = fehlende_angaben({**POSITION, "variants": _alle(is_offered=False)})
    assert meldungen == ["keine Zeile angeboten"]


def test_kombination_ohne_gespeicherte_zeile():
    """Eine neue Druck-Alternative, zu der noch keine Zeile gespeichert ist,
    rutscht nicht durch."""
    zeilen = [z for z in _alle() if z["print_sides"] == "one_sided"]
    meldungen = fehlende_angaben({**POSITION, "variants": zeilen})
    assert len(meldungen) == 2
    assert meldungen[0].startswith("ldpe 50 µ, Druck unbedruckt: keine Preiszeile")
    assert meldungen[1].startswith("hdpe 30 µ, Druck unbedruckt: keine Preiszeile")


def test_altzeile_gehoert_zum_hauptdruck():
    """Altzeilen (ohne key_version) ohne Druck zaehlen fuer den Hauptdruck
    ihres Materials - die Druck-Alternative braucht eine eigene Zeile."""
    position = {**POSITION, "material_alternatives": []}
    alt = [{"material": "ldpe", "material_thickness": 50, "quantity": q, "purchase_price_per_1000": 50,
            "supplier_id": "L", "delivery_time_min": 3} for q in (10000, 20000)]
    meldungen = fehlende_angaben({**position, "variants": alt})
    assert len(meldungen) == 1 and "Druck unbedruckt: keine Preiszeile" in meldungen[0]
    # ohne Druck-Alternative: wie bisher
    assert fehlende_angaben({**position, "print_alternatives": [], "variants": alt}) == []


def test_eine_kombination_prueft_nur_die_zeilen_wie_bisher():
    """Ohne Alternativen gilt die alte Pruefung: Zeilen ohne Material (alte
    Testdaten, Altbestand) bleiben gueltig, es zaehlen EK, Lieferant, Lieferzeit."""
    position = {**POSITION, "material_alternatives": [], "print_alternatives": []}
    zeilen = [{"label": "10.000", "quantity": 10000, "purchase_price_per_1000": None}]
    assert fehlende_angaben({**position, "variants": zeilen}) == [
        "ohne Material, 10.000 Stk: EK/1.000, Lieferant, Lieferzeit"]


def test_ohne_zeilen_die_felder_der_position():
    assert fehlende_angaben({"purchase_price_per_1000": 10, "delivery_time_min": 2}) == []
    assert fehlende_angaben({}) == ["Lieferzeit", "Einkaufspreis"]


def test_zeilen_text_ohne_menge():
    assert zeilen_text({"material": "ldpe", "material_thickness": 50.0, "quantity": None}) == "ldpe 50 µ, ohne Menge"


def test_nicht_zugeordnete_zeilen_zaehlen_nicht():
    """Zeilen, die zu keiner Kombination passen (hier: Kalkulationsname und
    geaenderte Staerke), belegen keine Kombination, zaehlen nicht als
    angeboten und brauchen keine Angaben - auch als „angeboten“ gespeichert."""
    fremd = [_zeile("PE Reg.", 50, "one_sided", 10000, purchase_price_per_1000=None),
             _zeile("ldpe", 60, "one_sided", 10000, is_offered=False)]
    # nur fremde Zeilen: keine Kombination belegt, keine angeboten
    meldungen = fehlende_angaben({**POSITION, "variants": fremd})
    assert sum("keine Preiszeile" in m for m in meldungen) == 4
    assert "keine Zeile angeboten" in meldungen
    assert not any("EK/1.000" in m for m in meldungen)
    # vollstaendige Zeilen + fremde: durch
    assert fehlende_angaben({**POSITION, "variants": _alle() + fremd}) == []
    # alle zugeordneten nicht angeboten, eine fremde „angeboten“: keine angeboten
    meldungen = fehlende_angaben({**POSITION, "variants": _alle(is_offered=False) + fremd[:1]})
    assert meldungen == ["keine Zeile angeboten"]
