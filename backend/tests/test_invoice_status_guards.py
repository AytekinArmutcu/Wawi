"""
Statuswaechter bei den Rechnungen (AUDIT.md #13).

Eine Rechnung ist ein Buchungsbeleg. Bis 2026-09-09 fehlte ihr jede Richtung:

* **Aendern und Loeschen in jedem Zustand.** Auch `paid`, `storniert` und
  nach `datev_exported_at` - der Doppelbuchungsschutz des DATEV-Exports
  (CLAUDE.md 5.7) sieht eine spaetere Aenderung nicht, Stapel und System
  laufen auseinander.
* **`PUT /status` ohne Uebergangsregel.** `paid -> draft` und danach neue
  Betraege: der Zahlungseingang war spurlos weg.
* **Storno und Gutschrift wussten nichts voneinander.** Beides zur selben
  Rechnung heisst, der Kunde bekommt zweimal Geld zurueck.
* **Vorkasse ueberschrieb `paid_amount`** und setzte *jede* Rechnung auf
  `paid`, auch bei einer Anzahlung von 100 auf 595 EUR.
* **Schlussrechnungen beliebig oft.** `vorkasse_invoice_id` wurde jedes Mal
  ueberschrieben; nur die letzte war noch auffindbar, alle waren beim Kunden
  faellig.

Integrationstest gegen die laufende API - die Sperren haengen an echten
Folgebelegen. Die reinen Waechterfunktionen stehen darunter als Unit-Test,
denn `datev_exported_at` laesst sich ueber die API bewusst nicht mehr setzen.

**Hinweis zum Aufraeumen:** Rechnungen in einem Endzustand sind jetzt nicht
mehr loeschbar - das ist der Kern des Befunds. Was der Test hinterlaesst,
raeumt `_aufraeumen_direkt` ueber die Datenbank weg, und zwar ausschliesslich
Dokumente mit der Marke `MARKE` im Feld `notes`.
"""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

#: Woran das Aufraeumen die eigenen Belege erkennt.
MARKE = f"TEST_STATUSGUARD_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen_direkt()


def _aufraeumen_direkt():
    """Belege dieses Laufs aus der Datenbank nehmen.

    Ueber die API geht es nicht mehr - genau das ist der Fix. Gefiltert wird
    hart ueber `MARKE`, damit nichts anderes getroffen werden kann.
    """
    try:
        from pymongo import MongoClient
    except ImportError:      # pragma: no cover - dann bleiben die Belege stehen
        return
    url = os.environ.get("MONGO_URL")
    if not url:
        return
    try:
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        rechnungen = list(db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1}))
        ids = [r["id"] for r in rechnungen]
        # Storno- und Schlussrechnungen tragen die Marke nicht im Text.
        ids += [r["id"] for r in db.invoices.find(
            {"$or": [{"storno_of_invoice_id": {"$in": ids}},
                     {"vorkasse_invoice_id": {"$in": ids}}]}, {"id": 1})]
        db.invoices.delete_many({"id": {"$in": ids}})
        db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf nie den Lauf kippen
        pass


def _rechnung(session, betrag: float = 500.0, tax: float = 19.0) -> dict:
    """Eine Ausgangsrechnung im Status `draft`. Brutto = betrag * 1,19."""
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing",
        "customer_id": "",
        "payment_terms": "net_30",
        "notes": f"{MARKE} - Statuswaechter",
        "items": [{
            "article_name": "TEST_Statuswaechter",
            "quantity": 10000,
            "price_per_1000": betrag / 10,
            "total_price": betrag,
            "tax_rate": tax,
        }],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _status(session, invoice_id: str, status: str):
    return session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status",
                       json={"status": status}, timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Aendern und Loeschen
# ---------------------------------------------------------------------------

def test_entwurf_bleibt_aenderbar_und_loeschbar(session):
    """Bestandsverhalten - der Waechter darf den Normalfall nicht treffen."""
    rechnung = _rechnung(session)
    r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}",
                    json={"notes": f"{MARKE} - geaendert"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = session.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_versendete_rechnung_bleibt_aenderbar(session):
    """`sent` ist kein Endzustand - ein Tippfehler im Text muss noch raus."""
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "sent").status_code == 200
    r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}",
                    json={"notes": f"{MARKE} - korrigiert"}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_bezahlte_rechnung_ist_nicht_mehr_aenderbar(session):
    """Der Kern: Betraege einer bezahlten Rechnung sind gebucht."""
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "paid").status_code == 200

    r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}",
                    json={"notes": "still geaendert"}, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "bezahlt" in r.json()["detail"]


def test_bezahlte_rechnung_ist_nicht_mehr_loeschbar(session):
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "paid").status_code == 200
    r = session.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)
    assert r.status_code == 409, r.text


def test_unbekannte_rechnung_bleibt_404(session):
    assert session.delete(f"{BASE_URL}/api/invoices/gibt-es-nicht",
                          timeout=TIMEOUT).status_code == 404


# ---------------------------------------------------------------------------
# Statuswechsel
# ---------------------------------------------------------------------------

def test_weg_nach_vorn_bleibt_offen(session):
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "sent").status_code == 200
    assert _status(session, rechnung["id"], "overdue").status_code == 200
    assert _status(session, rechnung["id"], "paid").status_code == 200


def test_kein_weg_zurueck_aus_bezahlt(session):
    """Der Kern: `paid -> draft` liess den Zahlungseingang verschwinden."""
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "paid").status_code == 200

    r = _status(session, rechnung["id"], "draft")
    assert r.status_code == 409, r.text
    assert "bezahlt" in r.json()["detail"]
    assert _status(session, rechnung["id"], "sent").status_code == 409


def test_derselbe_status_bleibt_erlaubt(session):
    """Die Oberflaeche schickt den unveraenderten Status mit."""
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "paid").status_code == 200
    assert _status(session, rechnung["id"], "paid").status_code == 200


def test_storniert_geht_weiterhin_nur_ueber_den_storno_endpunkt(session):
    rechnung = _rechnung(session)
    r = _status(session, rechnung["id"], "storniert")
    assert r.status_code == 400, r.text


# ---------------------------------------------------------------------------
# Storno und Gutschrift
# ---------------------------------------------------------------------------

def test_bezahlte_rechnung_darf_storniert_werden(session):
    """Bewusst erlaubt: der Storno ist der *richtige* Weg, einen gebuchten
    Beleg zu korrigieren - im Gegensatz zum Ueberschreiben."""
    rechnung = _rechnung(session)
    assert _status(session, rechnung["id"], "paid").status_code == 200
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_nach_gutschrift_kein_storno_mehr(session):
    """Der Kern: beides zusammen erstattet dem Kunden zweimal."""
    rechnung = _rechnung(session)
    gs = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": rechnung["id"],
        "reason": "complaint",
        "items": [{"article_name": "TEST_Statuswaechter", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert gs.status_code in (200, 201), gs.text

    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "Gutschrift" in r.json()["detail"]


def test_nach_storno_keine_gutschrift_mehr(session):
    """Die Gegenrichtung."""
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno",
                        timeout=TIMEOUT).status_code == 200

    r = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": rechnung["id"],
        "reason": "complaint",
        "items": [{"article_name": "TEST_Statuswaechter", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert r.status_code == 409, r.text
    assert "storniert" in r.json()["detail"]


def test_rechnung_mit_gutschrift_ist_nicht_loeschbar(session):
    rechnung = _rechnung(session)
    gs = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": rechnung["id"],
        "reason": "complaint",
        "items": [{"article_name": "TEST_Statuswaechter", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert gs.status_code in (200, 201), gs.text

    r = session.delete(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "Folgebelege" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Vorkasse und Schlussrechnung
# ---------------------------------------------------------------------------

def test_volle_vorkasse_setzt_bezahlt(session):
    """Bestandsverhalten, unveraendert."""
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": 595.0}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aktuell = session.get(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT).json()
    assert aktuell["status"] == "paid"
    assert aktuell["paid_amount"] == 595.0


def test_anzahlung_setzt_nicht_auf_bezahlt(session):
    """Der Kern: 100 EUR auf 595 EUR sind keine bezahlte Rechnung - so
    verschwand sie aus dem Mahnwesen."""
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": 100.0}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    aktuell = session.get(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT).json()
    assert aktuell["status"] != "paid"
    assert aktuell["is_vorkasse"] is True
    assert aktuell["vorkasse_amount"] == 100.0


def test_vorkasse_nur_einmal(session):
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                        json={"vorkasse_amount": 100.0}, timeout=TIMEOUT).status_code == 200
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": 200.0}, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert "bereits als Vorkasse" in r.json()["detail"]


@pytest.mark.parametrize("betrag", [-1, "viel", None, True])
def test_vorkasse_prueft_den_betrag(session, betrag):
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": betrag}, timeout=TIMEOUT)
    assert r.status_code == 422, r.text


def test_schlussrechnung_nur_einmal(session):
    """Der Kern: `vorkasse_invoice_id` wurde jedes Mal ueberschrieben - drei
    Schlussrechnungen, alle beim Kunden faellig, nur die letzte auffindbar."""
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                        json={"vorkasse_amount": 595.0}, timeout=TIMEOUT).status_code == 200

    erste = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                         json={"notes": f"{MARKE} - Schlussrechnung"}, timeout=TIMEOUT)
    assert erste.status_code == 200, erste.text

    zweite = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                          json={"notes": f"{MARKE} - zweite"}, timeout=TIMEOUT)
    assert zweite.status_code == 409, zweite.text
    assert erste.json()["invoice_number"] in zweite.json()["detail"]


# ---------------------------------------------------------------------------
# Die Waechter selbst (ohne API - `datev_exported_at` ist ueber sie bewusst
# nicht mehr setzbar, INVOICE_GESPERRT filtert es weg)
# ---------------------------------------------------------------------------

def test_datev_export_sperrt_die_aenderung():
    """Der Doppelbuchungsschutz haengt an `datev_exported_at`; eine spaetere
    Aenderung sieht er nicht (CLAUDE.md 5.7)."""
    from routes.invoices import assert_aenderbar

    with pytest.raises(HTTPException) as exc:
        assert_aenderbar({"status": "sent", "datev_exported_at": "2026-09-01"}, "Aendern")
    assert exc.value.status_code == 409
    assert "DATEV" in exc.value.detail


@pytest.mark.parametrize("status", ["draft", "sent", "overdue"])
def test_offene_staende_bleiben_aenderbar(status):
    from routes.invoices import assert_aenderbar
    assert_aenderbar({"status": status}, "Aendern")


@pytest.mark.parametrize("status", ["paid", "storniert"])
def test_endzustaende_sind_gesperrt(status):
    from routes.invoices import assert_aenderbar

    with pytest.raises(HTTPException) as exc:
        assert_aenderbar({"status": status}, "Loeschen")
    assert exc.value.status_code == 409


def test_statuswechsel_aus_offenen_staenden_ist_frei():
    from routes.invoices import assert_status_wechsel

    for alt in ("draft", "sent", "overdue"):
        for neu in ("draft", "sent", "overdue", "paid"):
            assert_status_wechsel({"status": alt}, neu)


def test_statuswechsel_bezahlt_nach_datev_export_bleibt_moeglich():
    """Eine exportierte Rechnung wird spaeter bezahlt - der Export sperrt den
    Inhalt, nicht den Zahlungsweg."""
    from routes.invoices import assert_status_wechsel

    assert_status_wechsel({"status": "sent", "datev_exported_at": "2026-09-01"}, "paid")
