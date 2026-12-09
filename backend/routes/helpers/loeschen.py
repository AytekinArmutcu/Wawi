"""
Loeschen heisst pseudonymisieren, nicht verschwinden (AUDIT.md #18).

Bis 2026-09-10 war jede Loeschung ein ``delete_one`` auf genau eine Sammlung.
Das Ergebnis war **die Rechtslage auf den Kopf gestellt**:

* Der Stammsatz - der geloescht werden *darf* - verschwand.
* Die Belege - die zehn Jahre aufbewahrt werden *muessen* (Paragraf 257 HGB,
  Paragraf 147 AO) - behielten Name, Anschrift und Ansprechpartner.

Ein Loeschbegehren nach Art. 17 war damit technisch nicht erfuellbar, und
zurueck blieb ein Kunde, den man nicht mehr aufrufen, aber auf jedem Beleg
lesen konnte.

**Die Regel ab jetzt:**

1. **Haengt nichts an der Person, wird sie geloescht.** Ohne Beleg gibt es
   nichts aufzubewahren; Art. 17 laesst sich dann vollstaendig erfuellen. Was
   an ihr haengt, sagt dieselbe Tabelle, aus der auch die Auskunft kommt
   (:mod:`auskunft`) - die beiden duerfen nicht auseinanderlaufen, sonst gibt
   die Auskunft Daten heraus, die das Loeschen nicht findet.
2. **Sonst wird pseudonymisiert.** Der Stammsatz bleibt gesperrt stehen, ohne
   die Angaben zur *Person*. Am Beleg verschwindet der Ansprechpartner und
   die interne Notiz.
3. **Der Rechnungsempfaenger bleibt.** Name und Anschrift des Belegempfaengers
   sind Pflichtangabe (Paragraf 14 UStG); ohne sie waere die Rechnung keine
   mehr. Art. 17 Abs. 3 Buchst. b nimmt genau diesen Fall aus.

**Warum der Name mal geht und mal bleibt.** Ein Beleg fuehrt
``customer_name = company or "Vorname Nachname"`` (`sales.py`). Bei einer
Firma ist der Personenname daneben nur Kontaktangabe - er geht. Bei einem
Einzelkunden **ist** der Personenname der Rechnungsempfaenger - er bleibt.
Ihn dort zu loeschen hiesse, die Rechnung ihrer Pflichtangabe zu berauben.
"""
from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

from services.sample_service import herkunft_entfernen

from . import auskunft
from .auth import hash_password

#: Sammlungen, die mit der Person **ganz** verschwinden: sie tragen keine
#: Belegfunktion, nur Angaben ueber sie. Die Schmueckungen eines Kunden
#: (`decorated_articles`, AUDIT.md #117) sind seine Vorlagen fuer Zusatztexte;
#: jeder Beleg traegt seine Schmueckung selbst (`item.decorations`). Ebenso
#: die gemerkten Kunden-Artikelnummern (`customer_article_numbers`, seit
#: 2026-11-11): jede Position traegt ihre Nummer selbst.
GANZ_WEG = ("customer_history", "customer_files", "decorated_articles",
            "customer_article_numbers")

#: Felder, die an einem **Beleg** verschwinden. Bewusst kurz:
#:
#: * ``contact_person`` / ``contacts`` - der Mensch beim Kunden. Keine
#:   Pflichtangabe, die Rechnung geht an die Firma.
#: * ``internal_notes`` - interner Freitext ueber den Kunden, steht auf keinem
#:   Beleg und ist die Stelle, an der eine persoenliche Bemerkung landet.
#:
#: **Nicht** dabei ist ``notes``: das ist der Text, der auf dem Beleg gedruckt
#: wird und damit Teil des Belegs. Ihn zu leeren aenderte ein Dokument, das
#: unveraendert bleiben muss (CLAUDE.md 5.6a).
BELEG_GEHT = ("contact_person", "contact_person_id", "contacts", "internal_notes")

#: Je Sammlung zusaetzlich - Felder, die es nur dort gibt (AUDIT.md #83). Der
#: Laufzettel fuehrt die AB- und die Rechnungsadresse des Kunden; am Stammsatz
#: gehen beide (`email_order_confirmation`, `email_invoices`), am Laufzettel
#: blieben sie stehen.
BELEG_GEHT_JE_SAMMLUNG = {
    "running_sheets": ("order_confirmation_email", "invoice_email"),
}

#: Adressen, die auf ihre **Domain** gekuerzt werden statt zu verschwinden
#: (AUDIT.md #83). Im Versandprotokoll blieb die Klartextadresse des
#: Ansprechpartners stehen, obwohl sie am Stammsatz gerade geloescht wurde.
#: Ganz weg soll sie aber nicht: die Frage des Ernstfalls, „ging ein Beleg an
#: eine fremde Domain?", bleibt so beantwortbar (CLAUDE.md 5.9a).
AUF_DOMAIN = {
    "sent_emails": {"recipient": "text", "co_recipients": "liste"},
}

#: So steht eine gekuerzte Adresse da: `…@firma.de`.
GEKUERZT = "…@"

#: Klartextnamen eines Mitarbeiters neben seiner Kennung (AUDIT.md #90):
#: ``{sammlung: (kennungsfeld, namensfeld)}``. Die Anzeige loest den Namen
#: sonst ueber die ID auf (CLAUDE.md 5.11); hier stand er als Kopie und blieb
#: nach der Pseudonymisierung stehen. Hochgeladene Dateien fuehren ihn
#: denormalisiert, alte Schmueckungen noch aus der Zeit vor #117.
NAME_NEBEN_KENNUNG = {
    "customer_files": ("uploaded_by", "uploaded_by_name"),
    "decorated_articles": ("created_by", "created_by_name"),
}

#: Adressfelder, die beim Umstellen ihren Namen wechseln - im Verlauf heisst
#: die Kennung `user_id`, wie der Code sie seit AUDIT.md #35 schreibt. Ein
#: anderes Feld auf `_email` faellt ersatzlos weg: dort steht die ID daneben
#: (`sample_movements.created_by_email`).
ADRESSE_WIRD = {"user_email": "user_id"}


def _domain_ausdruck(wert) -> dict:
    """Aggregations-Ausdruck: `name@firma.de` -> `…@firma.de`, sonst unveraendert.
    Ein zweiter Lauf aendert nichts mehr."""
    return {"$cond": [
        {"$and": [{"$eq": [{"$type": wert}, "string"]},
                  {"$gte": [{"$indexOfCP": [wert, "@"]}, 0]}]},
        {"$concat": [GEKUERZT, {"$arrayElemAt": [{"$split": [wert, "@"]}, -1]}]},
        wert,
    ]}


def _auf_domain_kuerzen(felder: dict) -> list:
    """Update-Pipeline fuer :data:`AUF_DOMAIN` einer Sammlung."""
    setzen = {}
    for feld, art in felder.items():
        if art == "liste":
            setzen[feld] = {"$cond": [
                {"$isArray": "$" + feld},
                {"$map": {"input": "$" + feld, "as": "a", "in": _domain_ausdruck("$$a")}},
                "$" + feld,
            ]}
        else:
            setzen[feld] = _domain_ausdruck("$" + feld)
    return [{"$set": setzen}]


def _jetzt() -> str:
    return datetime.now(timezone.utc).isoformat()


def assert_nicht_pseudonymisiert(satz: dict, was: str) -> None:
    """Ein pseudonymisierter Satz ist gesperrt - auch fuers Bearbeiten.

    Ohne diesen Riegel liesse sich ein geloeschter Kunde ueber ein simples
    „Speichern" wiederbeleben: die Formularmodelle tragen `is_active: True`
    als Vorgabe, und ein Update schriebe es zurueck. Was geloescht ist, bleibt
    es (AUDIT.md #18).
    """
    from fastapi import HTTPException

    if satz.get("geloescht_am"):
        raise HTTPException(
            status_code=409,
            detail=(f"{was} wurde geloescht und ist gesperrt. Der Datensatz "
                    f"bleibt nur bestehen, solange die Aufbewahrungsfrist der "
                    f"Belege laeuft; aendern laesst er sich nicht mehr."),
        )


#: Die Absage, wenn ein gesperrter Kunde einen neuen Beleg oder Post bekommen
#: soll (AUDIT.md #95). Sie sagt, wie es doch geht.
KUNDE_GESPERRT = (
    "Der Kunde ist inaktiv und damit gesperrt: keine neuen Belege und keine "
    "E-Mails. Bestehende Belege bleiben lesbar und bearbeitbar. Aufheben laesst "
    "sich die Sperre in den Kundenstammdaten (Status wieder auf aktiv)."
)


async def assert_kunde_aktiv(db, customer_id=None, *, kunde: dict = None) -> None:
    """Ein **inaktiver** Kunde bekommt keine neuen Belege und keine Post (409).

    `is_active` liess sich am Kunden setzen, wurde aber nirgends gelesen
    (AUDIT.md #95). Fuer Art. 18 und Art. 21 DSGVO - Einschraenkung und
    Widerspruch - gab es damit keinen Weg ausser der unumkehrbaren
    Pseudonymisierung. Die Sperre ist umkehrbar: wer den Kunden wieder auf
    aktiv setzt, hebt sie auf.

    Gesperrt wird die **Neuanlage** mit frei gewaehltem Kunden und der
    Mailversand, nicht das Weiterfuehren eines bestehenden Vorgangs
    (Anfrage -> Angebot -> AB). Ein pseudonymisierter Kunde ist ebenfalls
    inaktiv und faellt damit mit hinein.

    ``kunde`` ist der bereits geladene Satz; ohne ihn wird ueber die ID
    nachgeladen. Ohne ID gibt es nichts zu pruefen.
    """
    from fastapi import HTTPException

    if kunde is None:
        if not customer_id:
            return
        kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0, "is_active": 1})
    if kunde and kunde.get("is_active") is False:
        raise HTTPException(status_code=409, detail=KUNDE_GESPERRT)


# ---------------------------------------------------------------------------
# Was am Stammsatz bleibt
# ---------------------------------------------------------------------------

def kunde_pseudonym(kunde: dict) -> dict:
    """Die Felder, die am Kundenstammsatz ueberschrieben werden.

    Was **bleibt**: ``customer_number`` (die Belege verweisen darauf),
    ``company`` und ``billing_address`` (Pflichtangabe auf der Rechnung),
    ``datev_debitor_account`` (der Steuerberater fuehrt die offenen Posten je
    Konto - eine wechselnde Nummer waere wertlos, CLAUDE.md 5.7) sowie
    ``vat_id`` und ``is_vat_free``, weil beide den Steuerfall alter Belege
    erklaeren.
    """
    neu = {
        "contacts": [],
        "delivery_addresses": [],
        "email_order_confirmation": None,
        "email_invoices": None,
        "notes": None,
        "internal_notes": None,
        "delivery_times": None,
        # Die Anrede ist keine Rechnungsangabe (CLAUDE.md 5.9c).
        "salutation": None,
        "is_active": False,
        "geloescht_am": _jetzt(),
    }
    # Der Rechnungsempfaenger bleibt. Steht er in `company`, ist der
    # Personenname daneben nur Kontaktangabe und geht.
    if (kunde.get("company") or "").strip():
        neu["first_name"] = ""
        neu["last_name"] = "(geloescht)"
    return neu


def lieferant_pseudonym(lieferant: dict) -> dict:
    """Spiegelbildlich zum Kunden.

    ``name`` bleibt immer: er ist der Rechnungsaussteller auf jeder
    Eingangsrechnung und damit dort Pflichtangabe.
    """
    return {
        # Mit den Ansprechpartnern geht auch ihre Anrede (`salutation`, Anrede
        # der Einkaufsmails, CLAUDE.md 5.9c); der Lieferant selbst hat keine.
        "contacts": [],
        "email_inquiries": None,
        "email_orders": None,
        "email_print_data": None,
        "notes": None,
        "internal_notes": None,
        "is_active": False,
        "geloescht_am": _jetzt(),
    }


def partner_pseudonym(partner: dict) -> dict:
    """Der Handelsvertreter (AUDIT.md #85).

    ``name``, ``company`` und die Anschrift **bleiben**: er ist der Empfaenger
    jeder Provisionsabrechnung, und die ist ein Buchungsbeleg. ``vat_id``
    bleibt wie beim Kunden, sie erklaert den Steuerfall der Abrechnung.
    Es gehen die Kontaktdaten.
    """
    return {
        "email": None,
        "phone": None,
        "is_active": False,
        "geloescht_am": _jetzt(),
    }


def mitarbeiter_pseudonym(user: dict) -> dict:
    """Der Zugang wird unbrauchbar, der Name zum Platzhalter.

    Der Datensatz **bleibt** - er ist die Aufloesungstabelle fuer
    ``created_by`` & Co. (CLAUDE.md 5.11). Loescht man ihn, zeigt jeder Beleg
    wieder eine nackte UUID, und die Angabe „wer war das" ist ersatzlos weg.
    Mit dem Platzhalter steht dort „Geloeschter Nutzer" - das ist die
    Auskunft, die noch zulaessig und noch nuetzlich ist.

    ``password_hash`` wird nicht geleert, sondern durch einen Hash ueber ein
    Zufallsgeheimnis ersetzt: ``None`` liesse den Passwortvergleich beim
    naechsten Anmeldeversuch mit einem 500 auflaufen statt mit einem 401.

    **Die Ersatzadresse muss durch den Validator kommen.** ``User.email`` ist
    ein ``EmailStr``, und `GET /users` baut jede Zeile durch das Modell. Ein
    ``@geloescht.invalid`` lehnt `email-validator` als reservierte Domain ab -
    damit lief die **ganze Mitarbeiterliste** in einen 500, nicht nur die eine
    Zeile. ``example.com`` ist fuer genau diesen Zweck reserviert (RFC 2606),
    nimmt keine Post an und besteht die Pruefung.
    """
    return {
        "email": f"geloescht-{user['id']}@example.com",
        "first_name": "Geloeschter",
        "last_name": "Nutzer",
        "phone": None,
        # Die Signatur der Kundenmails traegt Name und Durchwahl (CLAUDE.md 5.9c).
        "email_signature": None,
        # Die eigene HTML-Signatur traegt Name, Adresse und Durchwahl ebenso
        # (CLAUDE.md 5.9c „Eigenes HTML“).
        "email_signature_html": None,
        "email_signature_modus": "text",
        # Steht in der Unterschrift des Mahnbriefs (CLAUDE.md 5.6c).
        "salutation": None,
        # Durchwahl und Funktion stehen im Angebots-PDF (CLAUDE.md 5.5i).
        "job_title": None,
        "is_active": False,
        "password_hash": hash_password(secrets.token_urlsafe(32)),
        "geloescht_am": _jetzt(),
    }


# ---------------------------------------------------------------------------
# Was an der Person haengt
# ---------------------------------------------------------------------------

async def referenzen(db, fundstellen: tuple, werte: list, *,
                     ohne: tuple = ()) -> dict:
    """``{sammlung: anzahl}`` - woran die Person haengt.

    Gefragt wird mit **derselben** Tabelle wie die Auskunft (:mod:`auskunft`).
    Eine zweite Liste waere die naechste, die auseinanderlaeuft: dann gaebe die
    Auskunft Daten heraus, die das Loeschen nicht findet.
    """
    werte = [w for w in werte if w]
    if not werte:
        return {}
    gefunden: dict = {}
    for fundstelle in fundstellen:
        if fundstelle.sammlung in ohne or fundstelle.verweis:
            continue
        anzahl = await db[fundstelle.sammlung].count_documents(
            auskunft._filter(fundstelle, werte))
        if anzahl:
            gefunden[fundstelle.sammlung] = gefunden.get(fundstelle.sammlung, 0) + anzahl
    return gefunden


async def belege_bereinigen(db, fundstellen: tuple, werte: list, *,
                            ohne: tuple = ()) -> dict:
    """:data:`BELEG_GEHT` (und je Sammlung :data:`BELEG_GEHT_JE_SAMMLUNG`) aus
    allen Belegen der Person entfernen, Adressen aus :data:`AUF_DOMAIN` auf ihre
    Domain kuerzen.

    ``$unset`` statt ``$set: None``: ein Feld, das es nicht mehr gibt, ist
    eindeutiger als eines, das leer dasteht - und die Modelle setzen ihre
    Vorgabe beim naechsten Lesen ohnehin selbst.
    """
    werte = [w for w in werte if w]
    if not werte:
        return {}
    bereinigt: dict = {}
    for fundstelle in fundstellen:
        # Ein Verweis (`Fundstelle.verweis`) ist kein Beleg - ein betreuter
        # Kunde verloere hier sonst Ansprechpartner und Notizen.
        if fundstelle.sammlung in ohne or fundstelle.verweis:
            continue
        filter_ = auskunft._filter(fundstelle, werte)
        felder = BELEG_GEHT + BELEG_GEHT_JE_SAMMLUNG.get(fundstelle.sammlung, ())
        ergebnis = await db[fundstelle.sammlung].update_many(
            filter_, {"$unset": {feld: "" for feld in felder}})
        geaendert = ergebnis.modified_count
        if fundstelle.sammlung in AUF_DOMAIN:
            gekuerzt = await db[fundstelle.sammlung].update_many(
                filter_, _auf_domain_kuerzen(AUF_DOMAIN[fundstelle.sammlung]))
            geaendert = max(geaendert, gekuerzt.modified_count)
        if geaendert:
            bereinigt[fundstelle.sammlung] = (
                bereinigt.get(fundstelle.sammlung, 0) + geaendert)
    return bereinigt


async def ganz_weg(db, fundstellen: tuple, werte: list) -> dict:
    """Die Sammlungen aus :data:`GANZ_WEG` leeren.

    Kontakthistorie und hinterlegte Dateien sind Angaben **ueber** die Person
    ohne Belegfunktion - sie fallen vollstaendig weg, samt Base64-Inhalt
    (CLAUDE.md 5.9).
    """
    werte = [w for w in werte if w]
    entfernt: dict = {}
    for fundstelle in fundstellen:
        if fundstelle.sammlung not in GANZ_WEG:
            continue
        ergebnis = await db[fundstelle.sammlung].delete_many(
            auskunft._filter(fundstelle, werte))
        if ergebnis.deleted_count:
            entfernt[fundstelle.sammlung] = ergebnis.deleted_count
    return entfernt


# ---------------------------------------------------------------------------
# Die drei Wege
# ---------------------------------------------------------------------------

#: Wessen Angaben am Musterlager haengen, und unter welchem Namen
#: `sample_service.herkunft_entfernen` sie entgegennimmt.
MUSTER_HERKUNFT = {"customers": "kunde_id", "suppliers": "lieferant_id"}


async def loesche_geschaeftspartner(db, *, sammlung: str, satz: dict,
                                    fundstellen: tuple, werte: list,
                                    pseudonym) -> dict:
    """Loeschen oder pseudonymisieren - je nachdem, was an der Person haengt.

    Gemeinsamer Weg fuer Kunde, Lieferant und Handelsvertreter; sie
    unterscheiden sich nur in ihrer Fundstellen-Tabelle und in den Feldern,
    die stehen bleiben.
    """
    kennung = satz["id"]
    haengt_dran = await referenzen(db, fundstellen, werte, ohne=(sammlung,) + GANZ_WEG)

    # Das Musterlager: Name und Kennung gehen, das Muster bleibt (seit
    # 2026-12-09). In **beiden** Ausgaengen - auch ein Kunde, der wegen seiner
    # Belege gesperrt stehen bleibt, verschwindet vom Muster; dort gibt es
    # keine Aufbewahrungspflicht. Vor dem Loeschen des Satzes: scheitert das,
    # fehlt nur der Name an einem Muster.
    muster = {}
    if sammlung in MUSTER_HERKUNFT:
        muster = await herkunft_entfernen(db, **{MUSTER_HERKUNFT[sammlung]: kennung})

    # Was ohne Belegfunktion an ihr haengt, geht in jedem Fall.
    entfernt = await ganz_weg(db, fundstellen, werte)

    if not haengt_dran:
        await db[sammlung].delete_one({"id": kennung})
        return {
            "art": "geloescht",
            "meldung": "Es hing kein Beleg daran - der Datensatz ist vollstaendig geloescht.",
            "entfernt": entfernt,
            "muster": muster,
        }

    bereinigt = await belege_bereinigen(
        db, fundstellen, werte, ohne=(sammlung,) + GANZ_WEG)
    await db[sammlung].update_one({"id": kennung}, {"$set": pseudonym(satz)})
    return {
        "art": "pseudonymisiert",
        "meldung": (
            "Der Datensatz ist gesperrt und von persoenlichen Angaben befreit. "
            "Name und Anschrift des Belegempfaengers bleiben stehen, solange die "
            "Aufbewahrungsfrist der Belege laeuft."
        ),
        "belege": haengt_dran,
        "bereinigt": bereinigt,
        "entfernt": entfernt,
        "muster": muster,
    }


def _adress_update(feld: str, kennung: str, adressen: list):
    """``(update, array_filters)``: die Adresse in ``feld`` durch die Kennung
    ersetzen. Jeder Abschnitt vor dem Blatt ist ein Array: ``a.b`` ist ein
    Verlauf (``a.$[e].b``), ``a.b.c`` ein Verlauf in Positionen
    (``a.$[e0].b.$[e].c``, AUDIT.md #141: ``items.stock_picks.picked_by``).
    Jede Ebene bekommt einen eigenen Filter: ``$[]`` traefe auch Positionen
    ohne den inneren Verlauf, und daran scheitert das ganze Update."""
    *pfad, blatt = feld.split(".")
    ziel = ADRESSE_WIRD.get(blatt, None if blatt.endswith("_email") else blatt)
    if not pfad:
        if ziel is None:
            return {"$unset": {blatt: ""}}, None
        return {"$set": {ziel: kennung}, **({"$unset": {blatt: ""}} if ziel != blatt else {})}, None
    namen = [f"e{i}" for i in range(len(pfad) - 1)] + ["e"]
    stelle = "".join(f"{abschnitt}.$[{name}]." for abschnitt, name in zip(pfad, namen))
    update: dict = {}
    if ziel is not None:
        update["$set"] = {stelle + ziel: kennung}
    if ziel != blatt:
        update["$unset"] = {stelle + blatt: ""}
    filter_liste = [{f"{name}." + ".".join([*pfad[i + 1:], blatt]): {"$in": adressen}}
                    for i, name in enumerate(namen)]
    return update, filter_liste


async def adressen_durch_kennung(db, fundstellen: tuple, user: dict) -> dict:
    """Altbelege tragen statt der ID die **Adresse** des Mitarbeiters
    (AUDIT.md #35, #90). Die Auskunft sucht beides; das Loeschen muss beides
    finden, sonst gibt sie danach eine Adresse heraus, die es nicht mehr gibt.

    Jede Adresse wird durch die ID ersetzt - „wer war das" bleibt, aufgeloest
    wird sie ueber den pseudonymisierten Satz zu „Geloeschter Nutzer".
    Daneben stehende Klarnamen (:data:`NAME_NEBEN_KENNUNG`) gehen.
    """
    kennung = user["id"]
    adressen = sorted({a for a in (user.get("email"), (user.get("email") or "").lower()) if a})
    geaendert: dict = {}

    def zaehlen(sammlung, anzahl):
        if anzahl:
            geaendert[sammlung] = geaendert.get(sammlung, 0) + anzahl

    for fundstelle in fundstellen:
        if fundstelle.sammlung == "users":
            continue
        for feld in fundstelle.felder:
            if not adressen:
                break
            update, filter_liste = _adress_update(feld, kennung, adressen)
            ergebnis = await db[fundstelle.sammlung].update_many(
                {feld: {"$in": adressen}}, update, array_filters=filter_liste)
            zaehlen(fundstelle.sammlung, ergebnis.modified_count)
        if fundstelle.sammlung in NAME_NEBEN_KENNUNG:
            kennungsfeld, namensfeld = NAME_NEBEN_KENNUNG[fundstelle.sammlung]
            ergebnis = await db[fundstelle.sammlung].update_many(
                {kennungsfeld: {"$in": [kennung, *adressen]},
                 namensfeld: {"$exists": True}},
                {"$unset": {namensfeld: ""}})
            zaehlen(fundstelle.sammlung, ergebnis.modified_count)
    return geaendert


#: Freitexte, in die der Code den Namen des Handelnden schreibt
#: (`nutzer.label`, CLAUDE.md 5.11) - heute ausschliesslich die Lagernotiz der
#: Positionen, immer in der Form „… durch <Name>". Wer einen weiteren Freitext
#: mit Namen einfuehrt, traegt ihn hier ein;
#: `tests/test_mitarbeiter_freitext.py` sucht nach solchen Stellen.
FREITEXT_MIT_NAMEN = (("packing_items", "warehouse_notes"),)

#: Was an die Stelle des Namens tritt - dasselbe wie der pseudonymisierte Satz.
NAME_IM_FREITEXT = "Geloeschter Nutzer"


def _namensformen(user: dict) -> list:
    """Wie `nutzer.label` ihn geschrieben haben kann: Vor- und Nachname, ohne
    Namen die Adresse. Laengste zuerst, damit keine kuerzere Form eine
    laengere anschneidet."""
    name = f"{user.get('first_name') or ''} {user.get('last_name') or ''}".strip()
    formen = {f for f in (name, user.get("email")) if f}
    return sorted(formen, key=len, reverse=True)


async def namen_im_freitext(db, user: dict) -> dict:
    """„durch <Name>" in den Freitexten durch den Platzhalter ersetzen.

    Nur mit **Wortgrenze** dahinter: „durch Max Muster" darf „durch Max
    Mustermann" nicht treffen. Geschrieben wird je Dokument und nur, solange
    der Text noch so dasteht wie gelesen - eine gleichzeitig angehaengte Zeile
    geht nicht verloren, der naechste Lauf faengt sie.

    **Grenze:** Ein Name, unter dem der Mitarbeiter frueher hiess, wird nicht
    gefunden - gesucht wird nach dem heutigen.
    """
    formen = _namensformen(user)
    if not formen:
        return {}
    alternativen = "|".join(re.escape(f) for f in formen)
    muster = re.compile(rf"durch (?:{alternativen})(?=$|[\s·–,.;)])", re.M)
    # Vorfilter fuer MongoDB. Jede Form einzeln escaped: ein Name ist Text,
    # kein Muster (AUDIT.md #27, `test_suchmuster.py` prueft das je Zeile).
    vorfilter = {"$regex": "durch (?:" + "|".join(re.escape(f) for f in formen) + ")"}
    geaendert: dict = {}
    for sammlung, feld in FREITEXT_MIT_NAMEN:
        async for dok in db[sammlung].find({feld: vorfilter}, {"_id": 0, "id": 1, feld: 1}):
            alt = dok.get(feld)
            if not isinstance(alt, str):
                continue
            neu = muster.sub(f"durch {NAME_IM_FREITEXT}", alt)
            if neu == alt:
                continue
            ergebnis = await db[sammlung].update_one(
                {"id": dok["id"], feld: alt}, {"$set": {feld: neu}})
            if ergebnis.modified_count:
                geaendert[sammlung] = geaendert.get(sammlung, 0) + 1
    return geaendert


async def loesche_mitarbeiter(db, user: dict) -> dict:
    """Ein Mitarbeiter wird **nie** geloescht, immer pseudonymisiert.

    Anders als beim Kunden: sein Datensatz ist die Aufloesungstabelle fuer
    ``created_by`` & Co. Ohne ihn zeigt jeder Beleg eine nackte UUID.

    Vorher werden seine Adresse und sein Klarname aus den Altbelegen genommen
    (AUDIT.md #90) - ueber dieselbe Tabelle wie die Auskunft.
    """
    bereinigt = await adressen_durch_kennung(db, auskunft.MITARBEITER, user)
    # Und aus den Freitexten („abgespalten durch …"), vor dem Pseudonym: danach
    # kennt der Satz den Namen nicht mehr.
    for sammlung, anzahl in (await namen_im_freitext(db, user)).items():
        bereinigt[sammlung] = bereinigt.get(sammlung, 0) + anzahl
    # Die Zugangsdaten seines eigenen Postfachs gehen ganz (CLAUDE.md 5.9a):
    # Benutzername, Absenderadresse und das verschluesselte Passwort.
    await db.users.update_one({"id": user["id"]}, {"$set": mitarbeiter_pseudonym(user),
                                                   "$unset": {"smtp": ""}})
    return {
        "bereinigt": bereinigt,
        "art": "pseudonymisiert",
        "meldung": (
            "Der Zugang ist gesperrt und der Name durch einen Platzhalter "
            "ersetzt. An den Belegen steht weiterhin, wer sie angelegt hat - "
            "jetzt als „Geloeschter Nutzer“."
        ),
    }
