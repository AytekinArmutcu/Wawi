/**
 * Steuersatz eines Belegs — Spiegel von `backend/utils/tax.py::resolve_tax_case`
 * (AUDIT.md #17). Bei Änderungen beide Seiten anfassen (CLAUDE.md §7).
 *
 * Der Server ist die Wahrheit: Angebot, Auftragsbestätigung und Rechnung
 * bekommen ihre Summen aus `utils/tax.document_totals` bzw.
 * `utils/pricing.recalculate_totals`. Diese Datei gibt es nur für die
 * **Sofortanzeige** im Formular — dort steht noch kein gespeicherter Beleg,
 * aus dem sich der Satz ablesen ließe.
 *
 * Vorher rechneten zehn Stellen im Frontend fest `subtotal * 0.19`. Ein
 * steuerfreier Kunde sah am Bildschirm eine Mehrwertsteuer, die weder auf dem
 * Angebots-PDF noch auf der Rechnung auftaucht.
 */

/** Regelsatz in Prozent, wenn nichts dagegen spricht. */
export const REGELSATZ = 19;

/**
 * Steuersatz in Prozent für einen Kunden.
 *
 * Die Backend-Regel ist zweistufig: `is_vat_free` entscheidet **ob**
 * steuerfrei, das Land der Rechnungsanschrift nur noch **welche** Befreiung
 * (innergemeinschaftlich, Ausfuhr, sonstige). Für den Satz zählt allein die
 * erste Stufe — alle drei Fälle sind 0 %. Deshalb braucht diese Spiegelung
 * die Länderliste nicht.
 *
 * @param {object|null|undefined} kunde Kundendatensatz oder nichts
 * @returns {number} 19 oder 0
 */
export const taxRateForCustomer = (kunde) => (kunde?.is_vat_free ? 0 : REGELSATZ);

/** Derselbe Satz als Faktor (0.19 / 0). */
export const taxFactorForCustomer = (kunde) => taxRateForCustomer(kunde) / 100;

/**
 * Beschriftung der Steuerzeile — „MwSt. (19%)" bzw. „MwSt." ohne Prozentsatz.
 * Ein Prozentsatz von 0 in Klammern liest sich wie ein Fehler.
 */
export const taxLabelForCustomer = (kunde) => {
  const satz = taxRateForCustomer(kunde);
  return satz > 0 ? `MwSt. (${satz}%)` : 'MwSt.';
};

/**
 * Steuerfaktor aus einem bereits geladenen Beleg.
 *
 * Auf einer Detailseite ist der Server schon befragt worden: `subtotal` und
 * `tax_amount` stehen am Beleg. Statt die Regel ein zweites Mal nachzubauen,
 * liest diese Funktion die Antwort ab. Die Regel ist binär (19 % oder
 * steuerfrei), deshalb genügt „steht dort überhaupt eine Steuer".
 *
 * @param {object|null|undefined} beleg Angebot, AB oder Rechnung
 * @returns {number} 0.19 oder 0
 */
export const taxFactorFromDocument = (beleg) => {
  const netto = Number(beleg?.subtotal);
  const steuer = Number(beleg?.tax_amount);
  if (Number.isFinite(netto) && netto > 0 && Number.isFinite(steuer)) {
    return steuer < 0.005 ? 0 : REGELSATZ / 100;
  }
  return REGELSATZ / 100;
};

/** Beschriftung passend zu einem geladenen Beleg. */
export const taxLabelFromDocument = (beleg) =>
  (taxFactorFromDocument(beleg) > 0 ? `MwSt. (${REGELSATZ}%)` : 'MwSt.');
