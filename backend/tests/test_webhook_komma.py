"""Zahlen an die Make-Webhooks gehen als Text mit Komma (seit 2026-09-28).

Preiskalkulation: bis 2026-09-28 gingen nur `druckkosten` und
`extra_beutel_wert` als "12,5", alle anderen Zahlen (Maße, Stärken,
`…_wert`, EK, Menge, RPT) als Zahl mit Punkt. Transport: der Dialog im
Browser schickte `gewicht_kg` schon als "12,50", die automatische
Kalkulation im Backend (Schnellbestellung) als 12.5. Jetzt überall Text mit
Komma. `calcUtils.js` wird über Node aus der echten Datei geladen.
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from _node import js_aufrufen  # noqa: E402
from utils.format import komma_text  # noqa: E402

CALC = {
    "folientyp": "FLACHBEUTEL", "material": "LDPE", "material_staerke": "12.5",
    "verbund_materialien": [{"material": "PET", "staerke": 12}, {"material": "PE", "staerke": ""}],
    "masse_breite": 120, "masse_laenge": "250.5",
    # Altbestand: bis 2026-12-04 standen die Maße zusätzlich so in der
    # Kalkulation und gingen unverändert raus. Sie zählen nicht mehr.
    "masse_bodenfalte": "40", "masse_header": None, "masse_seitentasche": "80",
    "masse_falten": "", "masse_klappe": "99",
    "verschnitt": True, "verschnitt_wert": "2.5",
    "seitentasche": True, "seitentasche_wert": "0.125",
    "bodenfalte": False, "bodenfalte_wert": "40",
    "falten": True, "falten_wert": "",
    "header": False, "header_wert": "15",
    "breite_unten": True, "breite_unten_wert": "80.75",
    "klappe": True, "klappe_wert": "1234.5",
    "quotation": "88.5", "menge": "10000", "druckkosten": "150.5",
    "rpt_menge_val": "25000", "rpt_ek_preis": "91.25",
}


def _payload():
    return js_aufrufen("components/purchase/inquiry/calcUtils.js", "buildCalcPayload",
                       [[{"position_number": 1, "article_name": "TEST"}, CALC]])[0]


def test_preiskalkulation_zahlen_mit_komma():
    p = _payload()
    erwartet = {
        "material_staerke": "12,5",
        "masse_breite": "120", "masse_laenge": "250,5", "masse_breite_unten": "80,75",
        "masse_bodenfalte": "0", "masse_header": "0", "masse_seitentasche": "0,125",
        "masse_falten": "0", "masse_klappe": "1234,5",
        "verschnitt_wert": "2,5", "seitentasche_wert": "0,125", "bodenfalte_wert": "0",
        "falten_wert": "0", "header_wert": "0", "breite_unten_wert": "80,75",
        "quotation": "88,5", "menge": "10000", "druckkosten": "150,5",
        "rpt_menge_1": "25000", "rpt_ek_preis": "91,25",
    }
    assert {k: p[k] for k in erwartet} == erwartet
    assert p["verbund_materialien"] == [{"material": "PET", "staerke": "12"},
                                        {"material": "PE", "staerke": "0"}]


def test_masse_folgen_haken_und_zahl():
    """Make rechnet mit ``masse_…``. Die Felder kommen aus Haken und Zahl des
    Dialogs (``calcUtils.MASS_OPTIONEN``), nicht aus einem zweiten, versteckten
    Wert (seit 2026-12-04): Seitentasche 80 abgewählt und Falten 40 ergänzt
    ging vorher als Seitentasche 80 ohne Falten raus."""
    calc = {**CALC, "seitentasche": False, "seitentasche_wert": "80", "masse_seitentasche": 80,
            "falten": True, "falten_wert": "40", "masse_falten": "", "klappe": False}
    p = js_aufrufen("components/purchase/inquiry/calcUtils.js", "buildCalcPayload",
                    [[{"position_number": 1, "article_name": "TEST"}, calc]])[0]
    assert (p["seitentasche"], p["seitentasche_wert"], p["masse_seitentasche"]) == (False, "0", "0")
    assert (p["falten"], p["falten_wert"], p["masse_falten"]) == (True, "40", "40")
    assert p["masse_klappe"] == "0"
    # Jedes Maß mit Haken hat sein masse_-Feld im Payload.
    assert {"masse_seitentasche", "masse_bodenfalte", "masse_falten", "masse_header",
            "masse_breite_unten", "masse_klappe"} <= set(p)


def test_keine_zahl_mit_punkt_mehr():
    """Jede Zahl im Payload ist Text - bis auf die Positionsnummer (eine
    Kennung, keine Größe) und die Schalter."""
    p = _payload()
    zahlen = [k for k, v in p.items()
              if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "position_number"]
    assert not zahlen, zahlen
    assert not [k for k, v in p.items() if isinstance(v, str) and re.fullmatch(r"-?\d+\.\d+", v)]


def test_varianten_zweig_im_dialog():
    """AllCalcModal schickt je Preiszeile deren Kalkulationswerte (seit
    2026-11-27 ueber `calcUtils.zeilenPayload`, CLAUDE.md 5.4) - Staerken,
    Menge und Quotation ebenfalls als Text mit Komma."""
    eingaben = {"material": "HDPE", "material_staerke": "12.5", "menge": "20000",
                "quotation": "77.25", "verbund_materialien": [{"material": "PET", "staerke": "8.5"}]}
    p = js_aufrufen("components/purchase/inquiry/calcUtils.js", "zeilenPayload",
                    [[{**CALC, "position_number": 1, "article_name": "TEST"}, eingaben]])[0]
    assert {k: p[k] for k in ("material", "material_staerke", "menge", "quotation")} == {
        "material": "HDPE", "material_staerke": "12,5", "menge": "20000", "quotation": "77,25"}
    assert p["verbund_materialien"] == [{"material": "PET", "staerke": "8,5"}]
    assert p["masse_laenge"] == "250,5"          # der Rest wie die Position
    quelle = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
              / "purchase" / "inquiry" / "AllCalcModal.js").read_text(encoding="utf-8")
    assert "zeilenPayload(form," in quelle


def test_komma_text():
    assert komma_text(12.5) == "12,50"
    assert komma_text(1234.567) == "1234,57"
    assert komma_text(None) == "0,00"
    assert komma_text("abc") == "0,00"


def test_automatische_transportkalkulation_mit_komma():
    """Die Schnellbestellung ruft den Transport-Webhook im Backend; dort ging
    gewicht_kg als Zahl mit Punkt, im Dialog als "12,50"."""
    quelle = (Path(__file__).resolve().parents[1] / "routes" / "purchase.py").read_text(encoding="utf-8")
    i = quelle.index("async def _auto_calculate_transport")
    rumpf = quelle[i:quelle.index("\nasync def ", i + 10) if "\nasync def " in quelle[i + 10:] else None]
    assert '"gewicht_kg": komma_text(c["gewicht_kg"])' in rumpf
