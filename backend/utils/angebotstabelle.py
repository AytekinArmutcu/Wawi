"""
Die Preistabelle einer Angebotsposition im Angebots-PDF, ohne HTML
(Preis je Kombination, Schritt C, CLAUDE.md 5.4/5.5i).

Gespiegelt in ``frontend/src/components/sales/quote/pdfStaffeln.js``
(``angebotsTabelle``), dort fuer den Hinweis „Staffel … ohne VK – erscheint im
PDF mit Strich“; ``tests/test_angebot_pdf_druckbloecke.py`` schickt dieselben
Faelle durch beide Seiten. Aenderungen immer beidseitig.

``angebotstabelle(position)``
    ``None`` fuer Altbestand - keine Preiszeile mit voller Identitaet
    (``key_version`` 2). Dann bleibt das PDF beim bisherigen Weg
    (`services/pdf_service._angebot_materialien`), Zeichen fuer Zeichen.

    Sonst ein dict, gebaut **nur aus angebotenen Zeilen** (``is_offered``
    nicht ``False``) und der **angebotenen** Spezifikation
    (`utils.preiszeilen.kombinationen`):

    ``mengen``
        Spalten: Menge, Staffeln und die Mengen der angebotenen Zeilen,
        aufsteigend (`utils.pricing.angebotsmengen`).
    ``materialien``
        Je Material **und Optik**, das mindestens eine angebotene Zeile hat,
        in der Reihenfolge der Kombinationen (Hauptmaterial zuerst): die vier
        Materialfelder, ``haupt`` (Hauptmaterial der Position) und
        ``mit_vk`` (eine angebotene Zeile dieses Materials traegt einen VK).
        Eine Alternative, die sich nur in der Optik unterscheidet, ist ein
        eigenes Material.
    ``mit_optik``
        Gibt es zwei Materialien, die sich nur in der Optik unterscheiden?
        Dann nennt die Beschriftung der Preiszeile die Optik.
    ``drucke``
        Je Druck mit mindestens einer angebotenen Zeile, Reihenfolge der
        Kombinationen (Hauptdruck zuerst): die drei Druckfelder und ``haupt``.
    ``zellen``
        ``[[material, druck, [vk je Menge]]]`` - je Paar aus Material und
        Druck (Stellen in den Listen oben) **mit** angebotener Zeile, in der
        Reihenfolge Druck, dann Material. Der VK ist der der ersten
        angebotenen Zeile dieser Kombination und Menge mit VK, sonst ``0``
        („–“ im PDF).

    Eine Zeile ohne passende Kombination (nicht zugeordnet) zaehlt nicht. Eine
    Altzeile (Joker) gehoert zur Hauptauswahl fuer Optik und Druck ihres
    Materials (`utils.preiszeilen.kombi_der_zeile`).

Wie das PDF daraus wird (`pdf_service._angebotsblock`):

* **Mehr als ein Druck**: ein Block je Druck - Ueberschrift „Druck: …“,
  je Material „Preis / 1.000 <Material>:“, darunter die Klischeezeile dieses
  Drucks (Grundbetrag x Faktor seiner Farbanzahl, unbedruckt keine).
* **Ein Druck**: Aufbau wie bisher - Materialien mit VK je eine Preiszeile
  (Hauptmaterial immer zuerst, ohne eigenen VK aus Staffeln und Basispreis),
  Materialien ohne VK als „alternativ …“, ohne jeden VK eine Zeile „Preis /
  1.000“ aus Staffeln und Basispreis.

Keine Datenbank, keine Importe aus ``routes/`` oder ``services/``.
"""
from __future__ import annotations

from .preiszeilen import (DRUCKTEIL, MATERIALFELDER, angebotene_zeilen, druck_schluessel,
                          kombi_der_zeile, kombinationen, material_schluessel, optik_schluessel,
                          volle_identitaet, zeilen)
from .pricing import angebotsmengen, stueckzahl


def vk(zeile: dict) -> float:
    """``selected_vk_per_1000`` als Zahl, unlesbar 0 (wie ``float()`` im PDF)."""
    roh = (zeile or {}).get("selected_vk_per_1000")
    if isinstance(roh, bool):
        return 0.0
    try:
        wert = float(roh)
    except (TypeError, ValueError):
        return 0.0
    return wert if wert == wert and wert > 0 else 0.0


def angebotstabelle(position: dict) -> dict | None:
    """Die Preistabelle der Position - Regel im Modul-Docstring."""
    if not isinstance(position, dict):
        return None
    if not any(volle_identitaet(v) for v in zeilen(position)):
        return None

    kombis = kombinationen(position)
    angeboten = angebotene_zeilen(position)
    je_kombi = [[] for _ in kombis]
    for zeile in angeboten:
        k = kombi_der_zeile(zeile, kombis)
        if k >= 0:
            je_kombi[k].append(zeile)

    materialien, material_stelle = [], {}
    drucke, druck_stelle = [], {}
    paare = []                       # (druck, material, kombi)
    for k, kombi in enumerate(kombis):
        if not je_kombi[k]:
            continue
        ms = (material_schluessel(kombi), optik_schluessel(kombi))
        if ms not in material_stelle:
            material_stelle[ms] = len(materialien)
            materialien.append({**{f: kombi.get(f) for f in MATERIALFELDER},
                                "haupt": bool(kombi.get("ist_hauptmaterial")), "mit_vk": False})
        ds = druck_schluessel(kombi)
        if ds not in druck_stelle:
            druck_stelle[ds] = len(drucke)
            drucke.append({**{f: kombi.get(f) for f in DRUCKTEIL},
                           "haupt": bool(kombi.get("ist_hauptdruck"))})
        paare.append((druck_stelle[ds], material_stelle[ms], k))
        if any(vk(z) > 0 for z in je_kombi[k]):
            materialien[material_stelle[ms]]["mit_vk"] = True

    mengen = angebotsmengen({**position, "variants": angeboten})
    zellen = []
    for d, m, k in sorted(paare, key=lambda p: (p[0], p[1])):
        preise = []
        for menge in mengen:
            preis = next((vk(z) for z in je_kombi[k]
                          if stueckzahl(z.get("quantity")) == menge and vk(z) > 0), 0.0)
            preise.append(preis)
        zellen.append([m, d, preise])

    namen = [material_schluessel(mat) for mat in materialien]
    return {
        "mengen": mengen,
        "materialien": materialien,
        "mit_optik": len(set(namen)) < len(namen),
        "drucke": drucke,
        "zellen": zellen,
    }
