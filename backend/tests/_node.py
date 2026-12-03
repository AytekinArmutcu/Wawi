"""
Eine Frontend-Funktion aus Python heraus aufrufen - fuer Spiegeltests.

Mehrere Regeln existieren doppelt, im Backend und im Browser (CLAUDE.md §7:
Fingerprint, Bedingungen ...). Ein Test, der nur eine Seite prueft, merkt
nicht, wenn die andere abweicht. Dieser Helfer laedt die **echte** JS-Datei
in Node und ruft eine exportierte Funktion mit denselben Faellen auf, die der
Test auch der Python-Seite gibt.

Die Datei darf nur **relative** Importe haben (``'../../utils/x'``); die
importierten Dateien kommen mit (rekursiv, seit 2026-11-27 - z. B.
`verkaufspreis.js` -> `utils/preiszeilen.js`). Ein Paketimport (``'react'``)
oder eine ``.jsx``-Datei bricht ab. Fehlt Node, wird der Test uebersprungen,
nicht gruen.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"

#: ``import ... from '<pfad>'``, ``export ... from '<pfad>'``, ``import '<pfad>'``.
_IMPORT = re.compile(r"""(?:\bfrom\s*|^\s*import\s*)(['"])([^'"\n]+)\1""", re.M)
#: Jede Zeile, die mit ``import`` beginnt (nicht ``import(``).
_IMPORTZEILE = re.compile(r"^\s*import\b(?!\s*\()", re.M)


def _modul_kopieren(datei: Path, ziel: Path, kopiert: dict, name: str = None) -> str:
    """`datei` als ``.mjs`` nach `ziel` legen, relative Importe mitnehmen und
    auf die Kopien umschreiben. Liefert den Dateinamen der Kopie."""
    datei = datei.resolve()
    if datei in kopiert:
        return kopiert[datei]
    name = name or f"m{len(kopiert)}.mjs"
    kopiert[datei] = name
    quelle = datei.read_text(encoding="utf-8")
    assert len(_IMPORTZEILE.findall(quelle)) <= len(_IMPORT.findall(quelle)), \
        f"{datei.name}: Import nicht erkannt - der Helfer laedt nur relative Importe"

    def ersetzen(treffer):
        zeichen, pfad = treffer.group(1), treffer.group(2)
        assert pfad.startswith("."), \
            f"{datei.name} importiert {pfad!r} - der Helfer laedt nur relative Importe"
        basis = datei.parent / pfad
        kandidat = basis if basis.suffix in (".js", ".mjs") else Path(f"{basis}.js")
        assert kandidat.is_file(), f"{datei.name}: {pfad!r} nicht gefunden (nur .js)"
        kopie = _modul_kopieren(kandidat, ziel, kopiert)
        return treffer.group(0).replace(zeichen + pfad + zeichen, f"{zeichen}./{kopie}{zeichen}")

    (ziel / name).write_text(_IMPORT.sub(ersetzen, quelle), encoding="utf-8")
    return name


def js_aufrufen(modul: str, funktion: str, faelle: list) -> list:
    """`funktion(*fall)` fuer jeden Fall in `faelle`, Ergebnis je Fall.

    `modul` ist relativ zu `frontend/src`. Jeder Fall ist eine Liste von
    Argumenten; sie gehen als JSON hinueber.
    """
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js fehlt - Spiegeltest nicht moeglich")
    with tempfile.TemporaryDirectory() as tmp:
        _modul_kopieren(FRONTEND_SRC / modul, Path(tmp), {}, "modul.mjs")
        (Path(tmp) / "lauf.mjs").write_text(
            "import * as m from './modul.mjs';\n"
            "let roh = '';\n"
            "process.stdin.on('data', (d) => { roh += d; });\n"
            "process.stdin.on('end', () => {\n"
            f"  const f = m[{json.dumps(funktion)}];\n"
            "  const aus = JSON.parse(roh).map((args) => f(...args));\n"
            "  process.stdout.write(JSON.stringify(aus));\n"
            "});\n",
            encoding="utf-8",
        )
        ergebnis = subprocess.run(
            [node, str(Path(tmp) / "lauf.mjs")], input=json.dumps(faelle),
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
    assert ergebnis.returncode == 0, ergebnis.stderr
    return json.loads(ergebnis.stdout)


def _node_modules():
    """`frontend/node_modules` mit axios - im Worktree fehlt es meist, dann
    der Hauptcheckout weiter oben."""
    wurzel = FRONTEND_SRC.parents[1]
    for kandidat in [wurzel / "frontend" / "node_modules",
                     *(p / "frontend" / "node_modules" for p in wurzel.parents)]:
        if (kandidat / "axios" / "package.json").exists():
            return kandidat
    return None


def api_client_laufen(skript: str, *argumente: str) -> dict:
    """Den **echten** `utils/apiClient.js` mit dem echten axios in Node laden.

    `skript` ist ein ES-Modul, das `./apiClient.mjs` importiert und als
    letzte Ausgabezeile ein JSON-Objekt schreibt; das kommt zurueck.
    `node_modules` haengt per Verweis daneben und wird danach nur geloest,
    nie angefasst. Fehlt Node oder axios, wird der Test uebersprungen.
    """
    node, module = shutil.which("node"), _node_modules()
    if not node or not module:
        pytest.skip("Node.js oder frontend/node_modules fehlt")
    quelle = (FRONTEND_SRC / "utils" / "apiClient.js").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "apiClient.mjs").write_text(quelle, encoding="utf-8")
        (tmp / "lauf.mjs").write_text(skript, encoding="utf-8")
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
            lauf = subprocess.run([node, str(tmp / "lauf.mjs"), *argumente], cwd=tmp,
                                  capture_output=True, text=True, encoding="utf-8",
                                  timeout=60)
        finally:
            # Nur den Verweis loesen, nie die node_modules dahinter anfassen.
            if os.name == "nt" and verweis.exists():
                os.rmdir(verweis)
            elif verweis.is_symlink():
                verweis.unlink()
    assert lauf.returncode == 0, lauf.stderr[-2000:]
    return json.loads(lauf.stdout.strip().splitlines()[-1])
