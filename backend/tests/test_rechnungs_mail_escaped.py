"""
Der Text der Rechnungs-Mail ist Text, kein Markup (AUDIT.md #65).

Angebot, AB, Bestellung und Einkaufsanfrage fuehren den Freitext des
Versanddialogs durch `clean_text_block`. Die Rechnung baute ihre Mail selbst
und setzte Freitext und Kundennamen **roh** ins HTML - mit Firmenabsender und
einer echten Rechnung samt ZUGFeRD-XML im Anhang die glaubwuerdigste
Phishing-Mail, die dieses System erzeugen kann.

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

from routes.invoices import rechnungs_mail_html  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
LINK = '<a href="https://boese.example/zahlung">Neue Bankverbindung</a>'


def test_markup_im_freitext_wird_text():
    """Der Kern des Befunds."""
    mail = rechnungs_mail_html("Firma", "Kunde", LINK + '<img src="https://x.example/p.gif">',
                               "AR-2026-00001")
    assert "<a " not in mail and "<img" not in mail
    assert "&lt;a href=" in mail


def test_zeilenumbrueche_bleiben_erhalten():
    """Vorher fiel ein mehrzeiliger Text im HTML auf eine Zeile zusammen."""
    mail = rechnungs_mail_html("Firma", "", "Zeile 1\nZeile 2", "AR-1")
    assert "Zeile 1<br>Zeile 2" in mail


def test_ohne_freitext_steht_der_vorgabetext():
    for leer in (None, ""):
        assert "anbei erhalten Sie unsere Rechnung." in rechnungs_mail_html("F", "", leer, "AR-1")


def test_der_kundenname_wird_escaped():
    """Er kommt aus den Stammdaten, und die pflegt ein anderer Personenkreis."""
    mail = rechnungs_mail_html("Firma", 'Muster <b onmouseover="x()">GmbH</b>', None, "AR-1")
    assert "<b " not in mail
    assert "Muster &lt;b" in mail


def test_firma_und_nummer_werden_escaped():
    mail = rechnungs_mail_html("<script>x()</script>", "", None, "AR-<i>1</i>")
    assert "<script>" not in mail and "<i>" not in mail


def test_normale_werte_bleiben_lesbar():
    mail = rechnungs_mail_html("Müller & Söhne", "Schmidt GmbH", "Danke!", "AR-2026-00042")
    assert "Müller &amp; Söhne" in mail
    assert ", Schmidt GmbH," in mail
    assert "<p>Danke!</p>" in mail
    assert "<strong>AR-2026-00042</strong>" in mail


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
