"""
Reparatur: Klischee der Bestellungen aus dem Einkauf statt aus dem Angebot
(2026-11-11, CLAUDE.md 5.4, 5.5g).

Context:
    Am Angebot ist ``cliche_costs`` der **Kundenbetrag**. Der Weg ueber die
    Einkaufsanfrage (``convert-to-quote``) rundet den Betrag des Lieferanten
    nach ``business_rules.cliche_cost_rounding`` auf (80 -> 100) und legt ihn
    ungerundet als ``cliche_costs_original`` daneben. Bis 2026-11-11 kopierte
    ``convert-to-purchase-order`` die Angebotsposition ganz: die Bestellung
    trug den Kundenbetrag - auf der Detailseite, in ``total_amount`` und als
    Klischeezeile auf dem Bestell-PDF an den Lieferanten. Seitdem gilt
    ``utils/pricing.klischee_fuer_bestellung``.

This repair:
    Betrachtet nur Bestellungen in ``draft``/``pending`` ohne ``merged_into``
    mit ``sales_quote_id`` (aus einem Angebot entstanden). Je Position:

    * **Einkaufsbetrag**: ``cliche_costs_original`` der Bestellposition, sonst
      der der Angebotsposition (``sales_quote_id`` + ``quote_position_number``,
      sonst ``position_number``; nur eindeutig, nie fuer Positionen einer
      Sammelbestellung - deren Kopf zeigt nur auf das erste Angebot).
    * bekannt und abweichend (ab 1 Cent): ``cliche_costs`` = Einkaufsbetrag,
      ``total_amount`` ueber ``bestellsumme`` neu (``~``-Zeile).
    * unbekannt und ``cliche_costs`` > 0: nur gemeldet (``?``-Zeile), mit
      ``--apply`` zusaetzlich ``cliche_ek_pruefen: True`` - der Betrag bleibt
      stehen, damit nichts verloren geht; die Detailseite zeigt dann den
      Hinweis "Klischee EK pruefen".
    * stimmt schon, schon gekennzeichnet oder kein Klischee: nichts zu tun.

    **Abgeschickte Bestellungen** (alle anderen Status) werden nie geaendert,
    nur gezaehlt und aufgelistet (``!``-Zeile: Nummer, Position, Betrag in der
    Bestellung, Einkaufsbetrag), wo der Betrag vom bekannten Einkauf abweicht
    oder ein Klischee ohne bekannten Einkauf steht (Einkauf dann ``None``).

    Geschrieben wird je Feld (``items.<i>.cliche_costs``,
    ``items.<i>.cliche_ek_pruefen``, ``total_amount``) und nur, solange der
    gelesene Betrag noch steht. Ein zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_klischee_bestellungen
    docker exec wawi_backend python -m scripts.repair_klischee_bestellungen --apply
    ... --nur BEST-2026-00042   (nur diese Bestellung)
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

from routes.helpers.pricing import load_cliche_multipliers  # noqa: E402
from utils.pricing import positiver_betrag, bestellsumme  # noqa: E402

#: Nur diese Status werden geaendert - eine abgeschickte Bestellung liegt
#: beim Lieferanten so, wie sie ist.
OFFENE_STATUS = ("draft", "pending")

#: Unterhalb davon ist es Rundung, keine Abweichung.
CENT = 0.005


def _zahl(wert) -> float:
    return positiver_betrag(wert) or 0.0


async def _kandidaten(db, nur):
    """Bestellungen aus einem Angebot, ohne Sammelbeleg-Quelle. Eigene
    Funktion, damit der Test zwischen Lesen und Schreiben eingreifen kann."""
    filter_ = {"sales_quote_id": {"$nin": [None, ""]},
               "merged_into": {"$in": [None, ""]}}
    if nur:
        filter_["order_number"] = nur
    projektion = {"_id": 0, "id": 1, "order_number": 1, "status": 1,
                  "sales_quote_id": 1, "items": 1, "total_amount": 1}
    return await db.purchase_orders.find(filter_, projektion).to_list(None)


def _einkauf_aus_dem_angebot(item: dict, angebot: dict | None):
    """``cliche_costs_original`` der eindeutig passenden Angebotsposition."""
    if not angebot or item.get("source_order_number"):
        return None
    nummer = item.get("quote_position_number") or item.get("position_number")
    treffer = [p for p in angebot.get("items") or []
               if isinstance(p, dict) and p.get("position_number") == nummer]
    if len(treffer) != 1:
        return None
    return positiver_betrag(treffer[0].get("cliche_costs_original"))


async def reparieren(db, *, anwenden: bool = False, ausgabe=print, nur=None) -> dict:
    """``{"korrigiert", "summen", "unbekannt", "abgeschickt", "uebersprungen"}``.

    ``korrigiert``: ``(nummer, position, alt, neu)``, ``summen``:
    ``(nummer, alt, neu)``, ``unbekannt``: ``(nummer, position, betrag)``,
    ``abgeschickt``: ``(nummer, position, betrag, einkauf)``,
    ``uebersprungen``: Bestellungen, deren Betrag sich zwischen Lesen und
    Schreiben geaendert hat. Auch vom Test benutzt.
    """
    faktoren = await load_cliche_multipliers(db)
    bestellungen = await _kandidaten(db, nur)
    angebote: dict = {}

    korrigiert, summen, unbekannt, abgeschickt = [], [], [], []
    uebersprungen = 0
    for order in bestellungen:
        nummer = order.get("order_number") or order.get("id")
        offen = order.get("status") in OFFENE_STATUS
        qid = order.get("sales_quote_id")
        if qid not in angebote:
            angebote[qid] = await db.sales_quotes.find_one(
                {"id": qid}, {"_id": 0, "items.position_number": 1,
                              "items.cliche_costs_original": 1})
        items = [dict(it) if isinstance(it, dict) else it for it in (order.get("items") or [])]
        aenderungen, bedingungen = {}, {"id": order["id"]}

        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            pos = item.get("position_number") or i + 1
            alt = item.get("cliche_costs")
            einkauf = (positiver_betrag(item.get("cliche_costs_original"))
                       or _einkauf_aus_dem_angebot(item, angebote[qid]))
            if einkauf is not None:
                if abs(_zahl(alt) - einkauf) < CENT:
                    continue
                if not offen:
                    abgeschickt.append((nummer, pos, alt, einkauf))
                    ausgabe(f"  ! {nummer} Pos. {pos} ({order.get('status')}): Klischee {alt}, "
                            f"Einkauf {einkauf} - abgeschickt, bleibt")
                    continue
                ausgabe(f"  ~ {nummer} Pos. {pos}: cliche_costs {alt} -> {einkauf}")
                korrigiert.append((nummer, pos, alt, einkauf))
                aenderungen[f"items.{i}.cliche_costs"] = einkauf
                bedingungen[f"items.{i}.cliche_costs"] = alt
                item["cliche_costs"] = einkauf
                continue
            if _zahl(alt) <= 0 or item.get("cliche_ek_pruefen"):
                continue
            if not offen:
                abgeschickt.append((nummer, pos, alt, None))
                ausgabe(f"  ! {nummer} Pos. {pos} ({order.get('status')}): Klischee {alt}, "
                        "Einkauf unbekannt - abgeschickt, bleibt")
                continue
            ausgabe(f"  ? {nummer} Pos. {pos}: Klischee {alt}, Einkauf unbekannt - "
                    "bleibt, Hinweis 'Klischee EK pruefen'")
            unbekannt.append((nummer, pos, alt))
            aenderungen[f"items.{i}.cliche_ek_pruefen"] = True
            bedingungen[f"items.{i}.cliche_costs"] = alt

        if not aenderungen:
            continue
        alt_summe = order.get("total_amount")
        neu_summe = bestellsumme(items, faktoren)
        if abs(_zahl(alt_summe) - neu_summe) >= CENT:
            ausgabe(f"  ~ {nummer}: total_amount {alt_summe} -> {neu_summe}")
            summen.append((nummer, alt_summe, neu_summe))
            aenderungen["total_amount"] = neu_summe
            bedingungen["total_amount"] = alt_summe

        if anwenden:
            ergebnis = await db.purchase_orders.update_one(bedingungen, {"$set": aenderungen})
            if not ergebnis.matched_count:
                uebersprungen += 1
                ausgabe(f"  - {nummer}: inzwischen geaendert - uebersprungen")

    return {"korrigiert": korrigiert, "summen": summen, "unbekannt": unbekannt,
            "abgeschickt": abgeschickt, "uebersprungen": uebersprungen}


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    parser.add_argument("--nur", metavar="BESTELLNUMMER",
                        help="nur diese Bestellung betrachten")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await reparieren(db, anwenden=args.apply, nur=args.nur)
        # Zwei Aussagen, nicht eine: "weicht ab" ist ein Befund, "Einkauf
        # unbekannt" nur eine offene Frage - der Betrag kann stimmen.
        abweichend = [a for a in ergebnis["abgeschickt"] if a[3] is not None]
        ohne_einkauf = [a for a in ergebnis["abgeschickt"] if a[3] is None]
        if abweichend:
            print(f"\n{len(abweichend)} Position(en) in abgeschickten Bestellungen mit einem "
                  "anderen Klischee als dem Einkauf - nicht geaendert, bitte mit dem "
                  "Lieferanten klaeren.")
        if ohne_einkauf:
            print(f"\n{len(ohne_einkauf)} Position(en) in abgeschickten Bestellungen mit "
                  "Klischee, deren Einkauf nicht bekannt ist - nicht geaendert, nur zur "
                  "Kenntnis (der Betrag kann stimmen).")
        if ergebnis["uebersprungen"]:
            print(f"{ergebnis['uebersprungen']} Bestellung(en) inzwischen geaendert - "
                  "uebersprungen, bitte erneut laufen lassen.")
        if not ergebnis["korrigiert"] and not ergebnis["unbekannt"]:
            print("Alle offenen Bestellungen tragen den Klischee-Einkauf - nichts zu tun.")
            return
        print(f"\n{len(ergebnis['korrigiert'])} Position(en) "
              f"{'korrigiert' if args.apply else 'zu korrigieren'}, "
              f"{len(ergebnis['unbekannt'])} ohne bekannten Einkauf "
              f"{'gekennzeichnet' if args.apply else 'zu kennzeichnen'}.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
