"""
Eine Einkaufsanfrage-Mail geht an genau einen Lieferanten (AUDIT.md #140).

Mehrere Adressen eines Aufrufs gehen in **eine** Mail und sehen einander im
`To`. Bei der Einkaufsanfrage ist jede Lieferantenadresse zulaessig
(`alle_lieferanten`); dass eine Mail nur an ein Haus geht, stellte allein die
Oberflaeche sicher (CLAUDE.md 5.9b). Ein Aufruf mit zwei Lieferanten zeigte
beiden, dass dieselbe Anfrage beim Wettbewerber liegt - und der zweite bekam
die auf den ersten zugeschnittenen Positionen.

Reiner Unit-Test mit einer Ersatz-Datenbank. **Kein `send-email`**
(CLAUDE.md 5.9); die Verdrahtung haelt ein Sucher fest.
"""
import asyncio
import os
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from models import UserRole  # noqa: E402
from routes.helpers import versand  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]


class _Fund:
    def __init__(self, treffer):
        self._treffer = treffer

    async def to_list(self, n=None):
        return list(self._treffer)


class _Sammlung:
    def __init__(self, dokumente):
        self._dokumente = list(dokumente)

    def find(self, filter_=None, projektion=None):
        ids = ((filter_ or {}).get("id") or {}).get("$in")
        if ids is None:
            return _Fund(self._dokumente)
        return _Fund([d for d in self._dokumente if d.get("id") in ids])

    async def find_one(self, filter_=None, projektion=None):
        return self._dokumente[0] if self._dokumente else None


class _DB:
    def __init__(self):
        self.customers = _Sammlung([])
        self.suppliers = _Sammlung([
            {"id": "A", "email_inquiries": "sales@lieferant-a.cn",
             "contacts": [{"email": "druck@lieferant-a.cn"}]},
            {"id": "B", "email_inquiries": "sales@wettbewerb-b.cn", "contacts": []},
            # Ein Handelsvertreter, der fuer beide Haeuser auftritt.
            {"id": "C", "email_inquiries": "agent@gmail.com", "contacts": []},
            {"id": "D", "email_inquiries": "agent@gmail.com", "contacts": []},
        ])
        self.users = _Sammlung([{"email": "einkauf@wir-selbst.de"}])
        self.company_settings = _Sammlung([{"email": "info@wir-selbst.de"}])


class _Nutzer:
    def __init__(self, rolle=UserRole.EMPLOYEE):
        self.role = rolle
        self.id = "u1"


def _pruefen(adressen, *, rolle=UserRole.EMPLOYEE, fuer=None):
    return asyncio.new_event_loop().run_until_complete(versand.pruefe_empfaenger_liste(
        _DB(), adressen, _Nutzer(rolle), alle_lieferanten=True,
        nur_ein_haus=True, fuer_lieferant=fuer))


def _abgelehnt(adressen, **kw) -> HTTPException:
    with pytest.raises(HTTPException) as fehler:
        _pruefen(adressen, **kw)
    return fehler.value


def test_zwei_lieferanten_in_einer_mail_werden_abgelehnt():
    """Der Kern des Befunds."""
    fehler = _abgelehnt(["sales@lieferant-a.cn", "sales@wettbewerb-b.cn"])
    assert fehler.status_code == 422
    assert "je Lieferant" in fehler.detail


def test_postfaecher_desselben_lieferanten_gehen_zusammen():
    """Wofuer die Buendelung da ist (CLAUDE.md 5.9b)."""
    assert _pruefen(["sales@lieferant-a.cn", "druck@lieferant-a.cn"])


def test_ein_kollege_auf_der_domain_des_lieferanten_geht_mit():
    herkunft = _pruefen(["sales@lieferant-a.cn", "neu@lieferant-a.cn"])
    assert herkunft["neu@lieferant-a.cn"] == versand.DOMAIN


def test_kopie_ans_eigene_haus_geht_mit():
    """Intern und die Kollegin ohne Zugang auf der eigenen Domain."""
    assert _pruefen(["sales@lieferant-a.cn", "einkauf@wir-selbst.de", "neu@wir-selbst.de"])


def test_eine_einzelne_adresse_bleibt_frei():
    assert _pruefen(["sales@wettbewerb-b.cn"])


def test_der_inhalt_passt_zum_lieferanten():
    """`filter_supplier_id` schneidet die Mail auf A zu - an B darf sie nicht."""
    assert _pruefen(["sales@lieferant-a.cn"], fuer="A")
    fehler = _abgelehnt(["sales@wettbewerb-b.cn"], fuer="A")
    assert fehler.status_code == 422
    assert "zugeschnitten" in fehler.detail


def test_eine_adresse_bei_zwei_lieferanten_passt_zu_beiden():
    assert _pruefen(["agent@gmail.com"], fuer="C")
    assert _pruefen(["agent@gmail.com"], fuer="D")


def test_auch_ein_admin_mischt_keine_haeuser():
    """Ein Admin darf an freie Adressen - aber nicht neben einen Lieferanten,
    dem sie sich nicht zuordnen laesst."""
    assert _pruefen(["kanzlei@steuerberater.de"], rolle=UserRole.ADMIN)
    fehler = _abgelehnt(["sales@lieferant-a.cn", "kanzlei@steuerberater.de"], rolle=UserRole.ADMIN)
    assert fehler.status_code == 422


def test_ohne_den_schalter_bleibt_alles_wie_es_war():
    """Die uebrigen Versender (Angebot, AB, Bestellung) haben einen Beleg mit
    genau einem Partner und brauchen die Pruefung nicht."""
    herkunft = asyncio.new_event_loop().run_until_complete(versand.pruefe_empfaenger_liste(
        _DB(), ["sales@lieferant-a.cn", "sales@wettbewerb-b.cn"], _Nutzer(),
        alle_lieferanten=True))
    assert set(herkunft) == {"sales@lieferant-a.cn", "sales@wettbewerb-b.cn"}


def test_die_einkaufsanfrage_prueft_mit():
    """Der Sucher: ohne `nur_ein_haus` am Versand der Einkaufsanfrage waere die
    Regel wieder Sache der Oberflaeche."""
    quelle = (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    rumpf = quelle.split("async def send_purchase_inquiry_email(")[1].split("\n@router.")[0]
    aufruf = rumpf.split("pruefe_empfaenger_liste(")[1].split(")\n")[0]
    assert "nur_ein_haus=True" in aufruf
    assert "fuer_lieferant=" in aufruf and "filter_supplier_id" in aufruf
