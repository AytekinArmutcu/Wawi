"""
Der Zaehler-Index ist eine Startbedingung (AUDIT.md #40).

Belegnummern kommen aus persistenten Zaehlern (CLAUDE.md 5.3). Der
Unique-Index auf ``number_counters.key`` traegt dabei die Nebenlaeufigkeit:
legen zwei Anfragen denselben Zaehler gleichzeitig erstmalig an, scheitert
eine und zieht stattdessen regulaer hoch. **Ohne ihn bekommen beide dieselbe
Nummer** - und zwei Belege mit derselben Nummer sind in einer Buchhaltung
nicht mehr zu reparieren.

Sein Anlegen wurde bei einem Fehler nur geloggt. Ein laufender Dienst ohne
diesen Schutz ist schlechter als ein Dienst, der gar nicht erst startet: so
faellt der Fehler beim Deploy auf statt Wochen spaeter beim Steuerberater.

Der Index auf ``stock_articles`` darf dagegen weich scheitern - dort geht es um
zwei Festpreise fuer denselben Bestand, aergerlich, aber heilbar.

Reiner Unit-Test mit einer Attrappe.
"""
import asyncio
import inspect
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")


class FakeCollection:
    def __init__(self, kaputt=False):
        self.kaputt = kaputt
        self.aufrufe = []

    async def create_index(self, *args, **kwargs):
        self.aufrufe.append(kwargs.get("name"))
        if self.kaputt:
            raise RuntimeError("E11000 duplicate key")


def test_zaehler_index_ist_pflicht():
    """Der Kern: ohne den Index darf der Dienst nicht laufen."""
    import server

    quelle = inspect.getsource(server.startup_event)
    zaehler = quelle.index("number_counter_key")
    danach = quelle[zaehler:]
    assert "raise" in danach.split("# Start background worker")[0], (
        "der Fehler beim Zaehler-Index wird nur geloggt")


def test_lagerware_index_darf_weich_scheitern():
    """Bestehende Dubletten sollen den Start dort nicht verhindern."""
    import server

    quelle = inspect.getsource(server.startup_event)
    abschnitt = quelle[quelle.index("stock_article_key"):quelle.index("number_counter_key")]
    assert "logger.warning" in abschnitt
    assert "raise" not in abschnitt


def test_meldung_nennt_die_ursache_und_den_weg():
    """Wer den Dienst hochbringen muss, soll wissen was zu tun ist."""
    import server

    quelle = inspect.getsource(server.startup_event)
    assert "Dubletten" in quelle
    assert "doppelte Belegnummern" in quelle


def test_zaehler_bleibt_die_einzige_quelle_der_nummern():
    """Absicherung des Zusammenhangs: der Index schuetzt genau diese Sammlung."""
    from routes.helpers import numbering

    quelle = inspect.getsource(numbering)
    assert "number_counters" in quelle
    assert "$inc" in quelle
