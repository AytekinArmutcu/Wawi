"""
Der Bearer-Token steht nicht mehr in Fehlerobjekten des Frontends (AUDIT.md #114).

Rund 80 Stellen im Frontend schreiben Fehler per `console.error(err)` in die
Konsole. Ein axios-Fehler traegt in `config.headers.Authorization` den
vollstaendigen Anmelde-Token - wer die Konsole abfotografiert oder einen
Fehlerbericht mit Screenshot schickt, gibt ihn weiter. Dazu schrieb die
Lieferantenseite beim Speichern den ganzen Lieferanten samt
Ansprechpartnern per `console.log` aus.

Der Test laedt den **echten** `utils/apiClient.js` mit dem echten axios in
Node und schickt ihn gegen einen kleinen HTTP-Server. Braucht Node und die
`node_modules` des Frontends (im Hauptcheckout); fehlt beides, wird er
uebersprungen.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[2]
QUELLE = WURZEL / "frontend" / "src" / "utils" / "apiClient.js"
TOKEN = "eyJhbGciOiJIUzI1NiJ9.geheimer-inhalt.signatur"

_LAUF = r"""
import http from 'node:http';
const server = http.createServer((req, res) => {
  const gesehen = req.headers['authorization'] || '';
  res.writeHead(req.url.includes('kaputt') ? 500 : 200, {'Content-Type': 'application/json'});
  res.end(JSON.stringify({gesehen}));
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const port = server.address().port;
process.env.REACT_APP_BACKEND_URL = `http://127.0.0.1:${port}`;
const speicher = {token: process.argv[2]};
globalThis.localStorage = {getItem: (k) => speicher[k] ?? null, removeItem: (k) => { delete speicher[k]; }};
globalThis.window = {location: {search: '', replace() {}}, dispatchEvent() {}, CustomEvent: class {}};
const {default: apiClient} = await import('./apiClient.mjs');
const aus = {};
const ok = await apiClient.get('/gut');
aus.server_sah_token = ok.data.gesehen;
aus.antwort_config = JSON.stringify(ok.config.headers);
try { await apiClient.get('/kaputt'); } catch (err) {
  aus.fehler_status = err.response.status;
  aus.fehler_json = JSON.stringify(err.toJSON());
  aus.fehler_config = JSON.stringify(err.config.headers);
}
server.close();
console.log(JSON.stringify(aus));
"""


def _node_modules():
    for kandidat in [WURZEL / "frontend" / "node_modules", *(
            p / "frontend" / "node_modules" for p in WURZEL.parents)]:
        if (kandidat / "axios" / "package.json").exists():
            return kandidat
    return None


def test_token_verschwindet_aus_antwort_und_fehler():
    node, module = shutil.which("node"), _node_modules()
    if not node or not module:
        pytest.skip("Node.js oder frontend/node_modules fehlt")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "apiClient.mjs").write_text(QUELLE.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp / "lauf.mjs").write_text(_LAUF, encoding="utf-8")
        (tmp / "package.json").write_text('{"type": "module"}', encoding="utf-8")
        verweis = tmp / "node_modules"
        try:
            os.symlink(module, verweis, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            subprocess.run(["cmd", "/c", "mklink", "/J", str(verweis), str(module)],
                           check=True, capture_output=True)
        try:
            lauf = subprocess.run([node, str(tmp / "lauf.mjs"), TOKEN], cwd=tmp,
                                  capture_output=True, text=True, timeout=60)
        finally:
            # Nur den Verweis loesen, nie die node_modules dahinter anfassen.
            if os.name == "nt" and verweis.exists():
                os.rmdir(verweis)
            elif verweis.is_symlink():
                verweis.unlink()
    assert lauf.returncode == 0, lauf.stderr[-2000:]
    aus = json.loads(lauf.stdout.strip().splitlines()[-1])

    assert aus["server_sah_token"] == f"Bearer {TOKEN}", "der Token muss weiter gesendet werden"
    assert aus["fehler_status"] == 500
    for feld in ("antwort_config", "fehler_json", "fehler_config"):
        assert TOKEN not in aus[feld], f"Token steht noch in {feld}"
    assert "[entfernt]" in aus["fehler_config"]


def test_kein_console_log_mit_stammdaten():
    quelle = (WURZEL / "frontend" / "src" / "components" / "SupplierDetailPage.js").read_text(encoding="utf-8")
    assert "console.log('Saving supplier" not in quelle
