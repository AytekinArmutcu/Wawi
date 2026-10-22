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

POSITION = {"width": 200, "length": 300, "bottom_fold": 80, "header_size": 34,
            "side_pocket": 40, "bottom_width": 120, "folds": 2, "flap": 15}


def test_jedes_feld_hat_drei_sprachen():
    for feld, labels in EXTRA_DIM_FIELDS:
        assert set(labels) == {"de", "en", "tr"}, feld
        assert all(labels.values()), feld


@pytest.mark.parametrize("sprache, bodenfalte, seitentasche", [
    ("de", "Bodenfalte: 80 mm", "Seitentasche: 40 mm"),
    ("en", "Bottom gusset: 80 mm", "Side gusset: 40 mm"),
    ("tr", "Taban körüğü: 80 mm", "Yan körük: 40 mm"),
])
def test_bezeichnung_in_der_belegsprache(sprache, bodenfalte, seitentasche):
    zeilen = PS._build_extra_dims(POSITION, sprache)
    assert bodenfalte in zeilen and seitentasche in zeilen
    assert extra_dim_label("bottom_fold", sprache) == bodenfalte.split(":")[0]


def test_deutsch_bleibt_die_vorgabe():
    """Ohne Sprache und bei einer unbekannten Sprache wie bisher deutsch."""
    assert PS._build_extra_dims(POSITION) == PS._build_extra_dims(POSITION, "de")
    assert PS._build_extra_dims(POSITION, "xx") == PS._build_extra_dims(POSITION, "de")
    assert "Bodenfalte: 80 mm" in PS._build_extra_dims(POSITION)
    assert extra_dim_label("gibt_es_nicht", "en") == "gibt_es_nicht"


def test_spezifikation_nimmt_die_sprache():
    """`_build_item_specs` reicht die Belegsprache durch - der Weg von AB,
    Bestellung, Lieferschein, Rechnung, Gutschrift und Storno."""
    def specs(sprache):
        return " | ".join(PS._build_item_specs(
            dict(POSITION, material="ldpe"), {}, sprache, {}, {}))
    assert "Bodenfalte: 80 mm" in specs("de")
    assert "Bottom gusset: 80 mm" in specs("en") and "Bodenfalte" not in specs("en")
    assert "Taban körüğü: 80 mm" in specs("tr") and "Bodenfalte" not in specs("tr")


def test_jeder_aufruf_mit_sprache_reicht_sie_durch():
    """Sucher: `_build_extra_dims` bekommt ueberall dort die Sprache, wo der
    Beleg eine hat. Nur die Pickliste (nur deutsch) ruft ohne."""
    quelle = (BACKEND / "services" / "pdf_service.py").read_text(encoding="utf-8")
    aufrufe = re.findall(r"self\._build_extra_dims\(([^)]*)\)", quelle)
    assert len(aufrufe) >= 3
    ohne_sprache = [a for a in aufrufe if "," not in a]
    assert len(ohne_sprache) <= 1, ohne_sprache
