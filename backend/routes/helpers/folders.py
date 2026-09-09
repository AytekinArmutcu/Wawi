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
"""
from __future__ import annotations

from fastapi import HTTPException

from models import User, UserRole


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
