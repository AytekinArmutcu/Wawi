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
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _node import api_client_laufen  # noqa: E402

WURZEL = Path(__file__).resolve().parents[2]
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


def test_token_verschwindet_aus_antwort_und_fehler():
    aus = api_client_laufen(_LAUF, TOKEN)

    assert aus["server_sah_token"] == f"Bearer {TOKEN}", "der Token muss weiter gesendet werden"
    assert aus["fehler_status"] == 500
    for feld in ("antwort_config", "fehler_json", "fehler_config"):
        assert TOKEN not in aus[feld], f"Token steht noch in {feld}"
    assert "[entfernt]" in aus["fehler_config"]


def test_kein_console_log_mit_stammdaten():
    quelle = (WURZEL / "frontend" / "src" / "components" / "SupplierDetailPage.js").read_text(encoding="utf-8")
    assert "console.log('Saving supplier" not in quelle
