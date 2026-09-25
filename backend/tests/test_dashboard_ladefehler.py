"""
Das Dashboard meldet einen Ladefehler (Nachtrag zu AUDIT.md #138).

Scheiterte `GET /dashboard`, schrieb `Dashboard.js` nur eine Zeile in die
Browser-Konsole. Die Seite zeigte dann gar keine Kacheln - genau wie bei einem
Mitarbeiter ohne Leserechte (#131). Niemand konnte unterscheiden, ob es nichts
zu sehen gibt oder ob das Laden gescheitert ist.

Jetzt: Toast ueber `utils/ladefehler`, ein Hinweis auf der Seite mit
„Erneut laden", und ohne Fehler, aber ohne Kennzahlen ein eigener Satz.
Frontend-Tests gibt es keine (CLAUDE.md 8), deshalb ein Sucher ueber die Datei;
den Helfer selbst prueft `test_ladefehler.py` in Node.
"""
import re
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[2] / "frontend" / "src" / "components" / "Dashboard.js"


def _quelle():
    return DASHBOARD.read_text(encoding="utf-8")


def _catch_block(quelle):
    treffer = re.search(r"catch \(error\) \{(.*?)\n    \}", quelle, re.S)
    assert treffer, "catch-Zweig beim Laden nicht gefunden"
    return treffer.group(1)


def test_der_fehler_wird_gemeldet_nicht_nur_geloggt():
    block = _catch_block(_quelle())
    assert "ladefehler(toast" in block, "kein Toast"
    assert "setLadeFehler(true)" in block, "die Seite erfaehrt nichts vom Fehler"
    assert "console.error" not in block


def test_die_seite_zeigt_den_fehler_und_laesst_neu_laden():
    quelle = _quelle()
    assert 'data-testid="dashboard-ladefehler"' in quelle
    assert re.search(r"ladeFehler && \(.*?onClick=\{fetchDashboardStats\}", quelle, re.S), \
        "kein Knopf zum erneuten Laden"
    assert "setLadeFehler(false)" in quelle, "ein erfolgreicher zweiter Versuch muss den Hinweis raeumen"


def test_keine_kennzahlen_ist_etwas_anderes_als_ein_fehler():
    quelle = _quelle()
    assert re.search(r"!ladeFehler && statCards\.length === 0", quelle)
    assert 'data-testid="dashboard-ohne-kennzahlen"' in quelle


def test_die_kacheln_behalten_ihre_testids():
    assert "data-testid={stat.onClick ? `dashboard-card-${stat.index}` : undefined}" in _quelle()
