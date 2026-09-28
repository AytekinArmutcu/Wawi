"""
Das Frontend baut mit Vite statt Create React App (AUDIT.md #58).

`react-scripts` 5 war abgekuendigt, und 36 der 38 npm-Meldungen hingen allein
in seiner Build-Kette (webpack 5, Babel, Jest 27, Workbox, Dev-Server …).
Seit 2026-09-25 baut Vite 8. Der Umstieg haelt den bisherigen Vertrag, damit
Dockerfile, Compose, nginx und die Tests unveraendert bleiben - dieser Test
haelt ihn fest:

* keine Spur von CRA/CRACO mehr, ein einziges Lockfile (`yarn.lock`),
* `REACT_APP_BACKEND_URL` wird beim Bauen eingesetzt, unter dem alten Namen,
* JSX in `.js`-Dateien (182 Stueck) ueber das Plugin `jsxInJs`,
* Ausgabe nach `build/`, das der Dockerfile kopiert,
* `index.html` im Frontend-Wurzelverzeichnis, ohne Inline-Skript, von
  Tailwind durchsucht.

Den echten Build prueft dieser Test nicht (dafuer braucht es die Pakete);
der steht im Aenderungs-Log mit Bundle-Vergleich, Container-Probe und
Browsertest.
"""
import json
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"


def _text(name):
    return (FRONTEND / name).read_text(encoding="utf-8")


def test_keine_spur_von_create_react_app():
    paket = json.loads(_text("package.json"))
    alle = {**paket.get("dependencies", {}), **paket.get("devDependencies", {})}
    for alt in ("react-scripts", "@craco/craco", "cra-template"):
        assert alt not in alle, alt
    assert "vite" in alle and "@vitejs/plugin-react" in alle
    assert paket["scripts"]["build"] == "vite build"
    assert paket["scripts"]["start"] == "vite"
    assert paket["scripts"]["test"] == "vitest run", "yarn test startet Vitest (die CI ruft es auf)"
    assert "vitest" in alle and "happy-dom" in alle
    assert "jsdom" not in alle, "jsdom zieht undici nach, das Node >= 22.19 verlangt"
    for datei in ("craco.config.js", "package-lock.json", "public/index.html"):
        assert not (FRONTEND / datei).exists(), datei
    assert "react-scripts" not in _text("yarn.lock"), "yarn.lock fuehrt noch die CRA-Kette"


def test_die_backend_adresse_heisst_wie_vorher():
    konfig = _text("vite.config.mjs")
    assert "'process.env.REACT_APP_BACKEND_URL': JSON.stringify(process.env.REACT_APP_BACKEND_URL || '')" in konfig
    for datei in ("src/utils/apiClient.js", "src/utils/downloadFile.js"):
        assert "process.env.REACT_APP_BACKEND_URL" in _text(datei), datei
        assert "import.meta.env" not in _text(datei), \
            f"{datei}: import.meta.env bricht die Node-Tests, die die Datei direkt laden"
    dockerfile = _text("Dockerfile")
    assert "ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL" in dockerfile
    assert dockerfile.index("ENV REACT_APP_BACKEND_URL") < dockerfile.index("RUN yarn build")


def test_jsx_in_js_wird_umgewandelt():
    konfig = _text("vite.config.mjs")
    assert "plugins: [jsxInJs(), react()]" in konfig, "jsxInJs muss vor react() stehen"
    assert "enforce: 'pre'" in konfig and "lang: 'jsx'" in konfig
    assert "moduleTypes: { '.js': 'jsx' }" in konfig, "die Vorab-Buendelung im Dev-Server braucht es"
    mit_jsx = [p for p in (FRONTEND / "src").rglob("*.js") if re.search(r"<[A-Z][A-Za-z.]*[\s/>]", p.read_text(encoding="utf-8"))]
    assert len(mit_jsx) > 100, "Selbsttest: hier liegen die .js-Dateien mit JSX"


def test_ausgabe_und_einstieg():
    konfig = _text("vite.config.mjs")
    assert "outDir: 'build'" in konfig
    assert "COPY --from=build /app/build /usr/share/nginx/html" in _text("Dockerfile")
    html = _text("index.html")
    assert '<script type="module" src="/src/index.js"></script>' in html
    assert "%PUBLIC_URL%" not in html
    assert '"./index.html"' in _text("tailwind.config.js"), "Tailwind muss die neue index.html lesen"
