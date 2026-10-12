"""
Reparatur: Quellen eines geloeschten Sammelbelegs zurueck in den Ablauf (2026-10-12).

Context:
    Ein Sammelangebot (`POST /sales-quotes/combine`) und eine Sammelbestellung
    (`POST /purchase-orders/combine`) setzen ihre Quellen auf `merged`, und
    `merged_into` zeigt auf die Nummer des Sammelbelegs (CLAUDE.md 5.1c).
    Bis 2026-10-12 liess das Loeschen des Sammelbelegs die Quellen so stehen:
    `merged_into` zeigte danach ins Leere, die Quellen waren weder freigeb-
    noch kombinier- noch loeschbar, und ihre Positionen waren verloren.

    Seither gibt das Loeschen die Quellen frei
    (`routes/helpers/merging.loese_sammelbeleg_auf`). Dieses Skript holt die
    zurueck, die vorher stehen geblieben sind.

This repair:
    Gesucht wird je Sammlung jede Nummer in `merged_into`, zu der es keinen
    Beleg mehr gibt. Deren Quellen bekommen denselben Status wie beim Loeschen
    ueber die API - dieselbe Funktion, derselbe Ausdruck:

    ==================  ==============================================
    Quelle              wird
    ==================  ==============================================
    mit gemerktem       der Status von vor dem Zusammenfuehren
    Status              (`status_vor_zusammenfuehrung`)
    Angebot ohne        Versendet, wenn `sent_at` den Versand belegt,
                        sonst Entwurf
    Bestellung ohne     Entwurf
    nicht mehr merged   behaelt den Status, verliert nur `merged_into`
    ==================  ==============================================

    Uebersprungen wird ein Sammelbeleg, solange eine seiner Quellen juenger
    ist als `SCHONFRIST`: `reserviere_quellen` setzt die Quellen, bevor der
    Sammelbeleg eingefuegt ist - in diesem Fenster sieht ein laufendes
    Zusammenfuehren genauso aus wie eine Waise. Ein zweiter Lauf meldet
    "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_verwaiste_quellen
    docker exec wawi_backend python -m scripts.repair_verwaiste_quellen --apply
"""
import argparse
import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

# Eine Regel, eine Stelle: dieselbe Freigabe wie beim Loeschen ueber die API.
from routes.helpers.merging import (  # noqa: E402
    ANGEBOT_RUECKFALL,
    BESTELLUNG_RUECKFALL,
    loese_sammelbeleg_auf,
    status_nach_aufloesung,
)

#: Sammlung -> (Feld mit der Belegnummer, Bezeichnung, Rueckfall-Status).
SAMMLUNGEN = {
    "sales_quotes": ("quote_number", "Angebot", ANGEBOT_RUECKFALL),
    "purchase_orders": ("order_number", "Bestellung", BESTELLUNG_RUECKFALL),
}

#: So lange nach der letzten Aenderung einer Quelle gilt ihr Sammelbeleg als
#: moeglicherweise noch im Entstehen. Das Fenster in `combine` ist ein paar
#: Millisekunden lang; zehn Minuten sind grosszuegig und kosten nichts.
SCHONFRIST = timedelta(minutes=10)


def _zeitpunkt(wert):
    """`updated_at` als datetime (UTC) - es liegt als Text oder als Datum vor."""
    if isinstance(wert, datetime):
        return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def reparieren(db, *, anwenden: bool = False, jetzt: datetime | None = None,
                     ausgabe=print) -> dict:
    """Je Sammlung ``{"frei": [...], "uebersprungen": [...]}``. Auch vom Test benutzt.

    ``frei`` enthaelt ``(sammelnummer, quellnummer, alt, neu)``,
    ``uebersprungen`` die Sammelnummern mit zu junger Quelle.
    """
    grenze = (jetzt or datetime.now(timezone.utc)) - SCHONFRIST
    ergebnis = {}
    for sammlung, (feld, bezeichnung, rueckfall) in SAMMLUNGEN.items():
        coll = db[sammlung]
        frei, uebersprungen = [], []
        ziele = await coll.distinct("merged_into", {"merged_into": {"$nin": [None, ""]}})
        for ziel in sorted(z for z in ziele if isinstance(z, str)):
            if await coll.find_one({feld: ziel}, {"_id": 1}) is not None:
                continue  # den Sammelbeleg gibt es - alles in Ordnung
            # Derselbe Ausdruck wie beim Schreiben, hier nur gelesen.
            quellen = await coll.aggregate([
                {"$match": {"merged_into": ziel}},
                {"$project": {"_id": 0, "id": 1, feld: 1, "status": 1, "updated_at": 1,
                              "neu": status_nach_aufloesung(rueckfall)}},
            ]).to_list(None)
            if any((_zeitpunkt(q.get("updated_at")) or grenze) > grenze for q in quellen):
                ausgabe(f"  - {ziel}: eine Quelle wurde eben erst geaendert, "
                        "vielleicht laeuft das Zusammenfuehren noch - uebersprungen")
                uebersprungen.append(ziel)
                continue
            for q in sorted(quellen, key=lambda q: q.get(feld) or q["id"]):
                name = q.get(feld) or q["id"]
                # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
                ausgabe(f"  ~ {bezeichnung} {name}: {q.get('status')} -> {q['neu']} "
                        f"(Sammelbeleg {ziel} gibt es nicht mehr)")
                frei.append((ziel, name, q.get("status"), q["neu"]))
            if anwenden:
                await loese_sammelbeleg_auf(coll, ziel, feld, rueckfall)
        ergebnis[sammlung] = {"frei": frei, "uebersprungen": uebersprungen}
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
        summe = sum(len(e["frei"]) for e in ergebnis.values())
        offen = sum(len(e["uebersprungen"]) for e in ergebnis.values())
        if not summe and not offen:
            print("Jede Quelle zeigt auf einen vorhandenen Sammelbeleg - nichts zu tun.")
            return
        print(f"\n{summe} Quelle(n) {'freigegeben' if args.apply else 'freizugeben'}"
              + (f", {offen} Sammelbeleg(e) uebersprungen - spaeter erneut laufen lassen."
                 if offen else "."))
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
