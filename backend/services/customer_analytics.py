"""
Pure analytics helpers for customer dashboards.

These functions take already-loaded MongoDB documents and produce the
aggregated structures the frontend expects. They do NOT touch the database
themselves – DB I/O stays in the route layer so the analytics can be unit
tested in isolation.

Seit 2026-10-07 rechnen Umsatz und Produkte ueber dieselben Betraege wie
Rechnungsliste, PDF und DATEV (``utils.tax.document_totals``,
``utils.pricing.invoice_line_amounts``). Vorher lasen sie ``gross_total`` und
``unit_price`` - beides steht an keiner Rechnung, der Reiter „Umsaetze“ zeigte
nur Nullen.
"""
from datetime import datetime, timezone
from typing import Iterable, List

from utils.pricing import getilgt, invoice_line_amounts
from utils.tax import document_totals


def _parse_dt(value):
    """ISO-Text oder datetime -> datetime mit Zeitzone (naiv = UTC).

    `created_at` und `invoice_date` liegen je nach Erzeuger als Text oder als
    BSON-Date vor (CLAUDE.md 5.10); ohne Angleichung liesse sich nicht
    vergleichen, und ein naives gegen ein zeitzonenbehaftetes Datum wirft.
    """
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            return None
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


#: Diese Rechnungen sind kein Umsatz: ein Entwurf ist noch nicht gestellt,
#: eine stornierte ist aufgehoben (`cancelled` ist der Altstatus dafuer).
NICHT_GEZAEHLT = ("draft", "storniert", "cancelled")


def rechnung_zaehlt(rechnung: dict) -> bool:
    """Umsatz ist jede gestellte, nicht aufgehobene Ausgangsrechnung. Der
    Storno-Beleg zaehlt nicht - die Rechnung, die er aufhebt, steht auf
    `storniert` und zaehlt ebenso wenig; beide zusammen sind null."""
    return (rechnung.get("status") not in NICHT_GEZAEHLT
            and not rechnung.get("is_storno"))


def gutschrift_zaehlt(gutschrift: dict, rechnungen: dict | None = None) -> bool:
    """Gutschriften bleiben in der Praxis auf `draft` stehen und werden ueber
    `settlement_status` gelebt (routes/settings._gebucht_filter) - der
    Entwurfsstatus sagt hier also nichts. Eine aufgehobene zaehlt nicht.

    **Und keine zu einer Rechnung, die selbst nicht zaehlt** (``rechnungen``:
    id -> Rechnung). Eine Gutschrift auf einen Entwurf oder eine stornierte
    Rechnung zoege sonst etwas ab, das nie Umsatz war - in der Dev-DB stand
    ein Kunde so mit minus 683,64 EUR da. Ist die Rechnung unbekannt, zaehlt
    die Gutschrift."""
    if gutschrift.get("status") in ("storniert", "cancelled"):
        return False
    original = (rechnungen or {}).get(gutschrift.get("original_invoice_id"))
    return original is None or rechnung_zaehlt(original)


def belegdatum(beleg: dict, feld: str):
    """Rechnungs- bzw. Gutschriftdatum, sonst das Anlagedatum."""
    return _parse_dt(beleg.get(feld)) or _parse_dt(beleg.get("created_at"))


def belegbetraege(beleg: dict, kunde: dict | None = None,
                  multiplikatoren: dict | None = None) -> tuple:
    """``(netto, brutto)`` eines Belegs - dieselbe Rechnung wie
    ``routes/helpers/betraege.invoice_totals`` (Klischee, Fracht, Steuerfall),
    nur mit Kunde und Klischee-Faktoren vom Aufrufer, damit eine Liste nicht
    je Beleg nachlaedt."""
    netto, _steuer, brutto, _gruppen = document_totals(
        beleg.get("items") or [], kunde, multiplikatoren,
        transport_costs=beleg.get("transport_costs"),
    )
    return netto, brutto


def _tag(dt) -> str | None:
    return dt.date().isoformat() if dt else None


def compute_sales_stats(rechnungen: Iterable[dict], gutschriften: Iterable[dict] = (),
                        kunde: dict | None = None, multiplikatoren: dict | None = None,
                        heute: datetime | None = None) -> dict:
    """Umsatz eines Kunden aus seinen Rechnungen und Gutschriften.

    Gezaehlt wird netto (B2B), brutto steht daneben. Gutschriften gehen ab, im
    Monat ihres Datums. Entwuerfe zaehlen nicht, ihre Zahl kommt als Hinweis
    mit - sonst sieht ein Kunde mit lauter Entwuerfen aus wie ein Fehler.
    """
    heute = heute or datetime.now(timezone.utc)
    rechnungen = list(rechnungen)        # zweimal gebraucht, auch als Generator
    rechnungen_netto = rechnungen_brutto = 0.0
    gutschriften_netto = gutschriften_brutto = 0.0
    offen = 0.0
    anzahl = gutschriften_anzahl = entwuerfe = ueberfaellig = 0
    monate: dict = {}
    jahre: dict = {}
    letzte = None

    def buchen(dt, betrag):
        if not dt:
            return
        monat, jahr = dt.strftime("%Y-%m"), dt.strftime("%Y")
        monate[monat] = round(monate.get(monat, 0) + betrag, 2)
        jahre[jahr] = round(jahre.get(jahr, 0) + betrag, 2)

    for r in rechnungen:
        if r.get("status") == "draft" and not r.get("is_storno"):
            entwuerfe += 1
        if not rechnung_zaehlt(r):
            continue
        netto, brutto = belegbetraege(r, kunde, multiplikatoren)
        rechnungen_netto += netto
        rechnungen_brutto += brutto
        anzahl += 1
        dt = belegdatum(r, "invoice_date")
        buchen(dt, netto)
        if dt and (letzte is None or dt > letzte):
            letzte = dt
        if r.get("status") != "paid":
            rest = max(0.0, round(brutto - getilgt(r.get("payments")), 2))
            offen += rest
            faellig = _parse_dt(r.get("due_date"))
            if rest > 0 and faellig and faellig < heute:
                ueberfaellig += 1

    je_id = {r.get("id"): r for r in rechnungen if r.get("id")}
    for g in gutschriften:
        if not gutschrift_zaehlt(g, je_id):
            continue
        netto, brutto = belegbetraege(g, kunde, multiplikatoren)
        gutschriften_netto += netto
        gutschriften_brutto += brutto
        gutschriften_anzahl += 1
        buchen(belegdatum(g, "credit_date"), -netto)

    umsatz_netto = round(rechnungen_netto - gutschriften_netto, 2)
    return {
        "umsatz_netto": umsatz_netto,
        "umsatz_brutto": round(rechnungen_brutto - gutschriften_brutto, 2),
        "rechnungen_netto": round(rechnungen_netto, 2),
        "gutschriften_netto": round(gutschriften_netto, 2),
        "gutschriften_anzahl": gutschriften_anzahl,
        "invoice_count": anzahl,
        "entwuerfe": entwuerfe,
        "average_order_value": round(rechnungen_netto / anzahl, 2) if anzahl else 0,
        "offen_brutto": round(offen, 2),
        "ueberfaellig_anzahl": ueberfaellig,
        "monthly_sales": monate,
        "yearly_sales": jahre,
        "last_order_date": _tag(letzte),
        # Alter Schluessel, bleibt fuer bestehende Aufrufer: jetzt netto.
        "total_revenue": umsatz_netto,
    }


def aggregate_products_from_invoices(rechnungen: Iterable[dict],
                                     multiplikatoren: dict | None = None) -> List[dict]:
    """Gekaufte Artikel: je Produkt und Artikel eine Zeile, nach Umsatz.

    Bis 2026-10-07 nach dem Beschreibungstext gruppiert (derselbe Artikel in
    mehreren Zeilen) und mit ``unit_price``, das Rechnungspositionen nicht
    fuehren. Der Warenwert kommt jetzt aus ``invoice_line_amounts``, ohne
    Klischee und Fracht: die gehoeren nicht zum Artikel.
    """
    produkte: dict = {}
    for r in rechnungen:
        if not rechnung_zaehlt(r):
            continue
        dt = belegdatum(r, "invoice_date")
        for item in r.get("items") or []:
            # Die Rechnungsposition fuehrt die Nummer als `article_number`
            # (`InvoiceItem`); `variant_number` steht nur an Altbelegen.
            artikelnummer = item.get("article_number") or item.get("variant_number") or None
            name = item.get("article_name") or item.get("description") or "Unbekannt"
            schluessel = (item.get("article_id") or name,
                          item.get("variant_id") or artikelnummer or "")
            warenwert, _klischee, _faktor = invoice_line_amounts(item, multiplikatoren)
            menge = float(item.get("quantity") or 0)
            p = produkte.setdefault(schluessel, {
                "article_id": item.get("article_id"),
                "article_name": name,
                "variant_number": artikelnummer,
                "description": f"{name} ({artikelnummer})" if artikelnummer else name,
                "total_quantity": 0.0,
                "total_value": 0.0,
                "_rechnungen": set(),
                "last_ordered": None,
            })
            p["total_quantity"] += menge
            p["total_value"] = round(p["total_value"] + warenwert, 2)
            p["_rechnungen"].add(r.get("id"))
            if dt and (p["last_ordered"] is None or dt > p["last_ordered"]):
                p["last_ordered"] = dt

    liste = []
    for p in produkte.values():
        menge = p["total_quantity"]
        p["order_count"] = len(p.pop("_rechnungen"))
        p["average_price_per_1000"] = round(p["total_value"] / menge * 1000, 2) if menge else 0
        p["average_price"] = round(p["total_value"] / menge, 6) if menge else 0
        p["last_ordered"] = _tag(p["last_ordered"])
        liste.append(p)
    return sorted(liste, key=lambda x: x["total_value"], reverse=True)


def _iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def build_documents_timeline(
    invoices: Iterable[dict],
    credit_notes: Iterable[dict],
    packing_lists: Iterable[dict],
    kunde: dict | None = None,
    multiplikatoren: dict | None = None,
    mit_betraegen: bool = True,
) -> List[dict]:
    """Rechnungen, Gutschriften und Picklisten als eine Zeitachse, neueste zuerst.

    Betrag ist der Bruttobetrag des Belegs (``belegbetraege``), die Gutschrift
    negativ; bis 2026-10-07 kam er aus ``gross_total`` und war immer 0.
    Datum ist das Rechnungs- bzw. Gutschriftdatum. Ohne ``mit_betraegen``
    (kein Buchhaltungsrecht) steht ``amount`` auf ``None``.
    """
    def betrag(beleg, vorzeichen=1):
        if not mit_betraegen:
            return None
        return vorzeichen * belegbetraege(beleg, kunde, multiplikatoren)[1]

    dokumente = []
    for r in invoices:
        dokumente.append({
            "id": r.get("id"), "type": "invoice", "number": r.get("invoice_number"),
            "_dt": belegdatum(r, "invoice_date"), "status": r.get("status"),
            "amount": betrag(r),
            "description": f"Rechnung {r.get('invoice_number')}",
        })
    for g in credit_notes:
        dokumente.append({
            "id": g.get("id"), "type": "credit_note", "number": g.get("credit_note_number"),
            "_dt": belegdatum(g, "credit_date"), "status": g.get("status"),
            "amount": betrag(g, -1),
            "description": f"Gutschrift {g.get('credit_note_number')}",
        })
    for p in packing_lists:
        dokumente.append({
            "id": p.get("id"), "type": "packing_list", "number": p.get("packing_list_number"),
            "_dt": _parse_dt(p.get("created_at")), "status": "completed",
            "amount": 0 if mit_betraegen else None,
            "description": f"Pickliste {p.get('packing_list_number')}",
        })
    # Sortiert ueber das angeglichene Datum: Text und datetime gemischt warf
    # vorher einen TypeError, ein fehlendes Datum steht unten.
    unten = datetime.min.replace(tzinfo=timezone.utc)
    dokumente.sort(key=lambda d: d["_dt"] or unten, reverse=True)
    for d in dokumente:
        d["date"] = _iso(d.pop("_dt"))
    return dokumente
