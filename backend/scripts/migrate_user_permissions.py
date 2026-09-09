"""
Rechte bestehender Mitarbeiter an die neue Durchsetzung anpassen.

Context:
    Seit 2026-09-09 wertet das Backend die `can_*`-Flags wirklich aus
    (AUDIT.md #3). Vorher waren sie Dekoration: **kein einziger Endpunkt** hat
    sie gelesen, jeder angemeldete Mitarbeiter konnte alles.

    Das ist genau die Falle dieser Umstellung. Die Registrierung vergab als
    Vorgabe nur die `can_view_*`-Flags; `can_create_*`, `can_edit_*` und
    `can_delete_*` stehen bei praktisch jedem bestehenden Mitarbeiter auf
    `false`. Ohne diesen Lauf waeren am Tag der Umstellung alle Mitarbeiter
    schlagartig Nur-Lese-Nutzer -- niemand koennte mehr ein Angebot anlegen
    oder eine Rechnung schreiben.

    Dieses Skript stellt deshalb den **bisherigen tatsaechlichen Zustand** her,
    statt zu raten: wer ein Modul sehen darf, darf darin auch arbeiten. Genau
    so war es bis heute, nur eben ungeprueft. Das Einschraenken ist danach eine
    kaufmaennische Entscheidung und gehoert in die Oberflaeche
    (Einstellungen -> Mitarbeiter), nicht in ein Migrationsskript.

This migration:
    1) Mitarbeiter **ohne** Rechteobjekt bekommen alle Flags -- sie konnten
       bisher alles, und `user_has_permission` liesse sie sonst nur noch lesen.
    2) Mitarbeiter **mit** Rechteobjekt behalten ihre `can_view_*`-Flags
       unveraendert; je sichtbarem Modul werden create/edit/delete gesetzt.
       Ein Modul, das jemand nicht sehen darf, bleibt komplett gesperrt.
    3) Administratoren bleiben unberuehrt -- sie duerfen ohnehin alles.

    Idempotent: ein zweiter Lauf meldet "nichts zu tun".

Running:
    python -m backend.scripts.migrate_user_permissions              # nur anzeigen
    python -m backend.scripts.migrate_user_permissions --apply      # schreiben

    # im Docker-Server-Stack (dort heisst der Modulpfad `scripts.…`)
    docker compose -f docker-compose.server.yml --env-file deploy/server.env \\
        exec backend python -m scripts.migrate_user_permissions --apply
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Erlaubt den Aufruf als eigenstaendiges Skript
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from models import UserPermissions, UserRole  # noqa: E402
from routes.helpers.permissions import MODULE_ACTIONS  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ.get("DB_NAME", "business_central")

ALLE_FLAGS = list(UserPermissions.model_fields)


def zielrechte(vorhanden: dict | None) -> dict:
    """Die Rechte, die den bisherigen tatsaechlichen Zugriff abbilden."""
    if not vorhanden:
        # Bisher ohne Einschraenkung unterwegs -> alles.
        return {flag: True for flag in ALLE_FLAGS}

    ziel = {flag: bool(vorhanden.get(flag, False)) for flag in ALLE_FLAGS}
    for modul, aktionen in MODULE_ACTIONS.items():
        if not ziel.get("can_view_" + modul, False):
            continue  # Modul nicht sichtbar -> bleibt zu
        for aktion in aktionen:
            ziel["can_" + aktion + "_" + modul] = True
    return ziel


def beschreibe(alt: dict | None, neu: dict) -> list[str]:
    alt = alt or {}
    return sorted(f for f in ALLE_FLAGS if bool(alt.get(f, False)) != neu[f])


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Aenderungen schreiben (ohne diesen Schalter nur anzeigen)")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    try:
        users = await db.users.find({}, {"_id": 0}).to_list(1000)
        if not users:
            print("Keine Nutzer gefunden.")
            return

        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Mit --apply anwenden.\n")

        geaendert = 0
        for user in users:
            kennung = user.get("email", user.get("id", "?"))
            if user.get("role") == UserRole.ADMIN.value:
                print(f"  [Admin]        {kennung} - unveraendert (darf ohnehin alles)")
                continue

            alt = user.get("permissions")
            neu = zielrechte(alt)
            diff = beschreibe(alt, neu)
            if not diff:
                print(f"  [unveraendert] {kennung}")
                continue

            geaendert += 1
            herkunft = "ohne Rechteobjekt" if not alt else f"{len(diff)} Flags"
            print(f"  [anpassen]     {kennung} ({herkunft})")
            for flag in diff:
                print(f"                   + {flag}")

            if args.apply:
                await db.users.update_one({"id": user["id"]}, {"$set": {"permissions": neu}})

        print()
        if geaendert == 0:
            print("Nichts zu tun.")
        elif args.apply:
            print(f"{geaendert} Mitarbeiter angepasst.")
            print("Die Rechte entsprechen jetzt dem bisherigen tatsaechlichen Zugriff.")
            print("Einschraenken nach Bedarf unter Einstellungen -> Mitarbeiter.")
        else:
            print(f"{geaendert} Mitarbeiter waeren betroffen. Mit --apply anwenden.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
