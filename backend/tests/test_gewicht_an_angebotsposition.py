"""
Gewicht/1000 wird auch am Angebot und an der AB gerechnet.

Anfrage und „Neues Angebot" rechnen das Gewicht aus Material, Stärke und
Maßen nach den Geschäftsregeln. „Position hinzufügen" auf der
Angebots-Detailseite und das Bearbeiten einer Position (Angebot, AB) taten es
bis 2026-10-07 nicht: ein geändertes Maß ließ das alte Gewicht stehen.

Die Rechnung steht in `InquiryFormHelpers.mitGewicht`; geprüft über Node an
der echten Datei, dazu per Sucher, dass Dialog und beide Detailseiten sie
benutzen.
"""
from tests._node import FRONTEND_SRC, js_aufrufen

MODUL = "components/sales/salesinquiry/InquiryFormHelpers.js"

REGELN = {
    "enabled": True,
    "formulas": [{"name": "Flach", "product_types": ["beutel"],
                  "formula": "Breite x Länge x 2"}],
    "material_densities": [{"material": "LDPE", "density": 0.92}],
    "length_adjustments": [],
}
POSITION = {"article_name": "Flachbeutel", "material": "LDPE",
            "material_thickness": 50, "width": 200, "length": 300,
            "weight_per_1000": 1.0}


def _quelle(pfad):
    return (FRONTEND_SRC / pfad).read_text(encoding="utf-8")


def test_mass_geaendert_gewicht_gerechnet():
    # 200 x 300 x 2 = 120.000 mm² · 0,05 mm = 6 cm³ · 0,92 = 5,52 kg/1000
    aus = js_aufrufen(MODUL, "mitGewicht", [
        [POSITION, "width", REGELN],
        [POSITION, "material_thickness", REGELN],
        # Der Dialog kennt `article_name` nicht und gibt das Produkt mit.
        [{**POSITION, "article_name": None}, "length", REGELN, "Flachbeutel"],
    ])
    assert [a["weight_per_1000"] for a in aus] == [5.52, 5.52, 5.52]


def test_sonst_bleibt_das_gewicht():
    aus = js_aufrufen(MODUL, "mitGewicht", [
        [POSITION, "quantity", REGELN],                       # kein Gewichtsfeld
        [POSITION, "width", None],                            # keine Regeln
        [POSITION, "width", {**REGELN, "enabled": False}],    # abgeschaltet
        [{**POSITION, "material": "PP"}, "material", REGELN], # keine Dichte
    ])
    assert [a["weight_per_1000"] for a in aus] == [1.0, 1.0, 1.0, 1.0]


def test_dialog_rechnet_das_gewicht():
    q = _quelle("components/sales/quote/AddPositionModal.js")
    assert "mitGewicht(" in q and "weightRules" in q
    assert "weightRules={weightRules}" in _quelle("components/sales/SalesQuoteDetailPage.js")


def test_bearbeiten_rechnet_das_gewicht():
    for pfad in ("components/sales/SalesQuoteDetailPage.js",
                 "components/sales/OrderConfirmationDetailPage.js"):
        q = _quelle(pfad)
        rumpf = q[q.index("const updateItem = "):]
        rumpf = rumpf[:rumpf.index("\n  };")]
        assert "mitGewicht(" in rumpf, f"{pfad}: updateItem rechnet kein Gewicht"
        assert "weight_calculation" in q, f"{pfad}: Gewichtsregeln nicht geladen"


def test_auswahl_eines_artikels_rechnet_gleich():
    """Produkt oder Artikel auswählen setzt alle Felder auf einmal - gerechnet
    wird sofort, wie in „Neues Angebot" (`updatePositionFields`). Bis
    2026-10-07 erst bei der nächsten Eingabe; wer nur auswählte, bekam das
    alte (oft leere) Gewicht des Artikels."""
    aus = js_aufrufen(MODUL, "gewichtGerechnet", [
        [{**POSITION, "weight_per_1000": None, "article_name": None}, REGELN, "Flachbeutel"],
        [{**POSITION, "material": ""}, REGELN, "Flachbeutel"],   # nicht rechenbar
    ])
    assert aus[0]["weight_per_1000"] == 5.52
    assert aus[1]["weight_per_1000"] == 1.0

    q = _quelle("components/sales/quote/AddPositionModal.js")
    auswahl = q[q.index("const selectArticle = "):]
    auswahl = auswahl[:auswahl.index("\n  };")]
    assert "gewichtGerechnet(" in auswahl, "die Auswahl rechnet das Gewicht nicht"
