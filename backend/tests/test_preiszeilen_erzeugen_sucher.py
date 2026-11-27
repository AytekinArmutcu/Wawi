"""
Preiszeilen der Einkaufsanfrage entstehen an einer Stelle (Preis je
Kombination, Schritt B, CLAUDE.md 5.4).

`generateVariants` (VariantsTable.js) und `variantenZuStaffeln` bauten bis
2026-11-27 je eine eigene Fassung mit eigenen Schluesseln aus Template-Texten
(`${material}_${material_thickness}_${quantity}`,
`${material}_${thickness}|${supplier_id}`): ohne Verbund, ohne Druck, die
Staerke als roher Text. Seitdem rufen beide
`shared/preiszeilenErzeugen.preiszeilenDerPosition`, und die Schluessel kommen
ausschliesslich aus `utils/preiszeilen`.

Dieser Sucher meldet einen Rueckfall: zwei Platzhalter eines Template-Textes,
von denen der erste ein Spezifikations- oder Mengenfeld ist, verbunden mit
`_`, `|` oder `#` (ein Doppelpunkt steht in Anzeigetexten wie
„ldpe 40 µ: EK (…)“ und zaehlt deshalb nicht).
"""
import re
from pathlib import Path

import pytest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

DATEIEN = [
    FRONTEND / "components" / "purchase" / "inquiry" / "VariantsTable.js",
    FRONTEND / "components" / "purchase" / "inquiry" / "variantenZuStaffeln.js",
    FRONTEND / "components" / "purchase" / "purchase-inquiries" / "positionenZumSpeichern.js",
    FRONTEND / "components" / "shared" / "preiszeilenErzeugen.js",
    FRONTEND / "components" / "shared" / "preiszeilenGruppen.js",
    # Schritt C: Angebotsformular, Abgleich der Detailseite, Hinweis des PDFs
    FRONTEND / "components" / "sales" / "quote" / "form" / "useQuoteForm.js",
    FRONTEND / "components" / "sales" / "quote" / "zeilenAbgleich.js",
    FRONTEND / "components" / "sales" / "quote" / "pdfStaffeln.js",
    FRONTEND / "components" / "sales" / "quote" / "QuoteItemCard.js",
]

#: `${…material…}_${`, `${…quantity…}|${` usw.
SCHLUESSELBAU = re.compile(
    r"\$\{[^}]*\b(?:material\w*|\w*[Ss]chluessel|quantity|supplier_id|print_\w+|color_count|thickness)\b[^}]*\}"
    r"\s*[_|#]\s*\$\{")


def treffer(quelle: str) -> list:
    return [m.group(0) for m in SCHLUESSELBAU.finditer(quelle)]


@pytest.mark.parametrize("datei", DATEIEN, ids=lambda d: d.name)
def test_keine_eigene_schluesselbildung(datei):
    assert not treffer(datei.read_text(encoding="utf-8")), datei.name


def test_erzeugung_an_einer_stelle():
    for datei in DATEIEN[:2]:
        assert "preiszeilenDerPosition(" in datei.read_text(encoding="utf-8"), datei.name
    erzeugen = DATEIEN[3].read_text(encoding="utf-8")
    assert "from '../../utils/preiszeilen'" in erzeugen
    assert "kombinationen(" in erzeugen


def test_sucher_erkennt_die_alten_schluessel():
    """Gegenprobe mit den Schluesseln von vor 2026-11-27."""
    alt = (
        "const key = `${v.material}_${v.material_thickness}_${v.quantity}`;\n"
        "const kombiSchluessel = (v) => `${materialSchluessel(v)}|${v.supplier_id || ''}`;\n"
        "const k = `${mat.material}_${mat.material_thickness}_${qty}`;\n"
    )
    assert len(treffer(alt)) == 3
    assert not treffer("const t = `${menge.toLocaleString('de-DE')} Stk`;")
    assert not treffer("const t = `${materialText(tz.material)}: ${felder.join(', ')}`;")
