"""
Eigenes HTML in Mail-Signaturen bereinigen (CLAUDE.md 5.9c, „Eigenes HTML“).

Abteilungssignaturen und - wenn der Admin es freigibt - die persoenliche
Signatur eines Mitarbeiters duerfen eigenes HTML tragen, typischerweise aus
einem Signatur-Generator eingefuegt. Das HTML geht in Mails an Kunden und
Lieferanten und in die Vorschau der Oberflaeche; es ist **fremder Inhalt**
und laeuft deshalb hier durch eine Positivliste (Bibliothek ``nh3``, die
Python-Bindung von Rusts „ammonia“):

- nur die Tags aus :data:`ERLAUBTE_TAGS`, nur die Attribute aus
  :data:`ALLGEMEINE_ATTRIBUTE` und :data:`TAG_ATTRIBUTE` - kein ``on*``,
  kein ``class``, kein ``id``;
- im ``style`` nur die Eigenschaften aus :data:`ERLAUBTE_STILE`, und keine
  mit ``url(``, ``expression(``, ``javascript:``, ``@import`` oder
  CSS-Escapes;
- Links nur ``https:``, ``http:``, ``mailto:``, ``tel:``;
- Bilder nur ``cid:`` (der Platzhalter ``{{logo}}``). **Keine externen
  Bilder**: viele Mailprogramme blockieren sie, und jedes Laden verraet dem
  Absender, wer die Mail wann oeffnet. ``data:`` zeigen viele Programme
  nicht. Ein ``img`` ohne erlaubte Quelle faellt ganz weg;
- Kommentare (auch Outlooks ``<!--[if mso]>``) und ``script``, ``style``,
  ``form``, ``iframe``, ``object``, ``svg``, ``link``, ``meta`` … samt
  Inhalt fallen weg.

Ohne Datenbank. Die Platzhalter und welche Werte sie bekommen, stehen in
`services/mail_signatur.py`; hier wird nur ersetzt und bereinigt.
"""
from __future__ import annotations

import html as html_lib
import re
from html.parser import HTMLParser

import nh3

#: Hoechstlaenge der Eingabe (Zeichen) - wie ``MAX_TEXT`` der Rumpfgrenzen.
MAX_HTML = 20_000

ERLAUBTE_TAGS = frozenset((
    "table thead tbody tfoot tr td th p br div span a img b strong i em u s "
    "small sup sub hr h1 h2 h3 h4 ul ol li font center blockquote").split())

#: An jedem erlaubten Tag.
ALLGEMEINE_ATTRIBUTE = frozenset(("style", "title", "align", "valign", "width", "height"))

#: Zusaetzlich je Tag.
TAG_ATTRIBUTE = {
    "table": frozenset(("border", "cellpadding", "cellspacing", "bgcolor", "role")),
    "td": frozenset(("colspan", "rowspan", "bgcolor", "nowrap")),
    "th": frozenset(("colspan", "rowspan", "bgcolor", "nowrap")),
    "a": frozenset(("href",)),
    "img": frozenset(("src", "alt")),
    "font": frozenset(("color", "face", "size")),
}

#: CSS-Eigenschaften im ``style``. Kein ``background``/``background-image``
#: (Bilder von aussen), kein ``position`` (ein Element ueber dem Dialog).
ERLAUBTE_STILE = frozenset((
    "color background-color font font-family font-size font-weight font-style "
    "line-height letter-spacing text-align text-decoration text-transform "
    "vertical-align white-space padding padding-top padding-right padding-bottom "
    "padding-left margin margin-top margin-right margin-bottom margin-left border "
    "border-top border-right border-bottom border-left border-color border-style "
    "border-width border-radius border-collapse border-spacing width height "
    "max-width min-width max-height display").split())

#: Was in einem CSS-Wert nichts verloren hat - auch bei erlaubter Eigenschaft.
_STIL_VERBOTEN = re.compile(r"url\s*\(|expression\s*\(|javascript\s*:|@import|\\|<|>|/\*", re.I)

#: Erlaubte Linkziele.
LINK_SCHEMATA = ("https:", "http:", "mailto:", "tel:")

#: Tags, die **samt Inhalt** wegfallen.
MIT_INHALT_WEG = frozenset((
    "script style form iframe object embed applet svg math link meta base title "
    "noscript template textarea select button audio video canvas frame frameset "
    "noframes").split())

#: Leere Elemente unter :data:`MIT_INHALT_WEG` (ohne Endtag).
_LEER = frozenset(("link", "meta", "base"))

#: Geruest eines ganzen Dokuments - faellt still weg, der Inhalt bleibt.
_GERUEST = frozenset(("html", "head", "body"))

#: Ein Platzhalter: ``{{name}}``, Kleinbuchstaben, Leerzeichen innen erlaubt.
PLATZHALTER = re.compile(r"\{\{\s*([a-z]+)\s*\}\}")


# ---------------------------------------------------------------------------
# Pruefungen je Attribut (fuer nh3 und fuer den Bericht dieselben)
# ---------------------------------------------------------------------------

#: Was ein Browser an einer URL außen abschneidet: Leerzeichen und C0-Steuerzeichen.
_URL_RAND = "".join(chr(i) for i in range(0x21))


def _url_text(wert: str) -> str:
    """Wie ein Browser eine URL liest: ohne Leerraum und Steuerzeichen außen,
    ohne Tab/Zeilenumbruch innen."""
    return re.sub(r"[\t\n\r]", "", str(wert or "")).strip(_URL_RAND)


def _ist_platzhalter(wert: str, name: str | None = None) -> bool:
    treffer = PLATZHALTER.fullmatch(_url_text(wert))
    return bool(treffer) and (name is None or treffer.group(1) == name)


def link_erlaubt(wert: str, platzhalter: bool) -> bool:
    """``href``: nur ``https:``, ``http:``, ``mailto:``, ``tel:`` - beim
    Speichern zusaetzlich ein Platzhalter als ganzes Ziel (``{{website}}``)."""
    text = _url_text(wert)
    if platzhalter and _ist_platzhalter(text):
        return True
    return text.lower().startswith(LINK_SCHEMATA)


def bildquelle_erlaubt(wert: str, platzhalter: bool) -> bool:
    """``img src``: nur ``cid:`` - beim Speichern zusaetzlich ``{{logo}}``."""
    text = _url_text(wert)
    if platzhalter and _ist_platzhalter(text, "logo"):
        return True
    return text.lower().startswith("cid:") and len(text) > 4


def stil_teile(wert: str) -> tuple:
    """``(behalten, verworfen)``: die erlaubten Deklarationen als
    ``eigenschaft:wert`` und die Namen der verworfenen Eigenschaften."""
    behalten, verworfen = [], []
    for deklaration in str(wert or "").split(";"):
        if not deklaration.strip():
            continue
        name, doppelpunkt, inhalt = deklaration.partition(":")
        name = name.strip().lower()
        if doppelpunkt and name in ERLAUBTE_STILE and inhalt.strip() and not _STIL_VERBOTEN.search(inhalt):
            behalten.append(f"{name}:{inhalt.strip()}")
        else:
            verworfen.append(name or "?")
    return behalten, verworfen


def _attribut_filter(platzhalter: bool):
    def filtern(tag, attribut, wert):
        if attribut == "style":
            behalten, _ = stil_teile(wert)
            return ";".join(behalten) or None
        if tag == "a" and attribut == "href":
            return wert if link_erlaubt(wert, platzhalter) else None
        if tag == "img" and attribut == "src":
            return wert if bildquelle_erlaubt(wert, platzhalter) else None
        return wert
    return filtern


def _relativ_beim_speichern(url: str):
    """Ein relatives Ziel nur als reiner Platzhalter (``{{website}}``,
    ``{{logo}}``) - der wird beim Rendern ersetzt und dann erneut geprueft."""
    return url if _ist_platzhalter(url) else None


def _reiniger(platzhalter: bool):
    attribute = {"*": set(ALLGEMEINE_ATTRIBUTE)}
    attribute.update({tag: set(namen) for tag, namen in TAG_ATTRIBUTE.items()})
    return nh3.Cleaner(
        tags=set(ERLAUBTE_TAGS),
        clean_content_tags=set(MIT_INHALT_WEG),
        attributes=attribute,
        attribute_filter=_attribut_filter(platzhalter),
        strip_comments=True,
        link_rel="noopener noreferrer",
        url_schemes={"https", "http", "mailto", "tel", "cid"},
        filter_style_properties=set(ERLAUBTE_STILE),
        url_relative=_relativ_beim_speichern if platzhalter else "deny",
    )


#: Beim Speichern: Platzhalter als Link- und Bildziel bleiben stehen.
_BEIM_SPEICHERN = _reiniger(platzhalter=True)
#: Beim Rendern (nach dem Ersetzen): keine Platzhalter mehr als Ziel.
_BEIM_RENDERN = _reiniger(platzhalter=False)

#: Ein ``img``-Tag in der Ausgabe von nh3 - Attributwerte stehen dort immer
#: in doppelten Anfuehrungszeichen, ein ``"`` darin ist escaped.
_IMG = re.compile(r'<img\b(?:[^>"]|"[^"]*")*>')


def _ohne_leere_bilder(html: str) -> str:
    """Ein ``img``, dessen Quelle verworfen wurde, faellt ganz weg."""
    return _IMG.sub(lambda m: m.group(0) if re.search(r'\ssrc="[^"]+"', m.group(0)) else "", html)


def _bereinigt(html: str, platzhalter: bool) -> str:
    reiniger = _BEIM_SPEICHERN if platzhalter else _BEIM_RENDERN
    return _ohne_leere_bilder(reiniger.clean(html)).strip()


# ---------------------------------------------------------------------------
# Bericht: was fiel weg?
# ---------------------------------------------------------------------------

class _Bestand(HTMLParser):
    """Elemente und Kommentare der Eingabe - ohne das Innere der Tags, die
    samt Inhalt wegfallen (gemeldet wird das aeussere Tag)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.elemente: list = []
        self.kommentare = 0
        self._weg = 0

    def _start(self, tag, attrs, leer: bool):
        if self._weg:
            if tag in MIT_INHALT_WEG and not leer and tag not in _LEER:
                self._weg += 1
            return
        self.elemente.append((tag, attrs))
        if tag in MIT_INHALT_WEG and not leer and tag not in _LEER:
            self._weg = 1

    def handle_starttag(self, tag, attrs):
        self._start(tag, attrs, leer=False)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, attrs, leer=True)

    def handle_endtag(self, tag):
        if self._weg and tag in MIT_INHALT_WEG:
            self._weg -= 1

    def handle_comment(self, data):
        if not self._weg:
            self.kommentare += 1


def _bildgrund(quelle) -> str:
    text = _url_text(quelle or "").lower()
    if not text:
        return "Bild ohne Quelle"
    if text.startswith(("http:", "https:", "//")):
        return "externes Bild"
    if text.startswith("data:"):
        return "eingebettetes Bild (data:)"
    return "Bild mit ungültiger Quelle"


def bericht(html: str, *, platzhalter: bool = True) -> list:
    """Eine kurze, lesbare Liste dessen, was :func:`bereinigen` entfernt,
    z. B. ``["script (1)", "Attribut onclick (2)", "externes Bild (1)",
    "Stil position (1)"]`` - in der Reihenfolge des ersten Auftretens.
    Grob, aber es benennt das Typische."""
    bestand = _Bestand()
    bestand.feed(html or "")
    bestand.close()
    zaehler: dict = {}

    def melden(text):
        zaehler[text] = zaehler.get(text, 0) + 1

    for tag, attrs in bestand.elemente:
        if tag in _GERUEST:
            continue
        if tag not in ERLAUBTE_TAGS:
            melden(tag)
            continue
        werte = dict(attrs)
        if tag == "img" and not bildquelle_erlaubt(werte.get("src") or "", platzhalter):
            melden(_bildgrund(werte.get("src")))
            continue
        erlaubt = ALLGEMEINE_ATTRIBUTE | TAG_ATTRIBUTE.get(tag, frozenset())
        for name, wert in attrs:
            if tag == "a" and name == "rel":
                continue  # setzt die Bereinigung selbst (``noopener noreferrer``)
            if name not in erlaubt:
                melden(f"Attribut {name}")
            elif name == "href" and tag == "a" and not link_erlaubt(wert or "", platzhalter):
                melden("unsicherer Link")
            elif name == "style":
                for eigenschaft in stil_teile(wert or "")[1]:
                    melden(f"Stil {eigenschaft}")
    for _ in range(bestand.kommentare):
        melden("Kommentar")
    return [f"{text} ({anzahl})" for text, anzahl in zaehler.items()]


# ---------------------------------------------------------------------------
# Oeffentliche Schnittstelle
# ---------------------------------------------------------------------------

def pruefe_laenge(html) -> str:
    """Text oder ``None`` (= ``""``); laenger als :data:`MAX_HTML` -> ``ValueError``."""
    if html is None:
        return ""
    if not isinstance(html, str):
        raise ValueError("Das HTML muss Text sein")
    if len(html) > MAX_HTML:
        raise ValueError(f"Das HTML darf höchstens {MAX_HTML:,} Zeichen haben".replace(",", "."))
    return html


def bereinigen(html) -> tuple:
    """``(sauber, entfernt)`` fuer gespeichertes HTML: bereinigt nach den
    Positivlisten, Platzhalter als Link- und Bildziel bleiben stehen;
    ``entfernt`` ist der :func:`bericht`. Zu lang -> ``ValueError``."""
    html = pruefe_laenge(html)
    if not html.strip():
        return "", []
    return _bereinigt(html, platzhalter=True), bericht(html, platzhalter=True)


def _wert(wert) -> str:
    return html_lib.escape(str(wert or ""), quote=True)


_HREF_PLATZHALTER = re.compile(r'(\bhref=)"\{\{\s*([a-z]+)\s*\}\}"')
_SRC_LOGO = re.compile(r'(\bsrc=)"\{\{\s*logo\s*\}\}"')


def rendern(gespeichert: str, werte: dict, *, links: dict | None = None,
            logo_src: str | None = None) -> str:
    """Gespeichertes HTML fuer eine Mail: Platzhalter ersetzen, dann **noch
    einmal bereinigen** (ohne Platzhalter als Ziel) - so faellt ein
    ``href="{{website}}"`` mit dem Wert ``javascript:…`` heraus.

    - ``werte``: Name -> Text; eingesetzt **escaped**.
    - ``links``: Name -> fertiges Linkziel (oder ``None``), wenn der
      Platzhalter das ganze ``href`` ist (``href="{{website}}"`` wird
      ``https://…``, ``{{email}}`` ``mailto:…``).
    - ``{{logo}}`` als ``img src`` wird ``logo_src`` (``cid:…``); ohne Logo
      faellt das ``img`` weg, an jeder anderen Stelle wird es leer.
    - Unbekannte Platzhalter bleiben als Text stehen.
    """
    if not gespeichert or not gespeichert.strip():
        return ""
    links = links or {}

    def href(m):
        name = m.group(2)
        if name in links:
            return f'{m.group(1)}"{_wert(links[name] or "")}"'
        if name in werte:
            return f'{m.group(1)}"{_wert(werte[name])}"'
        return m.group(0)

    def rest(m):
        name = m.group(1)
        if name == "logo":
            return ""
        return _wert(werte[name]) if name in werte else m.group(0)

    html = _HREF_PLATZHALTER.sub(href, gespeichert)
    html = _SRC_LOGO.sub(lambda m: f'{m.group(1)}"{_wert(logo_src or "")}"', html)
    html = PLATZHALTER.sub(rest, html)
    return _bereinigt(html, platzhalter=False)


def verwendet(html: str, name: str) -> bool:
    """Kommt der Platzhalter ``name`` in ``html`` vor?"""
    return any(m.group(1) == name for m in PLATZHALTER.finditer(html or ""))
