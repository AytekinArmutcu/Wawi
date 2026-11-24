"""Keine Seite laedt den vollen Kundenstamm fuer eine Auswahl (seit 2026-11-24).

Anlass: `GET /customers` liefert hoechstens 2.000 volle Kundensaetze, neueste
zuerst. Zehn Stellen im Frontend luden diese Liste und filterten im Browser;
mit den uebernommenen 2.200 Altkunden fehlten ab dem 2.001. die aeltesten in
jeder Auswahl, und Buchhaltung und Provisionen fanden zu alten Belegen keinen
Namen. Seitdem gilt (CLAUDE.md §5.10, „Kundenauswahl“):

* Auswahlfelder nehmen `GET /customers/lookup` ueber
  `shared/useKundenAuswahl` - schlank und vollstaendig.
* Den vollen Satz laedt eine Seite nur fuer den gewaehlten Kunden
  (`utils/kundenAuswahl.ladeKunde`, `GET /customers/{id}`).
* Namen zu Belegen kommen vom Server (`helpers/kunden.mit_kundennamen`).

Der Sucher meldet jedes `apiClient.get('/customers')` ohne Parameter - in
einfachen, doppelten oder Backtick-Anfuehrungszeichen, auch mit Leerraum.
Ein Aufruf mit Parametern (`'/customers', { params }`) oder Abfrage
(`'/customers?q=…'`) ist seitenweises Laden und faellt nicht darunter.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: Datei -> Begruendung. Jede Ausnahme braucht einen Grund.
AUSNAHMEN = {
    # Die Kundenliste selbst. Sie wird parallel auf seitenweises Laden ueber
    # `GET /customers?skip=&limit=` umgebaut (eigener Auftrag, 2026-11-24);
    # danach faellt dieser Eintrag weg.
    "components/CustomersPage.js",
}

#: `apiClient.get('/customers')` - der Pfad endet mit dem Anfuehrungszeichen,
#: danach kommt nur noch die schliessende Klammer.
MUSTER = re.compile(r"""apiClient\s*\.\s*get\s*\(\s*(['"`])/customers\1\s*\)""")


def _fundstellen():
    for datei in sorted([*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]):
        if ".test." in datei.name:
            continue
        relativ = datei.relative_to(FRONTEND).as_posix()
        text = datei.read_text(encoding="utf-8")
        for m in MUSTER.finditer(text):
            yield relativ, text.count("\n", 0, m.start()) + 1


def test_keine_seite_laedt_die_volle_kundenliste():
    treffer = [f"{datei}:{zeile}" for datei, zeile in _fundstellen() if datei not in AUSNAHMEN]
    assert not treffer, (
        "Volle Kundenliste geladen - fuer eine Auswahl `shared/useKundenAuswahl` "
        "(GET /customers/lookup), fuer einen Kunden `utils/kundenAuswahl.ladeKunde`, "
        "fuer Namen zu Belegen `customer_name` vom Server:\n  " + "\n  ".join(treffer))


def test_ausnahmen_gibt_es_noch():
    """Eine Ausnahme fuer eine Datei, die es nicht mehr gibt, gehoert
    gestrichen. Ob sie das Muster noch enthaelt, prueft der Test bewusst
    nicht: die Kundenliste wird parallel umgebaut, und nach der Zusammenfuehrung
    soll der Eintrag von Hand gehen, nicht ein roter Test daran erinnern."""
    for datei in AUSNAHMEN:
        assert (FRONTEND / datei).exists(), datei


def test_selbsttest_der_sucher_sieht_das_muster():
    for quelle in (
        "apiClient.get('/customers')",
        'apiClient.get("/customers")',
        "apiClient.get(`/customers`)",
        "apiClient .get( '/customers' )",
        "const r = await apiClient.get(\n  '/customers'\n);",
    ):
        assert MUSTER.search(quelle), quelle
    for quelle in (
        "apiClient.get('/customers/lookup')",
        "apiClient.get(`/customers/${id}`)",
        "apiClient.get('/customers', { params: { skip } })",
        "apiClient.get('/customers?q=x')",
        "apiClient.post('/customers')",
        "apiClient.get('/customers/internal-warehouse')",
    ):
        assert not MUSTER.search(quelle), quelle


def test_der_sucher_liest_ueberhaupt_dateien():
    """Ein Sucher ohne Dateien waere still gruen."""
    assert len(list(FRONTEND.rglob("*.js"))) >= 200
