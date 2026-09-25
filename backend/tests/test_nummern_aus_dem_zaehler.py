"""
Belegnummern kommen nie aus dem Bestand (CLAUDE.md 5.3, AUDIT.md #66).

"Hoechste vorhandene Nummer + 1" und "Anzahl + 1" vergeben nach einer
Loeschung eine Nummer erneut und erzeugen bei gleichzeitigen Anfragen
Dubletten. Alle Belegarten ziehen ihre Nummer deshalb aus `number_counters`.
Der Lieferschein war bis 2026-09-24 die Ausnahme.

Reiner Sucher ueber den Quelltext, keine Datenbank: er haelt fest, dass das
Muster nicht zurueckkommt - auch nicht in einer neuen Belegart.
"""
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ORDNER = ("routes", "services", "utils")

#: `.sort("<irgendwas>_number", -1)` - das Maximum einer Belegnummer lesen.
MAXIMUM = re.compile(r'\.sort\(\s*"[a-z_]*_number"\s*,\s*-1\s*\)')
#: `count_documents(...) + 1` - die naechste Nummer aus der Anzahl ableiten.
ANZAHL = re.compile(r'count_documents\([^)]*\)\s*\+\s*1')


def _treffer(muster) -> list:
    funde = []
    for ordner in ORDNER:
        for datei in sorted((BACKEND / ordner).rglob("*.py")):
            for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
                if muster.search(zeile):
                    funde.append(f"{datei.relative_to(BACKEND)}:{nr}: {zeile.strip()}")
    return funde


def test_keine_nummer_aus_dem_maximum():
    assert _treffer(MAXIMUM) == []


def test_keine_nummer_aus_der_anzahl():
    assert _treffer(ANZAHL) == []


def test_lieferschein_hat_einen_zaehler():
    """Der Generator steht dort, wo alle anderen stehen, und der alte Weg im
    Logistik-Dienst delegiert nur noch."""
    numbering = (BACKEND / "routes/helpers/numbering.py").read_text(encoding="utf-8")
    assert re.search(r'async def generate_delivery_note_number\(\)[\s\S]*?'
                     r'_next_for\("delivery_note"', numbering)

    dienst = (BACKEND / "services/logistics_service.py").read_text(encoding="utf-8")
    rumpf = dienst.split("async def generate_delivery_note_number(db)", 1)[1]
    rumpf = rumpf.split("\nasync def ", 1)[0]
    assert "numbering import generate_delivery_note_number" in rumpf
    assert "delivery_notes.find" not in rumpf
