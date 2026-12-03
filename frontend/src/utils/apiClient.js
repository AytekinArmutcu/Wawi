import axios from 'axios';

// Leeres REACT_APP_BACKEND_URL heisst: relatives `/api`, Frontend und Backend
// teilen sich den Origin (so laeuft der Server-Stack). Ist die Variable
// gesetzt, gilt sie — auch im gebauten Stand, sonst zeigte ein bewusst auf
// eine andere Adresse gebautes Frontend ins Leere.
//
// **Das ist die einzige axios-Instanz der Anwendung** (AUDIT.md #36). `App.js`
// hatte bis 2026-09-09 eine eigene mit derselben Aufgabe, aber anderer Regel
// fuer die Basisadresse — und ohne den Response-Interceptor unten.
const API = process.env.REACT_APP_BACKEND_URL
  ? `${process.env.REACT_APP_BACKEND_URL}/api`
  : '/api';

const apiClient = axios.create({ baseURL: API });

apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Nach der Antwort den Token aus dem Config-Objekt nehmen (AUDIT.md #114).
// Rund 80 Stellen schreiben Fehler per `console.error(err)` in die Konsole -
// und ein axios-Fehler traegt in `config.headers` den vollstaendigen
// Bearer-Token. Gebraucht wird er dort nicht mehr: der Request-Interceptor
// oben setzt ihn fuer jede Anfrage neu.
export const schwaerzeToken = (config) => {
  const headers = config?.headers;
  if (!headers) return;
  const hat = typeof headers.has === 'function'
    ? headers.has('Authorization')
    : Object.prototype.hasOwnProperty.call(headers, 'Authorization');
  if (!hat) return;
  if (typeof headers.set === 'function') headers.set('Authorization', 'Bearer [entfernt]');
  else headers.Authorization = 'Bearer [entfernt]';
};

// Eine Modellpruefung (Pydantic) liefert `detail` als **Liste** von Objekten
// (`[{loc, msg, type, ...}]`), jede andere Absage als Text. Rund 90 Stellen
// geben `err.response?.data?.detail` direkt als `description` an den Toast -
// bei einer Liste scheiterte das Rendern ("Objects are not valid as a React
// child") oder zeigte Unsinn. Deshalb wird die Liste hier **einmal** zu Text,
// statt an jeder Aufrufstelle.
//
// Die Originalliste bleibt als `detail_liste` daneben stehen: wer den
// Feldpfad braucht, findet ihn dort (`validierungstext(liste, {mitFeld: true})`).
//
// "Value error, " stellt Pydantic jeder Meldung aus einem eigenen Validator
// voran; die eigentliche Meldung steht dahinter und ist schon deutsch.
export const validierungstext = (liste, { mitFeld = false } = {}) => liste
  .map((eintrag) => {
    if (typeof eintrag === 'string') return eintrag;
    const meldung = String(eintrag?.msg ?? JSON.stringify(eintrag)).replace(/^Value error, /, '');
    const feld = mitFeld ? (eintrag?.loc || []).slice(-1)[0] : undefined;
    return feld !== undefined ? `${feld}: ${meldung}` : meldung;
  })
  .join(', ');

// An keinen Status gebunden: eine Liste im Toast scheitert bei jedem Status
// gleich. Heute liefert sie nur 422 (FastAPI selbst und
// `helpers/updates.validiere_gegen`). Ein `detail` als Objekt - etwa die
// E-Rechnungsfehler `{message, errors}` - bleibt unberuehrt; das lesen die
// Aufrufer gezielt aus.
export const detailAlsText = (antwort) => {
  const daten = antwort?.data;
  if (!daten || typeof daten !== 'object' || !Array.isArray(daten.detail)) return;
  daten.detail_liste = daten.detail;
  daten.detail = validierungstext(daten.detail);
};

// Abgelaufener oder ungueltiger Token: **abmelden statt weiterlaufen lassen**
// (AUDIT.md #36). Ohne das blieb der Nutzer nach 24 Stunden in einer Shell,
// die aussah, als waere er angemeldet: Dropdowns leer, Speichern ohne
// sichtbaren Fehler, und keine Erklaerung.
//
// `401` kommt hier nur von einem untauglichen Token — fehlende Rechte sind
// `403` (AUDIT.md #3) und duerfen niemanden abmelden.
// Eine gekappte Liste soll nicht **still** gekappt sein (AUDIT.md #20).
// Vorher standen in den Kunden- und Produktlisten fest 500 Eintraege; ab dem
// 501. fehlten die aeltesten in jedem Auswahlfeld, und niemand sah es. Der
// Server sagt es jetzt im Header - gemeldet wird hier, an einer Stelle statt
// an 21 Aufrufstellen.
//
// Einmal je Sitzung und Pfad: derselbe Hinweis bei jedem Seitenwechsel waere
// nur noch Rauschen.
//
// Eine Liste, die selbst blaettert, ist nicht gekappt: hinter Seite 3 liegt
// Seite 4, und die Oberflaeche zeigt das. Solche Aufrufe tragen
// `seitenweise: true` im axios-Config (seit 2026-11-24, die Kundenliste) und
// werden hier uebergangen - ohne den Pfad zu verbrauchen, damit ein anderer,
// wirklich gekappter Abruf desselben Pfads den Hinweis weiter bekommt. Der
// Server sendet `X-Truncated` unveraendert; die Aussage stimmt ja.
const gemeldeteKappungen = new Set();

function meldeKappung(antwort) {
  if (!antwort?.headers?.['x-truncated']) return;
  if (antwort.config?.seitenweise) return;
  const pfad = (antwort.config?.url || '').split('?')[0];
  if (gemeldeteKappungen.has(pfad)) return;
  gemeldeteKappungen.add(pfad);
  window.dispatchEvent(new window.CustomEvent('liste-gekappt', {
    detail: {
      pfad,
      geladen: Array.isArray(antwort.data) ? antwort.data.length : null,
      gesamt: Number(antwort.headers['x-total-count']) || null,
    },
  }));
}

apiClient.interceptors.response.use(
  (antwort) => {
    meldeKappung(antwort);
    schwaerzeToken(antwort.config);
    return antwort;
  },
  (fehler) => {
    schwaerzeToken(fehler.config);
    detailAlsText(fehler.response);
    if (fehler.response?.status === 401) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      // Direkt auf die Anmeldung, nicht auf die Startseite: dort steht sonst
      // die Marketing-Seite und der Hinweis waere versteckt.
      // `replace`, damit der Zurueck-Knopf nicht in die tote Shell fuehrt.
      if (!window.location.search.includes('sitzung=abgelaufen')) {
        window.location.replace('/login?sitzung=abgelaufen');
      }
    }
    return Promise.reject(fehler);
  }
);

export default apiClient;
