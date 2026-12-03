"""
Kopie der Sicherung nach Google Drive (2026-11-24).

Zwei Haelften: `deploy/drive-kopie.sh` auf dem Server und
`deploy/drive-empfang.gs` in Google Apps Script. Das Google-Skript laeuft hier
**echt** in Node, die Google-Dienste (Drive, Utilities, Properties, Lock) sind
nachgebaut; `curl` ist eine Attrappe, die den Rumpf genau daran weiterreicht.
Nicht pruefbar ist hier Google selbst (Bereitstellung, Anmeldung, Grenzen).
"""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
DEPLOY = WURZEL / "deploy"
KOPIE = DEPLOY / "drive-kopie.sh"
EMPFANG = DEPLOY / "drive-empfang.gs"
KENNWORT = "k" * 64
NAME = "wawi-2026-11-25-0320.tar.gz.gpg"

# Die Google-Dienste, soweit das Skript sie benutzt. Der Stand der Ablage kommt
# als JSON herein und geht als JSON hinaus; Bytes sind wie bei Google signiert.
_GOOGLE = r"""
const fs = require('fs'), vm = require('vm'), crypto = require('crypto');
const ein = JSON.parse(fs.readFileSync(0, 'utf8'));
const TAG = 24 * 3600 * 1000;
const signiert = (b) => Array.from(b, (x) => (x > 127 ? x - 256 : x));
const dateien = ein.dateien.map((d) => ({ ...d, weg: false }));
const huelle = (d) => ({ getName: () => d.name, getDateCreated: () => new Date(Date.now() - d.alter * TAG),
  setTrashed: (w) => { if (ein.aufraeumenKaputt) throw new Error('Drive'); d.weg = w; },
  getBlob: () => ({ getBytes: () => signiert(Buffer.from(d.inhalt, 'base64')) }) });
const lauf = (l) => { let i = 0; return { hasNext: () => i < l.length, next: () => huelle(l[i++]) }; };
const da = () => dateien.filter((d) => !d.weg);
const ordner = { getFiles: () => lauf(da()), getFilesByName: (n) => lauf(da().filter((d) => d.name === n)),
  createFile: (b) => { dateien.push({ name: b.name, alter: 0, inhalt: Buffer.from(b.bytes).toString('base64'), weg: false }); } };
const ctx = {
  PropertiesService: { getScriptProperties: () => ({ getProperty: (k) => ein.eigenschaften[k] || null }) },
  DriveApp: { getFolderById: () => ordner }, Logger: { log() {} },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
  Utilities: { DigestAlgorithm: { SHA_256: 1 }, base64Decode: (t) => signiert(Buffer.from(t, 'base64')),
    newBlob: (bytes, typ, name) => ({ bytes, name }),
    computeDigest: (a, b) => signiert(crypto.createHash('sha256').update(Buffer.from(b)).digest()) },
  ContentService: { MimeType: { JSON: 1 }, createTextOutput: (t) => ({ t, setMimeType() { return this; } }) },
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(ein.skript, 'utf8'), ctx);
const aus = ctx.doPost({ postData: { contents: ein.rumpf } });
process.stdout.write(JSON.stringify({ antwort: JSON.parse(aus.t), dateien }));
"""


def _google(rumpf, dateien=(), **weiteres):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js fehlt")
    ein = {"skript": str(EMPFANG), "rumpf": rumpf if isinstance(rumpf, str) else json.dumps(rumpf),
           "dateien": list(dateien),
           "eigenschaften": {"KENNWORT": KENNWORT, "ORDNER_ID": "o"}, **weiteres}
    lauf = subprocess.run([node, "-e", _GOOGLE], input=json.dumps(ein), capture_output=True,
                          text=True, encoding="utf-8", timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout)


def _paket(inhalt=b"\x00\xffsicherung", **anders):
    return {"kennwort": KENNWORT, "name": NAME, "sha256": hashlib.sha256(inhalt).hexdigest(),
            "daten": base64.b64encode(inhalt).decode(), **anders}


def _alt(tage, nummer=0, inhalt=b"alt"):
    return {"name": f"wawi-2026-01-{nummer % 28 + 1:02d}-{nummer:04d}.tar.gz.gpg", "alter": tage,
            "inhalt": base64.b64encode(inhalt).decode()}


# ---------------------------------------------------------------------------
# Google-Seite
# ---------------------------------------------------------------------------

def test_angenommen_wird_unveraendert():
    aus = _google(_paket())
    assert aus["antwort"]["ok"] is True, aus
    assert aus["antwort"]["sha256"] == hashlib.sha256(b"\x00\xffsicherung").hexdigest()
    assert [d["name"] for d in aus["dateien"]] == [NAME]
    assert base64.b64decode(aus["dateien"][0]["inhalt"]) == b"\x00\xffsicherung"


@pytest.mark.parametrize("anders,grund", [
    ({"kennwort": "falsch"}, "Kennwort"), ({"kennwort": ""}, "Kennwort"),
    ({"kennwort": None}, "Kennwort"), ({"kennwort": {"$ne": 1}}, "Kennwort"),
    ({"name": "../x.gpg"}, "Dateiname"), ({"name": "rechnung.pdf"}, "Dateiname"),
    ({"sha256": "0" * 64}, "Pruefsumme"), ({"daten": ""}, "Pruefsumme"),
])
def test_abgelehnt_und_nichts_abgelegt(anders, grund):
    aus = _google(_paket(**anders))
    assert aus["antwort"]["ok"] is False and grund in aus["antwort"]["fehler"]
    assert aus["dateien"] == []


def test_ohne_eingerichtetes_kennwort_geht_nichts():
    """Sonst waere ein leeres Kennwort das richtige."""
    aus = _google(_paket(kennwort=""), eigenschaften={"ORDNER_ID": "o"})
    assert aus["antwort"]["ok"] is False and aus["dateien"] == []


def test_kein_json_ist_kein_absturz():
    assert _google("kein json")["antwort"]["ok"] is False


def test_zu_gross_wird_vor_dem_dekodieren_abgelehnt():
    aus = _google(_paket(daten="A" * (41 * 1024 * 1024)))
    assert "zu gross" in aus["antwort"]["fehler"]


def test_ein_wiederholter_upload_legt_keine_zweite_datei_an():
    vorhanden = {"name": NAME, "alter": 0, "inhalt": base64.b64encode(b"\x00\xffsicherung").decode()}
    aus = _google(_paket(), [vorhanden])
    assert aus["antwort"]["ok"] is True and len(aus["dateien"]) == 1


def test_eine_vorhandene_sicherung_wird_nie_ueberschrieben():
    """Wer das Kennwort hat, darf alte Kopien nicht ersetzen koennen."""
    vorhanden = {"name": NAME, "alter": 5, "inhalt": base64.b64encode(b"original").decode()}
    aus = _google(_paket(b"gefaelscht"), [vorhanden])
    assert aus["antwort"]["ok"] is False
    assert [base64.b64decode(d["inhalt"]) for d in aus["dateien"]] == [b"original"]


def test_zu_viele_uploads_am_tag():
    aus = _google(_paket(), [_alt(0.1, i) for i in range(6)])
    assert "zu viele" in aus["antwort"]["fehler"] and len(aus["dateien"]) == 6


def test_aufgeraeumt_wird_nach_90_tagen():
    aus = _google(_paket(), [_alt(i, i) for i in range(1, 101)])
    weg = {d["alter"] for d in aus["dateien"] if d["weg"]}
    assert weg == set(range(91, 101)) | ({90} & weg), weg


def test_die_neuesten_14_bleiben_auch_wenn_sie_alt_sind():
    """Nach Monaten ohne Lauf raeumte der erste neue sonst alles weg."""
    aus = _google(_paket(), [_alt(200 + i, i) for i in range(20)])
    assert sum(not d["weg"] for d in aus["dateien"]) == 14


def test_fremde_dateien_im_ordner_bleiben():
    fremd = {"name": "notiz.txt", "alter": 500, "inhalt": ""}
    aus = _google(_paket(), [fremd] + [_alt(200 + i, i) for i in range(20)])
    assert not aus["dateien"][0]["weg"]


def test_ein_fehler_beim_aufraeumen_macht_die_sicherung_nicht_ungueltig():
    aus = _google(_paket(), [_alt(200 + i, i) for i in range(20)], aufraeumenKaputt=True)
    assert aus["antwort"]["ok"] is True


def test_das_skript_gibt_nichts_heraus():
    """Kein Download und kein endgueltiges Loeschen ueber den Link."""
    quelle = EMPFANG.read_text(encoding="utf-8")
    assert "doGet" in quelle and "nur POST" in quelle
    for verboten in ("setContent", "removeFile", "getDownloadUrl", "setSharing", "Drive.Files.remove"):
        assert verboten not in quelle, verboten


# ---------------------------------------------------------------------------
# Server-Seite
# ---------------------------------------------------------------------------

def _msys(pfad: Path) -> str:
    text = pfad.as_posix()
    return "/" + text[0].lower() + text[2:] if re.match(r"^[A-Za-z]:/", text) else text


def _kopie(tmp_path, antwort=None, status="200", kennwort=KENNWORT,
           adresse="https://script.google.com/macros/s/ABCgeheim/exec", inhalt=b"\x00\xffsicherung"):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("bash fehlt")
    datei = tmp_path / NAME
    datei.write_bytes(inhalt)
    umgebung = tmp_path / "server.env"
    umgebung.write_text(f"BACKUP_DRIVE_URL={adresse}\nBACKUP_DRIVE_KENNWORT={kennwort}\n",
                        encoding="utf-8", newline="\n")
    if antwort is None:
        antwort = {"ok": True, "sha256": hashlib.sha256(inhalt).hexdigest(), "anzahl": 7}
    (tmp_path / "antwort").write_text(antwort if isinstance(antwort, str)
                                      else json.dumps(antwort, separators=(",", ":")), encoding="utf-8")
    bin_, p = tmp_path / "bin", _msys(tmp_path)
    bin_.mkdir(exist_ok=True)
    (bin_ / "curl").write_text(f'''#!/usr/bin/env bash
echo "$*" > "{p}/argumente"
while [ $# -gt 0 ]; do
  case "$1" in
    --data-binary) cp "${{2#@}}" "{p}/rumpf.json" ;;
    --config) cp "$2" "{p}/ziel" ;;
    --output) cp "{p}/antwort" "$2" ;;
  esac
  shift
done
printf {status}
''', encoding="utf-8", newline="\n")
    (bin_ / "curl").chmod(0o755)
    return subprocess.run(
        [bash, "-c", f'export PATH="{_msys(bin_)}:$PATH"; bash "{_msys(KOPIE)}" "{_msys(datei)}"'],
        env={**os.environ, "BACKUP_ENV_FILE": _msys(umgebung), "MSYS_NO_PATHCONV": "1"},
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)


def test_was_der_server_schickt_nimmt_google_an(tmp_path):
    """Beide Haelften zusammen: derselbe Rumpf, das echte Google-Skript."""
    inhalt = os.urandom(200_000)
    lauf = _kopie(tmp_path, inhalt=inhalt)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert "7 dort" in lauf.stdout
    aus = _google((tmp_path / "rumpf.json").read_text(encoding="utf-8"))
    assert aus["antwort"]["ok"] is True, aus["antwort"]
    assert base64.b64decode(aus["dateien"][0]["inhalt"]) == inhalt


def test_link_und_kennwort_stehen_nicht_auf_der_kommandozeile(tmp_path):
    _kopie(tmp_path)
    argumente = (tmp_path / "argumente").read_text(encoding="utf-8")
    assert KENNWORT not in argumente and "ABCgeheim" not in argumente
    assert "ABCgeheim" in (tmp_path / "ziel").read_text(encoding="utf-8")


@pytest.mark.parametrize("antwort,status,meldung", [
    ({"ok": False, "fehler": "Kennwort falsch"}, "200", "Kennwort falsch"),
    ({"ok": True, "sha256": "0" * 64, "anzahl": 1}, "200", "fehlgeschlagen"),
    ("<html>accounts.google.com</html>", "200", "Anmeldung"),
    ("", "500", "HTTP 500"),
])
def test_ohne_bestaetigte_pruefsumme_ist_es_gescheitert(tmp_path, antwort, status, meldung):
    """Google antwortet auch auf Fehler mit 200 - der Status allein sagt nichts."""
    lauf = _kopie(tmp_path, antwort=antwort, status=status)
    assert lauf.returncode != 0 and meldung in lauf.stderr, lauf.stderr


@pytest.mark.parametrize("anders", [
    {"kennwort": ""}, {"kennwort": 'x","name":"y'},
    {"adresse": "https://boese.example/exec"},
    {"adresse": "http://script.google.com/macros/s/x/exec"},
    {"adresse": "https://drive.google.com/drive/folders/abc?usp=sharing"},
])
def test_falsche_einstellungen_fallen_vor_dem_senden_auf(tmp_path, anders):
    lauf = _kopie(tmp_path, **anders)
    assert lauf.returncode != 0
    assert not (tmp_path / "rumpf.json").exists()


def test_die_sicherung_ruft_die_kopie_vor_dem_aufraeumen():
    quelle = (DEPLOY / "backup.sh").read_text(encoding="utf-8")
    assert quelle.index("drive-kopie.sh") < quelle.index("-mtime")
    # Scheitert sie, scheitert der Lauf - sonst kaeme keine Meldung.
    assert "KOPIE_FEHLT" in quelle and "Kopie ausser Haus fehlgeschlagen" in quelle
    # Das Protokoll (und damit die Fehlermail) nennt den Link nicht.
    for zeile in quelle.splitlines():
        if "meldung" in zeile and "BACKUP_DRIVE_URL" in zeile:
            assert "${BACKUP_DRIVE_URL:+" in zeile, zeile


def test_vorlage_und_anleitung():
    vorlage = (DEPLOY / "server.env.example").read_text(encoding="utf-8").splitlines()
    assert "BACKUP_DRIVE_URL=" in vorlage and "BACKUP_DRIVE_KENNWORT=" in vorlage
    anleitung = (DEPLOY / "README-Server.md").read_text(encoding="utf-8")
    abschnitt = anleitung[anleitung.index("### 10f."):anleitung.index("## 11.")]
    for teil in ("drive-empfang.gs", "einrichten", "Jeder", "BACKUP_DRIVE_KENNWORT", "Passphrase"):
        assert teil in abschnitt, teil
    lauf = subprocess.run(["git", "ls-files", "-s", "deploy/drive-kopie.sh"], cwd=str(WURZEL),
                          capture_output=True, text=True)
    assert lauf.stdout.startswith("100755"), lauf.stdout
