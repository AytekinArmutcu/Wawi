"""
Verbundmaterialien in der Mail der Einkaufsanfrage (seit 2026-11-25).

Die Materialzeile der Mail (`email_service._format_material_chunk`) kannte nur
Material, Staerke und Optik. ``compound_materials`` las sie nicht: fuer
„LDPE 50 µ + PET 12 µ“ bekam der Lieferant „LDPE 50 µ, glänzend“ und
kalkulierte das falsche Material - in der Hauptzeile und in jeder Alternative.
Die PDFs machten es richtig (`pdf_service._material_text`, Optik vor dem
Verbund, nur Eintraege mit Material **und** Staerke).

Dazu die Gruppen „Weitere Maße“ (`group_id`): die Mail zeigte die Materialzeile
der ersten Position fuer alle. Zwei Positionen mit gleichem Grundmaterial,
aber anderem Verbund standen so unter einem Material.

Geprueft ueber die HTML-Erzeuger und die Vorschau - nie `send-email`
(CLAUDE.md 5.9).
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from services.email_service import EmailService  # noqa: E402

PS = {
    "material_types": [
        {"value": "ldpe", "label": "LDPE", "translations": {"en": "LDPE", "tr": "AYPE"}},
        {"value": "pet", "label": "PET", "translations": {"en": "PET film", "tr": "PET film TR"}},
        {"value": "alu", "label": "Aluminium", "translations": {"en": "Aluminium foil", "tr": "Alüminyum"}},
        {"value": "boese", "label": "<b>Böse</b>", "translations": {}},
    ],
    "material_look_options": [
        {"value": "glossy", "label": "glänzend", "translations": {"en": "glossy", "tr": "parlak"}},
    ],
}


def _position(**felder):
    pos = {"id": "p1", "position_number": 1, "article_name": "Flachbeutel",
           "width": 100, "length": 200, "quantity": 5000,
           "material": "ldpe", "material_thickness": 50, "material_look": "glossy"}
    pos.update(felder)
    return pos


def _mail(positionen, sprache="de"):
    anfrage = {"inquiry_number": "EA-2026-00099", "items": positionen}
    return EmailService().generate_purchase_inquiry_email_html(
        anfrage, None, sprache, product_settings=PS)


def _auswahl(positionen, sprache="de"):
    anfrage = {"inquiry_number": "EA-2026-00099", "items": positionen}
    return EmailService().generate_purchase_inquiry_positions_html(
        anfrage, sprache, product_settings=PS)


ZWEI = [{"material": "pet", "thickness": 12}, {"material": "alu", "thickness": 9}]


@pytest.mark.parametrize("erzeuger", [_mail, _auswahl])
@pytest.mark.parametrize("sprache, eins, zwei", [
    ("de", "LDPE 50 µ, glänzend + PET 12 µ",
     "LDPE 50 µ, glänzend + PET 12 µ + Aluminium 9 µ"),
    ("en", "LDPE 50 µ, glossy + PET film 12 µ",
     "LDPE 50 µ, glossy + PET film 12 µ + Aluminium foil 9 µ"),
    ("tr", "AYPE 50 µ, parlak + PET film TR 12 µ",
     "AYPE 50 µ, parlak + PET film TR 12 µ + Alüminyum 9 µ"),
])
def test_verbund_steht_in_der_materialzeile(erzeuger, sprache, eins, zwei):
    assert eins in erzeuger([_position(compound_materials=ZWEI[:1])], sprache)
    assert zwei in erzeuger([_position(compound_materials=ZWEI)], sprache)


def test_alternative_mit_eigenem_verbund():
    html = _mail([_position(compound_materials=ZWEI[:1], material_alternatives=[
        {"material": "ldpe", "material_thickness": 60,
         "compound_materials": [{"material": "alu", "thickness": 7}]},
    ])], "en")
    assert ("LDPE 50 µ, glossy + PET film 12 µ <b>alternatively</b> "
            "LDPE 60 µ + Aluminium foil 7 µ") in html


def test_eintrag_ohne_staerke_oder_material_faellt_weg():
    html = _mail([_position(compound_materials=[
        {"material": "pet", "thickness": None}, {"material": "pet", "thickness": 0},
        {"material": "", "thickness": 12}, {"material": "alu", "thickness": 9}, "kaputt",
    ])])
    assert "LDPE 50 µ, glänzend + Aluminium 9 µ" in html
    assert "PET" not in html


def test_ohne_verbund_unveraendert():
    """Gegenprobe: die Zeile wie vor 2026-11-25."""
    for verbund in (None, []):
        html = _mail([_position(compound_materials=verbund)])
        assert "<div>LDPE 50 µ, glänzend</div>" in html


def test_verbund_ohne_grundmaterial():
    html = _mail([_position(material=None, material_thickness=None, material_look=None,
                            compound_materials=ZWEI[:1])])
    # Wie im PDF (`_material_text`): ohne Grundmaterial bleibt „+ PET 12 µ“.
    assert "<div>+ PET 12 µ</div>" in html


def test_markup_im_materialnamen_escaped():
    html = _mail([_position(compound_materials=[{"material": "boese", "thickness": 5},
                                                {"material": "<i>x</i>", "thickness": 5}])])
    assert "&lt;b&gt;Böse&lt;/b&gt; 5 µ" in html
    assert "&lt;I&gt;X&lt;/I&gt; 5 µ" in html or "&lt;i&gt;x&lt;/i&gt; 5 µ" in html
    assert "<b>Böse</b>" not in html and "<i>x</i>" not in html


def test_schmueckung_bleibt_am_grundmaterial():
    html = _mail([_position(compound_materials=ZWEI[:1],
                            decorations={"material": "(Kundenqualität)"})])
    assert "LDPE 50 µ (Kundenqualität), glänzend + PET 12 µ" in html


@pytest.mark.parametrize("erzeuger", [_mail, _auswahl])
def test_gruppe_mit_verschiedenem_verbund(erzeuger):
    """„Weitere Maße“: gleiches Grundmaterial, anderer Verbund - jede Position
    nennt ihr Material, keine gemeinsame Zeile der ersten."""
    html = erzeuger([
        _position(id="a", group_id="g1", compound_materials=ZWEI[:1]),
        _position(id="b", position_number=2, group_id="g1", width=300, length=400,
                  compound_materials=[{"material": "alu", "thickness": 9}]),
    ])
    assert "LDPE 50 µ, glänzend + PET 12 µ" in html
    assert "LDPE 50 µ, glänzend + Aluminium 9 µ" in html
    a, b = html.index("100 x 200 mm"), html.index("300 x 400 mm")
    assert a < html.index("+ PET 12 µ") < b < html.index("+ Aluminium 9 µ"), \
        "das Material steht an der jeweiligen Position"


@pytest.mark.parametrize("erzeuger", [_mail, _auswahl])
def test_gruppe_mit_gleichem_material_bleibt_gemeinsam(erzeuger):
    html = erzeuger([
        _position(id="a", group_id="g1", compound_materials=ZWEI[:1]),
        _position(id="b", position_number=2, group_id="g1", width=300, length=400,
                  compound_materials=ZWEI[:1]),
    ])
    assert html.count("LDPE 50 µ, glänzend + PET 12 µ") == 1
    assert html.index("LDPE 50 µ, glänzend + PET 12 µ") < html.index("100 x 200 mm")


# ---------------------------------------------------------------------------
# Direktanlage der Einkaufsanfrage mit Verbund (seit 2026-11-25)
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_direktanlage_mit_verbund_steht_in_der_mail():
    """`POST /purchase-inquiries` (wie das Formular „Neue Einkaufsanfrage“)
    speichert `compound_materials` an der Position; die Mail-Vorschau nennt
    ihn. Nur die Vorschau - nie `send-email` (CLAUDE.md 5.9)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _testdaten import TIMEOUT, Testdaten, sitzung

    daten = Testdaten(sitzung(), "TEST_Verbund")
    try:
        lieferant = daten.lieferant()
        verbund = [{"material": "PET", "thickness": 12}, {"material": "ALUFOLIE", "thickness": 9}]
        ea = daten.einkaufsanfrage(positionen=[daten.position(
            daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
            compound_materials=verbund, staffed_prices=[{"quantity": 5000}])])
        gelesen = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")
        assert gelesen["items"][0]["compound_materials"] == verbund
        r = daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/email-preview",
                         json={"language": "de", "filter_supplier_id": lieferant["id"]},
                         timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        assert "+ PET 12 µ + ALUFOLIE 9 µ" in r.json()["html"]
    finally:
        daten.aufraeumen()
