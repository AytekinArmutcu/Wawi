"""Was das Angebots-PDF ueber das Angebot hinaus braucht (CLAUDE.md 5.5i).

Der Renderer (`PDFService.generate_sales_quote_html`) bekommt die Werte roh
und escaped selbst; hier werden sie nur zusammengesucht - der Zugang des
Anlegers, die angesprochene Person, die Referenz und der Text der
Zahlungsbedingung. Abruf (`GET /sales-quotes/{id}/pdf`) und Mailanhang bauen
das PDF ueber denselben Helfer `sales.angebots_pdf_html`, also auch ueber
diesen Kontext.
"""
from __future__ import annotations

from .business import zahlungsart_text
from .laufzettel import laufzettel_zu_angebot

#: Die Felder des Zugangs, die das Angebot zeigt: Name (Bearbeiter und
#: Unterschrift), Durchwahl, E-Mail, Funktion.
BEARBEITER_FELDER = {"_id": 0, "first_name": 1, "last_name": 1, "email": 1, "phone": 1,
                     "job_title": 1, "geloescht_am": 1}


async def bearbeiter_des_angebots(db, angelegt_von) -> dict | None:
    """Der Zugang, der das Angebot angelegt hat (`created_by`).

    Ueber die ID; Altbestand traegt mitunter noch die E-Mail-Adresse
    (CLAUDE.md 5.11) - dieselbe Aufloesung wie die Unterschrift im Mahnbrief.
    Ein pseudonymisierter Zugang (CLAUDE.md 5.12a) zaehlt nicht: "Geloeschter
    Nutzer" und seine Ersatzadresse gehoeren nicht auf ein Angebot, dort
    stehen dann die Firmendaten.
    """
    if not angelegt_von or not isinstance(angelegt_von, str):
        return None
    zugang = (await db.users.find_one({"id": angelegt_von}, BEARBEITER_FELDER)
              or await db.users.find_one({"email": angelegt_von}, BEARBEITER_FELDER))
    if not zugang or zugang.get("geloescht_am"):
        return None
    return zugang


def angesprochene_person(angebot: dict, kunde: dict | None):
    """Wen der Brief anspricht: einen am Angebot eindeutig auflösbaren
    Ansprechpartner des Kunden, sonst den Kunden selbst.

    Am Angebot steht der Ansprechpartner nur im Altbestand
    (``contact_person_id`` bzw. ``contact_person`` als Name); aufgeloest wird
    er nur, wenn genau ein Ansprechpartner passt. Dieselbe Regel wie die
    Kundenmail (CLAUDE.md 5.9c, `email_service.anrede`): ein Ansprechpartner
    ohne Anrede fuehrt zur neutralen Form, nicht zum Kunden.
    """
    kontakte = [k for k in (kunde or {}).get("contacts") or [] if isinstance(k, dict)]
    kennung = angebot.get("contact_person_id")
    if kennung:
        treffer = [k for k in kontakte if k.get("id") == kennung]
        if len(treffer) == 1:
            return treffer[0]
    name = str(angebot.get("contact_person") or "").strip().lower()
    if name:
        treffer = [k for k in kontakte
                   if " ".join(filter(None, (str(k.get("first_name") or "").strip(),
                                             str(k.get("last_name") or "").strip()))).lower() == name]
        if len(treffer) == 1:
            return treffer[0]
    return kunde


async def angebot_pdf_kontext(db, angebot: dict, kunde: dict | None, sprache: str) -> dict:
    """Kontext fuer `PDFService.generate_sales_quote_html`.

    * ``bearbeiter``: `bearbeiter_des_angebots` (Name, Durchwahl, E-Mail,
      Funktion);
    * ``angesprochen``: `angesprochene_person`;
    * ``referenz`` ("Ihre Anfrage"): ``customer_reference`` am Angebot, sonst
      die Referenz des Laufzettels zum Angebot (CLAUDE.md 5.13), sonst leer;
    * ``zahlungsart``: `zahlungsart_text` aus der Zahlungsbedingung des
      Angebots, sonst der des Kunden - die Regel der AB (CLAUDE.md 5.5h).
    """
    referenz = str(angebot.get("customer_reference") or "").strip()
    if not referenz and angebot.get("id"):
        laufzettel = await laufzettel_zu_angebot(db, angebot["id"])
        referenz = str((laufzettel or {}).get("customer_reference") or "").strip()
    return {
        "bearbeiter": await bearbeiter_des_angebots(db, angebot.get("created_by")),
        "angesprochen": angesprochene_person(angebot, kunde),
        "referenz": referenz,
        "zahlungsart": zahlungsart_text(
            angebot.get("payment_terms") or (kunde or {}).get("payment_terms"), sprache),
    }
