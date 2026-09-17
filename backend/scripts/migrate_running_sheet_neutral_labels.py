"""Bestehende Laufzettel bekommen das Kennzeichen `neutral_labels`.

    python -m backend.scripts.migrate_running_sheet_neutral_labels [--apply]

Ohne `--apply` wird nur gezaehlt und nichts geschrieben.

**Warum das noetig ist.** Bis zum 2026-09-17 stand „neutrale Etiketten" als
**Text** im Feld `labels`, vorbelegt aus `customer.neutral_labels`. Seitdem
traegt der Laufzettel ein echtes Kennzeichen (CLAUDE.md 5.13). Ohne diesen Lauf
stuende bei jedem alten Laufzettel, dessen Text die Etiketten nennt, ein leeres
Kaestchen daneben — ein sichtbarer Widerspruch im selben Formular, und auf der
Bestellung fehlte der Hinweis an den Lieferanten.

**Abgeleitet wird aus dem Text, nicht aus dem Kunden.** Der Text ist das, was
damals tatsaechlich entschieden wurde; der Kunde kann seither umgestellt worden
sein. Ausserdem fuehrt `running_sheets` gar keine `customer_id`, eine
Zuordnung liefe nur ueber die Kundennummer und waere ein zweites Ratespiel.

**Idempotent**: angefasst werden nur Laufzettel, an denen das Feld fehlt. Ein
bewusst abgewaehltes Kennzeichen (`false`) bleibt deshalb abgewaehlt, auch wenn
im Text noch etwas anderes steht.
"""
import asyncio
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

#: Woran „neutrale Etiketten" im Freitext zu erkennen ist. Bewusst tolerant
#: (auch „neutrale etikett", „Neutral-Etiketten"), aber ohne Wildwuchs: der
#: Wortstamm muss vorkommen, sonst faengt die Regel Saetze, die das Gegenteil
#: sagen.
MUSTER = re.compile(r"neutral\w*[\s\-]*etikett", re.IGNORECASE)


async def lauf(apply: bool) -> int:
    url = os.environ.get("MONGO_URL")
    if not url:
        print("FEHLER: MONGO_URL ist nicht gesetzt.", file=sys.stderr)
        return 1
    db = AsyncIOMotorClient(url)[os.environ.get("DB_NAME", "business_central")]

    gesamt = angefasst = gesetzt = 0
    async for sheet in db.running_sheets.find({}, {"_id": 0, "id": 1, "labels": 1,
                                                   "neutral_labels": 1,
                                                   "quote_number": 1}):
        gesamt += 1
        if "neutral_labels" in sheet:
            continue          # schon gesetzt - nie ueberschreiben
        angefasst += 1
        treffer = bool(MUSTER.search(sheet.get("labels") or ""))
        if treffer:
            gesetzt += 1
        if apply:
            await db.running_sheets.update_one(
                {"id": sheet["id"]}, {"$set": {"neutral_labels": treffer}})
        elif treffer:
            print(f"  wuerde anhaken: {sheet.get('quote_number') or sheet['id']}"
                  f"  ({(sheet.get('labels') or '')[:60]})")

    print()
    print(f"Laufzettel gesamt      : {gesamt}")
    print(f"ohne Kennzeichen       : {angefasst}")
    print(f"davon neutrale Etiketten: {gesetzt}")
    if not apply:
        print()
        print("Trockenlauf - nichts geschrieben. Mit --apply ausfuehren.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(lauf("--apply" in sys.argv)))
