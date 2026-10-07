"""
Reiter „Umsätze“ am Kunden: zeigt die Serverzahlen, nur mit Buchhaltungsrecht.

Bis 2026-10-07 las der Reiter `total_revenue` aus einer Rechnung über ein nie
gespeichertes Feld (immer 0), blieb bei einem Fehler endlos auf „Laden…“ und
stand jedem offen, der Kunden sehen darf. Der Reiter „Schmückungen“ lud dazu
`/customers/{id}/products`, ohne es zu benutzen — mit dem Buchhaltungsrecht am
Endpunkt hätte ein 403 dort auch die Schmückungen abgebrochen.

`sessionUser.hatRecht` läuft über Node an der echten Datei (dieselbe Regel wie
`App.js::hasPermission`), der Rest per Sucher.
"""
import re

from _node import FRONTEND_SRC, js_aufrufen

TAB = FRONTEND_SRC / "components/customer-detail/CustomerSalesTab.js"
SEITE = FRONTEND_SRC / "components/CustomerDetailPage.js"
HOOK = FRONTEND_SRC / "components/customer-detail/useCustomerDetail.js"


def test_hat_recht_wie_app_js():
    admin = {"role": "admin"}
    alt = {"role": "employee"}                                   # ohne Rechteobjekt
    stamm = {"role": "employee", "permissions": {"can_view_master_data": True}}
    buch = {"role": "employee", "permissions": {"can_view_accounting": True}}
    aus = js_aufrufen("utils/sessionUser.js", "hatRecht", [
        [admin, "can_view_accounting"],
        [alt, "can_view_accounting"],
        [alt, "can_edit_accounting"],
        [stamm, "can_view_accounting"],
        [buch, "can_view_accounting"],
        [None, "can_view_accounting"],
    ])
    assert aus == [True, True, False, False, True, False]


def test_reiter_nur_mit_buchhaltungsrecht():
    q = SEITE.read_text(encoding="utf-8")
    assert "recht: 'can_view_accounting'" in q
    assert "hatRecht(angemeldeterNutzer(), tab.recht)" in q


def test_reiter_zeigt_die_serverzahlen():
    q = TAB.read_text(encoding="utf-8")
    for feld in ("umsatz_netto", "offen_brutto", "entwuerfe", "average_price_per_1000",
                 "yearly_sales", "monthly_sales"):
        assert feld in q, f"{feld} fehlt im Reiter"
    # Gelesen wird nichts davon mehr (Kommentare duerfen es erwaehnen).
    assert not re.search(r"\.(total_revenue|unit_price|description)\b", q)
    # Tailwind erzeugt nur woertlich vorhandene Klassen.
    assert not re.search(r"className=\{`[^`]*\b(bg|text)-\$\{", q)


def test_fehler_statt_endlos_laden():
    q = HOOK.read_text(encoding="utf-8")
    assert "setUmsatzFehler(" in q
    tab = TAB.read_text(encoding="utf-8")
    assert "fehler === 403" in tab and "onReload" in tab


def test_schmueckungen_laden_keine_umsaetze():
    q = HOOK.read_text(encoding="utf-8")
    zweig = q[q.index("case 'products':"):]
    zweig = zweig[:zweig.index("break;")]
    assert "apiClient.get(`/customers/${customerId}/products`" not in zweig
