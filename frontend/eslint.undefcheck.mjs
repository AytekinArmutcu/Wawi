// Nur zur Prüfung: fängt undefinierte Bezeichner (z. B. vergessene Props).
export default [{
  files: ['**/*.js', '**/*.jsx'],
  languageOptions: {
    ecmaVersion: 2022,
    sourceType: 'module',
    parserOptions: { ecmaFeatures: { jsx: true } },
    globals: { window: 'readonly', document: 'readonly', console: 'readonly', localStorage: 'readonly', crypto: 'readonly', setTimeout: 'readonly', clearTimeout: 'readonly', setInterval: 'readonly', clearInterval: 'readonly', navigator: 'readonly', fetch: 'readonly', Blob: 'readonly', FileReader: 'readonly', URL: 'readonly', alert: 'readonly', Intl: 'readonly', process: 'readonly', React: 'readonly', Image: 'readonly', atob: 'readonly', btoa: 'readonly', FormData: 'readonly', URLSearchParams: 'readonly' },
  },
  rules: { 'no-undef': 'error' },
}];
