/**
 * Meldung nach „Einkaufsanfrage → Angebot“, wenn Positionen keinen
 * Verkaufspreis haben (seit 2026-11-25, CLAUDE.md §5.1b).
 *
 * Der Server legt sie mit Preis 0 an – nie mit dem Einkaufspreis – und nennt
 * sie in `positions_without_price`. Den VK trägt man im Angebot ein; vorher
 * sperrt der Server Freigabe, Versand und Auftragsbestätigung.
 *
 * Liefert die Toast-Daten oder `null`.
 */
export function meldungOhneVerkaufspreis(antwort) {
  const positionen = antwort?.positions_without_price || [];
  if (positionen.length === 0) return null;
  const nummer = antwort.quote_number ? ` ${antwort.quote_number}` : '';
  return {
    title: 'Verkaufspreis fehlt',
    description: `Im Angebot${nummer} fehlt der Verkaufspreis für Position ${positionen.join(', ')}. `
      + 'Bitte dort eintragen – vorher lässt es sich nicht freigeben oder versenden.',
    variant: 'destructive',
    duration: 10000,
  };
}
