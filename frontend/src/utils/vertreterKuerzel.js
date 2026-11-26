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
/**
 * Der Verkäufer eines Angebots oder einer AB (seit 2026-11-26, CLAUDE.md
 * §5.11): `seller_id`, den der Server beim Lesen auch für Altbestand ohne
 * Feld füllt; fehlt er doch, der Anleger.
 */
export const verkaeuferId = (beleg) => beleg?.seller_id || beleg?.created_by || null;

/** Vor- und Nachname eines Eintrags der Mitarbeiterliste, sonst leer. */
export const mitarbeiterName = (nutzer) =>
  `${nutzer?.first_name || ''} ${nutzer?.last_name || ''}`.trim();

/**
 * `title` des Kürzels: der Name aus der Mitarbeiterliste, sonst der Name vom
 * Server (`seller_name`). Bis 2026-11-26 die E-Mail-Adresse – die schlanke
 * Liste (`GET /users/lookup`) führt keine mehr.
 */
export const verkaeuferTitel = (users, beleg) =>
  mitarbeiterName((users || []).find((u) => u.id === verkaeuferId(beleg))) || beleg?.seller_name || '';

/** `title` des Kürzels zur Nutzer-ID eines Belegs: der Name, sonst leer. */
export const nutzerTitel = (users, userId) =>
  mitarbeiterName((users || []).find((u) => u.id === userId));

/**
 * Das Kürzel zur Nutzer-ID: aus der Mitarbeiterliste. Die schlanke Liste
 * bringt es fertig vom Server (`kuerzel`, dieselbe Regel); ein Eintrag ohne
 * Feld wird hier gebildet. Unbekannt oder leer: „–“.
 */
export const kuerzelZuNutzer = (users, userId) => {
  const nutzer = (users || []).find((u) => u.id === userId);
  if (!nutzer) return '–';
  const kuerzel = typeof nutzer.kuerzel === 'string' ? nutzer.kuerzel : vertreterKuerzel(nutzer);
  return kuerzel || '–';
};
