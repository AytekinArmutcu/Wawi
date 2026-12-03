"""
Seiten schneiden auf schmalen Bildschirmen nichts ab (seit 2026-12-03).

`<main>` traegt `overflow-x-hidden` (components/AppLayout.jsx): was rechts
hinausragt, ist weg. Bei 390 px liefen Seitenkoepfe mit Knoepfen, Filterzeilen,
Reiterleisten und Tabellen hinaus. Behoben ueber ein Muster (CLAUDE.md §7,
„Schmale Bildschirme“), die Bausteine stehen in `frontend/src/index.css`:

* `seitenkopf` - Titel links, Knoepfe rechts; unter 768 px umbrechend,
* `knopfleiste` - Knopfgruppe oder Filterzeile; unter 768 px umbrechend,
* `reiterleiste` - wischbar,
* jede Tabelle in einem eigenen `overflow-x-auto`-Kasten.

Gemessen wird das mit Playwright (memory/prd/2026-12.md); dieser Sucher haelt
nur fest, dass das Muster nicht still verschwindet. Kein Browser, keine API.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
KOMPONENTEN = SRC / "components"

# Tabellen in Dialogen sind nicht Teil der Seitenpruefung vom 2026-12-03.
DIALOG_TABELLEN = {
    "accounting/dunning/DunningRunModal.jsx": "Dialog Mahnlauf",
    "accounting/modals/CreditNoteModal.js": "Dialog Gutschrift",
    "accounting/modals/FinalInvoiceModal.js": "Dialog Schlussrechnung",
    "sales/quote/CombinationsTable.js": "im Dialog Transportrechner",
    "sales/quote/RunningSheetModal.js": "Dialog Laufzettel",
    "sales/quote/ViewRunningSheetModal.js": "Dialog Laufzettel",
}

# Breite Raster aus festen Spalten: schmal als Ganzes wischbar.
BREITE_RASTER = (
    "logistics/PacklistTab.js",
    "logistics/StockTab.js",
    "warehouse/VerpackungTab.js",
    "warehouse/WarenAusgangTab.js",
)


def _quellen():
    for pfad in sorted(KOMPONENTEN.rglob("*")):
        if pfad.suffix not in (".js", ".jsx") or ".test." in pfad.name:
            continue
        rel = pfad.relative_to(KOMPONENTEN).as_posix()
        if rel.startswith("ui/"):
            continue  # shadcn: <Table> bringt seinen Kasten selbst mit
        yield rel, pfad.read_text(encoding="utf-8").splitlines()


def _regel(css: str, selektor: str) -> str:
    treffer = re.search(re.escape(selektor) + r"\s*\{([^}]*)\}", css)
    assert treffer, f"{selektor} fehlt in index.css"
    return treffer.group(1)


def test_bausteine_im_css():
    css = (SRC / "index.css").read_text(encoding="utf-8")
    kopf = _regel(css, ".seitenkopf")
    assert "justify-between" in kopf and "max-md:flex-wrap" in kopf
    # Umbruch nur schmal: ab 768 px bleibt der Kopf, wie er war.
    assert re.search(r"(?<![:\w-])flex-wrap", kopf) is None
    assert "max-md:min-w-0" in _regel(css, ".seitenkopf > *")
    leiste = _regel(css, ".knopfleiste")
    assert "max-md:flex-wrap" in leiste and re.search(r"(?<![:\w-])flex-wrap", leiste) is None
    assert "overflow-x-auto" in _regel(css, ".reiterleiste")
    kinder = _regel(css, ".reiterleiste > *")
    assert "shrink-0" in kinder and "whitespace-nowrap" in kinder


def test_bausteine_nicht_in_app_css():
    """App.css steht hinter Tailwind (CLAUDE.md §7). Stuende dort eine Regel
    mit demselben Namen, gewaenne sie gegen die Komponenten-Klasse."""
    app = (SRC / "App.css").read_text(encoding="utf-8")
    for name in ("seitenkopf", "knopfleiste", "reiterleiste"):
        assert f".{name}" not in app


def test_jede_tabelle_im_scrollkasten():
    fehlt = []
    for rel, zeilen in _quellen():
        if rel in DIALOG_TABELLEN:
            continue
        for i, zeile in enumerate(zeilen):
            if not re.search(r"<table\b", zeile):
                continue
            davor = " ".join(zeilen[max(0, i - 4):i])
            if not re.search(r"overflow-(x-)?auto", davor):
                fehlt.append(f"{rel}:{i + 1}")
    assert not fehlt, ("Tabelle ohne overflow-x-auto-Kasten (bei 390 px abgeschnitten): "
                       + ", ".join(fehlt))


def test_dialog_ausnahmen_gibt_es_noch():
    for rel in DIALOG_TABELLEN:
        assert "<table" in (KOMPONENTEN / rel).read_text(encoding="utf-8"), rel


def test_seitenkopf_statt_justify_between():
    """Ueber jeder Seitenueberschrift (h1) steht `seitenkopf`, kein eigenes
    `flex justify-between` - das lief bei 390 px rechts hinaus."""
    alt = []
    for rel, zeilen in _quellen():
        if rel == "Header.js":
            continue  # Kopf des Seitenrahmens, eigene Regel (AppLayout)
        for i, zeile in enumerate(zeilen):
            if not re.search(r"<h1\b", zeile):
                continue
            for k in range(i - 1, max(-1, i - 7), -1):
                if "justify-between" in zeilen[k] and "seitenkopf" not in zeilen[k]:
                    alt.append(f"{rel}:{k + 1}")
                    break
    assert not alt, "Seitenkopf ohne Umbruch: " + ", ".join(alt)


def test_breite_raster_schmal_wischbar():
    for rel in BREITE_RASTER:
        quelle = (KOMPONENTEN / rel).read_text(encoding="utf-8")
        assert "max-md:overflow-x-auto" in quelle, rel
        assert "max-md:min-w-[60rem]" in quelle, rel


def test_bestellung_schmal_einspaltig():
    quelle = (KOMPONENTEN / "purchase" / "PurchaseOrderDetailPage.js").read_text(encoding="utf-8")
    assert "grid grid-cols-1 md:grid-cols-3" in quelle
    assert 'className="grid grid-cols-3' not in quelle
