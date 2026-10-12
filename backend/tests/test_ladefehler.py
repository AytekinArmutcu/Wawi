"""
Ladefehler von Auswahllisten werden gemeldet, nicht verschluckt (AUDIT.md #138).

Produktionsplan, Wareneingang, Musterlager, Kundeneinstellungen und die
Zahlungshistorie luden Listen mit `.catch(() => {})`. Scheiterte das, blieb
das Feld leer - die Zahlungshistorie sah dann aus wie „keine Zahlungen".
Jetzt meldet `frontend/src/utils/ladefehler.js` es per Toast.

Der Helfer laeuft ueber Node aus der echten Datei; dazu ein Sucher ueber
`frontend/src` gegen leere catch-Zweige.
"""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"

_LAUF = """
import { ladefehler } from './ladefehler.mjs';
const aufrufe = [];
const toast = (t) => aufrufe.push(t);
for (const fehler of [{response: {status: 500}}, {response: {status: 403}},
                      {response: {status: 401}}, new Error('Netzwerk')]) {
  const vorher = aufrufe.length;
  ladefehler(toast, 'Lieferanten')(fehler);
  if (aufrufe.length === vorher) aufrufe.push(null);
}
console.log(JSON.stringify(aufrufe));
"""


def test_helfer_meldet_richtig():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js fehlt")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "ladefehler.mjs").write_text((SRC / "utils" / "ladefehler.js").read_text(encoding="utf-8"),
                                            encoding="utf-8")
        (tmp / "lauf.mjs").write_text(_LAUF, encoding="utf-8")
        lauf = subprocess.run([node, str(tmp / "lauf.mjs")], capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    fehler500, fehler403, fehler401, netz = json.loads(lauf.stdout)
    assert fehler500["variant"] == "destructive" and "Lieferanten konnten nicht geladen" in fehler500["description"]
    assert "keine Berechtigung" in fehler403["description"]
    assert fehler401 is None, "401 meldet der apiClient bereits ab"
    assert "konnten nicht geladen" in netz["description"]


_LAUF_ERSATZ = """
import { ladefehler } from './ladefehler.mjs';
const toast = () => {};
console.log(JSON.stringify([
  ladefehler(toast, 'X', { data: null })({response: {status: 403}}),
  ladefehler(toast, 'X', { data: [] })({response: {status: 401}}),
  ladefehler(toast, 'X')({response: {status: 500}}) === undefined,
]));
"""


def test_helfer_gibt_den_ersatz_zurueck():
    """Im `Promise.all` braucht ein Nachschlageabruf einen Ersatzwert (2026-10-12),
    sonst reisst ein 403 auf die Produkteinstellungen die ganze Seite mit."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js fehlt")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "ladefehler.mjs").write_text((SRC / "utils" / "ladefehler.js").read_text(encoding="utf-8"),
                                            encoding="utf-8")
        (tmp / "lauf.mjs").write_text(_LAUF_ERSATZ, encoding="utf-8")
        lauf = subprocess.run([node, str(tmp / "lauf.mjs")], capture_output=True, text=True, timeout=60)
    assert lauf.returncode == 0, lauf.stderr
    assert json.loads(lauf.stdout) == [{"data": None}, {"data": []}, True]


LEER_PROMISE = re.compile(r"\.catch\(\s*\(?\s*\w*\s*\)?\s*=>\s*(\{\s*\}|null|undefined)\s*\)")
LEER_BLOCK = re.compile(r"catch\s*(\(\s*\w*\s*\))?\s*\{\s*\}")


def _in_kommentarzeile(text, pos):
    zeile = text[text.rfind(chr(10), 0, pos) + 1:pos].lstrip()
    return zeile.startswith(("*", "/*", "//"))


def test_sucher_kein_leerer_catch():
    """`.catch(() => {})` und `catch {}` ohne jede Begruendung. Ein bewusster
    Rueckfall schreibt seinen Grund als Kommentar in den Block
    (`catch { /* optional */ }`) - der Block ist dann nicht leer und bleibt
    erlaubt."""
    funde, dateien = [], 0
    for datei in list(SRC.rglob("*.js")) + list(SRC.rglob("*.jsx")):
        dateien += 1
        text = datei.read_text(encoding="utf-8")
        for muster in (LEER_PROMISE, LEER_BLOCK):
            for m in muster.finditer(text):
                if not _in_kommentarzeile(text, m.start()):
                    funde.append(f"{datei.relative_to(SRC)}:{text[:m.start()].count(chr(10)) + 1}")
    assert dateien > 100, "Sucher findet die Quellen nicht"
    assert not funde, f"leerer catch-Zweig: {funde}"


def test_sucher_erkennt_die_muster():
    code = "a.catch(() => {});\ntry { x() } catch {}\ntry { y() } catch (e) {}\nb.catch(ladefehler(t, 'X'));"
    assert len(LEER_PROMISE.findall(code)) == 1 and len(LEER_BLOCK.findall(code)) == 2
    assert not LEER_BLOCK.findall("try { x() } catch { /* bewusst: optional */ }")
