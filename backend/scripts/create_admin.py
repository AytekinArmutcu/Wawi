"""
Den ersten Admin anlegen.

Context:
    `POST /api/auth/register` ist seit 2026-09-09 Admins vorbehalten
    (AUDIT.md #1). Vorher konnte sich jeder selbst registrieren und dabei
    `role: "admin"` mitgeben - auf einem Server unter oeffentlicher Domain war
    das der kuerzeste Weg zu Vollzugriff.

    Damit gibt es aber ein Henne-Ei-Problem: eine frische Datenbank hat keinen
    Admin, und ohne Admin legt die API keinen an. Dieses Skript ist der einzige
    Weg hinein. Es laeuft auf dem Server neben der Anwendung, nicht ueber HTTP.

    Alle weiteren Mitarbeiter legt danach ein Admin in der Oberflaeche an:
    Einstellungen -> Mitarbeiter.

This script:
    Legt genau dann einen Admin an, wenn es noch **keinen** gibt. Existiert
    bereits einer, bricht es ab und aendert nichts - insbesondere setzt es
    kein Passwort zurueck, sonst waere es eine Hintertuer.

Running:
    # interaktiv (Passwort wird abgefragt, landet nicht in der History)
    python -m backend.scripts.create_admin --email chef@firma.de

    # nicht-interaktiv
    ADMIN_EMAIL=chef@firma.de ADMIN_PASSWORD='...' python -m backend.scripts.create_admin

    # im Docker-Server-Stack
    docker compose -f docker-compose.server.yml --env-file deploy/server.env \
        exec backend python -m scripts.create_admin --email chef@firma.de
"""
import argparse
import asyncio
import getpass
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Erlaubt den Aufruf als eigenstaendiges Skript
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from models import UserPermissions, UserRole  # noqa: E402
from routes.auth import MIN_PASSWORD_LENGTH  # noqa: E402  (eine Regel, eine Stelle)
from routes.helpers.auth import hash_password  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ.get("DB_NAME", "business_central")


def _read_password() -> str:
    """Passwort aus der Umgebung oder interaktiv - nie als Kommandozeilenargument.

    Argumente stehen in der Prozessliste und in der Shell-History; beides liest
    auf einem Server auch, wer die Datenbank nicht anfassen darf.
    """
    from_env = os.environ.get("ADMIN_PASSWORD")
    if from_env:
        return from_env

    if not sys.stdin.isatty():
        print("FEHLER: ADMIN_PASSWORD ist nicht gesetzt und es gibt kein Terminal "
              "fuer die Abfrage.", file=sys.stderr)
        sys.exit(2)

    first = getpass.getpass("Passwort fuer den neuen Admin: ")
    second = getpass.getpass("Passwort wiederholen: ")
    if first != second:
        print("FEHLER: Die Passwoerter stimmen nicht ueberein.", file=sys.stderr)
        sys.exit(2)
    return first


async def main() -> None:
    parser = argparse.ArgumentParser(description="Legt den ersten Admin an (nur wenn keiner existiert).")
    parser.add_argument("--email", default=os.environ.get("ADMIN_EMAIL"),
                        help="E-Mail des Admins (oder Umgebungsvariable ADMIN_EMAIL)")
    parser.add_argument("--first-name", default="", help="Vorname, optional")
    parser.add_argument("--last-name", default="", help="Nachname, optional")
    args = parser.parse_args()

    if not args.email:
        print("FEHLER: --email fehlt (oder ADMIN_EMAIL setzen).", file=sys.stderr)
        sys.exit(2)

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    try:
        existing_admin = await db.users.find_one({"role": UserRole.ADMIN.value}, {"_id": 0, "email": 1})
        if existing_admin:
            print(f"Es gibt bereits einen Admin ({existing_admin.get('email')}) - nichts zu tun.")
            print("Weitere Mitarbeiter legt ein Admin unter Einstellungen -> Mitarbeiter an.")
            return

        # Ohne Gross-/Kleinschreibung, wie der Index `user_email` (AUDIT.md #101).
        if await db.users.find_one({"email": args.email},
                                   collation={"locale": "en", "strength": 2}):
            # Ein Mitarbeiter mit dieser Adresse existiert, ist aber kein Admin.
            # Hochstufen waere eine Rechteausweitung am Vier-Augen-Prinzip vorbei.
            print(f"FEHLER: '{args.email}' existiert bereits als Nicht-Admin. "
                  "Bitte eine andere Adresse waehlen.", file=sys.stderr)
            sys.exit(1)

        password = _read_password()
        if len(password) < MIN_PASSWORD_LENGTH:
            print(f"FEHLER: Passwort muss mindestens {MIN_PASSWORD_LENGTH} Zeichen haben.", file=sys.stderr)
            sys.exit(2)

        # Ein Admin bekommt alle Rechte. Die Flags werden serverseitig zwar noch
        # nicht ausgewertet (AUDIT.md #3), aber die Oberflaeche liest sie, und
        # ein leeres Rechteobjekt saehe dort nach "darf nichts" aus.
        permissions = UserPermissions(**{name: True for name in UserPermissions.model_fields})

        user_doc = {
            "id": str(uuid.uuid4()),
            "email": args.email,
            "role": UserRole.ADMIN.value,
            "first_name": args.first_name or None,
            "last_name": args.last_name or None,
            "permissions": permissions.model_dump(),
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
            "password_hash": hash_password(password),
        }
        await db.users.insert_one(user_doc)
        print(f"Admin '{args.email}' angelegt. Jetzt anmelden und das Passwort im "
              "Passwortmanager hinterlegen.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
