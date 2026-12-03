"""
Migration: Datumsfelder der Rechnungen als echtes Datum (2026-11-10, CLAUDE.md 5.10).

Context:
    Die **automatische Rechnung beim Warenausgang**
    (`warehouse._auto_create_outgoing_invoice`) schrieb `invoice_date`,
    `due_date` und `updated_at` als ISO-**Text**; `PUT /invoices/{id}` liess
    ein Datum aus dem Rumpf (etwa `ordered_date` als "JJJJ-MM-TT") ebenfalls
    als Text stehen. Alle anderen Erzeuger schreiben ein datetime.

    Mahnwesen (Arbeitsliste, Zusammenfassung, Mahnlauf) und die
    Dashboard-Kachel filtern `due_date` per `$lt` gegen ein datetime. MongoDB
    vergleicht Text nie mit einem Datum: **keine** automatische Rechnung tauchte
    je dort auf, auch nicht ueberfaellig. Seit 2026-11-10 schreiben beide Wege
    ein datetime; dieses Skript raeumt den Altbestand auf.

This migration:
    Wandelt in `invoices` Text in `invoice_date`, `due_date`, `updated_at`
    und `ordered_date` in ein datetime (UTC) um. Ein reines Datum
    ("2026-10-01") wird 00:00 UTC, eine Zeit ohne Zone gilt als UTC, eine mit
    Zone wird nach UTC umgerechnet. Geschrieben wird je Feld und nur, solange
    der Wert noch derselbe Text ist. Nicht lesbare Werte bleiben stehen und
    werden gemeldet. Ein zweiter Lauf meldet "nichts zu tun".

    **Folge:** Rechnungen, deren Faelligkeit bisher Text war und die
    versendet bzw. ueberfaellig und faellig sind, erscheinen danach zum ersten
    Mal im Mahnwesen und in der Dashboard-Kachel. Das Protokoll nennt sie am
    Ende mit Nummer - auch im Probelauf.

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.migrate_rechnungsdaten
    docker exec wawi_backend python -m scripts.migrate_rechnungsdaten --apply

Exit-Code: 0, auch bei "nichts zu tun"; 1, wenn unlesbare Werte stehen
bleiben (von Hand pruefen).
"""
import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

#: Die Datumsfelder der Rechnung, die als Text vorkommen koennen.
FELDER = ("invoice_date", "due_date", "updated_at", "ordered_date")

#: Wie `routes/invoices._ueberfaellig_filter`: nur diese Status werden gemahnt.
MAHNBARE_STATUS = ("sent", "overdue")


def als_datum(wert):
    """ISO-Text -> datetime in UTC (reines Datum = 00:00 UTC, ohne Zone gilt
    UTC). ``None``, wenn es kein ISO-Datum ist."""
    if not isinstance(wert, str) or not wert.strip():
        return None
    try:
        datum = datetime.fromisoformat(wert.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (datum.replace(tzinfo=timezone.utc) if datum.tzinfo is None
            else datum.astimezone(timezone.utc))


def im_mahnwesen(doc: dict, jetzt: datetime) -> bool:
    """Steht die Rechnung (im Stand nach der Umstellung) im Mahnwesen?

    Dieselbe Regel wie `routes/invoices._ueberfaellig_filter`: Status
    ``sent``/``overdue``, kein Storno-Beleg, faellig vor jetzt. Hier in Python,
    weil der Probelauf nichts schreibt, also auch nichts abfragen kann; der
    Test haelt beide gegeneinander.
    """
    faellig = doc.get("due_date")
    if not isinstance(faellig, datetime):
        return False
    if faellig.tzinfo is None:
        faellig = faellig.replace(tzinfo=timezone.utc)
    return (doc.get("status") in MAHNBARE_STATUS and doc.get("is_storno") is not True
            and faellig < jetzt)


async def _kandidaten(db, nur: dict | None) -> list:
    """Rechnungen mit mindestens einem Datumsfeld als Text."""
    filter_ = {"$or": [{feld: {"$type": "string"}} for feld in FELDER]}
    if nur:
        filter_ = {"$and": [filter_, nur]}
    projektion = {"_id": 0, "id": 1, "invoice_number": 1, "status": 1, "is_storno": 1,
                  **{feld: 1 for feld in FELDER}}
    return await db.invoices.find(filter_, projektion).to_list(None)


async def umstellen(db, *, anwenden: bool = False, ausgabe=print,
                    nur: dict | None = None) -> dict:
    """Stellt um (mit ``anwenden``) oder zeigt nur an. Auch vom Test benutzt.

    ``nur`` ist ein zusaetzlicher Filter (Tests: genau die eigene Rechnung).

    Ergebnis: ``felder`` (umgestellte bzw. umzustellende Felder),
    ``rechnungen`` (Nummern), ``unlesbar`` (``[{nummer, id, feld, wert}]``),
    ``uebersprungen`` (Felder, die sich zwischen Lesen und Schreiben
    geaendert haben), ``sichtbar`` (Nummern der Rechnungen, die durch die
    Umstellung ihrer Faelligkeit ins Mahnwesen kommen).
    """
    jetzt = datetime.now(timezone.utc)
    ergebnis = {"felder": 0, "rechnungen": [], "unlesbar": [], "uebersprungen": 0,
                "sichtbar": []}
    for doc in await _kandidaten(db, nur):
        nummer = doc.get("invoice_number") or doc.get("id")
        if not doc.get("id"):
            ergebnis["unlesbar"].append({"nummer": nummer, "id": None, "feld": "id",
                                         "wert": None})
            ausgabe(f"  ! Rechnung ohne id, unveraendert gelassen: {nummer}")
            continue
        nachher = dict(doc)
        geaendert = []
        for feld in FELDER:
            alt = doc.get(feld)
            if not isinstance(alt, str):
                continue
            neu = als_datum(alt)
            if neu is None:
                ergebnis["unlesbar"].append({"nummer": nummer, "id": doc["id"],
                                             "feld": feld, "wert": alt})
                ausgabe(f"  ! {nummer} {feld}: unlesbar, unveraendert gelassen: {alt!r}")
                continue
            if anwenden:
                treffer = await db.invoices.update_one(
                    {"id": doc["id"], feld: alt}, {"$set": {feld: neu}})
                if treffer.modified_count != 1:
                    ergebnis["uebersprungen"] += 1
                    ausgabe(f"  ? {nummer} {feld}: inzwischen geaendert, uebersprungen")
                    continue
            # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in
            # cp1252 (wie migrate_beleg_dates).
            ausgabe(f"  ~ {nummer} {feld}: {alt} -> {neu.isoformat()}")
            nachher[feld] = neu
            geaendert.append(feld)
        if not geaendert:
            continue
        ergebnis["felder"] += len(geaendert)
        ergebnis["rechnungen"].append(nummer)
        # Neu im Mahnwesen ist nur, wessen Faelligkeit eben Text war: eine
        # Rechnung, bei der nur `updated_at` Text war, stand schon dort.
        if "due_date" in geaendert and im_mahnwesen(nachher, jetzt):
            ergebnis["sichtbar"].append(nummer)
    return ergebnis


async def main() -> int:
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
        ergebnis = await umstellen(db, anwenden=args.apply)
        if not ergebnis["felder"] and not ergebnis["unlesbar"]:
            print("Alle Rechnungen fuehren ihre Daten bereits als Datum - nichts zu tun.")
            return 0
        print(f"\n{ergebnis['felder']} Feld(er) in {len(ergebnis['rechnungen'])} "
              f"Rechnung(en) {'umgestellt' if args.apply else 'umzustellen'}.")
        if ergebnis["uebersprungen"]:
            print(f"{ergebnis['uebersprungen']} Feld(er) zwischendurch geaendert und "
                  "uebersprungen - erneut laufen lassen.")
        sichtbar = ergebnis["sichtbar"]
        if sichtbar:
            print(f"\n{len(sichtbar)} Rechnung(en) "
                  f"{'erscheinen jetzt' if args.apply else 'erscheinen danach'} zum ersten "
                  "Mal im Mahnwesen (versendet bzw. ueberfaellig, kein Storno, faellig):")
            for nummer in sichtbar:
                print(f"  - {nummer}")
        else:
            print("Keine davon kommt neu ins Mahnwesen.")
        if ergebnis["unlesbar"]:
            print(f"\n{len(ergebnis['unlesbar'])} unlesbare(r) Wert(e) stehen geblieben - "
                  "bitte von Hand pruefen.")
            return 1
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
