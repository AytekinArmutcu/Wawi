"""Das Vertreter-Kuerzel bildet nur `utils/vertreterKuerzel.js` (seit 2026-11-25).

Anlass: Die Regel „zwei Buchstaben des Vornamens + einer des Nachnamens“
(„Torben Andreas“ -> „TOA“) stand sechsmal einzeln im Frontend. Die Liste der
Verkaufsanfragen (`InquiryFormHelpers.getUserShortName`) las dabei `u.name`,
ein Feld, das es am Nutzer nicht gibt, und nahm die Anfangsbuchstaben der
E-Mail-Adresse: „AE“ statt „TOA“. Seitdem rufen alle Stellen
`vertreterKuerzel`/`kuerzelZuNutzer` (CLAUDE.md §5.1a).

Der Sucher meldet in jeder Datei unter `frontend/src` (ohne Tests und ohne
das Modul selbst):

* eine Funktion oder Eigenschaft namens `getUserShortName`,
* „zwei Zeichen + ein Zeichen“ (`.substring(0, 2) + x.substring(0, 1)`,
  auch mit `slice`),
* „drei Zeichen vor dem @“ (`split('@')[0]` und kurz danach
  `.substring(0, 3)`).

`initialen` in `utils/sessionUser.js` (Avatar, zwei Buchstaben) ist eine
andere Aussage und faellt unter keines der Muster.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: Das eine Modul, das die Regel enthalten darf.
MODUL = "utils/vertreterKuerzel.js"

MUSTER = {
    "getUserShortName": re.compile(r"\bgetUserShortName\b"),
    "zwei plus eins": re.compile(
        r"\.(?:substring|slice)\(\s*0\s*,\s*2\s*\)\s*\+\s*[\w.?\[\]]+?\.(?:substring|slice)\(\s*0\s*,\s*1\s*\)"),
    "drei vor dem @": re.compile(
        r"""split\(\s*(['"`])@\1\s*\)\s*\[\s*0\s*\][\s\S]{0,120}?\.(?:substring|slice)\(\s*0\s*,\s*3\s*\)"""),
}

#: Die sechs Fassungen vor 2026-11-25, gekuerzt auf ihren Kern.
ALTE_FASSUNGEN = (
    # PurchaseOrdersPage, OrderConfirmationsPage, SalesQuotesPage
    """  const getUserShortName = (userId) => {
    const user = users.find(u => u.id === userId);
    if (!user) return '–';
    const fn = (user.first_name || '').trim();
    const ln = (user.last_name || '').trim();
    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
    if (fn) return fn.substring(0, 3).toUpperCase();
    const prefix = (user.email || '').split('@')[0];
    return prefix.substring(0, 3).toUpperCase();
  };""",
    # usePurchaseInquiries
    """    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
    return (user.email || '').split('@')[0].substring(0, 3).toUpperCase();""",
    # ProfilePage
    """  const shortName = (() => {
    const fn = (profileForm.first_name || '').trim();
    const ln = (profileForm.last_name || '').trim();
    if (fn && ln) return (fn.substring(0, 2) + ln.substring(0, 1)).toUpperCase();
  })();""",
    # InquiryFormHelpers
    """export function getUserShortName(userId, users = []) {
  const name = u.name || u.email || '';
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
}""",
)


def _treffer(text):
    return [name for name, muster in MUSTER.items() if muster.search(text)]


def _fundstellen():
    for datei in sorted([*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]):
        if ".test." in datei.name:
            continue
        relativ = datei.relative_to(FRONTEND).as_posix()
        if relativ == MODUL:
            continue
        gefunden = _treffer(datei.read_text(encoding="utf-8"))
        if gefunden:
            yield f"{relativ} ({', '.join(gefunden)})"


def test_nur_das_modul_bildet_das_kuerzel():
    treffer = list(_fundstellen())
    assert not treffer, (
        "Vertreter-Kuerzel selbst gebildet - stattdessen `vertreterKuerzel` bzw. "
        "`kuerzelZuNutzer` aus `utils/vertreterKuerzel.js`:\n  " + "\n  ".join(treffer))


def test_das_modul_gibt_es_und_es_enthaelt_die_regel():
    text = (FRONTEND / MODUL).read_text(encoding="utf-8")
    assert "export const vertreterKuerzel" in text
    assert "export const kuerzelZuNutzer" in text
    assert MUSTER["zwei plus eins"].search(text)
    assert MUSTER["drei vor dem @"].search(text)


def test_selbsttest_der_sucher_erkennt_die_alten_fassungen():
    for quelle in ALTE_FASSUNGEN:
        assert _treffer(quelle), quelle
    for quelle in (
        "fn.slice(0, 2) + ln.slice(0, 1)",
        "(user?.email || '').split(\"@\")[0].slice(0, 3)",
    ):
        assert _treffer(quelle), quelle


def test_selbsttest_der_sucher_laesst_anderes_stehen():
    for quelle in (
        # utils/sessionUser.initialen - der Avatar
        "if (vn && nn) return (vn[0] + nn[0]).toUpperCase();\n"
        "if (vn) return vn.substring(0, 2).toUpperCase();",
        # Postleitzahl im Transportrechner
        "plz = (ba.postal_code || '').substring(0, 2);",
        # Mitarbeiterliste: Adresse als Name
        ": employee.email.split('@')[0]}",
        "kuerzelZuNutzer(users, order.created_by)",
    ):
        assert not _treffer(quelle), quelle


def test_der_sucher_liest_ueberhaupt_dateien():
    """Ein Sucher ohne Dateien waere still gruen."""
    assert len(list(FRONTEND.rglob("*.js"))) >= 200
