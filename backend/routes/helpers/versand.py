"""
Wer bekommt Post, und wovon bleibt eine Spur (AUDIT.md #7).

Der Inhalt einer Mail ist seit `utils/mail_guard.py` gebaendigt: Freitext wird
escaped, Anhaenge sind auf Typ und Groesse geprueft, die Abweichungs-Mail
haengt zwingend an einer Bestellposition. Offen blieb der **Empfaenger** - er
war ein freies Textfeld. Damit ging ein echtes Angebot mit Preisen, Adressen
und Ansprechpartnern an jede Adresse der Welt, abgeschickt mit dem Briefkopf
der Firma, und **es blieb nichts davon uebrig**: versendete Mails standen
nirgends im System, die einzige Kopie lag bei Resend.

Zwei Haelften, die zusammengehoeren:

**C - der Empfaenger muss etwas mit dem Beleg zu tun haben.** Erlaubt ist eine
Adresse, die im System steht (Kunde oder Lieferant *dieses* Belegs, ein
Mitarbeiter, die Firma selbst) - oder eine Adresse auf **derselben Domain**.
Die Domain ist der Punkt: "schicken Sie das bitte auch an meinen Kollegen in
der Disposition" ist der Alltag, und eine harte Positivliste haette daraus
einen Anruf beim Vertrieb und einen neuen Stammdatensatz gemacht. Sicherheit,
die den Arbeitstag anhaelt, wird nach zwei Wochen umgangen - dann geht der
Beleg eben ueber Outlook raus, und dort sieht ihn niemand mehr.

**D - jeder Versand steht am Beleg.** `sent_emails` haelt fest, wer wann
welchen Beleg an welche Adresse geschickt hat. Das schraenkt nichts ein und
wirkt erst hinterher - aber es ist das Einzige, was die Frage "wo ist dieses
Angebot hingegangen?" ueberhaupt beantworten kann.

**Warum eine eigene Sammlung und kein Feld am Beleg.** Ein Protokoll, das im
Beleg liegt, verschwindet mit ihm und laesst sich nicht quer abfragen -
"welche Belege gingen im letzten Quartal an eine fremde Domain?" ist genau die
Frage, die man im Ernstfall stellt. Die Sammlung steht deshalb auch in der
Auskunft (`helpers/auskunft.py`, CLAUDE.md 5.12): ein Versandprotokoll ist
eine Angabe ueber den Empfaenger.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from models import User, UserRole
from services.absender import Absender, absender_fuer, absender_smtp
from utils.mail_guard import clean_recipient

from .listen import alle_dokumente
from .nutzer import mit_namen
from .loeschen import assert_kunde_aktiv

#: E-Mail-Felder der Stammsaetze. Die Ansprechpartner (`contacts[].email`)
#: kommen in beiden Faellen dazu.
KUNDEN_MAILFELDER = ("email_order_confirmation", "email_invoices")
LIEFERANTEN_MAILFELDER = ("email_inquiries", "email_orders", "email_print_data")

#: Domains, die **nicht** fuer die Domain-Regel zaehlen.
#:
#: Ein Kunde mit einer `@gmail.com`-Adresse ist im Handel voellig normal - aber
#: wer daraus ableitete "alles auf dieser Domain gehoert zusammen", haette
#: gerade die Regel aufgehoben, um die es geht: jede Privatadresse der Welt
#: waere wieder erlaubt. Als **exakte** Stammadresse bleiben sie natuerlich
#: gueltig, nur eben nicht als Tor fuer ihre Nachbarn.
FREEMAIL = frozenset({
    "gmail.com", "googlemail.com", "hotmail.com", "hotmail.de", "hotmail.co.uk",
    "outlook.com", "outlook.de", "live.com", "live.de", "msn.com",
    "windowslive.com",
    "web.de", "gmx.de", "gmx.net", "gmx.at", "gmx.ch", "gmx.com",
    "t-online.de", "freenet.de", "arcor.de", "online.de", "mail.de",
    "yahoo.com", "yahoo.de", "ymail.com", "aol.com",
    "icloud.com", "me.com", "mac.com",
    "posteo.de", "protonmail.com", "proton.me", "tutanota.com", "mailbox.org",
    "yandex.com", "yandex.ru", "mail.ru",
    # Ostasien und Tuerkei - dort sitzen die Lieferanten dieses Hauses.
    "qq.com", "163.com", "126.com", "sina.com", "foxmail.com",
    "naver.com", "hanmail.net", "daum.net",
})

#: Woher der Empfaenger stammt. Steht so im Protokoll.
STAMM = "stamm"      # genau diese Adresse ist hinterlegt
DOMAIN = "domain"    # dieselbe Domain wie eine hinterlegte Adresse
INTERN = "intern"    # ein Mitarbeiter oder die Firma selbst
FREI = "frei"        # keins davon - nur Administratoren, und dann protokolliert

#: Die Absage an einen Mitarbeiter. Steht an *einer* Stelle, weil sie sowohl
#: bei einem einzelnen Empfaenger als auch bei einer Empfaengerliste faellt und
#: zwei Formulierungen fuer dieselbe Regel nur verwirren.
_ABSAGE = (
    "{adresse} gehoert nicht zu diesem Beleg. Erlaubt sind die hinterlegten "
    "Adressen des Kunden oder Lieferanten, weitere Adressen derselben Domain "
    "und Kollegen. Fuer eine fremde Adresse: als Ansprechpartner im Stammsatz "
    "hinterlegen oder von einem Administrator senden lassen."
)

#: Belegarten des Protokolls -> (Sammlung, Nummernfeld, Bezeichnung).
BELEGARTEN = {
    "sales_quote": ("sales_quotes", "quote_number", "Angebot"),
    "order_confirmation": ("order_confirmations", "confirmation_number",
                           "Auftragsbestaetigung"),
    "purchase_inquiry": ("purchase_inquiries", "inquiry_number", "Einkaufsanfrage"),
    "purchase_order": ("purchase_orders", "order_number", "Bestellung"),
    "invoice": ("invoices", "invoice_number", "Rechnung"),
}


def domain_von(adresse: str) -> str:
    """Der Teil hinter dem ``@``, klein geschrieben."""
    return (adresse or "").strip().lower().rpartition("@")[2]


def _sammle(quelle: dict, felder) -> set:
    """Alle Adressen eines Stammsatzes: feste Felder plus Ansprechpartner."""
    adressen = set()
    for feld in felder:
        wert = quelle.get(feld)
        if wert:
            adressen.add(str(wert).strip().lower())
    for kontakt in quelle.get("contacts") or []:
        if isinstance(kontakt, dict) and kontakt.get("email"):
            adressen.add(str(kontakt["email"]).strip().lower())
    return adressen


async def erlaubte_adressen(db, *, kunden_ids=(), lieferanten_ids=(),
                            alle_lieferanten: bool = False) -> tuple:
    """``(adressen, domains, interne)`` fuer einen Beleg.

    ``adressen`` und ``domains`` gehoeren zum Beleg, ``interne`` sind die
    Mitarbeiter und die Firma selbst - die stehen jedem Beleg offen, denn eine
    Mail an sich selbst zur Kontrolle ist Alltag und verlaesst das Haus nicht.
    """
    kunden_ids = [k for k in kunden_ids if k]
    lieferanten_ids = [l for l in lieferanten_ids if l]

    adressen: set = set()

    if kunden_ids:
        projektion = {"_id": 0, "contacts": 1, "is_active": 1}
        projektion.update({f: 1 for f in KUNDEN_MAILFELDER})
        for kunde in await db.customers.find(
                {"id": {"$in": kunden_ids}}, projektion).to_list(len(kunden_ids)):
            # Ein gesperrter Kunde bekommt keine Post (AUDIT.md #95) - alle
            # Kundenmails (Angebot, AB, Rechnung, Abweichung) laufen hier durch.
            await assert_kunde_aktiv(db, kunde=kunde)
            adressen |= _sammle(kunde, KUNDEN_MAILFELDER)

    projektion = {"_id": 0, "contacts": 1}
    projektion.update({f: 1 for f in LIEFERANTEN_MAILFELDER})
    if alle_lieferanten:
        # Nur die Einkaufsanfrage: ihr Versand-Dialog bietet **alle**
        # Lieferanten an, nicht nur die der Anfrage - "mal geht eine
        # Nachproduktion an einen zweiten Lieferanten" (CLAUDE.md 5.9). Das
        # ist gewolltes Verhalten; es hier einzuschraenken hiesse, eine
        # dokumentierte Arbeitsweise zu brechen. Ein Angebot an einen
        # **Kunden** waere etwas anderes - dort bleibt es beim Beleg.
        for lieferant in await db.suppliers.find({}, projektion).to_list(None):
            adressen |= _sammle(lieferant, LIEFERANTEN_MAILFELDER)
    elif lieferanten_ids:
        for lieferant in await db.suppliers.find(
                {"id": {"$in": lieferanten_ids}}, projektion).to_list(len(lieferanten_ids)):
            adressen |= _sammle(lieferant, LIEFERANTEN_MAILFELDER)

    domains = {d for d in (domain_von(a) for a in adressen) if d and d not in FREEMAIL}

    interne: set = set()
    # Nur wer noch dazugehoert (AUDIT.md #93). Vorher zaehlte **jeder** Nutzer:
    # ein ausgeschiedener Mitarbeiter blieb gueltiger Empfaenger fuer jeden
    # Beleg, im Protokoll unauffaellig als `intern` - und trug seine Adresse
    # eine eigene Domain, oeffnete sie ueber die Domainregel gleich alle
    # Adressen dort. `geloescht_am: None` trifft auch Saetze ohne das Feld.
    for nutzer in await db.users.find(
            {"is_active": {"$ne": False}, "geloescht_am": None},
            {"_id": 0, "email": 1}).to_list(None):
        if nutzer.get("email"):
            interne.add(str(nutzer["email"]).strip().lower())
    firma = await db.company_settings.find_one({}, {"_id": 0, "email": 1})
    if firma and firma.get("email"):
        interne.add(str(firma["email"]).strip().lower())
    # Die eigene Domain zaehlt mit: eine neue Kollegin, die noch keinen Zugang
    # hat, ist trotzdem kein fremder Empfaenger.
    domains |= {d for d in (domain_von(a) for a in interne) if d and d not in FREEMAIL}

    return adressen, domains, interne


def herkunft_von(adresse: str, adressen: set, domains: set, interne: set) -> str:
    """Wie die Adresse zum Beleg steht - ohne Datenbankzugriff, damit testbar."""
    klein = (adresse or "").strip().lower()
    if klein in adressen:
        return STAMM
    if klein in interne:
        return INTERN
    if domain_von(klein) in domains:
        return DOMAIN
    return FREI


async def pruefe_empfaenger(db, adresse: str, current_user: User, *,
                            kunden_ids=(), lieferanten_ids=(),
                            alle_lieferanten: bool = False) -> str:
    """Darf dieser Beleg an diese Adresse? Gibt die Herkunft zurueck.

    Fuer einen Mitarbeiter ist ``frei`` das Ende: 403. **Administratoren duerfen
    darueber hinaus** - nicht aus Bequemlichkeit, sondern weil es den Fall
    wirklich gibt (der Steuerberater, der Spediteur, der Handelsvertreter des
    Kunden) und weil der einzige andere Ausweg waere, fuer jeden Einzelfall
    einen Ansprechpartner in die Stammdaten zu erfinden - womit man genau die
    Daten verdirbt, auf denen die Regel steht. Der Versand steht dann als
    ``frei`` im Protokoll und ist damit auffindbar.
    """
    adressen, domains, interne = await erlaubte_adressen(
        db, kunden_ids=kunden_ids, lieferanten_ids=lieferanten_ids,
        alle_lieferanten=alle_lieferanten)
    herkunft = herkunft_von(adresse, adressen, domains, interne)
    if herkunft == FREI and current_user is not None and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail=_ABSAGE.format(adresse=adresse))
    return herkunft


def empfaenger_liste(email_data: dict) -> list:
    """Die Empfaenger eines Versands aus dem Rumpf, in Reihenfolge, ohne Dubletten.

    Seit 2026-09-17 nimmt jeder Versand-Endpunkt **mehrere** Adressen entgegen
    (``recipient_emails``). Vorher schickte die Oberflaeche je Adresse einen
    eigenen Aufruf und damit je Adresse eine eigene Mail - zwei Postfaecher
    desselben Lieferanten sahen einander nicht, obwohl sie zum selben Haus
    gehoeren.

    ``recipient_email`` (Einzahl) bleibt als Rueckfallweg gueltig: aeltere
    Aufrufer und ein Teil der Tests schicken nur den.

    Entduplizierung ueber die kleingeschriebene Adresse - zweimal dieselbe
    Adresse im ``To`` ist fuer den Empfaenger ein Fehler, nicht eine Betonung.
    """
    roh = email_data.get("recipient_emails")
    if roh is None:
        roh = [email_data.get("recipient_email")]
    elif not isinstance(roh, list):
        raise HTTPException(status_code=422,
                            detail="recipient_emails muss eine Liste sein")

    adressen, gesehen = [], set()
    for wert in roh:
        adresse = clean_recipient(wert)
        if adresse.lower() not in gesehen:
            gesehen.add(adresse.lower())
            adressen.append(adresse)
    if not adressen:
        raise HTTPException(status_code=400, detail="recipient_email fehlt")
    return adressen


def vorschau_empfaenger(preview_data: dict) -> list:
    """Die Empfaenger einer Vorschau: dieselbe Form wie beim Versand
    (``recipient_emails`` als Liste, sonst ``recipient_email``), aber ohne
    Pflicht und ohne Pruefung - die Vorschau verschickt nichts und darf auch
    ohne Empfaenger laufen. Sie bestimmen nur die Anrede (CLAUDE.md 5.9c)."""
    roh = preview_data.get("recipient_emails")
    if roh is None:
        roh = [preview_data.get("recipient_email")]
    elif not isinstance(roh, list):
        raise HTTPException(status_code=422, detail="recipient_emails muss eine Liste sein")
    return [a.strip() for a in roh if isinstance(a, str) and a.strip()]


async def lieferanten_je_adresse(db) -> tuple:
    """``({adresse: {lieferant_id}}, {domain: {lieferant_id}})`` ueber den
    ganzen Lieferantenstamm - fuer `nur_ein_haus` (AUDIT.md #140)."""
    projektion = {"_id": 0, "id": 1, "contacts": 1}
    projektion.update({f: 1 for f in LIEFERANTEN_MAILFELDER})
    je_adresse: dict = {}
    je_domain: dict = {}
    for lieferant in await db.suppliers.find({}, projektion).to_list(None):
        for adresse in _sammle(lieferant, LIEFERANTEN_MAILFELDER):
            je_adresse.setdefault(adresse, set()).add(lieferant.get("id"))
            domain = domain_von(adresse)
            if domain and domain not in FREEMAIL:
                je_domain.setdefault(domain, set()).add(lieferant.get("id"))
    return je_adresse, je_domain


def haeuser_der_mail(herkuenfte: dict, je_adresse: dict, je_domain: dict,
                     eigene_domains=frozenset()) -> list:
    """Je externer Adresse die Lieferanten, zu denen sie gehoeren kann.

    Stammadresse -> die Lieferanten, bei denen sie steht; Domain -> die
    Lieferanten dieser Domain; frei (nur Admins) -> niemand. Interne Adressen
    fehlen, ebenso die auf der **eigenen** Domain (die Kollegin ohne Zugang):
    eine Kopie ans eigene Haus verraet keinem Lieferanten etwas.
    """
    haeuser = []
    for adresse, herkunft in herkuenfte.items():
        klein = adresse.strip().lower()
        if herkunft == INTERN or domain_von(klein) in eigene_domains:
            continue
        if herkunft == STAMM:
            haeuser.append(set(je_adresse.get(klein, set())))
        elif herkunft == DOMAIN:
            haeuser.append(set(je_domain.get(domain_von(klein), set())))
        else:
            haeuser.append(set())
    return haeuser


async def pruefe_empfaenger_liste(db, adressen, current_user: User, *,
                                  kunden_ids=(), lieferanten_ids=(),
                                  alle_lieferanten: bool = False,
                                  nur_ein_haus: bool = False,
                                  fuer_lieferant: str = None) -> dict:
    """``{adresse: herkunft}`` fuer mehrere Empfaenger derselben Mail.

    **Jede** Adresse wird geprueft, nicht nur die erste - sonst haette eine
    zweite Adresse im selben Aufruf die Regel aus C schlicht umgangen. Die
    erste abgelehnte beendet den Aufruf mit 403, wie bei einem einzelnen
    Empfaenger auch.

    Die erlaubten Adressen werden **einmal** geladen und wiederverwendet;
    ``pruefe_empfaenger`` je Adresse zu rufen laese bei der Einkaufsanfrage
    (``alle_lieferanten``) den gesamten Lieferantenstamm mehrfach durch die
    Datenbank laufen.
    """
    stamm, domains, interne = await erlaubte_adressen(
        db, kunden_ids=kunden_ids, lieferanten_ids=lieferanten_ids,
        alle_lieferanten=alle_lieferanten)

    herkuenfte = {}
    for adresse in adressen:
        herkunft = herkunft_von(adresse, stamm, domains, interne)
        if herkunft == FREI and current_user is not None \
                and current_user.role != UserRole.ADMIN:
            raise HTTPException(status_code=403, detail=_ABSAGE.format(adresse=adresse))
        herkuenfte[adresse] = herkunft

    if nur_ein_haus:
        # **Eine Mail, ein Lieferant** (AUDIT.md #140). Mehrere Adressen gehen
        # in **eine** Mail und sehen einander im `To`. Bei der Einkaufsanfrage
        # ist jede Lieferantenadresse zulaessig (`alle_lieferanten`) - dass eine
        # Mail nur an ein Haus geht, stellte bisher allein die Oberflaeche
        # sicher. Ein Aufruf mit zwei Lieferanten zeigte beiden, dass dieselbe
        # Anfrage beim Wettbewerber liegt, und gab ihnen ihre Adressen.
        je_adresse, je_domain = await lieferanten_je_adresse(db)
        eigene = {d for d in (domain_von(a) for a in interne) if d and d not in FREEMAIL}
        haeuser = haeuser_der_mail(herkuenfte, je_adresse, je_domain, eigene)
        if len(haeuser) > 1 and not set.intersection(*haeuser):
            raise HTTPException(status_code=422, detail=(
                "Eine Anfrage geht je Lieferant als eigene Mail - die Empfaenger "
                "gehoeren zu verschiedenen Lieferanten oder lassen sich keinem "
                "zuordnen. Bitte je Lieferant einzeln versenden."))
        # Der Inhalt ist auf **einen** Lieferanten zugeschnitten
        # (`filter_supplier_id`): Positionen, Druckdaten, Hinweise. Eine
        # Adresse eines anderen Hauses bekaeme sonst dessen Anfrage.
        if fuer_lieferant and any(fuer_lieferant not in h for h in haeuser):
            raise HTTPException(status_code=422, detail=(
                "Die Mail ist auf einen Lieferanten zugeschnitten, mindestens ein "
                "Empfaenger gehoert aber nicht zu ihm."))
    return herkuenfte


async def absender_des_nutzers(db, nutzer) -> Absender:
    """Der Absender einer Mail, die ``nutzer`` verschickt (CLAUDE.md 5.9a).

    Die eine Stelle fuer alle Versender und Vorschauen: Anzeigename
    „Vorname Nachname – Firma“, technische Adresse ``SENDER_EMAIL`` (Weg A)
    oder die eigene Adresse, wenn ihre Domain in ``MAIL_FROM_DOMAINS`` steht
    (Weg B), Antwortadresse = der Mitarbeiter. Der Firmenname kommt je Aufruf
    aus den Firmendaten - nicht mehr aus `EmailService.set_company_name`.

    **Weg SMTP** (seit 2026-12-01): ist der Schluessel ``SMTP_SECRET_KEY``
    eingerichtet, hat der Admin einen Mailserver in den Firmendaten
    hinterlegt **und** der Nutzer vollstaendige Zugangsdaten im Profil, traegt
    der Absender den Zugang (``absender.smtp``), und `send_email` versendet
    ueber dieses Postfach. Die Zugangsdaten kommen aus der Datenbank (ueber
    die ID) - ``current_user`` traegt sie nicht. Sonst Weg A/B wie bisher.
    """
    from services.email_service import email_service
    from .postfach import server_aus, zugang_des_nutzers
    firma = await db.company_settings.find_one(
        {}, {"_id": 0, "company_name": 1, "smtp_host": 1, "smtp_port": 1}) or {}
    nutzer_id = nutzer.get("id") if isinstance(nutzer, dict) else getattr(nutzer, "id", None)
    server = server_aus(firma)
    zugang, adresse = (await zugang_des_nutzers(db, nutzer_id, server)
                       if server is not None else (None, None))
    if zugang is not None:
        smtp = absender_smtp(nutzer, firma.get("company_name"), zugang, adresse)
        if smtp is not None:
            return smtp
    return absender_fuer(nutzer, firma.get("company_name"), email_service.sender_email)


def absender_anzeige(absender: Absender | None) -> dict | None:
    """Fuer Vorschau und Versand-Dialog: „Von“ und „Antwort an“."""
    if absender is None:
        return None
    return {"from": absender.from_kopf, "reply_to": absender.reply_to}


async def protokolliere(db, *, belegart: str, beleg_id: str, belegnummer: str,
                        empfaenger: str, herkunft: str, betreff: str,
                        anhaenge, nutzer_id: str,
                        kunde_id: str = None, lieferant_id: str = None,
                        versand_id: str = None, mitempfaenger=(),
                        absender: Absender | None = None) -> dict:
    """Einen **gelungenen** Versand festhalten.

    Aufgerufen wird das erst nach ``assert_mail_versendet`` - ein Eintrag im
    Protokoll bedeutet "ist rausgegangen", nicht "wurde versucht". Ein
    abgelehnter Empfaenger kommt gar nicht bis hierher; er scheitert vor dem
    ersten Datenbankzugriff.

    Gespeichert wird die **Nutzer-ID**, nicht die Adresse (CLAUDE.md 5.11), und
    von den Anhaengen nur der **Name** - der Inhalt liegt ohnehin am Beleg, und
    ein Protokoll mit eingebettetem Base64 waere nach einem Jahr groesser als
    die Belege selbst.

    **Ein Eintrag je Empfaenger, auch wenn eine Mail an mehrere ging.** Die
    Frage des Ernstfalls lautet "welcher Beleg ging an welche Adresse" - sie
    laesst sich nur beantworten, wenn jede Adresse einzeln auffindbar bleibt.
    Dass mehrere Eintraege **eine** Mail waren, haelt ``dispatch_id`` fest;
    ``co_recipients`` nennt die uebrigen Adressen derselben Mail, damit die
    Anzeige das ohne zweite Abfrage zeigen kann.
    """
    eintrag = {
        "id": str(uuid.uuid4()),
        "dispatch_id": versand_id or str(uuid.uuid4()),
        "document_type": belegart,
        "document_id": beleg_id,
        "document_number": belegnummer or "",
        "recipient": (empfaenger or "").strip(),
        "co_recipients": [str(a).strip() for a in (mitempfaenger or []) if a],
        "herkunft": herkunft,
        "subject": betreff or "",
        "attachments": [str(a.get("filename") or "") for a in (anhaenge or [])
                        if isinstance(a, dict)],
        "sent_by": nutzer_id,
        # Die tatsaechlich benutzte Absenderangabe (seit 2026-11-26, CLAUDE.md
        # 5.9a): technische Adresse und Antwortadresse des Mitarbeiters.
        "sender_address": absender.adresse if absender else None,
        "reply_to": absender.reply_to if absender else None,
        # Der Versandweg (seit 2026-12-01): "smtp" = ueber das eigene Postfach
        # des Mitarbeiters, sonst "resend". Vom Zugang selbst steht nichts
        # im Protokoll ausser der Adresse oben.
        "versandweg": "smtp" if absender is not None and absender.smtp is not None else "resend",
        "sent_at": datetime.now(timezone.utc),
        "customer_id": kunde_id,
        "supplier_id": lieferant_id,
    }
    await db.sent_emails.insert_one(dict(eintrag))
    return eintrag


async def protokolliere_viele(db, *, herkuenfte: dict, **kw) -> list:
    """Einen Versand an mehrere Empfaenger festhalten.

    Ein Eintrag je Adresse mit ihrer eigenen Herkunft - die kann sich
    unterscheiden, eine Adresse steht im Stammsatz, die zweite nur auf
    derselben Domain. Alle teilen sich ``dispatch_id``.
    """
    versand_id = str(uuid.uuid4())
    alle = list(herkuenfte)
    return [
        await protokolliere(
            db, empfaenger=adresse, herkunft=herkunft, versand_id=versand_id,
            mitempfaenger=[a for a in alle if a != adresse], **kw)
        for adresse, herkunft in herkuenfte.items()
    ]


async def protokoll(db, belegart: str, beleg_id: str) -> list:
    """Das Protokoll eines Belegs, neueste Mail zuerst.

    Vollstaendig (``alle_dokumente``, CLAUDE.md 5.10): eine gekappte Liste
    beantwortete die Frage "ging der Beleg auch woandershin?" falsch, und zwar
    ausgerechnet dann, wenn viel verschickt wurde.
    """
    eintraege = await alle_dokumente(
        db, "sent_emails", {"document_type": belegart, "document_id": beleg_id},
        projektion={"_id": 0}, zweck="Versandprotokoll eines Belegs")
    eintraege.sort(key=lambda e: str(e.get("sent_at") or ""), reverse=True)
    return await mit_namen(db, eintraege)


# ---------------------------------------------------------------------------
# Was der Versand am Beleg aendert (AUDIT.md #142)
# ---------------------------------------------------------------------------

#: Aus welchen Status ein gelungener Versand den Beleg auf ``sent`` hebt.
#: **Jeder andere Status bleibt stehen.**
#:
#: Bis 2026-10-12 schrieb jeder Versender ``status: "sent"`` ohne Bedingung -
#: auch ueber einen Stand, der weiter war als "versendet":
#:
#: * eine **bezahlte** Rechnung stand danach wieder offen im Mahnwesen und war
#:   wieder aenderbar (§5.6a), eine gemahnte verlor ihr ``overdue``;
#: * eine **bestellte** Bestellung fiel aus Wareneingang und Produktionsplan -
#:   ``sent`` gibt es fuer Bestellungen gar nicht (`PurchaseOrderStatus`,
#:   #78), beide Sichten lesen nur ``ordered``/``delivered``;
#: * ein **freigegebenes** Angebot fiel zurueck, und "Bestellung erzeugen"
#:   wie "Bestellt" lehnten danach ab: "muss zuerst freigegeben werden".
#:
#: Eine Mail ist ein Ereignis, kein Fortschritt im Ablauf. Sie macht aus
#: einem **Entwurf** einen versendeten Beleg - mehr nicht. Was danach kommt
#: (Freigabe, Bestellung, Zahlung, Mahnung, Storno), hat seinen eigenen Weg,
#: und den darf ein zweiter Versand nicht zuruecknehmen.
#:
#: Die **Bestellung** hat keinen Eintrag: ``sent`` ist dort kein Status.
#: Abgeschickt wird sie ueber "Bestellt" (§5.5d); die Mail setzt nur
#: ``sent_at``. Die **AB** behaelt ``confirmed`` - das ist sie nach
#: "Bestellt", und zurueck auf "versendet" waere ein Schritt rueckwaerts.
VERSAND_HEBT = {
    "sales_quote": ("draft",),
    "order_confirmation": ("draft", "pending"),
    "purchase_inquiry": ("draft", "pending"),
    "invoice": ("draft",),
    "purchase_order": (),
}


async def markiere_versendet(db, belegart: str, beleg_id: str) -> bool:
    """Den Versand am Beleg vermerken; ``True``, wenn der Status gewechselt hat.

    ``sent_at`` steht danach an **jedem** versendeten Beleg, der Status
    wechselt nur aus den Status in `VERSAND_HEBT`. Die Bedingung steht im
    Filter, nicht in einem vorherigen Lesen: zwischen Lesen und Schreiben
    koennte die Zahlung gebucht werden, und dann ueberschriebe der Versand
    sie doch wieder.
    """
    sammlung = db[BELEGARTEN[belegart][0]]
    jetzt = datetime.now(timezone.utc)
    await sammlung.update_one({"id": beleg_id},
                              {"$set": {"sent_at": jetzt, "updated_at": jetzt}})
    vorher = VERSAND_HEBT[belegart]
    if not vorher:
        return False
    ergebnis = await sammlung.update_one(
        {"id": beleg_id, "status": {"$in": list(vorher)}},
        {"$set": {"status": "sent"}})
    return ergebnis.modified_count == 1


# ---------------------------------------------------------------------------
# Aufbewahrungsfrist des Versandprotokolls (AUDIT.md #120)
# ---------------------------------------------------------------------------

#: Umgebungsvariable mit der Frist in Tagen. Leer heisst: kein Ablauf.
FRIST_VARIABLE = "SENT_EMAILS_AUFBEWAHRUNG_TAGE"
#: Name des ablaufenden Index auf ``sent_at``.
FRIST_INDEX = "sent_email_frist"


def aufbewahrung_tage(wert) -> int | None:
    """Die Frist aus der Umgebung lesen: ``None`` fuer "keine", sonst Tage.

    **Die Zahl legt der Betreiber fest, nicht der Code** - fuer versandte
    Handelsbriefe sind sechs Jahre ueblich (Paragraf 257 HGB), das ist aber
    eine Frage an den Steuerberater. Deshalb gibt es keine Vorgabe.

    Ein unlesbarer Wert ("6 Jahre", "0", "-1") ist ein ``ValueError`` und
    haelt den Start an. Still zu ignorieren hiesse, die Adressen laenger
    aufzuheben, als der Betreiber festgelegt hat - und niemand merkte es.
    """
    text = str(wert or "").strip()
    if not text:
        return None
    if not text.isdigit() or int(text) < 1:
        raise ValueError(
            f"{FRIST_VARIABLE} muss eine ganze Zahl von Tagen sein (mindestens 1) "
            f"oder leer bleiben, nicht {text!r}.")
    return int(text)


async def versandprotokoll_frist(db, tage: int | None) -> str:
    """Den ablaufenden Index auf ``sent_emails.sent_at`` an die Frist anpassen.

    MongoDB loescht dann jeden Eintrag, dessen ``sent_at`` aelter als die
    Frist ist; der Hintergrundlauf dafuer kommt etwa jede Minute. ``sent_at``
    ist ein Datum (``protokolliere``) - auf einem Text wirkte der Index nicht.

    * keine Frist, kein Index      -> nichts (``"keine"``)
    * keine Frist, Index vorhanden -> Index entfernen: wer die Variable leert,
      will nicht, dass weiter geloescht wird (``"entfernt"``)
    * Frist ohne Index             -> anlegen (``"angelegt"``)
    * andere Frist                 -> neu anlegen (``"geaendert"``)

    Geaendert wird ueber Entfernen und Neuanlegen, **nicht** ueber
    ``collMod``: das Backend meldet sich im Server-Stack als ``wawi_app`` an
    (AUDIT.md #119), und ``readWrite`` darf Indizes anlegen und entfernen,
    aber kein ``collMod``.
    """
    vorhanden = (await db.sent_emails.index_information()).get(FRIST_INDEX)
    if tage is None:
        if vorhanden is None:
            return "keine"
        await db.sent_emails.drop_index(FRIST_INDEX)
        return "entfernt"
    sekunden = tage * 86400
    if vorhanden is not None:
        if vorhanden.get("expireAfterSeconds") == sekunden:
            return "unveraendert"
        await db.sent_emails.drop_index(FRIST_INDEX)
    await db.sent_emails.create_index("sent_at", name=FRIST_INDEX,
                                      expireAfterSeconds=sekunden)
    return "angelegt" if vorhanden is None else "geaendert"
