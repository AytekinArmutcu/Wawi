"""
Die Abweichungs-Mail kommt als Mail beim Kunden an, nicht als Quelltext (AUDIT.md #73).

Der Dialog baute das HTML selbst und schickte es als `body`. Der Server
escaped den Rumpf seit AUDIT.md #7 vollstaendig - richtig, aber es passte
nicht zu dem, was kam: beim Kunden stand `&lt;p&gt;Sehr geehrte...&lt;table`.
Die Vorschau im Dialog zeigte gerendertes HTML und verschleierte das.

Jetzt schickt der Dialog nur Textteile, das HTML baut
`warehouse.abweichungs_mail_html`, und die Vorschau holt es von derselben
Funktion. **Kein `send-email`-Aufruf** (CLAUDE.md 5.9).
"""
import os
import sys
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.warehouse import MAX_ABWEICHUNG_ZEILEN, abweichungs_mail_html  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend" / "src" / "components" / "warehouse"

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ZEILEN = [
    {"label": "Artikel", "value": "Seitenfaltenbeutel"},
    {"label": "Bestellmenge", "value": "10.000 Stk"},
    {"label": "Produzierte Menge", "value": "12.500 Stk (+25.0%)"},
]


def _mail(**teile):
    vorgabe = {
        "intro": "Sehr geehrte Damen und Herren,\nbei der Produktion Ihrer Bestellung **BEST-1** wurde folgende Abweichung festgestellt:",
        "rows": ZEILEN,
        "closing": "Bitte teilen Sie uns mit, ob Sie die Ware abnehmen möchten.",
        "sign_off": "Mit freundlichen Grüßen",
        "company": "Muster & Söhne GmbH",
    }
    vorgabe.update(teile)
    return abweichungs_mail_html(vorgabe["intro"], vorgabe["rows"], vorgabe["closing"],
                                 vorgabe["sign_off"], vorgabe["company"])


def test_die_mail_ist_html_und_kein_quelltext():
    """Der Kern des Befunds - der Test, den AUDIT.md #73 verlangt."""
    mail = _mail()
    assert "<table" in mail
    assert "&lt;" not in mail
    assert "<strong>BEST-1</strong>" in mail
    assert "Sehr geehrte Damen und Herren,<br>bei der Produktion" in mail
    assert "<strong>Produzierte Menge</strong>" in mail and "12.500 Stk (+25.0%)" in mail
    assert "Muster &amp; Söhne GmbH" in mail


def test_markup_aus_dem_dialog_bleibt_text():
    """Die Absicherung aus AUDIT.md #7 bleibt stehen - fuer jeden Textteil."""
    link = '<a href="https://boese.example">hier</a>'
    mail = _mail(intro=link, closing=link, sign_off=link, company=link,
                 rows=[{"label": link, "value": '<img src="https://x.example/p.gif">'}])
    assert "<a " not in mail and "<img" not in mail
    assert mail.count("&lt;a href=") == 5


def test_fett_kann_kein_markup_einschmuggeln():
    """`**...**` wird **nach** dem Escapen ersetzt: nur `<strong>` entsteht so."""
    mail = _mail(intro='**<script>x()</script>**')
    assert "<script>" not in mail
    assert "<strong>&lt;script&gt;x()&lt;/script&gt;</strong>" in mail


def test_leere_teile_fallen_weg():
    mail = _mail(closing="", sign_off=None, company="", rows=[])
    assert "<table" not in mail
    assert mail.count("<p>") == 1


def test_tabelle_hat_eine_obergrenze():
    zeilen = [{"label": f"Z{i}", "value": str(i)} for i in range(MAX_ABWEICHUNG_ZEILEN + 5)]
    assert _mail(rows=zeilen).count("<tr>") == MAX_ABWEICHUNG_ZEILEN


@pytest.mark.parametrize("zeilen", ["keine liste", [["label", "wert"]], ["text"]])
def test_kaputte_tabelle_wird_abgelehnt(zeilen):
    with pytest.raises(HTTPException) as fehler:
        _mail(rows=zeilen)
    assert fehler.value.status_code == 422


# ---------------------------------------------------------------------------
# Die Verdrahtung
# ---------------------------------------------------------------------------

def _funktion(quelle: str, name: str) -> str:
    return quelle.split(f"async def {name}(")[1].split("\n@router.")[0]


def test_versand_und_vorschau_nehmen_denselben_rumpf():
    """Liefen die beiden auseinander, zeigte die Vorschau wieder etwas anderes
    als die Mail - genau das hat den Befund verdeckt."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    for name in ("send_deviation_email", "render_deviation_email"):
        assert "_abweichung_aus_rumpf(data)" in _funktion(quelle, name), name


def test_kein_dialog_baut_das_html_selbst():
    """Der Rueckweg waere der naechste Befund: ein Client, der HTML schickt."""
    for datei in (FRONTEND / "deviation" / "DeviationEmailModal.js",
                  FRONTEND / "WarenEingangTab.js"):
        quelle = datei.read_text(encoding="utf-8")
        # Gebautes HTML steht in Zeichenketten; die JSX-Tabelle des
        # Wareneingangs ist keine Mail.
        assert "'<table" not in quelle and "`<table" not in quelle, datei.name
        assert "send-deviation-email" not in quelle or "body:" not in quelle, datei.name


@braucht_api
def test_der_vorschau_endpunkt_liefert_das_html():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=30, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    teile = {"intro_text": "Hallo **Kunde**", "table_rows": ZEILEN,
             "closing_text": "Danke", "sign_off": "Gruß", "company_name": "<b>Firma</b>"}
    r = s.post(f"{BASE_URL}/api/warehouse/incoming/deviation-email-render", json=teile, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json()["html"] == abweichungs_mail_html(
        "Hallo **Kunde**", ZEILEN, "Danke", "Gruß", "<b>Firma</b>")
    assert "&lt;b&gt;Firma" in r.json()["html"]
