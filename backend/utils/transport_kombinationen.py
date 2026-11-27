"""
Gewichtskombinationen fuer die Transportkalkulation - gespiegelt aus
``frontend/src/components/sales/quote/transportKombinationen.js``.

Der Transport-Dialog und die automatische Kalkulation nach
"Einkaufsanfrage -> Angebot" (``routes/purchase._auto_calculate_transport``)
schicken damit dieselben Kombinationen an den Make-Webhook. Bis 2026-10-07
rechnete das Backend eigene: Gewicht als Gramm statt kg (1.000-fach zu
klein), nur eine Menge je Position, andere Beschriftungen - und der Dialog
fand die automatisch berechneten Ergebnisse ueber ``titel == label`` nie
wieder.

**Die JS-Datei ist die Vorlage.** Zahlen, Rundung (``Math.round`` auf Cent),
Mengenbeschriftung (``toLocaleString('de-DE')``) und Reihenfolge folgen ihr;
``tests/test_transport_kombinationen.py`` ruft beide Seiten mit denselben
Faellen auf. Aenderungen immer beidseitig.
"""
import itertools
import math
import re

from .preiszeilen import hauptzeile_je_menge

_ZAHL = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")


def _zahl(wert) -> float:
    """``parseFloat(wert) || 0``."""
    if isinstance(wert, bool) or wert is None:
        return 0.0
    if isinstance(wert, (int, float)):
        zahl = float(wert)
    else:
        treffer = _ZAHL.match(str(wert))
        if not treffer:
            return 0.0
        zahl = float(treffer.group(1))
    return 0.0 if math.isnan(zahl) else zahl


def _cent(x: float) -> float:
    """``Math.round(x * 100) / 100`` - halbe Cent immer aufwaerts, nicht zur
    geraden Ziffer wie Pythons ``round``."""
    y = x * 100
    ganz = math.floor(y)
    return (ganz + 1 if y - ganz >= 0.5 else ganz) / 100


def _text(wert) -> str:
    """Wie ein Wert in einem JS-Template-String erscheint (2.0 -> "2")."""
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    return str(wert)


def menge_de(zahl: float) -> str:
    """``zahl.toLocaleString('de-DE')``: Tausenderpunkt, bis zu drei
    Nachkommastellen mit Komma."""
    text = f"{zahl:,.3f}".rstrip("0").rstrip(".")
    return text.replace(",", "\0").replace(".", ",").replace("\0", ".")


def gewicht_aus_artikel(item: dict, article: dict | None):
    """Gewicht je 1.000 Stk (kg) aus dem Produktstamm, wenn die Position keines
    traegt: eigene Variante, erste Variante mit Gewicht, dann das Produkt."""
    if item.get("weight_per_1000") or not article:
        return item.get("weight_per_1000")
    varianten = article.get("variants") or []
    if item.get("variant_id"):
        eigene = next((v for v in varianten if v.get("id") == item["variant_id"]), None)
        if eigene and eigene.get("weight_per_1000"):
            return eigene["weight_per_1000"]
    mit_gewicht = next((v for v in varianten if v.get("weight_per_1000")), None)
    if mit_gewicht:
        return mit_gewicht["weight_per_1000"]
    if article.get("weight_per_1000"):
        return article["weight_per_1000"]
    return item.get("weight_per_1000")


#: Vorgabe der Paketversand-Regeln, wenn die Geschaeftsregeln keine fuehren -
#: gespiegelt aus ``DEFAULT_PARCEL_RULES`` in
#: ``frontend/src/components/sales/quote/transportConstants.js``. Der Dialog
#: rechnet ohne gepflegte Regeln mit genau diesen; das Angebots-PDF
#: (CLAUDE.md 5.5i) zeigt dann dieselben Paketpreise.
PAKETVERSAND_VORGABE = {
    "enabled": True,
    "max_total_weight": 100,
    "free_shipping_threshold": 900,
    "transport_min_threshold": 0,
    "providers": [
        {"name": "DPD", "key": "dpd_1paket", "max_per_parcel": 25},
        {"name": "UPS", "key": "ups_1paket", "max_per_parcel": 25},
    ],
}


def _kopf(item: dict, i: int):
    """Positionsnummer und Name einer Position, wie die Kombinationen sie
    beschriften (ohne Namen "Pos. n")."""
    pos = item.get("position_number") or i + 1
    return pos, item.get("article_name") or f"Pos. {_text(pos)}"


def einzel_label(position, name, qty_label) -> str:
    """Die Beschriftung der Kombination aus genau einer Position und Menge:
    "Pos. 1 – Headerbeutel (10.000 Stk)", ohne Menge "Pos. 1 – Headerbeutel"."""
    pos = _text(position)
    return f"Pos. {pos} – {name} ({qty_label} Stk)" if qty_label else f"Pos. {pos} – {name}"


def einzel_label_der_menge(item: dict, index: int, menge) -> str:
    """Die Beschriftung der Einzelkombination fuer Position ``index`` (Stelle
    in ``items``) und ``menge`` - so, wie `kombinationen` sie bildet. Das
    Angebots-PDF findet darueber je Staffel das Ergebnis des Transportrechners
    (``titel == label``), statt die Beschriftung selbst nachzubauen."""
    pos, name = _kopf(item, index)
    zahl = _zahl(menge)
    return einzel_label(pos, name, menge_de(zahl) if zahl > 0 else None)


def virtuelle_positionen(items) -> list:
    """Je Position und angebotener Menge eine Zeile mit Gewicht und Warenwert.

    Mit Preiszeilen gilt je Menge die Zeile der **Hauptauswahl**
    (`utils.preiszeilen.hauptzeile_je_menge`: nur angebotene Zeilen, die zur
    angebotenen Spezifikation passende, sonst die erste angebotene der Menge;
    seit 2026-11-27). Vorher die erste Zeile der Menge - bei Altbestand,
    dessen Hauptmaterial vorn steht, dieselbe."""
    aus = []
    for i, item in enumerate(items or []):
        pos, name = _kopf(item, i)
        w_je_1000 = _zahl(item.get("weight_per_1000"))

        varianten = item.get("variants") or []
        if varianten:
            mengen = {}
            for _menge, v in hauptzeile_je_menge(item):
                qty = _zahl(v.get("quantity"))
                if qty > 0 and qty not in mengen:
                    vk = _zahl(v.get("selected_vk_per_1000"))
                    mengen[qty] = (_cent((qty / 1000) * w_je_1000),
                                   _cent(qty * vk / 1000) if vk > 0 else 0)
            for qty, (gewicht, wert) in mengen.items():
                aus.append({"posIndex": i, "position": pos, "name": name,
                            "qtyLabel": menge_de(qty), "weight": gewicht, "value": wert})
            continue

        vk = _zahl(item.get("price_per_1000"))
        mengen = []
        for roh in [item.get("quantity")] + [(sp or {}).get("quantity")
                                            for sp in item.get("staffed_prices") or []]:
            qty = _zahl(roh)
            if qty > 0 and qty not in mengen:
                mengen.append(qty)
        if not mengen:
            aus.append({"posIndex": i, "position": pos, "name": name, "qtyLabel": None,
                        "weight": 0, "value": _cent(_zahl(item.get("total_price")))})
            continue
        for qty in mengen:
            if vk > 0:
                wert = _cent(qty * vk / 1000)
            else:
                wert = _cent(_zahl(item.get("total_price"))) if len(mengen) == 1 else 0
            aus.append({"posIndex": i, "position": pos, "name": name, "qtyLabel": menge_de(qty),
                        "weight": _cent((qty / 1000) * w_je_1000), "value": wert})
    return aus


def kombinationen(items) -> list:
    """Jede Menge jeder Position einzeln, dazu jede Auswahl aus mindestens zwei
    Positionen mit jeder Mengenkombination. "Alle" zuerst, Einzelne zuletzt."""
    gueltig = [p for p in virtuelle_positionen(items) if p["weight"] > 0 or p["value"] > 0]
    gruppen = {}
    for vp in gueltig:
        gruppen.setdefault(vp["posIndex"], []).append(vp)
    gruppen = list(gruppen.values())

    combos = []
    for vp in gueltig:
        label = einzel_label(vp["position"], vp["name"], vp["qtyLabel"])
        combos.append({"label": label, "positionen": [vp["position"]], "gewicht_kg": vp["weight"],
                       "wert_eur": vp["value"], "isAll": False, "isSingle": True})

    if len(gruppen) > 1:
        for maske in range(3, 1 << len(gruppen)):
            auswahl = [j for j in range(len(gruppen)) if maske & (1 << j)]
            if len(auswahl) < 2:
                continue
            alle = len(auswahl) == len(gruppen)
            for combo in itertools.product(*(gruppen[j] for j in auswahl)):
                gewicht = 0
                wert = 0
                for vp in combo:
                    gewicht += vp["weight"]
                    wert += vp["value"]
                teile = [f"Pos. {_text(vp['position'])} ({vp['qtyLabel']})" if vp["qtyLabel"]
                         else f"Pos. {_text(vp['position'])}" for vp in combo]
                label = f"Alle: {' + '.join(teile)}" if alle else " + ".join(teile)
                combos.append({"label": label, "positionen": [vp["position"] for vp in combo],
                               "gewicht_kg": _cent(gewicht), "wert_eur": _cent(wert), "isAll": alle})

    def rang(c):
        return (0 if c["isAll"] else 2 if c.get("isSingle") else 1,
                len(c["positionen"]), c["gewicht_kg"])
    return sorted(combos, key=rang)
