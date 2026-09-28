"""Systembibliotheken fuer WeasyPrint: Image und CI gleich, HarfBuzz-Subset dabei.

WeasyPrint 70 verkleinert Schriften fuers PDF bevorzugt mit HarfBuzz-Subset
und warnt ohne die Bibliothek; kuenftige Versionen verlangen sie. Die CI
installiert dieselben Pakete wie das Backend-Image - laufen die Listen
auseinander, prueft die CI ein anderes PDF, als der Server erzeugt.
"""
import re
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
DOCKERFILE = WURZEL / "backend" / "Dockerfile"
CI = WURZEL / ".github" / "workflows" / "ci.yml"

PAKET = re.compile(r"\b(lib[a-z0-9.+-]+|shared-mime-info)\b")


def _laufzeitpakete() -> set:
    text = DOCKERFILE.read_text(encoding="utf-8")
    laufzeit = text.split("# Laufzeit", 1)[1]
    block = re.search(r"apt-get install -y(.*?)&& rm -rf", laufzeit, re.S).group(1)
    return set(PAKET.findall(block))


def _ci_pakete() -> set:
    text = CI.read_text(encoding="utf-8")
    block = re.search(r"Systembibliotheken fuer WeasyPrint.*?--no-install-recommends(.*?)\n\s*\n",
                      text, re.S).group(1)
    return set(PAKET.findall(block))


def test_image_und_ci_installieren_dieselben_bibliotheken():
    image, ci = _laufzeitpakete(), _ci_pakete()
    assert image, "keine Laufzeitpakete im Dockerfile gefunden"
    assert image == ci, f"nur im Image: {image - ci}, nur in der CI: {ci - image}"


def test_harfbuzz_subset_ist_dabei():
    assert "libharfbuzz-subset0" in _laufzeitpakete()


@pytest.mark.skipif(not sys.platform.startswith("linux"),
                    reason="die Bibliotheken kommen aus dem Linux-Paketmanager")
def test_weasyprint_findet_harfbuzz_subset():
    try:
        from weasyprint.text import ffi
    except OSError as exc:  # pragma: no cover
        pytest.skip(f"WeasyPrint-Bibliotheken fehlen: {exc}")
    assert ffi.harfbuzz_subset is not None
