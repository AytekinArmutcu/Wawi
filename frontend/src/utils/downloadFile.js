import apiClient from './apiClient';

/**
 * Downloads und Beleg-PDFs — Sandbox-kompatibel und ohne Anmelde-Token in der URL.
 *
 * Hintergrund: Emergents Preview-Iframe blockiert Blob-Downloads
 * (`<a href="blob:..." download>` und `window.open("blob:...")` scheitern mit
 * `ERR_BLOCKED_BY_CLIENT`). Ein echter HTTP-Request funktioniert immer, weil
 * der Browser die Top-Level-Navigation als regulären Download behandelt.
 *
 * Bei `window.open` lässt sich kein `Authorization`-Header setzen. Bis
 * 2026-09-09 hing deshalb das **Anmelde-Token** als `?token=` an der URL —
 * 24 Stunden gültig, mit vollem Zugriff, und damit im Access-Log des Servers,
 * in der Browser-History und in der Adresszeile des geöffneten Tabs
 * (AUDIT.md #9).
 *
 * Jetzt wird unmittelbar vor dem Öffnen ein **Download-Token** geholt: zwei
 * Minuten gültig und an genau diesen Pfad gebunden. Wer es aus einem Log
 * fischt, hat nichts davon.
 */

/**
 * API-Pfad → vollständige URL mit kurzlebigem Download-Token.
 *
 * Leeres `REACT_APP_BACKEND_URL` bedeutet "relatives /api" (siehe `App.js`),
 * nicht "kein Backend". Gibt `null` zurück, wenn kein Token zu bekommen ist.
 */
export const serverUrl = async (path) => {
  const base = process.env.REACT_APP_BACKEND_URL;
  const apiBase = base ? `${base}/api` : '/api';
  const voll = `${apiBase}${path.startsWith('/') ? '' : '/'}${path}`;

  // Gebunden wird an den Pfad **ohne** Query — sonst müsste jede
  // Filterkombination ein eigenes Token bekommen.
  let pfad;
  try {
    pfad = new URL(voll, window.location.origin).pathname;
  } catch {
    return null;
  }

  try {
    const res = await apiClient.post('/auth/download-token', { path: pfad });
    const token = res?.data?.token;
    if (!token) return null;
    const sep = voll.includes('?') ? '&' : '?';
    return `${voll}${sep}token=${encodeURIComponent(token)}`;
  } catch {
    return null;
  }
};

/**
 * Fenster **sofort** öffnen, Ziel später setzen.
 *
 * Die Reihenfolge ist nicht kosmetisch: `window.open` muss synchron aus der
 * Klick-Geste heraus laufen, sonst greift der Popup-Blocker. Das Token wird
 * erst danach geholt und das leere Fenster dann umgeleitet.
 *
 * **Ohne `noopener` in den Features**: `window.open(url, '_blank', 'noopener')`
 * gibt laut Spezifikation *immer* `null` zurück — auch bei Erfolg. Wer das als
 * „Popup-Blocker" liest, meldet bei jedem geöffneten PDF einen Fehler. Die
 * Trennung zum eigenen Fenster wird stattdessen über `win.opener` gekappt.
 */
const oeffneUndNavigiere = async (path) => {
  const win = window.open('', '_blank');
  if (!win) return false;
  try { win.opener = null; } catch { /* fremde Herkunft – nicht setzbar */ }

  const url = await serverUrl(path);
  if (!url) {
    try { win.close(); } catch { /* egal */ }
    return false;
  }
  win.location.replace(url);
  return true;
};

/**
 * openInNewTab – Datei in einem neuen Tab **anzeigen** statt herunterladen
 * (Beleg-PDFs, Kundendateien).
 *
 * Der Regelfall ist Ansehen, nicht Ablegen: wer das PDF behalten will, lädt es
 * aus dem PDF-Viewer des Browsers herunter. Deshalb schicken die Beleg-Endpunkte
 * `Content-Disposition: inline` — käme dort `attachment`, landete die Datei
 * trotz neuem Tab im Download-Ordner und der Tab bliebe leer.
 *
 * @param {string} path  API-Pfad, z.B. `/sales-quotes/123/pdf`
 * @returns {Promise<boolean>}  `false`, wenn kein Token zu bekommen war oder
 *                              der Popup-Blocker zugeschlagen hat.
 */
export const openInNewTab = (path) => oeffneUndNavigiere(path);

/** Beleg-PDFs: derselbe Weg wie `openInNewTab`, Name bleibt für die Aufrufer. */
export const openPdfInNewTab = openInNewTab;

/**
 * downloadViaServerUrl – echte Datei herunterladen (`Content-Disposition: attachment`).
 *
 * Bewusst **kein** Blob: Chrome blockiert `blob:`-URLs im Iframe.
 *
 * @returns {Promise<boolean>}
 */
export const downloadViaServerUrl = async (path) => {
  if (await oeffneUndNavigiere(path)) return true;

  // Fallback: Greift der Popup-Blocker, löst eine versteckte Iframe-Navigation
  // den Download ohne neues Fenster aus.
  const url = await serverUrl(path);
  if (!url) return false;
  const iframe = document.createElement('iframe');
  iframe.style.display = 'none';
  iframe.src = url;
  document.body.appendChild(iframe);
  setTimeout(() => iframe.remove(), 30000);
  return true;
};

export default downloadViaServerUrl;
