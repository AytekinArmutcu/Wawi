"""
Sicherung von Datenbank und Uploads (AUDIT.md #37).

"Backup" war ein von Hand getipptes ``mongodump --gzip`` ins
Home-Verzeichnis: unverschluesselt, ohne Rotation, ohne Kopie ausserhalb des
Servers - und **ohne die Uploads**. Die Eingangsrechnungen und die
Frachtdokumente liegen in eigenen Volumes; ein Dump der Datenbank allein haette
nach einem Ausfall Belege wiederhergestellt, deren Dateien fehlen.

**Was diese Tests pruefen und was nicht.** Der eigentliche Ablauf lebt auf dem
Server: Docker-Daemon, systemd, ein Ziel ausserhalb. Hier laesst sich das nicht
nachstellen, und ein Test, der so tut als ob, waere schlimmer als keiner. Was
hier steht, sind die Zusagen, die man am Skript selbst festmachen kann:

* es ist syntaktisch gueltig und laesst sich ohne Argumente nicht ins Unglueck
  stuerzen,
* es sichert **beides** - Datenbank und beide Volumes,
* es verschluesselt, liest gegen, kopiert auswaerts und raeumt in dieser
  Reihenfolge auf,
* die Wiederherstellung tut ohne ausdruecklichen Schalter gar nichts.

Der vollstaendige Durchlauf - sichern, verschluesseln, entschluesseln,
zurueckspielen, Zahlen vergleichen - ist am 2026-09-09 einmal von Hand in einem
Linux-Container gegen eine Wegwerf-Datenbank gelaufen; das Ergebnis steht in
`memory/PRD.md`. Er gehoert nicht in die Testsuite: er braucht einen
Docker-Daemon und ein paar Minuten.
"""
import re
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
DEPLOY = WURZEL / "deploy"
BACKUP = DEPLOY / "backup.sh"
RESTORE = DEPLOY / "restore.sh"


def _quelle(pfad: Path) -> str:
    return pfad.read_text(encoding="utf-8")


def _codezeilen(pfad: Path) -> list:
    """Ohne Kommentare - die nennen die alte Fassung beim Namen."""
    return [z for z in _quelle(pfad).splitlines() if not z.lstrip().startswith("#")]


# ---------------------------------------------------------------------------
# Es gibt sie ueberhaupt
# ---------------------------------------------------------------------------

def test_beide_skripte_existieren():
    """Ein Backup ohne Wiederherstellung ist eine Datei, kein Backup."""
    assert BACKUP.is_file(), "deploy/backup.sh fehlt"
    assert RESTORE.is_file(), "deploy/restore.sh fehlt"


def test_beide_sind_ausfuehrbar():
    """Auf dem Server ruft der systemd-Timer sie direkt auf.

    Geprueft wird der **Git-Index**, nicht das Dateisystem: NTFS kennt kein
    Ausfuehrbar-Bit, und was auf dem Server ankommt, ist der Modus aus dem
    Repository (`100755`).
    """
    lauf = subprocess.run(
        ["git", "ls-files", "-s", "deploy/backup.sh", "deploy/restore.sh"],
        cwd=str(WURZEL), capture_output=True, text=True)
    assert lauf.returncode == 0, lauf.stderr
    zeilen = [z for z in lauf.stdout.splitlines() if z.strip()]
    assert len(zeilen) == 2, lauf.stdout
    for zeile in zeilen:
        assert zeile.startswith("100755"), f"nicht ausfuehrbar im Repository: {zeile}"


def test_die_skripte_bekommen_lf_zeilenenden():
    """Mit CRLF antwortet der Server mit `/usr/bin/env: 'bash
': No such
    file or directory` - nachts um 03:20 im Journal, wo niemand hinsieht."""
    lauf = subprocess.run(
        ["git", "check-attr", "eol", "deploy/backup.sh", "deploy/restore.sh",
         "deploy/wawi-backup.timer", "deploy/wawi-backup.service"],
        cwd=str(WURZEL), capture_output=True, text=True)
    assert lauf.returncode == 0, lauf.stderr
    for zeile in lauf.stdout.splitlines():
        assert zeile.strip().endswith(": lf"), zeile


def test_beide_sind_syntaktisch_gueltig():
    """`bash -n` faengt genau die Tippfehler, die man sonst erst nachts um
    drei im Journal findet."""
    for pfad in (BACKUP, RESTORE):
        lauf = subprocess.run(["bash", "-n", str(pfad)],
                              capture_output=True, text=True)
        assert lauf.returncode == 0, f"{pfad.name}: {lauf.stderr[-400:]}"


def test_beide_brechen_bei_einem_fehler_ab():
    """Ohne `set -e` liefe ein gescheiterter `mongodump` weiter und
    verschluesselte am Ende ein leeres Archiv."""
    for pfad in (BACKUP, RESTORE):
        assert "set -euo pipefail" in _quelle(pfad), pfad.name


# ---------------------------------------------------------------------------
# Die Sicherung deckt ab, was sie abdecken muss
# ---------------------------------------------------------------------------

def test_die_datenbank_wird_gesichert():
    assert "mongodump" in _quelle(BACKUP)


def test_die_uploads_werden_mitgesichert():
    """Der Kern des Befunds: die Volumes fehlten. Eine Wiederherstellung
    haette Belege erzeugt, deren Dateien weg sind."""
    quelle = _quelle(BACKUP)
    assert "BACKUP_VOLUMES" in quelle
    assert "docker volume inspect" in quelle, "es wird nicht geprueft, ob es das Volume gibt"
    assert "wawi_incoming_invoices" in quelle
    assert "wawi_freight_docs" in quelle


def test_die_vorgabe_nennt_beide_upload_volumes():
    """Sie stehen im `docker-compose.server.yml` und muessen hier dieselben
    Namen tragen."""
    compose = (WURZEL / "docker-compose.server.yml").read_text(encoding="utf-8")
    for volume in ("incoming_invoices", "freight_docs"):
        assert volume in compose, f"{volume} steht nicht mehr im Compose-File"
        assert volume in _quelle(BACKUP), f"{volume} wird nicht gesichert"


def test_die_sicherung_ist_verschluesselt():
    """Sie enthaelt Kundendaten, Rechnungen und die hinterlegten Dateien - und
    sie liegt am Ende auf fremdem Speicher."""
    quelle = _quelle(BACKUP)
    assert "--symmetric" in quelle
    assert "AES256" in quelle
    assert "--passphrase-file" in quelle


def test_die_passphrase_steht_nicht_bei_den_zugangsdaten():
    """In `server.env` steht auch das Datenbankpasswort. Wer beides hat, hat
    Sicherung und Schluessel in einem Griff."""
    beispiel = (DEPLOY / "server.env.example").read_text(encoding="utf-8")
    assert "BACKUP_PASSPHRASE_FILE=" in beispiel
    # Der Wert ist ein **Pfad**, nicht die Passphrase selbst.
    zeile = next(z for z in beispiel.splitlines() if z.startswith("BACKUP_PASSPHRASE_FILE="))
    assert zeile.split("=", 1)[1].startswith("/"), zeile


def test_die_rechte_der_passphrase_werden_geprueft():
    """Eine weltlesbare Passphrase ist keine."""
    quelle = _quelle(BACKUP)
    assert "stat -c" in quelle
    assert "600" in quelle and "400" in quelle


def test_die_sicherung_wird_gegengelesen():
    """Ohne diesen Schritt faellt eine kaputte Passphrase, ein volles
    Dateisystem oder ein abgebrochenes `gpg` erst am Tag des Ausfalls auf."""
    quelle = _quelle(BACKUP)
    assert "--decrypt" in quelle, "die frische Sicherung wird nie geoeffnet"
    assert "tar tzf" in quelle
    assert "im Archiv fehlt" in quelle


def test_aufgeraeumt_wird_erst_ganz_am_schluss():
    """Andersherum raeumte ein Lauf die alten Sicherungen weg und scheiterte
    danach an der neuen - und man haette gar keine mehr."""
    quelle = _quelle(BACKUP)
    pruefung = quelle.index("Sicherung gegenlesen")
    kopie = quelle.index("BACKUP_REMOTE")
    aufraeumen = quelle.index("-mtime")
    assert pruefung < aufraeumen, "es wird aufgeraeumt, bevor geprueft wurde"
    assert kopie < aufraeumen, "es wird aufgeraeumt, bevor kopiert wurde"


def test_ohne_ziel_ausserhalb_wird_gewarnt():
    """Eine Sicherung neben dem Original ueberlebt genau die Ausfaelle, die
    das Original auch ueberlebt haette."""
    quelle = _quelle(BACKUP)
    assert "WARNUNG" in quelle
    assert "nur" in quelle and "diesem Server" in quelle


def test_ein_probelauf_schreibt_nichts():
    quelle = _quelle(BACKUP)
    assert "--probelauf" in quelle
    # Der Probelauf steigt aus, bevor irgendetwas angelegt wird.
    probelauf = quelle.index('PROBELAUF" = 1')
    mkdir = quelle.index('mkdir -p "$BACKUP_DIR"')
    assert probelauf < mkdir


# ---------------------------------------------------------------------------
# Die Wiederherstellung
# ---------------------------------------------------------------------------

def test_ohne_ausdruecklichen_schalter_passiert_nichts():
    """Ein Wiederherstellen aus Versehen waere schlimmer als gar keines."""
    quelle = _quelle(RESTORE)
    assert "--probe" in quelle and "--ernstfall" in quelle and "--anschauen" in quelle
    assert "muss dabeistehen" in quelle


def test_der_ernstfall_verlangt_eine_eingabe():
    quelle = _quelle(RESTORE)
    assert "JA, WIEDERHERSTELLEN" in quelle


def test_die_probe_ruehrt_den_echten_bestand_nicht_an():
    """Der Lauf fuer den ruhigen Dienstagvormittag: eine eigene Datenbank,
    keine Volumes."""
    quelle = _quelle(RESTORE)
    probe = quelle.index('MODUS" = "probe"')
    ernstfall = quelle.index("Ernstfall\n")
    abschnitt = quelle[probe:ernstfall]
    assert "--nsFrom" in abschnitt and "--nsTo" in abschnitt, \
        "die Probe spielt in die echte Datenbank"
    assert "PROBE_DB" in abschnitt
    # Im Probe-Abschnitt darf kein Volume angefasst werden.
    assert "docker run" not in abschnitt, "die Probe fasst die Uploads an"


def test_der_ernstfall_haelt_das_backend_an():
    """Sonst schriebe die Anwendung waehrend der Wiederherstellung weiter und
    man haette am Ende zwei Staende vermischt."""
    quelle = _quelle(RESTORE)
    ernstfall = quelle.index("JA, WIEDERHERSTELLEN")
    abschnitt = quelle[ernstfall:]
    stop = abschnitt.index("stop backend")
    restore = abschnitt.index("mongorestore")
    assert stop < restore, "die Datenbank wird eingespielt, waehrend das Backend laeuft"
    assert "up -d backend" in abschnitt, "das Backend wird nie wieder gestartet"


def test_der_ernstfall_spielt_auch_die_uploads_ein():
    quelle = _quelle(RESTORE)
    assert "$volume.tar.gz" in quelle
    assert "rm -rf /ziel/*" in quelle, \
        "alte Dateien bleiben stehen, die es im Sicherungsstand nicht mehr gab"


# ---------------------------------------------------------------------------
# Wie beide die Einstellungen lesen
# ---------------------------------------------------------------------------

def test_die_env_datei_wird_gelesen_nicht_ausgefuehrt():
    """`server.env` ist eine Env-Datei fuer `docker compose --env-file` und
    enthaelt Zugangsdaten. Ein `. datei` haette daraus Shell-Code gemacht -
    ein Wert mit einem Leerzeichen waere als Befehl gelaufen."""
    for pfad in (BACKUP, RESTORE):
        code = _codezeilen(pfad)
        assert not any(re.search(r'^\s*(\.|source)\s+"\$UMGEBUNG"', z) for z in code), \
            f"{pfad.name} fuehrt die Env-Datei aus"
        assert any("einstellung()" in z for z in code), f"{pfad.name} hat keinen Leser"


def test_die_volume_liste_ist_kommagetrennt():
    """Eine Env-Datei kennt keine Listen. Ein Leerzeichen im Wert bricht
    `docker compose --env-file` und jeden Leser, der sie doch ausfuehrt."""
    beispiel = (DEPLOY / "server.env.example").read_text(encoding="utf-8")
    zeile = next(z for z in beispiel.splitlines() if z.startswith("BACKUP_VOLUMES="))
    assert "," in zeile and " " not in zeile.split("=", 1)[1], zeile
    for pfad in (BACKUP, RESTORE):
        assert "tr ',' ' '" in _quelle(pfad), f"{pfad.name} trennt nicht am Komma"


def test_kein_bind_mount_fuer_das_zwischenergebnis():
    """Ein `-v "$ARBEIT":/ziel` waere ein Pfad, den der Docker-Daemon sehen
    muss. Auf dem Server trifft das zu - aber es macht den Ablauf unpruefbar,
    sobald man ihn woanders nachstellt. Genau daran ist die erste Fassung in
    der Generalprobe gescheitert."""
    for pfad in (BACKUP, RESTORE):
        for zeile in _codezeilen(pfad):
            assert '-v "$ARBEIT"' not in zeile, f"{pfad.name}: {zeile.strip()}"


# ---------------------------------------------------------------------------
# Der Zeitplan
# ---------------------------------------------------------------------------

def test_es_gibt_einen_zeitplan():
    """Ein Skript, das niemand aufruft, sichert nichts."""
    assert (DEPLOY / "wawi-backup.service").is_file()
    assert (DEPLOY / "wawi-backup.timer").is_file()


def test_ein_verpasster_lauf_wird_nachgeholt():
    """Ohne `Persistent=true` faellt jede Nacht aus, in der der Server stand."""
    timer = (DEPLOY / "wawi-backup.timer").read_text(encoding="utf-8")
    assert "Persistent=true" in timer
    assert "OnCalendar=" in timer


def test_der_dienst_wiederholt_sich_nicht_selbst():
    """Ein Lauf, der sich so lange wiederholt, bis er klappt, verdeckt genau
    den Fehler, den man sehen muss."""
    zeilen = [z.strip() for z in (DEPLOY / "wawi-backup.service")
              .read_text(encoding="utf-8").splitlines()
              if not z.lstrip().startswith("#")]
    assert "Type=oneshot" in zeilen
    assert not any(z.startswith("Restart=") for z in zeilen), zeilen


def test_der_dienst_zeigt_auf_das_skript():
    dienst = (DEPLOY / "wawi-backup.service").read_text(encoding="utf-8")
    assert "backup.sh" in dienst
    assert "TimeoutStartSec" in dienst, "ohne Zeitgrenze haengt der Timer irgendwann"


# ---------------------------------------------------------------------------
# Die Anleitung
# ---------------------------------------------------------------------------

def test_die_anleitung_beschreibt_beide_haelften():
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    for stichwort in ("backup.sh", "restore.sh", "--probe", "--ernstfall",
                      "wawi-backup.timer", "BACKUP_REMOTE"):
        assert stichwort in anleitung, f"{stichwort} steht nicht in der Anleitung"


def test_die_anleitung_sagt_dass_die_passphrase_woanders_hin_gehoert():
    """Ohne sie ist jede Sicherung wertloses Rauschen - auch fuer den
    Betreiber."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    assert "zweiten Ort" in anleitung


def test_das_alte_manuelle_backup_steht_nicht_mehr_als_empfehlung_da():
    """Es sicherte die Uploads nicht mit.

    Geprueft wird ab Abschnitt 8 - Update, Befehle, Sicherung. Abschnitt 7
    darf weiter ein `mongodump` zeigen: dort geht es einmalig darum, den
    lokalen Demo-Stand auf den Server zu bringen, und die Anleitung sagt an
    derselben Stelle, dass die Uploads dabei **nicht** mitkommen. Das ist
    keine Sicherungsempfehlung.
    """
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    ab_update = anleitung[anleitung.index("## 8."):]

    in_block = False
    treffer = []
    for zeile in ab_update.splitlines():
        if zeile.startswith("```"):
            in_block = not in_block
            continue
        if in_block and "mongodump" in zeile:
            treffer.append(zeile.strip())
    assert not treffer, "die Anleitung zeigt weiter den Handbetrieb: " + "; ".join(treffer)


def test_der_demo_import_sagt_dass_die_uploads_fehlen():
    """Abschnitt 7 bleibt beim Handbetrieb - dann muss dort auch stehen, was
    dabei nicht mitkommt."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("## 7."):anleitung.index("## 8.")]
    assert "nicht" in abschnitt and "enthalten" in abschnitt
    assert "Eingangsrechnungen" in abschnitt


@pytest.mark.parametrize("schluessel", [
    "BACKUP_DIR", "BACKUP_KEEP_DAYS", "BACKUP_PASSPHRASE_FILE",
    "BACKUP_REMOTE", "BACKUP_VOLUMES",
    "BACKUP_MELDUNG_AN", "BACKUP_RESEND_API_KEY", "BACKUP_MELDUNG_VON",
])
def test_jede_einstellung_steht_in_der_vorlage(schluessel):
    """Wer den Server aufsetzt, arbeitet die Vorlage ab. Was dort fehlt,
    wird nicht gesetzt."""
    beispiel = (DEPLOY / "server.env.example").read_text(encoding="utf-8")
    assert f"{schluessel}=" in beispiel


# ---------------------------------------------------------------------------
# Die Verweise in die Anleitung
# ---------------------------------------------------------------------------
#
# Die Skripte und die Unit verweisen auf ein Kapitel der Anleitung - `backup.sh`
# sogar in der Fehlermeldung, die beim allerersten Einrichten erscheint
# ("Passphrase-Datei fehlt (siehe README-Server.md 10a)"). Genau dort stand bis
# 2026-09-10 eine 9, und Abschnitt 9 sind die "Nuetzlichen Befehle". Wer der
# Meldung folgte, landete im falschen Kapitel.
#
# Ein Verweis auf eine Kapitelnummer verrutscht, sobald jemand ein Kapitel
# einschiebt. Deshalb haelt ein Test dagegen, statt sich darauf zu verlassen,
# dass es auffaellt.

_VERWEIS = re.compile(r"(?:Abschnitt|README-Server\.md,?)\s+(\d+)([a-z]?)")


def _kapitel() -> dict:
    """``{"10": "Sicherung und Wiederherstellung", ...}`` aus der Anleitung."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    gefunden = {}
    for treffer in re.finditer(r"^#{2,3} (\d+)([a-z]?)\.\s+(.+)$", anleitung, re.M):
        gefunden[treffer.group(1) + treffer.group(2)] = treffer.group(3).strip()
    return gefunden


def _verweise():
    for datei in sorted(DEPLOY.iterdir()):
        if not datei.is_file() or datei.name == "README-Server.md":
            continue
        text = datei.read_text(encoding="utf-8", errors="replace")
        for treffer in _VERWEIS.finditer(text):
            yield datei.name, treffer.group(1) + treffer.group(2)


def test_jeder_verweis_zeigt_auf_ein_kapitel_das_es_gibt():
    kapitel = _kapitel()
    offen = [f"{datei}: Abschnitt {nummer}"
             for datei, nummer in _verweise() if nummer not in kapitel]
    assert not offen, ("Verweis auf ein Kapitel, das es in README-Server.md "
                       "nicht gibt:\n  " + "\n  ".join(offen))


def test_die_sicherung_verweist_auf_das_sicherungskapitel():
    """Ein existierendes Kapitel genuegt nicht - es muss das richtige sein.

    Die alte 9 gab es ja; sie hiess nur "Nuetzliche Befehle". Geprueft wird das
    **Oberkapitel**: ein Verweis auf 10a ist richtig, solange 10 die Sicherung
    ist.
    """
    kapitel = _kapitel()
    falsch = []
    for datei, nummer in _verweise():
        oben = re.match(r"\d+", nummer).group(0)
        titel = kapitel.get(oben, "")
        if "Sicherung" not in titel:
            falsch.append(f"{datei}: Abschnitt {nummer} liegt unter '{titel}'")
    assert not falsch, "\n  ".join(falsch)


def test_der_sucher_findet_ueberhaupt_etwas():
    """Absicherung gegen einen Sucher, der aus Versehen nichts mehr prueft."""
    assert "10" in _kapitel(), "Kapitel 10 nicht gefunden"
    assert len(list(_verweise())) >= 3, list(_verweise())


def test_die_unit_wird_nicht_blind_kopiert():
    """`systemd` kennt kein `~`, und ein absoluter Pfad im Repo stimmt immer
    nur fuer genau einen Server.

    Ein `cp deploy/wawi-backup.service /etc/systemd/system/` installiert
    deshalb eine Unit, die auf ein Verzeichnis zeigt, das es hier nicht gibt -
    und der Fehler faellt erst nachts um 03:20 im Journal auf. Die Anleitung
    setzt den echten Pfad ein.
    """
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10a."):anleitung.index("### 10b.")]
    assert "sed" in abschnitt and "$PWD" in abschnitt, \
        "die Anleitung setzt den Pfad der Unit nicht ein"
    assert "cp deploy/wawi-backup" not in abschnitt, \
        "die Unit wird wieder blind kopiert"


def test_ein_leeres_ziel_ausserhalb_ist_dokumentiert():
    """`BACKUP_REMOTE` darf zunaechst leer bleiben - dann muss aber dastehen,
    was damit fehlt und wie es nachkommt."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10a."):anleitung.index("### 10b.")]
    assert "leer bleiben" in abschnitt
    assert "Nachtragen" in abschnitt


def test_die_migration_der_nutzer_ids_steht_in_der_anleitung():
    """Sie ist die einzige offene Migration - fehlt sie in der Tabelle, laeuft
    sie nie (AUDIT.md #35)."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 8b."):anleitung.index("### 8c.")]
    assert "migrate_nutzer_ids" in abschnitt
    # Der Modulpfad im Container ist ein anderer als lokal.
    assert "scripts." in abschnitt and "backend.scripts." in abschnitt


# ---------------------------------------------------------------------------
# Datenbank und Treiber muessen zueinander passen
# ---------------------------------------------------------------------------
#
# `pymongo` 4.5 unterstuetzt MongoDB 8.0 nicht. Wer das Image hebt und den
# Treiber vergisst, faehrt eine Kombination, die der Hersteller nicht stuetzt -
# und merkt es nicht am Start, sondern irgendwann an einer Abfrage.

#: Mindest-`pymongo` je MongoDB-Hauptversion (Kompatibilitaetsmatrix des
#: Herstellers). Wer eine neuere Serverversion eintraegt, traegt sie hier ein.
TREIBER_MINDESTENS = {
    (7, 0): (4, 3),
    (8, 0): (4, 9),
    (8, 1): (4, 12),
}


def _mongo_version(pfad: Path) -> tuple:
    text = pfad.read_text(encoding="utf-8")
    treffer = re.search(r"^\s*image:\s*mongo:(\d+)\.(\d+)", text, re.M)
    assert treffer, f"kein mongo-Image in {pfad.name}"
    return int(treffer.group(1)), int(treffer.group(2))


def _pymongo_version() -> tuple:
    text = (WURZEL / "backend" / "requirements.txt").read_text(encoding="utf-8")
    treffer = re.search(r"^pymongo==(\d+)\.(\d+)", text, re.M)
    assert treffer, "pymongo steht nicht in requirements.txt"
    return int(treffer.group(1)), int(treffer.group(2))


@pytest.mark.parametrize("datei", ["docker-compose.server.yml", "docker-compose.yml"])
def test_der_treiber_passt_zur_datenbank(datei):
    server = _mongo_version(WURZEL / datei)
    assert server in TREIBER_MINDESTENS, (
        f"MongoDB {server[0]}.{server[1]} steht nicht in TREIBER_MINDESTENS - "
        "erst die Kompatibilitaetsmatrix nachsehen, dann eintragen")
    assert _pymongo_version() >= TREIBER_MINDESTENS[server], (
        f"MongoDB {server[0]}.{server[1]} braucht mindestens pymongo "
        f"{'.'.join(map(str, TREIBER_MINDESTENS[server]))}")


def test_beide_compose_dateien_fahren_dieselbe_datenbank():
    """Auf dem Server heisst der Klon `~/wawi`, damit tragen **beide**
    Compose-Dateien den Projektnamen `wawi` und teilen sich das Volume
    (CLAUDE.md 8).

    Liefe die eine auf 7.0 und die andere auf 8.0, hobe der 8.0-Start
    irgendwann die FCV an und die 7.0-Seite kaeme nicht mehr hoch - ein
    `Exited (62)`, das niemand mit dem Compose-File in Verbindung braechte.
    Lokal haengt es am Ordnernamen und trifft nicht zwingend zu; im Gleichschritt
    zu bleiben raeumt die ganze Fallklasse weg.
    """
    assert (_mongo_version(WURZEL / "docker-compose.server.yml")
            == _mongo_version(WURZEL / "docker-compose.yml"))


def test_der_weg_auf_8_0_steht_in_der_anleitung():
    """Der Bildwechsel allein migriert nichts - und ab der FCV gibt es kein
    Zurueck. Wer das nicht weiss, merkt es zum falschen Zeitpunkt."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 8d."):anleitung.index("## 9.")]
    for stichwort in ("featureCompatibilityVersion", "confirm: true",
                      "Sicherung", "Wrong mongod version"):
        assert stichwort in abschnitt, stichwort


def test_der_erste_admin_geht_nicht_ueber_die_api():
    """Seit AUDIT.md #1 verlangt `POST /auth/register` einen Admin-Token.

    Auf einer frischen Datenbank gibt es keinen - die Anleitung sagte trotzdem
    bis 2026-09-10, man solle sich per `curl` registrieren. Wer ihr folgte,
    kam beim allerersten Schritt nicht hinein.
    """
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("## 6."):anleitung.index("## 7.")]
    assert "create_admin" in abschnitt, "der einzige Weg hinein fehlt"
    assert "auth/register" not in abschnitt or "geht es nicht" in abschnitt, \
        "die Anleitung schickt wieder in die Registrierung"


def test_die_frische_installation_braucht_keinen_fcv_schritt():
    """Dort legt `mongo:8.0` das Verzeichnis selbst an und steht auf FCV 8.0."""
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 8d."):anleitung.index("## 9.")]
    assert "frisch aufgesetzten" in abschnitt


# ---------------------------------------------------------------------------
# Wer die Skripte laufen lassen darf
# ---------------------------------------------------------------------------
#
# Die Passphrase darf nur root lesen, `BACKUP_DIR` liegt unter `/var/backups`,
# und der Docker-Socket gehoert root. Ohne Pruefung starb der erste echte Lauf
# mit einem nackten "mkdir: cannot create directory ... Permission denied" -
# der Grund stand nirgends (2026-09-10, beim ersten Einrichten auf dem Server).

def test_der_echte_lauf_verlangt_root():
    quelle = _quelle(BACKUP)
    assert 'id -u' in quelle, "es wird nicht geprueft, wer laeuft"
    assert "sudo" in quelle, "die Meldung sagt nicht, wie es geht"


def test_der_probelauf_kommt_ohne_root_aus():
    """Er schreibt nichts. Wer nur sehen will, was passieren wuerde, soll
    dafuer nicht root sein muessen - und genau so hat der Betreiber ihn beim
    Einrichten benutzt."""
    quelle = _quelle(BACKUP)
    assert quelle.index('PROBELAUF" = 1') < quelle.index("id -u"), \
        "die Root-Pruefung steht vor dem Probelauf und sperrt ihn aus"


def test_geprueft_wird_bevor_geschrieben_wird():
    quelle = _quelle(BACKUP)
    assert quelle.index("id -u") < quelle.index('mkdir -p "$BACKUP_DIR"')


def test_das_zurueckspielen_verlangt_root_in_jedem_gang():
    """Schon `--anschauen` muss entschluesseln - einen Modus ohne Passphrase
    gibt es hier nicht."""
    quelle = _quelle(RESTORE)
    assert 'id -u' in quelle
    assert quelle.index("id -u") < quelle.index("gpg --batch")


@pytest.mark.parametrize("skript", ["backup.sh", "restore.sh"])
def test_eine_unlesbare_passphrase_wird_benannt(skript):
    """`-f` genuegt nicht: `/etc/wawi` ist durchsuchbar, die Datei selbst aber
    nur fuer root lesbar. Ohne diese Pruefung liefe es bis ins `gpg`."""
    assert '-r "$BACKUP_PASSPHRASE_FILE"' in _quelle(DEPLOY / skript)


def test_die_anleitung_nennt_sudo_beim_echten_lauf():
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10a."):anleitung.index("### 10b.")]
    assert "sudo ./deploy/backup.sh" in abschnitt


def test_ein_geschluckter_schalter_wird_erkannt():
    """`--datei --probe` ist kein Dateiname.

    Bleibt `$(ls …)` leer - etwa weil der Glob als normaler Benutzer nicht in
    das root-eigene `/var/backups/wawi` kam -, schluckte `--datei` still das
    nachfolgende `--probe` und meldete "--probe gibt es nicht". Der Grund lag
    zwei Schritte davor (2026-09-10 auf dem Server genau so passiert).
    """
    quelle = _quelle(RESTORE)
    stelle = quelle.index("--datei)")
    assert "--*" in quelle[stelle:stelle + 400], "ein Schalter als Wert faellt nicht auf"


def test_die_anleitung_baut_den_dateinamen_nicht_aus_einem_glob():
    """Ein `$(ls …)` im Aufruf laeuft in genau diese Falle.

    Geprueft werden nur die **Befehlsbloecke**: der Fliesstext daneben nennt
    den Fehlgriff absichtlich beim Namen, damit klar ist, warum es den
    Zwischenschritt gibt.
    """
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10c."):anleitung.index("### 10d.")]
    assert "sudo ls -t" in abschnitt, "es fehlt der Weg, die Sicherungen zu finden"
    bloecke = re.findall("```bash" + chr(10) + "(.*?)```", abschnitt, re.S)
    assert bloecke, "keine Befehlsbloecke gefunden"
    for block in bloecke:
        assert "$(ls" not in block, "der Glob steht wieder im Aufruf: " + block.strip()[:80]
