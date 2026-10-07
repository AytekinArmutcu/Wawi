/**
 * Was von der angemeldeten Person im Browser liegen bleibt (AUDIT.md #35).
 *
 * `localStorage.user` enthielt den kompletten Datensatz aus der
 * Login-Antwort — inklusive `email` und `created_at`. Gebraucht wird davon
 * nichts: die Oberfläche entscheidet über `role` und `permissions`, was sie
 * zeigt, und schreibt den Namen an den Beleg. Die E-Mail-Adresse ist zugleich
 * Anmeldekennung; sie unbegrenzt im Browser liegen zu lassen, bringt nichts
 * und kostet im Fall eines XSS genau diese Kennung.
 *
 * **Der Server bleibt die Wahrheit.** Diese Datei entscheidet nur, was
 * zwischen zwei Seitenaufrufen zwischengespeichert wird; jede Rechteprüfung,
 * die zählt, läuft im Backend (CLAUDE.md §5.8).
 */

/** Genau diese Felder werden gespeichert – nichts sonst. */
export const ERLAUBTE_FELDER = ['id', 'role', 'first_name', 'last_name', 'permissions'];

/**
 * Auf die erlaubten Felder reduzieren.
 *
 * Wird **auch beim Start** auf den bereits gespeicherten Wert angewandt, damit
 * eine laufende Sitzung nicht bis zur nächsten Anmeldung die alte, volle
 * Kopie behält.
 */
export const schlankerNutzer = (user) => {
  if (!user || typeof user !== 'object') return null;
  const schlank = {};
  ERLAUBTE_FELDER.forEach((feld) => {
    if (user[feld] !== undefined) schlank[feld] = user[feld];
  });
  return schlank;
};

/** Anzeigename – Vor- und Nachname. Spiegel von `User.full_name` im Backend. */
export const nutzerName = (user) =>
  [user?.first_name, user?.last_name].filter(Boolean).join(' ').trim();

/**
 * Buchstabe(n) für den Avatar.
 *
 * Vorher war das der erste Buchstabe der E-Mail-Adresse. Ohne die Adresse ist
 * der Name die naheliegende Quelle – und die bessere: „AM" sagt mehr als „a".
 * Ist kein Name gepflegt, bleibt die Rolle als Notbehelf.
 */
export const initialen = (user) => {
  const vn = (user?.first_name || '').trim();
  const nn = (user?.last_name || '').trim();
  if (vn && nn) return (vn[0] + nn[0]).toUpperCase();
  if (vn) return vn.substring(0, 2).toUpperCase();
  if (nn) return nn.substring(0, 2).toUpperCase();
  return (user?.role || '?').charAt(0).toUpperCase();
};

/**
 * Hat die angemeldete Person dieses Recht? Dieselbe Regel wie
 * `App.js::hasPermission` (und serverseitig `permissions.user_has_permission`):
 * Admin immer, ohne Rechteobjekt nur Lesen, sonst das Flag selbst.
 *
 * Nur für die Anzeige — ob die Daten kommen, entscheidet der Server.
 */
export const hatRecht = (user, recht) => {
  if (!user) return false;
  if (user.role === 'admin') return true;
  if (!user.permissions) return String(recht).startsWith('can_view_');
  return user.permissions[recht] === true;
};

/** Die gespeicherte Person aus `localStorage`, oder `null`. */
export const angemeldeterNutzer = () => {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null');
  } catch {
    return null; // kein oder kaputter Eintrag: wie nicht angemeldet
  }
};
