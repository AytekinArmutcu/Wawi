"""
Zwei kleine, aber taeuschende Stellen (AUDIT.md #45 und #47).

**#45 - Content-Disposition von Hand gebaut.** Der Header der Kundendateien
wird als Zeichenkette zusammengesetzt. Der Upload nimmt beliebige Dateinamen
an und prueft nur die Endung; ein Name mit einem Anfuehrungszeichen schloss
den ``filename="…"``-Wert vorzeitig, und der Rest landete als eigenes
Header-Feld. Der Browser bekam einen kaputten Header und speicherte unter
irgendetwas. `logistics.py` und `invoices.py` machen es ueber `FileResponse`
richtig.

**#47 - Reset leerte die falsche Sammlung.** ``db.counters`` gibt es nicht;
die Nummernvergabe benutzt ``number_counters`` (CLAUDE.md 5.3). Nach einem
Datenbank-Reset lief die Zaehlung also weiter, waehrend der Kommentar
„start fresh" das Gegenteil behauptete.

Reiner Unit-Test.
"""
import inspect
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")


# ---------------------------------------------------------------------------
# #45 Content-Disposition
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name, verboten", [
    ('re"port.pdf', '"'),
    ("a;b.pdf", ";"),
    ("zeile\r\numbruch.pdf", "\r"),
])
def test_gefaehrliche_zeichen_verschwinden(name, verboten):
    from routes.customer_files import _HEADER_UNZULAESSIG

    assert verboten not in _HEADER_UNZULAESSIG.sub("_", name)


def test_normale_namen_bleiben_lesbar():
    from routes.customer_files import _HEADER_UNZULAESSIG

    assert _HEADER_UNZULAESSIG.sub("_", "Druckdaten-2026_v1.pdf") == "Druckdaten-2026_v1.pdf"


def test_download_baut_den_header_bereinigt():
    """Geprueft wird der Rumpf der Download-Route, nicht das ganze Modul."""
    from routes import customer_files

    route = next(f for name, f in vars(customer_files).items()
                 if callable(f) and "download" in name and inspect.iscoroutinefunction(f))
    quelle = inspect.getsource(route)
    assert "Content-Disposition" in quelle
    assert "_HEADER_UNZULAESSIG.sub" in quelle, "Header wird ungefiltert gebaut"
    assert quelle.index("_HEADER_UNZULAESSIG.sub") < quelle.index("Content-Disposition")


def test_umlaute_bleiben_ueber_rfc5987_erhalten():
    """Der ASCII-Teil ist nur der Rueckfall; der echte Name steht in
    `filename*=UTF-8''…`."""
    from routes import customer_files

    quelle = inspect.getsource(customer_files)
    assert "filename*=UTF-8" in quelle
    assert "quote(filename)" in quelle


# ---------------------------------------------------------------------------
# #47 Reset
# ---------------------------------------------------------------------------

def test_reset_leert_die_richtige_zaehlersammlung():
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    assert "db.number_counters.delete_many" in quelle
    assert "db.counters.delete_many" not in quelle, "die Sammlung `counters` gibt es nicht"


def test_zaehler_nur_mit_den_belegen_zurueck():
    """Sonst bekaemen verbliebene und neue Belege dieselben Nummern."""
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    stelle = quelle.index("number_counters.delete_many")
    davor = quelle[:stelle]
    assert "_BELEGSAMMLUNGEN" in davor, "Zaehler werden bedingungslos geleert"


def test_belegsammlungen_sind_die_mit_nummernkreis():
    """Abgleich gegen die Nummerngeneratoren: jede Belegart mit laufender
    Nummer muss in der Liste stehen."""
    from routes.settings import _BELEGSAMMLUNGEN

    erwartet = {
        "sales_inquiries", "sales_quotes", "order_confirmations",
        "purchase_inquiries", "purchase_orders", "invoices",
        "credit_notes", "incoming_invoices", "dunning_processes", "delivery_notes",
    }
    assert erwartet <= set(_BELEGSAMMLUNGEN)


def test_alle_belegsammlungen_werden_auch_geleert():
    """Sonst greift die Bedingung nie und die Zaehler blieben fuer immer stehen."""
    from routes import settings
    from routes.settings import _BELEGSAMMLUNGEN

    quelle = inspect.getsource(settings.reset_database)
    liste = quelle[quelle.index("collections_to_clear = ["):quelle.index("]", quelle.index("collections_to_clear = ["))]
    fehlend = [n for n in _BELEGSAMMLUNGEN if f'"{n}"' not in liste]
    assert not fehlend, f"nicht in collections_to_clear: {fehlend}"


# ---------------------------------------------------------------------------
# #18 Der Reset schuetzt gebuchte Belege
# ---------------------------------------------------------------------------
#
# `POST /settings/reset-database` ist als Aufraeumknopf fuer einen Demo- oder
# Entwicklungsstand gedacht. Auf einem System mit echter Buchhaltung loeschte
# er bis 2026-09-10 kommentarlos auch Rechnungen, die beim Kunden liegen,
# bezahlt sind oder bereits im DATEV-Stapel des Steuerberaters stehen.
#
# **Diese Tests loesen keinen Reset aus.** Geprueft wird ausschliesslich die
# Absage - also der Weg, auf dem nichts geloescht wird. Den Pfad mit dem
# starken Wort ruft hier niemand auf; er ist per Konstruktion der destruktive.

def test_es_gibt_zwei_bestaetigungen():
    from routes.settings import BESTAETIGUNG, BESTAETIGUNG_MIT_BELEGEN

    assert BESTAETIGUNG == "RESET"
    assert BESTAETIGUNG_MIT_BELEGEN == "RESET-INCLUDING-INVOICES"
    assert BESTAETIGUNG != BESTAETIGUNG_MIT_BELEGEN


def test_geschuetzt_sind_die_drei_datev_sammlungen():
    """Genau die, die `routes/datev.py` als exportiert markiert - was in einem
    Buchungsstapel landen kann, ist ein Buchungsbeleg."""
    from routes.settings import GEBUCHTE_BELEGE
    from routes import datev

    sammlungen = {name for name, _ in GEBUCHTE_BELEGE}
    quelle = inspect.getsource(datev.datev_buchungsstapel)
    for name in ("invoices", "credit_notes", "incoming_invoices"):
        assert name in sammlungen, name
        assert f'"{name}"' in quelle, f"{name} wird gar nicht exportiert"


def test_ein_entwurf_ist_nicht_gebucht():
    """Sonst braeuchte jeder Demo-Reset das lange Wort und die Bremse waere
    nur noch laestig."""
    from routes.settings import _gebucht_filter

    filter_ = _gebucht_filter("invoices")
    bedingungen = filter_["$or"]
    status = next(b for b in bedingungen if "status" in b)
    assert "draft" in status["status"]["$nin"]


def test_ein_versendeter_beleg_ist_gebucht():
    from routes.settings import _gebucht_filter

    verboten = _gebucht_filter("invoices")["$or"]
    status = next(b for b in verboten if "status" in b)["status"]["$nin"]
    for stand in ("sent", "paid", "storniert", "overdue"):
        assert stand not in status, f"{stand} gilt faelschlich als Entwurf"


def test_ein_exportierter_beleg_ist_gebucht_egal_in_welchem_stand():
    """Eine exportierte Rechnung steht im Stapel des Steuerberaters - auch
    wenn sie im System noch als Entwurf gefuehrt wird."""
    from routes.settings import _gebucht_filter

    bedingungen = _gebucht_filter("invoices")["$or"]
    assert any("datev_exported_at" in b for b in bedingungen)


def test_jede_eingangsrechnung_zaehlt():
    """Sie kennt keinen Status: ein Dokument, das von aussen hereinkam, samt
    hochgeladener Datei. Einen Entwurf davon gibt es nicht."""
    from routes.settings import _gebucht_filter

    assert _gebucht_filter("incoming_invoices") == {}


def test_geprueft_wird_bevor_geloescht_wird():
    """Die Reihenfolge ist der ganze Schutz.

    Stuende die Pruefung hinter dem ersten `delete_many`, waere sie Dekoration
    - dieselbe Ueberlegung wie beim Index-Check darueber, der aus genau diesem
    Grund schon vorne steht.
    """
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    assert quelle.index("gebuchte_belege(db)") < quelle.index("delete_many")


def test_die_absage_nennt_das_wort_mit_dem_es_doch_geht():
    """Ein 409 ohne Ausweg ist eine Sackgasse."""
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    stelle = quelle.index("status_code=409")
    assert "BESTAETIGUNG_MIT_BELEGEN" in quelle[stelle:stelle + 800]


# ---------------------------------------------------------------------------
# Der Sucher: was bleibt nach einem Reset stehen?
# ---------------------------------------------------------------------------
#
# `sent_emails` (AUDIT.md #7), `customer_files` und `stock_articles` blieben
# nach einem Reset stehen und zeigten danach auf Datensaetze, die es nicht mehr
# gab - Druckdaten und Versandprotokolle geloeschter Kunden inklusive. Das
# faellt nicht auf: der Reset meldet Erfolg.
#
# Deshalb muss jede Sammlung, die der Code anspricht, hier eine Zuordnung
# haben: geleert oder ausdruecklich behalten.

#: Was ein Reset bewusst **nicht** anfasst: Zugaenge, Einstellungen, Vorlagen.
#: `number_counters` steht gesondert dabei - es wird geleert, aber nur, wenn
#: alle Belegsammlungen wirklich leer sind (AUDIT.md #47).
BLEIBT_STEHEN = {
    "users",
    "settings", "company_settings", "product_settings", "business_rules",
    "note_templates", "email_attachments",
    "field_library", "product_templates", "product_template_versions",
    "number_counters",
    # Die Mail-Signaturen sind Firmenangaben wie die Firmendaten (CLAUDE.md 5.9c).
    "mail_signaturen",
}


def _geleerte_sammlungen() -> set:
    from routes import settings

    quelle = inspect.getsource(settings.reset_database)
    anfang = quelle.index("collections_to_clear = [")
    block = quelle[anfang:quelle.index("]", anfang)]
    zeilen = [z for z in block.splitlines() if not z.lstrip().startswith("#")]
    return set(re.findall(r'"([a-z_]+)"', "\n".join(zeilen)))


def _benutzte_sammlungen() -> set:
    backend = Path(__file__).resolve().parents[1]
    benutzt = set()
    for datei in list((backend / "routes").rglob("*.py")) + \
            list((backend / "services").rglob("*.py")):
        for treffer in re.finditer(r"\bdb\.([a-z_]+)\.", datei.read_text(encoding="utf-8")):
            benutzt.add(treffer.group(1))
    return benutzt


def test_jede_sammlung_ist_zugeordnet():
    offen = sorted(_benutzte_sammlungen() - _geleerte_sammlungen() - BLEIBT_STEHEN)
    assert not offen, (
        "Sammlung weder in `collections_to_clear` noch in BLEIBT_STEHEN - "
        "sie ueberlebt einen Reset und zeigt danach ins Leere: " + ", ".join(offen))


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    geleert = _geleerte_sammlungen()
    assert len(geleert) > 30, geleert
    for pflicht in ("customers", "invoices", "sent_emails", "customer_files",
                    "stock_articles"):
        assert pflicht in geleert, pflicht


def test_die_einstellungen_ueberleben_den_reset():
    """Gegenprobe: der Reset ist ein Aufraeumknopf, kein Neuaufsetzen. Wer
    danach kein Firmenlogo und keinen Zugang mehr haette, koennte sich nicht
    einmal anmelden."""
    geleert = _geleerte_sammlungen()
    for bleibt in ("users", "company_settings", "business_rules"):
        assert bleibt not in geleert, bleibt


def test_eine_ausgezahlte_gutschrift_ist_gebucht():
    """Der Status einer Gutschrift bleibt in der Praxis auf `draft`.

    Nachgesehen am 2026-09-10: 234 von 234 im Testbestand, 40 von 40 im echten.
    Gelebt wird sie ueber `settlement_status`. Wer nur `status` prueft, gibt
    jede bereits ausgezahlte Gutschrift zum Loeschen frei - im echten Bestand
    waren das 16 Stueck.
    """
    from routes.settings import _gebucht_filter

    bedingungen = _gebucht_filter("credit_notes")["$or"]
    verrechnung = next(b for b in bedingungen if "settlement_status" in b)
    assert "offen" in verrechnung["settlement_status"]["$nin"]


def test_die_rechnung_kennt_keine_verrechnung():
    """Gegenprobe: `settlement_status` gibt es nur an der Gutschrift."""
    from routes.settings import _gebucht_filter

    assert not any("settlement_status" in b
                   for b in _gebucht_filter("invoices")["$or"])


def test_ein_fehlendes_feld_gilt_nicht_als_gebucht():
    """`$nin` trifft auch Dokumente, in denen das Feld gar nicht vorkommt.

    Ohne `None` in der Liste waere jeder Beleg ohne Status "gebucht" - und der
    Reset liesse sich auf einer frischen Datenbank nie wieder ausfuehren.
    """
    from routes.settings import ENTWURF, UNVERRECHNET

    assert None in ENTWURF
    assert None in UNVERRECHNET
