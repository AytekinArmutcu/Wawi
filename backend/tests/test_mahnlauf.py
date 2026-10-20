"""
Mahnlauf je Kunde (CLAUDE.md 5.6c).

Ein Brief je Kunde mit allen ueberfaelligen Rechnungen, nach den Mustern der
Betreiberin ("Zahlungserinnerung KD 6507", "Mahnung KD 7106"). Je Rechnung
weiter eine Mahnung (`dunning_processes`) mit eigener Stufe und MH-Nummer,
gebuendelt in `dunning_runs`. Keine Mahngebuehr, keine Verzugszinsen.

Teil 1: die Vorlage mit festen Daten (ohne API).
Teil 2: der Weg durch die API (CI gegen eine leere Datenbank) - aufgeraeumt
wird ueber die Datenbank, weil gemahnte Rechnungen nicht mehr loeschbar sind
(Folgebelege, CLAUDE.md 5.6a).
"""
import os
import re
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
#: Vor dem Rueckfall unten: nur mit einer echten Datenbank laesst sich
#: aufraeumen (gemahnte Rechnungen loescht die API nicht mehr).
MONGO_GESETZT = bool(os.environ.get("MONGO_URL"))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
TIMEOUT = 30
MARKE = f"TEST_MAHNLAUF_{uuid.uuid4().hex[:8]}"

PAYLOAD = "<b>PWNED</b>"
ESCAPED = "&lt;b&gt;PWNED&lt;/b&gt;"


# ---------------------------------------------------------------------------
# Teil 1: Vorlage
# ---------------------------------------------------------------------------

def _tpl():
    from services.templates import dunning
    return dunning


FIRMA_INFO = {
    "name": "ENOL Folien GmbH", "managing_director": "Olcay Okuslu",
    "email": "info@enol.example", "commercial_register": "Lübeck",
    "commercial_register_number": "HRB 6357", "phone": "0451 880523", "fax": "0451 88052322",
    "iban": "DE94 2135 2240 0110 0205 18", "bic": "NOLADE21HOL",
    "bank_name": "Sparkasse Holstein", "tax_number": "DE814544356",
}


def _firma(**info):
    return {"company_name": "ENOL Folien &amp; Verpackungen", "street": "Rapsacker 13",
            "plz_city": "23556 Lübeck", "city": "Lübeck", "logo_html": "<img src='x'>",
            "info": {**FIRMA_INFO, **info}}


KUNDE = {"company": "Fischer Süßwaren GmbH", "customer_number": "7106",
         "billing_address": {"street": "Diepholzer Str. 80", "postal_code": "27232",
                             "city": "Sulingen", "country": "Deutschland"}}


def _zeile(nr="475753", stufe=1, bezahlt=0.0, netto=8707.03, steuer=1654.34, brutto=10361.37,
           tage=58, datum="2026-08-17T10:27:52"):
    return {"datum": datum, "beleg_nr": nr, "netto": netto, "steuer": steuer, "brutto": brutto,
            "bezahlt": bezahlt, "tage_offen": tage, "stufe": stufe}


NUTZERIN = {"salutation": "frau", "first_name": "Nur", "last_name": "Okuslu"}


def _render(zeilen, kunde=KUNDE, unterzeichner=NUTZERIN, firma=None):
    return _tpl().render(firma=firma or _firma(), kunde=kunde, zeilen=zeilen,
                         datum="2026-10-14", frist="2026-10-20",
                         unterzeichner=unterzeichner, primary="#86154B")


def _text(html: str) -> str:
    """Sichtbarer Text, Leerraum zusammengezogen - fuer Saetze ueber Tags."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_stufen_als_zahl():
    from models import DUNNING_LEVEL_NUMBER
    assert DUNNING_LEVEL_NUMBER == {"zahlungserinnerung": 1, "first_reminder": 2,
                                    "second_reminder": 3, "final_notice": 4, "legal_action": 5}


def test_texte_stufe_1_woertlich():
    html = _render([_zeile(stufe=1)])
    text = _text(html)
    assert "<h1>ZAHLUNGSERINNERUNG</h1>" in html
    assert "Sehr geehrte Damen und Herren," in text
    assert ("sicher ist es Ihrer Aufmerksamkeit entgangen, dass folgende Rechnungen "
            "zur Zahlung fällig sind:") in text
    assert "Bitte zahlen Sie den offenen Betrag umgehend, bis spätestens 20.10.2026" in text
    assert ("Sollten Sie den Betrag in der Zwischenzeit zur Zahlung angewiesen haben, "
            "sehen Sie dieses Schreiben bitte als erledigt an.") in text
    assert "Mit freundlichen Grüßen" in text
    for spalte in ("Datum", "Beleg-Nr.", "Netto", "MwSt", "Brutto", "Tage offen", "Mahnstufe"):
        assert f">{spalte}</th>" in html, spalte


def test_texte_stufe_2_woertlich_und_kurze_tabelle():
    html = _render([_zeile(stufe=2)])
    text = _text(html)
    assert "<h1>MAHNUNG</h1>" in html
    assert "leider konnten wir noch keinen Geldeingang verzeichnen." in text
    assert "Folgende Rechnungen sind zur Zahlung fällig:" in text
    assert "Bitte zahlen Sie den offenen Betrag bis spätestens 20.10.2026" in text
    assert "umgehend" not in text
    assert ("Sollten Sie den Betrag bereits zur Zahlung angewiesen haben, "
            "sehen Sie dieses Schreiben als erledigt an.") in text
    assert ">Netto</th>" not in html and ">MwSt</th>" not in html
    for spalte in ("Datum", "Beleg-Nr.", "Brutto", "Tage offen", "Mahnstufe"):
        assert f">{spalte}</th>" in html, spalte


def test_stufe_3_wie_2_stufe_4_und_5_mit_zusatz():
    tpl = _tpl()
    assert tpl.TEXTE[3] == tpl.TEXTE[2]
    assert tpl.TEXTE[4]["titel"] == "LETZTE MAHNUNG"
    assert tpl.TEXTE[5]["titel"] == "MAHNUNG – RECHTLICHE SCHRITTE"
    for stufe in (4, 5):
        t = tpl.TEXTE[stufe]
        assert t["zusatz"], stufe
        assert t["einleitung"] == tpl.TEXTE[2]["einleitung"]
        assert t["tabelle"] == "kurz"
        assert t["zusatz"] in _text(_render([_zeile(stufe=stufe)]))
    assert "rechtliche Schritte" in tpl.TEXTE[4]["zusatz"]
    assert "Inkasso" in tpl.TEXTE[5]["zusatz"] and "Rechtsanwalt" in tpl.TEXTE[5]["zusatz"]
    assert tpl.TEXTE[1]["zusatz"] is None and tpl.TEXTE[2]["zusatz"] is None


def test_gemischte_stufen_die_hoechste_gilt():
    html = _render([_zeile("A-1", stufe=1, datum="2026-08-01"),
                    _zeile("A-2", stufe=3, datum="2026-08-02")])
    assert "<h1>MAHNUNG</h1>" in html
    assert ">Netto</th>" not in html
    zeilen = re.findall(r"<tr>(.*?)</tr>", html.split("<tbody>")[1].split("</tbody>")[0])
    assert zeilen[0].rstrip().endswith('<td class="r">1</td>')
    assert zeilen[1].rstrip().endswith('<td class="r">3</td>')


def test_stufe_des_briefs_begrenzt():
    tpl = _tpl()
    assert tpl.stufe_des_briefs([]) == 1
    assert tpl.stufe_des_briefs([1, 4, 2]) == 4
    assert tpl.stufe_des_briefs([9]) == 5
    assert tpl.stufe_des_briefs([0, None, "x"]) == 1


def test_summen_ohne_waehrungszeichen():
    html = _render([_zeile("A-1", netto=643.71, steuer=122.30, brutto=766.01),
                    _zeile("A-2", netto=8707.03, steuer=1654.34, brutto=10361.37)])
    summe = html.split('<tr class="summe">')[1].split("</tr>")[0]
    assert "Summen:" in summe
    assert "9.350,74" in summe and "1.776,64" in summe and "11.127,38" in summe
    assert "€" not in html and "EUR" not in html
    assert "abzüglich bereits gezahlt" not in html and "Offener Betrag" not in html


def test_teilzahlung_zeigt_offenen_betrag():
    html = _render([_zeile("A-1", stufe=2, brutto=1000.0, bezahlt=250.0),
                    _zeile("A-2", stufe=2, brutto=500.0)])
    text = _text(html)
    assert "Summen: 1.500,00" in text
    assert "abzüglich bereits gezahlt 250,00" in text
    assert "Offener Betrag 1.250,00" in text


def test_keine_gebuehr_und_keine_zinsen():
    text = _text(_render([_zeile(stufe=4)]))
    for wort in ("Mahngebühr", "Gebühr", "Zinsen", "Verzug"):
        assert wort not in text, wort


def test_kopf_absender_anschrift_ort_und_konto():
    html = _render([_zeile()])
    text = _text(html)
    assert '<span class="firma">ENOL Folien &amp; Verpackungen /</span> Rapsacker 13 • 23556 Lübeck' in html
    assert "Fischer Süßwaren GmbH<br>Diepholzer Str. 80<br>27232 Sulingen</div>" in html
    assert "Deutschland" not in html
    assert "Lübeck, 14.10.2026" in text
    assert "Kontoauszug" in text and "Konto : 7106" in text
    assert "<img src='x'>" in html  # Logo


def test_land_nur_ausserhalb_deutschlands():
    tpl = _tpl()
    kunde = {"company": "Wien GmbH",
             "billing_address": {"street": "Ring 1", "postal_code": "1010", "city": "Wien",
                                 "country": "Österreich"}}
    assert tpl.anschrift_zeilen(kunde) == ["Wien GmbH", "Ring 1", "1010 Wien", "Österreich"]
    for land in ("DE", "Deutschland", "Germany", ""):
        kunde["billing_address"]["country"] = land
        assert tpl.anschrift_zeilen(kunde)[-1] == "1010 Wien", land
    # Privatkunde ohne Firma: Vor- und Nachname (utils/format.kunden_anzeige)
    assert tpl.anschrift_zeilen({"first_name": "Erika", "last_name": "Muster"}) == ["Erika Muster"]


def test_unterschrift_mit_und_ohne_anrede():
    tpl = _tpl()
    assert tpl.unterzeichner_text(NUTZERIN) == "Frau N. Okuslu"
    assert tpl.unterzeichner_text({"salutation": "herr", "first_name": "Ralf",
                                   "last_name": "Prange"}) == "Herr R. Prange"
    assert tpl.unterzeichner_text({"salutation": "keine", "first_name": "Nur",
                                   "last_name": "Okuslu"}) == "Nur Okuslu"
    assert tpl.unterzeichner_text({"first_name": "Nur", "last_name": "Okuslu"}) == "Nur Okuslu"
    assert tpl.unterzeichner_text({"salutation": "frau", "last_name": "Okuslu"}) == "Frau Okuslu"
    assert tpl.unterzeichner_text(None) == ""

    html = _render([_zeile()])
    assert '<strong>ENOL Folien GmbH</strong>Frau N. Okuslu' in html
    html = _render([_zeile()], unterzeichner={"first_name": "Nur", "last_name": "Okuslu"})
    assert '<strong>ENOL Folien GmbH</strong>Nur Okuslu' in html


def test_fusszeile_dreispaltig_nur_gesetzte_zeilen():
    html = _render([_zeile()])
    fuss = html.split('<table class="fuss">')[1].split("</table>")[0]
    spalten = re.findall(r"<td>(.*?)</td>", fuss)
    assert len(spalten) == 3
    assert spalten[0].split("<br>") == ["Geschäftsführer: Olcay Okuslu", "E Mail: info@enol.example",
                                        "Handelsregister Lübeck HRB 6357"]
    assert spalten[1].split("<br>") == ["Tel. 0451 880523", "Fax 0451 88052322",
                                        "IBAN: DE94 2135 2240 0110 0205 18", "BIC/Swift: NOLADE21HOL"]
    assert spalten[2].split("<br>") == ["Bankverbindung: Sparkasse Holstein",
                                        "USt-Id-Nr.: DE814544356"]
    assert "Kundenbetreuung" not in html and "KTO" not in html and "BLZ" not in html

    html = _render([_zeile()], firma=_firma(fax="", managing_director="", bic=""))
    fuss = html.split('<table class="fuss">')[1].split("</table>")[0]
    assert "Fax" not in fuss and "Geschäftsführer" not in fuss and "BIC" not in fuss
    assert "Tel. 0451 880523" in fuss

    leer = {k: "" for k in FIRMA_INFO}
    assert '<table class="fuss">' not in _render([_zeile()], firma=_firma(**leer))


def test_nutzertext_wird_escaped():
    kunde = {"company": f"Kunde{PAYLOAD}", "customer_number": f"K{PAYLOAD}",
             "billing_address": {"street": f"Str{PAYLOAD}", "postal_code": "1",
                                 "city": f"Ort{PAYLOAD}", "country": f"Land{PAYLOAD}"}}
    zeile = _zeile(nr=f"AR{PAYLOAD}")
    zeile["notes"] = f"Notiz{PAYLOAD}"
    html = _render([zeile], kunde=kunde,
                   unterzeichner={"salutation": "frau", "first_name": PAYLOAD,
                                  "last_name": f"Nach{PAYLOAD}"})
    assert PAYLOAD not in html
    for teil in (f"Kunde{ESCAPED}", f"Str{ESCAPED}", f"Ort{ESCAPED}", f"Land{ESCAPED}",
                 f"K{ESCAPED}", f"AR{ESCAPED}", f"Nach{ESCAPED}"):
        assert teil in html, teil
    assert "Notiz" not in html  # Notizen stehen nicht im Brief


def test_firmendaten_ueber_den_pdfservice_escaped():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({"company_name": f"Firma{PAYLOAD}", "legal_form": "GmbH",
                        "street": f"Weg{PAYLOAD}", "postal_code": "1", "city": f"Stadt{PAYLOAD}",
                        "managing_director": f"Chef{PAYLOAD}", "iban": f"DE{PAYLOAD}"})
    html = s.generate_dunning_html({"kunde": KUNDE, "zeilen": [_zeile()], "datum": "2026-10-14",
                                    "frist": "2026-10-20", "unterzeichner": NUTZERIN})
    assert PAYLOAD not in html
    assert f"Firma{ESCAPED}" in html and f"Chef{ESCAPED}" in html and f"Stadt{ESCAPED}, 14.10.2026" in html


def test_naechste_stufe_endet_bei_rechtlichen_schritten():
    from routes.invoices import _naechste_stufe
    assert _naechste_stufe([]) == "zahlungserinnerung"
    assert _naechste_stufe([{"dunning_level": "zahlungserinnerung"}]) == "first_reminder"
    alle = [{"dunning_level": s} for s in
            ("zahlungserinnerung", "first_reminder", "second_reminder", "final_notice")]
    assert _naechste_stufe(alle) is None
    assert _naechste_stufe([{"dunning_level": "legal_action"}]) is None


def test_mitarbeiter_pseudonym_nimmt_die_anrede_mit():
    from routes.helpers.loeschen import mitarbeiter_pseudonym
    assert mitarbeiter_pseudonym({"id": "u1", "salutation": "frau"})["salutation"] is None


def test_anrede_nicht_im_mitarbeiterformular():
    from models import User, UserUpdate
    assert "salutation" in User.model_fields
    assert "salutation" not in UserUpdate.model_fields


# ---------------------------------------------------------------------------
# Teil 2: durch die API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def umgebung():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    if not os.environ.get("MONGO_URL") or os.environ["MONGO_URL"] == "mongodb://localhost:27017" \
            and not os.environ.get("DB_NAME"):
        pytest.skip("MONGO_URL/DB_NAME fehlen - die Daten muessen direkt aufgeraeumt werden")
    from pymongo import MongoClient
    from tests._testdaten import sitzung

    s = sitzung()
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    yield s, db
    rechnungen = [r["id"] for r in db.invoices.find({"notes": MARKE}, {"id": 1})]
    db.dunning_runs.delete_many({"invoice_ids": {"$in": rechnungen}})
    db.dunning_processes.delete_many({"invoice_id": {"$in": rechnungen}})
    db.invoices.delete_many({"id": {"$in": rechnungen}})
    db.customers.delete_many({"company": {"$regex": MARKE}})
    client.close()


def _kunde(s, **felder) -> dict:
    zusatz = uuid.uuid4().hex[:6]
    daten = {"company": f"{MARKE} Kunde {zusatz}", "first_name": "Test", "last_name": "Mahnlauf",
             "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                                 "postal_code": "10115", "city": "Berlin", "country": "DE"}}
    daten.update(felder)
    r = s.post(f"{BASE_URL}/api/customers", json=daten, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _rechnung(s, db, kunde, tage_alt: int, netto: float = 1000.0) -> dict:
    """Rechnung ueber die API, versendet; Rechnungsdatum ``tage_alt`` Tage
    zurueck und die Faelligkeit daraus mit dem Zahlungsziel (30 Tage)."""
    r = s.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "notes": MARKE,
        "payment_terms": "net_30",
        "items": [{"article_name": "Beutel", "quantity": 10000, "price_per_1000": netto / 10,
                   "tax_rate": 19.0}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    assert s.put(f"{BASE_URL}/api/invoices/{rechnung['id']}/status", timeout=TIMEOUT,
                 json={"status": "sent"}).status_code == 200
    rechnungsdatum = datetime.now(timezone.utc) - timedelta(days=tage_alt)
    db.invoices.update_one({"id": rechnung["id"]}, {"$set": {
        "invoice_date": rechnungsdatum, "due_date": rechnungsdatum + timedelta(days=30)}})
    return rechnung


def _zaehler(db) -> int:
    return sum(int(d.get("counter") or 0) for d in db.number_counters.find({"key": {"$regex": "^dunning"}}))


def _als_datum(wert) -> date:
    return datetime.fromisoformat(str(wert).replace("Z", "+00:00")).date()


def _zurueckdatieren(db, run_id):
    """Den Wiederholungsschutz (60 s) ueberspringen: die Mahnungen des Laufs
    zwei Minuten aelter machen."""
    vorher = datetime.now(timezone.utc) - timedelta(minutes=2)
    db.dunning_processes.update_many({"dunning_run_id": run_id},
                                     {"$set": {"created_at": vorher, "dunning_date": vorher}})


@braucht_api
def test_mahnlauf_von_anlage_bis_zweiter_stufe(umgebung):
    s, db = umgebung
    kunde = _kunde(s)
    alt = _rechnung(s, db, kunde, tage_alt=60, netto=1000.0)
    juenger = _rechnung(s, db, kunde, tage_alt=45, netto=500.0)

    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    lauf = r.json()
    assert sorted(lauf["invoice_ids"]) == sorted([alt["id"], juenger["id"]])
    assert len(lauf["dunning_ids"]) == 2
    assert lauf["level"] == "zahlungserinnerung"
    assert lauf["customer_name"] == kunde["company"]
    assert _als_datum(lauf["payment_deadline"]) - _als_datum(lauf["run_date"]) == timedelta(days=6)
    assert sorted(lauf["invoice_numbers"]) == sorted([alt["invoice_number"], juenger["invoice_number"]])

    prozesse = {p["invoice_id"]: p for p in db.dunning_processes.find({"dunning_run_id": lauf["id"]})}
    assert set(prozesse) == {alt["id"], juenger["id"]}
    for p in prozesse.values():
        assert p["dunning_level"] == "zahlungserinnerung"
        assert p["dunning_fee"] == 0 and p["interest_amount"] == 0
        assert re.match(r"^MH-\d{4}-\d+$", p["dunning_number"])
        assert _als_datum(p["payment_deadline"]) == _als_datum(lauf["payment_deadline"])
        assert p["created_by"] == db.users.find_one({"email": os.environ.get(
            "TEST_ADMIN_EMAIL", "admin@test.de")})["id"]
        assert isinstance(p["created_at"], datetime)
    # Tage offen = Tage seit dem **Rechnungsdatum** zum Datum des Laufs (wie
    # in den Mustern der Betreiberin): die Rechnungen sind 60 bzw. 45 Tage alt.
    assert abs(prozesse[alt["id"]]["days_overdue"] - 60) <= 1
    assert abs(prozesse[juenger["id"]]["days_overdue"] - 45) <= 1
    assert abs(prozesse[alt["id"]]["due_amount"] - 1190.0) < 0.01
    assert db.invoices.find_one({"id": alt["id"]})["status"] == "overdue"
    assert isinstance(db.dunning_runs.find_one({"id": lauf["id"]})["created_at"], datetime)

    # PDF des Laufs, und das PDF einer seiner Mahnungen ist derselbe Brief
    pdf = s.get(f"{BASE_URL}/api/dunning-runs/{lauf['id']}/pdf", timeout=TIMEOUT)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content.startswith(b"%PDF")
    assert pdf.headers["content-disposition"].startswith("inline")
    einzeln = s.get(f"{BASE_URL}/api/dunning-processes/{lauf['dunning_ids'][0]}/pdf", timeout=TIMEOUT)
    assert einzeln.status_code == 200 and einzeln.content.startswith(b"%PDF")
    assert einzeln.headers["content-disposition"] == pdf.headers["content-disposition"]
    assert "Mahnlauf_" in pdf.headers["content-disposition"]

    # Sofort ein zweiter Lauf: Wiederholungsschutz statt Stufe 2
    zweiter = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]},
                     timeout=TIMEOUT)
    assert zweiter.status_code == 409, zweiter.text

    _zurueckdatieren(db, lauf["id"])
    zweiter = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]},
                     timeout=TIMEOUT)
    assert zweiter.status_code == 200, zweiter.text
    assert zweiter.json()["level"] == "first_reminder"
    stufen = {p["dunning_level"] for p in db.dunning_processes.find(
        {"dunning_run_id": zweiter.json()["id"]})}
    assert stufen == {"first_reminder"}

    # Liste je Kunde, neueste zuerst
    liste = s.get(f"{BASE_URL}/api/dunning-runs", params={"customer_id": kunde["id"]},
                  timeout=TIMEOUT)
    assert liste.status_code == 200
    assert [l["id"] for l in liste.json()] == [zweiter.json()["id"], lauf["id"]]
    assert liste.headers.get("x-total-count") == "2"

    einzel = s.get(f"{BASE_URL}/api/dunning-runs/{lauf['id']}", timeout=TIMEOUT)
    assert einzel.status_code == 200
    assert {d["id"] for d in einzel.json()["dunnings"]} == set(lauf["dunning_ids"])


@braucht_api
def test_gemischte_stufen_und_teilzahlung(umgebung):
    s, db = umgebung
    kunde = _kunde(s)
    erste = _rechnung(s, db, kunde, tage_alt=60)
    lauf = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]},
                  timeout=TIMEOUT).json()
    _zurueckdatieren(db, lauf["id"])

    zweite = _rechnung(s, db, kunde, tage_alt=40)
    db.invoices.update_one({"id": zweite["id"]}, {"$set": {"paid_amount": 100.0}})
    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    lauf = r.json()
    assert lauf["level"] == "first_reminder"  # die hoechste Stufe im Lauf
    prozesse = {p["invoice_id"]: p for p in db.dunning_processes.find({"dunning_run_id": lauf["id"]})}
    assert prozesse[erste["id"]]["dunning_level"] == "first_reminder"
    assert prozesse[zweite["id"]]["dunning_level"] == "zahlungserinnerung"
    assert prozesse[zweite["id"]]["paid_amount"] == 100.0
    assert abs(prozesse[zweite["id"]]["due_amount"] - 1090.0) < 0.01
    pdf = s.get(f"{BASE_URL}/api/dunning-runs/{lauf['id']}/pdf", timeout=TIMEOUT)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    try:
        from PyPDF2 import PdfReader
    except ImportError:
        return
    import io
    text = re.sub(r"\s+", " ", " ".join(
        seite.extract_text() for seite in PdfReader(io.BytesIO(pdf.content)).pages))
    assert "MAHNUNG" in text and "ZAHLUNGSERINNERUNG" not in text
    assert "abzüglich bereits gezahlt" in text and "100,00" in text
    assert "Offener Betrag" in text and "2.280,00" in text  # 1.190 + 1.190 - 100


@braucht_api
def test_bezahlte_rechnung_faellt_heraus(umgebung):
    s, db = umgebung
    kunde = _kunde(s)
    offen = _rechnung(s, db, kunde, tage_alt=50)
    bezahlt = _rechnung(s, db, kunde, tage_alt=50)
    assert s.put(f"{BASE_URL}/api/invoices/{bezahlt['id']}/status", timeout=TIMEOUT,
                 json={"status": "paid"}).status_code == 200

    vorher = _zaehler(db)
    r = s.post(f"{BASE_URL}/api/dunning-runs", timeout=TIMEOUT,
               json={"customer_id": kunde["id"], "invoice_ids": [bezahlt["id"]]})
    assert r.status_code == 400, r.text
    assert bezahlt["invoice_number"] in r.json()["detail"]
    assert _zaehler(db) == vorher, "eine abgelehnte Anlage hat MH-Nummern verbraucht"

    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": kunde["id"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["invoice_ids"] == [offen["id"]]


@braucht_api
def test_absagen(umgebung):
    s, db = umgebung
    ohne_rechnung = _kunde(s)
    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": ohne_rechnung["id"]},
               timeout=TIMEOUT)
    assert r.status_code == 400, r.text
    r = s.post(f"{BASE_URL}/api/dunning-runs", timeout=TIMEOUT,
               json={"customer_id": ohne_rechnung["id"], "invoice_ids": []})
    assert r.status_code == 400, r.text
    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": f"gibt-es-nicht-{MARKE}"},
               timeout=TIMEOUT)
    assert r.status_code == 404, r.text
    r = s.post(f"{BASE_URL}/api/dunning-runs", json={"customer_id": {"$ne": None}}, timeout=TIMEOUT)
    assert r.status_code == 422, r.text
    r = s.post(f"{BASE_URL}/api/dunning-runs", timeout=TIMEOUT,
               json={"customer_id": ohne_rechnung["id"], "invoice_ids": {"$ne": None}})
    assert r.status_code == 422, r.text

    # Die Rechnung eines anderen Kunden gehoert nicht in diesen Lauf
    fremd = _rechnung(s, db, _kunde(s), tage_alt=50)
    r = s.post(f"{BASE_URL}/api/dunning-runs", timeout=TIMEOUT,
               json={"customer_id": ohne_rechnung["id"], "invoice_ids": [fremd["id"]]})
    assert r.status_code == 400, r.text
    assert s.get(f"{BASE_URL}/api/dunning-runs/gibt-es-nicht", timeout=TIMEOUT).status_code == 404
    assert s.get(f"{BASE_URL}/api/dunning-runs/gibt-es-nicht/pdf", timeout=TIMEOUT).status_code == 404


@braucht_api
def test_altbestand_ohne_lauf_bekommt_den_brief_mit_einer_rechnung(umgebung):
    s, db = umgebung
    kunde = _kunde(s)
    rechnung = _rechnung(s, db, kunde, tage_alt=50)
    r = s.post(f"{BASE_URL}/api/dunning-processes", timeout=TIMEOUT,
               json={"invoice_id": rechnung["id"], "dunning_level": "zahlungserinnerung"})
    assert r.status_code in (200, 201), r.text
    prozess = r.json()
    assert prozess.get("dunning_run_id") is None
    pdf = s.get(f"{BASE_URL}/api/dunning-processes/{prozess['id']}/pdf", timeout=TIMEOUT)
    assert pdf.status_code == 200, pdf.text[:300]
    assert pdf.content.startswith(b"%PDF")
    assert "Zahlungserinnerung_MH-" in pdf.headers["content-disposition"]


@braucht_api
def test_eigene_anrede_im_profil(umgebung):
    s, db = umgebung
    try:
        r = s.patch(f"{BASE_URL}/api/users/me", json={"salutation": "Frau"}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        assert r.json()["salutation"] == "frau"
        r = s.patch(f"{BASE_URL}/api/users/me", json={"salutation": "Dr."}, timeout=TIMEOUT)
        assert r.status_code == 422, r.text
        r = s.patch(f"{BASE_URL}/api/users/me", json={"salutation": 5}, timeout=TIMEOUT)
        assert r.status_code == 422, r.text
        r = s.patch(f"{BASE_URL}/api/users/me", json={"salutation": ""}, timeout=TIMEOUT)
        assert r.status_code == 200 and r.json()["salutation"] is None
        r = s.patch(f"{BASE_URL}/api/users/me", json={"salutation": "herr"}, timeout=TIMEOUT)
        assert r.json()["salutation"] == "herr"
    finally:
        s.patch(f"{BASE_URL}/api/users/me", json={"salutation": None}, timeout=TIMEOUT)


def test_lauf_kennt_keine_eigene_nummer():
    """Der Lauf zieht keine Belegnummer; die MH-Nummern stehen an den
    Mahnungen und werden erst nach allen Pruefungen gezogen (CLAUDE.md 5.3)."""
    import inspect

    from routes import invoices
    quelle = inspect.getsource(invoices.create_dunning_run)
    assert quelle.count("generate_dunning_number()") == 1
    assert quelle.index("generate_dunning_number()") > quelle.rindex("status_code=400")
    assert "dunning_fee=0.0" in quelle and "interest_amount=0.0" in quelle
