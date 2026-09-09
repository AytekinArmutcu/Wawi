"""
Zwei kleine, aber taeuschende Stellen (AUDIT.md #45 und #47).

**#45 - Content-Disposition von Hand gebaut.** Der Header der Kundendateien
wird als Zeichenkette zusammengesetzt. Der Upload nimmt beliebige Dateinamen
an und prueft nur die Endung; ein Name mit einem Anfuehrungszeichen schloss
den ``filename="…"``-Wert vorzeitig, und der Rest landete als eigenes
Header-Feld. Der Browser bekam einen kaputten Header und speicherte unter
irgendetwas. `logistics.py` und `invoices.py` machen es ueber `FileResponse`
richtig.

**#47 - Reset leerte die falsche Sammlung.** ``db.counters`` gibt es nicht;
die Nummernvergabe benutzt ``number_counters`` (CLAUDE.md 5.3). Nach einem
Datenbank-Reset lief die Zaehlung also weiter, waehrend der Kommentar
„start fresh" das Gegenteil behauptete.

Reiner Unit-Test.
"""
import inspect
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")


# ---------------------------------------------------------------------------
# #45 Content-Disposition
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, verboten", [
    ('re"port.pdf', '"'),
    ("a;b.pdf", ";"),
    ("zeile\r\numbruch.pdf", "\r"),
])
def test_gefaehrliche_zeichen_verschwinden(name, verboten):
    from routes.customer_files import _HEADER_UNZULAESSIG

    assert verboten not in _HEADER_UNZULAESSIG.sub("_", name)


def test_normale_namen_bleiben_lesbar():
    from routes.customer_files import _HEADER_UNZULAESSIG

    assert _HEADER_UNZULAESSIG.sub("_", "Druckdaten-2026_v1.pdf") == "Druckdaten-2026_v1.pdf"


def test_download_baut_den_header_bereinigt():
    """Geprueft wird der Rumpf der Download-Route, nicht das ganze Modul."""
    from routes import customer_files

    route = next(f for name, f in vars(customer_files).items()
                 if callable(f) and "download" in name and inspect.iscoroutinefunction(f))
    quelle = inspect.getsource(route)
    assert "Content-Disposition" in quelle
    assert "_HEADER_UNZULAESSIG.sub" in quelle, "Header wird ungefiltert gebaut"
    assert quelle.index("_HEADER_UNZULAESSIG.sub") < quelle.index("Content-Disposition")


def test_umlaute_bleiben_ueber_rfc5987_erhalten():
    """Der ASCII-Teil ist nur der Rueckfall; der echte Name steht in
    `filename*=UTF-8''…`."""
    from routes import customer_files

    quelle = inspect.getsource(customer_files)
    assert "filename*=UTF-8" in quelle
    assert "quote(filename)" in quelle


# ---------------------------------------------------------------------------
# #47 Reset
# ---------------------------------------------------------------------------

def test_reset_leert_die_richtige_zaehlersammlung():
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    assert "db.number_counters.delete_many" in quelle
    assert "db.counters.delete_many" not in quelle, "die Sammlung `counters` gibt es nicht"


def test_zaehler_nur_mit_den_belegen_zurueck():
    """Sonst bekaemen verbliebene und neue Belege dieselben Nummern."""
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    stelle = quelle.index("number_counters.delete_many")
    davor = quelle[:stelle]
    assert "_BELEGSAMMLUNGEN" in davor, "Zaehler werden bedingungslos geleert"


def test_belegsammlungen_sind_die_mit_nummernkreis():
    """Abgleich gegen die Nummerngeneratoren: jede Belegart mit laufender
    Nummer muss in der Liste stehen."""
    from routes.settings import _BELEGSAMMLUNGEN

    erwartet = {
        "sales_inquiries", "sales_quotes", "order_confirmations",
        "purchase_inquiries", "purchase_orders", "invoices",
        "credit_notes", "incoming_invoices", "dunning_processes", "delivery_notes",
    }
    assert erwartet <= set(_BELEGSAMMLUNGEN)


def test_alle_belegsammlungen_werden_auch_geleert():
    """Sonst greift die Bedingung nie und die Zaehler blieben fuer immer stehen."""
    from routes import settings
    from routes.settings import _BELEGSAMMLUNGEN

    quelle = inspect.getsource(settings.reset_database)
    liste = quelle[quelle.index("collections_to_clear = ["):quelle.index("]", quelle.index("collections_to_clear = ["))]
    fehlend = [n for n in _BELEGSAMMLUNGEN if f'"{n}"' not in liste]
    assert not fehlend, f"nicht in collections_to_clear: {fehlend}"
