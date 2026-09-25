"""
Bedingte Felder: Maske und PDF entscheiden gleich (AUDIT.md #124).

Ob ein bedingtes Template-Feld sichtbar ist, entscheidet das Frontend in
`shared/templateValueFormat.evaluateCondition` und das Backend in
`template_renderer.is_field_visible` (CLAUDE.md §5.1: gespiegelt). Das
Frontend verglich `String(wert)` gegen die Ausloeser als Text, das Backend
`str(wert)` gegen die rohen Ausloeser. Drei Faelle liefen auseinander - die
Maske zeigte ein Feld, das im PDF fehlte, oder umgekehrt:

* ein ganzzahliger Kommawert (`2.0`): `str` schreibt "2.0", `String` "2";
* ein als Zahl gespeicherter Ausloeser (Altbestand, Template-Versionen);
* ein Ausloeser "True" bei einem Ja/Nein-Feld: nur das Backend verglich ohne
  Gross-/Kleinschreibung.

Der Test ruft **beide** Seiten mit denselben Faellen auf - die JS-Seite ueber
Node (`_node.js_aufrufen`), nicht ueber eine Nachbildung.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from services.template_renderer import bedingungs_text, is_field_visible  # noqa: E402
from _node import js_aufrufen  # noqa: E402


def _feld(*ausloeser):
    return {"key": "kind", "condition": {"field_key": "eltern", "values": list(ausloeser)}}


# (Feld, Werte, erwartet) - erwartet ist die fachlich richtige Antwort.
FAELLE = [
    (_feld("2"), {"eltern": 2.0}, True),             # Kommawert aus der Datenbank
    (_feld("2"), {"eltern": 2}, True),
    (_feld(2), {"eltern": "2"}, True),               # Ausloeser als Zahl
    (_feld(2), {"eltern": ["1", "2"]}, True),
    (_feld("2.5"), {"eltern": 2.5}, True),
    (_feld("true"), {"eltern": True}, True),
    (_feld("True"), {"eltern": True}, True),         # Ausloeser gross geschrieben
    (_feld("false"), {"eltern": False}, True),
    (_feld("true"), {"eltern": False}, False),
    (_feld("rot"), {"eltern": {"primary": "rot", "alternatives": ["blau"]}}, True),
    (_feld("blau"), {"eltern": {"primary": "rot", "alternatives": ["blau"]}}, False),
    (_feld("rot"), {"eltern": ["gruen", "rot"]}, True),
    (_feld("rot"), {"eltern": []}, False),
    (_feld("rot"), {"eltern": ""}, False),
    (_feld("rot"), {"eltern": None}, False),
    (_feld("rot"), {}, False),
    (_feld("0"), {"eltern": 0}, True),
    (_feld(), {"eltern": "egal"}, True),             # ohne Ausloeser immer sichtbar
    ({"key": "kind"}, {}, True),                     # ohne Bedingung
    (_feld("Rot"), {"eltern": "rot"}, False),        # Text bleibt exakt
]


@pytest.mark.parametrize("feld, werte, erwartet", FAELLE)
def test_backend_entscheidet_richtig(feld, werte, erwartet):
    assert is_field_visible(feld, werte) is erwartet


def test_frontend_entscheidet_wie_das_backend():
    js = js_aufrufen("components/shared/templateValueFormat.js", "evaluateCondition",
                     [[feld, werte] for feld, werte, _ in FAELLE])
    abweichend = [
        (feld["condition"]["values"] if "condition" in feld else None, werte, py, j)
        for (feld, werte, _), py, j in zip(FAELLE, (is_field_visible(f, w) for f, w, _ in FAELLE), js)
        if py != j
    ]
    assert not abweichend, f"Maske und PDF entscheiden verschieden: {abweichend}"
    assert js == [e for _, _, e in FAELLE]


@pytest.mark.parametrize("wert", [None, True, False, 0, 2, 2.0, 2.5, -1.0, "2.0", "abc", 1e15])
def test_textform_gleich(wert):
    (js,) = js_aufrufen("components/shared/templateValueFormat.js", "conditionText", [[wert]])
    assert bedingungs_text(wert) == js
