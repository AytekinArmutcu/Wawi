"""
Weitere Tools hinter dem Wawi-Caddy ("Gast-Sites", deploy/sites/README.md).

Auf dem Demoserver haelt `wawi_caddy` die Ports 80 und 443. Ein zweites Tool
(Kimana) haengte sich dort bis 2026-10-22 per **lokalem Commit** ein:
Caddyfile, Compose-Datei und Site-Datei geaendert, Netz `kimana-proxy` als
`external`. Jedes Update brauchte deshalb einen Rebase, und einer davon blieb
im Oktober halb stehen - HEAD losgeloest, `main` auf dem alten Stand, die
Aenderung uncommitted im Index.

Jetzt traegt das Repo den Mechanismus, der Gast nur seine Datei:

* `deploy/Caddyfile` importiert `/etc/caddy/sites/*.caddy`, ganz am Ende und
  ausserhalb des Wawi-Blocks,
* `docker-compose.server.yml` bindet `deploy/sites` schreibgeschuetzt ein und
  legt das Netz `wawi-proxy` an (nicht external - ein Server ohne Gast braucht
  keinen Handgriff), in dem **nur** Caddy steht,
* `deploy/sites/*.caddy` ist per `.gitignore` serverlokal.

Die Docker-Teile laufen nur mit Docker und vorhandenem `caddy:2-alpine`
(heruntergeladen wird nichts), wie in test_caddy.py.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
CADDYFILE = WURZEL / "deploy" / "Caddyfile"
SITES = WURZEL / "deploy" / "sites"
BILD = "caddy:2-alpine"
IMPORT = "import /etc/caddy/sites/*.caddy"


# ---------------------------------------------------------------------------
# Caddyfile
# ---------------------------------------------------------------------------

def test_der_import_steht_einmal_und_ausserhalb_des_wawi_blocks():
    """Innerhalb des Wawi-Blocks wuerde eine Gast-Datei zu dessen Inhalt -
    sie koennte dort CSP und Upload-Grenzen ueberschreiben, und ein eigener
    Site-Block waere gar nicht moeglich."""
    zeilen = CADDYFILE.read_text(encoding="utf-8").splitlines()
    treffer = [i for i, z in enumerate(zeilen) if z.strip() == IMPORT]
    assert len(treffer) == 1, "Import fehlt oder steht doppelt"
    zeile = zeilen[treffer[0]]
    assert not zeile.startswith(("\t", " ")), "Import ist eingerueckt, also im Block"
    tiefe = 0
    for z in zeilen[:treffer[0]]:
        code = z.split("#", 1)[0]
        tiefe += code.count("{") - code.count("}")
    assert tiefe == 0, "der Import steht innerhalb eines Blocks"


def test_der_ordner_ist_im_repo_und_die_site_dateien_nicht():
    assert (SITES / "README.md").is_file()
    git = shutil.which("git")
    if not git:
        pytest.skip("git fehlt")
    ignoriert = subprocess.run(
        [git, "check-ignore", "-q", "deploy/sites/beispiel.caddy"], cwd=WURZEL)
    assert ignoriert.returncode == 0, "Site-Dateien muessen serverlokal bleiben"
    readme = subprocess.run(
        [git, "check-ignore", "-q", "deploy/sites/README.md"], cwd=WURZEL)
    assert readme.returncode == 1, "die Anleitung gehoert ins Repo"


# ---------------------------------------------------------------------------
# Compose
# ---------------------------------------------------------------------------

def _compose(**env_zusatz) -> dict:
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    # Ein PROXY_NETZ aus der Umgebung des Testlaufs darf die Vorgabe nicht verdecken.
    env = {k: v for k, v in os.environ.items() if k != "PROXY_NETZ"}
    env.update({"MONGO_PASSWORD": "x", "MONGO_APP_PASSWORD": "y",
                "JWT_SECRET": "x", "SITE_ADDRESS": ":80", **env_zusatz})
    lauf = subprocess.run(
        [docker, "compose", "-p", "wawi-pruef", "-f",
         str(WURZEL / "docker-compose.server.yml"), "config", "--format", "json"],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    if lauf.returncode != 0 and "Cannot connect" in lauf.stderr:
        pytest.skip("docker antwortet nicht")
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def test_caddy_liest_die_sites_schreibgeschuetzt():
    caddy = _compose()["services"]["caddy"]
    ziele = {v["target"]: v for v in caddy["volumes"]}
    assert "/etc/caddy/sites" in ziele
    mount = ziele["/etc/caddy/sites"]
    assert mount["read_only"] is True
    assert Path(mount["source"]).resolve() == SITES.resolve()


def test_nur_caddy_steht_im_proxy_netz():
    """Ueber dieses Netz erreicht ein fremdes Tool den Wawi-Stack. Stuende dort
    auch Backend oder Datenbank, waere die Mongo-Anmeldung die einzige Huerde."""
    dienste = _compose()["services"]
    im_netz = sorted(n for n, d in dienste.items() if "proxy" in (d.get("networks") or {}))
    assert im_netz == ["caddy"]


def test_das_netz_legt_compose_selbst_an():
    """`external` braeche `up` auf jedem Server ohne Gast ab."""
    netz = _compose()["networks"]["proxy"]
    assert not netz.get("external")
    assert netz["name"] == "wawi-proxy"


def test_der_netzname_laesst_sich_umstellen():
    """Fuer einen Server, auf dem es das Netz schon gibt (der Demoserver hat
    `kimana-proxy`). Leer gesetzt gilt die Vorgabe - `:-`, nicht `-`."""
    assert _compose(PROXY_NETZ="kimana-proxy")["networks"]["proxy"]["name"] == "kimana-proxy"
    assert _compose(PROXY_NETZ="")["networks"]["proxy"]["name"] == "wawi-proxy"


# ---------------------------------------------------------------------------
# Caddy selbst
# ---------------------------------------------------------------------------

def _docker():
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    if subprocess.run([docker, "image", "inspect", BILD], capture_output=True,
                      timeout=30).returncode != 0:
        pytest.skip(f"Image {BILD} nicht vorhanden - wird nicht heruntergeladen")
    return docker


def _caddy(docker, sites: Path, befehl: str):
    return subprocess.run(
        [docker, "run", "--rm", "-e", "SITE_ADDRESS=wawi.example.de",
         "-v", f"{CADDYFILE}:/etc/caddy/Caddyfile:ro",
         "-v", f"{sites}:/etc/caddy/sites:ro",
         BILD, "sh", "-c", befehl],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
        env={**os.environ, "MSYS_NO_PATHCONV": "1"})


def test_ohne_gast_bleibt_die_konfiguration_gueltig(tmp_path):
    lauf = _caddy(_docker(), tmp_path, "caddy validate --config /etc/caddy/Caddyfile")
    ausgabe = lauf.stdout + lauf.stderr
    assert "Valid configuration" in ausgabe, ausgabe[-2000:]
    assert "No files matching import glob pattern" in ausgabe


def test_ein_gast_bekommt_seinen_eigenen_site_block(tmp_path):
    (tmp_path / "gast.caddy").write_text(
        "gast.example.de {\n\treverse_proxy gast-app:3000\n}\n", encoding="utf-8")
    (tmp_path / "notiz.txt").write_text("kein Site-Block\n", encoding="utf-8")
    lauf = _caddy(_docker(), tmp_path, "caddy adapt --config /etc/caddy/Caddyfile")
    assert lauf.returncode == 0, lauf.stderr[-2000:]
    konfiguration = lauf.stdout
    assert '"gast.example.de"' in konfiguration
    assert '"wawi.example.de"' in konfiguration
    assert "gast-app:3000" in konfiguration
    # Der Wawi-Block behaelt seine Kopfzeilen; der Gast bekommt sie nicht.
    routen = json.loads(konfiguration)["apps"]["http"]["servers"]
    text = json.dumps(routen)
    assert text.count("Content-Security-Policy") == 1
