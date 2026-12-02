"""
Das Dashboard meldet einen Ladefehler (Nachtrag zu AUDIT.md #138).

Scheiterte `GET /dashboard`, schrieb `Dashboard.js` nur eine Zeile in die
Browser-Konsole. Die Seite zeigte dann gar keine Kacheln - genau wie bei einem
Mitarbeiter ohne Leserechte (#131). Niemand konnte unterscheiden, ob es nichts
zu sehen gibt oder ob das Laden gescheitert ist.

Jetzt: Toast ueber `utils/ladefehler`, ein Hinweis auf der Seite mit
„Erneut laden", und ohne Fehler, aber ohne Kennzahlen ein eigener Satz.

Seit den Dashboards je Bereich (2026-12-02) laedt `dashboard/useDashboard.js`,
`Dashboard.js` ist nur noch die Huelle. Das Verhalten pruefen die Vitest-Tests
in `Dashboard.test.js`; dieser Sucher haelt die Bausteine im Quelltext fest,
damit sie auch ohne Frontend-Lauf nicht verschwinden.
"""
import re
from pathlib import Path

KOMPONENTEN = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
DASHBOARD = KOMPONENTEN / "Dashboard.js"
HOOK = KOMPONENTEN / "dashboard" / "useDashboard.js"


def _catch_bloecke(quelle):
    bloecke = re.findall(r"catch \(error\) \{(.*?)\n    \}", quelle, re.S)
    assert bloecke, "catch-Zweig beim Laden nicht gefunden"
    return bloecke


def test_der_fehler_wird_gemeldet_nicht_nur_geloggt():
    for block in _catch_bloecke(HOOK.read_text(encoding="utf-8")):
        assert "ladefehler(toast" in block, "kein Toast"
        assert "setLadeFehler(true)" in block, "die Seite erfaehrt nichts vom Fehler"
        assert "console.error" not in block


def test_die_seite_zeigt_den_fehler_und_laesst_neu_laden():
    quelle = DASHBOARD.read_text(encoding="utf-8")
    assert 'data-testid="dashboard-ladefehler"' in quelle
    assert re.search(r"ladeFehler && \(.*?onClick=\{d\.erneutLaden\}", quelle, re.S), \
        "kein Knopf zum erneuten Laden"
    assert "setLadeFehler(false)" in HOOK.read_text(encoding="utf-8"), \
        "ein erfolgreicher zweiter Versuch muss den Hinweis raeumen"


def test_keine_kennzahlen_ist_etwas_anderes_als_ein_fehler():
    quelle = DASHBOARD.read_text(encoding="utf-8")
    assert re.search(r"!d\.ladeFehler && d\.bereiche !== null && reiter\.length === 0", quelle)
    assert 'data-testid="dashboard-ohne-kennzahlen"' in quelle
