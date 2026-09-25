"""
Ordner sind privat - auch beim Zuordnen (AUDIT.md #30).

Ordner gehoeren ihrem Ersteller, sofern nicht ``is_public``. Listen, Umbenennen
und Loeschen halten sich daran (``_visible_folder_query``, 403 fuer Fremde).
Die **Zuordnung** eines Belegs tat es nicht: ``folder_id`` lief als gewoehnliches
Feld durch den PUT und wurde ungeprueft geschrieben.

Zwei Folgen:

* Wer eine fremde Ordner-ID kennt oder raet, legt seinen Beleg dort hinein.
  Der Ordner gehoert ihm nicht, er sieht ihn nicht - der Beleg verschwindet
  fuer ihn aus der Uebersicht, und beim Besitzer taucht er unerwartet auf.
* Umgekehrt liefert jede Belegliste ``folder_id`` fremder Privatordner mit;
  das Frontend zeigt dann ein leeres Auswahlfeld, weil es den Namen nicht
  aufloesen kann.

Dazu der zweite Teil: **Admins konnten fremde Ordner nicht verwalten.**
Verlaesst ein Mitarbeiter die Firma, bleiben seine privaten Ordner samt der
darin liegenden Belege liegen, und niemand kommt mehr heran.

**Die Verwaltung gibt es einmal** (seit 2026-09-25): :func:`ordner_routen`
haengt die vier Endpunkte je Ordnerart an den Fachrouter. Vorher standen sie
fuenfmal fast wortgleich in ``sales.py`` und ``purchase.py`` - 20 Endpunkte,
von denen jeder eigene Aenderung einzeln nachgezogen werden musste.

Bewusst **ohne** ``from __future__ import annotations``: FastAPI liest die
Typen der Endpunkt-Parameter zur Laufzeit, und die Modelle kommen hier als
Werte aus :class:`Ordnerart`, nicht als Namen im Modul.
"""
from dataclasses import dataclass
from typing import List

from fastapi import APIRouter, Depends, HTTPException

from models import User, UserRole

from ._state import get_db
from .auth import get_current_user


def sichtbare_ordner_query(current_user: User) -> dict:
    """Ordner, die dieser Nutzer sehen darf."""
    return {"$or": [{"is_public": True}, {"created_by": current_user.id}]}


async def assert_ordner_zuweisbar(db, sammlung: str, folder_id, current_user: User) -> None:
    """Darf dieser Nutzer einen Beleg in diesen Ordner legen?

    ``None`` heisst „aus dem Ordner nehmen" und ist immer erlaubt. Ein nicht
    sichtbarer Ordner ergibt **404**, nicht 403: fuer diesen Nutzer gibt es ihn
    nicht, und ein 403 wuerde bestaetigen, dass die ID existiert.
    """
    if not folder_id:
        return
    ordner = await db[sammlung].find_one(
        {"id": folder_id, **sichtbare_ordner_query(current_user)}, {"_id": 0, "id": 1})
    if not ordner:
        raise HTTPException(status_code=404, detail="Ordner nicht gefunden")


def assert_ordner_verwaltbar(ordner: dict, current_user: User) -> None:
    """Umbenennen und Loeschen: der Ersteller - **oder ein Admin**.

    Ohne den Admin-Fall bleiben die privaten Ordner eines ausgeschiedenen
    Mitarbeiters fuer immer liegen.
    """
    if ordner.get("created_by") == current_user.id:
        return
    if current_user.role == UserRole.ADMIN:
        return
    raise HTTPException(
        status_code=403, detail="Nur der Ersteller oder ein Admin kann diesen Ordner aendern")


@dataclass(frozen=True)
class Ordnerart:
    """Eine der fuenf Ordnerverwaltungen."""

    #: URL-Abschnitt, z. B. ``sales-folders``.
    pfad: str
    #: Einzahl fuer die Endpunkt-Namen (``create_sales_folder`` …) - sie sind
    #: die ``operationId`` in der API-Doku und bleiben wie vorher.
    einzahl: str
    #: Sammlung der Ordner.
    sammlung: str
    #: Sammlung der Belege, die ``folder_id`` tragen.
    belege: str
    modell: type
    anlegen: type
    aendern: type
    #: Tragen die Belege ``folder_name`` mit? Angebote nicht - dort bleibt es
    #: beim Loeschen wie vorher bei ``folder_id``.
    name_am_beleg: bool = True
    #: Liste neueste zuerst (nur die Bestellordner taten das schon immer);
    #: sonst in Anlagereihenfolge.
    neueste_zuerst: bool = False


def ordner_routen(router: APIRouter, art: Ordnerart) -> None:
    """Anlegen, auflisten, aendern, loeschen - fuer eine Ordnerart.

    Die Endpunkte haengen am **Fachrouter**, damit dessen Modul-Waechter
    (CLAUDE.md 5.8) sie weiter schuetzt: POST = anlegen, PUT = bearbeiten,
    DELETE = loeschen, GET = lesen. Verhalten und Antworten sind die der fuenf
    frueheren Bloecke; ``tests/test_ordner_verwaltung.py`` haelt sie fest.
    """
    Modell, Anlegen, Aendern = art.modell, art.anlegen, art.aendern

    async def anlegen(folder_data: Anlegen, current_user: User = Depends(get_current_user)):
        ordner = Modell(**folder_data.dict(), created_by=current_user.id)
        await get_db()[art.sammlung].insert_one(ordner.dict())
        return ordner

    async def auflisten(current_user: User = Depends(get_current_user)):
        abfrage = get_db()[art.sammlung].find(sichtbare_ordner_query(current_user), {"_id": 0})
        if art.neueste_zuerst:
            abfrage = abfrage.sort("created_at", -1)
        return [Modell(**ordner) for ordner in await abfrage.to_list(1000)]

    async def verwaltbarer(folder_id: str, current_user: User) -> dict:
        ordner = await get_db()[art.sammlung].find_one({"id": folder_id})
        if not ordner:
            raise HTTPException(status_code=404, detail="Folder not found")
        assert_ordner_verwaltbar(ordner, current_user)
        return ordner

    async def aendern(folder_id: str, data: Aendern, current_user: User = Depends(get_current_user)):
        db = get_db()
        await verwaltbarer(folder_id, current_user)
        aenderungen = {k: v for k, v in data.dict().items() if v is not None}
        if aenderungen:
            await db[art.sammlung].update_one({"id": folder_id}, {"$set": aenderungen})
        return Modell(**await db[art.sammlung].find_one({"id": folder_id}, {"_id": 0}))

    async def loeschen(folder_id: str, current_user: User = Depends(get_current_user)):
        db = get_db()
        await verwaltbarer(folder_id, current_user)
        # Erst die Belege aus dem Ordner nehmen, dann den Ordner loeschen - ein
        # Beleg mit einer Ordner-ID ins Leere waere in keiner Ansicht mehr.
        leeren = {"folder_id": None, **({"folder_name": None} if art.name_am_beleg else {})}
        await db[art.belege].update_many({"folder_id": folder_id}, {"$set": leeren})
        await db[art.sammlung].delete_one({"id": folder_id})
        return {"message": "Folder deleted successfully"}

    anlegen.__doc__ = f"Ordner anlegen ({art.pfad})."
    auflisten.__doc__ = f"Sichtbare Ordner ({art.pfad}): eigene und oeffentliche."
    aendern.__doc__ = f"Ordner umbenennen oder freigeben ({art.pfad}): Ersteller oder Admin."
    loeschen.__doc__ = f"Ordner loeschen ({art.pfad}): Ersteller oder Admin."

    einzeln = f"/{art.pfad}/{{folder_id}}"
    router.add_api_route(f"/{art.pfad}", anlegen, methods=["POST"], response_model=Modell,
                         name=f"create_{art.einzahl}")
    router.add_api_route(f"/{art.pfad}", auflisten, methods=["GET"], response_model=List[Modell],
                         name=f"get_{art.einzahl}s")
    router.add_api_route(einzeln, aendern, methods=["PUT"], response_model=Modell,
                         name=f"update_{art.einzahl}")
    router.add_api_route(einzeln, loeschen, methods=["DELETE"], name=f"delete_{art.einzahl}")
