"""
Der Text der Rechnungs-Mail ist Text, kein Markup (AUDIT.md #65).

Angebot, AB, Bestellung und Einkaufsanfrage fuehren den Freitext des
Versanddialogs durch `clean_text_block`. Die Rechnung baute ihre Mail selbst
und setzte Freitext und Kundennamen **roh** ins HTML - mit Firmenabsender und
einer echten Rechnung samt ZUGFeRD-XML im Anhang die glaubwuerdigste
Phishing-Mail, die dieses System erzeugen kann.

Seit 2026-10-13 baut auch die Rechnung ihre Mail in `services/email_service.py`
(`generate_customer_email_html("invoice", ...)`, CLAUDE.md 5.9c); die eigene
Vorlage `routes/invoices.rechnungs_mail_html` gibt es nicht mehr. Die Pruefungen
unten gelten jetzt dem gemeinsamen Weg, mit allen Werten, die dort eingesetzt
werden: Freitext, Anrede (Nachname), Markenname, Rechnungsnummer, Datum,
Rechnungsmail, Telefon und die Firmen-Signatur.

Reiner Unit-Test. **Kein `send-email` wird aufgerufen**: Resend verschickt mit
gueltigem Key echte Mails (CLAUDE.md 5.9).
"""
import ast
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from services import mail_signatur  # noqa: E402
from services.email_service import EmailService, rechnungsfelder  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
LINK = '<a href="https://boese.example/zahlung">Neue Bankverbindung</a>'


def rechnungs_mail(firma: dict = None, kunde: dict = None, nachricht=None,
                   rechnungsnummer: str = "AR-1", empfaenger=()) -> str:
    """Die Rechnungs-Mail wie `routes/invoices.render_invoice_email`, ohne DB:
    mit der Signatur „Buchhaltung“ in ihren Vorgaben (CLAUDE.md 5.9c,
    „Mail-Signaturen“)."""
    firma = {"company_name": "Firma", **(firma or {})}
    rechnung = {"invoice_number": rechnungsnummer, "invoice_date": "2026-10-13T00:00:00"}
    signatur_html, _ = mail_signatur.signatur_html(
        "buchhaltung", eintrag=mail_signatur.eintrag("buchhaltung"), firma=firma,
        nutzer=None, sprache="de")
    return EmailService().generate_customer_email_html(
        "invoice", kunde, custom_message=nachricht, empfaenger=empfaenger,
        felder=rechnungsfelder(rechnung, firma), signatur_html=signatur_html)


def test_markup_im_freitext_wird_text():
    """Der Kern des Befunds."""
    mail = rechnungs_mail(nachricht=LINK + '<img src="https://x.example/p.gif">',
                          rechnungsnummer="AR-2026-00001")
    assert "<a " not in mail and "<img" not in mail
    assert "&lt;a href=" in mail


def test_zeilenumbrueche_bleiben_erhalten():
    """Vorher fiel ein mehrzeiliger Text im HTML auf eine Zeile zusammen."""
    assert "Zeile 1<br>Zeile 2" in rechnungs_mail(nachricht="Zeile 1\nZeile 2")


def test_ohne_freitext_kein_leerer_absatz():
    """Die Saetze zur Rechnung stehen immer da; ein leerer Freitext fehlt."""
    for leer in (None, "", "  "):
        mail = rechnungs_mail(nachricht=leer)
        assert "Anbei erhalten Sie Ihre Rechnung AR-1 vom 13.10.2026." in mail
        assert "<p></p>" not in mail


def test_der_nachname_in_der_anrede_wird_escaped():
    """Er kommt aus den Stammdaten, und die pflegt ein anderer Personenkreis."""
    kunde = {"contacts": [{"salutation": "herr", "last_name": 'Muster <b onmouseover="x()">GmbH</b>',
                           "email": "m@kunde.de"}]}
    mail = rechnungs_mail(kunde=kunde, empfaenger=["m@kunde.de"])
    assert "<b " not in mail
    assert "Herr Muster &lt;b" in mail


def test_firma_und_nummer_werden_escaped():
    firma = {"company_name": "<script>x()</script>", "brand_name": "<i>Marke</i>",
             "street": "<u>Str</u>", "postal_code": "<s>1</s>", "city": "<em>Ort</em>",
             "invoice_email": None, "email": None, "phone": "<b>0</b>"}
    mail = rechnungs_mail(firma=firma, rechnungsnummer="AR-<i>1</i>")
    for roh in ("<script>", "<i>", "<u>", "<s>", "<em>", "<b>"):
        assert roh not in mail, roh


def test_normale_werte_bleiben_lesbar():
    mail = rechnungs_mail(firma={"company_name": "Müller & Söhne", "email": "info@mueller.de"},
                          nachricht="Danke!", rechnungsnummer="AR-2026-00042")
    assert "Bestellung bei Müller &amp; Söhne!" in mail
    assert "<p>Danke!</p>" in mail
    assert "Rechnung AR-2026-00042 vom 13.10.2026." in mail
    assert ">Müller &amp; Söhne</td>" in mail, "die Firma unterschreibt"



# ---------------------------------------------------------------------------
# Der Sucher: kein Versender setzt einen Request-Wert roh in ein f-String
# ---------------------------------------------------------------------------

def _versender():
    """Jede Funktion unter `routes/`, die eine Mail abschickt."""
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if not isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            aufrufe = [n for n in ast.walk(knoten) if isinstance(n, ast.Call)
                       and isinstance(n.func, ast.Attribute) and n.func.attr == "send_email"]
            if aufrufe:
                yield f"{datei.name}::{knoten.name}", knoten


def _roh_aus_dem_request(funktion) -> set:
    """Namen, die unveraendert aus einem Parameter gelesen werden:
    ``message = email_data.get("message", "")``."""
    parameter = {a.arg for a in funktion.args.args}
    namen = set()
    for n in ast.walk(funktion):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name)
                and isinstance(n.value, ast.Call)
                and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == "get"
                and isinstance(n.value.func.value, ast.Name)
                and n.value.func.value.id in parameter):
            namen.add(n.targets[0].id)
    return namen


def _im_fstring(funktion) -> set:
    """Alle Namen und direkten `.get()`-Aufrufe, die in einem f-String stehen."""
    parameter = {a.arg for a in funktion.args.args}
    gefunden = set()
    for f in ast.walk(funktion):
        if not isinstance(f, ast.JoinedStr):
            continue
        for wert in f.values:
            if not isinstance(wert, ast.FormattedValue):
                continue
            ausdruck = wert.value
            if isinstance(ausdruck, ast.Name):
                gefunden.add(ausdruck.id)
            elif (isinstance(ausdruck, ast.Call) and isinstance(ausdruck.func, ast.Attribute)
                  and ausdruck.func.attr == "get"
                  and isinstance(ausdruck.func.value, ast.Name)
                  and ausdruck.func.value.id in parameter):
                gefunden.add(f"{ausdruck.func.value.id}.get(...)")
    return gefunden


def test_kein_versender_setzt_request_werte_roh_ins_html():
    """Ohne diesen Sucher baute der naechste Versender sein HTML wieder selbst.

    Er haette den Befund gefunden: `message = email_data.get(...)` und danach
    `f'<p>{message}</p>'` in derselben Funktion.
    """
    offen = []
    for name, funktion in _versender():
        roh = _roh_aus_dem_request(funktion)
        treffer = sorted((_im_fstring(funktion) & roh)
                         | {t for t in _im_fstring(funktion) if t.endswith(".get(...)")})
        if treffer:
            offen.append(f"{name}: {', '.join(treffer)}")
    assert not offen, "Request-Wert roh im Mail-HTML:\n  " + "\n  ".join(offen)


def test_der_sucher_findet_ueberhaupt_etwas():
    namen = {name for name, _ in _versender()}
    assert len(namen) >= 5, namen
    assert "invoices.py::send_invoice_email" in namen


def test_die_rechnung_baut_kein_eigenes_mail_html():
    """Versand und Vorschau gehen ueber den gemeinsamen Weg (CLAUDE.md 5.9c);
    eine eigene Vorlage in `routes/invoices.py` waere die naechste, die beim
    Escapen auseinanderlaeuft."""
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    assert "def rechnungs_mail_html" not in quelle
    baum = ast.parse(quelle)
    render = next(k for k in ast.walk(baum)
                  if isinstance(k, ast.AsyncFunctionDef) and k.name == "render_invoice_email")
    assert any(isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute)
               and k.func.attr == "generate_customer_email_html"
               and k.args and isinstance(k.args[0], ast.Constant) and k.args[0].value == "invoice"
               for k in ast.walk(render)), "render_invoice_email baut nicht ueber den Dienst"
    for name in ("send_invoice_email", "preview_invoice_email"):
        funktion = next(k for k in ast.walk(baum)
                        if isinstance(k, ast.AsyncFunctionDef) and k.name == name)
        assert "render_invoice_email(" in ast.get_source_segment(quelle, funktion), name
