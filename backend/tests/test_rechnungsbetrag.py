"""Der Rechnungsbetrag kommt aus dem Vorgang (CLAUDE.md §5.4, §5.6).

Reine Unit-Tests: keine laufende API, keine Datenbank, **kein `send-email`**
(CLAUDE.md §5.9). Geprueft wird die Aufloesung des Positionspreises — und dass
die drei Stellen, die eine Rechnung aus einem Vorgangsbeleg bauen, sie auch
benutzen statt wieder selbst zu rechnen.

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md §8).
"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from utils.pricing import (  # noqa: E402
    approved_price_per_1000, calculate_item_total, invoice_position_price,
    positions_without_price, selected_variant,
)


def staffel(menge, vk, basis=False, **extra):
    return {"quantity": menge, "selected_vk_per_1000": vk, "is_base": basis, **extra}


# ---------------------------------------------------------------------------
# Der hinterlegte Gesamtbetrag
# ---------------------------------------------------------------------------

def test_preis_nur_als_gesamtbetrag_geht_nicht_verloren():
    """Der Fall, der die Rechnung auf 0 EUR fallen liess.

    Sammelbestellung, Lagerware und Festpreise fuehren den Preis als
    ``total_price`` und lassen ``price_per_1000`` leer. Die
    Auftragsbestaetigung zeigte 400 EUR (``calculate_item_total`` faellt auf
    ``total_price`` zurueck), die Rechnung 0 EUR — nachgewiesen an 16 echten
    Belegen zweier Datenbestaende.
    """
    position = {"quantity": 5000, "price_per_1000": 0, "total_price": 400.0}
    assert calculate_item_total(position, "approved") == 400.0
    assert invoice_position_price(position) == (80.0, 400.0)


def test_teilmenge_rechnet_aus_dem_zurueckgerechneten_preis():
    """Der Lieferschein berechnet, was rausgegangen ist — nicht die Bestellmenge."""
    position = {"quantity": 5000, "price_per_1000": 0, "total_price": 400.0}
    assert invoice_position_price(position, 2500) == (80.0, 200.0)


def test_krummer_betrag_kommt_auf_den_cent_wieder_heraus():
    """Der zurueckgerechnete Preis darf den Betrag nicht verschieben.

    Sonst nennten zwei Belege zum selben Auftrag verschiedene Summen.
    """
    position = {"quantity": 3000, "price_per_1000": 0, "total_price": 400.01}
    _preis, betrag = invoice_position_price(position)
    assert betrag == 400.01


def test_ein_veralteter_gesamtbetrag_wird_nicht_weitergetragen():
    """**Erst rechnen, dann der hinterlegte Betrag** — dieselbe Reihenfolge wie
    in :func:`calculate_item_total`.

    Echte Belege tragen ein ``total_price``, das eine spaetere Mengenaenderung
    laengst ueberholt hat: 20.000 Stueck zu 150 EUR/1.000 sind 3.000 EUR, im
    Feld stehen noch 2.000. Die Auftragsbestaetigung zeigt 3.000 — wer hier den
    hinterlegten Betrag bevorzugte, stellte 1.000 EUR zu wenig in Rechnung.
    Nachgestellt nach AB-2026-00009; in beiden Datenbestaenden betraf das die
    grosse Mehrheit der Belege.
    """
    position = {"quantity": 20000, "price_per_1000": 150.0, "total_price": 2000.0}
    assert calculate_item_total(position, "approved") == 3000.0
    assert invoice_position_price(position) == (150.0, 3000.0)


# ---------------------------------------------------------------------------
# Die freigegebene Staffel
# ---------------------------------------------------------------------------

def test_die_freigegebene_staffel_schlaegt_den_flachen_preis():
    """Das flache ``price_per_1000`` ist die **Basis**variante.

    Die Freigabe schreibt den gewaehlten Preis nie dorthin zurueck
    (`ApprovalModal` setzt nur ``selected_quantity``). Wer 20.000 zu 95 EUR
    freigibt, bekam die Rechnung zu 120 EUR — 500 EUR zu viel.
    """
    position = {
        "quantity": 10000, "selected_quantity": 20000, "price_per_1000": 120.0,
        "variants": [staffel(10000, 120.0, basis=True), staffel(20000, 95.0)],
    }
    assert invoice_position_price(position) == (95.0, 1900.0)


def test_vk_nur_an_der_verkauften_staffel():
    """Der Verkaeufer bepreist oft nur die Staffel, die wirklich rausgeht."""
    position = {
        "quantity": 10000, "selected_quantity": 20000, "price_per_1000": 0,
        "variants": [staffel(10000, None, basis=True), staffel(20000, 95.0)],
    }
    assert invoice_position_price(position) == (95.0, 1900.0)


def test_gleiche_menge_zweimal_entscheidet_die_spezifikation():
    """Dieselbe Auswahl wie in `convert-to-purchase-order`.

    Sonst meinten Bestellung und Rechnung verschiedene Varianten.
    """
    position = {
        "quantity": 5000, "selected_quantity": 5000,
        "material": "PE", "print_sides": "1", "color_count": 4,
        "variants": [
            staffel(5000, 80.0, material="PP"),
            staffel(5000, 95.0, material="PE", print_sides="1", color_count=4),
        ],
    }
    assert selected_variant(position)["selected_vk_per_1000"] == 95.0
    assert invoice_position_price(position) == (95.0, 475.0)


def test_ohne_freigabe_gilt_die_basisvariante():
    position = {
        "quantity": 10000, "price_per_1000": 0,
        "variants": [staffel(20000, 95.0), staffel(10000, 120.0, basis=True)],
    }
    assert invoice_position_price(position) == (120.0, 1200.0)


# ---------------------------------------------------------------------------
# Was ausdruecklich keine Preisquelle ist
# ---------------------------------------------------------------------------

def test_der_verkaufspreis_schlaegt_das_flache_feld():
    """Sonst stuende bei Altbestand der **Einkaufspreis** auf der Kundenrechnung.

    ``convert_purchase_inquiry_to_sales_quote`` schrieb bis 2026-11-25 den EK
    nach ``price_per_1000`` und legte den VK daneben in
    ``sales_price_per_1000``. Neue Positionen tragen den VK in
    ``price_per_1000`` (``build_quote_item``, CLAUDE.md §5.1b, geprueft in
    ``test_ea_angebot_vk.py``); alte Belege mit beiden Feldern gibt es weiter -
    die Reihenfolge muss bleiben, sonst berechnet die Rechnung die eigene
    Marge mit.
    """
    position = {"quantity": 10000, "price_per_1000": 60.0,
                "sales_price_per_1000": 100.0, "purchase_price_per_1000": 60.0}
    assert invoice_position_price(position) == (100.0, 1000.0)


def test_unit_price_ist_keine_quelle():
    """``unit_price`` ist der Preis je **Stueck** — als Rueckfall ein Faktor 1.000.

    Er stand vorher in allen drei Bauern als zweite Quelle hinter
    ``price_per_1000``. Eine Rechnung ueber ein Tausendstel des Betrags faellt
    niemandem vor dem Versand auf.
    """
    position = {"quantity": 10000, "price_per_1000": 0, "unit_price": 0.12}
    assert approved_price_per_1000(position) == 0.0
    assert invoice_position_price(position) == (0.0, 0.0)


@pytest.mark.parametrize("position", [
    {},
    {"quantity": 0, "price_per_1000": 100.0},
    {"quantity": 1000},
    {"quantity": 1000, "price_per_1000": None, "total_price": None},
])
def test_kein_preis_gibt_null_und_keinen_fehler(position):
    """Die Vorbelegung bricht nicht ab — sie meldet (siehe unten)."""
    assert invoice_position_price(position)[1] == 0.0


def test_kaputte_werte_werfen_nicht():
    """Altbelege tragen Zahlen gelegentlich als Zeichenkette."""
    assert invoice_position_price({"quantity": "abc", "price_per_1000": "x"}) == (0.0, 0.0)


# ---------------------------------------------------------------------------
# Die Meldung
# ---------------------------------------------------------------------------

def test_positionen_ohne_preis_werden_benannt():
    """Still 0 EUR waere der eigentliche Schaden.

    Gebucht ist eine Rechnung nicht mehr aenderbar (CLAUDE.md §5.6a) — es muss
    **vor** dem Versand auffallen, nicht beim Kunden.
    """
    fehlend = positions_without_price([
        {"position_number": 1, "article_name": "Beutel", "price_per_1000": 100.0, "quantity": 1000},
        {"position_number": 2, "article_name": "Folie", "quantity": 1000},
        {"position_number": 3, "article_name": "Karton", "total_price": 50.0},
    ])
    assert len(fehlend) == 1
    assert "Pos. 2" in fehlend[0] and "Folie" in fehlend[0]


def test_ohne_positionsnummer_zaehlt_die_reihenfolge():
    """Die gebauten Rechnungspositionen tragen keine Nummer — die Reihenfolge
    im Formular ist dann die Auskunft."""
    fehlend = positions_without_price([{"article_name": "Erste"}, {"article_name": "Zweite"}])
    assert fehlend == ["Pos. 1 – Erste", "Pos. 2 – Zweite"]


# ---------------------------------------------------------------------------
# Die Regel selbst: eine Formel, nicht vier
# ---------------------------------------------------------------------------

#: Die drei Stellen, die eine Rechnung aus einem Vorgangsbeleg bauen.
AUFRUFER = {
    "routes/invoices.py": ("prefill_invoice_from_delivery_note",
                           "prefill_invoice_from_order_confirmation"),
    "routes/warehouse.py": ("_auto_create_outgoing_invoice",),
}

#: Die Bausteine, ueber die sie ihre Positionen seit 2026-12-09 bauen
#: (`helpers/rechnungsentwurf`). Dort wird der Preis geholt.
BAUER = {
    "routes/helpers/rechnungsentwurf.py": ("position_aus_ab", "position_aus_versand"),
}

#: Welcher Aufrufer welchen Baustein benutzen muss.
BAUSTEINE = {
    "prefill_invoice_from_delivery_note": ("position_aus_versand(", "position_aus_ab("),
    "prefill_invoice_from_order_confirmation": ("position_aus_ab(",),
    # Seit 2026-12-09 dieselben Bausteine wie die Vorbelegung aus dem Lieferschein.
    "_auto_create_outgoing_invoice": ("position_aus_versand(", "position_aus_ab("),
}

#: Eine eigene Preisformel. Genau das stand dort dreimal nebeneinander.
EIGENE_FORMEL = re.compile(r"/\s*1000\s*\)?\s*\*\s*p", re.IGNORECASE)


def _funktion(quelle: str, name: str) -> str:
    """Der Rumpf einer Funktion, bis zur naechsten auf gleicher Ebene."""
    zeilen = quelle.splitlines()
    start = next(i for i, z in enumerate(zeilen)
                 if z.startswith("def " + name + "(") or z.startswith("async def " + name + "("))
    rumpf = []
    for zeile in zeilen[start + 1:]:
        if zeile and not zeile[0].isspace() and not zeile.startswith(")"):
            break
        rumpf.append(zeile)
    return "\n".join(rumpf)


@pytest.mark.parametrize("datei,funktionen", list(BAUER.items()))
def test_kein_bauer_rechnet_den_preis_selbst(datei, funktionen):
    """Der Sucher, der den Fehler nicht zurueckkommen laesst.

    Alle drei rechneten ``Menge / 1000 * price_per_1000`` selbst — und jede
    Formel uebersah etwas anderes. Der Preis gehoert in
    ``utils/pricing.invoice_position_price``; wer hier wieder eine eigene
    aufschreibt, faellt auf.
    """
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    for name in funktionen:
        rumpf = _funktion(quelle, name)
        assert "invoice_position_price(" in rumpf, datei + "::" + name + " holt den Preis nicht"
        codezeilen = [z for z in rumpf.splitlines() if not z.lstrip().startswith("#")]
        treffer = EIGENE_FORMEL.findall("\n".join(codezeilen))
        assert not treffer, datei + "::" + name + " rechnet den Preis wieder selbst"


@pytest.mark.parametrize("datei,funktionen", list(AUFRUFER.items()))
def test_die_aufrufer_bauen_ueber_den_baustein(datei, funktionen):
    """Die drei Wege holen ihre Positionen aus `helpers/rechnungsentwurf` und
    schreiben weder Preis noch Steuersatz noch einmal selbst hin."""
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    for name in funktionen:
        rumpf = _funktion(quelle, name)
        for aufruf in BAUSTEINE[name]:
            assert aufruf in rumpf, datei + "::" + name + " baut an " + aufruf + " vorbei"
        codezeilen = "\n".join(z for z in rumpf.splitlines() if not z.lstrip().startswith("#"))
        assert "invoice_position_price(" not in codezeilen, name + " holt den Preis neben dem Baustein"
        assert not EIGENE_FORMEL.findall(codezeilen), name + " rechnet den Preis wieder selbst"
        assert '"tax_rate"' not in codezeilen, name + " setzt den Steuersatz neben dem Baustein"
        assert '"price_per_1000"' not in codezeilen.replace('item.get("price_per_1000")', "")


def test_die_klischeekosten_kommen_im_formular_an():
    """Das Backend lieferte sie, das Formular liess sie fallen.

    Klischeekosten sind Teil des Nettobetrags (CLAUDE.md §5.4) und stehen auf
    dem PDF als eigene Zeile. Die Vorbelegung uebernahm sieben Felder und
    ``cliche_costs`` war keines davon — die Rechnung war still um genau diesen
    Betrag niedriger als die Auftragsbestaetigung.
    """
    tab = (BACKEND.parent / "frontend" / "src" / "components" / "accounting" /
           "OutgoingInvoicesTab.js").read_text(encoding="utf-8")
    assert "'cliche_costs'" in tab and "'color_count'" in tab
    # Beide Vorbelegungen gehen ueber dieselbe Uebernahme
    assert tab.count("map(positionAusVorgang)") == 2
    # und melden beide, was ohne Preis blieb
    assert tab.count("meldeFehlendePreise(d.positions_without_price)") == 2
