"""
Das Mitarbeiter-Kuerzel ist in Browser und Server dasselbe (seit 2026-11-25).

Die Belegübersichten bilden es in `frontend/src/utils/vertreterKuerzel.js`
(„Torben Andreas" -> „TOA"), der Laufzettel im Backend
(`helpers/laufzettel_pdf.betreuer_kuerzel`). Der Laufzettel nahm bis dahin je
einen Buchstaben aus Vor- und Nachname („TA") - derselbe Mitarbeiter stand
auf dem Ausdruck anders da als in jeder Liste. Heute ruft er
`utils/format.vertreter_kuerzel`, die Regel ist gespiegelt (CLAUDE.md §7).

Der Test gibt **beiden** Seiten dieselben Faelle - die JS-Seite ueber Node
(`_node.js_aufrufen`) aus der echten Datei. Ohne Node wird er uebersprungen.
"""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.format import vertreter_kuerzel  # noqa: E402
from _node import js_aufrufen  # noqa: E402

# (Nutzer, erwartet) - erwartet ist die fachlich richtige Antwort.
FAELLE = [
    ({"first_name": "Torben", "last_name": "Andreas", "email": "t@x.de"}, "TOA"),
    ({"first_name": "nora", "last_name": "fischer"}, "NOF"),
    ({"first_name": "Jürgen", "last_name": "Özdemir"}, "JÜÖ"),          # Umlaute
    ({"first_name": "Ömer", "last_name": "Şahin"}, "ÖMŞ"),
    ({"first_name": "ßabine", "last_name": "Groß"}, "SSAG"),            # ß wird SS, wie im Browser
    ({"first_name": "  Anna \t", "last_name": " Berg "}, "ANB"),   # Leerraum aussen
    ({"first_name": "   ", "last_name": "Berg", "email": "ab@x.de"}, "AB"),  # nur Leerraum = kein Vorname
    ({"first_name": "Al", "last_name": "B"}, "ALB"),
    ({"first_name": "A", "last_name": "B"}, "AB"),
    ({"first_name": "Nora"}, "NOR"),                                     # nur Vorname
    ({"first_name": "Li", "last_name": ""}, "LI"),
    ({"first_name": "Nora", "last_name": None}, "NOR"),
    ({"last_name": "Fischer", "email": "n.fischer@firma.de"}, "N.F"),   # ohne Vorname: E-Mail
    ({"email": "jo@firma.de"}, "JO"),
    ({"email": "ohne-at-zeichen"}, "OHN"),
    ({"email": ""}, ""),
    ({"first_name": None, "last_name": None, "email": None}, ""),        # nichts
    ({}, ""),
    (None, ""),
]


@pytest.mark.parametrize("nutzer, erwartet", FAELLE)
def test_backend_bildet_das_kuerzel(nutzer, erwartet):
    assert vertreter_kuerzel(nutzer) == erwartet


def test_frontend_bildet_dasselbe():
    js = js_aufrufen("utils/vertreterKuerzel.js", "vertreterKuerzel",
                     [[nutzer] for nutzer, _ in FAELLE])
    py = [vertreter_kuerzel(nutzer) for nutzer, _ in FAELLE]
    abweichend = [(n, p, j) for (n, _), p, j in zip(FAELLE, py, js) if p != j]
    assert not abweichend, f"Browser und Server bilden verschiedene Kuerzel: {abweichend}"
    assert js == [e for _, e in FAELLE]


def test_laufzettel_nimmt_die_gemeinsame_regel():
    from routes.helpers import laufzettel_pdf

    for nutzer, erwartet in FAELLE:
        assert laufzettel_pdf.betreuer_kuerzel(nutzer) == erwartet
