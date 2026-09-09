"""
Ein gescheiterter Mailversand ist ein Fehler, kein Erfolg (AUDIT.md #16).

`email_service.send_email` faengt jede Resend-Exception ab und gibt
``{"success": False, "error": ...}`` zurueck. Die sechs Versand-Routen reichten
das unveraendert mit **HTTP 200** weiter, und kein Aufrufer im Frontend prueft
``res.data.success``. Fehlte der Key oder griff ein Rate-Limit, sah der
Anwender „Versendet", das Fenster schloss sich - und nichts war raus.

Bei der Rechnung ist das mehr als ein Anzeigefehler: der Kunde hat sie nie
bekommen, waehrend Zahlungs- und Mahnfristen von einem Versand laufen, den es
nie gab.

**Zum Aufbau.** Der Versand darf im Test nicht ausgeloest werden - mit
gueltigem Key verschickt Resend echte Post (CLAUDE.md 5.9). Geprueft wird
deshalb ohne Netz:

1. die Waechterfunktion selbst,
2. **statisch**, dass *jede* Route, die `send_email` aufruft, das Ergebnis
   auch prueft. Genau das war der Befund: die Pruefung fehlte flaechendeckend.
   Eine neue Versand-Route ohne Pruefung faellt hier auf.

Die Endpunkte darueber hinaus wirklich anzusprechen, verlangt einen Stand
**ohne** `RESEND_API_KEY` - dort steigt `send_email` in der ersten Zeile aus,
bevor Resend ueberhaupt angesprochen wird. Weil ein Test das dem Server nicht
ansehen kann, laeuft dieser Teil nur mit ausdruecklicher Zusage:

    MAIL_TESTSTAND_OHNE_KEY=1 pytest tests/test_mail_versand_fehler.py
"""
import os
import re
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
ROUTES = Path(__file__).resolve().parents[1] / "routes"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

#: Reservierte Endung nach RFC 2606 - existiert nicht und kann nicht zugestellt
#: werden. Landet ohnehin nur im Rumpf der Anfrage.
EMPFAENGER = "niemand@example.invalid"

#: Der Teil, der die laufende API braucht, ist nur mit Zusage aktiv.
braucht_teststand = pytest.mark.skipif(
    os.environ.get("MAIL_TESTSTAND_OHNE_KEY") != "1",
    reason="braucht einen Stand ohne RESEND_API_KEY (MAIL_TESTSTAND_OHNE_KEY=1)",
)


# ---------------------------------------------------------------------------
# Die Waechterfunktion
# ---------------------------------------------------------------------------

def test_erfolg_wird_durchgereicht():
    from routes.helpers.mail_result import assert_mail_versendet
    ergebnis = {"success": True, "email_id": "abc"}
    assert assert_mail_versendet(ergebnis, "Das Angebot") is ergebnis


def test_fehlende_einrichtung_ist_503():
    """Der Betreiber muss das richten - ein zweiter Versuch hilft nicht."""
    from routes.helpers.mail_result import assert_mail_versendet

    with pytest.raises(HTTPException) as exc:
        assert_mail_versendet(
            {"success": False, "reason": "not_configured",
             "error": "RESEND_API_KEY not configured"}, "Die Rechnung")
    assert exc.value.status_code == 503
    assert "RESEND_API_KEY" in exc.value.detail
    assert "Die Rechnung" in exc.value.detail


def test_gescheiterter_versand_ist_502():
    """Rate-Limit oder Ausfall - ein spaeterer Versuch kann klappen."""
    from routes.helpers.mail_result import assert_mail_versendet

    with pytest.raises(HTTPException) as exc:
        assert_mail_versendet(
            {"success": False, "reason": "send_failed", "error": "rate limit exceeded"},
            "Die Bestellung")
    assert exc.value.status_code == 502
    assert "rate limit exceeded" in exc.value.detail


def test_ergebnis_ohne_grund_ist_trotzdem_ein_fehler():
    """Ein `success: False` ohne `reason` darf nicht durchrutschen."""
    from routes.helpers.mail_result import assert_mail_versendet

    with pytest.raises(HTTPException) as exc:
        assert_mail_versendet({"success": False}, "Der Beleg")
    assert exc.value.status_code == 502


def test_mailservice_meldet_fehlende_einrichtung_maschinenlesbar():
    """`reason` ist die Unterscheidung, nicht der Text der Meldung."""
    import asyncio

    from services.email_service import EmailService

    dienst = EmailService()
    dienst.api_key = None
    ergebnis = asyncio.run(dienst.send_email(to=EMPFAENGER, subject="x", html_content="<p>x</p>"))
    assert ergebnis["success"] is False
    assert ergebnis["reason"] == "not_configured"


def test_mailservice_verraet_keine_endlosen_fehlertexte():
    """Der Text geht in eine Fehlermeldung der Oberflaeche - gekuerzt."""
    import asyncio

    from services.email_service import EmailService

    dienst = EmailService()
    dienst.api_key = "irgendetwas"

    def platzt(*_args, **_kwargs):
        raise RuntimeError("x" * 5000)

    import resend
    original = resend.Emails.send
    resend.Emails.send = platzt
    try:
        ergebnis = asyncio.run(dienst.send_email(to=EMPFAENGER, subject="x", html_content="<p>x</p>"))
    finally:
        resend.Emails.send = original

    assert ergebnis["success"] is False
    assert ergebnis["reason"] == "send_failed"
    assert len(ergebnis["error"]) <= 300


# ---------------------------------------------------------------------------
# Statisch: jede Versand-Route prueft ihr Ergebnis
# ---------------------------------------------------------------------------

def _routen_dateien():
    for datei in ROUTES.glob("*.py"):
        yield datei


def test_jede_versand_route_prueft_das_ergebnis():
    """Der Kern des Befunds war die Flaeche: **keine** Route prueft.

    Gesucht wird jeder Aufruf von `email_service.send_email(`; in denselben
    Funktionsrumpf gehoert danach ein `assert_mail_versendet(`.
    """
    ungeprueft = []
    for datei in _routen_dateien():
        inhalt = datei.read_text(encoding="utf-8")
        for treffer in re.finditer(r"email_service\.send_email\(", inhalt):
            rest = inhalt[treffer.end():]
            # Bis zum naechsten Dekorator bzw. Dateiende: der Rumpf der Route.
            ende = rest.find("\n@router.")
            rumpf = rest if ende == -1 else rest[:ende]
            if "assert_mail_versendet(" not in rumpf:
                zeile = inhalt[:treffer.start()].count("\n") + 1
                ungeprueft.append(f"{datei.name}:{zeile}")
    assert not ungeprueft, "Versand ohne Ergebnispruefung: " + ", ".join(ungeprueft)


def test_keine_route_gibt_das_rohe_ergebnis_ungeprueft_zurueck():
    """Die alte Form `if result.get("success"):` gefolgt von `return result`
    ist genau das Muster, das 200 auf einen Fehlschlag lieferte."""
    altes_muster = re.compile(r'if result\.get\("success"\):', re.MULTILINE)
    treffer = [f"{d.name}" for d in _routen_dateien()
               if altes_muster.search(d.read_text(encoding="utf-8"))]
    assert not treffer, f"altes Muster noch vorhanden in: {', '.join(treffer)}"


def test_alle_sechs_versandstellen_sind_erfasst():
    """Absicherung gegen einen zu laschen Sucher: die Stellen gibt es wirklich."""
    stellen = sum(d.read_text(encoding="utf-8").count("email_service.send_email(")
                  for d in _routen_dateien())
    assert stellen >= 6, f"nur {stellen} Versandstellen gefunden - Sucher pruefen"


# ---------------------------------------------------------------------------
# Gegen die laufende API (nur mit Zusage, siehe Modul-Docstring)
# ---------------------------------------------------------------------------
#
# Genommen wird die **Abweichungs-Mail**, weil sie als einzige Versand-Route
# ohne PDF auskommt. Die Belegversender haengen alle ein WeasyPrint-PDF an und
# scheitern auf einem Entwicklungsrechner ohne passendes Pango schon dort -
# der Mailversand kaeme gar nicht erst dran.


@pytest.fixture(scope="module")
def session():
    assert BASE_URL, "REACT_APP_BACKEND_URL missing"
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def bestellposition(session):
    """Kunde, Lieferant, Artikel und eine bestellte Position."""
    suffix = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-MAIL-{suffix}",
        "company": f"MAILFEHLER GmbH {suffix}",
        "first_name": "Mail", "last_name": f"Kunde_{suffix}",
    })
    assert kunde.status_code == 200, kunde.text
    kunde = kunde.json()

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-MAIL-{suffix}", "name": f"MAILFEHLER Lieferant {suffix}",
    })
    assert lieferant.status_code == 200, lieferant.text
    lieferant = lieferant.json()

    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde["id"],
        "supplier_id": lieferant["id"],
        "status_target": "draft",
        "items": [{
            "article_id": f"art-{suffix}",
            "article_name": "MAILFEHLER_Artikel",
            "quantity": 10000,
            "purchase_price_per_1000": 100,
            "width": 200, "length": 300,
        }],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]

    yield {"order_id": order_id, "item_index": 0}

    session.delete(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/customers/{kunde['id']}", timeout=TIMEOUT)
    session.delete(f"{BASE_URL}/api/suppliers/{lieferant['id']}", timeout=TIMEOUT)


@braucht_teststand
def test_versand_ohne_einrichtung_meldet_503(session, bestellposition):
    """Der Kern: vorher kam hier 200 bzw. 500 statt einer klaren Aussage."""
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-deviation-email",
                     timeout=TIMEOUT, json={
                         "to_email": EMPFAENGER,
                         "subject": "Produktionsabweichung",
                         "body": "Testtext",
                         "order_id": bestellposition["order_id"],
                         "item_index": bestellposition["item_index"],
                     })
    assert r.status_code == 503, r.text
    assert "RESEND_API_KEY" in r.json()["detail"]


@braucht_teststand
def test_kennzeichen_bleibt_aus_wenn_nichts_rausging(session, bestellposition):
    """Die Position gilt nur als gemeldet, wenn die Mail auch raus ist."""
    session.post(f"{BASE_URL}/api/warehouse/incoming/send-deviation-email",
                 timeout=TIMEOUT, json={
                     "to_email": EMPFAENGER, "subject": "Produktionsabweichung",
                     "body": "Testtext",
                     "order_id": bestellposition["order_id"],
                     "item_index": bestellposition["item_index"],
                 })

    order = session.get(f"{BASE_URL}/api/purchase-orders/{bestellposition['order_id']}",
                        timeout=TIMEOUT).json()
    position = order["items"][bestellposition["item_index"]]
    assert not position.get("deviation_email_sent")
    assert not position.get("deviation_email_sent_at")


@braucht_teststand
def test_ohne_belegbezug_bleibt_es_bei_400(session):
    """Bestandsverhalten aus AUDIT.md #7 - greift vor dem Versand."""
    r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-deviation-email",
                     timeout=TIMEOUT,
                     json={"to_email": EMPFAENGER, "subject": "Test", "body": "Test"})
    assert r.status_code == 400, r.text
