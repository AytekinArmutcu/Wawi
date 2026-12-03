"""Was das Angebots-PDF ueber das Angebot hinaus braucht (CLAUDE.md 5.5i).

Der Renderer (`PDFService.generate_sales_quote_html`) bekommt die Werte roh
und escaped selbst; hier werden sie nur zusammengesucht - der Zugang des
Anlegers (`helpers/bearbeiter`, gemeinsam mit Bestellung und Rechnung), die
angesprochene Person, die Referenz und der Text der Zahlungsbedingung. Abruf
(`GET /sales-quotes/{id}/pdf`) und Mailanhang bauen das PDF ueber denselben
Helfer `sales.angebots_pdf_html`, also auch ueber diesen Kontext.
"""
from __future__ import annotations

from .bearbeiter import bearbeiter_des_belegs
from .business import zahlungsart_text
from .laufzettel import laufzettel_zu_angebot
from .verkaeufer import verkaeufer_des_angebots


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

    * ``bearbeiter``: der **wirksame Verkaeufer** (seit 2026-11-26,
      `helpers/verkaeufer`, CLAUDE.md 5.11) ueber
      `helpers/bearbeiter.bearbeiter_des_belegs` (Name, Durchwahl, E-Mail,
      Funktion) - derselbe Helfer wie Bestellung und Rechnung, die weiter
      ihren Anleger zeigen. Vorher stand hier der Anleger, nach
      "Einkaufsanfrage -> Angebot" also der Einkaeufer;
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
        "bearbeiter": await bearbeiter_des_belegs(
            db, await verkaeufer_des_angebots(db, angebot) or angebot.get("created_by")),
        "angesprochen": angesprochene_person(angebot, kunde),
        "referenz": referenz,
        "zahlungsart": zahlungsart_text(
            angebot.get("payment_terms") or (kunde or {}).get("payment_terms"), sprache),
    }
