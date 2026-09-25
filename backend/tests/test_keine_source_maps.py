"""
Das Frontend-Image liefert keine Source Maps aus (AUDIT.md #70).

Create React App erzeugte per Vorgabe Source Maps, und nginx lieferte sie aus:
ohne Anmeldung liess sich der komplette Frontend-Quelltext samt Kommentaren
herunterladen. Zwei Sperren - der Build erzeugt keine, und nginx gibt keine
heraus, falls doch eine durchrutscht.

Reiner Quelltext-Test; Docker laeuft dafuer nicht.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def test_der_build_erzeugt_keine_source_maps():
    """Seit Vite (AUDIT.md #58) in der Build-Konfiguration, nicht mehr als
    `GENERATE_SOURCEMAP` im Dockerfile - diese Variable liest Vite nicht."""
    konfig = (FRONTEND / "vite.config.mjs").read_text(encoding="utf-8")
    assert re.search(r"^\s*sourcemap:\s*false,", konfig, re.M), "build.sourcemap: false fehlt"
    assert "sourcemap: true" not in konfig and "sourcemap: 'hidden'" not in konfig
    dockerfile = (FRONTEND / "Dockerfile").read_text(encoding="utf-8")
    assert "RUN yarn build" in dockerfile


def test_nginx_gibt_keine_map_datei_heraus():
    conf = (FRONTEND / "nginx.conf").read_text(encoding="utf-8")
    block = re.search(r"location\s+~\*\s+\\\.map\$\s*\{\s*return\s+404;\s*\}", conf)
    assert block, "location ~* \\.map$ { return 404; } fehlt"
    # Die Sperre muss vor dem Fallback stehen, der alles an index.html gibt.
    assert block.start() < conf.index("location / {")


def test_keine_zweite_build_konfiguration():
    """Nur `vite.config.mjs` baut. Eine zweite Konfiguration (etwa ein
    zurueckgeholtes `craco.config.js`) koennte die Maps wieder einschalten."""
    for name in ("craco.config.js", "vite.config.js", "vite.config.ts", "webpack.config.js"):
        assert not (FRONTEND / name).exists(), name
