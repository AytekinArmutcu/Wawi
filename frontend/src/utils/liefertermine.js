/**
 * Liefertermin einer Bestellung aus ihrem Versanddatum (CLAUDE.md §5.5f).
 *
 * **Gespiegelt** mit `backend/utils/liefertermine.py::liefertermin` – beide
 * Seiten gleich halten. Der Server entscheidet: er rechnet die Termine beim
 * Anlegen und bei „Bestellt“ selbst und zieht einen automatischen
 * Liefertermin beim Speichern nach. Die Detailseite schlägt ihn hier nur vor,
 * damit im Formular schon steht, was nach dem Speichern gilt.
 *
 * Regel: Freitag der Woche nach dem Versanddatum. Bei einem Versandmontag
 * (so rechnet die Automatik) sind das 11 Tage; ein von Hand gesetzter Tag
 * mitten in der Woche zählt vom Montag seiner Woche aus.
 */

const TAG_MS = 86400000;

/** Vom Montag der Versandwoche bis zum Freitag der Folgewoche. */
export const LIEFERTERMIN_TAGE = 11;

/**
 * Liefertermin als `JJJJ-MM-TT` zu einem Versanddatum (`JJJJ-MM-TT` oder ISO
 * mit Uhrzeit, gelesen werden die ersten zehn Zeichen). `null` ohne lesbares
 * Datum.
 */
export const liefertermin = (versanddatumIso) => {
  const text = typeof versanddatumIso === 'string' ? versanddatumIso.slice(0, 10) : '';
  const teile = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (!teile) return null;
  const [jahr, monat, tag] = [Number(teile[1]), Number(teile[2]), Number(teile[3])];
  // In UTC gerechnet: keine Sommerzeit, die einen Tag verschluckt.
  const versand = new Date(Date.UTC(jahr, monat - 1, tag));
  if (versand.getUTCFullYear() !== jahr || versand.getUTCMonth() !== monat - 1
      || versand.getUTCDate() !== tag) {
    return null;
  }
  const tageSeitMontag = (versand.getUTCDay() + 6) % 7;
  const termin = new Date(versand.getTime() + (LIEFERTERMIN_TAGE - tageSeitMontag) * TAG_MS);
  return termin.toISOString().slice(0, 10);
};
