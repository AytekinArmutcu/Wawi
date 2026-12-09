"""Template-Felder mit Feldnamen, Uebersetzung und Einheit (2026-12-04).

Die Mail der Einkaufsanfrage zeigte die Werte der Template-Felder ohne
Feldnamen in einer Zeile: ``Luftloch 5 / 500 / Ja / 12.03.2027``. Ein
Auswahlwert spricht fuer sich, eine Zahl, ein Schalter und ein Datum nicht.

Jetzt steht je Feld eine Zeile ``Feldname: Wert``. Der Feldname ist
uebersetzbar (EN/TR, wie die Optionen), ein Zahlenfeld kann eine Einheit
tragen. Beides gilt auch fuer die PDFs, die `build_template_specs` nutzen.

Reine Unit-Tests gegen Renderer, Mail-Dienst und Modell - kein Server noetig.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import-0123456789")

from models.product_template import (  # noqa: E402
    FieldLibraryItem,
    ProductTemplateField,
    ProductTemplateFieldCreate,
    ProductTemplateFieldUpdate,
)
from services.template_renderer import (  # noqa: E402
    build_template_lines,
    build_template_lines_keyed,
    build_template_specs,
    build_template_specs_html,
    field_label,
    field_unit,
    name_zeigen,
    split_group_specs,
)


def _tpl():
    return {
        "id": "tpl-1",
        "version": 1,
        "fields": [
            {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 0,
             "translations": {"en": "Punching", "tr": "Delik"},
             "options": [
                 {"value": "luftloch", "label": "Luftloch",
                  "translations": {"en": "Air hole", "tr": "Hava deliği"}},
                 {"value": "ohne", "label": "Ohne"},
             ]},
            {"key": "durchmesser", "label": "Durchmesser", "type": "number", "order": 1,
             "unit": "mm", "translations": {"en": "Diameter"},
             "condition": {"field_key": "stanzung", "values": ["luftloch"]}},
            {"key": "karton", "label": "Karton", "type": "number", "order": 2,
             "unit": "Stück", "unit_translations": {"en": "pcs", "tr": "adet"},
             "translations": {"en": "Carton", "tr": "Koli"}},
            {"key": "neutral", "label": "Neutrale Verpackung", "type": "toggle", "order": 3,
             "translations": {"en": "Neutral packaging"}},
            {"key": "termin", "label": "Liefertermin", "type": "date", "order": 4},
            {"key": "hinweis", "label": "Hinweis", "type": "text", "order": 5},
        ],
    }


def _tmap(tpl=None):
    tpl = tpl or _tpl()
    return {f"{tpl['id']}:latest": tpl}


def _item(values, **mehr):
    return {"template_id": "tpl-1", "template_version": 1, "template_values": values, **mehr}


VOLL = {
    "stanzung": "luftloch", "durchmesser": 5, "karton": 500,
    "neutral": True, "termin": "2027-03-12", "hinweis": "Bitte flach packen",
}


# ---------------------------------------------------------------------------
# Feldname und Einheit je Sprache
# ---------------------------------------------------------------------------

def test_feldname_in_der_sprache_sonst_deutsch():
    feld = _tpl()["fields"][2]
    assert field_label(feld, "de") == "Karton"
    assert field_label(feld, "en") == "Carton"
    assert field_label(feld, "tr") == "Koli"
    # Keine Uebersetzung gepflegt: der deutsche Name, nie leer.
    termin = _tpl()["fields"][4]
    assert field_label(termin, "en") == "Liefertermin"
    # Leere Uebersetzung zaehlt nicht.
    assert field_label({"label": "Karton", "translations": {"en": "  "}}, "en") == "Karton"
    # Altbestand ohne das Feld, oder mit null.
    assert field_label({"label": "Karton"}, "en") == "Karton"
    assert field_label({"label": "Karton", "translations": None}, "tr") == "Karton"
    assert field_label({"key": "karton"}, "de") == "karton"


def test_einheit_nur_am_zahlenfeld_und_in_der_sprache():
    karton = _tpl()["fields"][2]
    assert field_unit(karton, "de") == "Stück"
    assert field_unit(karton, "en") == "pcs"
    assert field_unit(karton, "tr") == "adet"
    durchmesser = _tpl()["fields"][1]
    assert field_unit(durchmesser, "tr") == "mm"   # keine Uebersetzung: deutsch
    assert field_unit({"type": "text", "unit": "Stück"}, "de") == ""
    assert field_unit({"type": "number"}, "de") == ""
    assert field_unit({"type": "number", "unit": "  "}, "de") == ""
    assert field_unit(None, "de") == ""


# ---------------------------------------------------------------------------
# Die Zeilen der Einkaufsanfrage-Mail
# ---------------------------------------------------------------------------

def test_je_feld_eine_zeile_mit_namen():
    zeilen = build_template_lines(_item(VOLL), _tmap(), "de")
    assert zeilen == [
        ("Stanzung", "Luftloch, Durchmesser 5 mm"),
        ("Karton", "500 Stück"),
        ("Neutrale Verpackung", "Ja"),
        ("Liefertermin", "12.03.2027"),
        ("Hinweis", "Bitte flach packen"),
    ]


def test_zeilen_auf_englisch_und_tuerkisch():
    en = dict(build_template_lines(_item(VOLL), _tmap(), "en"))
    assert en["Punching"] == "Air hole, Diameter 5 mm"
    assert en["Carton"] == "500 pcs"
    assert en["Neutral packaging"] == "Yes"
    # Ohne Uebersetzung bleibt der deutsche Name stehen, statt zu fehlen.
    assert en["Liefertermin"] == "12.03.2027"

    tr = dict(build_template_lines(_item(VOLL), _tmap(), "tr"))
    assert tr["Delik"] == "Hava deliği, Durchmesser 5 mm"
    assert tr["Koli"] == "500 adet"
    assert tr["Neutrale Verpackung"] == "Evet"


def test_ausgeschalteter_schalter_faellt_weg():
    """Nie angefasst stand ein Schalter schon immer nicht in der Mail; nach
    An- und Ausschalten stand "Nein" da. Jetzt in beiden Faellen nichts."""
    aus = dict(build_template_lines(_item({**VOLL, "neutral": False}), _tmap(), "de"))
    assert "Neutrale Verpackung" not in aus
    assert aus["Karton"] == "500 Stück"

    nie = {k: v for k, v in VOLL.items() if k != "neutral"}
    assert dict(build_template_lines(_item(nie), _tmap(), "de")) == aus

    # Auf Wunsch steht er da.
    mit = dict(build_template_lines(
        _item({**VOLL, "neutral": False}), _tmap(), "de", schalter_aus_zeigen=True))
    assert mit["Neutrale Verpackung"] == "Nein"


def test_ausgeschalteter_schalter_mit_unterfeld_bleibt():
    """Haengt an "Aus" ein sichtbares Unterfeld, traegt die Zeile den Grund -
    ohne den Schalter davor waere er nicht zu verstehen."""
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "bedruckt", "label": "Bedruckt", "type": "toggle", "order": 0},
        {"key": "grund", "label": "Grund", "type": "text", "order": 1,
         "condition": {"field_key": "bedruckt", "values": ["false"]}},
        {"key": "seiten", "label": "Seiten", "type": "number", "order": 2,
         "condition": {"field_key": "bedruckt", "values": ["true"]}},
    ]}
    aus = build_template_lines(
        _item({"bedruckt": False, "grund": "Kunde druckt selbst"}), _tmap(tpl), "de")
    assert aus == [("Bedruckt", "Nein, Grund Kunde druckt selbst")]
    an = build_template_lines(_item({"bedruckt": True, "seiten": 2}), _tmap(tpl), "de")
    assert an == [("Bedruckt", "Ja, Seiten 2")]


def test_schalter_als_unterfeld():
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 0,
         "options": [{"value": "euro", "label": "Euroloch"}]},
        {"key": "verstaerkt", "label": "Verstärkt", "type": "toggle", "order": 1,
         "condition": {"field_key": "stanzung", "values": ["euro"]}},
    ]}
    an = build_template_lines(_item({"stanzung": "euro", "verstaerkt": True}), _tmap(tpl), "de")
    assert an == [("Stanzung", "Euroloch, Verstärkt: Ja")]
    aus = build_template_lines(_item({"stanzung": "euro", "verstaerkt": False}), _tmap(tpl), "de")
    assert aus == [("Stanzung", "Euroloch")]


def test_alternativen_und_mehrere_eintraege():
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "karton", "label": "Karton", "type": "number", "order": 0,
         "unit": "Stück", "allow_alternatives": True},
        {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 1,
         "allow_multiple": True,
         "options": [{"value": "luft", "label": "Luftloch"}, {"value": "stern", "label": "Stern"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number", "order": 2, "unit": "mm",
         "condition": {"field_key": "stanzung", "values": ["luft", "stern"]}},
    ]}
    werte = {
        "karton": {"primary": 500, "alternatives": [1000]},
        "stanzung": [
            {"stanzung": "luft", "children": {"durchmesser": 5}},
            {"stanzung": "stern", "children": {"durchmesser": 3}},
        ],
    }
    zeilen = build_template_lines(_item(werte), _tmap(tpl), "de")
    assert zeilen == [
        ("Karton", "500 Stück <b>alternativ</b> 1000 Stück"),
        ("Stanzung", "Luftloch, Durchmesser 5 mm / Stern, Durchmesser 3 mm"),
    ]
    en = build_template_lines(_item(werte), _tmap(tpl), "en", alternative_word="alternatively")
    assert en[0] == ("Karton", "500 Stück <b>alternatively</b> 1000 Stück")


def test_namen_und_werte_sind_escaped():
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "x", "label": "<b>Name</b>", "type": "number", "order": 0, "unit": "<i>St</i>"},
    ]}
    (name, wert), = build_template_lines(_item({"x": 5}), _tmap(tpl), "de")
    assert name == "&lt;b&gt;Name&lt;/b&gt;"
    assert wert == "5 &lt;i&gt;St&lt;/i&gt;"


def test_ohne_schema_die_rohen_schluessel():
    """Template geloescht: die Werte stehen mit ihrem Schluessel da, wie im
    PDF - vorher fehlten sie in der Mail ganz."""
    zeilen = build_template_lines(_item({"karton": 500}), {}, "de")
    assert zeilen == [("karton", "500")]


def test_leere_position():
    assert build_template_lines({"template_values": {"karton": 5}}, _tmap(), "de") == []
    assert build_template_lines(_item({}), _tmap(), "de") == []


# ---------------------------------------------------------------------------
# Je Feld: steht der Name in der Mail? (`show_label_in_mail`)
# ---------------------------------------------------------------------------

def _tpl_ohne_namen(*schluessel):
    """Das Template von oben, bei den genannten Feldern der Name abgeschaltet."""
    tpl = _tpl()
    for feld in tpl["fields"]:
        if feld["key"] in schluessel:
            feld["show_label_in_mail"] = False
    return tpl


def test_name_zeigen_vorgabe_an():
    assert name_zeigen({"type": "number"}) is True
    assert name_zeigen({"type": "number", "show_label_in_mail": None}) is True   # Altbestand
    assert name_zeigen({"type": "number", "show_label_in_mail": True}) is True
    assert name_zeigen({"type": "number", "show_label_in_mail": False}) is False
    assert name_zeigen({"type": "date", "show_label_in_mail": False}) is False
    # Ein Schalter-Feld zeigt seinen Namen immer - "Ja" allein sagt nichts.
    assert name_zeigen({"type": "toggle", "show_label_in_mail": False}) is True
    assert name_zeigen(None) is True


def test_feld_ohne_namen_zeigt_nur_den_wert():
    tmap = _tmap(_tpl_ohne_namen("stanzung", "termin"))
    zeilen = build_template_lines(_item(VOLL), tmap, "de")
    assert zeilen == [
        ("", "Luftloch, Durchmesser 5 mm"),      # das Unterfeld behaelt seinen Namen
        ("Karton", "500 Stück"),
        ("Neutrale Verpackung", "Ja"),
        ("", "12.03.2027"),
        ("Hinweis", "Bitte flach packen"),
    ]
    # Die Schluessel bleiben - zwei Felder ohne Namen sind unterscheidbar.
    assert [k for k, _n, _w in build_template_lines_keyed(_item(VOLL), tmap, "de")] == [
        "stanzung", "karton", "neutral", "termin", "hinweis"]


def test_unterfeld_ohne_namen():
    zeilen = dict(build_template_lines(_item(VOLL), _tmap(_tpl_ohne_namen("durchmesser")), "de"))
    assert zeilen["Stanzung"] == "Luftloch, 5 mm"


def test_schalter_behaelt_den_namen_auch_abgeschaltet():
    zeilen = dict(build_template_lines(_item(VOLL), _tmap(_tpl_ohne_namen("neutral")), "de"))
    assert zeilen["Neutrale Verpackung"] == "Ja"


def test_pdf_ohne_namen_wie_die_mail():
    """Seit 2026-12-09 gilt der Schalter auch fuer die PDFs (Rueckmeldung des
    Kunden: abgeschaltet stand die Bezeichnung im PDF weiter da)."""
    tmap = _tmap(_tpl_ohne_namen("stanzung", "karton", "termin"))
    paare = build_template_specs(_item(VOLL), tmap, "de")
    assert paare == [
        ("", "Luftloch"),                       # Stanzung ohne Namen
        ("Durchmesser", "5 mm"),                # ihr Unterfeld entscheidet fuer sich
        ("", "500 Stück"),
        ("Neutrale Verpackung", "Ja"),          # ein Schalter-Feld zeigt den Namen immer
        ("", "12.03.2027"),
        ("Hinweis", "Bitte flach packen"),
    ]
    zeilen = build_template_specs_html(_item(VOLL), tmap, "de")
    assert zeilen[0] == "Luftloch" and zeilen[2] == "500 Stück"
    assert zeilen[1] == "<b>Durchmesser:</b> 5 mm"
    assert "Stanzung" not in "".join(zeilen) and "Karton" not in "".join(zeilen)


def test_pdf_schalter_behaelt_den_namen():
    tmap = _tmap(_tpl_ohne_namen("neutral"))
    assert dict(build_template_specs(_item(VOLL), tmap, "de"))["Neutrale Verpackung"] == "Ja"


def test_pdf_mehrere_eintraege_ohne_namen():
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 0,
         "allow_multiple": True, "show_label_in_mail": False,
         "options": [{"value": "luft", "label": "Luftloch"}, {"value": "stern", "label": "Stern"}]},
        {"key": "durchmesser", "label": "Durchmesser", "type": "number", "order": 1, "unit": "mm",
         "show_label_in_mail": False,
         "condition": {"field_key": "stanzung", "values": ["luft", "stern"]}},
    ]}
    werte = {"stanzung": [
        {"stanzung": "luft", "children": {"durchmesser": 5}},
        {"stanzung": "stern", "children": {"durchmesser": 3}},
    ]}
    assert build_template_specs_html(_item(werte), _tmap(tpl), "de") == [
        "Luftloch", "↳ 5 mm", "Stern", "↳ 3 mm"]


def test_angebot_pdf_ohne_namen():
    """Das Angebot reiht die Template-Werte mit „ · “ - auch dort nur der Wert."""
    from services.pdf_service import PDFService

    dienst = PDFService()
    dienst.set_templates_data(_tmap(_tpl_ohne_namen("stanzung", "karton")))
    text = dienst._angebot_beutel(_item(VOLL), {"alternativ": "alternativ"}, "de")
    assert text.startswith("Luftloch · <b>Durchmesser:</b> 5 mm · 500 Stück · ")
    assert "Stanzung" not in text and "Karton" not in text


def test_mail_ohne_namen():
    from services.email_service import EmailService

    dienst = EmailService()
    dienst.set_templates_data(_tmap(_tpl_ohne_namen("stanzung", "karton")))
    anfrage = {"items": [
        {"id": "p1", "position_number": 1, "article_name": "Flachbeutel", **_item(VOLL)},
    ]}
    for html in (dienst.generate_purchase_inquiry_positions_html(anfrage, language="de"),
                 dienst.generate_purchase_inquiry_email_html(anfrage, {"name": "L"}, "de")):
        # Die Zeile bleibt, nur der Name davor faellt weg.
        assert "<div>Luftloch, Durchmesser 5 mm</div>" in html, html
        assert "<div>500 Stück</div>" in html
        assert "Stanzung:" not in html and "Karton:" not in html
        assert "<div>Liefertermin: 12.03.2027</div>" in html


def test_mail_gruppe_mit_zwei_feldern_ohne_namen():
    """Ohne Namen laesst sich ein Feld nur ueber seinen Schluessel zuordnen:
    zwei namenlose Felder duerfen in der Gruppe nicht zusammenfallen."""
    from services.email_service import EmailService

    dienst = EmailService()
    dienst.set_templates_data(_tmap(_tpl_ohne_namen("stanzung", "karton", "hinweis")))
    anfrage = {"items": [
        {"id": "p1", "position_number": 1, "article_name": "Flachbeutel", "group_id": "g",
         "width": 200, "length": 300, **_item(VOLL)},
        {"id": "p2", "position_number": 2, "article_name": "Flachbeutel", "group_id": "g",
         "width": 250, "length": 350, **_item({**VOLL, "karton": 250})},
    ]}
    html = dienst.generate_purchase_inquiry_positions_html(anfrage, language="de")
    # Gemeinsam und namenlos: beide einmal oben, jedes in seiner Zeile.
    assert html.count("<div>Luftloch, Durchmesser 5 mm</div>") == 1, html
    assert html.count("<div>Bitte flach packen</div>") == 1
    # Abweichend und namenlos: bei der Position.
    assert html.count("500 Stück") == 1 and html.count("250 Stück") == 1
    assert "<div>500 Stück</div>" not in html


def test_modell_und_routen_kennen_den_schalter():
    from routes.product_templates import _build_field_from_create, _einheit_nur_an_zahlen

    # Vorgabe an; Altbestand ohne das Feld oder mit null ebenfalls.
    assert ProductTemplateField(key="k", label="K").show_label_in_mail is True
    assert ProductTemplateField(key="k", label="K", show_label_in_mail=None).show_label_in_mail is True
    assert FieldLibraryItem(label="K", key="k", show_label_in_mail=False).show_label_in_mail is False

    aus = _build_field_from_create(
        ProductTemplateFieldCreate(label="Stanzung", type="select", show_label_in_mail=False), order=0)
    assert aus.show_label_in_mail is False
    # Ein Schalter-Feld zeigt den Namen immer, auch wenn der Aufruf es anders will.
    schalter = _build_field_from_create(
        ProductTemplateFieldCreate(label="Neutral", type="toggle", show_label_in_mail=False), order=1)
    assert schalter.show_label_in_mail is True
    # Typwechsel auf Schalter: der Name kommt zurueck.
    assert _einheit_nur_an_zahlen({"type": "toggle", "show_label_in_mail": False})["show_label_in_mail"] is True
    assert _einheit_nur_an_zahlen({"type": "text", "show_label_in_mail": False})["show_label_in_mail"] is False

    # Aendern: nur was genannt ist.
    assert ProductTemplateFieldUpdate(show_label_in_mail=False).dict(exclude_unset=True) == {
        "show_label_in_mail": False}


# ---------------------------------------------------------------------------
# PDFs (`build_template_specs`)
# ---------------------------------------------------------------------------

def test_pdf_zeilen_mit_uebersetztem_namen_und_einheit():
    de = dict(build_template_specs(_item(VOLL), _tmap(), "de"))
    assert de["Karton"] == "500 Stück"
    assert de["Durchmesser"] == "5 mm"
    en = dict(build_template_specs(_item(VOLL), _tmap(), "en"))
    assert en["Carton"] == "500 pcs"
    assert en["Punching"] == "Air hole"
    assert en["Diameter"] == "5 mm"
    assert "Karton" not in en


def test_pdf_ausgeschalteter_schalter_faellt_weg():
    """Seit 2026-12-09 wie in der Mail: ein ausgeschalteter Schalter steht
    nicht im PDF (vorher „Neutrale Verpackung: Nein“)."""
    assert build_template_specs(_item({"neutral": False}), _tmap(), "de") == []
    assert dict(build_template_specs(_item({"neutral": True}), _tmap(), "de")) == {
        "Neutrale Verpackung": "Ja"}
    ohne = dict(build_template_specs(_item({**VOLL, "neutral": False}), _tmap(), "de"))
    assert "Neutrale Verpackung" not in ohne and ohne["Karton"] == "500 Stück"


def test_pdf_ausgeschalteter_schalter_mit_unterfeld_bleibt():
    """Haengt an „Aus“ ein sichtbares Unterfeld, bleibt der Schalter stehen -
    ohne ihn waere das Unterfeld nicht zu verstehen."""
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "bedruckt", "label": "Bedruckt", "type": "toggle", "order": 0},
        {"key": "grund", "label": "Grund", "type": "text", "order": 1,
         "condition": {"field_key": "bedruckt", "values": ["false"]}},
    ]}
    mit = build_template_specs(_item({"bedruckt": False, "grund": "Kunde druckt selbst"}), _tmap(tpl), "de")
    assert mit == [("Bedruckt", "Nein"), ("Grund", "Kunde druckt selbst")]
    # Ohne Wert im Unterfeld faellt der Schalter weg.
    assert build_template_specs(_item({"bedruckt": False, "grund": ""}), _tmap(tpl), "de") == []


def test_rechnungstext_folgt_denselben_regeln():
    """`routes/invoices.build_article_description` (der Beschreibungstext der
    Rechnungsposition) laesst die Bezeichnung und den ausgeschalteten Schalter
    ebenfalls weg."""
    import asyncio

    from routes.invoices import build_article_description

    class Sammlung:
        def __init__(self, doc):
            self.doc = doc

        async def find_one(self, *args, **kwargs):
            return self.doc

    class Db:
        product_settings = Sammlung({})
        product_template_versions = Sammlung(None)
        product_templates = Sammlung(_tpl_ohne_namen("karton"))

    text = asyncio.run(build_article_description(
        _item({"karton": 500, "neutral": False, "hinweis": "Bitte flach packen"}), Db()))
    assert text.splitlines() == ["500", "Hinweis: Bitte flach packen"]


def test_pdf_ohne_neue_angaben_unveraendert():
    """Ein Template ohne Uebersetzung und Einheit ergibt, was es vorher ergab."""
    tpl = {"id": "tpl-1", "version": 1, "fields": [
        {"key": "karton", "label": "Karton", "type": "number", "order": 0},
    ]}
    for sprache in ("de", "en", "tr"):
        assert build_template_specs(_item({"karton": 500}), _tmap(tpl), sprache) == [("Karton", "500")]


# ---------------------------------------------------------------------------
# Gruppe „Weitere Maße“: je Feld gemeinsam oder je Position
# ---------------------------------------------------------------------------

def test_gruppe_teilt_je_feld():
    a = _item(VOLL)
    b = _item({**VOLL, "karton": 250})
    common, je = split_group_specs(
        [a, b], _tmap(), "de", zeilen=lambda p: build_template_lines(p, _tmap(), "de"))
    assert common["Stanzung"] == "Luftloch, Durchmesser 5 mm"
    assert "Karton" not in common
    assert je == [{"Karton": "500 Stück"}, {"Karton": "250 Stück"}]


def test_mail_zeigt_feldnamen():
    from services.email_service import EmailService

    dienst = EmailService()
    dienst.set_templates_data(_tmap())
    anfrage = {"items": [
        {"id": "p1", "position_number": 1, "article_name": "Flachbeutel", "quantity": 10000,
         **_item(VOLL)},
    ]}
    html = dienst.generate_purchase_inquiry_positions_html(anfrage, language="de")
    for zeile in ("<div>Stanzung: Luftloch, Durchmesser 5 mm</div>",
                  "<div>Karton: 500 Stück</div>",
                  "<div>Neutrale Verpackung: Ja</div>",
                  "<div>Liefertermin: 12.03.2027</div>"):
        assert zeile in html, html
    # Je Feld eine eigene Zeile, in der Reihenfolge des Templates.
    assert html.index("Stanzung:") < html.index("Karton:") < html.index("Liefertermin:")

    en = dienst.generate_purchase_inquiry_positions_html(anfrage, language="en")
    assert "<div>Carton: 500 pcs</div>" in en
    assert "Karton" not in en

    # Die versendete Mail zeigt dieselben Zeilen wie die Vorschau.
    mail = dienst.generate_purchase_inquiry_email_html(anfrage, {"name": "Lieferant"}, "de")
    assert "<div>Karton: 500 Stück</div>" in mail
    assert "<div>Stanzung: Luftloch, Durchmesser 5 mm</div>" in mail


def test_mail_gruppe_gemeinsam_oben_abweichend_je_position():
    from services.email_service import EmailService

    dienst = EmailService()
    dienst.set_templates_data(_tmap())
    anfrage = {"items": [
        {"id": "p1", "position_number": 1, "article_name": "Flachbeutel", "group_id": "g",
         "width": 200, "length": 300, **_item(VOLL)},
        {"id": "p2", "position_number": 2, "article_name": "Flachbeutel", "group_id": "g",
         "width": 250, "length": 350, **_item({**VOLL, "karton": 250})},
    ]}
    for html in (dienst.generate_purchase_inquiry_positions_html(anfrage, language="de"),
                 dienst.generate_purchase_inquiry_email_html(anfrage, {"name": "L"}, "de")):
        # Gemeinsames einmal oben, mit Namen ...
        assert html.count("Stanzung: Luftloch, Durchmesser 5 mm") == 1, html
        assert "<div>Stanzung: Luftloch, Durchmesser 5 mm</div>" in html
        # ... das Abweichende bei seiner Position.
        assert html.count("Karton: 500 Stück") == 1
        assert html.count("Karton: 250 Stück") == 1
        assert "<div>Karton:" not in html


# ---------------------------------------------------------------------------
# Modell
# ---------------------------------------------------------------------------

def test_modell_bereinigt_uebersetzungen_und_einheit():
    feld = ProductTemplateField(
        key="karton", label="Karton", type="number",
        translations={"en": " Carton ", "tr": "", "fr": None},
        unit="  Stück ", unit_translations={"en": "pcs"},
    )
    assert feld.translations == {"en": "Carton"}
    assert feld.unit == "Stück"
    assert feld.unit_translations == {"en": "pcs"}

    # Altbestand ohne die Felder, oder mit null, bleibt lesbar.
    alt = ProductTemplateField(key="karton", label="Karton")
    assert alt.translations == {} and alt.unit is None and alt.unit_translations == {}
    null = ProductTemplateField(key="k", label="K", translations=None, unit="", unit_translations=None)
    assert null.translations == {} and null.unit is None and null.unit_translations == {}

    neu = ProductTemplateFieldCreate(label="Karton", type="number", unit="Stück")
    assert neu.unit == "Stück" and neu.translations == {}
    assert FieldLibraryItem(label="Karton", key="karton", unit="Stück").unit == "Stück"


def test_aendern_laesst_ungenanntes_stehen():
    assert ProductTemplateFieldUpdate(label="Neu").dict(exclude_unset=True) == {"label": "Neu"}
    geleert = ProductTemplateFieldUpdate(unit="", translations={}).dict(exclude_unset=True)
    assert geleert == {"unit": None, "translations": {}}


def test_einheit_nur_an_zahlen():
    from routes.product_templates import _build_field_from_create, _einheit_nur_an_zahlen

    zahl = _build_field_from_create(
        ProductTemplateFieldCreate(label="Karton", type="number", unit="Stück",
                                   unit_translations={"en": "pcs"},
                                   translations={"en": "Carton"}), order=0)
    assert (zahl.unit, zahl.unit_translations, zahl.translations) == (
        "Stück", {"en": "pcs"}, {"en": "Carton"})

    text = _build_field_from_create(
        ProductTemplateFieldCreate(label="Hinweis", type="text", unit="Stück",
                                   translations={"en": "Note"}), order=1)
    assert text.unit is None and text.unit_translations == {}
    assert text.translations == {"en": "Note"}      # der Name bleibt uebersetzt

    # Typwechsel: die Einheit geht mit.
    feld = {"type": "date", "unit": "Stück", "unit_translations": {"en": "pcs"}}
    assert _einheit_nur_an_zahlen(feld) == {
        "type": "date", "unit": None, "unit_translations": {}, "show_label_in_mail": True}
