/**
 * Die Bestellnummern einer Auftragsbestätigung (seit 2026-11-26, CLAUDE.md
 * §5.5e): eine AB je Angebot, weitere Bestellungen desselben Angebots hängen
 * in `order_numbers` (Liste). Bestand ohne Liste: `order_number`.
 */
export const bestellnummern = (ab) => {
  const liste = Array.isArray(ab?.order_numbers) ? ab.order_numbers.filter(Boolean) : [];
  if (liste.length) return liste;
  const eine = ab?.order_number || ab?.purchase_order_number;
  return eine ? [eine] : [];
};

/** Für Anzeige und Suche: die Nummern mit Komma, leer ohne Bestellung. */
export const bestellnummernText = (ab) => bestellnummern(ab).join(', ');
