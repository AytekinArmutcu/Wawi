"""DATEV-Export: Dateiaufbau, Buchungssätze und Kodierung.

Modultests gegen ``services/datev_service.py`` plus ein Integrationsteil, der
die Vorschau am laufenden Backend prüft. Der Integrationsteil legt keine
Stammdaten an (Nummernkreise zählen Dokumente) und überspringt sich ohne API.
"""
import os
import sys
from datetime import datetime
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.datev_service import (  # noqa: E402
    BOOKING_COLUMNS, Booking, build_buchungsstapel, build_debitor_list, to_cp1252,
)

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")

CONFIG = {
    "consultant_number": "12345", "client_number": "678",
    "fiscal_year_start": "0101", "account_length": 4,
    "chart_of_accounts": "SKR03", "fixate": False, "label": "ENOL",
}


def _booking(**overrides):
    data = dict(
        amount=1392.20, debit_credit="S", account="10001", contra_account="8400",
        document_date=datetime(2026, 8, 12), document_field_1="AR-2026-00042",
        booking_text="Müller Verpackungen GmbH", due_date=datetime(2026, 9, 11),
        tax_rate=19.0, order_number="BEST-2026-00007",
    )
    data.update(overrides)
    return Booking(**data)


def _lines(content: bytes) -> list:
    return content.decode("cp1252").rstrip("\r\n").split("\r\n")


# ------------------------------------------------------------------ Aufbau

def test_spaltenzahl_entspricht_formatversion_13():
    assert len(BOOKING_COLUMNS) == 125


def test_datei_hat_kopf_spalten_und_buchungszeilen():
    lines = _lines(build_buchungsstapel([_booking()], CONFIG, datetime(2026, 8, 1), datetime(2026, 8, 31)))
    assert len(lines) == 3
    assert lines[0].startswith('"EXTF";700;21;"Buchungsstapel";13;')
    assert len(lines[1].split(";")) == 125
    assert len(lines[2].split(";")) == 125


def test_kopfzeile_traegt_berater_mandant_und_zeitraum():
    header = _lines(build_buchungsstapel([], CONFIG, datetime(2026, 8, 1), datetime(2026, 8, 31)))[0]
    fields = header.split(";")
    assert fields[10] == "12345"        # Beraternummer, unquotiert
    assert fields[11] == "678"          # Mandantennummer
    assert fields[12] == "20260101"     # Wirtschaftsjahresbeginn
    assert fields[14] == "20260801" and fields[15] == "20260831"
    assert fields[21] == '"EUR"'


def test_buchungszeile_setzt_die_pflichtfelder():
    row = _lines(build_buchungsstapel([_booking()], CONFIG, datetime(2026, 8, 1), datetime(2026, 8, 31)))[2]
    fields = row.split(";")
    assert fields[0] == "1392,20"       # Betrag mit Dezimalkomma, ohne Anführungszeichen
    assert fields[1] == '"S"'
    assert fields[6] == '"10001"'       # Konto (Debitor)
    assert fields[7] == '"8400"'        # Gegenkonto (Erlöskonto)
    assert fields[9] == "1208"          # Belegdatum TTMM
    assert fields[10] == '"AR-2026-00042"'
    assert fields[13] == '"Müller Verpackungen GmbH"'


def test_gutschrift_bucht_auf_der_habenseite():
    row = _lines(build_buchungsstapel(
        [_booking(debit_credit="H", document_field_1="GS-2026-00001")],
        CONFIG, datetime(2026, 8, 1), datetime(2026, 8, 31),
    ))[2]
    assert row.split(";")[1] == '"H"'


def test_betrag_ist_immer_positiv():
    row = _lines(build_buchungsstapel([_booking(amount=-500.0)], CONFIG,
                                      datetime(2026, 8, 1), datetime(2026, 8, 31)))[2]
    assert row.split(";")[0] == "500,00"


def test_festschreibung_wird_uebernommen():
    row = _lines(build_buchungsstapel([_booking()], {**CONFIG, "fixate": True},
                                      datetime(2026, 8, 1), datetime(2026, 8, 31)))[2]
    assert row.split(";")[113] == "1"


def test_eu_ustid_bei_innergemeinschaftlicher_lieferung():
    row = _lines(build_buchungsstapel([_booking(eu_country_vat_id="NL987654321B01")], CONFIG,
                                      datetime(2026, 8, 1), datetime(2026, 8, 31)))[2]
    assert '"NL987654321B01"' in row


# ----------------------------------------------------------------- Kodierung

def test_windows1252_und_umlaute():
    content = build_buchungsstapel([_booking(booking_text="Müller & Söhne KG")], CONFIG,
                                   datetime(2026, 8, 1), datetime(2026, 8, 31))
    assert "Müller & Söhne KG" in content.decode("cp1252")


def test_zeichen_ausserhalb_windows1252_werden_vereinfacht():
    """Ş gibt es in cp1252 nicht — ein S ist besser als ein Fragezeichen."""
    assert to_cp1252("Özdemir Plastik A.Ş.") == "Özdemir Plastik A.S."
    content = build_buchungsstapel([_booking(booking_text="Özdemir Plastik A.Ş.")], CONFIG,
                                   datetime(2026, 8, 1), datetime(2026, 8, 31))
    assert "Özdemir Plastik A.S." in content.decode("cp1252")


def test_debitorenliste_hat_kopfzeile_und_konten():
    content = build_debitor_list([
        {"Konto": "10001", "Name": "Müller Verpackungen GmbH", "USt-IdNr.": "DE111111111"},
    ])
    lines = _lines(content)
    assert lines[0].startswith('"Konto";"Name"')
    assert '"10001"' in lines[1] and '"DE111111111"' in lines[1]


# --------------------------------------------------------------- Integration

@pytest.fixture(scope="module")
def headers():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_vorschau_liefert_summen_und_warnungen(headers):
    r = requests.get(f"{BASE_URL}/api/datev/preview",
                     params={"date_from": "2026-01-01", "date_to": "2026-12-31"},
                     headers=headers, timeout=30)
    assert r.status_code == 200, r.text
    data = r.json()
    for key in ("count", "total_amount", "warnings", "skipped", "bookings", "config_complete"):
        assert key in data
    assert data["count"] == len(data["bookings"])


def test_vorschau_lehnt_jahresuebergreifenden_zeitraum_ab(headers):
    r = requests.get(f"{BASE_URL}/api/datev/preview",
                     params={"date_from": "2025-12-01", "date_to": "2026-01-31"},
                     headers=headers, timeout=15)
    assert r.status_code == 400
    assert "Kalenderjahr" in r.json()["detail"]


def test_vorschau_lehnt_unbekannte_belegart_ab(headers):
    r = requests.get(f"{BASE_URL}/api/datev/preview",
                     params={"date_from": "2026-01-01", "date_to": "2026-12-31", "types": "quatsch"},
                     headers=headers, timeout=15)
    assert r.status_code == 400


def test_debitorenliste_ist_abrufbar(headers):
    r = requests.get(f"{BASE_URL}/api/datev/debitoren", headers=headers, timeout=30)
    assert r.status_code == 200, r.text
    assert r.content.decode("cp1252").startswith('"Konto";"Name"')


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
