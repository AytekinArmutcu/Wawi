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
haengt die Endpunkte je Ordnerart an den Fachrouter. Vorher standen sie
fuenfmal fast wortgleich in ``sales.py`` und ``purchase.py`` - 20 Endpunkte,
von denen jeder eigene Aenderung einzeln nachgezogen werden musste.

Bewusst **ohne** ``from __future__ import annotations``: FastAPI liest die
Typen der Endpunkt-Parameter zur Laufzeit, und die Modelle kommen hier als
Werte aus :class:`Ordnerart`, nicht als Namen im Modul.
"""
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException

from models import User, UserRole
from models.common import OrdnerZuordnung

from ._state import get_db
from .auth import get_current_user
from .ids import as_ids, optional_id
from .permissions import user_has_permission
from .vorgang import NUR_BUCHHALTUNG, STUFEN


# ---------------------------------------------------------------------------
# Regel und Ausblenden (seit 2026-12-02)
# ---------------------------------------------------------------------------
#
# Ein Ordner kann Belege von selbst zeigen: nach ihrem **Belegstatus**
# (``regel_art="status"``, Werte wie ``draft``, ``sent``) oder nach dem
# **Vorgangsstand** (``"vorgang"``, Werte aus ``vorgang.STUFEN``). Ausgewertet
# wird das im Frontend beim Anzeigen - von Hand zugeordnet geht vor. Der Server
# speichert nur und prueft die Werte, damit keine Regel entsteht, die nie
# etwas trifft.

#: Mehr Werte ergeben keinen sinnvollen Filter mehr.
MAX_REGELWERTE = 20
#: Ein Belegstatus ist ein schlichter Schluessel (``draft``, ``in_verpackung``).
_STATUS_SCHLUESSEL = re.compile(r"^[a-z_]{1,40}$")
#: Dasselbe Recht wie der Vorgangsstand (``dashboard.vorgaenge``) und der Reiter
#: "Umsaetze" (``customers.UMSATZ_RECHT``): ohne Buchhaltung endet der Stand vor
#: der Rechnung, also darf auch kein Ordner danach filtern.
BUCHHALTUNG_RECHT = "can_view_accounting"
#: Die drei Felder, fuer die beim Aendern "mitgeschickt" zaehlt.
REGELFELDER = ("regel_art", "regel_werte", "ausblenden")


def regel_normalisieren(regel_art: Optional[str], regel_werte) -> Tuple[Optional[str], List[str]]:
    """Regel pruefen und in ihre gespeicherte Form bringen.

    Werte werden entdoppelt (Reihenfolge bleibt). Ohne Art oder ohne Werte gibt
    es keine Regel: ``(None, [])``. Mehr als :data:`MAX_REGELWERTE`, eine
    unbekannte Vorgangsstufe oder ein Status, der kein schlichter Schluessel
    ist, ergeben **422** - abgeschnitten oder still verworfen haette der Ordner
    etwas anderes gezeigt, als eingestellt war.
    """
    werte = list(dict.fromkeys(regel_werte or []))
    if not regel_art or not werte:
        return None, []
    if len(werte) > MAX_REGELWERTE:
        raise HTTPException(
            status_code=422, detail=f"regel_werte: hoechstens {MAX_REGELWERTE} Werte")
    if regel_art == "vorgang":
        falsch = [w for w in werte if w not in STUFEN]
        if falsch:
            raise HTTPException(
                status_code=422, detail=f"regel_werte: unbekannte Vorgangsstufe {', '.join(falsch)}")
    elif regel_art == "status":
        falsch = [w for w in werte if not _STATUS_SCHLUESSEL.match(w)]
        if falsch:
            raise HTTPException(
                status_code=422, detail=f"regel_werte: kein gueltiger Status {', '.join(falsch)}")
    else:  # das Modell laesst nur die zwei zu; Schutz fuer kuenftige Aufrufer
        raise HTTPException(status_code=422, detail="regel_art: erwartet status oder vorgang")
    return regel_art, werte


def assert_regel_erlaubt(current_user: User, regel_art: Optional[str], werte: Sequence[str],
                         bisher_art: Optional[str] = None, bisher_werte: Sequence[str] = ()) -> None:
    """Buchhaltungsstufen (berechnet, ueberfaellig, bezahlt) nur mit Leserecht
    auf die Buchhaltung - sonst **403**.

    Gesperrt sind nur Werte, die der Ordner **noch nicht** hat: wer einen
    Ordner speichert, in den ein Admin schon "bezahlt" gelegt hat, schickt den
    Wert unveraendert mit und darf das.
    """
    if regel_art != "vorgang":
        return
    schon_da = set(bisher_werte or ()) if bisher_art == "vorgang" else set()
    neu = [w for w in werte if w in NUR_BUCHHALTUNG and w not in schon_da]
    if neu and not user_has_permission(current_user, BUCHHALTUNG_RECHT):
        raise HTTPException(
            status_code=403,
            detail=f"Berechtigung fehlt: {BUCHHALTUNG_RECHT} (Vorgangsstufe {', '.join(neu)})")


def sichtbare_ordner_query(current_user: User) -> dict:
    """Ordner, die dieser Nutzer sehen darf."""
    return {"$or": [{"is_public": True}, {"created_by": current_user.id}]}


async def assert_ordner_zuweisbar(db, sammlung: str, folder_id, current_user: User):
    """Darf dieser Nutzer einen Beleg in diesen Ordner legen?

    ``None`` heisst „aus dem Ordner nehmen" und ist immer erlaubt. Ein nicht
    sichtbarer Ordner ergibt **404**, nicht 403: fuer diesen Nutzer gibt es ihn
    nicht, und ein 403 wuerde bestaetigen, dass die ID existiert.

    Gibt den Ordner zurueck (``id`` und ``name``), ohne Ordner ``None``.
    """
    if not folder_id:
        return None
    ordner = await db[sammlung].find_one(
        {"id": folder_id, **sichtbare_ordner_query(current_user)}, {"_id": 0, "id": 1, "name": 1})
    if not ordner:
        raise HTTPException(status_code=404, detail="Ordner nicht gefunden")
    return ordner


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
    """Anlegen, auflisten, aendern, loeschen und Sammelzuordnung - fuer eine Ordnerart.

    Die Endpunkte haengen am **Fachrouter**, damit dessen Modul-Waechter
    (CLAUDE.md 5.8) sie weiter schuetzt: POST = anlegen, PUT = bearbeiten,
    DELETE = loeschen, GET = lesen. Verhalten und Antworten sind die der fuenf
    frueheren Bloecke; ``tests/test_ordner_verwaltung.py`` haelt sie fest.
    """
    Modell, Anlegen, Aendern = art.modell, art.anlegen, art.aendern

    async def anlegen(folder_data: Anlegen, current_user: User = Depends(get_current_user)):
        daten = folder_data.dict()
        daten["regel_art"], daten["regel_werte"] = regel_normalisieren(
            daten.get("regel_art"), daten.get("regel_werte"))
        assert_regel_erlaubt(current_user, daten["regel_art"], daten["regel_werte"])
        ordner = Modell(**daten, created_by=current_user.id)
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
        bestand = await verwaltbarer(folder_id, current_user)
        # Die alten Felder wie bisher: nur was nicht None ist.
        aenderungen = {k: v for k, v in data.dict().items()
                       if v is not None and k not in REGELFELDER}
        # Die neuen: was mitgeschickt wurde, auch `null` - sonst liesse sich
        # eine Regel nie wieder entfernen.
        gesendet = data.dict(exclude_unset=True)
        if "regel_art" in gesendet or "regel_werte" in gesendet:
            regel_art = gesendet["regel_art"] if "regel_art" in gesendet else bestand.get("regel_art")
            werte = (gesendet["regel_werte"] if "regel_werte" in gesendet
                     else bestand.get("regel_werte"))
            regel_art, werte = regel_normalisieren(regel_art, werte)
            assert_regel_erlaubt(current_user, regel_art, werte,
                                 bestand.get("regel_art"), bestand.get("regel_werte") or ())
            aenderungen["regel_art"], aenderungen["regel_werte"] = regel_art, werte
        if "ausblenden" in gesendet:
            aenderungen["ausblenden"] = bool(gesendet["ausblenden"])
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

    async def zuordnen(data: OrdnerZuordnung, current_user: User = Depends(get_current_user)):
        db = get_db()
        folder_id = optional_id(data.folder_id, "folder_id")
        ordner = await assert_ordner_zuweisbar(db, art.sammlung, folder_id, current_user)
        ids = list(dict.fromkeys(as_ids(data.beleg_ids, "beleg_ids")))
        setzen = {"folder_id": folder_id}
        if art.name_am_beleg:
            setzen["folder_name"] = ordner["name"] if ordner else None
        ergebnis = await db[art.belege].update_many({"id": {"$in": ids}}, {"$set": setzen})
        vorhanden = set(await db[art.belege].distinct("id", {"id": {"$in": ids}}))
        return {"verschoben": ergebnis.matched_count,
                "nicht_gefunden": [i for i in ids if i not in vorhanden]}

    anlegen.__doc__ = f"Ordner anlegen ({art.pfad})."
    auflisten.__doc__ = f"Sichtbare Ordner ({art.pfad}): eigene und oeffentliche."
    aendern.__doc__ = f"Ordner umbenennen oder freigeben ({art.pfad}): Ersteller oder Admin."
    loeschen.__doc__ = f"Ordner loeschen ({art.pfad}): Ersteller oder Admin."
    zuordnen.__doc__ = (f"Mehrere Belege in einen Ordner legen oder herausnehmen ({art.pfad}): "
                        "jeder, der den Ordner sieht.")

    einzeln = f"/{art.pfad}/{{folder_id}}"
    router.add_api_route(f"/{art.pfad}", anlegen, methods=["POST"], response_model=Modell,
                         name=f"create_{art.einzahl}")
    router.add_api_route(f"/{art.pfad}", auflisten, methods=["GET"], response_model=List[Modell],
                         name=f"get_{art.einzahl}s")
    # Vor `PUT /{pfad}/{folder_id}` - sonst faengt jene "zuordnung" als Ordner-ID.
    router.add_api_route(f"/{art.pfad}/zuordnung", zuordnen, methods=["PUT"],
                         name=f"assign_{art.einzahl}")
    router.add_api_route(einzeln, aendern, methods=["PUT"], response_model=Modell,
                         name=f"update_{art.einzahl}")
    router.add_api_route(einzeln, loeschen, methods=["DELETE"], name=f"delete_{art.einzahl}")
