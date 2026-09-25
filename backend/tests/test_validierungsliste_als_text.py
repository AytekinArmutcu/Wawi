"""
Eine Validierungsliste kommt im Frontend als lesbarer Text an.

Eine Modellpruefung (Pydantic) antwortet mit 422 und `detail` als **Liste**
von Objekten (`[{loc, msg, type, ...}]`). Rund 90 Stellen im Frontend geben
`err.response?.data?.detail` direkt als `description` an den Toast; bei einer
Liste scheiterte das Rendern ("Objects are not valid as a React child") oder
zeigte Unsinn. Sechs Stellen wandelten die Liste selbst um, jede ein wenig
anders.

Seit 2026-09-25 macht das der Antwort-Interceptor in `utils/apiClient.js`,
und die Originalliste bleibt als `detail_liste` daneben stehen.

Der Test laedt den **echten** `apiClient.js` mit dem echten axios in Node und
schickt ihn gegen einen kleinen HTTP-Server (Muster:
`test_token_nicht_in_der_konsole.py`). Fehlt Node oder `node_modules`, wird
er uebersprungen.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _node import FRONTEND_SRC, api_client_laufen  # noqa: E402

# So sieht ein 422 von FastAPI aus: ein eigener Validator (mit dem Praefix
# "Value error, ") und ein Typfehler (ohne).
LISTE = [
    {"type": "value_error", "loc": ["body", "logo_base64"],
     "msg": "Value error, Das Logo ist keine PNG-, JPEG- oder WebP-Datei",
     "input": "...", "ctx": {"error": {}}},
    {"type": "string_type", "loc": ["body", "items", 0, "color_count"],
     "msg": "Input should be a valid string", "input": 4},
]
E_RECHNUNG = {"message": "E-Rechnung kann nicht erzeugt werden",
              "errors": ["Kunde ohne Land"]}

_LAUF = r"""
import http from 'node:http';
const antworten = {
  '/liste': [422, {detail: %LISTE%}],
  '/text': [400, {detail: 'Angebot ist bereits freigegeben'}],
  '/objekt': [422, {detail: %E_RECHNUNG%}],
  '/ohne-detail': [500, {fehler: 'kaputt'}],
  '/gut': [200, {detail: ['bleibt', 'wie', 'es', 'ist']}],
};
const server = http.createServer((req, res) => {
  // `apiClient` haengt `/api` an die Basisadresse.
  const [status, body] = antworten[req.url.slice('/api'.length)];
  res.writeHead(status, {'Content-Type': 'application/json'});
  res.end(JSON.stringify(body));
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
process.env.REACT_APP_BACKEND_URL = `http://127.0.0.1:${server.address().port}`;
globalThis.localStorage = {getItem: () => null, removeItem() {}};
globalThis.window = {location: {search: '', replace() {}}, dispatchEvent() {}, CustomEvent: class {}};
const {default: apiClient, validierungstext} = await import('./apiClient.mjs');
const aus = {};
for (const pfad of ['/liste', '/text', '/objekt', '/ohne-detail']) {
  try { await apiClient.get(pfad); aus[pfad] = 'kein Fehler'; }
  catch (err) { aus[pfad] = err.response.data; }
}
aus['/gut'] = (await apiClient.get('/gut')).data;
aus.mit_feld = validierungstext && aus['/liste'].detail_liste
  ? validierungstext(aus['/liste'].detail_liste, {mitFeld: true}) : null;
server.close();
console.log(JSON.stringify(aus));
"""


def _lauf():
    skript = (_LAUF.replace("%LISTE%", json.dumps(LISTE))
              .replace("%E_RECHNUNG%", json.dumps(E_RECHNUNG)))
    return api_client_laufen(skript)


def test_liste_wird_text_und_bleibt_daneben_erhalten():
    aus = _lauf()
    daten = aus["/liste"]
    assert daten["detail"] == ("Das Logo ist keine PNG-, JPEG- oder WebP-Datei, "
                               "Input should be a valid string")
    assert daten["detail_liste"] == LISTE, "die Originalliste darf nicht verloren gehen"
    assert aus["mit_feld"] == ("logo_base64: Das Logo ist keine PNG-, JPEG- oder WebP-Datei, "
                               "color_count: Input should be a valid string")


def test_andere_antworten_bleiben_unberuehrt():
    aus = _lauf()
    assert aus["/text"] == {"detail": "Angebot ist bereits freigegeben"}
    # Die E-Rechnung liest `detail.errors` gezielt aus (OutgoingInvoicesTab).
    assert aus["/objekt"] == {"detail": E_RECHNUNG}
    assert aus["/ohne-detail"] == {"fehler": "kaputt"}
    # Erfolgreiche Antworten fasst der Fehlerzweig nicht an.
    assert aus["/gut"] == {"detail": ["bleibt", "wie", "es", "ist"]}


def test_keine_aufrufstelle_baut_die_liste_selbst_um():
    """Die Umwandlung steht an einer Stelle. Wer den Feldnamen braucht,
    liest `detail_liste` und ruft `validierungstext`."""
    funde = []
    for datei in (FRONTEND_SRC / "components").rglob("*.js*"):
        quelle = datei.read_text(encoding="utf-8")
        if re.search(r"Array\.isArray\(\s*detail\s*\)|\bdetail\.map\(", quelle):
            funde.append(str(datei.relative_to(FRONTEND_SRC)))
    assert not funde, f"eigene Umwandlung der Validierungsliste in: {funde}"
