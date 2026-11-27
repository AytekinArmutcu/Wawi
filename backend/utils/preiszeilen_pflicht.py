"""
Pflichtangaben fuer „Einkaufsanfrage -> Angebot“ (Preis je Kombination,
Schritt B, CLAUDE.md 5.4).

Preiszeilen gibt es je **Material x Druck x Menge**; jede Zeile kann
„angeboten“ sein oder nicht (``is_offered``). Vor dem Angebot braucht jede
**angebotene** Zeile EK, Lieferant und Lieferzeit; nicht angebotene werden
uebersprungen (sie gehen mit ins Angebot, dort blendet Schritt C sie aus).
Eine Position mit Zeilen braucht mindestens eine angebotene.

Gespiegelt in der Oberflaeche (``PurchaseInquiryDetailPage.createQuote`` mit
``shared/preiszeilenGruppen.fehlendeAngaben``). Die Oberflaeche prueft den
**abgeglichenen** Satz - die gespeicherten Zeilen samt der Kombinationen und
Mengen, die noch keine Zeile haben (``shared/preiszeilenErzeugen``).

Der Server erzeugt keine Zeilen; er hat kein Gegenstueck der Erzeugung (das
waere eine zweite Fassung, die auseinanderlaeuft). Damit eine neue
Material- oder Druck-Alternative ohne gespeicherte Zeile trotzdem nicht
ungeprueft durchrutscht (ein Aufruf an der Oberflaeche vorbei, ein alter
Tab), verlangt er stattdessen: hat eine Position gespeicherte Zeilen **und**
mehr als eine Kombination, steht zu **jeder** Kombination aus
``utils/preiszeilen.kombinationen`` mindestens eine gespeicherte Zeile.
Zugeordnet wird wie in der Erzeugung: eine Zeile mit voller Identitaet
(``key_version`` 2) ueber ``kombi_schluessel``, eine Altzeile (Joker) zur
ersten Kombination ihres Materials (der Hauptauswahl fuer Optik und Druck).

**Nicht zugeordnete Zeilen** (passen zu keiner Kombination: entfernte
Alternative, geaenderte Staerke, Kalkulationsnamen aus Altdaten) laesst die
Oberflaeche seit 2026-11-27 stehen, mit ``is_offered: false`` (sie zeigt sie in
einem eigenen Block zum Entfernen). Hier zaehlen sie nie: bei mehreren
Kombinationen werden sie ganz uebergangen - sie belegen keine Kombination,
zaehlen nicht als angeboten und brauchen keine Angaben, auch wenn ein alter
Stand sie noch als angeboten fuehrt. Bei nur einer Kombination gilt die
bisherige Pruefung ueber die Zeilen (siehe unten); eine von der Oberflaeche
gespeicherte nicht zugeordnete Zeile ist dort ohnehin nicht angeboten.

Bewusst **nicht** geprueft: die Mengen. Bestandszeilen und Testdaten tragen
oft Mengen, die nicht genau zu den Staffeln passen; eine fehlende Menge ist
nach dem Speichern in der Oberflaeche ohnehin eine Zeile ohne EK. Und eine
Position mit nur einer Kombination (keine Alternativen) wird nur ueber ihre
Zeilen geprueft - wie bisher, auch wenn deren Material nicht passt.

Ohne gespeicherte Zeilen gelten wie bisher die Felder der Position (EK und
Lieferzeit).

Keine Datenbank, keine Importe aus ``routes/``.
"""
from __future__ import annotations

from .preiszeilen import (druck_schluessel, ist_angeboten, kombi_schluessel, kombinationen,
                          material_schluessel, mengen_schluessel, volle_identitaet)


def _staerke(wert) -> str:
    if wert in (None, ""):
        return ""
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)
    return f" {wert} µ"


def _material_text(quelle: dict) -> str:
    """„ldpe 50 µ / transparent / pet 12 µ“ - die Optionsschluessel, der Server
    kennt die Beschriftungen nicht."""
    teile = [f"{quelle.get('material') or 'ohne Material'}{_staerke(quelle.get('material_thickness'))}"]
    if quelle.get("material_look"):
        teile.append(str(quelle["material_look"]))
    for cm in quelle.get("compound_materials") or []:
        if isinstance(cm, dict) and cm.get("material") and cm.get("thickness"):
            teile.append(f"{cm['material']}{_staerke(cm['thickness'])}")
    return " / ".join(teile)


def _druck_text(quelle: dict) -> str:
    seiten, farben, motiv = druck_schluessel(quelle)
    if not (seiten or farben or motiv):
        return "unbedruckt"
    return " / ".join(t for t in (seiten, f"{farben} Farben" if farben else "",
                                  f"Motiv {motiv}" if motiv else "") if t)


def _menge_text(wert) -> str:
    menge = mengen_schluessel(wert)
    return f"{menge:,} Stk".replace(",", ".") if menge else "ohne Menge"


def zeilen_text(zeile: dict, mit_druck: bool = False, mit_menge: bool = True) -> str:
    """Wie eine Zeile in der Meldung heisst: Material, Druck (wenn die
    Position mehrere hat), Menge."""
    teile = [_material_text(zeile)]
    if mit_druck:
        teile.append(f"Druck {_druck_text(zeile)}")
    if mit_menge:
        teile.append(_menge_text(zeile.get("quantity")))
    return ", ".join(teile)


def _kombi_der_zeile(zeile: dict, kombis: list) -> int | None:
    if volle_identitaet(zeile):
        schluessel = kombi_schluessel(zeile)
        return next((i for i, k in enumerate(kombis) if kombi_schluessel(k) == schluessel), None)
    material = material_schluessel(zeile)
    return next((i for i, k in enumerate(kombis) if material_schluessel(k) == material), None)


def fehlende_felder(zeile: dict) -> list:
    """Was einer Preiszeile fuer das Angebot fehlt (Namen wie in der Meldung)."""
    felder = []
    if not zeile.get("purchase_price_per_1000"):
        felder.append("EK/1.000")
    if not zeile.get("supplier_id"):
        felder.append("Lieferant")
    if not zeile.get("delivery_time_min") and not zeile.get("delivery_time_max"):
        felder.append("Lieferzeit")
    return felder


def fehlende_angaben(position: dict) -> list:
    """Die Meldungen einer Position (ohne „Position n:“), leer = vollstaendig."""
    if not isinstance(position, dict):
        return []
    zeilen = [z for z in position.get("variants") or [] if isinstance(z, dict)]
    if not zeilen:
        felder = []
        if not position.get("delivery_time_min") and not position.get("delivery_time_max"):
            felder.append("Lieferzeit")
        if not position.get("purchase_price_per_1000"):
            felder.append("Einkaufspreis")
        return felder

    kombis = kombinationen(position)
    mit_druck = len({druck_schluessel(k) for k in kombis}) > 1
    meldungen = []

    if len(kombis) > 1:
        # Nicht zugeordnete Zeilen zaehlen nicht - weder fuer die Abdeckung
        # noch als angeboten noch fuer die Angaben.
        zeilen = [z for z in zeilen if _kombi_der_zeile(z, kombis) is not None]
        belegt = {_kombi_der_zeile(z, kombis) for z in zeilen}
        for i, kombi in enumerate(kombis):
            if i not in belegt:
                meldungen.append(
                    f"{zeilen_text(kombi, mit_druck=mit_druck, mit_menge=False)}: keine Preiszeile "
                    "– bitte die Einkaufsanfrage bearbeiten, Preise eintragen und speichern")

    angebotene = [z for z in zeilen if ist_angeboten(z)]
    if not angebotene:
        meldungen.append("keine Zeile angeboten")
    for zeile in angebotene:
        felder = fehlende_felder(zeile)
        if felder:
            meldungen.append(f"{zeilen_text(zeile, mit_druck=mit_druck)}: {', '.join(felder)}")
    return meldungen
