"""Keine Seite laedt die volle Mitarbeiterliste fuer Kuerzel, Namen oder eine
Auswahl (seit 2026-11-26).

Anlass: `GET /users` ist Admins vorbehalten und liefert je Zugang E-Mail-
Adresse, Rolle und Rechte. Belegübersichten, Ersteller-Filter und das Feld
„Verkaeufer“ luden sie trotzdem - fuer jeden Mitarbeiter ohne Admin-Rolle
stand deshalb „–“ in der Spalte „Vertreter“, der Filter war leer, und als
Verkaeufer stand nur man selbst zur Wahl. Seitdem gilt (CLAUDE.md §5.11):

* Kuerzel, Namen, Ersteller-Filter und Verkaeufer-Auswahl nehmen
  `GET /users/lookup` ueber `shared/useMitarbeiterAuswahl` - je Zugang nur
  ID, Name, aktiv und Kuerzel, fuer jeden Angemeldeten.
* `GET /users` bleibt der Mitarbeiterverwaltung (Ausnahme unten), die
  Profilseite liest `GET /users/{id}`.

Der Sucher meldet jedes `apiClient.get('/users')` ohne Parameter - in
einfachen, doppelten oder Backtick-Anfuehrungszeichen, auch mit Leerraum.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: Datei -> Begruendung. Jede Ausnahme braucht einen Grund.
AUSNAHMEN = {
    "components/settings/EmployeesPage.js":
        "Mitarbeiterverwaltung (nur Admins): braucht E-Mail-Adresse, Rolle und Rechte",
}

#: `apiClient.get('/users')` - der Pfad endet mit dem Anfuehrungszeichen,
#: danach kommt nur noch die schliessende Klammer.
MUSTER = re.compile(r"""apiClient\s*\.\s*get\s*\(\s*(['"`])/users\1\s*\)""")


def _fundstellen():
    for datei in sorted([*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]):
        if ".test." in datei.name:
            continue
        relativ = datei.relative_to(FRONTEND).as_posix()
        text = datei.read_text(encoding="utf-8")
        for m in MUSTER.finditer(text):
            yield relativ, text.count("\n", 0, m.start()) + 1


def test_keine_seite_laedt_die_volle_mitarbeiterliste():
    treffer = [f"{datei}:{zeile}" for datei, zeile in _fundstellen() if datei not in AUSNAHMEN]
    assert not treffer, (
        "Volle Mitarbeiterliste geladen - fuer Kuerzel, Namen, Filter und Auswahl "
        "`shared/useMitarbeiterAuswahl` (GET /users/lookup):\n  " + "\n  ".join(treffer))


def test_ausnahmen_gibt_es_noch_und_sie_laden_wirklich():
    """Eine Ausnahme fuer eine Datei, die es nicht mehr gibt oder die die
    Liste gar nicht mehr laedt, gehoert gestrichen."""
    gefunden = {datei for datei, _ in _fundstellen()}
    for datei in AUSNAHMEN:
        assert (FRONTEND / datei).exists(), datei
        assert datei in gefunden, f"{datei} laedt GET /users nicht mehr - Ausnahme streichen"


def test_selbsttest_der_sucher_sieht_das_muster():
    for quelle in (
        "apiClient.get('/users')",
        'apiClient.get("/users")',
        "apiClient.get(`/users`)",
        "apiClient .get( '/users' )",
        "const r = await apiClient.get(\n  '/users'\n);",
        "apiClient.get('/users').catch(() => ({ data: [] }))",
    ):
        assert MUSTER.search(quelle), quelle
    for quelle in (
        "apiClient.get('/users/lookup')",
        "apiClient.get(`/users/${id}`)",
        "apiClient.get('/users/me')",
        "apiClient.post('/users')",
        "apiClient.get('/users', { params: { q } })",
    ):
        assert not MUSTER.search(quelle), quelle


def test_der_sucher_liest_ueberhaupt_dateien():
    """Ein Sucher ohne Dateien waere still gruen."""
    assert len(list(FRONTEND.rglob("*.js"))) >= 200
    assert any(True for _ in FRONTEND.rglob("useMitarbeiterAuswahl.js"))
