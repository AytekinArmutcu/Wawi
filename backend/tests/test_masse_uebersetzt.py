"""Die weiteren Masse (Bodenfalte, Header, Seitentasche ...) stehen auf den
englischen und tuerkischen Belegen in der Belegsprache (CLAUDE.md 5.5g).

Bis 2026-10-22 waren die Bezeichnungen fest deutsch: eine Bestellung nach
Ostasien las "Bodenfalte: 80 mm". Reine Unit-Tests ueber den `pdf_service`,
dazu ein Sucher, dass jeder Beleg mit Sprache sie durchreicht.
"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-masse")
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from services import pdf_service as PS  # noqa: E402
from services.pdf_service import EXTRA_DIM_FIELDS, extra_dim_label  # noqa: E402
from utils.format import masslegende  # noqa: E402

POSITION = {"width": 200, "length": 300, "bottom_fold": 80, "header_size": 34,
            "side_pocket": 40, "bottom_width": 120, "folds": 2, "flap": 15}


def test_jedes_feld_hat_drei_sprachen():
    for feld, labels in EXTRA_DIM_FIELDS:
        assert set(labels) == {"de", "en", "tr"}, feld
        assert all(labels.values()), feld


@pytest.mark.parametrize("sprache, bodenfalte, seitentasche", [
    ("de", "Bodenfalte", "Seitentasche"),
    ("en", "Bottom gusset", "Side gusset"),
    ("tr", "Taban körüğü", "Yan körük"),
])
def test_bezeichnung_in_der_belegsprache(sprache, bodenfalte, seitentasche):
    """Die Bezeichnungen stehen seit 2026-12-09 in der Legende unter der
    Masszeile (vorher je Mass eine Zeile „Bodenfalte: 80 mm“)."""
    legende = masslegende(POSITION, sprache).split(" + ")
    assert bodenfalte in legende and seitentasche in legende
    assert extra_dim_label("bottom_fold", sprache) == bodenfalte


def test_deutsch_bleibt_die_vorgabe():
    """Ohne Sprache und bei einer unbekannten Sprache wie bisher deutsch."""
    assert masslegende(POSITION) == masslegende(POSITION, "de") == masslegende(POSITION, "xx")
    assert "Bodenfalte" in masslegende(POSITION)
    assert PS._masse_specs(POSITION) == PS._masse_specs(POSITION, "de")
    assert extra_dim_label("gibt_es_nicht", "en") == "gibt_es_nicht"


def test_spezifikation_nimmt_die_sprache():
    """`_build_item_specs` reicht die Belegsprache durch - der Weg von AB,
    Bestellung, Lieferschein, Rechnung, Gutschrift und Storno."""
    def specs(sprache):
        return " | ".join(PS._build_item_specs(
            dict(POSITION, material="ldpe"), {}, sprache, {}, {}))
    for sprache in ("de", "en", "tr"):
        assert "200 x 300 + 120 + 80 + 34 + 40 + 2 + 15 mm" in specs(sprache)
    assert "Bodenfalte" in specs("de")
    assert "Bottom gusset" in specs("en") and "Bodenfalte" not in specs("en")
    assert "Taban körüğü" in specs("tr") and "Bodenfalte" not in specs("tr")


def test_jeder_aufruf_mit_sprache_reicht_sie_durch():
    """Sucher: Masszeile und Legende bekommen ueberall dort die Sprache, wo
    der Beleg eine hat. Nur der Laufzettel (nur deutsch) ruft ohne."""
    quelle = (BACKEND / "services" / "pdf_service.py").read_text(encoding="utf-8")
    assert "_build_extra_dims" not in quelle       # abgeloest durch `_masse_specs`
    assert re.findall(r"self\._masse_specs\(([^)]*)\)", quelle) == ["item, language"]
    for funktion in ("masszeile", "masslegende"):
        aufrufe = re.findall(rf"(?<![\w.]){funktion}\(([^)]*)\)", quelle)
        assert len(aufrufe) >= 3, funktion
        ohne_sprache = [a for a in aufrufe if "," not in a]
        assert len(ohne_sprache) <= 1, (funktion, ohne_sprache)
