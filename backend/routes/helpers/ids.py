"""
IDs aus einem ``dict``-Rumpf sind Text, kein Suchausdruck (AUDIT.md #26).

Ueber 30 Endpunkte nehmen ihren Rumpf als rohes ``dict`` entgegen. Eine ID
daraus ging ungeprueft in die Query::

    order = await db.purchase_orders.find_one({"id": data["order_id"]})

MongoDB nimmt an dieser Stelle nicht nur eine Zeichenkette, sondern auch einen
**Operator**. ``{"order_id": {"$gt": ""}}`` trifft damit die erste beliebige
Bestellung, ``{"$ne": null}`` ebenso.

Der unmittelbare Schaden ist ueberschaubar - Beleg-IDs sind im System ohnehin
lesbar. Zwei Dinge machen es trotzdem zu einem Fehler:

* Die **Wirkung** ist nicht harmlos: an diesen Stellen haengen Ist-Mengen, das
  Verschieben von Lieferwochen und das Anlegen von Nachbestellungen. Wer
  irgendeinen Beleg treffen will statt eines bestimmten, kann das.
* Ein spaeterer Filter nach Zustaendigkeit oder Mandant waere damit umgehbar:
  der Operator sucht sich sein Dokument, bevor die Bedingung greift.

**Warum nicht auf UUID pruefen.** Der Vorschlag im Befund geht weiter und
verlangt das UUID-Format. Nicht alle IDs im System sind UUIDs - Artikel- und
Positions-IDs aus Altbestand und Tests sehen anders aus, und der
Produktionsplan setzt seine Eintrags-IDs aus mehreren Teilen zusammen
(``{po_id}::{supplier_id}::{kw}``). Eine Formatpruefung wuerde also gueltige
Aufrufe abweisen, ohne mehr zu schuetzen: **den Angriff schliesst allein die
Forderung „es muss eine Zeichenkette sein".**
"""
from __future__ import annotations

from fastapi import HTTPException

#: Laenger ist keine ID. Begrenzt nebenbei, was ueberhaupt in eine Query geht.
MAX_ID_LAENGE = 200


def as_id(wert, feld: str = "id") -> str:
    """Eine ID aus einem Anfragerumpf - garantiert eine nicht-leere Zeichenkette.

    Ein ``dict`` (also ein Mongo-Operator), eine Liste, eine Zahl oder ``None``
    ergeben einen 422 statt einer Suche mit unerwartetem Treffer.
    """
    if isinstance(wert, str):
        sauber = wert.strip()
        if sauber and len(sauber) <= MAX_ID_LAENGE:
            return sauber

    raise HTTPException(
        status_code=422,
        detail=f"{feld}: erwartet wird eine ID als Zeichenkette",
    )


def optional_id(wert, feld: str = "id"):
    """Wie :func:`as_id`, aber ``None`` und ``""`` bleiben erlaubt.

    Fuer Felder, die ein Endpunkt bewusst weglassen laesst - dort ist „nicht
    angegeben" eine gueltige Aussage, „ein Operator" nicht.
    """
    if wert is None or wert == "":
        return None
    return as_id(wert, feld)


#: Hoechstzahl IDs in einer Liste aus dem Rumpf. Die Aufrufer laden danach
#: mit `to_list(1000)` - mehr waere ohnehin abgeschnitten.
MAX_IDS = 1000


def as_ids(werte, feld: str = "ids") -> list:
    """Eine Liste von IDs aus einem Anfragerumpf (AUDIT.md #75).

    ``None`` ist eine leere Liste. Alles andere muss eine Liste sein, deren
    Elemente :func:`as_id` bestehen. In einem ``$in`` wertet MongoDB die
    Elemente zwar woertlich aus - ein Operator in der Liste trifft nichts -,
    aber ein **Objekt statt der Liste** endete bisher in einem 500, und eine
    Liste mit Unsinn lief ungeprueft bis in die Datenbank.
    """
    if werte is None:
        return []
    if not isinstance(werte, list):
        raise HTTPException(status_code=422, detail=f"{feld}: erwartet wird eine Liste von IDs")
    if len(werte) > MAX_IDS:
        raise HTTPException(status_code=422, detail=f"{feld}: hoechstens {MAX_IDS} IDs")
    return [as_id(w, feld) for w in werte]

