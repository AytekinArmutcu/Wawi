"""
Empfaenger und Versandprotokoll (AUDIT.md #7, zweite Haelfte).

Der Inhalt einer Mail war seit `utils/mail_guard.py` gebaendigt, der
**Empfaenger** blieb ein freies Textfeld. Damit ging ein echtes Angebot mit
Preisen, Adressen und Ansprechpartnern an jede Adresse der Welt - mit dem
Briefkopf der Firma, und ohne dass irgendwo eine Spur davon blieb.

Zwei Regeln stehen hier auf dem Pruefstand:

* **C** - die Adresse muss zum Beleg gehoeren: hinterlegt beim Kunden oder
  Lieferanten, oder wenigstens auf derselben Domain. Freemail-Domains sind
  ausdruecklich **kein** Tor: eine Kundenadresse bei gmail.com gilt exakt,
  aber sie erlaubt nicht ihre 1,8 Milliarden Nachbarn.
* **D** - jeder gelungene Versand steht in `sent_emails`.

**Es wird in dieser Datei kein `send-email` aufgerufen.** Resend verschickt
mit gueltigem Key echte Post an echte Kundenadressen (CLAUDE.md 5.9). Geprueft
werden deshalb die Regel selbst (Unit), die Verdrahtung (ein Sucher ueber
alle Versender) und das Protokoll ueber seine Lese-Endpunkte.
"""
import ast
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

from models import UserRole  # noqa: E402
from routes.helpers import auskunft, versand  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TEST_VERSAND_{uuid.uuid4().hex[:8]}"

BACKEND = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Die Regel, ohne Datenbank
# ---------------------------------------------------------------------------

def test_domain_wird_klein_und_ohne_rand_gelesen():
    assert versand.domain_von("  Max.Mustermann@Kunde.DE ") == "kunde.de"
    assert versand.domain_von("") == ""
    assert versand.domain_von(None) == ""


def test_die_hinterlegte_adresse_ist_stamm():
    assert versand.herkunft_von("einkauf@kunde.de", {"einkauf@kunde.de"},
                                {"kunde.de"}, set()) == versand.STAMM


def test_gross_und_kleinschreibung_zaehlt_nicht():
    """Adressen kommen aus einem Textfeld - `Einkauf@Kunde.DE` ist dieselbe."""
    assert versand.herkunft_von(" Einkauf@Kunde.DE ", {"einkauf@kunde.de"},
                                set(), set()) == versand.STAMM


def test_der_kollege_auf_derselben_domain_darf():
    """Der Fall, um den es geht: 'schicken Sie das auch an die Disposition'."""
    assert versand.herkunft_von("disposition@kunde.de", {"einkauf@kunde.de"},
                                {"kunde.de"}, set()) == versand.DOMAIN


def test_eine_fremde_domain_ist_frei():
    assert versand.herkunft_von("wer@ganz-woanders.tld", {"einkauf@kunde.de"},
                                {"kunde.de"}, set()) == versand.FREI


def test_mitarbeiter_sind_intern():
    assert versand.herkunft_von("chef@firma.de", set(), set(),
                                {"chef@firma.de"}) == versand.INTERN


def test_eine_leere_adresse_ist_niemals_erlaubt():
    assert versand.herkunft_von("", {"a@b.de"}, {"b.de"}, set()) == versand.FREI


def test_freemail_gilt_exakt_aber_oeffnet_nicht_die_nachbarschaft():
    """Der Kern der Regel.

    Ein Kunde mit `kunde@gmail.com` ist im Handel normal. Zaehlte seine
    Domain, waere jede Privatadresse der Welt wieder erlaubt - die Regel
    haette sich selbst aufgehoben.
    """
    adressen = {"kunde@gmail.com"}
    domains = {d for d in {versand.domain_von(a) for a in adressen}
               if d not in versand.FREEMAIL}
    assert versand.herkunft_von("kunde@gmail.com", adressen, domains, set()) == versand.STAMM
    assert versand.herkunft_von("jemand@gmail.com", adressen, domains, set()) == versand.FREI


def test_die_freemail_liste_kennt_die_haeuser_dieses_hauses():
    """Beutel und Folien kommen aus Ostasien - qq.com ist dort Alltag."""
    for domain in ("gmail.com", "web.de", "gmx.de", "t-online.de", "outlook.com",
                   "qq.com", "163.com", "yahoo.com", "icloud.com"):
        assert domain in versand.FREEMAIL, domain


# ---------------------------------------------------------------------------
# Die Regel mit Stammdaten
# ---------------------------------------------------------------------------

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
    """Gerade so viel Datenbank, wie `erlaubte_adressen` anfasst."""

    def __init__(self, kunden=(), lieferanten=(), nutzer=(), firma=None):
        self.customers = _Sammlung(kunden)
        self.suppliers = _Sammlung(lieferanten)
        self.users = _Sammlung(nutzer)
        self.company_settings = _Sammlung([firma] if firma else [])


def _lauf(coro):
    import asyncio
    return asyncio.new_event_loop().run_until_complete(coro)


KUNDE = {
    "id": "k1",
    "email_order_confirmation": "auftrag@kunde.de",
    "email_invoices": "buchhaltung@kunde.de",
    "contacts": [{"email": "einkauf@kunde.de"}, {"email": None}],
}
LIEFERANT = {
    "id": "l1",
    "email_inquiries": "sales@lieferant.cn",
    "email_orders": None,
    "contacts": [{"email": "print@lieferant.cn"}],
}
FIRMA = {"email": "info@wir-selbst.de"}
NUTZER = [{"email": "mitarbeiter@wir-selbst.de"}]


def test_alle_adressen_des_kunden_zaehlen_auch_die_ansprechpartner():
    adressen, _domains, _intern = _lauf(versand.erlaubte_adressen(
        _DB(kunden=[KUNDE], nutzer=NUTZER, firma=FIRMA), kunden_ids=("k1",)))
    assert "auftrag@kunde.de" in adressen
    assert "buchhaltung@kunde.de" in adressen
    assert "einkauf@kunde.de" in adressen


def test_die_domain_des_kunden_traegt_seine_kollegen():
    db = _DB(kunden=[KUNDE], nutzer=NUTZER, firma=FIRMA)
    adressen, domains, intern = _lauf(versand.erlaubte_adressen(db, kunden_ids=("k1",)))
    assert versand.herkunft_von("neu@kunde.de", adressen, domains, intern) == versand.DOMAIN


def test_die_eigene_domain_traegt_eine_neue_kollegin():
    """Sie hat noch keinen Zugang - ein fremder Empfaenger ist sie trotzdem nicht."""
    db = _DB(kunden=[KUNDE], nutzer=NUTZER, firma=FIRMA)
    adressen, domains, intern = _lauf(versand.erlaubte_adressen(db, kunden_ids=("k1",)))
    assert versand.herkunft_von("neue@wir-selbst.de", adressen, domains, intern) == versand.DOMAIN


def test_ein_fremder_kunde_bleibt_draussen():
    """Der eigentliche Leck-Fall: das Angebot von Kunde A an Kunde B."""
    db = _DB(kunden=[KUNDE], nutzer=NUTZER, firma=FIRMA)
    adressen, domains, intern = _lauf(versand.erlaubte_adressen(db, kunden_ids=("k1",)))
    assert versand.herkunft_von("einkauf@wettbewerb.de", adressen, domains, intern) == versand.FREI


def test_ein_freemail_kunde_oeffnet_nicht_die_ganze_domain():
    kunde = {"id": "k2", "email_invoices": "chef@gmx.de", "contacts": []}
    db = _DB(kunden=[kunde], nutzer=NUTZER, firma=FIRMA)
    adressen, domains, intern = _lauf(versand.erlaubte_adressen(db, kunden_ids=("k2",)))
    assert versand.herkunft_von("chef@gmx.de", adressen, domains, intern) == versand.STAMM
    assert versand.herkunft_von("fremd@gmx.de", adressen, domains, intern) == versand.FREI


def test_die_einkaufsanfrage_kennt_alle_lieferanten():
    """Ihr Versand-Dialog bietet alle an (CLAUDE.md 5.9) - eine Nachproduktion
    geht regelmaessig an ein zweites Haus. Der Beleg selbst nennt sie nicht."""
    db = _DB(lieferanten=[LIEFERANT], nutzer=NUTZER, firma=FIRMA)
    adressen, _d, _i = _lauf(versand.erlaubte_adressen(db, alle_lieferanten=True))
    assert "sales@lieferant.cn" in adressen
    ohne = _lauf(versand.erlaubte_adressen(db))[0]
    assert "sales@lieferant.cn" not in ohne


def test_das_angebot_bleibt_beim_beleg():
    """Gegenprobe: `alle_lieferanten` ist die Ausnahme, nicht die Regel."""
    db = _DB(kunden=[KUNDE], lieferanten=[LIEFERANT], nutzer=NUTZER, firma=FIRMA)
    adressen, domains, intern = _lauf(versand.erlaubte_adressen(db, kunden_ids=("k1",)))
    assert versand.herkunft_von("sales@lieferant.cn", adressen, domains, intern) == versand.FREI


# ---------------------------------------------------------------------------
# Wer darf ueber die Regel hinaus
# ---------------------------------------------------------------------------

class _Nutzer:
    def __init__(self, rolle):
        self.role = rolle
        self.id = "u1"


def _pruefe(rolle, adresse):
    db = _DB(kunden=[KUNDE], nutzer=NUTZER, firma=FIRMA)
    return _lauf(versand.pruefe_empfaenger(db, adresse, _Nutzer(rolle), kunden_ids=("k1",)))


def test_ein_mitarbeiter_kommt_an_eine_fremde_adresse_nicht_vorbei():
    with pytest.raises(HTTPException) as fehler:
        _pruefe(UserRole.EMPLOYEE, "irgendwer@fremd.tld")
    assert fehler.value.status_code == 403


def test_die_absage_sagt_auch_wie_es_doch_geht():
    """Ein 403 ohne Ausweg ist eine Sackgasse, kein Hinweis."""
    with pytest.raises(HTTPException) as fehler:
        _pruefe(UserRole.EMPLOYEE, "irgendwer@fremd.tld")
    text = str(fehler.value.detail).lower()
    assert "ansprechpartner" in text and "administrator" in text


def test_ein_mitarbeiter_darf_an_die_domain_des_kunden():
    assert _pruefe(UserRole.EMPLOYEE, "disposition@kunde.de") == versand.DOMAIN


def test_ein_administrator_darf_darueber_hinaus_und_es_steht_im_protokoll():
    """Den Fall gibt es wirklich - Steuerberater, Spediteur, Handelsvertreter.

    Der einzige andere Ausweg waere, fuer jeden Einzelfall einen
    Ansprechpartner zu erfinden; damit verdirbt man genau die Stammdaten, auf
    denen die Regel steht.
    """
    assert _pruefe(UserRole.ADMIN, "kanzlei@steuerberater.de") == versand.FREI


# ---------------------------------------------------------------------------
# Der Sucher: ist jeder Versender verdrahtet?
# ---------------------------------------------------------------------------

def _funktionen(datei: Path):
    baum = ast.parse(datei.read_text(encoding="utf-8"))
    quelle = datei.read_text(encoding="utf-8")
    for knoten in ast.walk(baum):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield knoten.name, (ast.get_source_segment(quelle, knoten) or "")


def _versender():
    """Jede Funktion unter `routes/`, die tatsaechlich eine Mail abschickt."""
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        for name, quelle in _funktionen(datei):
            zeilen = [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]
            code = "\n".join(zeilen)
            if "email_service.send_email(" in code:
                yield f"{datei.name}::{name}", code


#: Pruefung und Protokoll gibt es in **zwei** Formen: fuer einen Empfaenger und
#: seit 2026-09-17 fuer mehrere Adressen derselben Firma in einer Mail
#: (CLAUDE.md 5.9b). Der Sucher prueft die **Absicht**, nicht den Namen - sonst
#: haette die Umstellung auf Empfaengerlisten ihn stillschweigend entschaerft,
#: und genau das soll er ja verhindern.
PRUEFER = ("pruefe_empfaenger(", "pruefe_empfaenger_liste(")
PROTOKOLL = ("protokolliere(", "protokolliere_viele(")


def _stelle(code: str, formen) -> int | None:
    """Frueheste Fundstelle einer der Formen, sonst ``None``."""
    treffer = [code.index(f) for f in formen if f in code]
    return min(treffer) if treffer else None


def test_jeder_versender_prueft_den_empfaenger():
    """Ohne diesen Sucher waere der naechste Versender wieder offen."""
    offen = [name for name, code in _versender() if _stelle(code, PRUEFER) is None]
    assert not offen, "Versand ohne Empfaengerpruefung:\n  " + "\n  ".join(offen)


def test_jeder_versender_schreibt_ins_protokoll():
    offen = [name for name, code in _versender() if _stelle(code, PROTOKOLL) is None]
    assert not offen, "Versand ohne Protokolleintrag:\n  " + "\n  ".join(offen)


def test_jede_adresse_der_liste_wird_geprueft():
    """Die Listenform darf nicht nur die erste Adresse pruefen.

    Sonst waere die Regel aus C ueber eine zweite Adresse im selben Aufruf
    umgangen: eine erlaubte Adresse vorn, die fremde dahinter.
    """
    quelle = (BACKEND / "routes" / "helpers" / "versand.py").read_text(encoding="utf-8")
    rumpf = quelle.split("async def pruefe_empfaenger_liste")[1].split("\nasync def ")[0]
    assert "for adresse in adressen:" in rumpf, "prueft nicht jede Adresse"
    assert "raise HTTPException" in rumpf, "lehnt eine fremde Adresse nicht ab"


def test_geprueft_wird_bevor_die_mail_gebaut_wird():
    """Die Reihenfolge ist der eigentliche Schutz.

    Stuende die Pruefung hinter `send_email`, waere sie Dekoration - die Mail
    waere dann laengst raus. Sie steht deshalb ganz vorn, noch vor dem PDF:
    ein abgelehnter Empfaenger kostet nicht einmal eine Rendering-Runde.

    Genau darum ruft **diese Datei kein `send-email` auf** (CLAUDE.md 5.9):
    die Eigenschaft laesst sich am Code festmachen, ohne echte Post an echte
    Kundenadressen zu riskieren.
    """
    falsch = []
    for name, code in _versender():
        if _stelle(code, PRUEFER) > code.index("email_service.send_email("):
            falsch.append(name)
    assert not falsch, "Empfaenger erst nach dem Versand geprueft: " + ", ".join(falsch)


def test_protokolliert_wird_erst_nach_der_erfolgspruefung():
    """Ein Eintrag heisst 'ist rausgegangen', nicht 'wurde versucht'.

    Steht `protokolliere` vor `assert_mail_versendet`, sammelt das Protokoll
    Mails, die nie ankamen (AUDIT.md #16) - und behauptete damit genau das
    Gegenteil dessen, wofuer es da ist.
    """
    falsch = []
    for name, code in _versender():
        if "assert_mail_versendet(" not in code:
            falsch.append(f"{name}: keine Erfolgspruefung")
            continue
        if _stelle(code, PROTOKOLL) < code.index("assert_mail_versendet("):
            falsch.append(f"{name}: protokolliert vor der Pruefung")
    assert not falsch, "\n  ".join(falsch)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    namen = {name for name, _ in _versender()}
    assert len(namen) >= 5, namen
    for pflicht in ("sales.py::send_sales_quote_email",
                    "invoices.py::send_invoice_email",
                    "warehouse.py::send_deviation_email"):
        assert pflicht in namen, pflicht


def test_die_leseendpunkte_haengen_an_einem_geschuetzten_router():
    """Der Modul-Waechter haengt am Router (CLAUDE.md 5.8).

    Wanderte ein `/mails` in `auth.py` oder `dashboard.py`, saehe jeder
    Angemeldete jedes Versandprotokoll - die beiden Router sind bewusst ohne
    Waechter.
    """
    erlaubt = {"sales.py", "purchase.py", "invoices.py"}
    gefunden = {}
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        if '/mails"' in datei.read_text(encoding="utf-8"):
            gefunden[datei.name] = True
    assert gefunden, "kein Leseendpunkt gefunden"
    assert set(gefunden) <= erlaubt, sorted(gefunden)


# ---------------------------------------------------------------------------
# Die Auskunft kennt die neue Sammlung
# ---------------------------------------------------------------------------

def _fundstellen(tabelle):
    return [f for f in tabelle if f.sammlung == "sent_emails"]


def test_das_protokoll_steht_in_der_auskunft_aller_drei_betroffenen():
    assert _fundstellen(auskunft.KUNDE), "fehlt in der Kundenauskunft"
    assert _fundstellen(auskunft.LIEFERANT), "fehlt in der Lieferantenauskunft"
    assert _fundstellen(auskunft.MITARBEITER), "fehlt in der Mitarbeiterauskunft"


def test_die_mitarbeiterauskunft_nennt_den_empfaenger_nicht():
    """'Hat Beleg X am Tag Y verschickt' ist die Angabe ueber die Person.

    **Wer** ihn bekommen hat, ist die Angabe ueber eine andere - sie gehoert
    in deren Auskunft, nicht in diese (Art. 15 Abs. 4).
    """
    fund = _fundstellen(auskunft.MITARBEITER)[0]
    assert fund.nur, "ohne `nur` ginge der ganze Eintrag mit"
    assert "recipient" not in fund.nur


def test_kunde_und_lieferant_werden_ueber_ihr_eigenes_feld_gefunden():
    assert _fundstellen(auskunft.KUNDE)[0].felder == ("customer_id",)
    assert _fundstellen(auskunft.LIEFERANT)[0].felder == ("supplier_id",)


def test_die_einkaufsseite_haengt_das_protokoll_nicht_an_den_kunden():
    """Sonst stuende die Lieferantenadresse in der Kundenauskunft.

    Genau die nimmt `INTERN_IM_KUNDENEXPORT` sonst heraus - die Bezugsquelle
    gehoert nicht in eine Datei, die zum Herausgeben gedacht ist.
    """
    quelle = (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    bloecke = []
    for form in PROTOKOLL:
        bloecke += [b for b in quelle.split("await " + form)[1:]]
    assert bloecke, "kein Protokollaufruf in purchase.py gefunden"
    for block in bloecke:
        aufruf = block.split(")")[0]
        assert "kunde_id=" not in aufruf, aufruf.strip()[:120]


def test_der_nutzerbezug_laeuft_ueber_die_id():
    """`sent_by` traegt die ID, den Namen loest `mit_namen` auf (CLAUDE.md 5.11)."""
    from routes.helpers import nutzer
    assert "sent_by" in nutzer.NUTZER_FELDER
    quelle = (BACKEND / "routes" / "helpers" / "versand.py").read_text(encoding="utf-8")
    codezeilen = [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]
    assert "current_user.email" not in "\n".join(codezeilen)


# ---------------------------------------------------------------------------
# Die Endpunkte
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    daten = r.json()
    s.headers.update({"Authorization": f"Bearer {daten['access_token']}"})
    s.nutzer_id = (daten.get("user") or {}).get("id")
    yield s
    s.close()


PFADE = [
    "/api/sales-quotes",
    "/api/order-confirmations",
    "/api/purchase-inquiries",
    "/api/purchase-orders",
    "/api/invoices",
]


@braucht_api
@pytest.mark.parametrize("pfad", PFADE)
def test_jeder_beleg_hat_ein_versandprotokoll(session, pfad):
    r = session.get(f"{BASE_URL}{pfad}/{uuid.uuid4()}/mails", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json() == [], "ein unbekannter Beleg hat nichts verschickt"


def _eintrag(nutzer_id: str, belegart: str, beleg_id: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "document_type": belegart,
        "document_id": beleg_id,
        "document_number": MARKE,
        "recipient": "einkauf@kunde.de",
        "herkunft": versand.STAMM,
        "subject": f"Angebot {MARKE}",
        "attachments": ["Angebot.pdf"],
        "sent_by": nutzer_id,
        "sent_at": "2026-09-10T08:00:00+00:00",
        "customer_id": None,
        "supplier_id": None,
    }


def _direkt():
    """Eine Verbindung fuer die Vorbereitung.

    `sent_emails` ist eine **neue** Sammlung - hier steht nichts, was jemandem
    fehlen koennte. Geloescht wird trotzdem ausschliesslich ueber die eigenen
    IDs (CLAUDE.md, Umgang mit der lokalen Datenbank).
    """
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    return client, client[os.environ.get("DB_NAME", "business_central")]


@braucht_api
def test_das_protokoll_nennt_wer_wann_wohin(session):
    client, db = _direkt()
    beleg = str(uuid.uuid4())
    eintrag = _eintrag(session.nutzer_id, "sales_quote", beleg)
    try:
        db.sent_emails.insert_one(dict(eintrag))
        r = session.get(f"{BASE_URL}/api/sales-quotes/{beleg}/mails", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        zeilen = r.json()
        assert len(zeilen) == 1
        zeile = zeilen[0]
        assert zeile["recipient"] == "einkauf@kunde.de"
        assert zeile["subject"] == f"Angebot {MARKE}"
        assert zeile["attachments"] == ["Angebot.pdf"]
        # Gespeichert ist die ID, angezeigt wird der Name (CLAUDE.md 5.11).
        assert zeile["sent_by"] == session.nutzer_id
        assert zeile.get("sent_by_name"), "der Name fehlt"
        assert "@" not in zeile["sent_by"], "am Eintrag steht eine Adresse"
    finally:
        db.sent_emails.delete_one({"id": eintrag["id"]})
        client.close()


@braucht_api
def test_das_protokoll_eines_belegs_zeigt_nur_dessen_mails(session):
    client, db = _direkt()
    meins, fremd = str(uuid.uuid4()), str(uuid.uuid4())
    a = _eintrag(session.nutzer_id, "sales_quote", meins)
    b = _eintrag(session.nutzer_id, "sales_quote", fremd)
    try:
        db.sent_emails.insert_many([dict(a), dict(b)])
        r = session.get(f"{BASE_URL}/api/sales-quotes/{meins}/mails", timeout=TIMEOUT)
        assert [z["id"] for z in r.json()] == [a["id"]]
    finally:
        db.sent_emails.delete_many({"id": {"$in": [a["id"], b["id"]]}})
        client.close()


@braucht_api
def test_dieselbe_id_unter_einer_anderen_belegart_ist_ein_anderes_protokoll(session):
    """Belege verschiedener Art tragen eigene UUIDs - aber verlassen soll sich
    das Protokoll darauf nicht."""
    client, db = _direkt()
    beleg = str(uuid.uuid4())
    a = _eintrag(session.nutzer_id, "sales_quote", beleg)
    b = _eintrag(session.nutzer_id, "invoice", beleg)
    try:
        db.sent_emails.insert_many([dict(a), dict(b)])
        r = session.get(f"{BASE_URL}/api/invoices/{beleg}/mails", timeout=TIMEOUT)
        assert [z["id"] for z in r.json()] == [b["id"]]
    finally:
        db.sent_emails.delete_many({"id": {"$in": [a["id"], b["id"]]}})
        client.close()


@braucht_api
def test_die_neueste_mail_steht_oben(session):
    client, db = _direkt()
    beleg = str(uuid.uuid4())
    alt = _eintrag(session.nutzer_id, "sales_quote", beleg)
    alt["sent_at"] = "2026-01-01T08:00:00+00:00"
    neu = _eintrag(session.nutzer_id, "sales_quote", beleg)
    neu["sent_at"] = "2026-09-01T08:00:00+00:00"
    try:
        db.sent_emails.insert_many([dict(alt), dict(neu)])
        r = session.get(f"{BASE_URL}/api/sales-quotes/{beleg}/mails", timeout=TIMEOUT)
        assert [z["id"] for z in r.json()] == [neu["id"], alt["id"]]
    finally:
        db.sent_emails.delete_many({"id": {"$in": [alt["id"], neu["id"]]}})
        client.close()


@braucht_api
def test_ein_zweiter_versand_an_dieselbe_adresse_ist_keine_dublette(session):
    """Genau das soll das Protokoll zeigen - nicht wegoptimieren."""
    client, db = _direkt()
    beleg = str(uuid.uuid4())
    a = _eintrag(session.nutzer_id, "sales_quote", beleg)
    b = _eintrag(session.nutzer_id, "sales_quote", beleg)
    try:
        db.sent_emails.insert_many([dict(a), dict(b)])
        r = session.get(f"{BASE_URL}/api/sales-quotes/{beleg}/mails", timeout=TIMEOUT)
        assert len(r.json()) == 2
    finally:
        db.sent_emails.delete_many({"id": {"$in": [a["id"], b["id"]]}})
        client.close()
