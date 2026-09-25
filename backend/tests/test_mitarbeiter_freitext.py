"""
Das Loeschen eines Mitarbeiters erfasst auch seinen Namen im Freitext.

Lager und Logistik schreiben bei Abspalten, Auslagern, Zugangsbuchung,
Korrektur, Muster und „Zurueck in Pickliste" eine Zeile in die Lagernotiz der
Position: „… durch Max Mustermann" (`nutzer.label`, CLAUDE.md 5.11 - im
Freitext gehoert der Name hin). Bis 2026-09-25 blieb dieser Name nach der
Pseudonymisierung stehen; die Loeschung ersetzte nur IDs und Adressen.

Jetzt ersetzt `loeschen.namen_im_freitext` „durch <Name>" (und „durch
<Adresse>", die `label` ohne Namen schreibt) durch „durch Geloeschter
Nutzer" - mit Wortgrenze, damit ein laengerer fremder Name nicht getroffen
wird.
"""
import ast
import asyncio
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")


@pytest.fixture
def wegwerf():
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    name = "wawi_freitext_test_" + uuid.uuid4().hex[:8]
    schleife = asyncio.new_event_loop()
    client = AsyncIOMotorClient(MONGO_URL, io_loop=schleife)
    try:
        yield schleife, client[name]
    finally:
        schleife.run_until_complete(client.drop_database(name))
        client.close()
        schleife.close()


NOTIZEN = {
    "p1": "[01.09.2026 10:00 UTC] 500 Stk. aus Position (Best-Nr B-1) als Lager "
          "abgespalten durch Max Muster · Notiz: Rest\n"
          "[02.09.2026 11:00 UTC] Zurück in Pickliste aus „Fertig\" durch Max Muster",
    "p2": "[03.09.2026 09:00 UTC] Bestand korrigiert: 10 → 8 Stk. durch Max Mustermann",
    "p3": "[04.09.2026 08:00 UTC] Zugang: 5 Stk. manuell eingebucht durch max@firma.example",
    "p4": "Kunde Max Muster hat angerufen",
}


def test_der_name_verschwindet_nur_dort_wo_er_gemeint_ist(wegwerf):
    from routes.helpers import loeschen

    schleife, db = wegwerf
    user = {"id": "u-max", "first_name": "Max", "last_name": "Muster",
            "email": "max@firma.example"}
    schleife.run_until_complete(db.users.insert_many([
        dict(user), {"id": "u-andere", "first_name": "Max", "last_name": "Mustermann",
                     "email": "mm@firma.example"}]))
    schleife.run_until_complete(db.packing_items.insert_many(
        [{"id": k, "warehouse_notes": v} for k, v in NOTIZEN.items()]))

    ergebnis = schleife.run_until_complete(loeschen.loesche_mitarbeiter(db, dict(user)))
    assert ergebnis["bereinigt"].get("packing_items") == 2, ergebnis

    notizen = {d["id"]: d["warehouse_notes"] for d in schleife.run_until_complete(
        db.packing_items.find({}, {"_id": 0}).to_list(10))}
    assert notizen["p1"] == NOTIZEN["p1"].replace("durch Max Muster", "durch Geloeschter Nutzer")
    assert "Max Muster" not in notizen["p1"]
    assert notizen["p2"] == NOTIZEN["p2"], "ein anderer Mitarbeiter mit laengerem Namen wurde getroffen"
    assert notizen["p3"].endswith("durch Geloeschter Nutzer")
    assert notizen["p4"] == NOTIZEN["p4"], "nur „durch <Name>\" ist gemeint, nicht jede Erwaehnung"

    # Ein zweiter Lauf findet nichts mehr.
    assert schleife.run_until_complete(loeschen.namen_im_freitext(db, user)) == {}


def test_ohne_namen_und_adresse_passiert_nichts(wegwerf):
    from routes.helpers import loeschen

    schleife, db = wegwerf
    assert schleife.run_until_complete(loeschen.namen_im_freitext(db, {"id": "x"})) == {}


def _funktionen_mit_namen_im_freitext():
    """Jede Funktion unter routes/services, die „durch {…}" in einen Text schreibt."""
    gefunden = []
    for datei in list((BACKEND / "routes").rglob("*.py")) + list((BACKEND / "services").rglob("*.py")):
        if datei.name == "loeschen.py":  # dort wird ersetzt, nicht geschrieben
            continue
        quelle = datei.read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        for knoten in ast.walk(baum):
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                text = ast.get_source_segment(quelle, knoten) or ""
                if re.search(r"durch \{", text):
                    gefunden.append((datei.name, knoten.name, text))
    return gefunden


def test_jeder_freitext_mit_namen_ist_erfasst():
    from routes.helpers import loeschen

    felder = {feld for _sammlung, feld in loeschen.FREITEXT_MIT_NAMEN}
    stellen = _funktionen_mit_namen_im_freitext()
    assert len(stellen) >= 7, "der Sucher findet die bekannten Stellen nicht mehr"
    offen = [f"{datei}:{name}" for datei, name, text in stellen
             if not any(feld in text for feld in felder)
             and "append_warehouse_note" not in text]
    assert not offen, ("Name im Freitext eines Feldes, das loeschen.FREITEXT_MIT_NAMEN "
                       "nicht kennt: " + ", ".join(offen))
