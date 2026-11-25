/**
 * Das Kürzel eines Mitarbeiters in der Spalte „Vertreter“ der Belegübersichten
 * und auf der Profilseite (CLAUDE.md §5.1a).
 *
 * Regel:
 * - Vor- und Nachname: die ersten zwei Buchstaben des Vornamens und der erste
 *   des Nachnamens, groß („Torben Andreas“ → „TOA“);
 * - nur Vorname: dessen erste drei Buchstaben;
 * - ohne Vornamen: die ersten drei Zeichen vor dem „@“ der E-Mail-Adresse
 *   (ein Nachname allein zählt dabei nicht – so rechneten alle bisherigen
 *   Fassungen);
 * - gar nichts: leere Zeichenkette.
 *
 * Bis 2026-11-25 stand die Regel sechsmal einzeln im Code. Die Liste der
 * Verkaufsanfragen las dabei `u.name` – ein Feld, das es am Nutzer nicht
 * gibt – und nahm die Anfangsbuchstaben der E-Mail-Adresse: „AE“ statt „TOA“.
 *
 * Neben `initialen` in `sessionUser.js` steht das bewusst getrennt: das sind
 * die zwei Buchstaben des Avatars, eine andere Aussage.
 */
export const vertreterKuerzel = (nutzer) => {
  if (!nutzer) return '';
  const vorname = (nutzer.first_name || '').trim();
  const nachname = (nutzer.last_name || '').trim();
  if (vorname && nachname) return (vorname.substring(0, 2) + nachname.substring(0, 1)).toUpperCase();
  if (vorname) return vorname.substring(0, 3).toUpperCase();
  return (nutzer.email || '').split('@')[0].substring(0, 3).toUpperCase();
};

/**
 * Das Kürzel zur Nutzer-ID eines Belegs (`created_by`, §5.11). Unbekannte
 * oder fehlende ID: „–“.
 */
export const kuerzelZuNutzer = (users, userId) => {
  const nutzer = (users || []).find((u) => u.id === userId);
  if (!nutzer) return '–';
  return vertreterKuerzel(nutzer);
};
