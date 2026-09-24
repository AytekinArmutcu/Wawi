"""
Wer war das? - Nutzerbezug an Belegen (AUDIT.md #35).

An Belegen, Historien und Bewegungen stand bis 2026-09-09 die
**E-Mail-Adresse** des Mitarbeiters: in `audit_log[].user_email`, an
`created_by`/`updated_by` der Bestellung, an der Eingangsrechnung
(`uploaded_by`), an Musterbewegungen (`created_by_email`) und im Freitext der
Lager-Historie („abgespalten durch max.mustermann@firma.de").

Das ist mehr, als der Zweck braucht. Gebraucht wird **wer** es war; dafuer
genuegt die Nutzer-ID. Die Adresse ist zugleich Anmeldekennung und
Kontaktkanal, und sie stand damit verstreut ueber ein Dutzend Sammlungen -
jede einzelne davon muesste ein Loeschbegehren (Art. 17) anfassen, und ein
Auskunftsbegehren muss bis heute nach ID **und** Adresse suchen
(`helpers/auskunft.MITARBEITER`).

**Die Regel ab jetzt:**

* Gespeichert wird ``current_user.id``.
* Angezeigt wird der Name, aufgeloest beim Lesen (:func:`namen_zu_ids`).
* Wo ein **Freitext** entsteht („abgespalten durch …"), steht der Name -
  nicht die Adresse und nicht die ID. Eine UUID mitten im Satz hilft niemandem.

**Altbestand bleibt lesbar.** :func:`anzeigename` gibt einen Wert, den es
nicht als ID gibt, unveraendert zurueck. Eine alte Zeile mit einer Adresse
zeigt also weiter die Adresse, statt zu einem Strich zu werden.
``python -m backend.scripts.migrate_nutzer_ids`` schreibt sie idempotent um.
"""
from __future__ import annotations

from fastapi import HTTPException

#: E-Mail-Adressen ohne Gross-/Kleinschreibung vergleichen (AUDIT.md #101) -
#: fuer die Pruefung unten und fuer den Unique-Index `user_email` in
#: `server.py`. `Chef@firma.de` und `chef@firma.de` sind fuer jeden Menschen
#: dieselbe Adresse; als zwei Zugaenge meldeten sie sich uneindeutig an.
EMAIL_KOLLATION = {"locale": "en", "strength": 2}


async def assert_email_frei(db, email: str, *, ausser_id: str = None,
                            status_code: int = 409,
                            detail: str = "Diese E-Mail-Adresse gehoert bereits zu einem anderen Zugang") -> None:
    """Abbrechen, wenn ein **anderer** Zugang die Adresse schon traegt.

    Vorher prueften Registrierung und `create_admin` exakt, `PUT /users/{id}`
    gar nicht, und es gab keinen Index: zwei Konten mit derselben Adresse
    liessen sich anlegen, und der Login nahm das erstbeste.
    """
    filter_ = {"email": email}
    if ausser_id:
        filter_["id"] = {"$ne": ausser_id}
    if await db.users.find_one(filter_, {"_id": 0, "id": 1}, collation=EMAIL_KOLLATION):
        raise HTTPException(status_code=status_code, detail=detail)


#: Felder, die einen Nutzer bezeichnen - einmal an einer Stelle, damit
#: Migration, Auskunft und Anreicherung dieselbe Liste benutzen.
NUTZER_FELDER = (
    "created_by", "updated_by", "approved_by", "uploaded_by", "picked_by",
    "user_id", "requested_by",
    # Wer eine Mail verschickt hat (`helpers/versand.py`, AUDIT.md #7).
    "sent_by",
)


async def namen_zu_ids(db, ids) -> dict:
    """``{nutzer_id: "Vorname Nachname"}`` fuer eine Menge von IDs.

    Ein Zugriff fuer alle, nicht einer je Beleg - dieselbe Ueberlegung wie bei
    ``load_cliche_multipliers`` (CLAUDE.md 5.4). Unbekannte IDs fehlen im
    Ergebnis; :func:`anzeigename` faellt dann auf den rohen Wert zurueck.
    """
    gesucht = sorted({i for i in ids if i and isinstance(i, str)})
    if not gesucht:
        return {}
    treffer = await db.users.find(
        {"id": {"$in": gesucht}},
        {"_id": 0, "id": 1, "first_name": 1, "last_name": 1, "email": 1},
    ).to_list(len(gesucht))
    return {t["id"]: _name(t) for t in treffer}


def _name(nutzer: dict) -> str:
    name = " ".join(filter(None, [nutzer.get("first_name"),
                                  nutzer.get("last_name")])).strip()
    return name or nutzer.get("email") or nutzer.get("id") or ""


def anzeigename(wert, namen: dict) -> str:
    """Was in der Oberflaeche stehen soll.

    ``wert`` ist das, was am Beleg steht: eine Nutzer-ID (neu), eine
    E-Mail-Adresse (Altbestand) oder nichts. Eine bekannte ID wird zum Namen,
    alles andere bleibt, wie es ist - **Altbestand wird nicht zu einem
    Strich**, nur weil er alt ist.
    """
    if not wert:
        return ""
    return namen.get(wert, wert)


#: Eingebettete Verlaeufe: ``(Array-Feld, Feld mit der Nutzer-ID, Zielfeld)``.
#: Sie liegen **im** Beleg, nicht in einer eigenen Sammlung - ohne diese Liste
#: blieben dort nach der Umstellung nackte UUIDs stehen.
#:
#: Das Zielfeld steht ausdruecklich dabei, statt es aus dem Quellfeld
#: abzuleiten: aus ``user_id`` soll ``user_name`` werden, nicht
#: ``user_id_name`` - und genau ``user_name`` liest die Oberflaeche
#: (`shared/AuditLogCard.js`).
VERLAEUFE = (
    ("audit_log", "user_id", "user_name"),
    ("outgoing_status_history", "changed_by", "changed_by_name"),
)


async def mit_namen(db, dokumente, felder=NUTZER_FELDER, *,
                    suffix="_name", verlaeufe=VERLAEUFE):
    """Belege um ``<feld>_name`` ergaenzen, ohne ``<feld>`` anzufassen.

    Additiv, weil die Feldnamen Vertrag sind: das Frontend liest weiter
    ``created_by``, bekommt aber ``created_by_name`` dazu und zeigt den.

    ``dokumente`` darf ein einzelnes Dokument oder eine Liste sein; der
    Rueckgabewert hat dieselbe Form. Es faellt **ein** Datenbankzugriff an,
    nicht einer je Beleg.
    """
    einzeln = isinstance(dokumente, dict)
    liste = [dokumente] if einzeln else list(dokumente or [])

    ids = set()
    for dok in liste:
        for feld in felder:
            if dok.get(feld):
                ids.add(dok[feld])
        for array, id_feld, _ziel in verlaeufe:
            for eintrag in dok.get(array) or []:
                if isinstance(eintrag, dict) and eintrag.get(id_feld):
                    ids.add(eintrag[id_feld])

    namen = await namen_zu_ids(db, ids)
    for dok in liste:
        for feld in felder:
            if dok.get(feld):
                dok[f"{feld}{suffix}"] = anzeigename(dok[feld], namen)
        for array, id_feld, ziel in verlaeufe:
            for eintrag in dok.get(array) or []:
                if isinstance(eintrag, dict) and eintrag.get(id_feld):
                    eintrag[ziel] = anzeigename(eintrag[id_feld], namen)

    return liste[0] if einzeln else liste


def label(user) -> str:
    """Der Name fuer einen **Freitext** - „abgespalten durch Max Mustermann".

    Nicht die Adresse (zu viel) und nicht die ID (fuer einen Menschen
    wertlos). ``User.full_name`` faellt auf die Adresse zurueck, wenn gar kein
    Name gepflegt ist; das ist der einzige Fall, in dem hier noch eine Adresse
    landen kann.
    """
    if user is None:
        return ""
    return getattr(user, "full_name", None) or getattr(user, "email", "") or ""
