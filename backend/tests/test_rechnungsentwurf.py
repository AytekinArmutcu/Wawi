"""
Der Rechnungsentwurf aus einem Vorgangsbeleg: eine Feldliste fuer drei Wege
(`routes/helpers/rechnungsentwurf`, 2026-12-09).

Vorher schrieben die Vorbelegung aus der AB, die aus dem Lieferschein und die
automatische Rechnung beim Warenausgang ihre Position je selbst hin, zusammen
fuenfmal. Dieser Umbau aendert kein Verhalten; dass alt und neu Feld fuer Feld
dasselbe liefern, ist beim Umbau an derselben Datenbank verglichen worden.
Hier steht, was die Bausteine zusagen - und ein Sucher, der eine sechste
Kopie der Feldliste meldet.
"""
import ast
import os
from pathlib import Path

os.environ.setdefault("JWT_SECRET", "nur-fuer-den-testimport-0123456789abcdef")

from datetime import datetime, timezone  # noqa: E402

from routes.helpers.rechnungsentwurf import (  # noqa: E402
    SPEZIFIKATION, STEUERSATZ, bestellt_am, kunden_artikelnummer, position_aus_ab,
    position_aus_lieferschein, position_aus_versand, position_automatisch, skonto_angaben,
)

BACKEND = Path(__file__).resolve().parent.parent

AB_POSITION = {
    "id": "ab-pos-1", "position_number": 1, "quote_position_number": 2,
    "article_id": "art-1", "article_name": "Flachbeutel", "article_number": "",
    "variant_id": "var-1", "variant_number": "1234567",
    "quantity": 10000, "price_per_1000": 95.0,
    "width": 200.0, "length": 300.0, "flap": 50.0, "material": "ldpe",
    "material_thickness": 50.0, "material_look": "transparent",
    "print_sides": "one_sided", "color_count": "fz", "print_motif": "logo",
    "cliche_costs": 120.0, "compound_materials": [{"material": "pet", "thickness": 12}],
    "template_id": "tpl-1", "template_version": 2, "template_values": {"stanzung": "euroloch"},
    "customer_article_number": "KA-77",
}
VERPACKUNG = {"article_id": "art-1", "article_name": "Flachbeutel 200x300", "width": 1.0,
              "quantity_production": 9500, "quantity_packed": 9000}


# ---------------------------------------------------------------------------
# Die Vorbelegungen
# ---------------------------------------------------------------------------

def test_position_aus_ab_nimmt_die_freigegebene_menge_und_alle_angaben():
    p = position_aus_ab(dict(AB_POSITION, selected_quantity=20000))
    assert p["quantity"] == 20000, "die freigegebene Menge, nicht die angebotene"
    assert p["price_per_1000"] == 95.0 and p["total_price"] == 1900.0
    assert p["tax_rate"] == STEUERSATZ == 19.0
    for feld in SPEZIFIKATION:
        assert p[feld] == AB_POSITION.get(feld), feld
    assert p["template_id"] == "tpl-1" and p["template_version"] == 2
    assert p["template_values"] == {"stanzung": "euroloch"}
    assert p["customer_article_number"] == "KA-77"
    assert p["quote_position_number"] == 2
    assert (p["variant_id"], p["variant_number"]) == ("var-1", "1234567")


def test_position_aus_versand_nimmt_die_versandte_menge_zum_preis_der_ab():
    p = position_aus_versand(VERPACKUNG, AB_POSITION)
    assert p["quantity"] == 9000, "kommissioniert, nicht bestellt"
    assert p["price_per_1000"] == 95.0 and p["total_price"] == 855.0
    # Name von der Verpackungsposition, die Beschreibung der Ware aus der AB.
    assert p["article_name"] == "Flachbeutel 200x300"
    assert p["width"] == 200.0 and p["template_values"] == {"stanzung": "euroloch"}
    assert p["variant_number"] == "1234567"
    assert p["customer_article_number"] == "KA-77" and p["quote_position_number"] == 2


def test_position_aus_versand_ohne_ab_position_raet_keinen_preis():
    """Ohne eindeutige AB-Position (AUDIT.md #67) bleibt der Preis 0 - die
    Vorbelegung meldet die Zeile, statt einen Preis zu raten."""
    p = position_aus_versand(VERPACKUNG, None)
    assert (p["price_per_1000"], p["total_price"]) == (0, 0)
    assert p["quantity"] == 9000 and p["width"] == 1.0
    assert p["customer_article_number"] is None and p["quote_position_number"] is None
    assert p["template_values"] == {}


def test_beide_vorbelegungen_haben_dieselben_felder():
    assert set(position_aus_ab(AB_POSITION)) == set(position_aus_versand(VERPACKUNG, AB_POSITION))


def test_position_aus_lieferschein_ist_der_letzte_rueckfall():
    p = position_aus_lieferschein({"article_id": "a", "article_name": "X", "quantity": 7})
    assert p == {"article_id": "a", "article_name": "X", "article_number": "", "quantity": 7,
                 "price_per_1000": 0, "total_price": 0, "tax_rate": STEUERSATZ}


# ---------------------------------------------------------------------------
# Die automatische Rechnung, in ihrer bisherigen Form
# ---------------------------------------------------------------------------

def test_automatisch_mit_versandter_ware():
    p = position_automatisch(ab_position=AB_POSITION, verpackung=VERPACKUNG,
                             angebot_position={"width": 210.0, "decorations": {"material": "x"}},
                             artikel={"name": "Stammname", "article_number": "P-1"})
    assert p["quantity"] == 9000 and p["total_price"] == 855.0
    assert p["unit"] == "Stk." and p["unit_price"] == 0.095
    assert p["article_name"] == "Flachbeutel 200x300"
    assert p["article_number"] == "1234567", "die Artikelnummer der AB-Position zuerst"
    # Die Spezifikation zuerst aus dem Angebot, dann aus der AB.
    assert p["width"] == 210.0 and p["length"] == 300.0
    assert p["decorations"] == {"material": "x"}
    assert p["customer_article_number"] == "KA-77" and p["quote_position_number"] == 2


def test_automatisch_ohne_verpackung_nimmt_die_ab():
    p = position_automatisch(ab_position=dict(AB_POSITION, selected_quantity=20000))
    assert p["quantity"] == 20000 and p["total_price"] == 1900.0
    assert p["article_id"] == "art-1" and p["article_name"] == "Flachbeutel"


def test_automatisch_ohne_ab_position():
    p = position_automatisch(ab_position={}, verpackung=VERPACKUNG, artikel={"name": "Stammname"})
    assert p["quantity"] == 9000 and not p["price_per_1000"] and not p["total_price"]
    assert p["unit_price"] == 0
    assert "width" not in p, "nur gesetzte Felder - die Verpackungsposition beschreibt hier nichts"


def test_automatisch_weicht_nur_noch_in_der_artikelzuordnung_ab():
    """Was der automatischen Rechnung gegenueber den Vorbelegungen noch fehlt.
    Die Template-Werte sind seit 2026-12-09 dabei; `variant_id` und
    `variant_number` nicht - die Artikelnummer bildet sie nach eigener Regel,
    und das anzugleichen ist eine eigene Entscheidung."""
    # Jedes Feld der Ware gesetzt: die automatische Rechnung uebernimmt nur
    # gesetzte, ein leeres fehlte sonst aus diesem Grund.
    voll = {**AB_POSITION, **{f: AB_POSITION.get(f) or 1.0 for f in SPEZIFIKATION}}
    p = position_automatisch(ab_position=voll, verpackung=VERPACKUNG)
    fehlt = set(position_aus_versand(VERPACKUNG, voll)) - set(p)
    assert fehlt == {"variant_id", "variant_number"}


def test_automatisch_traegt_die_template_werte():
    """Bis 2026-12-09 fehlten sie: das PDF der automatischen Rechnung zeigte
    Masse, Material und Druck, aber keine Stanzung und keine Buendelung."""
    p = position_automatisch(ab_position=AB_POSITION, verpackung=VERPACKUNG)
    assert p["template_values"] == {"stanzung": "euroloch"}
    assert (p["template_id"], p["template_version"]) == ("tpl-1", 2)


def test_template_werte_aus_dem_angebot_vor_der_ab():
    """Dieselbe Reihenfolge wie bei der Spezifikation - und Template, Version
    und Werte stammen immer aus derselben Quelle."""
    angebot = {"template_id": "tpl-9", "template_version": 5, "template_values": {"stanzung": "rund"}}
    p = position_automatisch(ab_position=AB_POSITION, verpackung=VERPACKUNG, angebot_position=angebot)
    assert (p["template_id"], p["template_version"], p["template_values"]) == ("tpl-9", 5, {"stanzung": "rund"})
    # Ein Angebot ohne Werte ueberschreibt die der AB nicht mit leer.
    leer = {"template_id": "tpl-9", "template_values": {}}
    p = position_automatisch(ab_position=AB_POSITION, verpackung=VERPACKUNG, angebot_position=leer)
    assert (p["template_id"], p["template_values"]) == ("tpl-1", {"stanzung": "euroloch"})


def test_ohne_template_werte_keine_leeren_felder():
    ohne = {k: v for k, v in AB_POSITION.items() if not k.startswith("template_")}
    p = position_automatisch(ab_position=ohne, verpackung=VERPACKUNG)
    assert not [k for k in p if k.startswith("template_")]


# ---------------------------------------------------------------------------
# Skonto und "Bestellt am" der automatischen Rechnung
# ---------------------------------------------------------------------------

JETZT = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


def test_skonto_aus_dem_zahlungsziel():
    """Dieselbe Regel wie beim Anlegen ueber das Formular (`get_skonto_config`):
    14 Tage 2 % bei 30 und 60 Tagen netto."""
    for ziel in ("net_30", "net_60"):
        angaben = skonto_angaben(ziel, JETZT)
        assert (angaben["skonto_days"], angaben["skonto_percentage"]) == (14, 2.0), ziel
        assert angaben["skonto_deadline"] == "2026-12-23T10:00:00+00:00"


def test_kein_skonto_bei_kurzem_ziel_vorkasse_und_unbekanntem_wert():
    for ziel in ("net_14", "net_7", "immediate", "prepayment", "30 Tage netto", "", None):
        assert skonto_angaben(ziel, JETZT) == {
            "skonto_days": None, "skonto_percentage": None, "skonto_deadline": None}, ziel


def test_skonto_stimmt_mit_dem_formularweg_ueberein():
    """`create_invoice` rechnet die Frist selbst; liefe das auseinander, stuende
    auf zwei Rechnungen desselben Kunden ein verschiedenes Skonto."""
    from datetime import timedelta
    from models.enums import PaymentTerms
    from routes.helpers import get_skonto_config
    for ziel in PaymentTerms:
        regel = get_skonto_config(ziel)
        frist = (JETZT + timedelta(days=regel["skonto_days"])).isoformat() if regel["skonto_days"] else None
        assert skonto_angaben(ziel.value, JETZT) == {**regel, "skonto_deadline": frist}, ziel


def test_bestellt_am_ist_das_datum_der_ab():
    tag = datetime(2026, 12, 1, 8, 0)
    assert bestellt_am({"confirmation_date": tag, "created_at": JETZT}) == tag
    assert bestellt_am({"created_at": JETZT}) == JETZT
    # Altbestand mit einem Datum als Text wird gelesen, Unlesbares faellt weg.
    assert bestellt_am({"created_at": "2026-12-01T08:00:00"}) == tag
    assert bestellt_am({"created_at": "irgendwann"}) is None
    assert bestellt_am(None) is None and bestellt_am({}) is None


def test_kunden_artikelnummer_ab_vor_angebot():
    assert kunden_artikelnummer({"customer_article_number": "AB"}, {"customer_article_number": "ANG"}) == {
        "customer_article_number": "AB"}
    assert kunden_artikelnummer(None, {"customer_article_number": "ANG"}) == {"customer_article_number": "ANG"}
    assert kunden_artikelnummer({}, None) == {}


# ---------------------------------------------------------------------------
# Eine Liste, nicht sechs
# ---------------------------------------------------------------------------

AUFRUFER = (("routes/invoices.py", "prefill_invoice_from_delivery_note"),
            ("routes/invoices.py", "prefill_invoice_from_order_confirmation"),
            ("routes/warehouse.py", "_auto_create_outgoing_invoice"))


def _rumpf(datei: str, funktion: str) -> str:
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    knoten = next(k for k in ast.walk(ast.parse(quelle))
                  if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name == funktion)
    return ast.get_source_segment(quelle, knoten)


def test_kein_weg_fuehrt_eine_eigene_feldliste():
    """Wer ein Feld der Ware ergaenzt, tut es in `SPEZIFIKATION`. Steht eines
    davon wieder woertlich in einem der drei Wege, ist eine Kopie entstanden."""
    for datei, funktion in AUFRUFER:
        rumpf = _rumpf(datei, funktion)
        kopiert = [f for f in SPEZIFIKATION if f'"{f}"' in rumpf or f"'{f}'" in rumpf]
        assert not kopiert, f"{funktion} nennt {kopiert} neben dem Baustein"
        assert "19.0" not in rumpf, f"{funktion} setzt den Steuersatz selbst"


def test_der_steuersatz_steht_einmal():
    baustein = (BACKEND / "routes/helpers/rechnungsentwurf.py").read_text(encoding="utf-8")
    assert baustein.count("19.0") == 1
    assert baustein.count('"tax_rate": STEUERSATZ') == 4   # je Baustein einmal


def test_der_sucher_erkennt_eine_kopie():
    """Der Sucher oben an einem Rumpf, wie er vor dem Umbau aussah."""
    alt = 'item = {"width": src.get("width"), "tax_rate": 19.0}'
    assert [f for f in SPEZIFIKATION if f'"{f}"' in alt] == ["width"] and "19.0" in alt
