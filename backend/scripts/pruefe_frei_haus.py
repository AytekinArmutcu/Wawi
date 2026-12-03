"""
Pruefung: Belege, bei denen alte und neue Frei-Haus-Regel verschieden
entscheiden (2026-11-26, CLAUDE.md 5.6b) - **liest nur, schreibt nie** (es
gibt keinen Schreibmodus).

Context:
    Bis 2026-11-26 wurde die Fracht nur dann nicht berechnet, wenn die
    **gewaehlte** Transportkombination (``combo_selections``) einen Warenwert
    ab der Grenze hatte. Seitdem entscheidet der Warenwert des ganzen Auftrags
    (`utils.pricing.auftrag_frei_haus`): beim Angebot die freigegebene bzw.
    kleinste Menge je Position, bei der AB ihre Menge.

    Das Angebot rechnet seine Summen beim Lesen neu - dort wirkt die neue
    Regel sofort. **Die AB rechnet beim Lesen nicht nach** (CLAUDE.md 5.6b):
    ihre gespeicherte Summe bleibt, bis jemand sie auf der Detailseite
    speichert; die Rechnungs-Vorbelegungen und die automatische Rechnung
    fragen dagegen die neue Regel. Gemeldet wird deshalb vor allem die AB.

This check:
    Je Angebot (ohne zusammengefuehrte) und je AB mit ``transport_costs`` > 0:
    alte und neue Entscheidung; gemeldet, wo sie verschieden sind, mit Beleg,
    Status, Fracht, gespeicherter Nettosumme und Rechnungen zur AB. Am Ende die
    Zahlen. Exit-Code 0 ohne Fund, 1 mit Fund.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_frei_haus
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

from utils.pricing import auftrag_frei_haus, frei_haus_schwelle  # noqa: E402


def alte_regel(beleg: dict, schwelle: float) -> bool:
    """Die Regel bis 2026-11-26: die erste gewaehlte Kombination entscheidet."""
    daten = beleg.get("transport_calculation_data") or {}
    kombinationen = daten.get("combinations") or []
    auswahl = daten.get("combo_selections") or {}
    if not kombinationen or not auswahl:
        return False
    for kombination in kombinationen:
        if not isinstance(kombination, dict):
            continue
        bezeichnung = kombination.get("label") or kombination.get("titel") or ""
        if bezeichnung in auswahl:
            try:
                return float(kombination.get("wert_eur") or 0) >= schwelle
            except (TypeError, ValueError):
                return False
    return False


def _fracht(beleg: dict) -> float:
    try:
        return float(beleg.get("transport_costs") or 0)
    except (TypeError, ValueError):
        return 0.0


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    schwelle = frei_haus_schwelle(await db.business_rules.find_one({}, {"_id": 0, "parcel_shipping": 1}))
    print(f"Frei-Haus-Grenze: {schwelle:.2f} EUR\n")

    zahlen = {}
    for sammlung, nummer, bestaetigt in (("sales_quotes", "quote_number", False),
                                         ("order_confirmations", "confirmation_number", True)):
        geprueft = funde = 0
        filter_ = {"transport_costs": {"$gt": 0}}
        if sammlung == "sales_quotes":
            filter_["merged_into"] = {"$in": [None, ""]}
        async for beleg in db[sammlung].find(filter_, {"_id": 0}):
            geprueft += 1
            alt = alte_regel(beleg, schwelle)
            neu = auftrag_frei_haus(beleg.get("items"), beleg.get("transport_calculation_data"),
                                    schwelle, bestaetigt=bestaetigt)
            if alt == neu:
                continue
            funde += 1
            zusatz = ""
            if sammlung == "order_confirmations":
                rechnungen = await db.invoices.find(
                    {"order_confirmation_id": beleg.get("id")}, {"_id": 0, "invoice_number": 1}
                ).to_list(20)
                if rechnungen:
                    zusatz = " RG " + ", ".join(r.get("invoice_number") or "?" for r in rechnungen)
            print(f"{sammlung:20} {beleg.get(nummer) or beleg.get('id')}  status={beleg.get('status')}"
                  f"  fracht={_fracht(beleg):.2f}  netto={beleg.get('subtotal')}"
                  f"  alt={'frei' if alt else 'berechnet'}  neu={'frei' if neu else 'berechnet'}{zusatz}")
        zahlen[sammlung] = (geprueft, funde)

    print()
    for sammlung, (geprueft, funde) in zahlen.items():
        print(f"{sammlung}: {geprueft} mit Fracht geprueft, {funde} entscheiden verschieden")
    client.close()
    return 1 if any(f for _, f in zahlen.values()) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
