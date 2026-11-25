"""
Pruefung: Angebote zum Einkaufspreis der letzten Bestellung (2026-11-25,
CLAUDE.md 5.5g und 5.1b) - **liest nur, schreibt nie** (es gibt keinen
Schreibmodus).

Context:
    Die Verkaufsanfrage hat kein eigenes VK-Feld. Bis 2026-11-25 spiegelte ihr
    Formular den Preis der ersten RPT-Angabe (Preis der letzten Bestellung,
    ein **Einkaufspreis**) in ``price_per_1000`` der Position. Daraus wurde

    * bei ``convert-to-quote`` der VK des Angebots (``price_per_1000``,
      ``unit_price``, ``total_price``; der Vorab-Dialog belegte sein
      Pflichtfeld damit vor);
    * bei ``convert-to-purchase`` der ``sales_price_per_1000`` der
      Einkaufsanfrage, von dort beim Angebot aus der Einkaufsanfrage der
      ``sales_price_per_1000`` der Angebotsposition - und den liest die
      Rechnungsvorbelegung vor ``price_per_1000``.

    Wer den Vorschlag nicht ueberschrieb, hat dem Kunden zum Einkaufspreis
    angeboten. Seit 2026-11-25 verhindert `utils.rpt.ohne_ek_preis` das fuer
    neue Belege; gespeicherte aendert niemand automatisch.

This check:
    Je Angebotsposition der VK, der zum Kunden geht:

    * Angebot aus einer Einkaufsanfrage (``purchase_inquiry_id``), bis
      2026-11-25 angelegt: ``sales_price_per_1000`` - ``price_per_1000`` war
      dort der EK (5.1b). Steht dort nur noch der EK (Freigabe hat
      ``sales_price_per_1000`` abgestreift), meldet das
      ``pruefe_ea_angebote`` (Gruppe A), nicht dieses Skript;
    * sonst ``price_per_1000`` - seit 2026-11-25 auch im Einkaufsweg der VK.

    Verglichen wird mit den RPT-Preisen der Position (`utils.rpt.ek_preise`,
    auf den Cent): denen an der Angebotsposition selbst (``rpt_infos``, seit
    2026-10-21) und denen der Verkaufsanfrage-Position. Die Verkaufsanfrage
    kommt ueber ``inquiry_id`` des Angebots, die Position ueber die
    Positionsnummer (passend zum Produkt, sonst die einzige Position desselben
    Produkts - geraten wird nicht, wie `purchase._anfrageposition`).

    Je Fund: Angebotsnummer, Status, Kunde (nur Kundennummer und Firma),
    Position, Preis, die RPT-Angabe(n) mit gleichem Preis, dazu

    * ``versendet`` - ``sent_at``, Status ``sent`` oder Eintrag im
      Versandprotokoll;
    * ``freigegeben`` - Status ``approved``/``ordered`` oder ``approved_at``;
    * ``AB <Nummer>`` und ``RG <Nummer>`` - daraus entstandene
      Auftragsbestaetigungen und Rechnungen (``sales_quote_id``, ohne
      Storno-Beleg); bei einer Rechnung zusaetzlich der Preis ihrer Position,
      wenn er ebenfalls ein RPT-Preis ist (``RG … zum EK``).

    Am Ende die Zahlen. Exit-Code 0 ohne Fund, 1 mit Fund.

Grenzen:
    * Ohne RPT-Angabe an Angebots- **und** Anfrageposition erkennt das Skript
      nichts. Das betrifft Angebote aus Kopien und Sammelangeboten, deren
      Positionen keine ``rpt_infos`` tragen (dann fehlt ``inquiry_id``), und
      Anfragen, deren RPT-Angabe spaeter geloescht wurde.
    * Hat jemand im Vorab-Dialog bewusst genau den Einkaufspreis als VK
      eingegeben, erscheint das Angebot trotzdem - der Fund ist ein Verdacht,
      kein Beweis.
    * Eine Verkaufsanfrage, die nach dem Angebot bearbeitet wurde, kann andere
      RPT-Angaben tragen als damals.
    * Varianten (``selected_vk_per_1000``) werden nicht geprueft - in sie hat
      der alte Weg den RPT-Preis nie geschrieben.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_ek_als_vk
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

from utils.rpt import GLEICH_BIS, ek_preise, rpt_preis  # noqa: E402

FREIGEGEBEN = ("approved", "ordered")


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _gleich(a, b) -> bool:
    return abs(_zahl(a) - _zahl(b)) < GLEICH_BIS


def anfrageposition(item: dict, anfragepositionen: list) -> dict | None:
    """Wie `routes.purchase._anfrageposition`: ueber die Positionsnummer,
    passend zum Produkt - sonst die einzige Position desselben Produkts."""
    artikel = item.get("article_id")
    nummer = item.get("position_number")
    if nummer is not None:
        treffer = [p for p in anfragepositionen if isinstance(p, dict)
                   and p.get("position_number") == nummer
                   and (not artikel or not p.get("article_id") or p.get("article_id") == artikel)]
        if len(treffer) == 1:
            return treffer[0]
    if artikel:
        treffer = [p for p in anfragepositionen
                   if isinstance(p, dict) and p.get("article_id") == artikel]
        if len(treffer) == 1:
            return treffer[0]
    return None


def kundenpreis(angebot: dict, item: dict) -> float:
    """Der VK der Angebotsposition, der zum Kunden geht."""
    if angebot.get("purchase_inquiry_id"):
        if "sales_price_per_1000" in item:
            return _zahl(item.get("sales_price_per_1000"))
        if _gleich(item.get("price_per_1000"), item.get("purchase_price_per_1000")):
            return 0.0  # der EK selbst - `pruefe_ea_angebote`, Gruppe A
    return _zahl(item.get("price_per_1000"))


def _rpt_angaben(item: dict, anfrage_pos: dict | None, preis: float) -> list:
    """Die RPT-Angaben mit diesem Preis, als kurzer Text."""
    quellen = [r for r in (item.get("rpt_infos") or []) if isinstance(r, dict)]
    if anfrage_pos:
        quellen += [r for r in (anfrage_pos.get("rpt_infos") or []) if isinstance(r, dict)]
        if not anfrage_pos.get("rpt_infos") and anfrage_pos.get("order_number"):
            quellen.append({"order_number": anfrage_pos.get("order_number"),
                            "date": anfrage_pos.get("date"),
                            "price_per_1000": anfrage_pos.get("price_per_1000")})
    texte = []
    for r in quellen:
        if _gleich(rpt_preis(r), preis):
            text = " ".join(str(t) for t in (r.get("order_number"), str(r.get("date") or "")[:10]) if t)
            if text and text not in texte:
                texte.append(text)
    return texte or ["RPT"]


async def pruefen(db, *, ausgabe=print) -> dict:
    """``{"funde": [...], "angebote": n, "ohne_rpt": n}``. Auch vom Test
    benutzt; schreibt nichts."""
    versendet = {e.get("document_id") async for e in db.sent_emails.find(
        {"document_type": {"$in": ["sales_quote", "quote"]}}, {"_id": 0, "document_id": 1})}
    anfragen: dict = {}
    kunden: dict = {}
    funde = []
    angebote = ohne_rpt = 0

    async for angebot in db.sales_quotes.find({}, {"_id": 0}).sort("quote_number", 1):
        angebote += 1
        va_id = angebot.get("inquiry_id")
        if va_id and va_id not in anfragen:
            anfragen[va_id] = await db.sales_inquiries.find_one(
                {"id": va_id}, {"_id": 0, "items": 1, "inquiry_number": 1}) or {}
        va_items = (anfragen.get(va_id) or {}).get("items") or []
        positionen = []
        for item in angebot.get("items") or []:
            if not isinstance(item, dict):
                continue
            anfrage_pos = anfrageposition(item, va_items) if va_items else None
            # Nur die Angaben der Angebotsposition, nie ihr eigener Preis:
            # im Altformat haelt `ek_preise` den Positionspreis fuer den RPT-Preis.
            eks = ek_preise({"rpt_infos": item.get("rpt_infos") or []}, anfrage_pos)
            if not eks:
                ohne_rpt += 1
                continue
            preis = kundenpreis(angebot, item)
            if preis > 0 and any(_gleich(preis, ek) for ek in eks):
                positionen.append((item, preis, _rpt_angaben(item, anfrage_pos, preis), eks))
        if not positionen:
            continue

        kunde_id = angebot.get("customer_id")
        if kunde_id and kunde_id not in kunden:
            kunden[kunde_id] = await db.customers.find_one(
                {"id": kunde_id}, {"_id": 0, "customer_number": 1, "company": 1}) or {}
        kunde = kunden.get(kunde_id) or {}
        abs_ = [a.get("confirmation_number") async for a in db.order_confirmations.find(
            {"sales_quote_id": angebot.get("id")}, {"_id": 0, "confirmation_number": 1})]
        rechnungen = [r async for r in db.invoices.find(
            {"sales_quote_id": angebot.get("id"), "is_storno": {"$ne": True}},
            {"_id": 0, "invoice_number": 1, "items": 1, "status": 1})]
        merkmale = []
        if (angebot.get("sent_at") or angebot.get("status") == "sent"
                or angebot.get("id") in versendet):
            merkmale.append("versendet")
        if angebot.get("status") in FREIGEGEBEN or angebot.get("approved_at"):
            merkmale.append("freigegeben")
        merkmale += [f"AB {n}" for n in abs_ if n]

        for item, preis, rpt, eks in positionen:
            hinweise = list(merkmale)
            for rg in rechnungen:
                zum_ek = any(isinstance(p, dict) and _zahl(p.get("price_per_1000")) > 0
                             and any(_gleich(p.get("price_per_1000"), ek) for ek in eks)
                             for p in rg.get("items") or [])
                hinweise.append(f"RG {rg.get('invoice_number')}" + (" zum EK" if zum_ek else ""))
            zeile = {
                "angebot": angebot.get("quote_number"), "status": angebot.get("status"),
                "kundennummer": kunde.get("customer_number"), "firma": kunde.get("company"),
                "position": item.get("position_number"), "preis": preis, "rpt": rpt,
                "hinweise": hinweise,
            }
            funde.append(zeile)
            ausgabe(f"  {zeile['angebot']} [{zeile['status']}] {zeile['kundennummer'] or '-'}"
                    f" {zeile['firma'] or '-'} Pos. {zeile['position']}: VK {preis:.2f}"
                    f" = RPT {', '.join(rpt)}"
                    + (f"  ({', '.join(hinweise)})" if hinweise else ""))
    return {"funde": funde, "angebote": angebote, "ohne_rpt": ohne_rpt}


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        print("Angebote zum Einkaufspreis der letzten Bestellung (liest nur).\n")
        ergebnis = await pruefen(db)
        funde = ergebnis["funde"]
        print()
        print(f"Angebote geprueft:                {ergebnis['angebote']}")
        print(f"Positionen ohne RPT-Angabe:       {ergebnis['ohne_rpt']} (nicht pruefbar)")
        print(f"Positionen mit VK = RPT-Preis:    {len(funde)}"
              f" in {len({z['angebot'] for z in funde})} Angebot(en)")
        print(f"  davon versendet:                {sum('versendet' in z['hinweise'] for z in funde)}")
        print(f"  davon mit Rechnung:             "
              f"{sum(any(h.startswith('RG ') for h in z['hinweise']) for z in funde)}")
        if not funde:
            print("\nKein Fund.")
            return 0
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
