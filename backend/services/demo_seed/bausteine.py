"""
Bausteine der Vorgaenge: je ein Arbeitsschritt des Betriebs als
Endpunktaufruf in der Rolle, die ihn ausfuehrt, danach rueckdatiert.

Jeder Baustein nimmt den Zeitpunkt ``ziel`` und datiert genau die Felder,
die der Endpunkt gestempelt hat (`Motor.datieren`). Die Vorgaenge
(`vorgaenge`, `auftraege`, `lager`, `buchhaltung`) setzen sie zusammen und
melden sie beim Zeitplan an.

Gelesen wird hier und da direkt aus der Datenbank (welche
Verpackungsposition ein Wareneingang angelegt hat) - geschrieben wird nur
ueber die Endpunkte, mit den Ausnahmen, die der jeweilige Baustein nennt.
"""
from __future__ import annotations

import base64
import re
import zlib
from datetime import datetime, timedelta

from .motor import Motor, SeedFehler

# ---------------------------------------------------------------------------
# Kleinkram
# ---------------------------------------------------------------------------


def iso_tag(zeitpunkt: datetime) -> str:
    """``JJJJ-MM-TT`` des Zeitpunkts in deutscher Zeit."""
    from utils.liefertermine import deutsche_zeit

    return deutsche_zeit(zeitpunkt).date().isoformat()


def kw(zeitpunkt: datetime) -> tuple[int, int]:
    """``(KW, Jahr)`` des Zeitpunkts (ISO, deutsche Zeit)."""
    from utils.liefertermine import deutsche_zeit

    jahr, woche, _ = deutsche_zeit(zeitpunkt).date().isocalendar()
    return woche, jahr


def stunde(zeitpunkt: datetime) -> int:
    """Die Stunde des Zeitpunkts in deutscher Zeit."""
    from utils.liefertermine import deutsche_zeit

    return deutsche_zeit(zeitpunkt).hour


def lieferant_nach_id(m: Motor, lieferant_id: str) -> dict:
    return next(l for l in m.stamm.alle("lieferanten").values() if l["id"] == lieferant_id)


def kontakt(m: Motor, kunde: str) -> dict:
    """Der Hauptansprechpartner eines Demo-Kunden."""
    k = m.stamm.kunde(kunde)
    return next((c for c in k.get("contacts") or [] if c.get("is_primary")),
                (k.get("contacts") or [{}])[0])


def kundenname(m: Motor, kunde: str) -> str:
    k = m.stamm.kunde(kunde)
    return k.get("company") or f"{k.get('first_name', '')} {k.get('last_name', '')}".strip()


def _pruefe_ergebnisse(antwort: dict, pfad: str) -> dict:
    """Wareneingang & Co. antworten 200 und melden Fehler je Zeile."""
    for zeile in (antwort or {}).get("results") or []:
        if zeile.get("error"):
            raise SeedFehler(f"{pfad}: {zeile['error']}")
    return antwort


# ---------------------------------------------------------------------------
# Dateien: kleine, selbst erzeugte Druckdaten und Belege
# ---------------------------------------------------------------------------

def pdf_datei(titel: str, zeilen: list[str]) -> bytes:
    """Ein kleines, gueltiges PDF (eine Seite, Helvetica) - die Druckvorlage
    bzw. die Rechnung des Lieferanten. Ohne Bibliothek gebaut, damit die
    Demo auch ohne WeasyPrint laeuft; die Signatur ``%PDF-`` prueft der
    Upload (`utils/uploads.pruefe_upload`)."""
    def text(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    inhalt = ["BT", "/F1 16 Tf", "72 770 Td", f"({text(titel)}) Tj", "/F1 11 Tf"]
    for zeile in zeilen:
        inhalt += ["0 -18 Td", f"({text(zeile)}) Tj"]
    inhalt.append("ET")
    strom = "\n".join(inhalt).encode("latin-1", "replace")
    objekte = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(strom)).encode() + b" >>\nstream\n" + strom + b"\nendstream",
    ]
    aus = bytearray(b"%PDF-1.4\n")
    stellen = []
    for nummer, obj in enumerate(objekte, 1):
        stellen.append(len(aus))
        aus += f"{nummer} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(aus)
    aus += f"xref\n0 {len(objekte) + 1}\n0000000000 65535 f \n".encode()
    for stelle in stellen:
        aus += f"{stelle:010d} 00000 n \n".encode()
    aus += (f"trailer\n<< /Size {len(objekte) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(aus)


def png_datei(breite: int = 120, hoehe: int = 60, farbe=(134, 21, 75)) -> bytes:
    """Ein kleines PNG (ein Logo-Entwurf als Druckdatei): Flaeche in der
    Farbe, Rand weiss."""
    import struct

    def block(art: bytes, daten: bytes) -> bytes:
        return (struct.pack(">I", len(daten)) + art + daten
                + struct.pack(">I", zlib.crc32(art + daten) & 0xFFFFFFFF))

    zeilen = bytearray()
    for y in range(hoehe):
        zeilen.append(0)
        for x in range(breite):
            rand = x < 6 or y < 6 or x >= breite - 6 or y >= hoehe - 6
            zeilen += bytes((255, 255, 255) if rand else farbe)
    kopf = struct.pack(">IIBBBBB", breite, hoehe, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + block(b"IHDR", kopf)
            + block(b"IDAT", zlib.compress(bytes(zeilen), 9)) + block(b"IEND", b""))


async def druckdatei(m: Motor, kunde: str, dateiname: str, inhalt: bytes, *, ziel: datetime,
                     anzeigename: str | None = None, als: str = "verkauf") -> dict:
    """Druckdatei beim Kunden hinterlegen (`POST /customer-files`, der Weg
    des Upload-Dialogs) und als Positionsanhang zurueckgeben."""
    meta = await m.post("/api/customer-files", als=als, json={
        "customer_id": m.stamm.kunde(kunde)["id"], "filename": dateiname,
        "display_name": anzeigename, "file_data": base64.b64encode(inhalt).decode()})
    await m.datieren("customer_files", meta["id"], ziel, felder=("uploaded_at",))
    return {"file_id": meta["id"], "filename": meta.get("filename") or dateiname,
            "uploaded_at": ziel.isoformat(), "uploaded_by": m.stamm.nutzer(als)["id"],
            "display_name": meta.get("display_name") or anzeigename,
            "file_type": meta.get("file_type"), "file_size": meta.get("file_size")}


# ---------------------------------------------------------------------------
# Verkauf
# ---------------------------------------------------------------------------

async def position(m: Motor, produkt: str, *, menge: int, vk: float | None = None,
                   ek: float | None = None, lieferant: str | None = None, spec: dict,
                   werte: dict, nummer: int = 1, staffeln=(), lieferzeit=(1, 1),
                   **extra) -> dict:
    """Eine Position fuer Anfrage oder Angebot, mit Gewicht nach den
    Geschaeftsregeln (`Motor.gewicht`) und dem Template des Produkts."""
    p = m.stamm.produkt(produkt)
    t = m.stamm.template(produkt)
    item = {"position_number": nummer, "article_id": p["id"], "article_name": p["name"],
            "quantity": menge, "template_id": t["id"], "template_version": t["version"],
            "template_values": werte, "delivery_time_min": lieferzeit[0],
            "delivery_time_max": lieferzeit[1], **spec,
            "weight_per_1000": await m.gewicht(produkt, spec)}
    if vk is not None:
        item["price_per_1000"] = vk
    if ek is not None:
        item["purchase_price_per_1000"] = ek
    if lieferant:
        l = m.stamm.lieferant(lieferant)
        item.update(supplier_id=l["id"], supplier_name=l["name"])
    if staffeln:
        item["staffed_prices"] = [{"quantity": menge, "price_per_1000": vk}] + [
            {"quantity": q, "price_per_1000": p_} for q, p_ in staffeln]
    item.update(extra)
    return item


async def angebot(m: Motor, kunde: str, items: list, *, ziel: datetime, als: str = "verkauf",
                  **felder) -> dict:
    """Angebot direkt anlegen (`POST /sales-quotes`, CLAUDE.md §5.1b)."""
    q = await m.post("/api/sales-quotes", als=als, json={
        "customer_id": m.stamm.kunde(kunde)["id"], "items": items, **felder})
    await m.datieren("sales_quotes", q["id"], ziel)
    return q


async def summen_nachziehen(m: Motor, angebot_id: str, *, ziel: datetime) -> None:
    """Die Summen speichern, die die Detailseite anzeigt: `GET` rechnet sie
    neu (Varianten, Fracht), ein `PUT` ohne Summen laesst die alten stehen -
    die Detailseite schickt sie beim Speichern mit (`quoteTotals`)."""
    q = await m.get(f"/api/sales-quotes/{angebot_id}", als="verkauf")
    await m.put(f"/api/sales-quotes/{angebot_id}", als="verkauf", json={
        k: q[k] for k in ("subtotal", "tax_amount", "total_amount")})
    await m.datieren("sales_quotes", angebot_id, ziel, felder=("updated_at",))


async def versenden(m: Motor, belegart: str, beleg_id: str, *, als: str, an: list,
                    ziel: datetime) -> None:
    """Versand ohne Mail (`Motor.als_versendet`)."""
    await m.als_versendet(belegart, beleg_id, als=als, empfaenger=an, ziel=ziel)


def _spezifikation(quelle: dict) -> dict:
    """Die sieben Spezifikationsfelder, Verbund immer als Liste."""
    from utils.preiszeilen import SPEZ_FELDER

    spez = {f: quelle.get(f) for f in SPEZ_FELDER}
    if not isinstance(spez["compound_materials"], list):
        spez["compound_materials"] = []
    return spez


def freigabe_position(position: dict, *, menge=None, material_alt: int = -1,
                      druck_alt: int = -1) -> dict:
    """Die Position, wie der Freigabe-Dialog sie speichert - freigegeben,
    gewaehlt ueber die Auswahllisten (`quote/freigabeAuswahl.freigabePosition`,
    CLAUDE.md 5.4 "Freigabe bis Rechnung"): die gewaehlte Spezifikation in
    den Hauptfeldern (Alternative ``-1`` = das Angebotene), ``selected_*``,
    Template-Alternativen auf ``primary`` aufgeloest und einmalig
    ``offered_spec`` = die Hauptauswahl vor dem Ueberschreiben (nicht bei
    Altzeilen, nicht bei einer Freigabe vor Schritt D mit Alternative).
    Die Zellenwahl (Zeilen voller Identitaet) braucht die Demo nicht.
    `tests/test_demo_seed.py` vergleicht ueber Node mit der echten Datei."""
    from utils.preiszeilen import (DRUCKTEIL, angebotene_spezifikation, freigegebene_menge,
                                   volle_identitaet, zeilen)

    def stelle(wert):
        return wert if isinstance(wert, int) and not isinstance(wert, bool) else -1

    angebot_da = isinstance(position.get("offered_spec"), dict)
    altfreigabe = (freigegebene_menge(position) is not None and not angebot_da
                   and (stelle(position.get("selected_material_alt")) >= 0
                        or stelle(position.get("selected_print_alt")) >= 0))
    sichern = not angebot_da and not altfreigabe and all(volle_identitaet(z) for z in zeilen(position))

    spez = _spezifikation(angebotene_spezifikation(position))
    mat = (position.get("material_alternatives") or [])[material_alt] if material_alt >= 0 else None
    if isinstance(mat, dict):
        spez.update({f: mat[f] for f in ("material", "material_thickness", "material_look") if f in mat})
        if isinstance(mat.get("compound_materials"), list):
            spez["compound_materials"] = mat["compound_materials"]
    druck = (position.get("print_alternatives") or [])[druck_alt] if druck_alt >= 0 else None
    if isinstance(druck, dict):
        spez.update({f: druck[f] for f in DRUCKTEIL if f in druck})

    werte = {k: (w["primary"] if isinstance(w, dict) and "primary" in w else w)
             for k, w in (position.get("template_values") or {}).items()}
    return {**position, **({"offered_spec": _spezifikation(position)} if sichern else {}), **spez,
            "approved": True,
            "selected_quantity": menge if menge is not None
            else (position.get("selected_quantity") or position.get("quantity")),
            "selected_material_alt": material_alt, "selected_print_alt": druck_alt,
            "template_values": werte}


async def freigabe(m: Motor, angebot_id: str, *, ziel: datetime, auswahl: dict | None = None,
                   als: str = "verkauf") -> dict:
    """Freigabe wie der Freigabe-Dialog (`ApprovalModal`): je Position
    `freigabe_position` mit der gewaehlten Staffel (``auswahl``: ``{Stelle:
    {"selected_quantity": …}}``, sonst die angebotene Menge), per ``PUT`` -
    dann `approve` (rechnet die Summen nach)."""
    q = await m.get(f"/api/sales-quotes/{angebot_id}", als=als)
    items = [freigabe_position(item, menge=(auswahl or {}).get(i, {}).get("selected_quantity"))
             for i, item in enumerate(q["items"])]
    await m.put(f"/api/sales-quotes/{angebot_id}", als=als, json={"items": items})
    await m.post(f"/api/sales-quotes/{angebot_id}/approve", als=als)
    await m.datieren("sales_quotes", angebot_id, ziel, felder=("approved_at", "updated_at"))
    return await m.get(f"/api/sales-quotes/{angebot_id}", als=als)


async def laufzettel(m: Motor, angebot_id: str, kunde: str, *, ziel: datetime,
                     **felder) -> dict:
    """Laufzettel zum Angebot (`POST /running-sheets`) - Kundendaten wie die
    Vorbelegung des Formulars aus dem Stamm (CLAUDE.md §5.13)."""
    k = m.stamm.kunde(kunde)
    kont = kontakt(m, kunde)
    q = await m.get(f"/api/sales-quotes/{angebot_id}", als="verkauf")
    adr = (k.get("delivery_addresses") or [None])[0] or k.get("billing_address") or {}
    daten = {
        "quote_id": angebot_id, "customer_name": kundenname(m, kunde),
        "country": (k.get("billing_address") or {}).get("country") or "Deutschland",
        "contact_person": f"{kont.get('first_name', '')} {kont.get('last_name', '')}".strip(),
        "customer_number": k.get("customer_number"),
        "delivery_address": ", ".join(x for x in (adr.get("company"), adr.get("street"),
                                                  f"{adr.get('postal_code', '')} {adr.get('city', '')}".strip())
                                      if x),
        "delivery_country": adr.get("country") or "Deutschland",
        "delivery_time": k.get("delivery_times"),
        "shipping_conditions": "Mit Hebebühne" if k.get("has_loading_dock") is False else None,
        "neutral_labels": bool(k.get("neutral_labels")),
        "order_confirmation_email": k.get("email_order_confirmation"),
        "invoice_email": k.get("email_invoices"),
        "payment_terms": k.get("payment_terms"),
        "max_pallet_height": k.get("max_pallet_height"),
        "articles": [{"article_name": it["article_name"], "quantity": int(it.get("quantity") or 0),
                      "price": float(it.get("price_per_1000") or 0),
                      "material": it.get("material")} for it in q["items"]],
        **felder,
    }
    if k.get("frei_haus") and "miscellaneous" not in felder:
        daten["miscellaneous"] = "Frei Haus"
    blatt = await m.post("/api/running-sheets", als="verkauf", json=daten)
    await m.datieren("running_sheets", blatt["id"], ziel)
    return blatt


# ---------------------------------------------------------------------------
# Preiszeilen (Preis je Kombination, CLAUDE.md 5.4)
# ---------------------------------------------------------------------------
# Die Maske der Einkaufsanfrage zeigt zu einer Position ohne gespeicherte
# Zeilen den Satz aus `shared/preiszeilenErzeugen.preiszeilenDerPosition`
# (Material x Druck x Menge); der Einkauf traegt EK, Lieferant und Lieferzeit
# ein, schaltet "Anbieten" ab, wo kein Preis kam, und speichert. Der Server
# erzeugt keine Zeilen (`utils/preiszeilen_pflicht`), also baut die Demo den
# Satz wie die Maske: Kombinationen und Schluessel aus `utils/preiszeilen`,
# Aufbau der Zeile und Beschriftung wie im Browser. Nur der Fall ohne
# Bestand - die Demo legt jede Position einmal an.
# `tests/test_demo_seed.py` vergleicht das Ergebnis ueber Node mit der echten
# Datei.

_PUNKTZAHL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


def _leer_als_null(wert):
    return None if wert is None or (isinstance(wert, str) and not wert.strip()) else wert


def _als_zahl_text(wert):
    """Eine Staerke als Zahl, wenn sie ein Punktzahl-Text ist (``staerke``)."""
    w = _leer_als_null(wert)
    if isinstance(w, str) and _PUNKTZAHL.match(w.strip()):
        zahl = float(w.strip())
        return int(zahl) if zahl.is_integer() else zahl
    return w


def _zahl_text(wert) -> str:
    """``${wert}`` im Browser: 40 -> "40", 12.5 -> "12.5"."""
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    return str(wert)


def _ohne_aufloesen(wert, _feld):
    return wert


def beschriftung(produkteinstellungen: dict | None):
    """`utils/propertyResolver.createPropertyResolver`: Optionsschluessel ->
    Beschriftung aus Einstellungen -> Produkt, sonst der Schluessel."""
    altwerte = {"print_sides": {"one_sided": "1-seitig", "two_sided": "2-seitig"}}
    felder = {"material": "material_types", "material_look": "material_look_options",
              "print_sides": "print_sides_options", "color_count": "color_count_options",
              "print_motif": "print_motif_options"}
    nachschlagen = {}
    for feld, schluessel in felder.items():
        optionen = (produkteinstellungen or {}).get(schluessel)
        if isinstance(optionen, list):
            nachschlagen[feld] = {o["value"]: o.get("label") or o["value"]
                                  for o in optionen if isinstance(o, dict) and o.get("value")}

    def aufloesen(wert, feld):
        if not wert or wert == "none":
            return wert
        return (nachschlagen.get(feld, {}).get(wert)
                or altwerte.get(feld, {}).get(wert) or wert)
    return aufloesen


def staffel_mengen(position: dict) -> list:
    """``quantity`` zuerst, dann die Staffeln - ohne Dubletten und Werte <= 0."""
    from utils.preiszeilen import mengen_schluessel

    mengen = []
    for wert in [position.get("quantity")] + [s.get("quantity") for s in position.get("staffed_prices") or []
                                              if isinstance(s, dict)]:
        n = mengen_schluessel(wert)
        if n is not None and n > 0 and n not in mengen:
            mengen.append(n)
    return mengen


def _material_text(q: dict, aufloesen, mit_optik: bool) -> str:
    name = aufloesen(q["material"], "material") or "" if q.get("material") else ""
    dicke = f" {_zahl_text(q['material_thickness'])} µ" if q.get("material_thickness") else ""
    teile = [f"{name}{dicke}".strip()]
    if mit_optik and q.get("material_look"):
        teile.append(aufloesen(q["material_look"], "material_look"))
    teile += [f"{aufloesen(cm['material'], 'material')} {_zahl_text(cm['thickness'])} µ"
              for cm in q.get("compound_materials") or []
              if isinstance(cm, dict) and cm.get("material") and cm.get("thickness")]
    return " / ".join(t for t in teile if t)


def _druck_text(q: dict, aufloesen) -> str:
    seiten = q.get("print_sides") if q.get("print_sides") and q.get("print_sides") != "none" else None
    if not seiten and str(q.get("print_sides") or "") == "none":
        return "unbedruckt"
    farben = q.get("color_count")
    farben = farben if farben is not None and str(farben).strip() and str(farben) != "0" else None
    teile = [aufloesen(seiten, "print_sides") if seiten else None,
             aufloesen(str(farben), "color_count") if farben else None,
             f"Motiv: {aufloesen(q['print_motif'], 'print_motif')}" if q.get("print_motif") else None]
    return " / ".join(t for t in teile if t) or "unbedruckt"


def _mengen_text(menge) -> str:
    return f"{menge:,} Stk".replace(",", ".") if isinstance(menge, int) and menge > 0 else "ohne Menge"


def preiszeilen_der_position(position: dict, aufloesen=_ohne_aufloesen) -> list:
    """Die Preiszeilen einer Position ohne gespeicherte Zeilen, wie die Maske
    der Einkaufsanfrage sie zeigt (`preiszeilenDerPosition(position, [])`):
    Kombinationen (`utils/preiszeilen.kombinationen`) x Mengen, je Zeile die
    volle Identitaet (``key_version`` 2), angeboten, ohne Preis und ohne
    Lieferant; ``is_base`` an Hauptmaterial x Hauptdruck x Basismenge.
    Eine Kombination mit hoechstens einer Menge braucht keine Zeilen (``[]``)."""
    from utils.preiszeilen import druck_schluessel, kombinationen, material_schluessel, optik_schluessel

    kombis = kombinationen(position)
    mengen = staffel_mengen(position)
    if len(kombis) <= 1 and len(mengen) <= 1:
        return []
    materialien = {material_schluessel(k) for k in kombis}
    unterschied = {
        "material": len(materialien) > 1,
        "optik": len({(material_schluessel(k), optik_schluessel(k)) for k in kombis}) > len(materialien),
        "druck": len({druck_schluessel(k) for k in kombis}) > 1,
        "menge": len(mengen) > 1,
    }
    basis_menge = mengen[0] if mengen else None
    basis_gesetzt = False
    zeilen = []
    for kombi in kombis:
        identitaet = {
            "material": _leer_als_null(kombi.get("material")),
            "material_thickness": _als_zahl_text(kombi.get("material_thickness")),
            "material_look": _leer_als_null(kombi.get("material_look")),
            "compound_materials": kombi.get("compound_materials")
            if isinstance(kombi.get("compound_materials"), list) else [],
            "print_sides": _leer_als_null(kombi.get("print_sides")),
            "color_count": None if _leer_als_null(kombi.get("color_count")) is None
            else str(kombi["color_count"]),
            "print_motif": _leer_als_null(kombi.get("print_motif")),
        }
        for menge in mengen or [None]:
            ist_basis = (not basis_gesetzt and kombi["ist_hauptmaterial"] and kombi["ist_hauptdruck"]
                         and menge == basis_menge)
            basis_gesetzt = basis_gesetzt or ist_basis
            teile = []
            if unterschied["material"] or unterschied["optik"]:
                teile.append(_material_text(identitaet, aufloesen, unterschied["optik"]))
            if unterschied["druck"]:
                teile.append(_druck_text(identitaet, aufloesen))
            if unterschied["menge"]:
                teile.append(_mengen_text(menge))
            zeilen.append({
                **identitaet, "quantity": menge, "is_base": ist_basis,
                "label": " – ".join(t for t in teile if t), "is_offered": True, "key_version": 2,
                "supplier_id": None, "supplier_name": None,
                "delivery_time_min": None, "delivery_time_max": None,
                "purchase_price_per_1000": None, "selected_vk_per_1000": None,
                "supplier_delivery_time_min": None, "supplier_delivery_time_max": None,
                "price_calculation": None,
            })
    return zeilen


async def preiszeilen_mit_beschriftung(m: Motor, position: dict, *, als: str = "einkauf") -> list:
    """`preiszeilen_der_position` mit den Beschriftungen aus Einstellungen ->
    Produkt (`GET /product-settings`, wie die Seite sie laedt)."""
    einstellungen = await m.get("/api/product-settings", als=als)
    return preiszeilen_der_position(position, beschriftung(einstellungen))


# ---------------------------------------------------------------------------
# Einkauf
# ---------------------------------------------------------------------------

async def bestellentwurf(m: Motor, angebot_id: str, *, ziel: datetime) -> list[str]:
    """Freigegebenes Angebot -> Bestellung(en) im Entwurf, eine je Lieferant."""
    antwort = await m.post(f"/api/sales-quotes/{angebot_id}/convert-to-purchase-order",
                           als="verkauf")
    ids = [antwort["order_id"]] if antwort.get("order_id") else [o["order_id"] for o in antwort["orders"]]
    for oid in ids:
        await m.datieren("purchase_orders", oid, ziel)
    return ids


def klischee_einkauf(kundenbetrag: float) -> float:
    """Was der Lieferant je Klischee nimmt - in der Demo rund 80 % des
    Kundenbetrags, auf 5 EUR (der Kundenbetrag ist der aufgerundete Einkauf,
    `business_rules.cliche_cost_rounding`)."""
    return float(round(kundenbetrag * 0.8 / 5) * 5)


async def klischee_ek_eintragen(m: Motor, oid: str, *, ziel: datetime) -> list[int]:
    """"Klischee EK pruefen" (CLAUDE.md §5.4): eine Bestellung aus einem
    Angebot ohne bekannten Einkauf traegt kein Klischee, die Position ist
    markiert. Der Einkauf traegt den Betrag des Lieferanten auf der
    Detailseite ein (`OrderItemCard`; die Aenderung am Feld setzt das
    Kennzeichen zurueck, `utils/klischeeEk`) und speichert. Liefert die
    Positionsnummern."""
    po = await bestellung(m, oid)
    offen = [i for i in po["items"] if i.get("cliche_ek_pruefen")]
    if not offen:
        return []
    angebot = await m.db.sales_quotes.find_one({"id": po.get("sales_quote_id")}, {"_id": 0, "items": 1})
    kundenbetrag = {i.get("position_number"): i.get("cliche_costs")
                    for i in (angebot or {}).get("items") or []}
    for item in offen:
        betrag = kundenbetrag.get(item.get("quote_position_number") or item.get("position_number"))
        if not betrag:
            raise SeedFehler(f"Klischee EK zu {oid}: keine Angebotsposition mit Klischee.")
        item.update(cliche_costs=klischee_einkauf(betrag), cliche_ek_pruefen=False)
    await m.put(f"/api/purchase-orders/{oid}", als="einkauf", json={"items": po["items"]})
    await m.datieren("purchase_orders", oid, ziel, felder=("updated_at",))
    return [i.get("position_number") for i in offen]


async def bestellt(m: Motor, oid: str, *, ziel: datetime, angebot_id: str | None = None) -> dict | None:
    """"Bestellt" (Einkauf): legt bzw. uebernimmt die AB (CLAUDE.md §5.5d/e).
    Termine rechnet der Motor mit dem rueckdatierten Zeitpunkt neu.

    Vorher traegt der Einkauf den Klischee-EK nach, wo die Bestellung ihn
    verlangt (`klischee_ek_eintragen`) - die Rueckfrage zu "Bestellt" nennt
    solche Positionen.

    Seit 2026-11-26 gibt es eine AB je Angebot: "Bestellt" legt sie an oder
    haengt die Bestellung an die vorhandene (``purchase_order_ids``); eine
    Sammelbestellung bekommt je Angebot dahinter eine. Neu angelegte ABs
    wandern ganz auf ``ziel``, schon vorhandene nur mit ``updated_at``.
    Liefert die AB, deren erste Bestellung ``oid`` ist, sonst die erste der
    Bestellung."""
    from routes.helpers.confirmations import bestellung_der_ab_filter

    await klischee_ek_eintragen(m, oid, ziel=ziel)
    vorher = {a["id"] async for a in m.db.order_confirmations.find({}, {"_id": 0, "id": 1})}
    await m.put(f"/api/purchase-orders/{oid}", als="einkauf", json={"status": "ordered"})
    # `ordered_at` stempelt "Bestellt" seit 2026-12-02 (Bestellvolumen im Dashboard).
    await m.datieren("purchase_orders", oid, ziel, felder=("ordered_at", "updated_at"), bestellt_am=ziel)
    abs_ = await m.db.order_confirmations.find(bestellung_der_ab_filter(oid), {"_id": 0}).to_list(None)
    for ab in abs_:
        if ab["id"] not in vorher:
            await m.datieren("order_confirmations", ab["id"], ziel)
        elif ab.get("updated_at"):
            await m.datieren("order_confirmations", ab["id"], ziel, felder=("updated_at",))
    if angebot_id:
        await m.datieren("sales_quotes", angebot_id, ziel, felder=("updated_at",))
    ab = next((a for a in abs_ if a.get("purchase_order_id") == oid), abs_[0] if abs_ else None)
    return await m.get(f"/api/order-confirmations/{ab['id']}", als="verkauf") if ab else None


async def bestellung(m: Motor, oid: str) -> dict:
    return await m.get(f"/api/purchase-orders/{oid}", als="einkauf")


# ---------------------------------------------------------------------------
# Produktionsplan, Wareneingang, Logistik
# ---------------------------------------------------------------------------

async def lieferung(m: Motor, oid: str, index: int, *, ziel: datetime, menge: int | None = None,
                    boxen: list | None = None, notiz: str | None = None) -> dict:
    """Teillieferung im Produktionsplan (Einkauf), mit Boxen ``[(Anzahl,
    Stueck je Box), ...]`` - die Menge rechnet dann der Server (§5.5)."""
    rumpf = {"delivered_date": iso_tag(ziel), "notes": notiz}
    if boxen:
        rumpf["boxes"] = [{"count": n, "per_box": s} for n, s in boxen]
    else:
        rumpf["quantity"] = menge
    antwort = await m.post(f"/api/production-plan/{oid}/items/{index}/deliveries",
                           als="einkauf", json=rumpf)
    await m.datieren("purchase_orders", oid, ziel,
                     felder=(f"items[{index}].deliveries[-1].created_at", "updated_at"))
    return antwort["delivery"]


async def eingang(m: Motor, oid: str, index: int, menge: int, *, ziel: datetime) -> None:
    """Ist-Menge im Wareneingang erfassen (Lager).

    Das Eingangsdatum (``received_at``, schreibt der Endpunkt bei der ersten
    Erfassung) wandert mit auf ``ziel`` - daran haengen Liefertreue,
    Lieferzeit und die Wareneingaenge des Dashboards. Bei einer spaeteren
    Korrektur der Menge steht es schon und bleibt, wo es ist."""
    vorher = await m.db.purchase_orders.find_one({"id": oid}, {"_id": 0, "items.received_at": 1})
    positionen = (vorher or {}).get("items") or []
    erste_erfassung = not (index < len(positionen) and positionen[index].get("received_at"))
    antwort = await m.put("/api/warehouse/incoming/receive", als="lager", json={
        "items": [{"order_id": oid, "item_index": index, "delivered_quantity": menge}]})
    _pruefe_ergebnisse(antwort, "Wareneingang")
    felder = ("updated_at",)
    if erste_erfassung and menge > 0:
        felder += (f"items[{index}].received_at",)
    await m.datieren("purchase_orders", oid, ziel, felder=felder)


async def muster_eingang(m: Motor, oid: str, index: int, menge: int, *, ziel: datetime,
                         ort: str, notiz: str | None = None) -> dict:
    """Muster im Wareneingang zurueckbehalten (§5.5b)."""
    antwort = await m.post("/api/samples/from-incoming", als="lager", json={
        "order_id": oid, "item_index": index, "quantity": menge, "location": ort, "note": notiz})
    await _muster_datieren(m, antwort["sample_id"], ziel)
    return antwort


async def _muster_datieren(m: Motor, muster_id: str, ziel: datetime) -> None:
    """Das Muster und seine juengste Bewegung auf ``ziel``. Ein Muster, das
    schon frueher entstand, behaelt sein Anlagedatum."""
    muster = await m.db.sample_articles.find_one({"id": muster_id}, {"_id": 0, "created_at": 1,
                                                                    "updated_at": 1})
    bewegung = await m.db.sample_movements.find_one({"sample_id": muster_id}, {"_id": 0, "id": 1},
                                                    sort=[("created_at", -1)])
    if bewegung:
        await m.datieren("sample_movements", bewegung["id"], ziel, felder=("created_at",))
    if muster and abs((muster["updated_at"] - muster["created_at"]).total_seconds()) < 5:
        await m.datieren("sample_articles", muster_id, ziel, felder=("created_at", "updated_at"))
    else:
        await m.datieren("sample_articles", muster_id, ziel, felder=("updated_at",))


async def an_logistik(m: Motor, oid: str, index: int, *, ziel: datetime) -> dict:
    """Position an die Logistik geben (Lager) - es entsteht die
    Picklisten-Position."""
    antwort = await m.post("/api/warehouse/incoming/send-to-logistics", als="lager", json={
        "items": [{"order_id": oid, "item_index": index}]})
    _pruefe_ergebnisse(antwort, "An die Logistik")
    order = await m.db.purchase_orders.find_one({"id": oid}, {"_id": 0, "items": 1})
    nummer = order["items"][index].get("position_number")
    pi = await m.db.packing_items.find_one(
        {"purchase_order_id": oid, "position_number": nummer}, {"_id": 0},
        sort=[("created_at", 1)])
    if not pi:
        raise SeedFehler(f"An die Logistik: keine Picklisten-Position zu {oid}/{index}")
    await m.datieren("packing_items", pi["id"], ziel)
    await m.datieren("purchase_orders", oid, ziel, felder=("updated_at",))
    return pi


async def kommissionieren(m: Motor, ids: list, *, ziel: datetime) -> None:
    """Aus der Pickliste in die Kommissionierung (Logistik)."""
    await m.post("/api/packing-items/send-to-warehouse", als="lager", json={"packing_item_ids": ids})
    for i in ids:
        await m.datieren("packing_items", i, ziel, felder=("updated_at",))


async def verpacken(m: Motor, mengen: dict, *, ziel: datetime, fertig: bool = True,
                    packart: dict | None = None) -> None:
    """Kommissionierte Menge (und Packart) erfassen, danach "fertig"."""
    await m.put("/api/warehouse/packing/update", als="lager", json={"items": [
        {"packing_item_id": i, "quantity_packed": menge, **(packart or {})}
        for i, menge in mengen.items()]})
    if fertig:
        await m.put("/api/warehouse/packing/mark-done", als="lager",
                    json={"packing_item_ids": list(mengen)})
    for i in mengen:
        await m.datieren("packing_items", i, ziel, felder=("updated_at",))


async def fracht(m: Motor, kunde: str, ids: list, *, ziel: datetime, spediteur: str,
                 inhalt: str, gewicht: float | None = None, packart: str = "palette",
                 anonym: dict | None = None, abholung: datetime | None = None) -> dict:
    """Fracht anmelden (Logistik) - legt den Lieferschein an und setzt die
    Positionen auf versendet (§5.6b)."""
    k = m.stamm.kunde(kunde)
    adr = (k.get("delivery_addresses") or [None])[0] or k.get("billing_address") or {}
    rumpf = {"carrier": spediteur, "customer_id": k["id"], "customer_name": kundenname(m, kunde),
             "packing_item_ids": ids, "content_description": inhalt, "pack_type": packart,
             "weight_kg": gewicht, "delivery_address": adr.get("street"),
             "delivery_zip": adr.get("postal_code"), "delivery_city": adr.get("city"),
             "delivery_country": adr.get("country"),
             "pickup_date": (abholung or m.nach(ziel, werktage=1, stunde=14)).isoformat()}
    if anonym:
        rumpf.update(anonymize_delivery_note=True, **anonym)
    f = await m.post("/api/registered-freight", als="lager", json=rumpf)
    await m.datieren("registered_freight", f["id"], ziel)
    if f.get("delivery_note_id"):
        await m.datieren("delivery_notes", f["delivery_note_id"], ziel)
    for i in ids:
        await m.datieren("packing_items", i, ziel, felder=("updated_at",))
    return f


async def warenausgang(m: Motor, freight_id: str, status: str, *, ziel: datetime) -> dict:
    """Fracht in den Warenausgang und weiter bis ``status`` (labeled, ready,
    picked_up). "Abgeholt" legt die Rechnung an (§5.6b)."""
    f = await m.db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not f.get("sent_to_warehouse"):
        await m.post(f"/api/registered-freight/{freight_id}/send-to-warehouse", als="lager")
        await m.datieren("registered_freight", freight_id, ziel, felder=("updated_at",))
    folge = ["labeled", "ready", "picked_up"]
    aktuell = f.get("outgoing_status") or "packed"
    antwort = {}
    for schritt in folge[(folge.index(aktuell) + 1) if aktuell in folge else 0:folge.index(status) + 1]:
        antwort = await m.put("/api/warehouse/outgoing/update-status", als="lager",
                              json={"freight_id": freight_id, "new_status": schritt})
        await m.datieren("registered_freight", freight_id, ziel,
                         felder=("outgoing_status_history[-1].changed_at", "updated_at"))
    if antwort.get("invoice_error"):
        raise SeedFehler(f"Auto-Rechnung zu Fracht {freight_id}: {antwort['invoice_error']}")
    if antwort.get("invoice_id"):
        await m.datieren("invoices", antwort["invoice_id"], ziel)
    return antwort


# ---------------------------------------------------------------------------
# Buchhaltung
# ---------------------------------------------------------------------------

_RECHNUNGSFELDER = (
    "customer_id", "items", "notes", "internal_reference", "delivery_note_number", "ordered_by",
    "ordered_date", "customer_vat_id", "delivery_terms", "payment_method_text",
    "delivery_address_name", "delivery_address_street", "delivery_address_city",
    "delivery_address_country", "foil_weight", "order_confirmation_id",
    "order_confirmation_number", "sales_quote_id", "quote_number", "order_number",
    "customer_name", "transport_costs", "transport_provider", "payment_terms")


async def rechnung_aus(m: Motor, quelle: str, beleg_id: str, *, ziel: datetime,
                       **aenderungen) -> dict:
    """Buchhaltung -> "Aus Auftragsbestaetigung" (``quelle="ab"``) bzw. "Aus
    Lieferschein" (``"ls"``): Vorbelegung lesen, wie das Formular speichern."""
    pfad = {"ab": "prefill-from-order-confirmation", "ls": "prefill-from-delivery-note"}[quelle]
    vorlage = await m.get(f"/api/invoices/{pfad}/{beleg_id}", als="buchhaltung")
    if vorlage.get("positions_without_price"):
        raise SeedFehler(f"Rechnung aus {quelle} {beleg_id}: Position ohne Preis "
                         f"{vorlage['positions_without_price']}")
    rumpf = {k: vorlage[k] for k in _RECHNUNGSFELDER if vorlage.get(k) not in (None, "")}
    rumpf["invoice_type"] = "outgoing"
    rumpf.update(aenderungen)
    r = await m.post("/api/invoices", als="buchhaltung", json=rumpf)
    await m.datieren("invoices", r["id"], ziel)
    return r


async def rechnung_versenden(m: Motor, rechnung_id: str, kunde: str, *, ziel: datetime) -> None:
    k = m.stamm.kunde(kunde)
    an = k.get("email_invoices") or kontakt(m, kunde)["email"]
    await versenden(m, "invoice", rechnung_id, als="buchhaltung", an=[an], ziel=ziel)


async def zahlung(m: Motor, rechnung_id: str, *, ziel: datetime, betrag: float | None = None,
                  skonto: bool = False, voll: bool = True, notiz: str = "",
                  gutschriften: list | None = None) -> dict:
    """Zahlungseingang (Buchhaltung, `confirm-payment`). Ohne ``betrag`` der
    offene Rest (`payment-info`) - mit Skonto abzueglich des Skontosatzes.
    Den Abzug rechnet der Baustein selbst: `payment-info` prueft die
    Skontofrist gegen *jetzt*, die rueckdatierte Zahlung lag aber in der
    Frist."""
    info = await m.get(f"/api/invoices/{rechnung_id}/payment-info", als="buchhaltung")
    if betrag is None:
        betrag = info["expected_without_skonto"]
        if skonto:
            betrag = betrag * (1 - (info.get("skonto_percentage") or 0) / 100)
    antwort = await m.post(f"/api/invoices/{rechnung_id}/confirm-payment", als="buchhaltung", json={
        "amount": round(betrag, 2), "skonto_applied": skonto, "date": iso_tag(ziel),
        "notes": notiz, "is_full_payment": voll, "payment_method": "bank_transfer",
        "credit_note_ids": gutschriften or []})
    await m.datieren("invoices", rechnung_id, ziel,
                     felder=("payments[-1].created_at", "updated_at"))
    return antwort


def frist(ziel: datetime, tage: int) -> datetime:
    return ziel + timedelta(days=tage)
