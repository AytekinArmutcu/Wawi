/**
 * ISO-Kalenderwochen.
 *
 * Das Lager rechnet in Kalenderwochen: geplante Auslagerungen, Liefertermine,
 * Nachbestellungen. Die Rechnung lag mehrfach kopiert im Projekt (PacklistTab,
 * LagerPickModal) — sie steht jetzt hier.
 */

/** Aktuelle ISO-Kalenderwoche samt zugehörigem ISO-Jahr. */
export const getCurrentIsoWeek = () => {
  const now = new Date();
  const tmp = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  tmp.setDate(tmp.getDate() + 3 - ((tmp.getDay() + 6) % 7));
  const week1 = new Date(tmp.getFullYear(), 0, 4);
  const week = 1 + Math.round(((tmp - week1) / 86400000 - 3 + ((week1.getDay() + 6) % 7)) / 7);
  return { week, year: tmp.getFullYear() };
};

/** Montag 08:00 (lokal) der angegebenen ISO-Kalenderwoche. */
export const mondayOfIsoWeek = (week, year) => {
  // Der 4. Januar liegt per Definition immer in KW 1.
  const jan4 = new Date(year, 0, 4);
  const mondayOfWeek1 = new Date(jan4);
  mondayOfWeek1.setDate(jan4.getDate() - ((jan4.getDay() + 6) % 7));
  const target = new Date(mondayOfWeek1);
  target.setDate(mondayOfWeek1.getDate() + (week - 1) * 7);
  target.setHours(8, 0, 0, 0);
  return target;
};
