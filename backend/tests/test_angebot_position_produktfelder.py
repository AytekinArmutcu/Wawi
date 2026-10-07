"""
„Position hinzufügen" am Angebot zeigt die Felder des Produkts.

Bis 2026-10-07 standen im Dialog alle Zusatzmaße fest im Code, auch die, die
das Produkt gar nicht hat, und das Produkt-Template wurde nicht geladen: die
neue Position kam ohne `template_id`/`template_values` an, PDF und Mail ohne
die Template-Felder. Der Bearbeiten-Modus der Position kannte gar keine
Zusatzmaße.

Die Regel steht jetzt in `frontend/src/components/shared/articleFields.js`.
Geprüft wird sie über Node an der echten Datei, dazu per Sucher, dass Dialog,
Bearbeiten-Modus und `PositionSpecifications` sie benutzen.
"""
import re
from pathlib import Path

import pytest

from tests._node import FRONTEND_SRC, js_aufrufen

MODUL = "components/shared/articleFields.js"

BEUTEL = {
    "id": "art-beutel", "name": "Seitenfaltenbeutel",
    "has_material": True, "has_printing": True,
    "has_side_pocket": True, "has_bottom_fold": True,
}
ETIKETT = {
    "id": "art-etikett", "name": "Etikett",
    "has_material": False, "has_printing": True,
}
TEMPLATE = {
    "id": "tpl-1", "version": 3,
    "fields": [
        {"key": "verschluss", "default_value": "zip"},
        {"key": "lochung", "default_value": None},
        {"key": "anzahl_fenster", "default_value": 0},
    ],
}


def _modul_da():
    if not (FRONTEND_SRC / MODUL).exists():
        pytest.fail(f"{MODUL} fehlt - die Feldregel steht an keiner gemeinsamen Stelle")


def _keys(eintraege):
    return [e["key"] for e in eintraege]


def test_nur_die_zusatzmasse_des_produkts():
    _modul_da()
    aus = js_aufrufen(MODUL, "zusatzmasse", [[BEUTEL], [ETIKETT], [None]])
    assert _keys(aus[0]) == ["bottom_fold", "side_pocket"]
    assert aus[1] == [] and aus[2] == []


def test_bearbeiten_zeigt_auch_ein_mass_mit_wert():
    """Ein Altbeleg mit Wert in einem abgeschalteten Maß bleibt änderbar."""
    _modul_da()
    aus = js_aufrufen(MODUL, "zusatzmasse", [
        [BEUTEL, {"flap": 30, "header_size": 0, "folds": ""}],
    ])
    assert _keys(aus[0]) == ["bottom_fold", "side_pocket", "flap"]


def test_neue_position_traegt_das_template():
    _modul_da()
    aus = js_aufrufen(MODUL, "neuePosition", [[{
        "id": "p1", "positionNumber": 4, "article": BEUTEL, "template": TEMPLATE,
        "form": {"quantity": "10000", "price_per_1000": "52,5", "width": "200",
                 "side_pocket": "40", "flap": "30", "material": "LDPE"},
    }]])[0]
    assert aus["template_id"] == "tpl-1" and aus["template_version"] == 3
    # Vorgaben des Templates, auch eine 0; ein Feld ohne Vorgabe fehlt.
    assert aus["template_values"] == {"verschluss": "zip", "anzahl_fenster": 0}
    assert aus["position_number"] == 4 and aus["article_id"] == "art-beutel"
    assert aus["quantity"] == 10000 and aus["price_per_1000"] == 52.5
    assert aus["total_price"] == 525
    assert aus["side_pocket"] == 40
    # Klappe hat der Beutel nicht - auch wenn ein Wert im Formular stünde.
    assert aus["flap"] is None
    assert aus["material"] == "LDPE"


def test_artikel_bringt_seine_template_werte_mit():
    _modul_da()
    variante = {"id": "v1", "article_number_7": "1234567",
                "template_id": "tpl-1", "template_version": 2,
                "template_values": {"verschluss": "ohne"}}
    aus = js_aufrufen(MODUL, "neuePosition", [[{
        "id": "p1", "positionNumber": 1, "article": BEUTEL, "variant": variante,
        "template": TEMPLATE, "form": {},
    }]])[0]
    assert aus["template_values"] == {"verschluss": "ohne"}
    assert aus["template_version"] == 2
    assert aus["variant_id"] == "v1" and aus["variant_number"] == "1234567"


def test_im_dialog_geaenderte_template_werte_gelten():
    _modul_da()
    aus = js_aufrufen(MODUL, "neuePosition", [[{
        "id": "p1", "positionNumber": 1, "article": BEUTEL, "template": TEMPLATE,
        "templateFelder": {"template_id": "tpl-1", "template_version": 3,
                           "template_values": {"verschluss": "klebe"}},
        "form": {},
    }]])[0]
    assert aus["template_values"] == {"verschluss": "klebe"}


def test_ohne_material_kein_material():
    _modul_da()
    aus = js_aufrufen(MODUL, "neuePosition", [[{
        "id": "p1", "positionNumber": 1, "article": ETIKETT,
        "form": {"material": "LDPE", "material_thickness": "50", "print_sides": "1"},
    }]])[0]
    assert aus["material"] is None and aus["material_thickness"] is None
    assert aus["print_sides"] == "1"
    assert aus["template_id"] is None and aus["template_values"] == {}


def _quelle(pfad):
    return (FRONTEND_SRC / pfad).read_text(encoding="utf-8")


def test_dialog_benutzt_die_regel_und_laedt_das_template():
    q = _quelle("components/sales/quote/AddPositionModal.js")
    assert "shared/articleFields" in q
    assert "neuePosition(" in q and "zusatzmasse(" in q
    assert "/template`" in q and "TemplateFieldsSection" in q
    # Keine fest verdrahtete Maßliste mehr.
    assert not re.search(r"\['Breite unten'", q)


@pytest.mark.parametrize("pfad", [
    "components/sales/quote/QuoteItemCard.js",
    "components/sales/salesinquiry/PositionSpecifications.js",
])
def test_bearbeiten_und_anfrage_benutzen_die_regel(pfad):
    q = _quelle(pfad)
    assert "zusatzmasse(" in q, f"{pfad} entscheidet die Zusatzmaße selbst"
    assert "article.has_bottom_width ||" not in q
