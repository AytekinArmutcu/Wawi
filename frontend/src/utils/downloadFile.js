/**
 * downloadViaServerUrl – Sandbox-kompatibler Datei-Download.
 *
 * Hintergrund: Emergent's Preview-Iframe blockiert Blob-basierte Downloads
 * (`<a href="blob:..." download>` sowie `window.open("blob:...")` scheitern mit
 * `ERR_BLOCKED_BY_CLIENT`). Ein echter HTTP-Request mit
 * `Content-Disposition: attachment` funktioniert aber immer, weil der Browser
 * die Top-Level-Navigation als regulären Download behandelt.
 *
 * Um den Auth-Header zu umgehen (Browser kann bei `window.open` keinen
 * Authorization-Header setzen), akzeptiert der Backend den JWT-Token auch
 * als `?token=` Query-Parameter (`get_current_user` Helper).
 *
 * @param {string} path  API-Pfad relativ zu `REACT_APP_BACKEND_URL/api` bzw. `/api`,
 *                       z.B. `/invoices/123/pdf`
 * @returns {boolean}   `true` wenn der Download ausgelöst wurde.
 */
/**
 * API-Pfad → vollständige URL mit `?token=`.
 *
 * Leeres `REACT_APP_BACKEND_URL` bedeutet "relatives /api" (siehe `App.js`),
 * nicht "kein Backend" — ohne diesen Fallback schlüge jeder Download im
 * Standard-Deployment fehl. Gibt `null` zurück, wenn kein Token da ist.
 */
export const serverUrl = (path) => {
  const base = process.env.REACT_APP_BACKEND_URL;
  const apiBase = base ? `${base}/api` : '/api';
  const token = localStorage.getItem('token');
  if (!token) return null;
  // Query-String robust kombinieren
  const sep = path.includes('?') ? '&' : '?';
  return `${apiBase}${path.startsWith('/') ? '' : '/'}${path}${sep}token=${encodeURIComponent(token)}`;
};

/**
 * Neuen Tab öffnen und melden, ob es geklappt hat.
 *
 * **Ohne `noopener` in den Features**: `window.open(url, '_blank', 'noopener')`
 * gibt laut Spezifikation *immer* `null` zurück — auch bei Erfolg. Wer das als
 * „Popup-Blocker" liest, meldet bei jedem geöffneten PDF einen Fehler. Die
 * Trennung zum eigenen Fenster wird stattdessen nachträglich über `win.opener`
 * gekappt; bei fremder Herkunft (`REACT_APP_BACKEND_URL` auf anderem Host)
 * wirft das, was nichts ausmacht — der Tab ist trotzdem offen.
 */
const openTab = (url) => {
  const win = window.open(url, '_blank');
  if (!win) return false;
  try { win.opener = null; } catch { /* fremde Herkunft – nicht setzbar */ }
  return true;
};

/**
 * openPdfInNewTab – Beleg-PDF in einem neuen Tab **anzeigen** statt herunterladen.
 *
 * Der Regelfall ist Ansehen, nicht Ablegen: wer das PDF behalten will, lädt es
 * aus dem PDF-Viewer des Browsers herunter. Deshalb schicken die Beleg-Endpunkte
 * `Content-Disposition: inline` — käme dort `attachment`, landete die Datei
 * trotz neuem Tab wieder im Download-Ordner und der Tab bliebe leer.
 *
 * Bewusst **kein** Blob: Chrome blockiert `blob:`-URLs im Iframe, und ein Blob
 * hätte auch keine sprechende URL (siehe `downloadViaServerUrl`).
 *
 * @param {string} path  API-Pfad, z.B. `/sales-quotes/123/pdf`
 * @returns {boolean}   `false`, wenn kein Token da ist oder der Popup-Blocker
 *                      zugeschlagen hat — dann sollte der Aufrufer eine
 *                      Meldung zeigen.
 */
export const openPdfInNewTab = (path) => {
  const url = serverUrl(path);
  if (!url) return false;
  return openTab(url);
};

export const downloadViaServerUrl = (path) => {
  const url = serverUrl(path);
  if (!url) return false;

  // `window.open` auf eine echte HTTP-URL funktioniert auch im sandboxed iframe,
  // weil es sich um Top-Level-Navigation handelt (nicht `blob:` / `data:`).
  // Der Server-Header `Content-Disposition: attachment` weist den Browser an,
  // die Antwort als Datei zu speichern statt sie inline darzustellen.
  // Fallback: Wenn der Popup-Blocker greift, zumindest eine hidden-iframe
  // Navigation triggern — löst den Download ohne neues Fenster aus.
  if (!openTab(url)) {
    const iframe = document.createElement('iframe');
    iframe.style.display = 'none';
    iframe.src = url;
    document.body.appendChild(iframe);
    // Iframe nach 30s wieder entfernen.
    setTimeout(() => iframe.remove(), 30000);
  }
  return true;
};

export default downloadViaServerUrl;
