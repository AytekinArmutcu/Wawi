"""
Eine Frontend-Funktion aus Python heraus aufrufen - fuer Spiegeltests.

Mehrere Regeln existieren doppelt, im Backend und im Browser (CLAUDE.md §7:
Fingerprint, Bedingungen ...). Ein Test, der nur eine Seite prueft, merkt
nicht, wenn die andere abweicht. Dieser Helfer laedt die **echte** JS-Datei
in Node und ruft eine exportierte Funktion mit denselben Faellen auf, die der
Test auch der Python-Seite gibt.

Die Datei darf keine eigenen Importe haben (beide Spiegelmodule haben keine).
Fehlt Node, wird der Test uebersprungen, nicht gruen.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"


def js_aufrufen(modul: str, funktion: str, faelle: list) -> list:
    """`funktion(*fall)` fuer jeden Fall in `faelle`, Ergebnis je Fall.

    `modul` ist relativ zu `frontend/src`. Jeder Fall ist eine Liste von
    Argumenten; sie gehen als JSON hinueber.
    """
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js fehlt - Spiegeltest nicht moeglich")
    quelle = (FRONTEND_SRC / modul).read_text(encoding="utf-8")
    assert "\nimport " not in quelle and not quelle.startswith("import "), \
        f"{modul} hat eigene Importe - der Helfer laedt nur die eine Datei"
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "modul.mjs").write_text(quelle, encoding="utf-8")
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
