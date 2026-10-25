"""Der Bearbeiter eines Belegs - der Zugang, der ihn angelegt hat.

Angebot (CLAUDE.md 5.5i), Bestellung (5.5g) und Rechnung (5.6f) zeigen rechts
neben der Anschrift denselben Kopfblock: Bearbeiter, Nummer, Datum, Telefon,
Fax und E-Mail. Hier wird der Zugang nur geladen; den Kopf mit dem Rueckfall
auf die Firmendaten baut der Renderer (`services/templates/kopfblock.kopfwerte`)
und escaped dort - `services/` darf nicht auf `routes/` zeigen.
"""
from __future__ import annotations

#: Die Felder des Zugangs, die ein Beleg zeigt: Name (Bearbeiter, beim Angebot
#: auch die Unterschrift), Durchwahl, E-Mail, Funktion.
BEARBEITER_FELDER = {"_id": 0, "first_name": 1, "last_name": 1, "email": 1, "phone": 1,
                     "job_title": 1, "geloescht_am": 1}


async def bearbeiter_des_belegs(db, angelegt_von) -> dict | None:
    """Der Zugang hinter ``created_by`` eines Belegs.

    Ueber die ID; Altbestand traegt mitunter noch die E-Mail-Adresse
    (CLAUDE.md 5.11) - dieselbe Aufloesung wie die Unterschrift im Mahnbrief.
    Ein pseudonymisierter Zugang (CLAUDE.md 5.12a) zaehlt nicht: "Geloeschter
    Nutzer" und seine Ersatzadresse gehoeren auf keinen Beleg, dort stehen dann
    die Firmendaten. Ohne Treffer (auch ``"system"``) ``None``.
    """
    if not angelegt_von or not isinstance(angelegt_von, str):
        return None
    zugang = (await db.users.find_one({"id": angelegt_von}, BEARBEITER_FELDER)
              or await db.users.find_one({"email": angelegt_von}, BEARBEITER_FELDER))
    if not zugang or zugang.get("geloescht_am"):
        return None
    return zugang
