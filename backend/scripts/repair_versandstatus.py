"""
Reparatur: Belege, die ein E-Mail-Versand zurueck auf "sent" gesetzt hat (AUDIT.md #142).

Context:
    Bis 2026-10-12 schrieb jeder Versender ``status: "sent"`` ohne Bedingung.
    Ein Beleg, der schon weiter war, fiel damit zurueck - und blieb so stehen:

    * Bestellung nach "Bestellt": ``sent`` ist dort kein Status. Sie fehlt seither
      in Wareneingang und Produktionsplan, beide lesen nur ``ordered``/``delivered``.
    * Angebot nach der Freigabe: "Bestellung erzeugen" und "Bestellt" lehnen ab
      ("muss zuerst freigegeben werden").
    * Rechnung nach Zahlung, Mahnung oder Storno: steht wieder offen im
      Mahnwesen und ist wieder aenderbar.
    * Einkaufsanfrage nach Bestellung oder Angebot.

    Seit dem Fix hebt ein Versand nur noch einen Entwurf auf ``sent``
    (`routes/helpers/versand.markiere_versendet`). Dieses Skript holt den
    Altbestand zurueck.

This repair:
    Einen frueheren Status gibt es nirgends gespeichert. Er wird deshalb nur
    dort zurueckgesetzt, wo der Beleg selbst **belegt**, wie weit er war:

    ===================  ==========================================  ==========
    Beleg                Spur                                        Status
    ===================  ==========================================  ==========
    Bestellung           Lieferungen im Produktionsplan              delivered
                         eine AB zu dieser Bestellung                ordered
                         Positionen in einer AB des Angebots         ordered
                         keine Spur                                  draft
    Angebot              in ein Sammelangebot aufgegangen            merged
                         freigegeben, eine Bestellung bestellt       ordered
                         freigegeben                                 approved
    Rechnung             storniert                                   storniert
                         Zahlungen decken den Betrag                 paid
                         gemahnt                                     overdue
    Einkaufsanfrage      eine Bestellung daraus                      ordered
                         ein Angebot daraus                          quoted
    ===================  ==========================================  ==========

    Ohne Spur bleibt ``sent`` stehen - dort war der Versand der juengste
    Schritt, und genau das sagt der Status. Einzige Ausnahme ist die
    Bestellung: ``sent`` ist dort ungueltig und wird immer ersetzt.

    Nicht erkennbar sind ``completed`` (Bestellung, nur von Hand gesetzt),
    ``rejected``/``cancelled`` und eine Rechnung, die per Haken "vollstaendig
    bezahlt" mit einem kleineren Betrag gebucht wurde. Letztere listet das
    Skript zum Nachsehen auf, aendert sie aber nicht.

    Die **AB** bleibt aussen vor: ``sent`` ist dort ein gueltiger Status, und
    nichts im Ablauf haengt daran.

    Geschrieben wird nur, solange der Beleg noch auf ``sent`` steht. Ein
    zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_versandstatus
    docker exec wawi_backend python -m scripts.repair_versandstatus --apply
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# Eine Regel, eine Stelle: der Bruttobetrag und die Tilgung kommen von dort,
# wo auch "Zahlung bestaetigen" sie herholt; die AB-Abdeckung von dort, wo
# "Bestellt" sie prueft.
from routes.helpers.betraege import invoice_gross  # noqa: E402
from routes.helpers.confirmations import order_positions_already_confirmed  # noqa: E402
from routes.helpers.vorgang import angebot_ist_bestellt  # noqa: E402
from utils.pricing import getilgt  # noqa: E402

#: Wie bei `confirm-payment`: ein Cent Rundung gilt als gedeckt.
CENT = 0.01


async def _gibt_es(sammlung, filter_) -> bool:
    return await sammlung.find_one(filter_, {"_id": 0, "id": 1}) is not None


async def bestellung(db, doc: dict):
    if int(doc.get("total_delivered") or 0) > 0:
        return "delivered", "Lieferungen im Produktionsplan erfasst"
    if await _gibt_es(db.order_confirmations, {"purchase_order_id": doc["id"]}):
        return "ordered", "AB zur Bestellung vorhanden"
    if await order_positions_already_confirmed(db, doc):
        return "ordered", "Positionen in einer AB des Angebots bestaetigt"
    return "draft", "keine Spur einer Bestellung - zurueck auf Entwurf"


async def angebot(db, doc: dict):
    if doc.get("merged_into"):
        return "merged", f"in {doc['merged_into']} zusammengefuehrt"
    if not doc.get("approved"):
        return None, None
    # "Bestellt" erst mit einer wirklich bestellten Bestellung - ein Entwurf
    # reicht nicht (repair_bestellstatus.py, 2026-10-12).
    if await angebot_ist_bestellt(db, doc["id"]):
        return "ordered", "freigegeben und bestellt"
    return "approved", "freigegeben"


async def rechnung(db, doc: dict):
    if doc.get("storno_invoice_id"):
        return "storniert", f"storniert durch {doc.get('storno_invoice_number') or '?'}"
    zahlungen = doc.get("payments") or []
    if zahlungen:
        getilgt_ = getilgt(zahlungen)
        brutto = await invoice_gross(db, doc)
        if getilgt_ + CENT >= brutto:
            return "paid", f"Zahlungen {getilgt_:.2f} decken {brutto:.2f}"
    if await _gibt_es(db.dunning_processes, {"invoice_id": doc["id"]}):
        return "overdue", "gemahnt"
    if zahlungen:
        return None, (f"Zahlungen {getilgt(zahlungen):.2f} erfasst, Betrag nicht gedeckt - "
                      "falls als vollstaendig gebucht: von Hand auf bezahlt setzen")
    return None, None


async def einkaufsanfrage(db, doc: dict):
    if await _gibt_es(db.purchase_orders, {"purchase_inquiry_id": doc["id"]}):
        return "ordered", "Bestellung daraus vorhanden"
    if await _gibt_es(db.sales_quotes, {"purchase_inquiry_id": doc["id"]}):
        return "quoted", "Angebot daraus vorhanden"
    return None, None


#: Sammlung -> (Nummernfeld, Herleitung).
BELEGE = {
    "purchase_orders": ("order_number", bestellung),
    "sales_quotes": ("quote_number", angebot),
    "invoices": ("invoice_number", rechnung),
    "purchase_inquiries": ("inquiry_number", einkaufsanfrage),
}


async def reparieren(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """Je Sammlung ``{"geaendert": [...], "pruefen": [...]}``. Auch vom Test benutzt."""
    ergebnis = {}
    for sammlung, (nummer, herleitung) in BELEGE.items():
        geaendert, pruefen = [], []
        docs = await db[sammlung].find({"status": "sent"}, {"_id": 0}).to_list(None)
        for doc in docs:
            status, grund = await herleitung(db, doc)
            name = doc.get(nummer) or doc.get("id")
            if status is None:
                if grund:
                    pruefen.append(name)
                    ausgabe(f"  ? {sammlung} {name}: {grund}")
                continue
            # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in
            # cp1252, und ein Reparaturskript soll nicht am eigenen Protokoll
            # scheitern.
            ausgabe(f"  ~ {sammlung} {name}: sent -> {status} ({grund})")
            if anwenden:
                await db[sammlung].update_one({"id": doc["id"], "status": "sent"},
                                              {"$set": {"status": status}})
            geaendert.append((name, status))
        ergebnis[sammlung] = {"geaendert": geaendert, "pruefen": pruefen}
    return ergebnis


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await reparieren(db, anwenden=args.apply)
        summe = sum(len(e["geaendert"]) for e in ergebnis.values())
        offen = sum(len(e["pruefen"]) for e in ergebnis.values())
        if not summe and not offen:
            print("Kein Beleg steht faelschlich auf 'sent' - nichts zu tun.")
            return
        print(f"\n{summe} Beleg(e) {'zurueckgesetzt' if args.apply else 'zurueckzusetzen'}.")
        if offen:
            print(f"{offen} Beleg(e) mit '?' bitte von Hand ansehen - das Skript aendert sie nicht.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
