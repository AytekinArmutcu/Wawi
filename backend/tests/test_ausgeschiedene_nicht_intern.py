"""
Ausgeschiedene Mitarbeiter sind keine internen Empfaenger mehr (AUDIT.md #93).

`erlaubte_adressen` las fuer die internen Adressen **alle** Nutzer. Ein
deaktivierter oder pseudonymisierter Mitarbeiter blieb damit gueltiger
Empfaenger fuer jeden Beleg, im Versandprotokoll unauffaellig als `intern` -
und trug seine Adresse eine eigene Domain, oeffnete sie ueber die Domainregel
gleich alle Adressen dieser Domain.

Unit-Test mit einer Ersatz-Datenbank, die die beiden Filterbedingungen so
auswertet wie MongoDB (`$ne: False` trifft auch ein fehlendes Feld,
`None` trifft auch ein fehlendes Feld). Kein `send-email` (CLAUDE.md 5.9).
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import versand  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


def _passt(dok: dict, filter_: dict) -> bool:
    for feld, bedingung in (filter_ or {}).items():
        wert = dok.get(feld)
        if isinstance(bedingung, dict) and "$ne" in bedingung:
            if wert == bedingung["$ne"]:
                return False
        elif bedingung is None:
            if wert is not None:
                return False
        elif wert != bedingung:
            return False
    return True


class _Fund:
    def __init__(self, treffer):
        self._treffer = treffer

    async def to_list(self, n=None):
        return list(self._treffer)


class _Sammlung:
    def __init__(self, dokumente):
        self._dokumente = list(dokumente)

    def find(self, filter_=None, projektion=None):
        return _Fund([d for d in self._dokumente if _passt(d, filter_)])

    async def find_one(self, filter_=None, projektion=None):
        return self._dokumente[0] if self._dokumente else None


class _DB:
    def __init__(self, nutzer):
        self.customers = _Sammlung([])
        self.suppliers = _Sammlung([])
        self.users = _Sammlung(nutzer)
        self.company_settings = _Sammlung([{"email": "info@wir-selbst.de"}])


NUTZER = [
    {"email": "aktiv@wir-selbst.de", "is_active": True},
    {"email": "altbestand@wir-selbst.de"},                       # ohne beide Felder
    {"email": "gegangen@privat-domain.de", "is_active": False},
    {"email": "geloescht-1@example.com", "is_active": False,
     "geloescht_am": "2026-09-10T08:00:00+00:00"},
]


def _intern():
    _, domains, interne = asyncio.new_event_loop().run_until_complete(
        versand.erlaubte_adressen(_DB(NUTZER)))
    return domains, interne


def test_ausgeschiedene_sind_nicht_mehr_intern():
    """Der Kern des Befunds."""
    _, interne = _intern()
    assert "gegangen@privat-domain.de" not in interne
    assert "geloescht-1@example.com" not in interne


def test_ihre_domain_oeffnet_nichts_mehr():
    """Vorher war ueber sie jede Adresse bei privat-domain.de ein Kollege."""
    domains, interne = _intern()
    assert "privat-domain.de" not in domains
    assert versand.herkunft_von("irgendwer@privat-domain.de", set(), domains, interne) == versand.FREI


def test_aktive_und_altbestand_bleiben_intern():
    domains, interne = _intern()
    assert {"aktiv@wir-selbst.de", "altbestand@wir-selbst.de", "info@wir-selbst.de"} <= interne
    assert "wir-selbst.de" in domains


def test_der_filter_steht_an_der_abfrage():
    """Sucher: die Ersatz-Datenbank oben wertet nur aus, was die Abfrage
    tatsaechlich verlangt."""
    quelle = (BACKEND / "routes" / "helpers" / "versand.py").read_text(encoding="utf-8")
    rumpf = quelle.split("async def erlaubte_adressen(")[1].split("\ndef ")[0]
    abfrage = rumpf.split("db.users.find(")[1].split(")")[0]
    assert '"is_active": {"$ne": False}' in abfrage
    assert '"geloescht_am": None' in abfrage
