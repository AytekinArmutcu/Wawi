"""
Belegübersichten: gekappt, aber nicht mehr stillschweigend (AUDIT.md #41).

Elf Übersichten lasen ihre Belege mit ``to_list(1000)`` - ohne Sortiergrenze,
ohne Seitenzahl, ohne Hinweis. Bei rund 1.000 Belegen im Jahr verschwinden
damit die **ältesten** aus der Liste, und zwar wortlos: die Angebote von 2025
sind irgendwann einfach nicht mehr da. Wer sie sucht, findet nichts und
erfährt nicht, warum.

Dieses Modul ist die Verallgemeinerung dessen, was #20 für Kunden und Produkte
eingeführt hat. Drei Dinge gehören zusammen:

* ``?skip=`` / ``?limit=`` kommen an den Rest,
* ``X-Total-Count`` und ``X-Truncated`` sagen, dass etwas fehlt (der
  Response-Interceptor des Frontends macht daraus einen Hinweis, §7),
* ``?q=`` und ``?jahr=`` machen einen alten Beleg **auffindbar**, ohne dass
  jemand sich durch Seiten blättern muss.

**Der Jahresfilter läuft über die Belegnummer, nicht über ein Datum.**
``created_at`` liegt je nach Erzeuger als ISO-Zeichenkette oder als BSON-Date
vor (CLAUDE.md §5.5a); ein ``$gte``/``$lt`` darauf vergleicht dann quer über
zwei BSON-Typen und liefert stillschweigend das Falsche. Die Nummer trägt das
Jahr ohnehin in der Mitte (``ANG-2026-00001``, §5.3) und ist immer eine
Zeichenkette.

**Summen sind hier bewusst nicht vorgesehen.** Was gezählt oder summiert wird,
darf nie gekappt werden - eine Zahl, die nur die ersten 1.000 Belege kennt,
ist keine Zahl, sondern eine Falle. Solche Stellen laufen über
:func:`alle_dokumente` und lesen den ganzen Cursor.
"""
from __future__ import annotations

import logging
import re

from fastapi import HTTPException, Response

from .suche import suchmuster

logger = logging.getLogger(__name__)

#: Standardgroesse einer Uebersicht. Hoch genug, dass ein Verpackungshaendler
#: sie im Alltag nicht erreicht - und wenn doch, sagt es ``X-Truncated``.
STANDARD_LISTE = 2000

#: Harte Obergrenze, damit ein ``?limit=999999`` nicht die ganze Sammlung zieht.
MAX_LISTE = 10000

#: Obergrenze fuer eine **Summe** ueber alle Belege. Zehnmal so hoch wie eine
#: Uebersicht: hier gibt es keine zweite Seite, die den Rest nachliefern
#: koennte. Wird sie erreicht, ist das ein Fehler und kein stiller Ausfall.
MAX_VOLLSTAENDIG = 100000


def grenzen(skip: int, limit: int) -> tuple:
    """``(skip, limit)`` in vernuenftigen Grenzen."""
    return max(0, int(skip or 0)), max(1, min(int(limit or STANDARD_LISTE), MAX_LISTE))


def jahr_filter(jahr, nummernfeld: str) -> dict:
    """Belege eines Jahres - erkannt an der Belegnummer.

    ``PREFIX-JJJJ-NNNNN`` (§5.3): der mittlere Block ist das Jahr, und er
    kommt in einer Belegnummer genau einmal vor.

    ``jahr`` geht durch ``int()`` **und** durch ``re.escape``. Das eine wuerde
    genuegen - beides steht hier, weil der Wert aus der Anfrage kommt und in
    ein Regex geht (AUDIT.md #27). Faellt die Zahlpruefung eines Tages weg,
    traegt die Escape-Sperre weiter.
    """
    if jahr in (None, "", 0):
        return {}
    try:
        wert = int(jahr)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="jahr: erwartet wird eine Jahreszahl")
    if not 1900 <= wert <= 2999:
        raise HTTPException(status_code=422, detail="jahr: erwartet wird eine Jahreszahl")
    return {nummernfeld: {"$regex": "-" + re.escape(str(wert)) + r"-\d"}}


def such_filter(q: str, felder) -> dict:
    """``$or`` ueber mehrere Textfelder - escaped und laengenbegrenzt (#27)."""
    if not (q or "").strip():
        return {}
    muster = suchmuster(q)
    return {"$or": [{feld: muster} for feld in felder]}


def uebersicht_filter(*teile) -> dict:
    """Mehrere Teilfilter zu einem ``$and`` verbinden - leere fallen weg.

    Nicht als flaches ``dict``-Update: ``such_filter`` und ein aufrufereigener
    Filter bringen beide ein ``$or`` mit, und das zweite ueberschriebe das
    erste. Genau so verliert man stillschweigend eine Bedingung.
    """
    gefuellt = [t for t in teile if t]
    if not gefuellt:
        return {}
    if len(gefuellt) == 1:
        return gefuellt[0]
    return {"$and": gefuellt}


async def uebersicht(db, sammlung: str, filter_: dict, *, antwort: Response,
                     skip: int = 0, limit: int = STANDARD_LISTE,
                     sortierung: str = "created_at", richtung: int = -1,
                     projektion: dict | None = None) -> list:
    """Eine Seite einer Belegübersicht, mit den Kopfzeilen zur Kappung.

    ``X-Total-Count`` steht **immer** dabei - auch wenn nichts fehlt; die
    Oberfläche kann daraus „1.183 Angebote" machen. ``X-Truncated`` nur dann,
    wenn hinter dieser Seite noch etwas liegt.
    """
    skip, limit = grenzen(skip, limit)

    gesamt = await db[sammlung].count_documents(filter_)
    antwort.headers["X-Total-Count"] = str(gesamt)
    if gesamt > skip + limit:
        antwort.headers["X-Truncated"] = "true"

    return await (db[sammlung]
                  .find(filter_, projektion if projektion is not None else {"_id": 0})
                  .sort(sortierung, richtung)
                  .skip(skip).limit(limit)
                  .to_list(limit))


async def alle_dokumente(db, sammlung: str, filter_: dict, *,
                         projektion: dict | None = None,
                         zweck: str = "diese Auswertung") -> list:
    """**Alle** Treffer - fuer Summen und Zaehlungen, die stimmen muessen.

    ``GET /customers/{id}/credit-balance`` summierte mit ``to_list(1000)``:
    ab der 1.001. offenen Gutschrift war das Guthaben des Kunden schlicht zu
    niedrig, ohne jeden Hinweis. Eine gekappte Summe ist schlimmer als eine
    gekappte Liste - bei der Liste sieht man wenigstens, dass sie aufhoert.

    Reisst die Auswertung ``MAX_VOLLSTAENDIG``, bricht der Aufruf mit 500 ab.
    Das ist Absicht: an dieser Stelle gibt es keine zweite Seite, und eine
    falsche Zahl auszuliefern waere die schlechtere Antwort.
    """
    treffer = await (db[sammlung]
                     .find(filter_, projektion if projektion is not None else {"_id": 0})
                     .to_list(MAX_VOLLSTAENDIG + 1))
    if len(treffer) > MAX_VOLLSTAENDIG:
        raise HTTPException(
            status_code=500,
            detail=(f"{zweck} umfasst mehr als {MAX_VOLLSTAENDIG} Datensaetze "
                    f"({sammlung}) und liesse sich nicht mehr zuverlaessig "
                    f"berechnen."),
        )
    return treffer


def lesbare(dokumente, model, *, antwort: Response, nummernfeld: str) -> list:
    """Die Dokumente als Modelle - ein unlesbares faellt heraus und wird
    gemeldet, statt die ganze Liste mit 500 zu reissen (AUDIT.md #76).

    Dasselbe Verfahren wie bei den Rechnungen (AUDIT.md #33): ein Platzhalter
    ginge nicht, weil das `response_model` auch ihn pruefte; die Zahl und die
    Nummern der verschluckten Belege stehen deshalb im Kopf der Antwort, und
    die Oberflaeche sagt es weiter.
    """
    ergebnis, unlesbar = [], []
    for dokument in dokumente:
        try:
            ergebnis.append(model(**dokument))
        except Exception as fehler:
            logger.warning("%s %s laesst sich nicht lesen: %s", model.__name__,
                           dokument.get("id"), fehler)
            unlesbar.append(dokument.get(nummernfeld) or dokument.get("id"))
    if unlesbar:
        antwort.headers["X-Unreadable-Count"] = str(len(unlesbar))
        antwort.headers["X-Unreadable"] = ", ".join(str(n) for n in unlesbar[:10])
    return ergebnis
