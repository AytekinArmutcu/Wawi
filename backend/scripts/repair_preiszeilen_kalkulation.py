"""
Reparatur: Preiszeilen, die der Kalkulationsdialog veraendert hat
(2026-11-27, CLAUDE.md 5.4).

Context:
    Preiszeilen sind die ``variants`` einer Position (Einkaufsanfrage, von
    dort ins Angebot und in die AB): je Material und Menge eine Zeile mit EK,
    Lieferant, Lieferzeit und VK. Material, Staerke, Verbund und Menge sind
    ihre **Identitaet** - darueber finden Angebots-PDF, Freigabe, Bestellung
    und ``variantenZuStaffeln`` sie wieder. Bis 2026-11-27 schrieb der Dialog
    „Alle kalkulieren“ (``AllCalcModal``) seine Eingaben in genau diese Felder:
    Kalkulationsnamen („PE Reg.“, „Kraft Pap.“) in Material und Verbund,
    Staerke, Menge und EK als Text; dazu legte jeder Lauf alle Zeilen als
    ``price_calculation._variants`` in jede Zeile (Faktor 4 je Lauf). Folgen:
    auf dem Angebots-PDF das Hauptmaterial ohne Preis und Kalkulationsnamen
    beim Kunden, die Freigabe der Alternative traf die falsche Zeile samt
    Lieferant und EK.

This repair:
    Ueber ``purchase_inquiries``, ``sales_quotes`` und ``order_confirmations``,
    je Position mit Zeilen:

    a. **Verschachtelung**: ``_variants``/``_itemIndex`` aus
       ``price_calculation`` der Zeilen und der Position, in jeder Tiefe.
       Groesse des Belegs vorher/nachher in der Zeile.
    b. **Text -> Zahl** bei Staerke, Menge, EK, VK und Lieferzeiten (auch mit
       deutschem Komma, ``utils/kalkulationszeilen``). Unlesbares bleibt und
       wird gemeldet (``?``).
    c. **Kalkulationsnamen zurueck**: traegt eine Zeile in ``material`` (oder
       im Verbund) einen Kalkulationsnamen statt eines Materials der Position,
       wird sie auf das Hauptmaterial oder eine ``material_alternatives`` der
       Position zurueckgefuehrt - ueber die **umgekehrte** Material-Zuordnung
       der Geschaeftsregeln (``business_rules.material_mapping``, dieselbe
       Quelle wie der Dialog) oder den gleichen Namen in anderer Schreibweise
       („LDPE“ = „ldpe“), **und** die gleiche Staerke. Nur bei genau einem
       Treffer; sonst bleibt die Zeile und wird mit Grund gemeldet (``?``).
       Der Kalkulationsname bleibt in ``price_calculation.eingaben`` der Zeile
       stehen (wie seit 2026-11-27 vom Dialog), die Kalkulation bleibt damit
       nachvollziehbar.

       **Nach einer Freigabe mit Material-Alternative** (Angebot oder AB,
       ``selected_material_alt`` >= 0) traegt die Position die gewaehlte
       Alternative in den Hauptfeldern; das urspruengliche Hauptmaterial steht
       nicht mehr an ihr. Dort wird nicht geraten - nur gemeldet. Ausnahme
       (seit 2026-11-27): traegt die Position ``offered_spec``, ist das
       angebotene Hauptmaterial bekannt und zaehlt als Kandidat.

       Nie zurueckgefuehrt werden nicht angebotene Zeilen (``is_offered:
       False`` - auch die „nicht zugeordneten“, die die Maske so ablegt) und
       Zeilen voller Identitaet (``key_version`` 2); Optik und Druck einer
       Zeile aendert das Skript nie.
    d. Je geaendertem Beleg eine ``~``-Zeile (Sammlung, Nummer, Status, je
       Position, was sich aendert). Bei **freigegebenen** Angeboten und bei
       ABs zusaetzlich eine ``!``-Zeile, wenn sich dadurch die geltende Zeile
       (``utils/preiszeilen.gewaehlte_zeile``) und damit Preis oder Summe der
       Position aendert (alt -> neu) - vor ``--apply`` ansehen.

    Geschrieben wird je Position (``items.<i>.variants``,
    ``items.<i>.price_calculation``) und nur, solange dort noch steht, was
    gelesen wurde. Ein zweiter Lauf meldet "nichts zu tun". Exit-Code 1, wenn
    etwas gemeldet wurde, das nicht automatisch geht.

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_preiszeilen_kalkulation
    docker exec wawi_backend python -m scripts.repair_preiszeilen_kalkulation --apply
    ... --nur ANG-2026-00042   (nur dieser Beleg, Nummer oder ID)
"""
import argparse
import asyncio
import copy
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from constants.price_calc import PRICE_CALC_MAPPING_OPTIONS  # noqa: E402
from utils.kalkulationszeilen import (  # noqa: E402
    FELDNAMEN, ohne_verschachtelung, zahl_lesen, ist_unlesbar, zahlen_der_zeile)
from utils.preiszeilen import (angebotene_spezifikation, gewaehlte_zeile,  # noqa: E402
                               ist_angeboten, material_schluessel, volle_identitaet)
from utils.pricing import calculate_item_total  # noqa: E402

#: (Sammlung, Nummernfeld)
SAMMLUNGEN = (
    ("purchase_inquiries", "inquiry_number"),
    ("sales_quotes", "quote_number"),
    ("order_confirmations", "confirmation_number"),
)

#: Die Kalkulationsnamen des Dialogs (``calcUtils.priceCalcOptions.material``).
KALKULATIONSNAMEN = tuple(PRICE_CALC_MAPPING_OPTIONS["material"])

#: Angebotsstatus, ab denen die Freigabe gilt.
FREIGEGEBEN = ("approved", "ordered", "converted", "completed", "accepted")

CENT = 0.005


def _name(wert) -> str:
    return str(wert or "").strip().lower()


def _dicke(wert):
    """Staerke als Zahl (0/leer -> None), sonst der Text."""
    zahl = zahl_lesen(wert)
    if ist_unlesbar(zahl):
        return str(wert).strip()
    return zahl or None


def _groesse(doc) -> int:
    return len(json.dumps(doc, default=str, ensure_ascii=False).encode("utf-8"))


def _text(wert) -> str:
    """ASCII-taugliche Ausgabe (der Server-Log und der Test lesen ASCII)."""
    return json.dumps(wert, ensure_ascii=True, default=str)


async def zuordnung_laden(db) -> list:
    """``business_rules.material_mapping.mappings``, wenn eingeschaltet -
    dieselbe Quelle wie ``calcUtils.loadCalcMappings``."""
    regeln = await db.business_rules.find_one({}, {"_id": 0, "material_mapping": 1}) or {}
    block = regeln.get("material_mapping") or {}
    return list(block.get("mappings") or []) if block.get("enabled") else []


def umkehrung(zuordnung: list) -> dict:
    """Kalkulationsname -> Materialien der Produkte, die darauf zeigen."""
    aus: dict = {}
    for eintrag in zuordnung or []:
        if not isinstance(eintrag, dict) or not eintrag.get("calc_type"):
            continue
        aus.setdefault(eintrag["calc_type"], set()).update(
            m for m in eintrag.get("product_types") or [] if isinstance(m, str))
    return aus


def ist_kalkulationsname(wert) -> bool:
    """Genau so, wie der Dialog sie schrieb („PE Reg.“, „LDPE“) - die
    Materialien der Produkte sind Schluessel in Kleinschreibung („ldpe“)."""
    return isinstance(wert, str) and wert.strip() in KALKULATIONSNAMEN


def _zeigt_auf(name, material, zurueck: dict) -> bool:
    """Gehoert ``name`` (Kalkulationsname oder Material) zu ``material``?"""
    if _name(name) == _name(material):
        return True
    treffer = next((k for k in zurueck if _name(k) == _name(name)), None)
    return treffer is not None and material in zurueck[treffer]


def materialien_der_position(position: dict) -> list:
    """Hauptmaterial und ``material_alternatives`` (je Schluessel einmal)."""
    aus, gesehen = [], set()
    for quelle in [position] + [a for a in position.get("material_alternatives") or [] if isinstance(a, dict)]:
        if not quelle.get("material"):
            continue
        eintrag = {"material": quelle.get("material"),
                   "material_thickness": quelle.get("material_thickness"),
                   "compound_materials": [dict(c) for c in quelle.get("compound_materials") or []
                                          if isinstance(c, dict)]}
        schluessel = material_schluessel(eintrag)
        if schluessel not in gesehen:
            gesehen.add(schluessel)
            aus.append(eintrag)
    return aus


def _verbund_passt(zeile_verbund: list, ziel_verbund: list, zurueck: dict) -> bool:
    zeile_verbund = [c for c in zeile_verbund or [] if isinstance(c, dict) and (c.get("material") or c.get("thickness"))]
    ziel_verbund = [c for c in ziel_verbund or [] if isinstance(c, dict) and (c.get("material") or c.get("thickness"))]
    if len(zeile_verbund) != len(ziel_verbund):
        return False
    return all(_zeigt_auf(z.get("material"), c.get("material"), zurueck)
               and _dicke(z.get("thickness")) == _dicke(c.get("thickness"))
               for z, c in zip(zeile_verbund, ziel_verbund))


def rueckfuehrung(zeile: dict, kandidaten: list, zurueck: dict):
    """``(ziel, grund)``: das Material der Position, auf das die Zeile
    zurueckgefuehrt wird. ``(None, None)``: nichts zu tun (kein
    Kalkulationsname an der Zeile); ``(None, grund)``: geht nicht eindeutig."""
    name = zeile.get("material")
    verbund = [c for c in zeile.get("compound_materials") or [] if isinstance(c, dict)]
    kalk_material = ist_kalkulationsname(name)
    if not kalk_material and not any(ist_kalkulationsname(c.get("material")) for c in verbund):
        return None, None
    if kalk_material:
        passend = [k for k in kandidaten if _zeigt_auf(name, k["material"], zurueck)]
        if not passend:
            return None, f"keine Zuordnung fuer {_text(name)} zu einem Material der Position"
    else:
        passend = [k for k in kandidaten if k["material"] == name]
        if not passend:
            return None, "Verbund mit Kalkulationsnamen, Material passt zu keinem der Position"
    passend = [k for k in passend if _dicke(k["material_thickness"]) == _dicke(zeile.get("material_thickness"))]
    if not passend:
        return None, f"Staerke {_text(zeile.get('material_thickness'))} passt zu keinem Material der Position"
    passend = [k for k in passend if _verbund_passt(verbund, k["compound_materials"], zurueck)]
    if not passend:
        return None, "Verbund passt zu keinem Material der Position"
    if len(passend) > 1:
        return None, "mehrdeutig: " + ", ".join(
            f"{k['material']} {k['material_thickness']}" for k in passend)
    return passend[0], None


def _eingaben_der_zeile(zeile: dict) -> dict:
    """Die Kalkulationseingaben, die der alte Dialog in die Zeile schrieb."""
    def zahl(w):
        z = zahl_lesen(w)
        return None if ist_unlesbar(z) else z
    menge = zahl(zeile.get("quantity"))
    return {
        "material": zeile.get("material") if ist_kalkulationsname(zeile.get("material")) else None,
        "material_staerke": zahl(zeile.get("material_thickness")),
        "verbund_materialien": [{"material": c.get("material"), "staerke": zahl(c.get("thickness"))}
                                for c in zeile.get("compound_materials") or [] if isinstance(c, dict)],
        "menge": None if menge is None else int(menge),
        "quotation": zahl(zeile.get("purchase_price_per_1000")),
    }


def _freigegeben(sammlung: str, doc: dict, position: dict) -> bool:
    if sammlung == "order_confirmations":
        return True
    if sammlung != "sales_quotes":
        return False
    return doc.get("status") in FREIGEGEBEN or position.get("selected_quantity") not in (None, "")


def _mit_alternative_freigegeben(position: dict) -> bool:
    """Die Freigabe hat eine Material-Alternative in die Hauptfelder
    geschrieben - das urspruengliche Hauptmaterial ist nicht mehr bekannt."""
    alt = position.get("selected_material_alt")
    gewaehlt = isinstance(alt, (int, float)) and not isinstance(alt, bool) and alt >= 0
    return gewaehlt or bool(position.get("selected_material"))


def _zeile_kurz(zeile) -> str:
    if not zeile:
        return "keine"
    return (f"{zeile.get('material')} {zeile.get('material_thickness')} x {zeile.get('quantity')} "
            f"VK {zeile.get('selected_vk_per_1000')} EK {zeile.get('purchase_price_per_1000')} "
            f"Lieferant {zeile.get('supplier_name') or zeile.get('supplier_id')}")


def position_reparieren(sammlung: str, doc: dict, position: dict, zurueck: dict):
    """``(neue_position | None, aenderungen, meldungen)`` fuer eine Position."""
    zeilen = position.get("variants")
    if not isinstance(zeilen, list) or not zeilen:
        return None, [], []
    neu = copy.deepcopy(position)
    aenderungen, meldungen = [], []

    # a. Verschachtelung
    if isinstance(neu.get("price_calculation"), dict):
        neu["price_calculation"] = ohne_verschachtelung(neu["price_calculation"])
        if neu["price_calculation"] != position.get("price_calculation"):
            aenderungen.append("Kalkulation der Position ohne _variants")
    # Seit der Freigabe mit `offered_spec` (2026-11-27) ist das angebotene
    # Hauptmaterial bekannt: dann gilt es als Kandidat, und nichts ist gesperrt.
    angeboten = isinstance(position.get("offered_spec"), dict)
    kandidaten = materialien_der_position(
        {**position, **angebotene_spezifikation(position)} if angeboten else position)
    gesperrt = (not angeboten and _freigegeben(sammlung, doc, position)
                and _mit_alternative_freigegeben(position))

    neue_zeilen = []
    for nr, zeile in enumerate(zeilen, start=1):
        if not isinstance(zeile, dict):
            neue_zeilen.append(zeile)
            continue
        z = copy.deepcopy(zeile)
        if isinstance(z.get("price_calculation"), dict):
            z["price_calculation"] = ohne_verschachtelung(z["price_calculation"])
            if z["price_calculation"] != zeile.get("price_calculation"):
                aenderungen.append(f"Zeile {nr}: _variants entfernt")
        # b. Text -> Zahl
        z, unlesbar = zahlen_der_zeile(z)
        geaendert = [f for f in FELDNAMEN if f in z and z[f] != zeile.get(f)]
        if geaendert:
            aenderungen.append(f"Zeile {nr}: Zahl statt Text bei {', '.join(geaendert)}")
        for feld, wert in unlesbar:
            meldungen.append(f"Zeile {nr}: {feld} {_text(wert)} unlesbar - bleibt")
        # c. Kalkulationsnamen - nie an einer nicht angebotenen bzw. nicht
        # zugeordneten Zeile (die Maske legt sie mit `is_offered: false` ab;
        # zurueckgefuehrt doppelte sie eine Zeile der Kombination) und nie an
        # einer Zeile voller Identitaet (Preis je Kombination: entsteht erst
        # nach dem Kalkulationsdialog, Optik und Druck bleiben unberuehrt).
        if not ist_angeboten(z) or volle_identitaet(z):
            ziel, grund = None, None
        else:
            ziel, grund = rueckfuehrung(z, kandidaten, zurueck)
        if ziel is not None and gesperrt:
            ziel, grund = None, ("freigegeben mit Material-Alternative, das urspruengliche "
                                 f"Hauptmaterial ist nicht mehr bekannt - {_text(z.get('material'))} bleibt")
        if grund:
            meldungen.append(f"Zeile {nr} ({_text(z.get('material'))} {z.get('material_thickness')}): {grund}")
        if ziel is not None:
            kalk = z.get("price_calculation") if isinstance(z.get("price_calculation"), dict) else {}
            if not isinstance(kalk.get("eingaben"), dict):
                kalk = {**kalk, "eingaben": _eingaben_der_zeile(z)}
            vorher = (z.get("material"), z.get("material_thickness"), z.get("compound_materials"))
            z["material"] = ziel["material"]
            dicke = zahl_lesen(ziel["material_thickness"])
            z["material_thickness"] = ziel["material_thickness"] if ist_unlesbar(dicke) else dicke
            z["compound_materials"] = copy.deepcopy(ziel["compound_materials"])
            z["price_calculation"] = kalk
            aenderungen.append(f"Zeile {nr}: {_text(vorher[0])} {vorher[1]} -> "
                               f"{_text(z['material'])} {z['material_thickness']}"
                               + ("" if vorher[2] == z["compound_materials"] else
                                  f", Verbund {_text(vorher[2])} -> {_text(z['compound_materials'])}"))
        neue_zeilen.append(z)
    neu["variants"] = neue_zeilen
    if neu == position:
        return None, [], meldungen
    return neu, aenderungen, meldungen


async def _kandidaten(db, sammlung, nummernfeld, nur):
    """Belege mit Zeilen an einer Position. Eigene Funktion, damit der Test
    zwischen Lesen und Schreiben eingreifen kann."""
    filter_ = {"items.variants.0": {"$exists": True}}
    if nur:
        filter_["$or"] = [{nummernfeld: nur}, {"id": nur}]
    return await db[sammlung].find(filter_, {"_id": 0}).to_list(None)


async def reparieren(db, *, anwenden: bool = False, ausgabe=print, nur=None,
                     zuordnung=None) -> dict:
    """``{"geaendert", "preis", "gemeldet", "uebersprungen"}``.

    ``geaendert``: ``(sammlung, nummer, position, aenderungen)``; ``preis``:
    ``(sammlung, nummer, position, alt, neu)`` fuer freigegebene Angebote und
    ABs, deren geltende Zeile oder Summe sich aendert; ``gemeldet``:
    ``(sammlung, nummer, position, meldung)`` - geht nicht automatisch;
    ``uebersprungen``: Belege, die sich zwischen Lesen und Schreiben geaendert
    haben. ``zuordnung`` ersetzt die Material-Zuordnung der Datenbank (Test).
    """
    zurueck = umkehrung(await zuordnung_laden(db) if zuordnung is None else zuordnung)
    geaendert, preis, gemeldet = [], [], []
    uebersprungen = 0
    for sammlung, nummernfeld in SAMMLUNGEN:
        for doc in await _kandidaten(db, sammlung, nummernfeld, nur):
            nummer = doc.get(nummernfeld) or doc.get("id")
            status = doc.get("status")
            setzen, bedingungen, teile = {}, {"id": doc["id"]}, []
            neue_items = list(doc.get("items") or [])
            for i, position in enumerate(doc.get("items") or []):
                if not isinstance(position, dict):
                    continue
                pos = position.get("position_number") or i + 1
                neu, aenderungen, meldungen = position_reparieren(sammlung, doc, position, zurueck)
                for m in meldungen:
                    gemeldet.append((sammlung, nummer, pos, m))
                    ausgabe(f"  ? {sammlung} {nummer} ({status}) Pos. {pos}: {m}")
                if neu is None:
                    continue
                neue_items[i] = neu
                geaendert.append((sammlung, nummer, pos, aenderungen))
                teile.append(f"Pos. {pos}: " + "; ".join(aenderungen))
                for feld in ("variants", "price_calculation"):
                    if neu.get(feld) != position.get(feld):
                        setzen[f"items.{i}.{feld}"] = neu.get(feld)
                        bedingungen[f"items.{i}.{feld}"] = position.get(feld)
                if _freigegeben(sammlung, doc, position):
                    alt_zeile, neu_zeile = gewaehlte_zeile(position), gewaehlte_zeile(neu)
                    stand = "approved" if sammlung == "order_confirmations" else status
                    alt_summe = calculate_item_total(position, stand)
                    neu_summe = calculate_item_total(neu, stand)
                    alt_index = next((k for k, v in enumerate(position["variants"]) if v is alt_zeile), None)
                    neu_index = next((k for k, v in enumerate(neu["variants"]) if v is neu_zeile), None)
                    if alt_index != neu_index or abs((alt_summe or 0) - (neu_summe or 0)) >= CENT:
                        preis.append((sammlung, nummer, pos, (alt_index, alt_summe), (neu_index, neu_summe)))
                        ausgabe(f"  ! {sammlung} {nummer} ({status}) Pos. {pos}: geltende Zeile "
                                f"{'-' if alt_index is None else alt_index + 1} ({_zeile_kurz(alt_zeile)}) -> "
                                f"{'-' if neu_index is None else neu_index + 1} ({_zeile_kurz(neu_zeile)}), "
                                f"Summe {alt_summe:.2f} -> {neu_summe:.2f}")
            if not setzen:
                continue
            groesse_alt = _groesse(doc)
            groesse_neu = _groesse({**doc, "items": neue_items})
            ausgabe(f"  ~ {sammlung} {nummer} ({status}) " + " | ".join(teile)
                    + (f" | {groesse_alt} -> {groesse_neu} Bytes" if groesse_neu != groesse_alt else ""))
            if anwenden:
                ergebnis = await db[sammlung].update_one(bedingungen, {"$set": setzen})
                if not ergebnis.matched_count:
                    uebersprungen += 1
                    ausgabe(f"  - {sammlung} {nummer}: inzwischen geaendert - uebersprungen")
    return {"geaendert": geaendert, "preis": preis, "gemeldet": gemeldet,
            "uebersprungen": uebersprungen}


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    parser.add_argument("--nur", metavar="BELEG",
                        help="nur diesen Beleg (Nummer oder ID) betrachten")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await reparieren(db, anwenden=args.apply, nur=args.nur)
        if ergebnis["preis"]:
            print(f"\n{len(ergebnis['preis'])} Position(en) in freigegebenen Angeboten oder ABs, "
                  "deren geltende Zeile oder Summe sich dadurch aendert (Zeilen mit !) - "
                  "vor --apply ansehen; danach scripts.pruefe_freigabe_zeilen laufen lassen.")
        if ergebnis["gemeldet"]:
            print(f"\n{len(ergebnis['gemeldet'])} Stelle(n) gehen nicht automatisch (Zeilen mit ?) - "
                  "bitte von Hand pruefen (Material der Zeile in der Einkaufsanfrage).")
        if ergebnis["uebersprungen"]:
            print(f"{ergebnis['uebersprungen']} Beleg(e) inzwischen geaendert - "
                  "uebersprungen, bitte erneut laufen lassen.")
        if not ergebnis["geaendert"]:
            print("Keine Preiszeile zu reparieren - nichts zu tun.")
        else:
            print(f"\n{len(ergebnis['geaendert'])} Position(en) "
                  f"{'repariert' if args.apply else 'zu reparieren'}.")
        return 1 if ergebnis["gemeldet"] else 0
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
