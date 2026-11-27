"""
Welche Preiszeile gilt (seit 2026-11-27, CLAUDE.md 5.4).

Preiszeilen sind die ``variants`` einer Angebots-, AB- oder Anfrageposition:
je Material und Menge eine Zeile mit EK, Lieferant, Lieferzeit und VK
(``selected_vk_per_1000``). Bis 2026-11-27 entschieden neun Stellen nach
sechs verschiedenen Regeln, welche davon gilt. Nach der Freigabe einer
Material-Alternative rechneten Angebots- und AB-Summe deshalb mit der ersten
Zeile der Menge (dem Hauptmaterial), und bei gleichem Material mit anderer
Staerke (LDPE 50 -> LDPE 30) gingen auch Rechnung und Bestellung - Lieferant
und EK - an die Zeile des Hauptmaterials.

Hier steht die Regel **einmal**; gespiegelt in
``frontend/src/utils/preiszeilen.js`` (ohne Importe, die Spiegeltests laden
die Datei direkt), geprueft von ``tests/test_preiszeilen_gespiegelt.py``.

Preis je Kombination (seit 2026-11-27)
-------------------------------------
Es gibt je **Material x Druck x Menge** eine Zeile. Erzeugung und Maske
(`shared/preiszeilenErzeugen`, `shared/PreiszeilenTabelle`), Angebots-PDF
(`utils/angebotstabelle`) und Freigabe (`sales/quote/freigabeAuswahl`,
`sales.approve`) benutzen die Bausteine hier.

* Eine **Kombination** ist Material (Name, Staerke, Verbund, Optik) x Druck
  (Druckseiten, Farbanzahl, Motiv), ohne Menge.
* ``key_version`` an der Zeile: **2** = die Zeile traegt ihre volle Identitaet,
  Optik und Druck sind verbindlich (leer heisst „keine Optik“ / „unbedruckt“).
  **1** (Vorgabe, aller Altbestand) = Optik und Druck sind **Joker**: die
  Zeile gilt fuer jede Optik und jeden Druck.
* ``is_offered`` an der Zeile: nur ausdruecklich ``False`` heisst „nicht
  angeboten“; solche Zeilen zaehlen bei der Auswahl nicht.
* ``offered_spec`` an der Position: die urspruengliche Hauptauswahl, die die
  Freigabe (`ApprovalModal`) vor dem Ueberschreiben der Hauptfelder einmalig
  sichert; ``PUT /sales-quotes`` haelt sie danach fest.
  ``angebotene_spezifikation`` liest sie, :func:`wie_angeboten` stellt sie
  fuer Kopien zurueck, :func:`fuer_folgebeleg` laesst sie in AB und
  Bestellung weg.

Schluessel
----------
Alle Textteile werden **getrimmt und klein** verglichen - Material, Optik,
Druckseiten, Farbanzahl und Motiv gleich. Die Werte sind Optionsschluessel aus
Einstellungen -> Produkt (klein per ``slugify``); fuer gueltige Daten aendert
das Kleinschreiben nichts, und alle Teile folgen derselben Regel wie der
Materialname. Eine ganze Zahl als Zahl (``2``, ``2.0``) wird ``"2"``.

``material_schluessel(quelle)``
    Material (klein, getrimmt) + Staerke als Zahl (Text nur, wenn es keine
    Zahl ist; leer/0 = keine) + Verbund in Reihenfolge (je Material und
    Staerke, nur Eintraege mit beidem). Die **Optik gehoert nicht dazu**.
    Dieselbe Regel, nach der das Angebots-PDF Zeilen eines Materials
    zusammenfasst (frueher ``pdf_service._material_schluessel``).
``optik_schluessel(quelle)``
    ``material_look`` als Text, leer = ``""``.
``druck_schluessel(quelle)``
    ``(print_sides, color_count, print_motif)``; Druckseiten leer und
    ``"none"`` sind gleich (``""``), Farbanzahl leer und ``"0"`` ebenso.
``kombi_schluessel(quelle)``
    ``(material_schluessel, optik_schluessel, druck_schluessel)``.
``mengen_schluessel(wert)``
    Menge als ganze Zahl; ``None``, ``0`` und Unlesbares heissen „ohne Menge“
    (``None``).
``zeilen_schluessel(zeile)``
    ``kombi_schluessel + (mengen_schluessel,)``.

Regeln
------
``zeile_passt(zeile, spezifikation, stueckzahl)``
    Materialschluessel gleich; Optik und Druck gleich **oder** die Zeile ist
    ``key_version`` 1 (Joker); Mengenschluessel gleich (ohne Menge passt zu
    ohne Menge).
``angebotene_spezifikation(position)``
    Die sieben Spezifikationsfelder (:data:`SPEZ_FELDER`): ``offered_spec``
    (wenn ein dict) ueber die Hauptfelder gelegt - was dort steht, gilt, der
    Rest kommt aus der Position.
``kombinationen(position)``
    Die Kombinationen in Anzeigereihenfolge aus der **angebotenen**
    Spezifikation: Hauptmaterial zuerst, dann ``material_alternatives``; je
    Material Hauptdruck zuerst, dann ``print_alternatives``. Jede mit den
    sieben Feldern + ``ist_hauptmaterial``/``ist_hauptdruck``. Eine
    Alternative ohne Material und ein voellig leerer Druck-Eintrag fallen weg;
    Hauptmaterial und Hauptdruck stehen immer da, auch leer („unbedruckt“).
    Doppelte (gleicher ``kombi_schluessel``) nur einmal, die erste bleibt.
``gewaehlte_zeile(position)``
    Nur unter den angebotenen Zeilen (``is_offered`` nicht ``False``):

    1. **Ohne Freigabe** (``selected_quantity`` leer oder keine Zahl): die
       Basiszeile (``is_base``), sonst die erste.
    2. **Mit Freigabe**: unter den Zeilen mit ``menge(quantity) ==
       selected_quantity`` (als Zahl verglichen, ``20000``, ``20000.0`` und
       ``"20000"`` sind dieselbe; ``0`` trifft nur ``0``, wie bisher) in
       dieser Reihenfolge:

       a. die Zeilen, die nach ``zeile_passt`` zu den **Hauptfeldern** der
          Position passen - die Freigabe schreibt die gewaehlte Alternative
          dorthin, die Position traegt danach also die gewaehlte
          Spezifikation (Material mit Staerke und Verbund, bei
          ``key_version`` 2 auch Optik und Druck);
       b. gibt es keine, die mit gleichem Materialnamen (frueheres
          Verhalten, z. B. Altzeilen ohne Staerke);
       c. sonst alle Zeilen dieser Menge.

       Innerhalb der ersten nicht leeren Stufe zaehlen passende Zeilen vor
       den uebrigen: eine Zeile mit ``key_version`` 2, wenn Optik und Druck
       denen der Position gleichen; eine Altzeile nach der bisherigen Regel
       (:func:`druck_passt`). Bei Gleichstand die erste (mehrere Lieferanten
       je Material und Menge sind moeglich, dort bleibt es bei der ersten).
    3. Keine Zeile mit der freigegebenen Menge: ``None``.

    ``gewaehlte_zeile_mit_stufe`` sagt zusaetzlich, aus welcher Stufe die
    Zeile kam (``"basis"``, ``"genau"`` = 2a, ``"material"`` = 2b,
    ``"menge"`` = 2c).

    Fuer Positionen, deren Zeilen alle ``key_version`` 1 und angeboten sind,
    ist das genau die Regel vor dem Fundament (Spiegeltest mit der alten
    Fassung).
``hauptzeile_je_menge(position)``
    Je Mengenschluessel (Reihenfolge des ersten Auftretens unter den
    angebotenen Zeilen, „ohne Menge“ als ``None``) die Zeile der
    Hauptauswahl - ``zeile_passt`` gegen die angebotene Spezifikation -,
    sonst die erste angebotene Zeile der Menge. Liste von
    ``(menge, zeile)``. Fuer Frei-Haus-Warenwert und Transport
    (`utils.transport_kombinationen.virtuelle_positionen`, seit Schritt C).
``kombi_der_zeile(zeile, kombis)``
    Zu welcher Kombination (Stelle in ``kombis``) eine Zeile gehoert: eine
    Zeile mit voller Identitaet zur Kombination mit gleichem
    ``kombi_schluessel``, eine Altzeile (Joker) zur **ersten** Kombination mit
    ihrem Materialschluessel (= Hauptauswahl fuer Optik und Druck); ``-1``,
    wenn keine passt.
``angebotsbasis(position)``
    Die Zeile, nach der ein Angebot **vor der Freigabe** rechnet - unter den
    angebotenen Zeilen: die mit ``is_base``; sonst die der Hauptauswahl
    (``zeile_passt`` gegen die angebotene Spezifikation) mit der Basismenge
    (``quantity`` der Position); sonst die erste angebotene. ``None`` ohne
    angebotene Zeile. Fuer Altbestand (alle angeboten, eine Zeile mit
    ``is_base``) dieselbe Zeile wie bisher ``basiszeile``.

Anknuepfungspunkt fuer spaeter: ein gespeicherter Zeilenschluessel aus der
Freigabe gehoert als Regel **vor** 2a.

Keine Datenbank, keine Importe aus ``routes/``.
"""
from __future__ import annotations

import math
import re

#: Eine Dezimalzahl als Text - dieselbe Lesart wie ``utils.pricing.stueckzahl``.
_DEZIMALZAHL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")

#: Die Druckfelder, die die **alte** Rangfolge (:func:`druck_passt`) kennt.
DRUCKFELDER = ("print_sides", "color_count")

#: Die Felder des Materialteils einer Kombination.
MATERIALFELDER = ("material", "material_thickness", "material_look", "compound_materials")
#: Die Felder des Druckteils einer Kombination.
DRUCKTEIL = ("print_sides", "color_count", "print_motif")
#: Die sieben Spezifikationsfelder (= Felder von ``offered_spec``).
SPEZ_FELDER = MATERIALFELDER + DRUCKTEIL


def _zahl(wert) -> float | None:
    """Zahl oder Text mit einer Dezimalzahl als ``float``; Wahrheitswert,
    anderer Text, nicht endlich oder sonst etwas: ``None``."""
    if isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        zahl = float(wert)
    elif isinstance(wert, str) and _DEZIMALZAHL.fullmatch(wert.strip()):
        zahl = float(wert.strip())
    else:
        return None
    return zahl if math.isfinite(zahl) else None


def _dicke(wert):
    """Eine Staerke fuer den Materialschluessel: Zahl, sonst Text, leer/0 -> None."""
    zahl = _zahl(wert)
    if zahl is not None:
        return zahl or None
    if wert is None:
        return None
    return str(wert).strip() or None


def _name(wert) -> str:
    return str(wert or "").strip().lower()


def _dict(wert) -> dict:
    return wert if isinstance(wert, dict) else {}


def _leer(wert) -> bool:
    """``None`` oder Text aus Leerzeichen."""
    return wert is None or (isinstance(wert, str) and not wert.strip())


def _schluesseltext(wert) -> str:
    """Ein Teil von Optik- oder Druckschluessel: getrimmt, klein; ``None`` ->
    ``""``; eine ganze Zahl als Kommazahl (``2.0``) wie die ganze Zahl."""
    if wert is None:
        return ""
    if isinstance(wert, float) and math.isfinite(wert) and wert == int(wert):
        return str(int(wert))
    return str(wert).strip().lower()


def material_schluessel(quelle: dict) -> tuple:
    """Material + Staerke + Verbund - der Schluessel, unter dem Zeilen
    desselben Materials zusammengehoeren (wie ``variantenLabel`` in
    `purchase/inquiry/VariantsTable.js`; die Optik gehoert nicht dazu)."""
    quelle = _dict(quelle)
    verbund = tuple(
        (_name(v.get("material")), _dicke(v.get("thickness")))
        for v in quelle.get("compound_materials") or []
        if isinstance(v, dict) and v.get("material") and v.get("thickness"))
    return (_name(quelle.get("material")), _dicke(quelle.get("material_thickness")), verbund)


def optik_schluessel(quelle: dict) -> str:
    """Die Optik (``material_look``) als Text, leer = ``""``."""
    return _schluesseltext(_dict(quelle).get("material_look"))


def druck_schluessel(quelle: dict) -> tuple:
    """``(druckseiten, farbanzahl, motiv)``; ``"none"`` und ``"0"`` wie leer.

    Ausdruecklich „kein Druck“ (``print_sides == "none"``) ist **ein** Druck:
    eine stehengebliebene Farbanzahl oder ein Motiv zaehlen dann nicht - sonst
    gaebe es zwei verschiedene „unbedruckt“."""
    quelle = _dict(quelle)
    seiten = _schluesseltext(quelle.get("print_sides"))
    if seiten == "none":
        return ("", "", "")
    farben = _schluesseltext(quelle.get("color_count"))
    return (seiten,
            "" if farben == "0" else farben,
            _schluesseltext(quelle.get("print_motif")))


def kombi_schluessel(quelle: dict) -> tuple:
    """Material + Optik + Druck, ohne Menge."""
    return (material_schluessel(quelle), optik_schluessel(quelle), druck_schluessel(quelle))


def menge(wert) -> int | None:
    """Eine Menge als ganze Zahl (abgeschnitten); unlesbar: ``None``.
    ``0`` bleibt ``0`` - eine Zeile „ohne Menge“ ist keine Zeile der Menge 20.000."""
    zahl = _zahl(wert)
    return None if zahl is None else int(zahl)


def mengen_schluessel(wert) -> int | None:
    """Die Menge fuer den Zeilenschluessel: ``None``, ``0`` und Unlesbares
    heissen „ohne Menge“ (``None``)."""
    return menge(wert) or None


def zeilen_schluessel(zeile: dict) -> tuple:
    """Kombination + Menge."""
    return kombi_schluessel(zeile) + (mengen_schluessel(_dict(zeile).get("quantity")),)


def volle_identitaet(zeile: dict) -> bool:
    """Traegt die Zeile ihre volle Identitaet (``key_version`` 2 und mehr)?
    Sonst sind Optik und Druck Joker."""
    return (_zahl(_dict(zeile).get("key_version")) or 0) >= 2


def ist_angeboten(zeile: dict) -> bool:
    """Nur ausdruecklich ``is_offered: False`` heisst „nicht angeboten“."""
    return _dict(zeile).get("is_offered") is not False


def zeile_passt(zeile: dict, spezifikation: dict, stueckzahl=None) -> bool:
    """Passt die Zeile zu Spezifikation und Menge? Regel im Modul-Docstring."""
    if not isinstance(zeile, dict):
        return False
    spezifikation = _dict(spezifikation)
    if material_schluessel(zeile) != material_schluessel(spezifikation):
        return False
    if volle_identitaet(zeile) and (
            optik_schluessel(zeile) != optik_schluessel(spezifikation)
            or druck_schluessel(zeile) != druck_schluessel(spezifikation)):
        return False
    return mengen_schluessel(zeile.get("quantity")) == mengen_schluessel(stueckzahl)


def angebotene_spezifikation(position: dict) -> dict:
    """Die sieben Spezifikationsfelder, wie angeboten: ``offered_spec`` ueber
    den Hauptfeldern der Position."""
    position = _dict(position)
    angebot = _dict(position.get("offered_spec"))
    return {feld: (angebot[feld] if feld in angebot else position.get(feld))
            for feld in SPEZ_FELDER}


def kombinationen(position: dict) -> list:
    """Material x Druck der Position in Anzeigereihenfolge - Regel im
    Modul-Docstring."""
    position = _dict(position)
    spez = angebotene_spezifikation(position)

    materialien = [({f: spez[f] for f in MATERIALFELDER}, True)]
    for alt in position.get("material_alternatives") or []:
        if isinstance(alt, dict) and not _leer(alt.get("material")):
            materialien.append(({f: alt.get(f) for f in MATERIALFELDER}, False))

    drucke = [({f: spez[f] for f in DRUCKTEIL}, True)]
    for alt in position.get("print_alternatives") or []:
        if isinstance(alt, dict) and not all(_leer(alt.get(f)) for f in DRUCKTEIL):
            drucke.append(({f: alt.get(f) for f in DRUCKTEIL}, False))

    aus, gesehen = [], set()
    for material, ist_hauptmaterial in materialien:
        for druck, ist_hauptdruck in drucke:
            kombi = {**material, **druck}
            schluessel = kombi_schluessel(kombi)
            if schluessel in gesehen:
                continue
            gesehen.add(schluessel)
            aus.append({**kombi, "ist_hauptmaterial": ist_hauptmaterial,
                        "ist_hauptdruck": ist_hauptdruck})
    return aus


def zeilen(position: dict) -> list:
    """Die Preiszeilen einer Position (nur Objekte), in ihrer Reihenfolge."""
    if not isinstance(position, dict):
        return []
    return [v for v in position.get("variants") or [] if isinstance(v, dict)]


def angebotene_zeilen(position: dict) -> list:
    """Die Preiszeilen ohne die ausdruecklich nicht angebotenen."""
    return [v for v in zeilen(position) if ist_angeboten(v)]


def basiszeile(varianten: list) -> dict | None:
    """Die Basiszeile (``is_base``), sonst die erste; ``None`` ohne Zeilen."""
    varianten = [v for v in varianten or [] if isinstance(v, dict)]
    if not varianten:
        return None
    return next((v for v in varianten if v.get("is_base")), varianten[0])


def freigegebene_menge(position: dict) -> int | None:
    """``selected_quantity`` als Menge - ``None``, wenn nicht freigegeben
    (leer) oder keine Zahl."""
    if not isinstance(position, dict):
        return None
    roh = position.get("selected_quantity")
    if roh is None or roh == "":
        return None
    return menge(roh)


def _druck_text(wert):
    if wert is None:
        return None
    text = str(wert).strip()
    return text or None


def druck_passt(zeile: dict, position: dict) -> bool:
    """Die **alte** Druckregel, nur noch fuer Altzeilen (``key_version`` 1):
    eine Zeile ohne Druckfelder passt immer („fuer jeden Druck“); sonst muss
    jedes gesetzte Feld dem der Position gleichen (als Text)."""
    for feld in DRUCKFELDER:
        wert = _druck_text(zeile.get(feld))
        if wert is not None and wert != _druck_text(position.get(feld)):
            return False
    return True


def _passt_besser(zeile: dict, position: dict) -> bool:
    """Rang innerhalb einer Stufe: Optik und Druck gleich (``key_version``
    2) bzw. die alte Druckregel (Altzeile)."""
    if volle_identitaet(zeile):
        return (optik_schluessel(zeile) == optik_schluessel(position)
                and druck_schluessel(zeile) == druck_schluessel(position))
    return druck_passt(zeile, position)


#: Wie :func:`gewaehlte_zeile_mit_stufe` die Zeile gefunden hat.
STUFE_BASIS = "basis"        # ohne Freigabe: Basiszeile
STUFE_GENAU = "genau"        # 2a: passt nach `zeile_passt` zu den Hauptfeldern
STUFE_MATERIAL = "material"  # 2b: Rueckfall gleicher Materialname
STUFE_MENGE = "menge"        # 2c: Rueckfall irgendeine Zeile der Menge


def gewaehlte_zeile_mit_stufe(position: dict) -> tuple:
    """``(stufe, zeile)`` - die Zeile wie :func:`gewaehlte_zeile`, dazu
    **wie** sie gefunden wurde: ``"basis"`` (ohne Freigabe), ``"genau"``
    (Stufe 2a), ``"material"`` (2b), ``"menge"`` (2c); ``(None, None)`` ohne
    Zeile. Die Freigabe (`sales.approve`) verlangt bei Zeilen voller
    Identitaet ``"genau"`` - ein Rueckfall hiesse, die gewaehlte Kombination
    wurde nicht angeboten."""
    varianten = angebotene_zeilen(position)
    if not varianten:
        return None, None
    ziel = freigegebene_menge(position)
    if ziel is None:
        return STUFE_BASIS, basiszeile(varianten)

    passend = [v for v in varianten if menge(v.get("quantity")) == ziel]
    if not passend:
        return None, None

    art = STUFE_GENAU
    stufe = [v for v in passend if zeile_passt(v, position, ziel)]
    if not stufe:
        art = STUFE_MATERIAL
        name = _name(position.get("material"))
        stufe = [v for v in passend if name and _name(v.get("material")) == name]
    if not stufe:
        art = STUFE_MENGE
        stufe = passend
    return art, next((v for v in stufe if _passt_besser(v, position)), stufe[0])


def gewaehlte_zeile(position: dict) -> dict | None:
    """Die geltende Preiszeile der Position - Regel im Modul-Docstring."""
    return gewaehlte_zeile_mit_stufe(position)[1]


#: Felder der Freigabe an einer Angebotsposition. Eine Kopie (Duplizieren,
#: Kopie fuer eine neue Bestellung, Sammelangebot) traegt keines davon.
FREIGABE_FELDER = ("offered_spec", "approved", "selected_quantity",
                   "selected_material_alt", "selected_print_alt")

#: Was nur am Angebot steht, nie an AB oder Bestellung (dort gilt die
#: gewaehlte Spezifikation in den Hauptfeldern).
NUR_IM_ANGEBOT = ("offered_spec",)


def wie_angeboten(position: dict) -> dict:
    """Kopie der Position, wie sie angeboten wurde: die angebotene
    Spezifikation (``offered_spec``) zurueck in den Hauptfeldern, ohne die
    Felder der Freigabe (:data:`FREIGABE_FELDER`). Ohne ``offered_spec``
    bleiben die Hauptfelder, wie sie sind."""
    position = _dict(position)
    kopie = {k: v for k, v in position.items() if k not in FREIGABE_FELDER}
    if isinstance(position.get("offered_spec"), dict):
        kopie.update(angebotene_spezifikation(position))
        if not isinstance(kopie.get("compound_materials"), list):
            kopie["compound_materials"] = []
    return kopie


def fuer_folgebeleg(position: dict) -> dict:
    """Kopie einer Angebotsposition fuer AB oder Bestellung - ohne
    :data:`NUR_IM_ANGEBOT`."""
    return {k: v for k, v in _dict(position).items() if k not in NUR_IM_ANGEBOT}


def kombi_der_zeile(zeile: dict, kombis: list) -> int:
    """Stelle der Kombination, zu der die Zeile gehoert, sonst ``-1``."""
    if not isinstance(zeile, dict):
        return -1
    if volle_identitaet(zeile):
        schluessel = kombi_schluessel(zeile)
        return next((i for i, k in enumerate(kombis or []) if kombi_schluessel(k) == schluessel), -1)
    schluessel = material_schluessel(zeile)
    return next((i for i, k in enumerate(kombis or []) if material_schluessel(k) == schluessel), -1)


def angebotsbasis(position: dict) -> dict | None:
    """Die Basiszeile unter den angebotenen Zeilen - Regel im Modul-Docstring."""
    varianten = angebotene_zeilen(position)
    if not varianten:
        return None
    markiert = next((v for v in varianten if v.get("is_base")), None)
    if markiert is not None:
        return markiert
    spez = angebotene_spezifikation(position)
    basismenge = mengen_schluessel(_dict(position).get("quantity"))
    return next((v for v in varianten if zeile_passt(v, spez, basismenge)), varianten[0])


def hauptzeile_je_menge(position: dict) -> list:
    """``[(menge, zeile), ...]`` - je Menge die Zeile der Hauptauswahl nach
    der angebotenen Spezifikation, sonst die erste angebotene der Menge."""
    varianten = angebotene_zeilen(position)
    spez = angebotene_spezifikation(position)
    mengen = []
    for v in varianten:
        m = mengen_schluessel(v.get("quantity"))
        if m not in mengen:
            mengen.append(m)
    aus = []
    for m in mengen:
        der_menge = [v for v in varianten if mengen_schluessel(v.get("quantity")) == m]
        aus.append((m, next((v for v in der_menge if zeile_passt(v, spez, m)), der_menge[0])))
    return aus
