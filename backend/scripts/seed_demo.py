"""
Demodaten in eine leere Datenbank schreiben (`services/demo_seed`).

Context:
    Der Betreiber will einen vorfuehrbaren Bestand "einmal fuer das ganze
    Programm": Demo-Firma, vier Demo-Mitarbeiter, Kunden, Lieferanten,
    Produkte mit Templates, Lagerware und Vorgaenge ueber rund drei Monate.
    Alles entsteht ueber die echten Endpunkte (Nummernkreise, Summen,
    Pruefungen) und wird danach rueckdatiert. Nichts geht nach aussen: keine
    Mail, kein Make-Webhook.

This script:
    Ohne ``--apply`` ein **Probelauf**: zeigt, ob die Datenbank leer ist, als
    welcher Admin geschrieben wuerde, ob ``DEMO_PASSWORD`` taugt, und was
    entstuende. Er schreibt nichts.

    Mit ``--apply`` schreibt er - aber nur in eine Datenbank ohne
    Geschaeftsdaten (Kunden ausser dem Lager-Kunden, Lieferanten, Produkte,
    irgendein Beleg) und nur mit ``DEMO_PASSWORD`` (mindestens 12 Zeichen).
    Sonst bricht er ab, ohne etwas zu schreiben. Ein zweiter Lauf bricht
    ebenso ab - die Demo-Marke steht dann schon.

    Das Passwort steht nur in der Umgebung: nie als Argument (Prozessliste,
    Shell-History), nie in der Ausgabe. Alle vier Demo-Zugaenge bekommen es.

Running:
    # im Docker-Server-Stack (auf dem Dev-Stack ohne -f/--env-file)
    docker compose -f docker-compose.server.yml --env-file deploy/server.env \
        exec -e DEMO_PASSWORD backend python -m scripts.seed_demo
    docker compose -f docker-compose.server.yml --env-file deploy/server.env \
        exec -e DEMO_PASSWORD backend python -m scripts.seed_demo --apply

    ``-e DEMO_PASSWORD`` reicht die Variable aus der eigenen Shell durch
    (vorher ``read -rs DEMO_PASSWORD; export DEMO_PASSWORD``).

Exit codes:
    0 - Probelauf ohne Hindernis bzw. Demodaten angelegt
    1 - Datenbank nicht leer / kein Admin / Lauf gescheitert
    2 - DEMO_PASSWORD fehlt oder taugt nicht (nur mit --apply)
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Erlaubt den Aufruf als eigenstaendiges Skript
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)

from services.demo_seed import DemoAbbruch, SeedFehler, pruefen, seed_demo, stammdaten  # noqa: E402

PASSWORT_VARIABLE = "DEMO_PASSWORD"


def _ausgabe(text: str) -> None:
    print(text, flush=True)


def _passwort_aus_umgebung():
    wert = os.environ.get(PASSWORT_VARIABLE)
    return wert if wert else None


async def main() -> int:
    parser = argparse.ArgumentParser(description="Demodaten in eine leere Datenbank schreiben.")
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: Probelauf)")
    args = parser.parse_args()

    mongo_url = os.environ.get("MONGO_URL")
    if not mongo_url:
        print("FEHLER: MONGO_URL ist nicht gesetzt.", file=sys.stderr)
        return 1
    db_name = os.environ.get("DB_NAME", "business_central").strip()
    passwort = _passwort_aus_umgebung()

    client = AsyncIOMotorClient(mongo_url)
    db = client[db_name]
    try:
        befund = await pruefen(db, passwort=passwort, passwort_pflicht=True)
        _ausgabe(f"Datenbank: {db_name}")
        _ausgabe("Geschaeftsdaten: " + (", ".join(f"{n} {w}" for w, n in befund["daten"].items())
                                        or "keine - leer"))
        admin = befund["admin"]
        _ausgabe(f"Ausfuehrender Admin: {admin['email'] if admin else '-'}")
        _ausgabe(f"{PASSWORT_VARIABLE}: " + ("gesetzt" if passwort else "nicht gesetzt"))

        if not args.apply:
            _ausgabe("\nProbelauf - es wird nichts geschrieben. Entstehen wuerde:")
            for art, eintraege in stammdaten.plan().items():
                _ausgabe(f"  {art} ({len(eintraege)}):")
                for eintrag in eintraege:
                    _ausgabe(f"    - {eintrag}")
            _ausgabe("  Firmendaten: "
                     + ("Demo-Firma Muster Folien GmbH" if await stammdaten.firmendaten_fehlen(db)
                        else "vorhandene bleiben"))
            if befund["gruende"]:
                _ausgabe("\nEin --apply wuerde abbrechen:")
                for grund in befund["gruende"]:
                    _ausgabe(f"  - {grund}")
                return 1
            _ausgabe("\nBereit. Mit --apply schreiben.")
            return 0

        if befund["gruende"]:
            for grund in befund["gruende"]:
                print(f"ABBRUCH: {grund}", file=sys.stderr)
            print("Es wurde nichts geschrieben.", file=sys.stderr)
            nur_passwort = all(g.startswith(PASSWORT_VARIABLE) for g in befund["gruende"])
            return 2 if nur_passwort else 1

        try:
            ergebnis = await seed_demo(db, passwort=passwort, admin_id=admin["id"],
                                       ausgabe=_ausgabe)
        except DemoAbbruch as abbruch:
            for grund in abbruch.gruende:
                print(f"ABBRUCH: {grund}", file=sys.stderr)
            return 1
        except SeedFehler as fehler:
            # Mitten im Lauf: was bis hierher entstand, bleibt stehen (die
            # Marke steht auf "begonnen"). Aufraeumen ist Sache des DB-Resets.
            print(f"FEHLER: {fehler}", file=sys.stderr)
            print("Die Demodaten sind unvollstaendig. Vor einem neuen Lauf die "
                  "Datenbank zuruecksetzen (Einstellungen -> Datenbank).", file=sys.stderr)
            return 1
        _ausgabe("\nFertig:")
        for art, anzahl in ergebnis["mengen"].items():
            _ausgabe(f"  {art}: {anzahl}")
        _ausgabe(f"  Schritte im Zeitplan: {ergebnis['schritte']}, Aufrufe: {ergebnis['aufrufe']}")
        _ausgabe("Demo-Zugaenge (Passwort aus " + PASSWORT_VARIABLE + "):")
        for email, aktiv in ergebnis["zugaenge"].items():
            _ausgabe(f"  {email}" + ("" if aktiv else " (deaktiviert)"))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
