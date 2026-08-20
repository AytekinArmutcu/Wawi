"""Unit-Test der Entnahmereihenfolge im Lager (`logistics_service.fifo_order`).

Kein laufender Server nötig (Muster: ``test_attachment_helpers.py``).

Hintergrund: `packing_items.created_at` liegt je nach Erzeuger als ISO-String
oder als BSON-Date vor. MongoDB sortiert erst nach BSON-Typ, deshalb stand ein
String-Datum immer vor jedem echten Datum — die Entnahme griff dann am älteren
Los vorbei (BEST-2026-00106). Sortiert wird deshalb in Python.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.logistics_service import fifo_order  # noqa: E402


def _los(name, created_at):
    return {"id": name, "created_at": created_at}


def test_gemischte_typen_werden_nach_alter_sortiert():
    """Der Kern des Fehlers: String-Datum jünger als ein datetime-Datum."""
    alt = _los("alt", datetime(2026, 8, 17, 17, 7, tzinfo=timezone.utc))
    jung = _los("jung", "2026-08-17T18:46:05.170024+00:00")

    assert [x["id"] for x in fifo_order([jung, alt])] == ["alt", "jung"]
    # ...und unabhängig davon, wie die Liste hereinkommt.
    assert [x["id"] for x in fifo_order([alt, jung])] == ["alt", "jung"]


def test_naive_datetimes_gelten_als_utc():
    """Der Split schreibt teils ohne tzinfo — sonst wäre der Vergleich ein TypeError."""
    naiv = _los("naiv", datetime(2026, 8, 17, 10, 0))
    spaeter = _los("spaeter", datetime(2026, 8, 17, 12, 0, tzinfo=timezone.utc))

    assert [x["id"] for x in fifo_order([spaeter, naiv])] == ["naiv", "spaeter"]


def test_ohne_datum_zuerst_statt_absturz():
    """Ein Los ohne `created_at` darf die Entnahme nicht sprengen."""
    ohne = _los("ohne", None)
    mit = _los("mit", datetime(2026, 8, 17, 12, 0, tzinfo=timezone.utc))

    assert [x["id"] for x in fifo_order([mit, ohne])] == ["ohne", "mit"]


def test_reihenfolge_gleichalter_lose_bleibt_stabil():
    """Gleicher Zeitstempel: die Eingabereihenfolge bleibt (sorted ist stabil)."""
    gleich = datetime(2026, 8, 17, 12, 0, tzinfo=timezone.utc)
    a, b = _los("a", gleich), _los("b", gleich)

    assert [x["id"] for x in fifo_order([b, a])] == ["b", "a"]
