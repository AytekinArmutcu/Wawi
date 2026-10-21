"""
Das Datenbankpasswort steht nicht mehr in der Prozessliste (AUDIT.md #107).

`backup.sh` und `restore.sh` riefen `docker exec … mongodump --password
"$MONGO_PASSWORD"` auf. Beides sind Prozesse auf dem Wirt, und `ps aux` zeigt
ihre Argumente jedem Benutzer der Maschine - jede Nacht fuer die Dauer der
Sicherung. Die Passphrase der Sicherung ging dagegen schon immer ueber eine
Datei.

Jetzt laeuft der Zugang ueber `deploy/mongo-zugang.sh`: auf dem Wirt nur in
der Umgebung des `docker`-Aufrufs, im Container ueber `--config` bzw. aus
`process.env`.

Drei Ebenen:

* ein **Sucher** ueber die drei Skripte,
* eine **Attrappe** von `docker`, die jedes Argument mitschreibt,
* ein **echter Durchlauf** gegen einen Wegwerf-Container `mongo:8.0`
  (sichern, in eine andere Datenbank zurueckspielen, zaehlen) - nur, wenn
  Docker laeuft und das Image schon da ist; heruntergeladen wird nichts.
"""
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest

from _testdaten import MONGO_WARTEZEIT, mongo_nicht_bereit

WURZEL = Path(__file__).resolve().parents[2]
DEPLOY = WURZEL / "deploy"
ZUGANG = DEPLOY / "mongo-zugang.sh"
PASSWORT = "Geh eim'\"$x!-" + uuid.uuid4().hex[:6]


def _codezeilen(pfad: Path) -> list:
    return [z for z in pfad.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.lstrip().startswith("#")]


def _bash():
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash fehlt")
    return bash


def _msys(pfad: Path) -> str:
    """Fuer `PATH` in Git Bash: `C:/x` -> `/c/x` (der Doppelpunkt trennte sonst)."""
    text = pfad.as_posix()
    if re.match(r"^[A-Za-z]:/", text):
        return "/" + text[0].lower() + text[2:]
    return text


def _lauf(skript: str, umgebung: dict, timeout=120):
    env = {**os.environ, **umgebung, "MSYS_NO_PATHCONV": "1"}
    return subprocess.run([_bash(), "-c", skript], env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout)


# ---------------------------------------------------------------------------
# Sucher
# ---------------------------------------------------------------------------

_VERBOTEN = re.compile(r"--password|-p\s+\"?\$\{?MONGO_PASSWORD|mongodb://[^'\"]*:\$")


def test_sucher_findet_den_alten_aufruf():
    assert _VERBOTEN.search('    --username admin --password "$MONGO_PASSWORD" \\')
    assert _VERBOTEN.search('mongosh -u admin -p "$MONGO_PASSWORD"')
    assert not _VERBOTEN.search('mkdir -p "$BACKUP_DIR"')


@pytest.mark.parametrize("name", ["backup.sh", "restore.sh", "mongo-zugang.sh"])
def test_kein_passwort_als_argument(name):
    treffer = [z.strip() for z in _codezeilen(DEPLOY / name) if _VERBOTEN.search(z)]
    assert not treffer, f"{name}: Passwort als Argument:\n  " + "\n  ".join(treffer)


@pytest.mark.parametrize("name", ["backup.sh", "restore.sh"])
def test_das_passwort_wird_nur_gelesen_und_geprueft(name):
    """In den beiden Skripten kommt `$MONGO_PASSWORD` nur beim Einlesen vor;
    benutzt wird es ausschliesslich im Helfer."""
    zeilen = [z.strip() for z in _codezeilen(DEPLOY / name) if "MONGO_PASSWORD" in z]
    erlaubt = ('MONGO_PASSWORD="$(einstellung MONGO_PASSWORD)"',
               '[ -n "$MONGO_PASSWORD" ] || abbruch')
    fremd = [z for z in zeilen if not z.startswith(erlaubt)]
    assert not fremd, fremd


@pytest.mark.parametrize("name", ["backup.sh", "restore.sh"])
def test_beide_binden_den_helfer_ein(name):
    quelle = (DEPLOY / name).read_text(encoding="utf-8")
    assert '. "$WURZEL/deploy/mongo-zugang.sh"' in quelle
    assert "docker exec -i \"$MONGO_CONTAINER\" mongo" not in quelle


# ---------------------------------------------------------------------------
# Attrappe: was bekommt `docker` zu sehen?
# ---------------------------------------------------------------------------

def test_docker_sieht_das_passwort_nur_in_der_umgebung(tmp_path):
    attrappe = tmp_path / "docker"
    attrappe.write_text(
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$@" >> "$ATTRAPPE_ARGV"\n'
        'printf "%s|%s\\n" "${WAWI_MONGO_KONFIG:-}" "${WAWI_MONGO_PW:-}" >> "$ATTRAPPE_ENV"\n',
        encoding="utf-8", newline="\n")
    attrappe.chmod(0o755)
    argv, env = tmp_path / "argv.txt", tmp_path / "env.txt"

    lauf = _lauf(
        f'export PATH="{_msys(tmp_path)}:$PATH"; . "{ZUGANG.as_posix()}"; '
        'mongo_werkzeug mongodump --db business_central --archive; '
        "mongo_js \"zugang.getSiblingDB('x').stats()\"",
        {"MONGO_PASSWORD": PASSWORT, "MONGO_CONTAINER": "wawi_attrappe_gibt_es_nicht",
         "ATTRAPPE_ARGV": argv.as_posix(), "ATTRAPPE_ENV": env.as_posix()})
    assert lauf.returncode == 0, lauf.stderr

    argumente = argv.read_text(encoding="utf-8")
    assert "mongodump" in argumente and "mongosh" in argumente
    assert PASSWORT not in argumente, "das Passwort steht in den Argumenten von docker"
    assert "WAWI_MONGO_KONFIG" in argumente and "WAWI_MONGO_PW" in argumente

    umgebung = env.read_text(encoding="utf-8").splitlines()
    # Konfiguration mit verdoppeltem Apostroph (YAML), mongosh bekommt es roh.
    assert umgebung[0].startswith("password: '") and PASSWORT.replace("'", "''") in umgebung[0]
    assert umgebung[1].endswith("|" + PASSWORT)


# ---------------------------------------------------------------------------
# Echter Durchlauf gegen einen Wegwerf-Container
# ---------------------------------------------------------------------------

def _docker_mit_image():
    docker = shutil.which("docker")
    if not docker:
        pytest.skip("docker fehlt")
    try:
        bild = subprocess.run([docker, "image", "inspect", "mongo:8.0"],
                              capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pytest.skip("docker antwortet nicht")
    if bild.returncode != 0:
        pytest.skip("Image mongo:8.0 nicht vorhanden - wird nicht heruntergeladen")
    return docker


@pytest.fixture(scope="module")
def wegwerf_mongo():
    docker = _docker_mit_image()
    name = "wawi_test107_" + uuid.uuid4().hex[:8]
    start = subprocess.run(
        [docker, "run", "-d", "--rm", "--name", name,
         "-e", "MONGO_INITDB_ROOT_USERNAME=admin",
         "-e", "MONGO_INITDB_ROOT_PASSWORD", "mongo:8.0"],
        env={**os.environ, "MONGO_INITDB_ROOT_PASSWORD": PASSWORT},
        capture_output=True, text=True, timeout=60)
    if start.returncode != 0:
        pytest.skip(f"Container startet nicht: {start.stderr[-300:]}")
    try:
        umgebung = {"MONGO_PASSWORD": PASSWORT, "MONGO_CONTAINER": name}
        frist = time.monotonic() + MONGO_WARTEZEIT
        while _lauf(f'. "{ZUGANG.as_posix()}"; mongo_js "zugang.runCommand({{ping: 1}}).ok"',
                    umgebung).stdout.strip() != "1":
            if time.monotonic() > frist:
                pytest.fail(mongo_nicht_bereit(docker, name))
            time.sleep(1)
        yield name, umgebung
    finally:
        subprocess.run([docker, "rm", "-f", name], capture_output=True, timeout=60)


def test_sichern_und_zurueckspielen_klappen_ohne_argument(wegwerf_mongo, tmp_path):
    name, umgebung = wegwerf_mongo
    archiv = tmp_path / "db.archive.gz"
    z = f'. "{ZUGANG.as_posix()}"; '

    lauf = _lauf(z + "mongo_js \"zugang.getSiblingDB('quelle').belege.insertMany("
                 "[{n: 1}, {n: 2}]).insertedIds ? 'ok' : 'nein'\"", umgebung)
    assert lauf.stdout.strip() == "ok", lauf.stderr

    lauf = _lauf(z + f'mongo_werkzeug mongodump --db quelle --archive --gzip --quiet '
                 f'> "{archiv.as_posix()}"', umgebung)
    assert lauf.returncode == 0 and archiv.stat().st_size > 0, lauf.stderr

    lauf = _lauf(z + "mongo_werkzeug mongorestore --archive --gzip --drop --quiet "
                 "--nsFrom 'quelle.*' --nsTo 'ziel.*' "
                 f'< "{archiv.as_posix()}"', umgebung)
    assert lauf.returncode == 0, lauf.stderr

    lauf = _lauf(z + "mongo_js \"zugang.getSiblingDB('ziel').belege.countDocuments({})\"",
                 umgebung)
    assert lauf.stdout.strip() == "2", lauf.stdout + lauf.stderr


def test_ein_falsches_passwort_scheitert_laut(wegwerf_mongo, tmp_path):
    """Gegenprobe: der Zugang kommt wirklich aus der Konfiguration."""
    name, umgebung = wegwerf_mongo
    lauf = _lauf(f'. "{ZUGANG.as_posix()}"; mongo_werkzeug mongodump --db quelle '
                 f'--archive > "{(tmp_path / "x").as_posix()}"',
                 {**umgebung, "MONGO_PASSWORD": "falsch"})
    assert lauf.returncode != 0


def test_im_container_bleibt_keine_konfigurationsdatei(wegwerf_mongo):
    name, umgebung = wegwerf_mongo
    lauf = _lauf(f'. "{ZUGANG.as_posix()}"; mongo_werkzeug mongodump --db quelle --archive '
                 '> /dev/null; '
                 f'docker exec "{name}" sh -c "grep -rl password: /tmp 2>/dev/null; true"',
                 umgebung)
    assert lauf.returncode == 0, lauf.stderr
    assert lauf.stdout.strip() == "", f"liegen geblieben: {lauf.stdout}"


def _prozessliste_waehrend(name: str, umgebung: dict, aufruf: str) -> str:
    """Die Argumente aller Prozesse im Container, waehrend `aufruf` laeuft.

    `mongodump` wird dafuer angehalten: es schreibt in eine Pipe, die erst
    nach ein paar Sekunden gelesen wird. `mongosh` taugt als Probe nicht -
    es blendet ein Passwort in seiner eigenen Prozesszeile selbst aus;
    `mongodump` (Go) tut das nicht.
    """
    lauf = _lauf(
        f'. "{ZUGANG.as_posix()}"; '
        f'( {aufruf} 2>/dev/null | (sleep 6; cat > /dev/null) ) & '
        'sleep 3; '
        f"docker exec \"{name}\" sh -c 'cat /proc/[0-9]*/cmdline 2>/dev/null "
        "| tr \"\\000\" \" \"'; wait",
        umgebung, timeout=180)
    assert lauf.returncode == 0, lauf.stderr
    assert "mongodump" in lauf.stdout, "die Probe hat mongodump gar nicht erwischt"
    return lauf.stdout


@pytest.fixture(scope="module")
def viel_zu_sichern(wegwerf_mongo):
    """So viel, dass `mongodump` an der vollen Pipe haengen bleibt."""
    name, umgebung = wegwerf_mongo
    lauf = _lauf(f'. "{ZUGANG.as_posix()}"; mongo_js "const d = zugang.getSiblingDB(\'gross\'); '
                 "const t = 'x'.repeat(2000); for (let i = 0; i < 3000; i++) "
                 "d.b.insertOne({t: t}); d.b.countDocuments({})\"", umgebung)
    assert lauf.stdout.strip() == "3000", lauf.stderr
    return name, umgebung


def test_gegenprobe_der_alte_aufruf_zeigt_das_passwort(viel_zu_sichern):
    """Ohne diese Gegenprobe bewiese der naechste Test nichts."""
    name, umgebung = viel_zu_sichern
    liste = _prozessliste_waehrend(
        name, umgebung,
        f'docker exec -i "{name}" mongodump --username admin --password "$MONGO_PASSWORD" '
        "--authenticationDatabase admin --db gross --archive")
    assert PASSWORT in liste


def test_die_prozessliste_zeigt_das_passwort_nicht(viel_zu_sichern):
    name, umgebung = viel_zu_sichern
    liste = _prozessliste_waehrend(name, umgebung,
                                   "mongo_werkzeug mongodump --db gross --archive")
    assert PASSWORT not in liste


# ---------------------------------------------------------------------------
# Auch die Anleitungen (Nachtrag 2026-09-25): was dort steht, wird kopiert
# ---------------------------------------------------------------------------

#: Passwort als Argument in einem Befehl einer Anleitung: `--password …`,
#: `-p "$MONGO…"`, `-u admin -p geheim` oder in einer URI `…:$VAR@`.
_IN_DER_DOKU = re.compile(
    r"--password|-p\s+[\"']?\$\{?MONGO|-u\s+\S+\s+-p\s+\S|mongodb://[^\s'\"]*:\$\{?\w+\}?@")

#: Diese Dateien beschreiben Befunde und alte Staende, sie empfehlen nichts.
_NUR_BESCHREIBUNG = {"AUDIT.md", "CLAUDE.md", "AGENTS.md"}


def _codezeilen_der_anleitungen():
    for datei in sorted(WURZEL.rglob("*.md")):
        teile = datei.relative_to(WURZEL).parts
        if (datei.name in _NUR_BESCHREIBUNG or teile[0] in ("memory", "node_modules")
                or "node_modules" in teile or ".claude" in teile):
            continue
        im_block = False
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if zeile.lstrip().startswith("```"):
                im_block = not im_block
                continue
            if im_block and not zeile.lstrip().startswith("#"):
                yield datei.relative_to(WURZEL), nr, zeile


def test_sucher_der_doku_findet_die_alten_befehle():
    for alt in ('docker-compose exec mongodb mongosh -u admin -p "$MONGO_PASSWORD"',
                '  --uri="mongodb://admin:$MONGO_PASSWORD@localhost:27017/x?authSource=admin"',
                "  --username admin --password business_central_2024 `"):
        assert _IN_DER_DOKU.search(alt), alt
    assert not _IN_DER_DOKU.search("mkdir -p $BACKUP_DIR")
    assert not _IN_DER_DOKU.search("docker-compose exec mongodb mongosh -u admin --authenticationDatabase admin")


def test_keine_anleitung_empfiehlt_ein_passwort_als_argument():
    treffer = [f"{d}:{nr}: {z.strip()[:90]}" for d, nr, z in _codezeilen_der_anleitungen()
               if _IN_DER_DOKU.search(z)]
    assert not treffer, "Passwort als Argument in einer Anleitung:\n  " + "\n  ".join(treffer)
