"""
Gruppen „Weitere Maße“ in der Mail der Einkaufsanfrage (seit 2026-11-25).

Positionen mit derselben ``group_id`` stehen in der Mail als **eine** Position
mit gemeinsamen Zeilen oben und einer Zeile je Groesse. Die Positionen einer
Gruppe sind aber einzeln bearbeitbar (`PositionSpecifications`). Bis
2026-11-25 kamen die gemeinsamen Zeilen aus der **ersten** Position:

* Material (behoben mit dem Verbund, `test_lieferantenmail_verbund.py`),
* Druck (Seiten, Farben, Motiv, Druck-Alternativen),
* Template-Werte (kompakte Zeile; die beschriftete Aufteilung kannte keine
  Alternativen),
* Artikelnummer,
* Positionsnotiz und die Namen der Druckdaten.

Was die weiteren Positionen anders hatten, kam beim Lieferanten nicht an.
Heute gilt eine gemeinsame Zeile nur, wenn sie fuer alle gleich ist
(`email_service._gruppen_zeile`); sonst steht sie an jeder Position. Gilt
alles fuer alle, ist die Mail Zeichen fuer Zeichen die alte (Gegenprobe).

Ueber die HTML-Erzeuger - nie `send-email` (CLAUDE.md 5.9).
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from services.email_service import EmailService  # noqa: E402

PS = {
    "material_types": [{"value": "ldpe", "label": "LDPE", "translations": {"tr": "AYPE"}}],
    "print_sides_options": [
        {"value": "one_sided", "label": "einseitig", "translations": {"en": "one-sided", "tr": "tek taraf"}},
        {"value": "two_sided", "label": "beidseitig", "translations": {"en": "two-sided", "tr": "çift taraf"}},
    ],
    "color_count_options": [
        {"value": "2", "label": "2", "translations": {}},
        {"value": "4", "label": "4", "translations": {}},
    ],
}
SCHEMA = {"id": "t1", "fields": [
    {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 1,
     "options": [{"value": "luftloch", "label": "Luftloch"}, {"value": "keine", "label": "keine"}]},
    {"key": "henkel", "label": "Henkel", "type": "select", "order": 2,
     "options": [{"value": "ja", "label": "mit Henkel"}, {"value": "nein", "label": "ohne Henkel"}]},
]}

DRUCK_1 = {"de": "einseitig / 2 Farben", "en": "one-sided / 2 colors", "tr": "tek taraf / 2 renk"}
DRUCK_2 = {"de": "beidseitig / 4 Farben", "en": "two-sided / 4 colors", "tr": "çift taraf / 4 renk"}


def _pos(i, **felder):
    pos = {"id": f"p{i}", "position_number": i, "article_name": "Flachbeutel",
           "variant_number": "1234567", "group_id": "g1",
           "width": 100 * i, "length": 200, "material": "ldpe", "material_thickness": 50,
           "print_sides": "one_sided", "color_count": "2",
           "template_id": "t1", "template_values": {"stanzung": "luftloch", "henkel": "ja"},
           "staffed_prices": [{"quantity": 5000}], "notes": "Gemeinsame Notiz",
           "attachments": [{"file_id": "f1", "filename": "druck.pdf"}]}
    pos.update(felder)
    return pos


def _dienst():
    dienst = EmailService()
    dienst.set_templates_data({"t1:latest": SCHEMA})
    return dienst


def _mail(positionen, sprache="de"):
    return _dienst().generate_purchase_inquiry_email_html(
        {"inquiry_number": "EA-2026-00098", "items": positionen}, None, sprache, product_settings=PS)


def _auswahl(positionen, sprache="de"):
    return _dienst().generate_purchase_inquiry_positions_html(
        {"inquiry_number": "EA-2026-00098", "items": positionen}, sprache, product_settings=PS)


ERZEUGER = pytest.mark.parametrize("erzeuger", [_mail, _auswahl])


def _zeile(html, groesse):
    """Die Zeile einer Groesse („100 x 200 mm“) bis zum Ende ihres <div>."""
    start = html.index(groesse)
    return html[html.rfind("<div", 0, start):html.index("</div>", start)]


@ERZEUGER
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_gleicher_druck_steht_einmal_oben(erzeuger, sprache):
    html = erzeuger([_pos(1), _pos(2)], sprache)
    assert html.count(DRUCK_1[sprache]) == 1
    assert html.index(DRUCK_1[sprache]) < html.index("100 x 200 mm")


@ERZEUGER
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
def test_verschiedener_druck_steht_je_position(erzeuger, sprache):
    html = erzeuger([_pos(1), _pos(2, print_sides="two_sided", color_count="4")], sprache)
    assert DRUCK_1[sprache] in _zeile(html, "100 x 200 mm")
    assert DRUCK_2[sprache] in _zeile(html, "200 x 200 mm")
    assert DRUCK_1[sprache] not in _zeile(html, "200 x 200 mm")


@ERZEUGER
def test_druck_alternative_nur_an_einer_position(erzeuger):
    html = erzeuger([_pos(1), _pos(2, print_alternatives=[{"print_sides": "two_sided",
                                                           "color_count": "4"}])])
    zweite = _zeile(html, "200 x 200 mm")
    assert "einseitig / 2 Farben <b>alternativ</b> beidseitig / 4 Farben" in zweite
    assert "alternativ" not in _zeile(html, "100 x 200 mm")


@ERZEUGER
def test_verschiedene_template_werte_je_position_samt_alternative(erzeuger):
    html = erzeuger([_pos(1), _pos(2, template_values={
        "stanzung": "keine", "henkel": {"primary": "ja", "alternatives": ["nein"]}})])
    # Seit 2026-12-04 mit Feldnamen, je Feld getrennt mit „|“.
    assert "Stanzung: Luftloch | Henkel: mit Henkel" in _zeile(html, "100 x 200 mm")
    assert ("Stanzung: keine | Henkel: mit Henkel <b>alternativ</b> ohne Henkel"
            in _zeile(html, "200 x 200 mm"))
    # Keine gemeinsame Zeile, die nur fuer die erste stimmt.
    assert html.count("Luftloch") == 1


@ERZEUGER
def test_nur_das_abweichende_feld_steht_je_position(erzeuger):
    """Aufgeteilt wird je Feld: der gleiche Henkel steht einmal oben, nur die
    abweichende Stanzung bei ihrer Position."""
    html = erzeuger([_pos(1), _pos(2, template_values={"stanzung": "keine", "henkel": "ja"})])
    assert html.count("Henkel: mit Henkel") == 1
    assert html.index("Henkel: mit Henkel") < html.index("100 x 200 mm")
    assert "Stanzung: Luftloch" in _zeile(html, "100 x 200 mm")
    assert "Stanzung: keine" in _zeile(html, "200 x 200 mm")
    assert "Henkel" not in _zeile(html, "100 x 200 mm")


@ERZEUGER
def test_verschiedene_artikelnummern_je_position(erzeuger):
    html = erzeuger([_pos(1, variant_number="1000001"), _pos(2, variant_number="1000002")])
    # Oben nur das Produkt, die Nummer steht an der Position.
    assert "<strong>Flachbeutel</strong></div>" in html
    assert "(1000001)" in _zeile(html, "100 x 200 mm")
    assert "(1000002)" in _zeile(html, "200 x 200 mm")
    assert html.count("(1000001)") == 1


@ERZEUGER
def test_verschiedene_produkte_je_position(erzeuger):
    html = erzeuger([_pos(1), _pos(2, article_name="Seitenfaltenbeutel", variant_number="7654321")])
    assert "<strong>Flachbeutel</strong> (1234567)" in _zeile(html, "100 x 200 mm")
    assert "<strong>Seitenfaltenbeutel</strong> (7654321)" in _zeile(html, "200 x 200 mm")


def test_verschiedene_notizen_und_druckdaten_je_position():
    html = _mail([_pos(1, notes="Nur für klein"),
                  _pos(2, notes="Nur für groß", attachments=[{"file_id": "f2", "filename": "gross.pdf"}])])
    klein, gross = html.index("100 x 200 mm"), html.index("200 x 200 mm")
    assert klein < html.index("Nur für klein") < gross < html.index("Nur für groß")
    assert klein < html.index("Anhänge: druck.pdf") < gross < html.index("Anhänge: gross.pdf")


def test_gleiche_notiz_und_druckdaten_einmal():
    html = _mail([_pos(1), _pos(2)])
    assert html.count("Gemeinsame Notiz") == 1 and html.count("Anhänge: druck.pdf") == 1
    assert html.index("200 x 200 mm") < html.index("Gemeinsame Notiz")


@ERZEUGER
def test_alles_gleich_nichts_je_position(erzeuger):
    """Gegenprobe: gilt alles fuer alle, stehen Groesse und Staffel allein in
    der Zeile. Die Template-Felder stehen seit 2026-12-04 je in einer eigenen
    Zeile mit Feldnamen oben (vorher „Luftloch / mit Henkel“)."""
    html = erzeuger([_pos(1), _pos(2)])
    for groesse in ("100 x 200 mm", "200 x 200 mm"):
        zeile = _zeile(html, groesse)
        for teil in ("LDPE", "einseitig", "Luftloch", "1234567", "Flachbeutel"):
            assert teil not in zeile, (groesse, teil)
    for teil in ("LDPE 50 µ", "einseitig / 2 Farben", "<div>Stanzung: Luftloch</div>",
                 "<div>Henkel: mit Henkel</div>", "<strong>Flachbeutel</strong> (1234567)"):
        assert html.count(teil) == 1, teil
