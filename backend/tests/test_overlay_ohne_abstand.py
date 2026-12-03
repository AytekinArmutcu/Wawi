"""
Overlays decken den ganzen Bildschirm ab (seit 2026-12-03).

Die eigenen Dialoge sind ein Overlay `fixed inset-0` (oder `.modal-overlay`
aus App.css) mit dem Fenster darin, gerendert mitten in der Seite. Steht das
Overlay direkt in einem Container mit `space-y-6`, greift Tailwinds

    .space-y-6 > :not([hidden]) ~ :not([hidden]) { margin-top: 1.5rem }

(Spezifitaet 0,3,0): das Overlay begann 24 px unter der Oberkante (16 px
unter `space-y-4`), der Kopf blieb hell, das Fenster sass 12 px zu tief -
auf jeder Breite. Gemessen an 38 von 40 Dialogzustaenden
(memory/prd/2026-12.md).

Die Abhilfe ist eine Regel in `frontend/src/index.css`. Ein schlichtes
`margin: 0` an `.fixed.inset-0` (0,2,0) verloere gegen Tailwind. Gleiche
Spezifitaet (0,3,0) reichte auch nicht: die Varianten (`sm:space-x-4` ...)
setzt Tailwind ans Ende des Stylesheets, hinter jede Regel in index.css.
Deshalb (0,4,0). Dieser Sucher haelt Regel und Overlay-Muster fest. Kein
Browser.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
KOMPONENTEN = SRC / "components"

SELEKTOR = (
    ':is([class*="space-y-"], [class*="space-x-"]) > '
    ":is(.fixed.inset-0, .modal-overlay):not([hidden])"
)
TAILWIND_SPACE = ".sm\\:space-x-4 > :not([hidden]) ~ :not([hidden])"


def _ohne_kommentare(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _spezifitaet(selektor: str) -> tuple[int, int, int]:
    """Spezifitaet eines Selektors aus Klassen, Attributen und :is()/:not()
    (je das spezifischste Argument) - genug fuer die Selektoren hier."""
    def teil(s: str) -> tuple[int, int, int]:
        summe = [0, 0, 0]
        while s:
            s = s.strip()
            if not s:
                break
            m = re.match(r":(is|not|where)\(", s)
            if m:
                tiefe, i = 1, m.end()
                while tiefe:
                    tiefe += {"(": 1, ")": -1}.get(s[i], 0)
                    i += 1
                innen = s[m.end():i - 1]
                if m.group(1) != "where":
                    beste = max(teil(a) for a in _argumente(innen))
                    summe = [x + y for x, y in zip(summe, beste)]
                s = s[i:]
                continue
            m = re.match(r"#[\w-]+", s)
            if m:
                summe[0] += 1
            else:
                m = re.match(r"\.(?:[\w-]|\\.)+|\[[^\]]*\]|:[\w-]+", s)
                if m:
                    summe[1] += 1
                else:
                    m = re.match(r"[a-zA-Z][\w-]*|\*|[>~+\s]", s)
                    if m and re.match(r"[a-zA-Z]", m.group(0)):
                        summe[2] += 1
            s = s[m.end():]
        return tuple(summe)
    return teil(selektor)


def _argumente(innen: str) -> list[str]:
    teile, tiefe, start = [], 0, 0
    for i, z in enumerate(innen):
        tiefe += {"(": 1, ")": -1, "[": 1, "]": -1}.get(z, 0)
        if z == "," and tiefe == 0:
            teile.append(innen[start:i])
            start = i + 1
    teile.append(innen[start:])
    return teile


def test_spezifitaet_rechnet_wie_der_browser():
    assert _spezifitaet(".space-y-6 > :not([hidden]) ~ :not([hidden])") == (0, 3, 0)
    assert _spezifitaet(TAILWIND_SPACE) == (0, 3, 0)
    assert _spezifitaet(".fixed.inset-0") == (0, 2, 0)
    assert _spezifitaet("div > :is(.a, #b)") == (1, 0, 1)
    assert _spezifitaet(":where(.a) .b") == (0, 1, 0)


def test_regel_schlaegt_jede_space_regel():
    """Tailwinds space-Regeln haben (0,3,0); die Varianten stehen am Ende des
    Stylesheets (im Build nachgesehen: .sm\\:space-x-4 hinter index.css).
    Die Regel gewinnt deshalb ueber die Spezifitaet, nicht ueber die
    Reihenfolge."""
    assert _spezifitaet(SELEKTOR) == (0, 4, 0)
    assert _spezifitaet(SELEKTOR) > _spezifitaet(TAILWIND_SPACE)


def test_regel_steht_in_index_css():
    css = _ohne_kommentare((SRC / "index.css").read_text(encoding="utf-8"))
    pos = css.find(SELEKTOR)
    assert pos >= 0, "Regel fuer Overlays fehlt in index.css"
    block = re.match(re.escape(SELEKTOR) + r"\s*\{([^}]*)\}", css[pos:])
    assert block and re.search(r"(?<![\w-])margin\s*:\s*0\s*;", block.group(1))
    # Hinter @tailwind utilities und in keinem @layer: Tailwind verschiebt und
    # filtert Regeln in einem @layer; hier steht sie, wie sie ist.
    assert pos > css.find("@tailwind utilities") >= 0
    davor = css[:pos]
    for layer in re.finditer(r"@layer\s+\w+\s*\{", davor):
        tiefe, i = 1, layer.end()
        while tiefe and i < len(davor):
            tiefe += {"{": 1, "}": -1}.get(davor[i], 0)
            i += 1
        assert tiefe == 0, "Regel steht innerhalb eines @layer"


def test_app_css_setzt_keinen_rand_an_overlays():
    """App.css steht hinter Tailwind und index.css (CLAUDE.md §7)."""
    app = _ohne_kommentare((SRC / "App.css").read_text(encoding="utf-8"))
    for regel in re.finditer(r"([^{}]+)\{([^}]*)\}", app):
        selektor, inhalt = regel.group(1), regel.group(2)
        if re.search(r"\.(modal-overlay|fixed|inset-0)\b", selektor):
            assert not re.search(r"(?<![\w-])margin", inhalt), selektor.strip()


def test_overlays_nutzen_das_muster():
    """Ein abgedunkeltes Vollbild-Overlay ist `fixed inset-0` oder
    `.modal-overlay` - sonst greift die Regel nicht (etwa bei
    `fixed top-0 left-0 w-full h-full`)."""
    abweichend, gefunden = [], 0
    for pfad in sorted(KOMPONENTEN.rglob("*")):
        if pfad.suffix not in (".js", ".jsx") or ".test." in pfad.name:
            continue
        for i, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), 1):
            klassen = " ".join(re.findall(r"""className=\{?\s*(?:cn\(\s*)?["'`]([^"'`]*)""", zeile))
            if re.search(r"(?<![\w:-])fixed(?![\w-])", klassen) and re.search(r"(?<![\w-])bg-black", klassen):
                gefunden += 1
                if not re.search(r"(?<![\w-])inset-0(?![\w-])", klassen):
                    abweichend.append(f"{pfad.relative_to(KOMPONENTEN).as_posix()}:{i}")
    # Am 2026-12-03 waren es 25 Zeilen; ohne Treffer pruefte der Sucher nichts.
    assert gefunden >= 20, f"nur {gefunden} Overlays erkannt - Sucher pruefen"
    assert not abweichend, "Overlay ohne inset-0: " + ", ".join(abweichend)
