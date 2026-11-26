"""Der Verkaeufer eines Angebots und einer AB (seit 2026-11-26, CLAUDE.md 5.11).

``created_by`` ist der **Anleger** und bleibt es (Historie, Auskunft,
`mit_namen`). Wer das Angebot verkauft, ist eine eigene Angabe: ``seller_id``
(Nutzer-ID) an ``sales_quotes`` und ``order_confirmations``; der Name kommt
beim Lesen als ``seller_name`` daneben und wird nie gespeichert.

Vorher stand als "Bearbeiter" auf dem Angebots-PDF und als Kuerzel in der
Spalte "Vertreter" immer der Anleger - bei "Einkaufsanfrage -> Angebot" also
der Einkaeufer, der umgewandelt hat.

**Regel beim Entstehen** (ein Helfer je Weg, alle hier):

* Verkaufsanfrage -> Angebot: der Anleger der Verkaufsanfrage;
* Einkaufsanfrage -> Angebot: der Anleger der Verkaufsanfrage dahinter,
  ohne sie der Umwandelnde;
* Direktanlage: der genannte (gepruefter, aktiver Nutzer), sonst der
  Anlegende; Duplizieren und "Als Kopie neu bestellen" sind Direktanlagen -
  der Kopierende;
* Sammelangebot: der gemeinsame Verkaeufer der Quellen, sonst der
  Zusammenfuehrende;
* Schatten-Angebot der Schnellanlage: der Anlegende;
* AB: der Verkaeufer ihres Angebots, ohne Angebot der Anlegende.

Gefunden wird die Person ueber die ID, die am Beleg steht - auch wenn sie
inzwischen deaktiviert oder pseudonymisiert ist: das ist, wer verkauft hat.
Fuer das PDF faellt ein pseudonymisierter Zugang auf die Firmendaten zurueck
(`helpers/bearbeiter.bearbeiter_des_belegs`).

**Bestand ohne Feld** wird nicht migriert. Beim Lesen gilt dieselbe Regel
rueckwaerts (:func:`wirksame_verkaeufer`): Feld, sonst Anleger der
Verkaufsanfrage (``inquiry_id`` bzw. ``purchase_inquiry_id ->
sales_inquiry_id``), sonst ``created_by``. Fuer Listen in einer festen Zahl
von Zugriffen, nicht einem je Beleg. Erst ein bewusstes Aendern speichert.
"""
from __future__ import annotations

from fastapi import HTTPException

from .ids import optional_id
from .nutzer import namen_zu_ids

#: Was ein Angebot fuer die Leseregel braucht.
ANGEBOT_FELDER = {"_id": 0, "id": 1, "seller_id": 1, "created_by": 1,
                  "inquiry_id": 1, "purchase_inquiry_id": 1}


async def anleger_der_verkaufsanfrage(db, sales_inquiry_id) -> str | None:
    """``created_by`` der Verkaufsanfrage - oder ``None``."""
    if not sales_inquiry_id or not isinstance(sales_inquiry_id, str):
        return None
    va = await db.sales_inquiries.find_one({"id": sales_inquiry_id}, {"_id": 0, "created_by": 1})
    return (va or {}).get("created_by") or None


async def verkaeufer_aus_einkaufsanfrage(db, einkaufsanfrage: dict, umwandelnder: str) -> str:
    """Einkaufsanfrage -> Angebot: der Verkaeufer der Verkaufsanfrage dahinter,
    ohne sie (Direktanlage, Nachbestellen) der Umwandelnde."""
    return (await anleger_der_verkaufsanfrage(db, (einkaufsanfrage or {}).get("sales_inquiry_id"))
            or umwandelnder)


async def pruefe_verkaeufer(db, seller_id) -> str:
    """Ein neu gesetzter Verkaeufer muss ein vorhandener, aktiver,
    nicht pseudonymisierter Nutzer sein - sonst 422. Die ID laeuft durch
    `optional_id` (CLAUDE.md 7, IDs aus dem Rumpf)."""
    kennung = optional_id(seller_id, "seller_id")
    if not kennung:
        raise HTTPException(status_code=422, detail="seller_id: ein Verkäufer muss angegeben sein")
    nutzer = await db.users.find_one(
        {"id": kennung}, {"_id": 0, "id": 1, "is_active": 1, "geloescht_am": 1})
    if not nutzer:
        raise HTTPException(status_code=422, detail="seller_id: unbekannter Nutzer")
    if nutzer.get("is_active") is False or nutzer.get("geloescht_am"):
        raise HTTPException(status_code=422, detail="seller_id: der Nutzer ist nicht aktiv")
    return kennung


async def sammel_verkaeufer(quellen: list, zusammenfuehrender: str, db) -> str:
    """Sammelangebot: haben alle Quellen denselben (wirksamen) Verkaeufer,
    der; sonst der Zusammenfuehrende."""
    wirksam = await wirksame_verkaeufer(db, quellen)
    verkaeufer = {wirksam.get(q.get("id")) for q in quellen}
    if len(verkaeufer) == 1 and None not in verkaeufer:
        return verkaeufer.pop()
    return zusammenfuehrender


async def wirksame_verkaeufer(db, angebote: list) -> dict:
    """``{angebot_id: verkaeufer_id}`` fuer viele Angebote, ohne N+1.

    Feld, sonst Anleger der Verkaufsanfrage (``inquiry_id``, sonst ueber
    ``purchase_inquiry_id`` deren ``sales_inquiry_id``), sonst
    ``created_by``. Hoechstens zwei Zugriffe, egal wie viele Angebote.
    """
    ergebnis, offen = {}, []
    for a in angebote:
        if not isinstance(a, dict) or not a.get("id"):
            continue
        if a.get("seller_id"):
            ergebnis[a["id"]] = a["seller_id"]
        else:
            offen.append(a)

    ea_ids = {a["purchase_inquiry_id"] for a in offen
              if not a.get("inquiry_id") and isinstance(a.get("purchase_inquiry_id"), str)}
    ea_zu_va = {}
    if ea_ids:
        async for ea in db.purchase_inquiries.find(
                {"id": {"$in": sorted(ea_ids)}}, {"_id": 0, "id": 1, "sales_inquiry_id": 1}):
            if isinstance(ea.get("sales_inquiry_id"), str):
                ea_zu_va[ea["id"]] = ea["sales_inquiry_id"]

    def va_von(a):
        if isinstance(a.get("inquiry_id"), str) and a["inquiry_id"]:
            return a["inquiry_id"]
        return ea_zu_va.get(a.get("purchase_inquiry_id"))

    va_ids = {va_von(a) for a in offen} - {None}
    anleger = {}
    if va_ids:
        async for va in db.sales_inquiries.find(
                {"id": {"$in": sorted(va_ids)}}, {"_id": 0, "id": 1, "created_by": 1}):
            if va.get("created_by"):
                anleger[va["id"]] = va["created_by"]

    for a in offen:
        ergebnis[a["id"]] = anleger.get(va_von(a)) or a.get("created_by") or None
    return ergebnis


async def verkaeufer_des_angebots(db, angebot: dict | None) -> str | None:
    """Der wirksame Verkaeufer eines Angebots (Einzelfall)."""
    if not angebot:
        return None
    return (await wirksame_verkaeufer(db, [angebot])).get(angebot.get("id"))


async def verkaeufer_fuer_ab(db, sales_quote_id, anlegender: str) -> str:
    """Beim Entstehen einer AB: der Verkaeufer ihres Angebots, ohne Angebot
    der Anlegende."""
    if sales_quote_id and isinstance(sales_quote_id, str):
        angebot = await db.sales_quotes.find_one({"id": sales_quote_id}, ANGEBOT_FELDER)
        verkaeufer = await verkaeufer_des_angebots(db, angebot)
        if verkaeufer:
            return verkaeufer
    return anlegender


async def wirksame_ab_verkaeufer(db, abs_: list) -> dict:
    """``{ab_id: verkaeufer_id}``: Feld, sonst der wirksame Verkaeufer des
    Angebots (``sales_quote_id``), sonst ``created_by``. Ohne N+1."""
    ergebnis, offen = {}, []
    for ab in abs_:
        if not isinstance(ab, dict) or not ab.get("id"):
            continue
        if ab.get("seller_id"):
            ergebnis[ab["id"]] = ab["seller_id"]
        else:
            offen.append(ab)
    angebot_ids = sorted({ab["sales_quote_id"] for ab in offen
                          if isinstance(ab.get("sales_quote_id"), str) and ab["sales_quote_id"]})
    angebote = []
    if angebot_ids:
        angebote = await db.sales_quotes.find(
            {"id": {"$in": angebot_ids}}, ANGEBOT_FELDER).to_list(len(angebot_ids))
    je_angebot = await wirksame_verkaeufer(db, angebote)
    for ab in offen:
        ergebnis[ab["id"]] = je_angebot.get(ab.get("sales_quote_id")) or ab.get("created_by") or None
    return ergebnis


async def mit_verkaeufer(db, belege, *, art: str = "angebot"):
    """Belege um den **wirksamen** ``seller_id`` und ``seller_name``
    ergaenzen, ohne zu schreiben. ``art``: ``"angebot"`` oder ``"ab"``.
    Ein Dokument oder eine Liste; Rueckgabe in derselben Form."""
    einzeln = isinstance(belege, dict)
    liste = [belege] if einzeln else list(belege or [])
    rechner = wirksame_ab_verkaeufer if art == "ab" else wirksame_verkaeufer
    wirksam = await rechner(db, liste)
    namen = await namen_zu_ids(db, set(wirksam.values()))
    for beleg in liste:
        if not isinstance(beleg, dict):
            continue
        verkaeufer = wirksam.get(beleg.get("id"))
        beleg["seller_id"] = verkaeufer
        beleg["seller_name"] = namen.get(verkaeufer, verkaeufer) if verkaeufer else None
    return liste[0] if einzeln else liste


async def verkaeufer_im_update(db, daten: dict, bestand: dict, *, art: str = "angebot") -> dict:
    """``seller_id`` in einem ``PUT``: nur ein **geaenderter** Wert wird
    geprueft und geschrieben.

    Die Detailseite schickt den ganzen Beleg zurueck, samt dem beim Lesen
    ergaenzten wirksamen Verkaeufer. Steht er so schon fest (gespeichert oder
    abgeleitet), faellt er aus dem Update - sonst schriebe jedes Speichern den
    abgeleiteten Wert fest, und ein inzwischen deaktivierter Verkaeufer
    sperrte das Speichern jedes anderen Feldes.
    """
    if "seller_id" not in daten:
        return daten
    neu = daten["seller_id"]
    if bestand.get("seller_id"):
        bisher = bestand["seller_id"]
    elif art == "ab":
        bisher = (await wirksame_ab_verkaeufer(db, [bestand])).get(bestand.get("id"))
    else:
        bisher = await verkaeufer_des_angebots(db, bestand)
    if neu == bisher or (not neu and not bisher):
        daten.pop("seller_id")
        return daten
    daten["seller_id"] = await pruefe_verkaeufer(db, neu)
    return daten
