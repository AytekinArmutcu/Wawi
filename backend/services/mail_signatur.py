"""
Mail-Signaturen der Abteilungen (CLAUDE.md 5.9c, „Mail-Signaturen“).

Drei Firmensignaturen, in der Oberflaeche pflegbar (Einstellungen), je ein
Dokument in der Sammlung ``mail_signaturen``:

- ``einkauf`` (Einkaufsanfrage, Bestellung): Vorgabe sind Werte und Logo der
  frueheren festen Einkaufssignatur;
- ``verkauf`` (Angebot, Auftragsbestaetigung): Firmendaten, Firmenlogo;
- ``buchhaltung`` (Rechnung): Firmendaten, Firmenlogo, ohne Person.

Der Server setzt aus festen Feldern einen einheitlichen Firmenblock (Tabelle:
Logo links, Text rechts), darueber optional den persoenlichen Teil des
versendenden Mitarbeiters. **Hier gibt es keine Datenbank**: die Daten fuehrt
`routes/helpers/signaturen.py` zusammen. Jeder eingesetzte Wert ist escaped -
das sind Datenbankwerte, kein Repo-Inhalt.

Statt der festen Felder kann eine Signatur **eigenes HTML** tragen
(``modus: "html"``), ebenso - wenn der Admin es freigibt - die persoenliche
Signatur eines Mitarbeiters (``email_signature_modus: "html"``). Bereinigt
wird in `services/signatur_html.py`, die Platzhalter (``{{name}}`` …)
liefert :func:`platzhalter`.
"""
import base64
import copy
import re
from functools import lru_cache
from pathlib import Path

from models.settings import pruefe_signatur_logo
from services import signatur_html as eigenes_html
from services.absender import gueltige_adresse
from services.email_service import (
    KUNDENMAIL, LIEFERANTENMAIL, _e, _mail_dokument, signatur as persoenliche_signatur,
    vorschau_mit_logo,
)
from utils.mail_guard import clean_text_block

#: Die drei Signaturen, in der Reihenfolge der Oberflaeche.
ARTEN = ("einkauf", "verkauf", "buchhaltung")

#: Ueberschrift und Belege je Signatur, fuer das Formular.
TITEL = {"einkauf": "Einkauf", "verkauf": "Verkauf", "buchhaltung": "Buchhaltung"}
BELEGE = {
    "einkauf": "Einkaufsanfrage, Bestellung",
    "verkauf": "Angebot, Auftragsbestätigung",
    "buchhaltung": "Rechnung",
}

#: Welche Signatur unter welcher Mail steht (Belegart wie in
#: `email_service.KUNDENMAIL` bzw. `LIEFERANTENMAIL`).
ART_DER_BELEGART = {
    "quote": "verkauf", "confirmation": "verkauf",
    "invoice": "buchhaltung",
    "inquiry": "einkauf", "order": "einkauf",
}

#: Die Felder des Firmenblocks; leer = Wert aus den Firmendaten.
FELDER = ("firma", "telefon", "email", "website", "anschrift")
SPRACHEN = ("de", "en", "tr")

#: Die mitgelieferten Dateien der frueheren festen Einkaufssignatur.
SIGNATUREN = Path(__file__).resolve().parent / "templates" / "signaturen"

#: Breite des Logos im Block (wie die fruehere Einkaufssignatur).
LOGO_BREITE = 78


def _leere_bezeichnung():
    return {sprache: "" for sprache in SPRACHEN}


#: Was ohne gespeichertes Dokument gilt. Es wird nichts geseedet; das erste
#: ``PUT`` legt das Dokument an. Die Werte der Einkaufssignatur stammen aus
#: der frueheren festen Vorlage ``templates/signaturen/einkauf.html``.
VORGABEN = {
    "einkauf": {
        "aktiv": True, "mit_person": True,
        "bezeichnung": {"de": "Einkaufsabteilung", "en": "Purchasing department",
                        "tr": "Satın alma departmanı"},
        "firma": "Enol Folien & Verpackungen GmbH",
        "telefon": "+49 (0)451 880 523 0",
        "email": "einkauf@enolfolien.de",
        "website": "www.enolfolien.de",
        "anschrift": "Rapsacker 13 23556 Lübeck",
        "zusatz": "", "logo_data": None,
    },
    "verkauf": {
        "aktiv": True, "mit_person": True, "bezeichnung": _leere_bezeichnung(),
        **{feld: "" for feld in FELDER}, "zusatz": "", "logo_data": None,
    },
    "buchhaltung": {
        "aktiv": True, "mit_person": False, "bezeichnung": _leere_bezeichnung(),
        **{feld: "" for feld in FELDER}, "zusatz": "", "logo_data": None,
    },
}

#: Die Arten einer Signatur: feste Felder oder eigenes HTML.
MODI = ("felder", "html")

# Alle drei beginnen mit den festen Feldern und ohne eigenes HTML.
for _vorgabe in VORGABEN.values():
    _vorgabe.update(modus="felder", html="")

#: Was ein Eintrag fuehrt (und ein Dokument speichert, ausser ``id``/``key``).
SCHLUESSEL = ("aktiv", "mit_person", "bezeichnung", *FELDER, "zusatz", "logo_data",
              "modus", "html")


def eintrag(art: str, dokument=None) -> dict:
    """Der wirksame Eintrag: das gespeicherte Dokument ueber den Vorgaben.

    Fehlt ein Schluessel im Dokument, gilt die Vorgabe; die Bezeichnung je
    Sprache. ``updated_at`` kommt mit, sonst ``None``.
    """
    ergebnis = copy.deepcopy(VORGABEN[art])
    ergebnis["updated_at"] = None
    for schluessel, wert in (dokument or {}).items():
        if schluessel == "bezeichnung" and isinstance(wert, dict):
            for sprache in SPRACHEN:
                if isinstance(wert.get(sprache), str):
                    ergebnis["bezeichnung"][sprache] = wert[sprache]
        elif schluessel in ("aktiv", "mit_person") and isinstance(wert, bool):
            ergebnis[schluessel] = wert
        elif schluessel in (*FELDER, "zusatz") and isinstance(wert, str):
            ergebnis[schluessel] = wert
        elif schluessel == "logo_data":
            ergebnis["logo_data"] = wert if isinstance(wert, str) and wert else None
        elif schluessel == "modus" and wert in MODI:
            ergebnis["modus"] = wert
        elif schluessel == "html" and isinstance(wert, str):
            ergebnis["html"] = wert
        elif schluessel == "updated_at":
            ergebnis["updated_at"] = wert
    return ergebnis


def mit_aenderungen(basis: dict, eingabe, *, bericht: list | None = None) -> dict:
    """``basis`` (ein :func:`eintrag`) mit den Feldern, die ``eingabe``
    (`models.mail_signatur.MailSignaturEingabe`) **nennt**. Weggelassene
    Felder bleiben, ``aktiv``/``mit_person``/``bezeichnung``/``modus`` mit
    ``null`` ebenso; ``logo_data: null`` entfernt das eigene Logo. Die
    Bezeichnung nur in den genannten Sprachen.

    ``html`` wird **bereinigt** uebernommen (`signatur_html.bereinigen`);
    was dabei wegfiel, haengt an ``bericht`` an, wenn eine Liste kommt."""
    ergebnis = copy.deepcopy(basis)
    gesetzt = eingabe.model_fields_set
    if "modus" in gesetzt and eingabe.modus is not None:
        ergebnis["modus"] = eingabe.modus
    if "html" in gesetzt:
        sauber, entfernt = eigenes_html.bereinigen(eingabe.html or "")
        ergebnis["html"] = sauber
        if bericht is not None:
            bericht.extend(entfernt)
    for name in ("aktiv", "mit_person"):
        if name in gesetzt and getattr(eingabe, name) is not None:
            ergebnis[name] = getattr(eingabe, name)
    if "bezeichnung" in gesetzt and eingabe.bezeichnung is not None:
        for sprache in eingabe.bezeichnung.model_fields_set & set(SPRACHEN):
            ergebnis["bezeichnung"][sprache] = getattr(eingabe.bezeichnung, sprache)
    for name in (*FELDER, "zusatz"):
        if name in gesetzt:
            ergebnis[name] = getattr(eingabe, name) or ""
    if "logo_data" in gesetzt:
        ergebnis["logo_data"] = eingabe.logo_data or None
    return ergebnis


def _text(wert) -> str:
    return str(wert or "").strip()


def feld_vorgaben(firma) -> dict:
    """Was bei leerem Feld gilt: die Firmendaten. Anschrift als
    „Straße, PLZ Ort“, nur gesetzte Teile."""
    firma = firma or {}
    ort = " ".join(filter(None, (_text(firma.get("postal_code")), _text(firma.get("city")))))
    return {
        "firma": _text(firma.get("company_name")),
        "telefon": _text(firma.get("phone")),
        "email": _text(firma.get("email")),
        "website": _text(firma.get("website")),
        "anschrift": ", ".join(filter(None, (_text(firma.get("street")), ort))),
    }


def wirksame_felder(eintrag_: dict, firma) -> dict:
    """Je Feld der eigene Wert, leer der aus den Firmendaten."""
    vorgaben = feld_vorgaben(firma)
    return {feld: _text(eintrag_.get(feld)) or vorgaben[feld] for feld in FELDER}


def bezeichnung_fuer(eintrag_: dict, sprache: str) -> str:
    """Die Abteilungszeile: in der Mailsprache, sonst Deutsch, sonst keine."""
    bezeichnung = eintrag_.get("bezeichnung") or {}
    return _text(bezeichnung.get(sprache)) or _text(bezeichnung.get("de"))


# ---------------------------------------------------------------------------
# Logo
# ---------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _vorgabe_logo_base64() -> str:
    return base64.b64encode((SIGNATUREN / "einkauf-logo.png").read_bytes()).decode("ascii")


def _mailtaugliches_logo(data_url):
    """``(typ, base64)`` fuer eine Data-URL, die als Signatur-Logo taugt
    (PNG/JPEG/GIF, hoechstens 500 KB, Inhalt passt zum Typ), sonst ``None``."""
    if not isinstance(data_url, str) or not data_url.strip():
        return None
    try:
        geprueft = pruefe_signatur_logo(data_url)
    except ValueError:
        return None
    kopf, _, daten = geprueft.partition(";base64,")
    return kopf.removeprefix("data:image/"), daten


def logo_wahl(art: str, eintrag_: dict, firma) -> tuple:
    """``(quelle, typ, base64)``: das eigene Logo, bei ``einkauf`` sonst das
    mitgelieferte, sonst das Firmenlogo (nur PNG/JPEG/GIF bis 500 KB), sonst
    keins (``("kein", None, None)``). Die ``logo_url`` der Firmendaten wird
    nie verwendet - kein Abruf fremder Adressen."""
    eigenes = _mailtaugliches_logo(eintrag_.get("logo_data"))
    if eigenes:
        return ("eigen", *eigenes)
    if art == "einkauf":
        return ("vorgabe", "png", _vorgabe_logo_base64())
    vom_haus = _mailtaugliches_logo((firma or {}).get("logo_data"))
    if vom_haus:
        return ("firma", *vom_haus)
    return ("kein", None, None)


def logo_cid(art: str) -> str:
    return f"signatur-logo-{art}"


def logo_anhang(art: str, typ: str, daten: str) -> dict:
    """Das Logo als Inline-Anhang - dieselbe Form fuer Resend und SMTP
    (`send_email(inline_attachments=…)`). Nie im Versandprotokoll."""
    endung = "jpg" if typ == "jpeg" else typ
    return {"filename": f"{logo_cid(art)}.{endung}", "content": daten,
            "content_type": f"image/{typ}", "content_id": logo_cid(art)}


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

_WEBSITE = re.compile(
    r"(https?://)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})"
    r"(:\d{1,5})?([/?#][^\s\"'<>`\\]*)?", re.I)


def tel_link(telefon) -> str | None:
    """``tel:`` nur aus Ziffern und einem fuehrenden ``+``."""
    text = _text(telefon)
    ziffern = re.sub(r"[^0-9]", "", text)
    if not ziffern:
        return None
    return f"tel:{'+' if text.startswith('+') else ''}{ziffern}"


def mail_link(adresse) -> str | None:
    gueltig = gueltige_adresse(adresse)
    return f"mailto:{gueltig}" if gueltig else None


def website_link(website) -> str | None:
    """Ein ``http(s)``-Link nur fuer einen sauberen Host mit Pfad; ohne
    Schema ``https://``. Alles andere bleibt Text - nie ``javascript:``
    oder ``data:``."""
    treffer = _WEBSITE.fullmatch(_text(website))
    if not treffer:
        return None
    schema = (treffer.group(1) or "https://").lower()
    return schema + "".join(teil or "" for teil in treffer.groups()[1:])


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

_TABELLE = 'role="presentation" cellpadding="0" cellspacing="0" border="0"'
_TABELLE_STIL = ("border:0;border-spacing:0;border-collapse:collapse;mso-table-lspace:0pt;"
                 "mso-table-rspace:0pt;font-family:Arial,Helvetica,sans-serif;color:#22222a;")
_ZEILE_TITEL = "font-size:18px;line-height:22px;font-weight:700;color:#22222a;"
_ZEILE_FIRMA = "font-size:12px;line-height:17px;color:#6e6e78;"
_ZEILE_KONTAKT = "font-size:13px;line-height:22px;"
_ZEILE_ANSCHRIFT = "font-size:12px;line-height:18px;color:#6e6e78;"
_LINK_TELEFON = "color:#8a1444;font-weight:700;text-decoration:none;white-space:nowrap;"
_LINK_GRAU = "color:#6e6e78;text-decoration:none;white-space:nowrap;"


def _verweis(text: str, href: str | None, stil: str) -> str:
    """Ein Link mit escaptem Ziel, ohne Ziel derselbe Text als ``span``."""
    if href:
        return f'<a href="{_e(href)}" style="{stil}">{_e(text)}</a>'
    return f'<span style="{stil}">{_e(text)}</span>'


def persoenlicher_teil(nutzer) -> str:
    """Der persoenliche Teil bei aktivem Firmenblock, escaped, ohne ``<p>``:
    die eigene ``email_signature``, sonst Name, Funktion (``job_title``) und
    Durchwahl (``phone``) - nur gesetzte Zeilen. Keine Firmendaten, die stehen
    im Block."""
    def feld(name):
        if nutzer is None:
            return ""
        wert = nutzer.get(name) if isinstance(nutzer, dict) else getattr(nutzer, name, None)
        return _text(wert)

    eigene = feld("email_signature")
    if eigene:
        return clean_text_block(eigene)
    name = " ".join(filter(None, (feld("first_name"), feld("last_name"))))
    return "<br>".join(_e(z) for z in (name, feld("job_title"), feld("phone")) if z)


def firmenblock(art: str, eintrag_: dict, firma, sprache: str) -> tuple:
    """``(html, inline_anhaenge)`` des Firmenblocks; ``("", [])``, wenn es
    weder Text noch Logo gibt. Fehlt die Bezeichnung, rueckt die Firma in die
    Titelzeile."""
    felder = wirksame_felder(eintrag_, firma)
    titel = bezeichnung_fuer(eintrag_, sprache)
    zeilen = []
    if titel:
        zeilen.append((_ZEILE_TITEL, 0, _e(titel)))
        if felder["firma"]:
            zeilen.append((_ZEILE_FIRMA, 1, _e(felder["firma"])))
    elif felder["firma"]:
        zeilen.append((_ZEILE_TITEL, 0, _e(felder["firma"])))
    kontakte = []
    if felder["telefon"]:
        kontakte.append(_verweis(felder["telefon"], tel_link(felder["telefon"]), _LINK_TELEFON))
    if felder["email"]:
        kontakte.append(_verweis(felder["email"], mail_link(felder["email"]), _LINK_GRAU))
    if felder["website"]:
        kontakte.append(_verweis(felder["website"], website_link(felder["website"]), _LINK_GRAU))
    if kontakte:
        zeilen.append((_ZEILE_KONTAKT, 10, "<br>".join(kontakte)))
    if felder["anschrift"]:
        zeilen.append((_ZEILE_ANSCHRIFT, 6, _e(felder["anschrift"])))
    zusatz = clean_text_block(_text(eintrag_.get("zusatz")))

    quelle, typ, daten = logo_wahl(art, eintrag_, firma)
    if not zeilen and not zusatz and quelle == "kein":
        return "", []

    text_zeilen = "".join(
        f'<tr><td style="{"padding-top:%dpx;" % abstand if i and abstand else ""}{stil}'
        f'mso-line-height-rule:exactly;">{inhalt}</td></tr>'
        for i, (stil, abstand, inhalt) in enumerate(zeilen))

    spalten = ""
    anhaenge = []
    if quelle != "kein":
        anhaenge.append(logo_anhang(art, typ, daten))
        spalten = (
            f'<td style="padding-right:16px;vertical-align:top;">'
            f'<img src="cid:{logo_cid(art)}" alt="Logo" width="{LOGO_BREITE}" '
            f'style="display:block;width:{LOGO_BREITE}px;max-width:{LOGO_BREITE}px;height:auto;'
            f'border:0;border-radius:0px;outline:none;text-decoration:none;'
            f'-ms-interpolation-mode:bicubic;" /></td>'
            f'<td style="width:2px;background-color:#ddaec1;font-size:0;line-height:0;">&nbsp;</td>')
    if text_zeilen:
        einzug = "padding-left:16px;" if spalten else ""
        spalten += (
            f'<td style="{einzug}vertical-align:top;"><table {_TABELLE} '
            f'style="border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt;">'
            f'{text_zeilen}</table></td>')

    block_zeilen = ""
    if spalten:
        block_zeilen += (
            f'<tr><td style="padding:0;vertical-align:top;font-family:Arial,Helvetica,sans-serif;">'
            f'<table {_TABELLE} style="{_TABELLE_STIL}"><tr>{spalten}</tr></table></td></tr>')
    if zusatz:
        abstand = "padding-top:10px;" if spalten else ""
        block_zeilen += (
            f'<tr><td style="{abstand}{_ZEILE_ANSCHRIFT}font-family:Arial,Helvetica,sans-serif;'
            f'mso-line-height-rule:exactly;">{zusatz}</td></tr>')
    html = (f'<table {_TABELLE} width="480" style="width:480px;max-width:480px;{_TABELLE_STIL}">'
            f'{block_zeilen}</table>')
    return html, anhaenge


# ---------------------------------------------------------------------------
# Eigenes HTML (Abteilung und Profil)
# ---------------------------------------------------------------------------

#: Die Platzhalter im eigenen HTML, in der Reihenfolge der Doku.
PLATZHALTER = ("name", "vorname", "nachname", "funktion", "durchwahl", "email",
               "bezeichnung", "firma", "telefon", "website", "anschrift", "logo")


def _nutzerfeld(nutzer, name: str) -> str:
    if nutzer is None:
        return ""
    wert = nutzer.get(name) if isinstance(nutzer, dict) else getattr(nutzer, name, None)
    return _text(wert)


def platzhalter(art: str, eintrag_: dict, firma, nutzer, sprache: str,
                absender_email=None) -> tuple:
    """``(werte, links)`` fuer :func:`signatur_html.rendern`.

    ``werte``: Name und Funktion (``job_title``), Durchwahl (``phone``) und
    Adresse des versendenden Nutzers - ``absender_email``, sonst seine
    Login-Adresse -, die Abteilungszeile in der Mailsprache und die
    **wirksamen** Felder der Signatur (leer = Firmendaten). ``{{logo}}``
    setzt der Aufrufer selbst. ``links``: die Linkform, wenn ein Platzhalter
    das ganze ``href`` ist - dieselben Regeln wie im Firmenblock.
    """
    felder = wirksame_felder(eintrag_, firma)
    vorname, nachname = _nutzerfeld(nutzer, "first_name"), _nutzerfeld(nutzer, "last_name")
    email = _text(absender_email) or _nutzerfeld(nutzer, "email")
    werte = {
        "name": " ".join(filter(None, (vorname, nachname))),
        "vorname": vorname,
        "nachname": nachname,
        "funktion": _nutzerfeld(nutzer, "job_title"),
        "durchwahl": _nutzerfeld(nutzer, "phone"),
        "email": email,
        "bezeichnung": bezeichnung_fuer(eintrag_, sprache),
        "firma": felder["firma"],
        "telefon": felder["telefon"],
        "website": felder["website"],
        "anschrift": felder["anschrift"],
    }
    links = {
        "website": website_link(werte["website"]),
        "email": mail_link(email),
        "telefon": tel_link(werte["telefon"]),
        "durchwahl": tel_link(werte["durchwahl"]),
    }
    return werte, links


def profil_html(nutzer, html_erlaubt: bool) -> str:
    """Das eigene HTML des Nutzers, wenn es gilt: Schalter des Admins an,
    ``email_signature_modus == "html"`` und nicht leer. Sonst ``""`` - ein
    gespeichertes HTML bleibt bei ausgeschaltetem Schalter liegen, wird aber
    nicht verwendet."""
    if not html_erlaubt or _nutzerfeld(nutzer, "email_signature_modus") != "html":
        return ""
    return _nutzerfeld(nutzer, "email_signature_html")


def abteilungs_html(eintrag_: dict) -> str:
    """Das eigene HTML der Signatur, wenn es gilt (``modus == "html"``, nicht
    leer); sonst ``""`` - dann gelten die festen Felder."""
    if eintrag_.get("modus") != "html":
        return ""
    return _text(eintrag_.get("html"))


def braucht_absender_email(eintrag_: dict, nutzer, html_erlaubt: bool) -> bool:
    """Steht ``{{email}}`` in einem HTML, das diese Signatur rendert? Nur dann
    muss der Aufrufer die Absenderadresse ermitteln."""
    return any(eigenes_html.verwendet(html, "email")
               for html in (abteilungs_html(eintrag_), profil_html(nutzer, html_erlaubt)))


def eigenes_html_rendern(gespeichert: str, art: str, eintrag_: dict, firma, werte: dict,
                         links: dict) -> tuple:
    """``(html, inline_anhaenge)`` fuer gespeichertes eigenes HTML.
    ``{{logo}}`` bekommt das Logo dieser Signatur (:func:`logo_wahl`) als
    ``cid:``; der Inline-Anhang geht nur mit, wenn es danach im HTML steht."""
    logo_src = anhang = None
    if eigenes_html.verwendet(gespeichert, "logo"):
        quelle, typ, daten = logo_wahl(art, eintrag_, firma)
        if quelle != "kein":
            logo_src = f"cid:{logo_cid(art)}"
            anhang = logo_anhang(art, typ, daten)
    html = eigenes_html.rendern(gespeichert, werte, links=links, logo_src=logo_src)
    return html, ([anhang] if anhang and f"cid:{logo_cid(art)}" in html else [])


def signatur_html(art: str, *, eintrag, firma, nutzer, sprache: str = "de",
                  html_erlaubt: bool = False, absender_email=None) -> tuple:
    """``(html, inline_anhaenge)`` der Signatur unter einer Mail.

    - ``aktiv``: [persoenlicher Teil, wenn ``mit_person``] + Firmenblock bzw.
      das eigene HTML der Signatur (``modus == "html"`` und nicht leer);
    - nicht ``aktiv``: nur der persoenliche Teil in der frueheren Form
      (`email_service.signatur`, samt Rueckfall auf die Firmendaten).

    Der persoenliche Teil ist in beiden Faellen das eigene HTML des Nutzers,
    wenn ``html_erlaubt`` (Schalter des Admins) und er es gewaehlt hat
    (:func:`profil_html`). ``absender_email`` fuellt ``{{email}}``, sonst die
    Login-Adresse.

    Das HTML ist ein Block (``<p>``, Tabelle bzw. eigenes HTML) und steht
    ungeklammert am Ende der Mail. Das Logo steht als ``cid:`` darin und
    kommt als Inline-Anhang zurueck.
    """
    firma = firma or {}
    werte, links = platzhalter(art, eintrag, firma, nutzer, sprache, absender_email)
    anhaenge = []

    def person(rueckfall: str) -> str:
        eigenes = profil_html(nutzer, html_erlaubt)
        if eigenes:
            html, logo = eigenes_html_rendern(eigenes, art, eintrag, firma, werte, links)
            if html:
                anhaenge.extend(logo)
                return html
        return f"<p>{rueckfall}</p>" if rueckfall else ""

    if not eintrag.get("aktiv"):
        return person(persoenliche_signatur(nutzer, firma)), anhaenge
    teile = []
    if eintrag.get("mit_person"):
        teil = person(persoenlicher_teil(nutzer))
        if teil:
            teile.append(teil)
    eigenes = abteilungs_html(eintrag)
    if eigenes:
        block, logo = eigenes_html_rendern(eigenes, art, eintrag, firma, werte, links)
    else:
        block, logo = firmenblock(art, eintrag, firma, sprache)
    if block:
        teile.append(block)
    anhaenge.extend(logo)
    # Dasselbe Logo kann im Profil und im Block stehen - ein Anhang genuegt.
    einmal = list({a["content_id"]: a for a in anhaenge}.values())
    return "\n".join(teile), einmal


def gruss(art: str, sprache: str) -> str:
    """Die Grussformel der Mails dieser Signatur (fuer die Vorschau)."""
    texte = (LIEFERANTENMAIL["order"] if art == "einkauf" else KUNDENMAIL["quote"])
    return (texte.get(sprache) or texte["de"])["gruss"]


def vorschau_dokument(art: str, *, eintrag, firma, nutzer, sprache: str = "de",
                      html_erlaubt: bool = False, absender_email=None) -> str:
    """Ein kleines, vollstaendiges Mail-Dokument: Grusszeile und Signatur,
    das Logo schon als ``data:``-URI (die Vorschau im Formular)."""
    html, anhaenge = signatur_html(art, eintrag=eintrag, firma=firma, nutzer=nutzer,
                                   sprache=sprache, html_erlaubt=html_erlaubt,
                                   absender_email=absender_email)
    rumpf = "\n\n".join(filter(None, (f"<p>{gruss(art, sprache)}</p>", html)))
    return vorschau_mit_logo(_mail_dokument(rumpf), anhaenge)


def antwort(art: str, eintrag_: dict, firma) -> dict:
    """Ein Eintrag der API (`GET /mail-signatures`)."""
    quelle, _, _ = logo_wahl(art, eintrag_, firma)
    return {
        "key": art,
        "titel": TITEL[art],
        "belege": BELEGE[art],
        "aktiv": bool(eintrag_.get("aktiv")),
        "mit_person": bool(eintrag_.get("mit_person")),
        "bezeichnung": {sprache: (eintrag_.get("bezeichnung") or {}).get(sprache) or ""
                        for sprache in SPRACHEN},
        **{feld: eintrag_.get(feld) or "" for feld in FELDER},
        "zusatz": eintrag_.get("zusatz") or "",
        "logo_data": eintrag_.get("logo_data") or None,
        "logo_quelle": quelle,
        "modus": eintrag_.get("modus") if eintrag_.get("modus") in MODI else "felder",
        "html": eintrag_.get("html") or "",
        "vorgaben": feld_vorgaben(firma),
        "updated_at": eintrag_.get("updated_at"),
    }
