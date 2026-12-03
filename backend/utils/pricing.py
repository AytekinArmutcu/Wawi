"""
Shared pricing and total calculation utilities.
Used by sales routes and PDF service to avoid duplicated pricing logic.
"""
import math
import re

from .preiszeilen import angebotene_zeilen, angebotsbasis, gewaehlte_zeile


# ---------------------------------------------------------------------------
# Klischeekosten
# ---------------------------------------------------------------------------
# Klischees (Druckplatten) fallen je Farbe an. Der am Beleg erfasste
# `cliche_costs` ist der Grundbetrag je Klischee; multipliziert wird mit dem
# Faktor der Farbanzahl-Option (Einstellungen → Produkt).
#
# `multipliers` ist ein flaches {color_count_value: faktor}; geladen wird es über
# routes/helpers/pricing.py::load_cliche_multipliers, damit dieses Modul eine
# reine Rechenbibliothek ohne DB-Zugriff bleibt.
#
# Spiegelbild im Frontend: frontend/src/utils/clicheCosts.js


def resolve_cliche_multiplier(color_count, multipliers: dict = None) -> int:
    """Faktor zu einer Farbanzahl. Ohne Treffer oder ohne gepflegten Wert: 1."""
    if not multipliers or color_count in (None, ""):
        return 1
    raw = multipliers.get(str(color_count))
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return 1
    return value if value >= 1 else 1


def calculate_item_cliche(item: dict, multipliers: dict = None) -> float:
    """Effektive Klischeekosten einer Position (Grundbetrag × Faktor)."""
    if item.get("approved") is False:
        return 0.0
    base = float(item.get("cliche_costs") or 0)
    if not base:
        return 0.0
    return round(base * resolve_cliche_multiplier(item.get("color_count"), multipliers), 2)


def sum_cliche(items: list, multipliers: dict = None) -> float:
    """Effektive Klischeekosten aller Positionen."""
    return round(sum(calculate_item_cliche(it, multipliers) for it in (items or [])), 2)


def effective_quantity(item: dict) -> int:
    """Die **freigegebene** Menge einer Position.

    Bei der Freigabe wählt man eine der Staffelmengen; sie landet in
    ``selected_quantity``, während ``quantity`` die ursprünglich angebotene
    Basismenge bleibt. Wer danach ``quantity`` liest, arbeitet mit der falschen
    Zahl — genau das ließ Bestellung, Produktionsplan und Auftragsbestätigung
    eine andere Menge zeigen als freigegeben wurde.

    ``calculate_item_total`` rechnete schon immer so; alle übrigen Stellen
    ziehen die Menge jetzt ebenfalls hierüber.
    """
    selected = item.get("selected_quantity")
    if selected not in (None, ""):
        try:
            return int(selected)
        except (TypeError, ValueError):
            pass
    try:
        return int(item.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0


def calculate_item_total(item: dict, quote_status: str = None) -> float:
    """Calculate total_price for a quote/order item, considering variants and approval status.

    For quotes with variants (nur **angebotene** Zeilen zaehlen, ``is_offered``
    nicht ``False`` - seit 2026-11-27, Preis je Kombination):
    - Before approval (draft/sent): die Basiszeile unter den angebotenen
      (`utils.preiszeilen.angebotsbasis`: ``is_base``, sonst Hauptauswahl mit
      der Basismenge, sonst die erste angebotene)
    - After approval (approved/ordered): die gewaehlte Zeile
      (`utils.preiszeilen.gewaehlte_zeile`: Menge, dann Material mit Staerke
      und Verbund, Optik und Druck). Bis 2026-11-27 galt die **erste** Zeile
      der Menge - nach der Freigabe einer Material-Alternative also das
      Hauptmaterial. Gibt es zur freigegebenen Menge keine Zeile, rechnet die
      Summe wie bisher mit der ersten (angebotenen) Zeile weiter.
    Fuer Altbestand (alle Zeilen angeboten, eine mit ``is_base``) dieselbe
    Zeile wie vorher (`tests/test_angebot_summe_angeboten.py`).
    """
    if item.get("approved") is False:
        return 0.0

    selected_qty = item.get("selected_quantity")

    variants = item.get("variants", [])
    if variants:
        is_approved = quote_status in ("approved", "ordered")
        angeboten = angebotene_zeilen(item)
        if not angeboten:
            # Keine Zeile angeboten: nichts, das zaehlt.
            return 0.0

        if is_approved and selected_qty:
            # Nach Freigabe: die gewaehlte Zeile (Rueckfall: erste angebotene)
            target_variant = gewaehlte_zeile(item) or angeboten[0]
        else:
            # Vor Freigabe: Basiszeile unter den angebotenen
            target_variant = angebotsbasis(item) or angeboten[0]

        vk = float(target_variant.get("selected_vk_per_1000") or 0)
        qty = float(target_variant.get("quantity") or 0)
        if vk and qty:
            return round(vk * qty / 1000, 2)
        return 0.0

    price_per_1000 = float(item.get("price_per_1000") or 0)
    quantity = float(selected_qty if selected_qty is not None else item.get("quantity") or 0)
    if price_per_1000 and quantity:
        return round(price_per_1000 * quantity / 1000, 2)
    return float(item.get("total_price") or 0)


# ---------------------------------------------------------------------------
# Der Preis, mit dem eine Rechnung aus dem Vorgang entsteht
# ---------------------------------------------------------------------------
# Drei Stellen bauen eine Rechnung aus einem Vorgangsbeleg: die Vorbelegung aus
# der Auftragsbestaetigung, die aus dem Lieferschein und die automatische
# Rechnung beim Warenausgang. Alle drei rechneten bis 2026-09-18 selbst
# ``Menge / 1000 * price_per_1000`` — und verloren dabei den Betrag:
#
# * **Der hinterlegte Gesamtbetrag wurde weggeworfen.** Steht der Preis nur als
#   ``total_price`` an der Position (Sammelbestellung, Lagerware, Festpreis),
#   ist ``price_per_1000`` null und die Rechnungszeile wurde **0 EUR** — waehrend
#   die Auftragsbestaetigung den richtigen Betrag zeigte, weil
#   :func:`calculate_item_total` auf ``total_price`` zurueckfaellt.
# * **Die freigegebene Staffel wurde nicht gesehen.** Der wirkliche VK steht in
#   der Variante zur freigegebenen Menge (``selected_vk_per_1000``). Das flache
#   ``price_per_1000`` ist die **Basis**variante — die Freigabe schreibt den
#   gewaehlten Preis nie dorthin zurueck (`ApprovalModal` setzt nur
#   ``selected_quantity``). Wer eine andere Staffel freigibt als die Basis,
#   bekam die Rechnung zum falschen Preis je 1.000.
#
# Deshalb gibt es hier **eine** Aufloesung, und die drei Stellen benutzen sie.
# ``utils/tax.document_totals`` rechnet danach ohnehin auf denselben
# Positionsfeldern — PDF, ZUGFeRD-XML und DATEV stimmen damit automatisch.


def selected_variant(item: dict) -> dict | None:
    """Die Variante, die verkauft wurde — oder ``None`` ohne Varianten.

    Seit 2026-11-27 nur noch der alte Name fuer
    `utils.preiszeilen.gewaehlte_zeile` - die eine Regel, nach der auch
    Summe (:func:`calculate_item_total`), Bestellung
    (``sales.py::convert-to-purchase-order``) und Laufzettel die Zeile
    waehlen: ohne Freigabe die Basiszeile, sonst die Zeile der freigegebenen
    Menge mit dem Material der Position (Staerke und Verbund eingeschlossen),
    ``None``, wenn es zur Menge keine Zeile gibt.
    """
    return gewaehlte_zeile(item)


def approved_price_per_1000(source: dict) -> float:
    """Der VK je 1.000 Stueck einer Position — in der Reihenfolge der Wahrheit.

    1. die **freigegebene Variante** (``selected_vk_per_1000``),
    2. ``sales_price_per_1000`` — das Feld sagt ausdruecklich „Verkaufspreis",
    3. das flache ``price_per_1000`` der Position,
    4. zurueckgerechnet aus dem hinterlegten ``total_price``.

    **Der Verkaufspreis steht vor dem flachen Feld** - wegen des Altbestands:
    ``convert_purchase_inquiry_to_sales_quote`` schrieb bis 2026-11-25 den
    **Einkaufspreis** nach ``price_per_1000`` und legte den VK daneben in
    ``sales_price_per_1000``. Seitdem steht auch dort der VK in
    ``price_per_1000`` (``build_quote_item``, CLAUDE.md §5.1b), und neue
    Angebotspositionen tragen kein ``sales_price_per_1000`` mehr. Wer die
    Reihenfolge dreht, stellt bei alten Belegen, die das Feld noch tragen,
    den Einkaufspreis in Rechnung.

    ``unit_price`` ist dagegen bewusst **keine** Quelle: das ist der Preis je
    **Stueck** und war als Rueckfall ein Faktor 1.000 — eine Rechnung ueber ein
    Tausendstel des Betrags faellt niemandem vor dem Versand auf.

    ``0.0`` heisst „zu dieser Position gibt es keinen Preis". Das ist eine
    Aussage, kein Betrag — die Aufrufer melden sie (siehe
    :func:`positions_without_price`), statt stillschweigend 0 EUR zu berechnen.
    """
    variante = selected_variant(source)
    if variante:
        try:
            vk = float(variante.get("selected_vk_per_1000") or 0)
        except (TypeError, ValueError):
            vk = 0.0
        if vk:
            return vk

    for feld in ("sales_price_per_1000", "price_per_1000"):
        try:
            flach = float(source.get(feld) or 0)
        except (TypeError, ValueError):
            flach = 0.0
        if flach:
            return flach

    basis = effective_quantity(source)
    try:
        gespeichert = float(source.get("total_price") or 0)
    except (TypeError, ValueError):
        gespeichert = 0.0
    if basis and gespeichert:
        return round(gespeichert / basis * PRICE_BASIS_QUANTITY, 4)
    return 0.0


def invoice_position_price(source: dict, quantity=None) -> tuple:
    """``(preis_je_1000, nettobetrag)`` einer Rechnungsposition.

    ``source`` ist die Position des Vorgangsbelegs (Angebot,
    Auftragsbestaetigung). ``quantity`` ist die Menge, die **berechnet** wird —
    aus dem Lieferschein bzw. der Kommissionierung die tatsaechlich versandte.
    Ohne Angabe gilt die freigegebene Menge der Position
    (:func:`effective_quantity`).

    Preis **und** Betrag kommen zusammen zurueck, damit keine Aufrufstelle den
    einen aus dem anderen neu rechnet — genau daraus entstanden die drei
    verschiedenen Formeln.

    Die Reihenfolge ist dieselbe wie in :func:`calculate_item_total`: **erst
    rechnen, dann der hinterlegte Betrag**. Umgekehrt herum truege die Rechnung
    einen veralteten ``total_price`` weiter, den eine spaetere Mengen- oder
    Preisaenderung an der Position laengst ueberholt hat — und waere damit eine
    andere als die Auftragsbestaetigung, die genauso rechnet.
    """
    basis = effective_quantity(source)
    if quantity is None:
        menge = float(basis)
    else:
        try:
            menge = float(quantity or 0)
        except (TypeError, ValueError):
            menge = 0.0

    preis = approved_price_per_1000(source)
    try:
        gespeichert = float(source.get("total_price") or 0)
    except (TypeError, ValueError):
        gespeichert = 0.0

    if menge and preis:
        return preis, round(menge / PRICE_BASIS_QUANTITY * preis, 2)
    # Ohne Preis bleibt der hinterlegte Betrag — aber nur fuer die Menge, zu der
    # er erfasst wurde. Auf eine Teillieferung laesst er sich nicht uebertragen.
    if gespeichert and menge and basis and menge == float(basis):
        return preis, round(gespeichert, 2)
    return preis, 0.0


def _vk(variante) -> float:
    try:
        return float((variante or {}).get("selected_vk_per_1000") or 0)
    except (TypeError, ValueError):
        return 0.0


def ohne_verkaufspreis(item: dict) -> bool:
    """Fehlt der Angebotsposition der Verkaufspreis, zu dem sie berechnet wird?

    * **Nach der Freigabe** (``selected_quantity`` gesetzt) bei einer Position
      mit Varianten: die gewaehlte Variante (`selected_variant`) braucht einen
      VK. Hat die freigegebene Staffel keinen, waere die Rechnung falsch - auch
      wenn eine andere Staffel einen hat.
    * **Sonst**: kein VK aus der Basis-Variante, kein ``sales_price_per_1000``
      (Altbestand), kein ``price_per_1000`` und keine Variante mit VK
      (``approved_price_per_1000`` plus die uebrigen Varianten). Fehlt vor der
      Freigabe nur der Preis einzelner Staffeln, ist das keine Position ohne
      VK - das meldet die Detailseite (``staffelnOhnePreis``).

    Nicht angebotene Preiszeilen (``is_offered: False``) zaehlen nirgends -
    sie verlangen keinen VK und geben keinen.

    Abgewaehlte Positionen (``approved is False``) zaehlen nicht. Lagerware
    zaehlt seit 2026-11-26 wie jede Position: ihr Festpreis steht in
    ``price_per_1000`` (Varianten hat sie keine, CLAUDE.md 5.5c), und ein
    Stammsatz ohne Preis gab bis dahin eine Lagerware-Position zu 0 frei.
    Gespiegelt in ``frontend/src/components/sales/quote/verkaufspreis.js``.
    """
    if not isinstance(item, dict) or item.get("approved") is False:
        return False
    varianten = [v for v in (item.get("variants") or []) if isinstance(v, dict)]
    if varianten and item.get("selected_quantity") not in (None, ""):
        return not _vk(selected_variant(item)) > 0
    if approved_price_per_1000(item) > 0:
        return False
    # Nur angebotene Zeilen: eine nicht angebotene verlangt keinen VK und
    # gibt auch keinen (seit 2026-11-27, Preis je Kombination).
    return not any(_vk(v) > 0 for v in varianten if v.get("is_offered") is not False)


def positionen_ohne_verkaufspreis(items: list) -> list:
    """Die Positionsnummern der Positionen ohne Verkaufspreis
    (:func:`ohne_verkaufspreis`), in Belegreihenfolge."""
    return [item.get("position_number") or nummer
            for nummer, item in enumerate(items or [], start=1)
            if ohne_verkaufspreis(item)]


def ohne_menge(item: dict) -> bool:
    """Fehlt der Angebotsposition die Menge, zu der sie berechnet wird?

    Ja, wenn die wirksame Menge (:func:`effective_quantity`: freigegebene,
    sonst angebotene) nicht ueber 0 liegt. Abgewaehlte Positionen
    (``approved is False``) zaehlen nicht; Lagerware zaehlt wie jede Position.

    Fundament fuer „Preis je Kombination“ (CLAUDE.md 5.4): Preiszeilen gibt es
    kuenftig auch ohne Menge, und ein Angebot ohne Menge soll nicht freigegeben,
    versendet oder bestaetigt werden - an denselben Stellen wie
    :func:`ohne_verkaufspreis` (`routes/sales.assert_mengen`, seit Schritt C:
    Freigabe, Versand, ``convert-to-confirmation``). Gespiegelt in
    ``frontend/src/components/sales/quote/verkaufspreis.js`` (``ohneMenge``).
    """
    if not isinstance(item, dict) or item.get("approved") is False:
        return False
    return effective_quantity(item) <= 0


def positionen_ohne_menge(items: list) -> list:
    """Die Positionsnummern der Positionen ohne Menge (:func:`ohne_menge`),
    in Belegreihenfolge."""
    return [item.get("position_number") or nummer
            for nummer, item in enumerate(items or [], start=1)
            if ohne_menge(item)]


def positions_without_price(items: list) -> list:
    """Die Positionen ohne auffindbaren Preis, als Klartext fuer die Meldung.

    Eine Rechnung entsteht trotzdem — wer kommissioniert hat, soll nicht vor
    einem Abbruch stehen, und der Preis laesst sich im Formular nachtragen.
    Aber sie darf nicht **unbemerkt** ueber 0 EUR lauten: das faellt sonst erst
    beim Kunden auf, und eine gebuchte Rechnung ist nicht mehr aenderbar
    (CLAUDE.md 5.6a).
    """
    fehlend = []
    for nummer, item in enumerate(items or [], start=1):
        if not isinstance(item, dict):
            continue
        if float(item.get("total_price") or 0):
            continue
        if approved_price_per_1000(item):
            continue
        name = item.get("article_name") or item.get("description") or "Position"
        fehlend.append(f"Pos. {item.get('position_number') or nummer} – {name}")
    return fehlend


def recalculate_totals(items: list, tax_rate: float = 0.19, quote_status: str = None,
                       cliche_multipliers: dict = None, customer: dict = None,
                       transport_costs=0) -> tuple:
    """Recalculate subtotal, tax and total for a list of items.
    Returns (subtotal, tax_amount, total_amount).

    Args:
        items: List of quote/order items
        tax_rate: Tax rate (default 19%)
        quote_status: Quote status for variant selection logic (approved/ordered uses selected variant)
        cliche_multipliers: {color_count: faktor} für die Klischeekosten
        customer: Kunde des Belegs — entscheidet über den Steuerfall

    Klischeekosten sind Teil des Nettobetrags – sie stecken bewusst NICHT in
    ``calculate_item_total``, weil das PDF sie als eigene Positionszeile rendert
    und sie sonst doppelt zählen würde.

    **Die Fracht ebenso** (seit 2026-09-18). Sie kommt als Parameter, weil sie
    ein Belegfeld ist und keine Position. Zu übergeben ist der **berechenbare**
    Betrag aus :func:`frachtbetrag` — nicht ``transport_costs`` roh: bei einer
    Frei-Haus-Lieferung steht dort weiter der Preis des Spediteurs.

    **Der Kunde entscheidet über die Steuer** (AUDIT.md #17). Ohne ihn galten
    hier pauschal 19 %: ein steuerfreier EU-Kunde bekam ein Angebot mit
    ausgewiesener Mehrwertsteuer und danach eine Rechnung ohne — zwei
    verschiedene Endbeträge zum selben Auftrag. Ist ``customer`` übergeben,
    kommt der Satz aus :func:`utils.tax.resolve_tax_case`, also aus derselben
    Regel wie Rechnung, ZUGFeRD-XML und DATEV.

    ``customer=None`` bleibt der Regelsatz. Das ist die richtige Antwort für
    Belege **ohne** Kundenbezug — die Bestellung geht an einen Lieferanten, dort
    sagt ``is_vat_free`` des Kunden nichts aus.
    """
    goods = sum(calculate_item_total(item, quote_status) for item in items)
    try:
        fracht = round(float(transport_costs or 0), 2)
    except (TypeError, ValueError):
        fracht = 0.0
    subtotal = round(goods + sum_cliche(items, cliche_multipliers) + max(fracht, 0.0), 2)
    satz = tax_rate
    if customer is not None:
        from .tax import resolve_tax_case
        satz = resolve_tax_case(round(tax_rate * 100, 2), customer).rate / 100
    tax_amount = round(subtotal * satz, 2)
    total_amount = round(subtotal + tax_amount, 2)
    return subtotal, tax_amount, total_amount


#: Steuersatz der Bestellung an einen nicht steuerfreien Lieferanten.
BESTELL_STEUERSATZ = 19.0


def bestellposition_betrag(menge, ek_per_1000) -> float:
    """Betrag einer Bestellposition: Menge × **Einkaufspreis** je 1.000
    (``purchase_price_per_1000``), auf Cent gerundet - wie
    `convert-to-purchase-order`, Einkaufsanfrage -> Bestellung und die
    Schnellanlage ihn anlegen. Ohne EK 0, nie der VK (``unit_price``).

    Genutzt von der Nachproduktion (`warehouse.create_reorder`) und ihrer
    Reparatur (`scripts/repair_bestellsummen`).
    """
    try:
        return round(float(menge or 0) * float(ek_per_1000 or 0) / 1000, 2)
    except (TypeError, ValueError):
        return 0.0


def bestellsumme(items: list, multipliers: dict = None) -> float:
    """Nettobetrag einer Bestellung: die Positionsbetraege (``total_price``,
    EK-basiert) plus Klischeekosten mit Faktor.

    **Jeder** Erzeuger von ``purchase_orders.total_amount`` ruft sie (seit
    2026-10-21, `tests/test_bestellsumme_eine_quelle.py`): Angebot ->
    Bestellung, Einkaufsanfrage -> Bestellung, Schnellanlage,
    Sammelbestellung, Nachproduktion, ``PUT``; dazu das Bestell-PDF und die
    Summen beim Lesen. Die Detailseite rechnet im Browser gleich
    (`sumCliche`), der Server rechnet beim Speichern nach. **Nicht**
    :func:`recalculate_totals`: das rechnet ueber :func:`calculate_item_total`
    mit dem VK.
    """
    positionen = [it for it in (items or []) if isinstance(it, dict)]
    return round(sum(float(it.get("total_price") or 0) for it in positionen)
                 + sum_cliche(positionen, multipliers), 2)


def positiver_betrag(wert):
    """``wert`` als Zahl > 0, sonst ``None`` - auch fuer Text, Wahrheitswerte
    und NaN, ohne Ausnahme."""
    if isinstance(wert, bool) or wert is None:
        return None
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return None
    return zahl if zahl > 0 and zahl != float("inf") else None


def klischee_fuer_bestellung(position: dict) -> tuple:
    """Klischeekosten einer Bestellposition aus der Angebotsposition:
    ``(betrag, pruefen)`` (seit 2026-11-11, CLAUDE.md 5.4).

    Am Angebot ist ``cliche_costs`` der **Kundenbetrag** (beim Weg ueber die
    Einkaufsanfrage nach ``cliche_cost_rounding`` aufgerundet, danach von Hand
    aenderbar); der Betrag des Lieferanten steht ungerundet in
    ``cliche_costs_original``. Die Bestellung geht an den Lieferanten und
    rechnet mit dem **Einkauf**:

    * ``cliche_costs_original`` > 0 -> dieser Betrag, auch wenn der
      Kundenbetrag 0 oder leer ist;
    * sonst und Kundenbetrag > 0 -> ``None`` und ``pruefen`` (der Einkauf ist
      nicht bekannt; die Bestell-Detailseite zeigt "Klischee EK pruefen");
    * sonst wie bisher: der Wert der Angebotsposition, ohne Kennzeichen.

    Vorher trug die Bestellung den Kundenbetrag - auf der Detailseite, in
    ``total_amount`` und als Klischeezeile auf dem Bestell-PDF.
    """
    position = position if isinstance(position, dict) else {}
    einkauf = positiver_betrag(position.get("cliche_costs_original"))
    if einkauf is not None:
        return einkauf, False
    if positiver_betrag(position.get("cliche_costs")) is not None:
        return None, True
    return position.get("cliche_costs"), False


def bestellsummen(items: list, multipliers: dict = None, steuerfrei: bool = False) -> tuple:
    """``(netto, satz, steuer, brutto)`` des Bestell-PDFs (CLAUDE.md 5.5g).

    19 %, 0 % bei einem steuerfreien Lieferanten (``supplier.is_vat_free``).
    Die Steuer ist nirgends gespeichert: ``total_amount`` an der Bestellung ist
    der Nettobetrag.
    """
    netto = bestellsumme(items, multipliers)
    satz = 0.0 if steuerfrei else BESTELL_STEUERSATZ
    steuer = round(netto * satz / 100, 2)
    return netto, satz, steuer, round(netto + steuer, 2)


def compute_position_total(qty: float, price_per_1000: float, stored_total: float = 0) -> float:
    """Compute a single position total from quantity and price_per_1000.
    Falls back to stored_total if inputs are missing.
    Used by PDF service for rendering position rows.
    """
    if price_per_1000 and qty:
        return (qty / 1000) * price_per_1000
    return float(stored_total or 0)


#: Positionspreise sind je 1.000 Stück erfasst.
PRICE_BASIS_QUANTITY = 1000


def document_lines(items: list, multipliers: dict = None,
                   transport_costs=0) -> list:
    """Belegzeilen einer Rechnung/Gutschrift: je Position der Warenwert, danach
    — falls vorhanden — die Klischeezeile, und zum Schluss die Fracht.

    Genau die Zeilen, die das PDF druckt. Genutzt von der ZUGFeRD-XML, der
    Summenbildung der Rechnungsliste und dem DATEV-Export, damit alle drei
    dieselben Beträge sehen.

    ``transport_costs`` ist ein **Belegfeld**, keine Position — deshalb steht es
    im Parameter und nicht in ``items``. Seit 2026-09-18 wird es berechnet; die
    Zeile entsteht in :func:`transport_lines`.

    **Der Preis einer Zeile ist nie negativ** (EN 16931 BR-27, seit
    2026-10-21). Das Minus einer Zeile steht an der Menge: die Storno-Ware
    mit negativer Menge (`create_storno`), Klischee- und Frachtzeile des
    Stornos mit Menge -1. Ein Storno aus der Zeit davor (Menge positiv, Preis
    negativ) bekommt das Vorzeichen hier umgesetzt (:func:`_minus_an_die_menge`)
    - der Betrag ``net`` bleibt in jedem Fall unberuehrt.
    """
    lines = []
    for item in items or []:
        net, cliche, factor = invoice_line_amounts(item, multipliers)
        name = item.get("article_name") or item.get("description") or item.get("name") or "Position"
        description = item.get("description")
        menge, preis = _minus_an_die_menge(float(item.get("quantity") or 0),
                                           float(item.get("price_per_1000") or 0))
        lines.append({
            "name": str(name)[:250],
            "description": description if description and description != item.get("article_name") else None,
            "quantity": menge,
            "price": preis,
            "price_basis": PRICE_BASIS_QUANTITY,
            "net": net,
            "tax_rate": item.get("tax_rate"),
            "is_cliche": False,
        })
        # Auch negativ: am Storno hebt die Klischeezeile die der Rechnung auf
        # (`invoice_line_amounts` laesst einen negativen Betrag nur dort zu) -
        # dann mit Menge -1 und positivem Preis.
        if cliche:
            suffix = f" (Faktor {factor})" if factor > 1 else ""
            menge, preis = _minus_an_die_menge(1.0, cliche)
            lines.append({
                "name": f"Klischeekosten pro Farbe zu {name}{suffix}"[:250],
                "description": None,
                "quantity": menge,
                "price": preis,
                "price_basis": 1,
                "net": cliche,
                "tax_rate": item.get("tax_rate"),
                "is_cliche": True,
            })
    lines += transport_lines(transport_costs, lines)
    return lines


def _minus_an_die_menge(menge: float, preis: float) -> tuple:
    """``(menge, preis)`` mit nicht negativem Preis (EN 16931 BR-27).

    Ein negativer Preis gibt sein Vorzeichen an die Menge ab; das Produkt
    ``menge x preis`` und damit der Zeilenbetrag bleiben gleich. Eine Menge 0
    bleibt 0 (kein "-0").
    """
    if preis < 0:
        return (-menge if menge else 0.0), -preis
    return menge, preis


#: Der Regelsteuersatz. Nur fuer den Fall, dass es gar keine Warenzeile gibt,
#: an der sich die Fracht orientieren koennte.
REGELSATZ = 19.0

TRANSPORT_LABEL = "Frachtkosten"


#: Vorgabe der Freigrenze, wenn die Geschaeftsregeln keine fuehren.
#: Spiegelt `business_rules.parcel_shipping.free_shipping_threshold`.
FREI_HAUS_SCHWELLE = 900


def frei_haus_schwelle(regeln: dict | None) -> float:
    """Die Frei-Haus-Grenze aus den Geschaeftsregeln
    (``parcel_shipping.free_shipping_threshold``), ohne gepflegten Wert
    `FREI_HAUS_SCHWELLE`. Die Regel von ``routes/helpers/pricing.load_frei_haus_schwelle``
    fuer Aufrufer, die die Regeln schon geladen haben (Angebots-PDF)."""
    paket = regeln.get("parcel_shipping") if isinstance(regeln, dict) else None
    wert = paket.get("free_shipping_threshold") if isinstance(paket, dict) else None
    try:
        return float(wert)
    except (TypeError, ValueError):
        return float(FREI_HAUS_SCHWELLE)


_RECHNERBETRAG_ANFANG = re.compile(r"[0-9]*\.?[0-9]+")
_DEZIMALZAHL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def rechnerbetrag(wert) -> float:
    """Ein Betrag aus dem Transportrechner wie ``pp`` im Browser
    (`transportConstants.js`): alles ausser Ziffern, Punkt und Komma weg, das
    erste Komma als Dezimalpunkt, dann die fuehrende Zahl. Unlesbar 0 - die
    Daten sind ungeprueft (AUDIT.md #74). Nur Zahl und Text werden gelesen,
    alles andere (Liste, Objekt, Wahrheitswert) ist 0.

    Gespiegelt in `transportKombinationen.rechnerBetrag` (CLAUDE.md §7)."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float, str)) or wert == "":
        return 0.0
    if isinstance(wert, (int, float)):
        zahl = float(wert)
        return zahl if math.isfinite(zahl) else 0.0
    text = re.sub(r"[^0-9.,]", "", wert).replace(",", ".", 1)
    treffer = _RECHNERBETRAG_ANFANG.match(text)
    return float(treffer.group(0)) if treffer else 0.0


def stueckzahl(wert) -> int:
    """Eine Stueckzahl als ganze Zahl (abgeschnitten): Zahl oder Text mit
    einer Dezimalzahl ("10000", " 2.5e4 "); Wahrheitswert, anderer Text,
    nicht endlich oder sonst etwas: 0. Gespiegelt in
    `transportKombinationen.stueckzahl` (CLAUDE.md §7)."""
    if isinstance(wert, bool):
        return 0
    if isinstance(wert, (int, float)):
        zahl = float(wert)
    elif isinstance(wert, str) and _DEZIMALZAHL.fullmatch(wert.strip()):
        zahl = float(wert.strip())
    else:
        return 0
    return int(zahl) if math.isfinite(zahl) else 0


def angebotsmengen(pos: dict) -> list:
    """Die Stueckzahlen einer Angebotsposition: Menge, Staffeln und die Mengen
    der Varianten, aufsteigend, ohne Doppelte (die Spalten des Angebots-PDFs,
    CLAUDE.md 5.5i)."""
    werte = [pos.get("quantity")]
    werte += [s.get("quantity") for s in pos.get("staffed_prices") or [] if isinstance(s, dict)]
    werte += [v.get("quantity") for v in pos.get("variants") or [] if isinstance(v, dict)]
    return sorted({m for m in (stueckzahl(w) for w in werte) if m > 0})


def _grenzwert(schwelle) -> float:
    """Die Frei-Haus-Grenze als Zahl: Zahl oder Text mit einer Dezimalzahl;
    unlesbar (auch Wahrheitswert) oder nicht endlich die Vorgabe."""
    if isinstance(schwelle, bool):
        return float(FREI_HAUS_SCHWELLE)
    if isinstance(schwelle, (int, float)):
        grenze = float(schwelle)
    elif isinstance(schwelle, str) and _DEZIMALZAHL.fullmatch(schwelle.strip()):
        grenze = float(schwelle.strip())
    else:
        return float(FREI_HAUS_SCHWELLE)
    return grenze if math.isfinite(grenze) else float(FREI_HAUS_SCHWELLE)


def frei_haus(wert, schwelle=FREI_HAUS_SCHWELLE) -> bool:
    """Erreicht ein Warenwert die Frei-Haus-Grenze? **Der** Vergleich fuer
    die Frachtregel (`auftrag_frei_haus`) und die Zellen „Versandkosten“ des
    Angebots-PDFs."""
    return rechnerbetrag(wert) >= _grenzwert(schwelle)


def auftrag_warenwert(items: list, tcd: dict | None, *, bestaetigt: bool = False):
    """Der **Warenwert des Auftrags** fuer die Frei-Haus-Regel, ``None``, wenn
    er sich nicht bestimmen laesst (CLAUDE.md 5.6b).

    * Summe ueber alle Positionen; abgewaehlte (``approved is False``)
      zaehlen nicht, Lagerware zaehlt (sie wird ebenso verschickt).
    * Je Position **eine** Menge:
      - ``bestaetigt`` (Auftragsbestaetigung): die bestaetigte Menge wie
        `effective_quantity` - ``selected_quantity``, sonst ``quantity``. Eine
        neue AB traegt die freigegebene Menge in ``quantity`` (CLAUDE.md 5.5e),
        eine aeltere fuehrt daneben noch die angebotene Basismenge; wer dort
        nur ``quantity`` laese, rechnete mit 10.000 statt der freigegebenen
        3.000 und gaebe die Fracht faelschlich frei. Nie die kleinste Staffel;
      - sonst (Angebot) nach der Freigabe die freigegebene
        (``selected_quantity``), davor die **kleinste** angebotene
        (`angebotsmengen`) - der unguenstigste Fall.
    * Warenwert je Position und Menge: die Einzelkombination des
      Transportrechners (``combinations[label].wert_eur``, Beschriftung aus
      `transport_kombinationen.einzel_label_der_menge`), ohne sie der Wert, den
      `transport_kombinationen.virtuelle_positionen` bildet (VK x Menge).
    * Ein Wert <= 0 oder nicht bestimmbar, keine Position oder keine Menge:
      ``None`` - damit gilt unfrei, keine Zusage.

    Gespiegelt in `transportKombinationen.auftragWarenwert` (Browser);
    `tests/test_fracht_nach_summe.py` schickt dieselben Faelle durch beide.
    """
    from .transport_kombinationen import einzel_label_der_menge, menge_de, virtuelle_positionen
    kombis = tcd.get("combinations") if isinstance(tcd, dict) else None
    kombis = {k.get("label"): k for k in (kombis if isinstance(kombis, list) else [])
              if isinstance(k, dict)}
    positionen = [p if isinstance(p, dict) else {} for p in (items if isinstance(items, list) else [])]
    # Die Daten sind ungeprueft (AUDIT.md #74): nur Eintraege, die Objekte sind.
    bereinigt = [{**p, "variants": [v for v in p.get("variants") or [] if isinstance(v, dict)],
                  "staffed_prices": [s for s in p.get("staffed_prices") or [] if isinstance(s, dict)]}
                 for p in positionen]
    berechnet = {(vp["posIndex"], vp["qtyLabel"]): vp["value"]
                 for vp in virtuelle_positionen(bereinigt)}
    summe, gezaehlt = 0.0, 0
    for index, pos in enumerate(bereinigt):
        if not positionen[index] or pos.get("approved") is False:
            continue
        if bestaetigt:
            menge = stueckzahl(pos.get("selected_quantity")) or stueckzahl(pos.get("quantity"))
        else:
            menge = stueckzahl(pos.get("selected_quantity"))
            if menge <= 0:
                mengen = angebotsmengen(pos)
                menge = mengen[0] if mengen else 0   # aufsteigend: die kleinste
        if menge <= 0:
            return None
        label = einzel_label_der_menge(pos, index, menge)
        if label in kombis:
            wert = rechnerbetrag(kombis[label].get("wert_eur"))
        else:
            wert = rechnerbetrag(berechnet.get((index, menge_de(float(menge)))))
        if wert <= 0:
            return None
        summe += wert
        gezaehlt += 1
    return summe if gezaehlt else None


def auftrag_frei_haus(items: list, tcd: dict | None, schwelle=FREI_HAUS_SCHWELLE, *,
                      bestaetigt: bool = False) -> bool:
    """Erreicht der Warenwert des Auftrags (`auftrag_warenwert`) die
    Frei-Haus-Grenze? **Die eine Regel** fuer den Liefertext des
    Angebots-PDFs, die Zellen „Versandkosten“ und die berechnete Fracht
    (`frachtbetrag`)."""
    wert = auftrag_warenwert(items, tcd, bestaetigt=bestaetigt)
    return wert is not None and frei_haus(wert, schwelle)


def ist_frei_haus(beleg: dict | None, schwelle=FREI_HAUS_SCHWELLE, *,
                  bestaetigt: bool = False) -> bool:
    """Wird die Fracht dem Kunden **erlassen**?

    Seit 2026-11-26 entscheidet der **Warenwert des Auftrags**
    (`auftrag_frei_haus` ueber die Positionen des Belegs), nicht mehr die
    gewaehlte Transportkombination (Entscheidung des Betreibers: Liefertext
    des Angebots, Zellen und Berechnung sagen dasselbe). ``bestaetigt`` fuer
    die Auftragsbestaetigung (deren Menge), sonst Angebotsregel.

    Das Feld ``transport_costs`` bleibt dabei **gesetzt** — es ist der Betrag,
    den der Spediteur nimmt, nicht der, den der Kunde zahlt. Wer die beiden
    verwechselt, stellt eine zugesagte Gratislieferung in Rechnung.

    **Das Kundenkennzeichen `frei_haus` zaehlt hier bewusst nicht.** Es ist ein
    Hinweis fuers Lager (Laufzettel, Fracht-Badge) und war noch nie eine
    Preisregel; es dazu zu machen waere eine kaufmaennische Entscheidung.
    """
    beleg = beleg if isinstance(beleg, dict) else {}
    return auftrag_frei_haus(beleg.get("items"), beleg.get("transport_calculation_data"),
                             schwelle, bestaetigt=bestaetigt)


def frachtbetrag(beleg: dict | None, schwelle=FREI_HAUS_SCHWELLE, *,
                 bestaetigt: bool = False) -> float:
    """Was dem Kunden an Fracht **berechnet** wird: ``0.0`` bei Frei Haus.

    Die eine Stelle, die Angebot, Auftragsbestaetigung und Rechnung fragen
    (die Rechnung ueber ihre AB, `helpers.belegfracht`).
    """
    if ist_frei_haus(beleg, schwelle, bestaetigt=bestaetigt):
        return 0.0
    try:
        return round(float((beleg or {}).get("transport_costs") or 0), 2)
    except (TypeError, ValueError):
        return 0.0


def transport_lines(transport_costs, warenzeilen: list) -> list:
    """Die Frachtkosten als Belegzeile(n).

    Fracht ist umsatzsteuerlich eine **Nebenleistung**: sie teilt das Schicksal
    der Hauptleistung. Tragen die Positionen eines Belegs verschiedene
    Steuersaetze, wird der Betrag deshalb im **Verhaeltnis der Nettobetraege**
    aufgeteilt — eine Zeile je Satz. Ein einziger Satz ergibt eine Zeile, und
    das ist der Normalfall.

    Die Aufteilung geht cent-genau auf: der Rundungsrest landet bei der
    groessten Gruppe. Sonst wichen Belegsumme und Zeilensumme um einen Cent
    voneinander ab — und die ZUGFeRD-XML waere nicht mehr rechenbar.

    Gibt es ueberhaupt keine Warenzeile, gilt der Regelsatz; ob der Kunde
    steuerfrei ist, entscheidet ohnehin erst
    :func:`utils.tax.build_tax_groups` ueber ``resolve_tax_case``.

    **Negative Fracht gibt es nur am Storno** (CLAUDE.md 5.6e): `create_storno`
    uebernimmt die Fracht der Rechnung mit Minus. Sie wird gespiegelt
    aufgeteilt - jede Zeile ist genau das Negativ der Rechnungszeile, also
    dieselben Steuersaetze und derselbe Rundungsrest. Neben positiver Ware
    (einer normalen Rechnung) bleibt ein negativer Betrag wie bisher ohne
    Zeile.
    """
    try:
        betrag = round(float(transport_costs or 0), 2)
    except (TypeError, ValueError):
        return []
    if betrag < 0:
        gespiegelt = [{**zeile, "net": -float(zeile.get("net") or 0)}
                      for zeile in warenzeilen or []]
        if round(sum(zeile["net"] for zeile in gespiegelt), 2) < 0:
            return []
        return [_transport_line(-zeile["net"], zeile["tax_rate"])
                for zeile in transport_lines(-betrag, gespiegelt)]
    if betrag == 0:
        return []

    je_satz: dict = {}
    for zeile in warenzeilen or []:
        satz = zeile.get("tax_rate")
        satz = REGELSATZ if satz is None else float(satz)
        je_satz[satz] = round(je_satz.get(satz, 0.0) + float(zeile.get("net") or 0), 2)

    positiv = {s: n for s, n in je_satz.items() if n > 0}
    if not positiv:
        return [_transport_line(betrag, REGELSATZ)]
    if len(positiv) == 1:
        satz = next(iter(positiv))
        return [_transport_line(betrag, satz)]

    gesamt = round(sum(positiv.values()), 2)
    anteile = {}
    for satz, netto in positiv.items():
        anteile[satz] = round(betrag * netto / gesamt, 2)
    # Rundungsrest auf die groesste Gruppe, damit die Summe exakt stimmt.
    rest = round(betrag - sum(anteile.values()), 2)
    if rest:
        groesste = max(positiv, key=lambda s: positiv[s])
        anteile[groesste] = round(anteile[groesste] + rest, 2)

    return [_transport_line(anteil, satz)
            for satz, anteil in sorted(anteile.items()) if anteil]


def _transport_line(betrag: float, satz: float) -> dict:
    # Am Storno ist die Fracht negativ: Menge -1, Preis positiv (BR-27).
    menge, preis = _minus_an_die_menge(1.0, betrag)
    return {
        "name": TRANSPORT_LABEL,
        "description": None,
        "quantity": menge,
        "price": preis,
        "price_basis": 1,
        "net": betrag,
        "tax_rate": satz,
        "is_cliche": False,
        "is_transport": True,
    }


def getilgt(payments) -> float:
    """Was die erfassten Zahlungen von der Forderung tilgen: Betrag,
    verrechnete Gutschrift und gewaehrter Skonto.

    Bis 2026-10-07 als ``_getilgt`` in ``routes/invoices.py``; hier, damit die
    Kundenauswertung (``services/customer_analytics``) dieselbe Regel nimmt -
    ``services/`` zeigt nicht auf ``routes/``.
    """
    return sum(
        (p.get("amount") or 0) + (p.get("credit_amount") or 0)
        + ((p.get("skonto_amount") or 0) if p.get("skonto_applied") else 0)
        for p in (payments or [])
    )


def skonto_gilt(beleg: dict | None) -> bool:
    """Traegt die Rechnung ein Skonto - Tage, Prozentsatz **und** Frist?

    Dieselbe Bedingung fuer `payment-info` (``routes/invoices.py``) und den
    Skonto-Block des Rechnungs-PDFs (CLAUDE.md 5.6f).
    """
    b = beleg or {}
    return bool(b.get("skonto_days") and b.get("skonto_percentage") and b.get("skonto_deadline"))


def skontobetrag(brutto, prozent) -> float:
    """Der Skonto in EUR: Bruttobetrag mal Prozentsatz, auf den Cent gerundet.

    Eine Stelle fuer `payment-info` (``skonto_amount``, Zahlbetrag) und das
    Rechnungs-PDF ("Skontobetrag: … EUR", CLAUDE.md 5.6f) - der Kunde liest
    auf dem Beleg denselben Betrag, den die Buchhaltung beim Zahlungseingang
    erwartet. Der Bruttobetrag kommt aus `utils/tax` (`invoice_gross` bzw.
    die Summen des PDFs), nie aus dem Modell.
    """
    try:
        return round(float(brutto or 0) * (float(prozent or 0) / 100), 2)
    except (TypeError, ValueError):
        return 0.0


def invoice_line_amounts(item: dict, multipliers: dict = None) -> tuple:
    """Beträge einer Rechnungsposition: ``(warenwert, klischee, klischee_faktor)``.

    Einzige Rechenstelle für das, was auf einer Rechnung als Zeile erscheint —
    genutzt vom Rechnungs-PDF (`services/pdf_service.generate_invoice_html`)
    und von der ZUGFeRD-XML (`einvoice_generator`). Beide müssen auf den Cent
    dieselben Zahlen zeigen: die XML ist das führende Dokument, das PDF das,
    was der Kunde liest.
    """
    qty = float(item.get('quantity') or 0)
    price_per_1000 = float(item.get('price_per_1000') or 0)
    net = round(compute_position_total(qty, price_per_1000, item.get('total_price') or 0), 2)
    cliche = calculate_item_cliche(item, multipliers)
    # Ein **negativer** Klischeebetrag zaehlt nur an einer Position, deren
    # Warenwert nicht positiv ist - am Storno, der die Klischeezeile der
    # Rechnung mit Minus aufhebt (CLAUDE.md 5.6e). An einer normalen Position
    # bleibt er wie bisher ohne Zeile.
    if cliche < 0 and net > 0:
        cliche = 0.0
    factor = resolve_cliche_multiplier(item.get('color_count'), multipliers) if cliche else 1
    return net, cliche, factor
