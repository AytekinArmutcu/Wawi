"""
Das Jahr in der Belegnummer ist das deutsche Kalenderjahr (AUDIT.md #126).

`numbering.py` nahm `datetime.now().year` - die Containerzeit, und die steht
auf UTC. In der ersten Stunde des neuen Jahres bekam ein Beleg deutscher Zeit
noch die Vorjahresnummer, und der Jahreszaehler lief im alten Jahr weiter.
"""
import ast
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import numbering  # noqa: E402
from routes.helpers.numbering import belegjahr  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
UTC = timezone.utc


@pytest.mark.parametrize("utc,erwartet", [
    (datetime(2026, 12, 31, 22, 59, tzinfo=UTC), 2026),   # 23:59 in Berlin
    (datetime(2026, 12, 31, 23, 0, tzinfo=UTC), 2027),    # 00:00 in Berlin - der Kern
    (datetime(2026, 12, 31, 23, 30, tzinfo=UTC), 2027),
    (datetime(2027, 1, 1, 0, 30, tzinfo=UTC), 2027),
    (datetime(2026, 7, 1, 23, 30, tzinfo=UTC), 2026),     # Sommerzeit verschiebt kein Jahr
    (datetime(2026, 1, 1, 0, 0, tzinfo=UTC), 2026),
])
def test_deutsches_kalenderjahr(utc, erwartet):
    assert belegjahr(utc) == erwartet


def test_andere_zeitzone_und_naive_zeit():
    ny = timezone(timedelta(hours=-5))
    assert belegjahr(datetime(2026, 12, 31, 18, 30, tzinfo=ny)) == 2027   # 23:30 UTC
    assert belegjahr(datetime(2026, 12, 31, 23, 30)) == 2027              # naiv = UTC


def test_nummer_und_zaehler_nehmen_das_belegjahr(monkeypatch):
    monkeypatch.setattr(numbering, "belegjahr", lambda jetzt=None: 2031)
    assert numbering._format_number("ANG", True, 5, 7) == "ANG-2031-00007"
    assert numbering._counter_key("sales_quote", True) == "sales_quote:2031"


def test_kein_containerjahr_mehr_in_der_nummernvergabe():
    """Sucher: `datetime.now().year` / `date.today().year` in `numbering.py`
    und im Lieferschein-Generator."""
    funde = []
    for datei in (BACKEND / "routes" / "helpers" / "numbering.py",
                  BACKEND / "services" / "logistics_service.py"):
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if (isinstance(knoten, ast.Attribute) and knoten.attr == "year"
                    and isinstance(knoten.value, ast.Call)
                    and isinstance(knoten.value.func, ast.Attribute)
                    and knoten.value.func.attr in ("now", "today", "utcnow")):
                funde.append(f"{datei.name}:{knoten.lineno}")
    assert not funde, funde
