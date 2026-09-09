"""
One-off migration: E-Mail-Adressen an Belegen durch die Nutzer-ID ersetzen.

Context:
    An Belegen, Historien und Bewegungen stand die **E-Mail-Adresse** des
    Mitarbeiters statt seiner ID (AUDIT.md #35): in `audit_log[].user_email`,
    an `created_by`/`updated_by` der Bestellung, an der Eingangsrechnung
    (`uploaded_by`), an der automatischen Rechnung aus dem Warenausgang, im
    Statusverlauf der Fracht (`changed_by`) und an Musterbewegungen
    (`created_by_email`).

    Gebraucht wird davon nur, **wer** es war - dafuer genuegt die ID. Die
    Adresse ist zugleich Anmeldekennung und Kontaktkanal und lag damit
    verstreut ueber ein Dutzend Sammlungen: jede einzelne davon muesste ein
    Loeschbegehren (Art. 17) anfassen.

    Seit 2026-09-09 schreibt der Code die ID. Der Bestand bleibt auch ohne
    dieses Skript lesbar - `helpers/nutzer.anzeigename` gibt einen Wert, den
    es nicht als ID gibt, unveraendert zurueck. Dieses Skript raeumt ihn
    trotzdem auf; erst danach ist die Adresse wirklich nur noch an einer
    Stelle (`users`).

This migration:
    Ersetzt bekannte E-Mail-Adressen durch die zugehoerige Nutzer-ID:

    * `purchase_orders.created_by`, `.updated_by`
    * `purchase_orders.audit_log[].user_email` -> `user_id`
    * `order_confirmations.audit_log[].user_email` -> `user_id`
    * `incoming_invoices.uploaded_by`
    * `invoices.created_by`
    * `registered_freight.outgoing_status_history[].changed_by`
    * entfernt `sample_movements.created_by_email` und
      `packing_items.sample_request.requested_by_email` - dort steht die ID
      bereits daneben

    **Unbekannte Adressen bleiben stehen.** Ein Mitarbeiter, den es nicht mehr
    gibt, laesst sich nicht aufloesen; seine Adresse zu loeschen wuerde die
    Angabe „wer war das" ersatzlos vernichten. Sie werden am Ende aufgelistet,
    damit die Entscheidung beim Betreiber liegt.

    Idempotent: ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_nutzer_ids --dry-run
    python -m backend.scripts.migrate_nutzer_ids
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

#: ``(Sammlung, Feld)`` - einfache Felder auf oberster Ebene.
EINFACHE_FELDER = (
    ("purchase_orders", "created_by"),
    ("purchase_orders", "updated_by"),
    ("incoming_invoices", "uploaded_by"),
    ("invoices", "created_by"),
)

#: ``(Sammlung, Array-Feld, altes Feld, neues Feld)`` - eingebettete Verlaeufe.
#: Ist ``neues_feld`` gleich ``altes_feld``, wird der Wert nur ersetzt.
VERLAEUFE = (
    ("purchase_orders", "audit_log", "user_email", "user_id"),
    ("order_confirmations", "audit_log", "user_email", "user_id"),
    ("registered_freight", "outgoing_status_history", "changed_by", "changed_by"),
)

#: ``(Sammlung, Feldpfad)`` - Felder, die ersatzlos wegfallen, weil die ID
#: bereits daneben steht.
UEBERFLUESSIG = (
    ("sample_movements", "created_by_email"),
    ("packing_items", "sample_request.requested_by_email"),
)


def _ist_adresse(wert) -> bool:
    return isinstance(wert, str) and "@" in wert


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    if args.dry_run:
        print("Probelauf - es wird nichts geschrieben.\n")

    nutzer = await db.users.find({}, {"_id": 0, "id": 1, "email": 1}).to_list(5000)
    nach_adresse = {n["email"].lower(): n["id"] for n in nutzer if n.get("email")}
    print(f"{len(nach_adresse)} Zugaenge als Zuordnung geladen.\n")

    geaendert = 0
    unbekannt = set()

    # --- einfache Felder --------------------------------------------------
    for sammlung, feld in EINFACHE_FELDER:
        docs = await db[sammlung].find(
            {feld: {"$regex": "@"}}, {"_id": 0, "id": 1, feld: 1}).to_list(50000)
        for doc in docs:
            id_ = nach_adresse.get(str(doc[feld]).lower())
            if not id_:
                unbekannt.add(doc[feld])
                continue
            print(f"  {sammlung}.{feld}: {doc[feld]} -> {id_}")
            geaendert += 1
            if not args.dry_run:
                await db[sammlung].update_one({"id": doc["id"]}, {"$set": {feld: id_}})

    # --- eingebettete Verlaeufe ------------------------------------------
    for sammlung, array, alt, neu in VERLAEUFE:
        docs = await db[sammlung].find(
            {f"{array}.{alt}": {"$exists": True}},
            {"_id": 0, "id": 1, array: 1}).to_list(50000)
        for doc in docs:
            eintraege = doc.get(array) or []
            beruehrt = False
            for eintrag in eintraege:
                if not isinstance(eintrag, dict):
                    continue
                wert = eintrag.get(alt)
                if not _ist_adresse(wert):
                    continue
                id_ = nach_adresse.get(wert.lower())
                if not id_:
                    unbekannt.add(wert)
                    continue
                eintrag[neu] = id_
                if neu != alt:
                    eintrag.pop(alt, None)
                beruehrt = True
            if beruehrt:
                print(f"  {sammlung}.{array} in {doc['id']}")
                geaendert += 1
                if not args.dry_run:
                    await db[sammlung].update_one(
                        {"id": doc["id"]}, {"$set": {array: eintraege}})

    # --- ueberfluessige Felder -------------------------------------------
    for sammlung, pfad in UEBERFLUESSIG:
        treffer = await db[sammlung].count_documents({pfad: {"$exists": True}})
        if not treffer:
            continue
        print(f"  {sammlung}.{pfad}: {treffer} Dokumente, Feld faellt weg")
        geaendert += treffer
        if not args.dry_run:
            await db[sammlung].update_many(
                {pfad: {"$exists": True}}, {"$unset": {pfad: ""}})

    print()
    if not geaendert:
        print("Nirgends mehr eine Adresse an einem Beleg - nichts zu tun.")
    elif args.dry_run:
        print(f"{geaendert} Stellen waeren umgestellt worden.")
    else:
        print(f"{geaendert} Stellen umgestellt.")

    if unbekannt:
        print("\nNicht aufloesbar (kein Zugang mit dieser Adresse) - bleibt stehen:")
        for adresse in sorted(unbekannt):
            print(f"  {adresse}")
        print("Diese Angaben zu loeschen waere Sache des Betreibers: sie sind "
              "der einzige Hinweis darauf, wer gehandelt hat.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
