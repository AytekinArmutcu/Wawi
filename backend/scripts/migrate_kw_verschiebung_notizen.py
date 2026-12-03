"""
Migration: Vermerke der KW-Verschiebung aus ``notes`` nach ``internal_notes`` (2026-11-25).

Context:
    Der Wareneingang haengte bei einer KW-Verschiebung
    (`PUT /warehouse/incoming/shift-item`) eine Zeile an ``purchase_orders.notes``:

        [25.11.2026] Verschoben von KW 46/2026 nach KW 48/2026 - Grund

    ``notes`` steht auf dem Bestell-PDF und in der Bestell-Mail an den
    Lieferanten - samt Grund. Seit 2026-11-25 schreibt der Wareneingang die
    Zeile in ``internal_notes``. Dieses Skript verschiebt den Altbestand.

This migration:
    Verschoben werden **nur** Zeilen im exakten Format, das `warehouse.py`
    schrieb (:data:`VERMERK`): Datum in eckigen Klammern, „Verschoben von KW
    <alt>/<jahr> nach KW <neu>/<jahr>", optional „ - <Grund>". Die alte KW
    kann ``None`` sein (Bestellung ohne KW). Keine unscharfe Suche - lieber
    eine Zeile stehen lassen als fremden Text verschieben. Ein Grund ueber
    mehrere Zeilen verschiebt nur seine erste; der Rest bleibt in ``notes``
    und wird gemeldet.

    Der Rest von ``notes`` bleibt Zeile fuer Zeile unveraendert; bleibt nichts
    (oder nur Leerraum) uebrig, wird ``notes`` ``None``. Die Zeilen kommen ans
    Ende von ``internal_notes``, in ihrer Reihenfolge.

    Geschrieben wird nur, solange ``notes`` und ``internal_notes`` noch so
    stehen wie gelesen. Ein zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.migrate_kw_verschiebung_notizen
    docker exec wawi_backend python -m scripts.migrate_kw_verschiebung_notizen --apply
"""
import argparse
import asyncio
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

#: Genau das, was `routes/warehouse.py::shift_item_week` schrieb (seit dem
#: ersten Import unveraendert): ``[TT.MM.JJJJ] Verschoben von KW {alt}/{jahr}
#: nach KW {neu}/{jahr}`` und optional `` - {Grund}``.
VERMERK = re.compile(
    r"^\[\d{2}\.\d{2}\.\d{4}\] Verschoben von KW (?:\d+|None)/(?:\d+|None) "
    r"nach KW \d+/\d+(?: - .*)?$"
)


def zerlegen(notes: str) -> tuple[list[str], list[str]]:
    """``(vermerke, rest)`` - die Zeilen von ``notes``, getrennt."""
    vermerke, rest = [], []
    for zeile in notes.split("\n"):
        (vermerke if VERMERK.match(zeile) else rest).append(zeile)
    return vermerke, rest


async def verschieben(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """``{"bestellungen": [(nummer, [zeilen])], "zeilen": n, "uebersprungen": [...]}``.
    Auch vom Test benutzt."""
    bestellungen, uebersprungen = [], []
    docs = await db.purchase_orders.find(
        {"notes": {"$regex": "Verschoben von KW"}},
        {"_id": 0, "id": 1, "order_number": 1, "notes": 1, "internal_notes": 1},
    ).to_list(None)
    for doc in docs:
        notes = doc.get("notes")
        if not isinstance(notes, str):
            continue
        vermerke, rest = zerlegen(notes)
        name = doc.get("order_number") or doc.get("id")
        if not vermerke:
            # "Verschoben von KW" steht drin, aber nicht im Format - von Hand.
            uebersprungen.append(name)
            ausgabe(f"  ? {name}: Text mit 'Verschoben von KW' in anderem Format - bleibt stehen")
            continue
        rest_text = "\n".join(rest)
        neue_notes = rest_text if rest_text.strip() else None
        intern = doc.get("internal_notes")
        bisher = intern.rstrip() if isinstance(intern, str) else ""
        neue_intern = "\n".join([bisher, *vermerke]) if bisher else "\n".join(vermerke)

        # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
        ausgabe(f"  ~ {name}: {len(vermerke)} Zeile(n) notes -> internal_notes")
        for zeile in vermerke:
            ausgabe(f"      {zeile}")
        if anwenden:
            ergebnis = await db.purchase_orders.update_one(
                {"id": doc["id"], "notes": notes, "internal_notes": intern},
                {"$set": {"notes": neue_notes, "internal_notes": neue_intern}},
            )
            if not ergebnis.modified_count:
                ausgabe(f"  ! {name}: inzwischen geaendert - nicht geschrieben, bitte erneut laufen lassen")
                uebersprungen.append(name)
                continue
        bestellungen.append((name, vermerke))
    return {
        "bestellungen": bestellungen,
        "zeilen": sum(len(z) for _, z in bestellungen),
        "uebersprungen": uebersprungen,
    }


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
        ergebnis = await verschieben(db, anwenden=args.apply)
        if not ergebnis["bestellungen"] and not ergebnis["uebersprungen"]:
            print("Keine Bestellung traegt einen KW-Vermerk in den Notizen - nichts zu tun.")
            return
        print(f"\n{ergebnis['zeilen']} Zeile(n) in {len(ergebnis['bestellungen'])} Bestellung(en) "
              f"{'verschoben' if args.apply else 'zu verschieben'}.")
        if ergebnis["uebersprungen"]:
            print(f"{len(ergebnis['uebersprungen'])} Bestellung(en) mit '?' oder '!' bitte ansehen.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
