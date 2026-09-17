// Nur zur Prüfung: fängt undefinierte Bezeichner (z. B. vergessene Props).
//
// `alert` steht bewusst **nicht** in der Globals-Liste: Rückmeldungen laufen
// über `hooks/use-toast`, nicht über den nativen Dialog (CLAUDE.md §7). Ohne
// den Eintrag meldet `no-undef` jeden neuen `alert(...)`-Aufruf. Das
// qualifizierte `window.alert` fängt die Regel nicht — dafür gibt es die
// Notiz in der CLAUDE.md.
export default [{
  files: ['**/*.js', '**/*.jsx'],
  languageOptions: {
    ecmaVersion: 2022,
    sourceType: 'module',
    parserOptions: { ecmaFeatures: { jsx: true } },
    globals: { window: 'readonly', document: 'readonly', console: 'readonly', localStorage: 'readonly', crypto: 'readonly', setTimeout: 'readonly', clearTimeout: 'readonly', setInterval: 'readonly', clearInterval: 'readonly', navigator: 'readonly', fetch: 'readonly', Blob: 'readonly', FileReader: 'readonly', URL: 'readonly', Intl: 'readonly', process: 'readonly', React: 'readonly', Image: 'readonly', atob: 'readonly', btoa: 'readonly', FormData: 'readonly', URLSearchParams: 'readonly' },
  },
  rules: { 'no-undef': 'error' },
}];
