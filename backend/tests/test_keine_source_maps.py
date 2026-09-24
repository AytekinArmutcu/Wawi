"""
Das Frontend-Image liefert keine Source Maps aus (AUDIT.md #70).

Create React App erzeugt per Vorgabe Source Maps, und nginx lieferte sie aus:
ohne Anmeldung liess sich der komplette Frontend-Quelltext samt Kommentaren
herunterladen. Zwei Sperren - der Build erzeugt keine, und nginx gibt keine
heraus, falls doch eine durchrutscht.

Reiner Quelltext-Test; Docker laeuft dafuer nicht.
"""
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def test_der_build_erzeugt_keine_source_maps():
    zeilen = [z.strip() for z in (FRONTEND / "Dockerfile").read_text(encoding="utf-8").splitlines()]
    assert "ENV GENERATE_SOURCEMAP=false" in zeilen
    # vor dem Build, sonst wirkt es nicht
    assert zeilen.index("ENV GENERATE_SOURCEMAP=false") < zeilen.index("RUN yarn build")


def test_nginx_gibt_keine_map_datei_heraus():
    conf = (FRONTEND / "nginx.conf").read_text(encoding="utf-8")
    block = re.search(r"location\s+~\*\s+\\\.map\$\s*\{\s*return\s+404;\s*\}", conf)
    assert block, "location ~* \\.map$ { return 404; } fehlt"
    # Die Sperre muss vor dem Fallback stehen, der alles an index.html gibt.
    assert block.start() < conf.index("location / {")


def test_keine_env_datei_schaltet_sie_wieder_ein():
    """CRA liest `frontend/.env*` - dort darf niemand die Maps zurueckholen.
    (Die Umgebung des Dockerfiles haette Vorrang, aber ein lokaler Build fuer
    einen anderen Weg aufs Netz nicht.)"""
    for datei in FRONTEND.glob(".env*"):
        text = datei.read_text(encoding="utf-8", errors="ignore")
        assert "GENERATE_SOURCEMAP=true" not in text.replace(" ", ""), datei.name
