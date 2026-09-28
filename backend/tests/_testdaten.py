"""Testdaten, die ein Integrationstest selbst mitbringt und wieder abraeumt.

Die alten Suiten aus der Emergent-Zeit setzten Daten voraus: feste IDs der
Sandbox, "mindestens einen Lieferanten", `ANG-2026-00007`. Auf einer leeren
Datenbank (CI) waren sie deshalb rot (`bekannt_rot.txt`). Wer so einen Test
umbaut, legt seine Daten hierueber an:

    @pytest.fixture(scope="module")
    def daten():
        d = Testdaten(sitzung(), "TEST_Angebot")
        yield d
        d.aufraeumen()

    def test_x(daten):
        kunde = daten.kunde()
        ...
        daten.merken(f"/api/sales-quotes/{angebot['id']}")

Abgeraeumt wird in umgekehrter Reihenfolge, Belege also vor dem Kunden. Ein
Kunde mit Beleg wird beim Loeschen nur gesperrt (CLAUDE.md §5.12a) - auf einer
Wegwerf-Datenbank egal, lokal traegt er die Marke im Namen.
"""
import os
import uuid

import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30


def sitzung() -> requests.Session:
    """Angemeldete Sitzung mit dem Testzugang aus der Umgebung (CLAUDE.md §5.8)."""
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
    })
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    return s


class Testdaten:
    """Legt Stammdaten an und merkt sich alles zum Abraeumen."""

    def __init__(self, session: requests.Session, marke: str):
        self.s = session
        self.marke = marke
        self._pfade: list[str] = []

    def _anlegen(self, pfad: str, daten: dict, huelle: str | None = None) -> dict:
        r = self.s.post(f"{BASE_URL}{pfad}", json=daten, timeout=TIMEOUT)
        assert r.status_code in (200, 201), f"{pfad}: {r.status_code} {r.text[:300]}"
        obj = r.json()[huelle] if huelle else r.json()
        self.merken(f"{pfad}/{obj['id']}")
        return obj

    def merken(self, pfad: str) -> None:
        """Einen Datensatz, den der Test selbst angelegt hat, mit abraeumen."""
        self._pfade.append(pfad)

    def kunde(self, **felder) -> dict:
        zusatz = uuid.uuid4().hex[:6]
        daten = {
            "company": f"{self.marke} Kunde {zusatz}",
            "first_name": "Test", "last_name": f"Kunde {zusatz}",
            "email": f"einkauf-{zusatz}@kunde-test.example.com",
            "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                                "postal_code": "10115", "city": "Berlin", "country": "DE"},
        }
        daten.update(felder)
        return self._anlegen("/api/customers", daten)

    def lieferant(self, **felder) -> dict:
        zusatz = uuid.uuid4().hex[:6]
        daten = {
            "name": f"{self.marke} Lieferant {zusatz}",
            "email_inquiries": f"anfrage-{zusatz}@lieferant-test.example.com",
            "email_orders": f"bestellung-{zusatz}@lieferant-test.example.com",
        }
        daten.update(felder)
        return self._anlegen("/api/suppliers", daten)

    def artikel(self, **felder) -> dict:
        """Ein Produkt (im Code `articles`, CLAUDE.md §11)."""
        daten = {"name": f"{self.marke} Produkt {uuid.uuid4().hex[:6]}"}
        daten.update(felder)
        # Die Antwort traegt das Produkt unter "article" (dazu die Meldung
        # ueber zusammengefuehrte Duplikate).
        return self._anlegen("/api/articles", daten, huelle="article")

    def aufraeumen(self) -> None:
        for pfad in reversed(self._pfade):
            try:
                self.s.delete(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
            except requests.RequestException:
                pass  # Aufraeumen darf einen Testlauf nicht abbrechen
        self._pfade.clear()
