"""`color_count` ist ein Optionswert, keine Zahl (CLAUDE.md §5.1, §5.4).

Reine Unit-Tests: keine laufende API, keine Datenbank, **kein `send-email`**
(CLAUDE.md §5.9).

Hintergrund: Die Farbanzahl kommt aus Einstellungen → Produkt und darf ein
Kuerzel sein — in der Praxis stehen dort `fz` und `fz2`. Alle Modelle fuehren
das Feld als `str`; `models/invoice.py` fuehrte es als `int`. Damit scheiterte
`Invoice(**dokument)` an jedem Beleg mit einem solchen Kuerzel, und die
Rechnungsliste liess ihn **stumm** verschwinden: die Rechnung war angelegt, im
System aber nicht zu sehen. Der Befund lautete deshalb „aus dem Warenausgang
wird keine Rechnung erstellt".

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md §8).
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from models.invoice import Invoice, InvoiceItem, InvoiceItemCreate  # noqa: E402
from utils.pricing import calculate_item_cliche, resolve_cliche_multiplier  # noqa: E402


#: Die in dieser Installation gepflegten Optionen. Keine davon ist eine Zahl.
ECHTE_OPTIONEN = ("fz", "fz2")


@pytest.mark.parametrize("wert", ECHTE_OPTIONEN + ("4", "10", None))
def test_die_rechnungsposition_nimmt_den_optionswert(wert):
    """Was im Angebot steht, muss auch in der Rechnung stehen duerfen."""
    assert InvoiceItem(article_name="Beutel", color_count=wert).color_count == wert
    assert InvoiceItemCreate(article_name="Beutel", color_count=wert).color_count == wert


def test_eine_rechnung_mit_kuerzel_laesst_sich_lesen():
    """Der eigentliche Schaden.

    Die Rechnungsliste haengt an einem `response_model`; schlaegt
    `Invoice(**dokument)` fehl, faellt der Eintrag aus der Antwort — ohne
    Fehlermeldung, ohne Luecke, ohne irgendetwas ausser einer Zeile im
    Serverlog. Nachgestellt nach INV-2026-00001 und INV-2026-00003.
    """
    dokument = {
        "invoice_number": "INV-2026-00003",
        "invoice_type": "outgoing",
        "customer_id": "k1",
        "customer_name": "Probe GmbH",
        "items": [{"article_name": "Headerbeutel", "quantity": 19000,
                   "price_per_1000": 18.0, "total_price": 342.0,
                   "color_count": "fz", "tax_rate": 19.0}],
        "due_date": "2026-10-18T00:00:00+00:00",
        "created_by": "u1",
    }
    rechnung = Invoice(**dokument)
    assert rechnung.items[0].color_count == "fz"


def test_alle_modelle_fuehren_das_feld_gleich():
    """Ein einziges abweichendes Modell genuegte fuer den Ausfall.

    Der Wert laeuft durch die ganze Belegkette — Angebot, Auftragsbestaetigung,
    Bestellung, Rechnung. Wer ihn unterwegs anders typisiert, bricht genau an
    der Stelle, an der der Beleg gelesen wird.
    """
    import models.article
    import models.common
    import models.purchase
    import models.sales
    import models.invoice

    abweichend = []
    for modul in (models.article, models.common, models.purchase,
                  models.sales, models.invoice):
        for name in dir(modul):
            klasse = getattr(modul, name)
            felder = getattr(klasse, "model_fields", None)
            if not isinstance(felder, dict) or "color_count" not in felder:
                continue
            annotation = str(felder["color_count"].annotation)
            if "str" not in annotation:
                abweichend.append(f"{modul.__name__}.{name}: {annotation}")
    assert not abweichend, "color_count nicht als Optionswert typisiert: " + ", ".join(abweichend)


def test_der_klischee_faktor_haengt_am_optionswert():
    """Genau deshalb muss das Kuerzel bis in die Rechnung durchkommen.

    `fz2` traegt in dieser Installation den Faktor 2. Ginge der Wert unterwegs
    verloren oder liesse er sich nicht speichern, waeren die Klischeekosten der
    Rechnung nur halb so hoch wie die der Auftragsbestaetigung.
    """
    faktoren = {"fz": None, "fz2": 2}
    assert resolve_cliche_multiplier("fz2", faktoren) == 2
    assert resolve_cliche_multiplier("fz", faktoren) == 1
    position = {"cliche_costs": 250.0, "color_count": "fz2"}
    assert calculate_item_cliche(position, faktoren) == 500.0


def test_die_liste_meldet_unlesbare_belege():
    """Ein verschluckter Beleg muss sichtbar sein.

    Ein Platzhalter geht wegen des `response_model` nicht (die ganze Liste
    scheiterte mit 500), die **Zahl** im Antwortkopf geht. Ohne sie sucht
    niemand eine Rechnung, die er nicht vermisst.
    """
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    assert 'antwort.headers["X-Unreadable-Count"]' in quelle
    server = (BACKEND / "server.py").read_text(encoding="utf-8")
    assert "X-Unreadable-Count" in server, "Header nicht in expose_headers (CORS)"
    tab = (BACKEND.parent / "frontend" / "src" / "components" / "accounting" /
           "OutgoingInvoicesTab.js").read_text(encoding="utf-8")
    assert "x-unreadable-count" in tab, "die Oberflaeche sagt es nicht weiter"
