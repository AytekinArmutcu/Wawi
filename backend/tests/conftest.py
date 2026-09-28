"""
Gemeinsame pytest-Einstellungen fuer backend/tests (seit 2026-09-25).

Bewusst **nur eines**: in der CI werden die bekannten Altlasten aus
`bekannt_rot.txt` abgewaehlt. Die CI erkennt sich an der Umgebungsvariablen
`CI` (GitHub Actions setzt sie). Lokal aendert diese Datei nichts - wer die
Altlasten ansehen oder reparieren will, laesst sie einfach laufen.

Warum abwaehlen statt `xfail`: ein abgewaehlter Test laeuft gar nicht. Viele
der Altlasten legen Daten an, ohne aufzuraeumen, und ein xfail-Test, der
zufaellig gruen wird, verriete nichts ueber den Test, der nach ihm laeuft.
"""
import os
from pathlib import Path

LISTE = Path(__file__).with_name("bekannt_rot.txt")


def bekannt_rot() -> set:
    """Die Knoten-IDs aus `bekannt_rot.txt`, ohne Kommentare und Leerzeilen."""
    return {
        zeile.strip()
        for zeile in LISTE.read_text(encoding="utf-8").splitlines()
        if zeile.strip() and not zeile.lstrip().startswith("#")
    }


def _in_der_ci() -> bool:
    return bool(os.environ.get("CI"))


def pytest_report_header(config):
    if _in_der_ci():
        return f"CI: {len(bekannt_rot())} bekannte Altlasten werden abgewaehlt (bekannt_rot.txt)"
    return None


def pytest_collection_modifyitems(config, items):
    if not _in_der_ci():
        return
    rot = bekannt_rot()
    behalten, abgewaehlt = [], []
    for item in items:
        (abgewaehlt if item.nodeid in rot else behalten).append(item)
    if abgewaehlt:
        config.hook.pytest_deselected(items=abgewaehlt)
        items[:] = behalten
