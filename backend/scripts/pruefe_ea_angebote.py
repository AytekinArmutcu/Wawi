"""
Pruefung: Angebote und ABs aus der Einkaufsanfrage mit Einkaufspreis beim
Kunden (2026-11-25, CLAUDE.md 5.1b) - **liest nur, schreibt nie** (es gibt
keinen Schreibmodus).

Context:
    ``convert_purchase_inquiry_to_sales_quote`` schrieb bis 2026-11-25 den
    **Einkaufspreis** nach ``price_per_1000`` der Angebotsposition, Menge x EK
    nach ``total_price`` und den VK daneben nach ``sales_price_per_1000`` - ein
    Feld, das ``QuoteItem`` nicht kennt und das die Freigabe abstreift. Folgen:

    * **A** - Position ohne Varianten: Detailseite, Summen, AB und Rechnung
      standen zum Einkaufspreis (nach der Freigabe immer).
    * **B** - Position mit Varianten: Preis und Summen kamen aus der Variante
      und stimmten, aber ``total_price`` blieb Menge x EK. Das AB-PDF rechnete
      den Zeilenbetrag daraus und nannte einen zu kleinen Gesamtbetrag. Seit
      2026-11-25 rechnet es aus dem VK; eine schon versendete AB bleibt, wie
      sie verschickt wurde.

This check:
    * Gruppe A: Angebote mit ``purchase_inquiry_id``, Position ohne Varianten,
      ``price_per_1000`` gleich ``purchase_price_per_1000`` (> 0) - Marge
      null, zum Einkaufspreis angeboten. Ein noch vorhandenes
      ``sales_price_per_1000`` wird genannt (dann rechnete nur die Rechnung
      mit dem VK).
    * Gruppe B: Angebote mit ``purchase_inquiry_id`` und ihre ABs, Position mit
      Varianten, deren gespeicherter ``total_price`` gleich Menge x EK (der
      gewaehlten bzw. Basis-Variante, sonst der Position) ist und vom
      erwarteten Betrag Menge x VK (`utils.pricing.invoice_position_price`)
      abweicht.

    Je Fund: Beleg, Status, Kunde (nur Kundennummer und Firma), Position, EK,
    gespeicherter Preis bzw. Betrag, erwarteter Betrag (B), dazu
    ``versendet``, ``freigegeben``, ``AB <Nummer>`` und ``RG <Nummer>``
    (``zum EK``, wenn eine Position der Rechnung den EK traegt; Storno-Belege
    nicht).

    * Gruppe C (seit 2026-11-26, **alle Wege**): Angebote, die den Entwurf
      verlassen haben oder eine AB haben, und ABs - jeweils mit einer Position
      ohne Verkaufspreis (`utils.pricing.ohne_verkaufspreis`; nach der
      Freigabe zaehlt die gewaehlte Staffel; Lagerware und abgewaehlte
      Positionen nicht). Seitdem sperrt der Server Freigabe, Versand und AB.
      Belege an das **eigene Lager** (`customers.is_internal_warehouse`)
      bleiben aussen vor: eine Nachbestellung aufs Lager hat keinen
      Verkaufspreis, ihre AB entsteht nur als Nebenprodukt von "Bestellt".

    Am Ende die Zahlen je Gruppe. Exit-Code 0 ohne Fund, 1 mit Fund.

Grenzen:
    * Herkunft nur ueber ``purchase_inquiry_id`` am Angebot. Kopien und
      Sammelangebote aus solchen Angeboten tragen sie nicht und bleiben aussen
      vor.
    * Wer bewusst zum Einkaufspreis anbietet (Marge null), erscheint in A.
    * Rechnungen werden ueber ``sales_quote_id`` gefunden; eine von Hand
      angelegte ohne Bezug nicht.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_ea_angebote
"""
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from utils.pricing import (effective_quantity, invoice_position_price,  # noqa: E402
                           positionen_ohne_verkaufspreis, selected_variant)

#: Betraege gelten auf den Cent als gleich (Rundung zugelassen).
TOLERANZ = 0.011
FREIGEGEBEN = ("approved", "ordered")


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _gleich(a, b) -> bool:
    return abs(_zahl(a) - _zahl(b)) <= TOLERANZ


def gruppe_a(item: dict) -> bool:
    """Position ohne Varianten zum Einkaufspreis."""
    if item.get("variants"):
        return False
    ek = _zahl(item.get("purchase_price_per_1000"))
    return ek > 0 and _gleich(item.get("price_per_1000"), ek)


def ek_der_position(item: dict) -> float:
    variante = selected_variant(item) or {}
    return _zahl(variante.get("purchase_price_per_1000")) or _zahl(item.get("purchase_price_per_1000"))


def gruppe_b(item: dict):
    """``(EK, gespeichert, erwartet)`` fuer eine Position mit Varianten, deren
    Betrag Menge x EK statt Menge x VK ist - sonst ``None``."""
    if not item.get("variants") or item.get("approved") is False:
        return None
    ek = ek_der_position(item)
    menge = _zahl(effective_quantity(item))
    gespeichert = _zahl(item.get("total_price"))
    _, erwartet = invoice_position_price(item)
    if ek <= 0 or not menge or not erwartet:
        return None
    if _gleich(gespeichert, round(menge * ek / 1000, 2)) and not _gleich(gespeichert, erwartet):
        return ek, gespeichert, erwartet
    return None


async def pruefen(db, *, ausgabe=print) -> dict:
    """``{"A": [...], "B": [...], "angebote": n}``. Auch vom Test benutzt;
    schreibt nichts."""
    versendet = {e.get("document_id") async for e in db.sent_emails.find(
        {"document_type": {"$in": ["sales_quote", "quote", "order_confirmation", "confirmation"]}},
        {"_id": 0, "document_id": 1})}
    kunden: dict = {}
    funde = {"A": [], "B": [], "C": []}
    angebote = 0

    async def kunde_von(kunde_id):
        if kunde_id and kunde_id not in kunden:
            kunden[kunde_id] = await db.customers.find_one(
                {"id": kunde_id},
                {"_id": 0, "customer_number": 1, "company": 1, "is_internal_warehouse": 1}) or {}
        return kunden.get(kunde_id) or {}

    def melden(gruppe, zeile):
        funde[gruppe].append(zeile)
        teile = [f"  {gruppe} {zeile['beleg']} [{zeile['status']}]",
                 f"{zeile['kundennummer'] or '-'} {zeile['firma'] or '-'}",
                 f"Pos. {zeile['position']}: EK {zeile['ek']:.2f}"]
        if gruppe == "A":
            teile.append(f"Preis {zeile['preis']:.2f}"
                         + (f" (VK {zeile['vk']:.2f} nur an der Position)" if zeile.get("vk") else ""))
        else:
            teile.append(f"Betrag {zeile['gespeichert']:.2f} statt {zeile['erwartet']:.2f}")
        ausgabe(" ".join(teile[:2]) + " " + ", ".join(teile[2:])
                + (f"  ({', '.join(zeile['hinweise'])})" if zeile["hinweise"] else ""))

    async for angebot in db.sales_quotes.find(
            {"purchase_inquiry_id": {"$nin": [None, ""]}}, {"_id": 0}).sort("quote_number", 1):
        angebote += 1
        qid = angebot.get("id")
        abs_ = [a async for a in db.order_confirmations.find({"sales_quote_id": qid}, {"_id": 0})]
        rechnungen = [r async for r in db.invoices.find(
            {"sales_quote_id": qid, "is_storno": {"$ne": True}},
            {"_id": 0, "invoice_number": 1, "items": 1})]
        kunde = await kunde_von(angebot.get("customer_id"))

        def hinweise(beleg: dict, eks: list) -> list:
            h = []
            if beleg.get("sent_at") or beleg.get("status") == "sent" or beleg.get("id") in versendet:
                h.append("versendet")
            if angebot.get("status") in FREIGEGEBEN or angebot.get("approved_at"):
                h.append("freigegeben")
            h += [f"AB {a.get('confirmation_number')}" for a in abs_ if a.get("confirmation_number")]
            for rg in rechnungen:
                zum_ek = any(isinstance(p, dict) and _zahl(p.get("price_per_1000")) > 0
                             and any(_gleich(p.get("price_per_1000"), ek) for ek in eks)
                             for p in rg.get("items") or [])
                h.append(f"RG {rg.get('invoice_number')}" + (" zum EK" if zum_ek else ""))
            return h

        for item in angebot.get("items") or []:
            if not isinstance(item, dict):
                continue
            basis = {"status": angebot.get("status"), "kundennummer": kunde.get("customer_number"),
                     "firma": kunde.get("company"), "position": item.get("position_number")}
            if gruppe_a(item):
                ek = _zahl(item.get("purchase_price_per_1000"))
                melden("A", {**basis, "beleg": angebot.get("quote_number"), "ek": ek,
                             "preis": _zahl(item.get("price_per_1000")),
                             "vk": _zahl(item.get("sales_price_per_1000")) or None,
                             "hinweise": hinweise(angebot, [ek])})
            b = gruppe_b(item)
            if b:
                ek, gespeichert, erwartet = b
                melden("B", {**basis, "beleg": angebot.get("quote_number"), "ek": ek,
                             "gespeichert": gespeichert, "erwartet": erwartet,
                             "hinweise": hinweise(angebot, [ek])})

        for ab in abs_:
            for item in ab.get("items") or []:
                if not isinstance(item, dict):
                    continue
                b = gruppe_b(item)
                if b:
                    ek, gespeichert, erwartet = b
                    melden("B", {"beleg": f"{ab.get('confirmation_number')} (zu {angebot.get('quote_number')})",
                                 "status": ab.get("status"),
                                 "kundennummer": kunde.get("customer_number"),
                                 "firma": kunde.get("company"),
                                 "position": item.get("position_number"), "ek": ek,
                                 "gespeichert": gespeichert, "erwartet": erwartet,
                                 "hinweise": hinweise(ab, [ek])})
    await _gruppe_c(db, funde["C"], kunde_von, versendet, ausgabe)
    return {**funde, "angebote": angebote}


async def _gruppe_c(db, funde: list, kunde_von, versendet: set, ausgabe) -> None:
    """Gruppe C (seit 2026-11-26): Angebote **aller Wege**, die den Entwurf
    verlassen haben (versendet, freigegeben, bestellt) oder eine AB haben, und
    ABs - jeweils mit einer Position ohne Verkaufspreis
    (`utils.pricing.ohne_verkaufspreis`, nach der Freigabe die gewaehlte
    Staffel). Seitdem sperrt der Server Freigabe, Versand und AB; was vorher
    durchging, steht hier."""
    async for ab in db.order_confirmations.find({}, {"_id": 0}).sort("confirmation_number", 1):
        fehlend = positionen_ohne_verkaufspreis(ab.get("items") or [])
        if fehlend:
            kunde = await kunde_von(ab.get("customer_id"))
            if kunde.get("is_internal_warehouse"):
                continue   # ans eigene Lager: kein Verkaufspreis, kein Fund
            zeile = {"beleg": ab.get("confirmation_number"), "art": "AB", "status": ab.get("status"),
                     "kundennummer": kunde.get("customer_number"), "firma": kunde.get("company"),
                     "positionen": fehlend,
                     "hinweise": ["versendet"] if (ab.get("sent_at") or ab.get("id") in versendet) else []}
            funde.append(zeile)
    mit_ab = {a.get("sales_quote_id") async for a in db.order_confirmations.find(
        {}, {"_id": 0, "sales_quote_id": 1})}
    async for angebot in db.sales_quotes.find({}, {"_id": 0}).sort("quote_number", 1):
        raus = (angebot.get("status") in ("sent", "approved", "ordered") or angebot.get("sent_at")
                or angebot.get("id") in versendet or angebot.get("id") in mit_ab)
        if not raus or angebot.get("status") == "merged":
            continue
        fehlend = positionen_ohne_verkaufspreis(angebot.get("items") or [])
        if fehlend:
            kunde = await kunde_von(angebot.get("customer_id"))
            if kunde.get("is_internal_warehouse"):
                continue
            hinweise = []
            if angebot.get("sent_at") or angebot.get("status") == "sent" or angebot.get("id") in versendet:
                hinweise.append("versendet")
            if angebot.get("status") in FREIGEGEBEN or angebot.get("approved_at"):
                hinweise.append("freigegeben")
            funde.append({"beleg": angebot.get("quote_number"), "art": "Angebot",
                          "status": angebot.get("status"), "kundennummer": kunde.get("customer_number"),
                          "firma": kunde.get("company"), "positionen": fehlend, "hinweise": hinweise})
    for zeile in sorted(funde, key=lambda z: (z["art"], str(z["beleg"]))):
        ausgabe(f"  C {zeile['art']} {zeile['beleg']} [{zeile['status']}] "
                f"{zeile['kundennummer'] or '-'} {zeile['firma'] or '-'} "
                f"Pos. {', '.join(str(n) for n in zeile['positionen'])}: ohne Verkaufspreis"
                + (f"  ({', '.join(zeile['hinweise'])})" if zeile["hinweise"] else ""))


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        print("Angebote und ABs aus der Einkaufsanfrage mit Einkaufspreis (liest nur).\n")
        ergebnis = await pruefen(db)
        a, b = ergebnis["A"], ergebnis["B"]
        print()
        print(f"Angebote aus der Einkaufsanfrage geprueft: {ergebnis['angebote']}")
        print(f"A zum Einkaufspreis angeboten:  {len(a)} Position(en)"
              f", davon versendet {sum('versendet' in z['hinweise'] for z in a)}"
              f", mit Rechnung {sum(any(h.startswith('RG ') for h in z['hinweise']) for z in a)}")
        print(f"B Betrag Menge x EK (AB-PDF):   {len(b)} Position(en)"
              f", davon versendet {sum('versendet' in z['hinweise'] for z in b)}")
        c = ergebnis["C"]
        print(f"C ohne Verkaufspreis (alle Wege): {len(c)} Beleg(e)"
              f", davon versendet {sum('versendet' in z['hinweise'] for z in c)}")
        if not a and not b and not c:
            print("\nKein Fund.")
            return 0
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
