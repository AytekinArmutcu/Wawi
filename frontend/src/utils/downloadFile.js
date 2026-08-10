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
export const downloadViaServerUrl = (path) => {
  // Leeres `REACT_APP_BACKEND_URL` bedeutet "relatives /api" (siehe `App.js`),
  // nicht "kein Backend" — ohne diesen Fallback schlüge jeder Download im
  // Standard-Deployment fehl.
  const base = process.env.REACT_APP_BACKEND_URL;
  const apiBase = base ? `${base}/api` : '/api';
  const token = localStorage.getItem('token');
  if (!token) return false;

  // Query-String robust kombinieren
  const sep = path.includes('?') ? '&' : '?';
  const url = `${apiBase}${path.startsWith('/') ? '' : '/'}${path}${sep}token=${encodeURIComponent(token)}`;

  // `window.open` auf eine echte HTTP-URL funktioniert auch im sandboxed iframe,
  // weil es sich um Top-Level-Navigation handelt (nicht `blob:` / `data:`).
  // Der Server-Header `Content-Disposition: attachment` weist den Browser an,
  // die Antwort als Datei zu speichern statt sie inline darzustellen.
  const win = window.open(url, '_blank', 'noopener');

  // Fallback: Wenn der Popup-Blocker greift, zumindest eine hidden-iframe
  // Navigation triggern — löst den Download ohne neues Fenster aus.
  if (!win) {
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
