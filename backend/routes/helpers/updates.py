"""
Feldfilter fuer PUT-Endpunkte (AUDIT.md #4).

Mehrere Endpunkte nahmen den Rumpf als rohes ``dict`` entgegen und schrieben
ihn unveraendert per ``$set`` in die Datenbank::

    async def update_invoice(invoice_id: str, invoice_data: dict, ...):
        await db.invoices.update_one({"id": invoice_id}, {"$set": invoice_data})

Damit war **jedes** Feld beschreibbar, auch die, die es nie sein duerfen:
``id`` (Beleg unauffindbar machen), ``invoice_number`` (Nummernkreis
aushebeln), ``status: "paid"`` (am Zahlungsweg vorbei), ``datev_exported_at``
(Beleg aus dem Buchungsstapel verstecken oder doppelt exportieren),
``approved`` (Freigabe ohne Freigabe).

**Gefiltert, nicht abgelehnt.** Die Oberflaeche schickt an mehreren Stellen das
*ganze* Objekt zurueck (``{...quote, items, ...totals}`` in
`AddPositionModal`, `ApprovalModal`, den Detailseiten). Ein 422 auf unbekannte
Felder braeche das Bearbeiten sofort. Fuer die Sicherheit macht es keinen
Unterschied: was nicht auf der Liste steht, erreicht das ``$set`` nicht.

Die Liste entsteht als **Modellfelder minus Sperrliste**. So ist ein neu
ergaenztes Feld automatisch bearbeitbar, und der sicherheitsrelevante Teil -
die Sperrliste - steht kurz und explizit da, wo man ihn pruefen kann. Felder,
die es im Modell gar nicht gibt (``datev_exported_at``), fallen ohne
Zusatzregel heraus.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from fastapi import HTTPException

#: Diese Felder setzt in jedem Beleg der Server, nie der Client.
GEMEINSAM_GESPERRT = frozenset({
    "id", "created_at", "created_by", "created_by_name", "updated_at",
})

#: Nummernkreise, Herkunftsangaben und Freigabe. Alles davon hat entweder einen
#: eigenen Endpunkt oder entsteht bei der Anlage (CLAUDE.md 5.1b, 5.1c, 5.3).
QUOTE_GESPERRT = GEMEINSAM_GESPERRT | {
    "quote_number", "project_number",
    "sales_inquiry_id", "purchase_inquiry_id",
    "copied_from_quote_id", "copied_from_quote_number",
    "merged_into", "merged_from",
    "approved", "approved_by", "approved_at",
}

CONFIRMATION_GESPERRT = GEMEINSAM_GESPERRT | {
    "confirmation_number", "project_number",
    "purchase_order_id", "order_number",
    "sales_quote_id", "quote_number",
    "audit_log",              # schreibt der Endpunkt selbst
    "vorkasse_paid", "vorkasse_paid_date",
}

#: Bei der Rechnung ist die Liste am laengsten, weil fast jeder Zustand einen
#: eigenen Weg hat: Zahlungen, Skonto, Storno, Gutschriften, Vorkasse.
INVOICE_GESPERRT = GEMEINSAM_GESPERRT | {
    "invoice_number", "invoice_type",
    "status",                                   # PUT /invoices/{id}/status
    "storno_of_invoice_id", "storno_of_invoice_number",
    "storno_invoice_id", "storno_invoice_number", "is_storno",
    "paid_date", "paid_amount", "skonto_applied", "skonto_amount",
    "payments", "applied_credit_note_ids",
    "vorkasse_invoice_id", "vorkasse_invoice_number",
    "is_final_invoice", "final_amount", "vorkasse_difference",
    "order_confirmation_id", "order_confirmation_number",
    "sales_quote_id", "quote_number", "order_number", "freight_id",
    "pdf_generated", "zugferd_generated",
}

#: Status, in die ein Angebot **nicht** per PUT wechseln darf: daran haengen
#: Folgeschritte. `convert-to-purchase-order` laesst nur `approved` und
#: `ordered` durch (routes/sales.py) - wer den Status frei setzen koennte,
#: umginge die Freigabe samt Aufloesung der Alternativen.
QUOTE_GESCHUETZTE_STATUS = frozenset({"approved", "ordered", "merged"})


def filter_update(payload: Mapping[str, Any], model, gesperrt: Iterable[str]) -> dict:
    """Nur bekannte, nicht gesperrte Modellfelder uebernehmen."""
    erlaubt = set(model.model_fields) - set(gesperrt)
    return {k: v for k, v in payload.items() if k in erlaubt}


def assert_status_transition(payload: Mapping[str, Any], vorhanden: Mapping[str, Any],
                             geschuetzt: Iterable[str], beleg: str = "Beleg") -> None:
    """Verbietet den Wechsel **in** einen geschuetzten Status.

    Bewusst nur der Wechsel: die Oberflaeche schickt an mehreren Stellen das
    ganze Objekt zurueck, also auch den unveraenderten aktuellen Status. Ein
    Vergleich auf Gleichheit statt auf Zugehoerigkeit wuerde das Bearbeiten
    eines freigegebenen Angebots grundlos blockieren.
    """
    neu = payload.get("status")
    if neu is None or neu == vorhanden.get("status"):
        return
    if neu in set(geschuetzt):
        raise HTTPException(
            status_code=409,
            detail=(f"Status '{neu}' laesst sich nicht direkt setzen - "
                    f"dafuer gibt es den eigenen Weg am {beleg}."),
        )
