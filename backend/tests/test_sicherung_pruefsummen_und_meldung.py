"""
Sicherung nachgebessert (2026-11-24).

Anlass war eine Wiederherstellungsprobe auf dem Server:

* Im Manifest stand ``git_commit=unbekannt``: der Lauf gehoert root, der Klon
  nicht, und Git verweigert dann die Auskunft.
* Die Pruefsummen standen im Manifest, verglichen hat sie niemand.
* Eine gelungene Probe sagte ueber die Uploads nichts aus.
* ``server.env`` und die Gast-Sites lagen in keiner Sicherung - auf einem
  neuen Server waere damit nichts hochgekommen.
* Ein gescheiterter Lauf stand nur im Journal.

Gefahren werden die **echten** Skripte; ``id`` (das Skript verlangt root),
``curl`` und ``journalctl`` sind Attrappen. Den ganzen Kreislauf mit
``backup.sh`` deckt ein Handlauf im Linux-Container ab (Eintrag im Log).
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
DEPLOY = WURZEL / "deploy"
RESTORE = DEPLOY / "restore.sh"
MELDUNG = DEPLOY / "backup-meldung.sh"
VOLUMES = ("wawi_incoming_invoices", "wawi_freight_docs")


def _msys(pfad: Path) -> str:
    text = pfad.as_posix()
    if re.match(r"^[A-Za-z]:/", text):
        return "/" + text[0].lower() + text[2:]
    return text


def _bash(skript: str, umgebung: dict = None, timeout=90):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash fehlt")
    env = {**os.environ, **(umgebung or {}), "MSYS_NO_PATHCONV": "1"}
    return subprocess.run([bash, "-c", skript], env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _attrappe(ordner: Path, name: str, rumpf: str):
    ordner.mkdir(exist_ok=True)
    datei = ordner / name
    datei.write_text("#!/usr/bin/env bash\n" + rumpf, encoding="utf-8", newline="\n")
    datei.chmod(0o755)


# ---------------------------------------------------------------------------
# Wiederherstellung
# ---------------------------------------------------------------------------

class Sicherung:
    """Eine Sicherung im Format von `backup.sh`, ohne Datenbank dahinter."""

    def __init__(self, ordner: Path):
        self.ordner = ordner
        self.inhalt = ordner / "inhalt"
        self.datei = ordner / "wawi-test.tar.gz.gpg"
        self.passphrase = ordner / "backup.passphrase"
        self.gnupg = ordner / "gnupg"
        self.gnupg.mkdir()
        self.passphrase.write_text("nur-fuer-den-test\n", encoding="utf-8")
        _attrappe(ordner / "bin", "id", "echo 0\n")
        quelle = ordner / "einstellungen"
        (quelle / "sites").mkdir(parents=True)
        (quelle / "server.env").write_text("MONGO_PASSWORD=x\n", encoding="utf-8", newline="\n")
        (quelle / "sites" / "gast.caddy").write_text("gast\n", encoding="utf-8", newline="\n")
        self.inhalt.mkdir()
        self._tar("einstellungen.tar.gz", quelle)
        (self.inhalt / "mongodb.archive.gz").write_bytes(b"archiv")
        for volume in VOLUMES:
            self._tar(f"{volume}.tar.gz", quelle)
        self.manifest()

    def _tar(self, name, quelle):
        lauf = _bash(f'tar czf "{_msys(self.inhalt / name)}" -C "{_msys(quelle)}" .')
        assert lauf.returncode == 0, lauf.stderr

    def manifest(self, summen=True):
        befehl = "sha256sum ./*.gz" if summen else "true"
        lauf = _bash(f'cd "{_msys(self.inhalt)}" && {{ echo host=test; echo ---; {befehl}; }} > MANIFEST.txt')
        assert lauf.returncode == 0, lauf.stderr

    def starte(self, *schalter, env_datei: Path = None):
        packen = _bash(
            f'cd "{_msys(self.inhalt)}" && tar czf - . | gpg --batch --quiet --yes --symmetric '
            f'--pinentry-mode loopback --passphrase-file "{_msys(self.passphrase)}" '
            f'-o "{_msys(self.datei)}"', {"GNUPGHOME": _msys(self.gnupg)})
        # Nur das gpg von Git Bash (Windows) ist eine Ausrede - auf Linux, also
        # in der CI und auf dem Server, muss es gehen.
        if packen.returncode != 0 and os.name == "nt":
            pytest.skip(f"gpg nicht nutzbar: {packen.stderr[-200:]}")
        assert packen.returncode == 0, packen.stderr
        return _bash(
            f'export PATH="{_msys(self.ordner / "bin")}:$PATH"; '
            f'bash "{_msys(RESTORE)}" --datei "{_msys(self.datei)}" ' + " ".join(schalter),
            {"GNUPGHOME": _msys(self.gnupg),
             "BACKUP_PASSPHRASE_FILE": _msys(self.passphrase),
             "BACKUP_ENV_FILE": _msys(env_datei or self.ordner / "gibt-es-nicht.env")})

    def env(self) -> Path:
        datei = self.ordner / "server.env"
        datei.write_text(f"MONGO_PASSWORD=x\nBACKUP_PASSPHRASE_FILE={_msys(self.passphrase)}\n",
                         encoding="utf-8", newline="\n")
        return datei


@pytest.fixture
def sicherung(tmp_path):
    if not shutil.which("gpg") and _bash("command -v gpg").returncode != 0:
        pytest.skip("gpg fehlt")
    return Sicherung(tmp_path)


def test_unversehrte_sicherung_wird_bestaetigt(sicherung):
    lauf = sicherung.starte("--anschauen", env_datei=sicherung.env())
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "Pruefsummen stimmen (4 Teile)" in lauf.stdout


@pytest.mark.parametrize("gang", ["--anschauen", "--probe", "--ernstfall"])
def test_ein_beschaedigter_teil_haelt_jeden_gang_an(sicherung, gang):
    with open(sicherung.inhalt / "wawi_freight_docs.tar.gz", "ab") as datei:
        datei.write(b"x")
    lauf = sicherung.starte(gang, env_datei=sicherung.env())
    assert lauf.returncode != 0
    assert "Pruefsummen stimmen nicht" in (lauf.stdout + lauf.stderr).replace("die Pruef", "Pruef")
    # Vor der Rueckfrage, also bevor irgendetwas ueberschrieben ist.
    assert "JA, WIEDERHERSTELLEN" not in lauf.stdout


def test_ein_teil_ohne_summe_faellt_auf(sicherung):
    (sicherung.inhalt / "fremd.gz").write_bytes(b"x")
    lauf = sicherung.starte("--anschauen", env_datei=sicherung.env())
    assert lauf.returncode != 0
    assert "fremd.gz steht nicht im Manifest" in lauf.stderr


def test_ohne_summen_wird_gewarnt(sicherung):
    sicherung.manifest(summen=False)
    lauf = sicherung.starte("--anschauen", env_datei=sicherung.env())
    assert lauf.returncode == 0, lauf.stderr
    assert "keine Pruefsummen" in lauf.stdout


def test_einstellungen_kommen_ohne_server_env_zurueck(sicherung):
    """Der leere Server: `server.env` gibt es dort noch nicht."""
    ziel = sicherung.ordner / "zurueck"
    lauf = sicherung.starte("--einstellungen", f'"{_msys(ziel)}"')
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert (ziel / "server.env").read_text(encoding="utf-8") == "MONGO_PASSWORD=x\n"
    assert (ziel / "sites" / "gast.caddy").is_file()


def test_einstellungen_ueberschreiben_nichts(sicherung):
    ziel = sicherung.ordner / "da"
    ziel.mkdir()
    lauf = sicherung.starte("--einstellungen", f'"{_msys(ziel)}"')
    assert lauf.returncode != 0
    assert "gibt es schon" in lauf.stderr
    assert not list(ziel.iterdir())


def test_die_anderen_gaenge_verlangen_weiter_eine_server_env(sicherung):
    lauf = sicherung.starte("--anschauen")
    assert lauf.returncode != 0 and "fehlt" in lauf.stderr


def test_die_probe_verlangt_die_uploads(sicherung):
    (sicherung.inhalt / "wawi_freight_docs.tar.gz").unlink()
    sicherung.manifest()
    lauf = sicherung.starte("--probe", env_datei=sicherung.env())
    assert lauf.returncode != 0
    assert "im Archiv fehlt wawi_freight_docs" in lauf.stderr
    assert "Uploads wawi_incoming_invoices: 2 Datei(en)" in lauf.stdout


# ---------------------------------------------------------------------------
# backup.sh
# ---------------------------------------------------------------------------

def _backup() -> str:
    return (DEPLOY / "backup.sh").read_text(encoding="utf-8")


def test_der_programmstand_wird_auch_als_root_gelesen():
    assert 'git -c safe.directory="$WURZEL"' in _backup()


def test_die_einstellungen_sind_teil_der_sicherung():
    quelle = _backup()
    assert 'cp "$UMGEBUNG"' in quelle and "deploy/sites" in quelle
    # Vor dem Manifest, sonst fehlte ihre Pruefsumme.
    assert quelle.index("einstellungen.tar.gz") < quelle.index("sha256sum")
    assert 'grep -q "einstellungen.tar.gz"' in quelle, "wird nicht gegengelesen"


def test_die_passphrase_geht_nicht_mit():
    """Sonst laege der Schluessel in der Kiste, die er verschliesst."""
    for zeile in _backup().splitlines():
        if re.match(r"\s*(cp|find|tar)\b", zeile):
            assert "PASSPHRASE" not in zeile and "/etc/wawi" not in zeile, zeile


# ---------------------------------------------------------------------------
# Meldung
# ---------------------------------------------------------------------------

def _meldung(tmp_path, einstellungen: str, *schalter, status="200"):
    umgebung = tmp_path / "server.env"
    umgebung.write_text(einstellungen, encoding="utf-8", newline="\n")
    bin_ = tmp_path / "bin"
    log = _msys(tmp_path)
    _attrappe(bin_, "curl", f'''echo "$*" > "{log}/argumente"
while [ $# -gt 0 ]; do
  case "$1" in
    --data-binary) cp "${{2#@}}" "{log}/rumpf.json" ;;
    --config) cp "$2" "{log}/kopf" ;;
    --output) echo antwort > "$2" ;;
  esac
  shift
done
printf {status}
''')
    (tmp_path / "journal").write_text('FEHLER: "dump" \\ kaputt\tTab\nzweite Zeile\n',
                                      encoding="utf-8", newline="\n")
    _attrappe(bin_, "journalctl", f'cat "{log}/journal"\n')
    return _bash(f'export PATH="{_msys(bin_)}:$PATH"; bash "{_msys(MELDUNG)}" ' + " ".join(schalter),
                 {"BACKUP_ENV_FILE": _msys(umgebung)})


VOLL = ("BACKUP_MELDUNG_AN=betrieb@example.com\nRESEND_API_KEY=\n"
        "BACKUP_RESEND_API_KEY=re_GEHEIM\nBACKUP_MELDUNG_VON=Wawi <wawi@example.com>\n")


def test_die_meldung_nennt_das_protokoll(tmp_path):
    lauf = _meldung(tmp_path, VOLL)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    rumpf = json.loads((tmp_path / "rumpf.json").read_text(encoding="utf-8"))
    assert rumpf["to"] == ["betrieb@example.com"]
    assert rumpf["from"] == "Wawi <wawi@example.com>"
    assert "FEHLGESCHLAGEN" in rumpf["subject"]
    assert 'FEHLER: "dump" \\ kaputt Tab\nzweite Zeile' in rumpf["text"]


def test_der_schluessel_steht_nicht_auf_der_kommandozeile(tmp_path):
    _meldung(tmp_path, VOLL)
    assert "GEHEIM" not in (tmp_path / "argumente").read_text(encoding="utf-8")
    assert "Bearer re_GEHEIM" in (tmp_path / "kopf").read_text(encoding="utf-8")


def test_ohne_eigenen_schluessel_gilt_der_der_anwendung(tmp_path):
    _meldung(tmp_path, "BACKUP_MELDUNG_AN=a@example.com\nRESEND_API_KEY=re_APP\n"
                       "SENDER_EMAIL=app@example.com\n", "--test")
    assert "re_APP" in (tmp_path / "kopf").read_text(encoding="utf-8")
    rumpf = json.loads((tmp_path / "rumpf.json").read_text(encoding="utf-8"))
    assert rumpf["from"] == "app@example.com" and "Testmail" in rumpf["subject"]


@pytest.mark.parametrize("fehlt", ["BACKUP_MELDUNG_AN", "BACKUP_RESEND_API_KEY", "BACKUP_MELDUNG_VON"])
def test_eine_fehlende_angabe_wird_benannt(tmp_path, fehlt):
    """Eine Meldung, die still nicht ankommt, ist schlimmer als keine."""
    zeilen = [z for z in VOLL.splitlines() if not z.startswith(fehlt + "=")]
    lauf = _meldung(tmp_path, "\n".join(zeilen) + "\n")
    assert lauf.returncode != 0 and fehlt in lauf.stderr
    assert not (tmp_path / "rumpf.json").exists()


def test_eine_abgelehnte_mail_ist_ein_fehler(tmp_path):
    lauf = _meldung(tmp_path, VOLL, status="403")
    assert lauf.returncode != 0 and "HTTP 403" in lauf.stderr


def test_der_dienst_ruft_die_meldung():
    dienst = (DEPLOY / "wawi-backup.service").read_text(encoding="utf-8")
    assert "\nOnFailure=wawi-backup-meldung.service\n" in dienst
    einheit = (DEPLOY / "wawi-backup-meldung.service").read_text(encoding="utf-8")
    assert "deploy/backup-meldung.sh" in einheit
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10a."):anleitung.index("### 10b.")]
    assert "wawi-backup-meldung.service" in abschnitt, "die Einheit wird nicht installiert"
    assert "backup-meldung.sh --test" in abschnitt


def test_das_skript_ist_im_repository_ausfuehrbar():
    lauf = subprocess.run(["git", "ls-files", "-s", "deploy/backup-meldung.sh"],
                          cwd=str(WURZEL), capture_output=True, text=True)
    assert lauf.stdout.startswith("100755"), lauf.stdout + lauf.stderr


def test_keine_echte_adresse_im_repository():
    """Empfaenger und Schluessel gehoeren in `server.env`."""
    for zeile in (DEPLOY / "server.env.example").read_text(encoding="utf-8").splitlines():
        if zeile.startswith(("BACKUP_MELDUNG", "BACKUP_RESEND")):
            assert zeile.endswith("="), zeile


def test_der_leere_server_ist_beschrieben():
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10e."):anleitung.index("## 11.")]
    for schritt in ("--einstellungen", "mongo-app-nutzer.sh", "--ernstfall",
                    "backup.passphrase", "wawi-backup.timer"):
        assert schritt in abschnitt, schritt
    assert abschnitt.index("--einstellungen") < abschnitt.index("mongo-app-nutzer.sh") \
        < abschnitt.index("--ernstfall")
