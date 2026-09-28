"""Keine Laufzeit-Abhaengigkeit unter einer Version mit bekannter Luecke.

Die CI meldet `pip-audit` nur als Warnung (Job "Abhaengigkeiten"), damit eine
neue Meldung nicht jeden Pull Request rot faerbt. Was einmal behoben ist, soll
aber nicht still zurueckkommen - etwa ueber ein `pip freeze` aus einer alten
Umgebung (CLAUDE.md §8). Deshalb steht hier je Paket die Mindestversion, ab
der die am 2026-09-25 gemeldete Luecke geschlossen ist.
"""
from pathlib import Path

import pytest

REQUIREMENTS = Path(__file__).resolve().parents[1] / "requirements.txt"

#: Paket -> (Mindestversion, Meldung). Nur nach oben aendern.
MINDESTENS = {
    # varLib schreibt beliebige Dateien; WeasyPrint nutzt nur das Subsetting.
    "fonttools": ("4.60.2", "CVE-2025-66034"),
    # write_pdf(stylesheets=, xmp_metadata=) umging den url_fetcher; 69 schloss
    # die CSS-Einschleusung ueber presentational_hints. Die Wawi nutzt keins
    # von beidem, der Filter in pdf_security bleibt trotzdem die zweite Sperre.
    "weasyprint": ("70.0", "CVE-2026-55073, CVE-2026-49452"),
    # Quadratische Laufzeit bei langen Domainnamen, erreichbar ueber EmailStr
    # (test_domainpruefung_schnell.py).
    "idna": ("3.15", "PYSEC-2026-215"),
    # TLS-Pruefung bei Umlautdomains (httpx -> Make.com-Webhooks) und nie
    # geleerter stderr der Prozess-Pool-Worker (nutzen wir nicht).
    "anyio": ("4.14.2", "CVE-2026-63374, CVE-2026-64847"),
    # Ohne output_buffer_limit entpackt urllib3 Brotli-Antworten unbegrenzt
    # (test_brotli_bombe.py).
    "brotli": ("1.2.0", "PYSEC-2026-1906, PYSEC-2026-2401"),
    # Befehlseinschleusung ueber click.edit() (nutzen wir nicht); click ist
    # die Kommandozeile von uvicorn (test_uvicorn_startbefehl.py).
    "click": ("8.3.3", "PYSEC-2026-2132"),
    # set_key/unset_key folgten Symlinks (nutzen wir nicht); load_dotenv mit
    # override=False unveraendert (test_dev_stack_versendet_nicht.py).
    "python-dotenv": ("1.2.2", "PYSEC-2026-2270"),
}


def _version(text: str) -> tuple:
    teile = []
    for teil in text.split("."):
        ziffern = "".join(z for z in teil if z.isdigit())
        teile.append(int(ziffern or 0))
    return tuple(teile)


def _gepinnt() -> dict:
    pins = {}
    for zeile in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if "==" in zeile:
            name, version = zeile.split("==", 1)
            pins[name.strip().lower().replace("_", "-")] = version.strip()
    return pins


def test_versionsvergleich():
    assert _version("70.0") > _version("68.1")
    assert _version("4.14.2") > _version("4.10.0")
    assert _version("0.2.3.post1") >= _version("0.2.3")


@pytest.mark.parametrize("paket", sorted(MINDESTENS))
def test_keine_bekannte_luecke(paket):
    mindestens, meldung = MINDESTENS[paket]
    pins = _gepinnt()
    assert paket in pins, f"{paket} fehlt in requirements.txt"
    assert _version(pins[paket]) >= _version(mindestens), (
        f"{paket} {pins[paket]} liegt unter {mindestens} ({meldung})"
    )
