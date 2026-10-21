"""Was der Laufzettel dem Lieferanten zu sagen hat.

Der Laufzettel ist das interne Blatt zum Angebot: dort steht, was mit dem
Kunden vereinbart wurde, sobald er freigegeben hat. Ein Teil davon geht den
**Lieferanten** an — allen voran, ob die Etiketten neutral sein sollen.

**Abgeleitet, nicht kopiert.** Die Bestellung speichert diese Hinweise nicht.
Sie liest sie bei jedem Druck und bei jedem Versand aus dem Laufzettel. Damit
gibt es keinen Zeitpunkt, an dem etwas einfriert, und keine Reihenfolge, die
man einhalten muss: der Laufzettel darf vor oder nach der Bestellung entstehen,
und eine spaetere Aenderung wirkt sofort ueberall. Das Bestell-PDF wird ohnehin
bei jedem Abruf frisch erzeugt und nirgends abgelegt, ein abgelesener Wert kann
also keinem archivierten Dokument widersprechen.

**Warum ein Kennzeichen und kein Freitext.** Uebersetzen laesst sich nur eine
Aussage, die als Ja/Nein vorliegt. Das Feld `labels` des Laufzettels ist freier
Text; daraus die Aussage zurueckzuraten hiesse, dass bei der ersten abweichenden
Formulierung auf einer Bestellung nach Ostasien **keine** Etikettenanweisung
mehr stuende — und niemand merkte es bis zur Anlieferung. Das Kennzeichen
`neutral_labels` traegt die Aussage, `labels` bleibt fuer alles daneben.

Die Sprache kommt aus dem **Lieferantenstamm** (`supplier.language`), nicht aus
der Sprachwahl des Versand-Dialogs: der Hinweis gehoert zum Beleg und soll auch
im PDF richtig stehen, das niemand per Mail verschickt.
"""
from __future__ import annotations

import re

#: So haengt die Vorbelegung des Laufzettels (`RunningSheetModal`,
#: `formatArticleWithDimensions`) die Masse an den Produktnamen:
#: "Beutel (350 x 600 mm | Header: 30)". Auf dem Laufzettel-PDF stehen die
#: Masse in einer eigenen Zeile darunter, im Namen waeren sie doppelt.
MASSE_IM_NAMEN = re.compile(r"\s*\(\s*[\d.,]+\s*x\s*[\d.,]+\s*mm(?:\s*\|\s*Header:[^)]*)?\)\s*$")


def name_ohne_masse(name) -> str:
    """Der Produktname eines Laufzettel-Artikels ohne die angehaengten Masse."""
    text = str(name).strip() if name not in (None, "") else ""
    return MASSE_IM_NAMEN.sub("", text).strip()

#: Feste Formulierungen je Kennzeichen und Sprache.
#:
#: Bewusst ganze Saetze und keine zusammengesetzten Bausteine — ein Satz laesst
#: sich von jemandem pruefen, der die Sprache spricht, eine Bauregel nicht.
#: Faellt eine Sprache aus, greift Deutsch; lieber ein verstaendlicher Hinweis
#: in der falschen Sprache als gar keiner.
HINWEISE = {
    "neutral_labels": {
        "de": "Etiketten neutral, ohne Absenderangabe.",
        "en": "Labels must be neutral, without any sender details.",
        "tr": "Etiketler anonim olacak, gönderici bilgisi olmadan.",
    },
}

#: Reihenfolge der Hinweise auf dem Beleg. Steht hier und nicht im Aufrufer,
#: damit PDF und E-Mail nicht irgendwann verschiedene Reihenfolgen zeigen.
REIHENFOLGE = ("neutral_labels",)

STANDARDSPRACHE = "de"


def hinweis(kennzeichen: str, sprache: str = STANDARDSPRACHE) -> str:
    """Die Formulierung eines Kennzeichens, mit Rueckfall auf Deutsch."""
    formulierungen = HINWEISE.get(kennzeichen) or {}
    return formulierungen.get(sprache) or formulierungen.get(STANDARDSPRACHE) or ""


def lieferanten_hinweise(laufzettel: dict | None,
                         sprache: str = STANDARDSPRACHE) -> list:
    """Alle Hinweise eines Laufzettels fuer den Lieferanten, in fester Reihenfolge.

    Ohne Laufzettel eine leere Liste — die Bestellung darf ohne ihn entstehen,
    und ein fehlender Laufzettel ist kein Fehler, sondern nur eine fehlende
    Angabe.
    """
    if not laufzettel:
        return []
    texte = []
    for kennzeichen in REIHENFOLGE:
        if laufzettel.get(kennzeichen):
            text = hinweis(kennzeichen, sprache)
            if text:
                texte.append(text)
    return texte


#: Wie „neutrale Etiketten" im Klartext heisst. An **einer** Stelle, weil der
#: Satz sowohl aus dem Laufzettel-Kennzeichen als auch aus dem Kundenstamm
#: entstehen kann (Wareneingang, Fracht-Badge) und beide gleich lauten muessen.
NEUTRALE_ETIKETTEN = "neutrale Etiketten"


def etiketten_text(neutral: bool, freitext: str | None = None) -> str | None:
    """Etiketten-Angabe als **ein** Text, fuer Anzeigen ohne eigenes Kennzeichen.

    Das Kennzeichen kommt zuerst, danach der Freitext des Laufzettels
    („Frei Haus" und Aehnliches). ``None``, wenn beides leer ist.

    Gebraucht wird das dort, wo ein Verbraucher nur ein Textfeld hat — der
    Wareneingang reicht `shipping_info.labels` als Zeichenkette weiter. Ohne
    diese Zusammenfuehrung waere die Angabe seit der Umstellung auf das
    Kennzeichen (2026-09-17) dort **verschwunden**: der Text enthaelt sie nicht
    mehr, und das Kennzeichen kannte der Wareneingang nicht.
    """
    teile = []
    if neutral:
        teile.append(NEUTRALE_ETIKETTEN)
    if (freitext or "").strip():
        teile.append(freitext.strip())
    return ", ".join(teile) if teile else None


def sprache_des_lieferanten(lieferant: dict | None) -> str:
    """`supplier.language`, auf eine bekannte Sprache normalisiert."""
    wert = ((lieferant or {}).get("language") or "").strip().lower()
    return wert if wert in ("de", "en", "tr") else STANDARDSPRACHE
