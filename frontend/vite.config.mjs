// Build und Dev-Server des Frontends (seit 2026-09-25, AUDIT.md #58).
//
// Vorher Create React App (`react-scripts` 5, abgekuendigt) mit CRACO. Die
// Entscheidungen hier halten den alten Vertrag, damit Dockerfile, Compose,
// nginx und Tests unveraendert bleiben koennen:
//
// * **JSX in `.js`** - siehe `jsxInJs` unten.
// * **`REACT_APP_BACKEND_URL` bleibt.** Es wird beim Bauen als
//   `process.env.REACT_APP_BACKEND_URL` eingesetzt - `apiClient.js` und
//   `downloadFile.js` lesen es wie bisher, und die Node-Tests, die beide
//   Dateien direkt laden, funktionieren weiter.
// * **Ausgabe nach `build/`, Assets unter `static/`** wie bei CRA - der
//   Dockerfile kopiert `/app/build`.
// * **Keine Source Maps** (AUDIT.md #70): `build.sourcemap: false`.
//   `GENERATE_SOURCEMAP` liest Vite nicht mehr.
// * **`@` zeigt auf `src/`** (vorher CRACO, `jsconfig.json`).
// * **`index.html` liegt im Frontend-Wurzelverzeichnis** (bei CRA in
//   `public/`) und bindet `src/index.js` als Modul ein - ohne Inline-Skript,
//   die Inhaltsregeln erlauben nur `script-src 'self'` (AUDIT.md #25).
import { fileURLToPath } from 'node:url';
import { defineConfig, transformWithOxc } from 'vite';
import react from '@vitejs/plugin-react';

const SRC = fileURLToPath(new URL('./src', import.meta.url));

/** Die Quelldateien, die JSX mit der Endung `.js` tragen duerfen. */
const QUELLE_JS = /[\\/]src[\\/].*\.js$/;

/**
 * JSX in `.js`-Dateien unter `src/`.
 *
 * 182 Dateien tragen JSX mit der Endung `.js`, wie CRA es erlaubte. Vite 8
 * liest `.js` als reines JavaScript, und sein eingebauter Transform
 * entscheidet die Sprache nach der Endung - eine `lang`-Einstellung erreicht
 * ihn zwar, wirkt aber nicht. Dieses Plugin wandelt das JSX deshalb **vorher**
 * um (Oxc, automatische Laufzeit wie bei CRA); danach ist es gewoehnliches
 * JavaScript und laeuft durch alles Weitere unveraendert.
 *
 * Umbenennen nach `.jsx` haette jeden Pfad in Tests und Doku gebrochen.
 */
function jsxInJs() {
  let entwicklung = false;
  return {
    name: 'wawi:jsx-in-js',
    enforce: 'pre',
    configResolved(config) {
      entwicklung = config.command === 'serve';
    },
    async transform(code, id) {
      const datei = id.split('?')[0];
      if (!QUELLE_JS.test(datei) || datei.includes('node_modules')) return null;
      if (!/<[A-Za-z>]/.test(code)) return null;
      const ergebnis = await transformWithOxc(code, datei, {
        lang: 'jsx',
        jsx: { runtime: 'automatic', development: entwicklung },
        // Zuordnung zur Quelle nur im Dev-Server (Fehlermeldungen mit
        // Zeilennummer); der Build erzeugt keine Source Maps (#70).
        sourcemap: entwicklung,
      });
      return { code: ergebnis.code, map: entwicklung ? ergebnis.map : null };
    },
  };
}

export default defineConfig({
  plugins: [jsxInJs(), react()],
  resolve: {
    alias: { '@': SRC },
  },
  // Nach `jsxInJs` sind die `.js`-Dateien reines JavaScript; Oxc nimmt sie
  // trotzdem mit, damit im Dev-Server Fast Refresh auch dort greift.
  oxc: {
    include: /\.[jt]sx?$/,
    exclude: /node_modules/,
  },
  // Die Vorab-Buendelung im Dev-Server liest die Einstiegsdateien, um die
  // Bibliotheken zu finden - dort muss `.js` ebenfalls JSX sein duerfen.
  optimizeDeps: {
    rolldownOptions: { moduleTypes: { '.js': 'jsx' } },
  },
  define: {
    'process.env.REACT_APP_BACKEND_URL': JSON.stringify(process.env.REACT_APP_BACKEND_URL || ''),
  },
  server: { port: 3000, strictPort: true },
  preview: { port: 3000, strictPort: true },
  // Vitest (seit 2026-09-25): Tests liegen neben dem Code als `*.test.js`.
  // happy-dom statt jsdom - jsdom zieht undici nach, das Node >= 22.19
  // verlangt; das Build-Image und die lokalen Container waren aelter.
  test: {
    environment: 'happy-dom',
    include: ['src/**/*.test.{js,jsx}'],
    setupFiles: ['./src/test/setup.js'],
    css: false,
    restoreMocks: true,
  },
  build: {
    outDir: 'build',
    assetsDir: 'static',
    sourcemap: false,
    // Eine Warnung ab 500 kB hilft hier nicht: die Anwendung ist eine
    // einzige Oberflaeche hinter der Anmeldung, die Groesse ist bekannt.
    chunkSizeWarningLimit: 2000,
    rolldownOptions: {
      output: {
        // Wie vorher per CRACO: Bibliotheken in eine eigene Datei, damit ein
        // Update der Anwendung den Browser-Cache fuer sie nicht verwirft.
        manualChunks(id) {
          if (id.includes('node_modules')) return 'vendors';
          return undefined;
        },
      },
    },
  },
});
