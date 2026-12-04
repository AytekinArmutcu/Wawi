/**
 * Wort und Farbe der Status in Lager und Logistik – die einzige Stelle
 * (seit 2026-12-04).
 *
 * Pickliste, Warenausgang, Fracht und Lieferschein haben eigene Statussätze
 * mit eigenen Schlüsseln. Bis 2026-12-04 legte jede Seite ihre Farben selbst
 * fest: „Abgeholt" war im Warenausgang grün und in der Fracht blau, „Wird
 * verpackt" war blau, obwohl Blau bei den Belegen „liegt bei anderen" heißt,
 * und Fracht und Lieferschein zeigten den Schlüssel („angemeldet") statt des
 * Worts.
 *
 * Die Töne sind dieselben wie bei den Belegen (`belegStatus.TON`), mit
 * derselben Bedeutung: Gelb wartet bei uns, Grün ist fertig, Blau liegt bei
 * anderen, Lila ist Ware unterwegs oder da, Grau ist Entwurf bzw. abgelegt.
 * **Gleiches Wort, gleiche Farbe**: „Versendet" ist blau wie am Beleg,
 * „Zugestellt" lila gefüllt wie „Geliefert".
 */
import { TON } from './belegStatus';

/** `packing_items.status` */
export const PICKLISTE = {
  offen: ['Offen', 'gelb'],
  in_verpackung: ['Wird verpackt', 'gelb_mittel'],
  fertig: ['Fertig', 'gruen'],
  versendet: ['Versendet', 'blau'],
};

/** `registered_freight.outgoing_status` */
export const WARENAUSGANG = {
  packed: ['Kommissioniert', 'gelb'],
  labeled: ['Palettenschein beklebt', 'gelb_mittel'],
  ready: ['Bereit zur Abholung', 'gruen'],
  picked_up: ['Abgeholt', 'lila'],
};

/** `registered_freight.status` */
export const FRACHT = {
  angemeldet: ['Angemeldet', 'blau'],
  abgeholt: ['Abgeholt', 'lila'],
  zugestellt: ['Zugestellt', 'lila_voll'],
};

/** `delivery_notes.status` */
export const LIEFERSCHEIN = {
  entwurf: ['Entwurf', 'grau'],
  erstellt: ['Erstellt', 'gruen'],
  gedruckt: ['Gedruckt', 'grau_voll'],
};

/** Anzeigewort; ein unbekannter Status bleibt, wie er ist. */
export const logistikLabel = (satz, status) => satz[status]?.[0] ?? (status || '');

/** Tailwind-Klassen der Pille; ein unbekannter Status steht grau da. */
export const logistikKlasse = (satz, status) => TON[satz[status]?.[1]] ?? TON.grau;

/**
 * Die Filterkacheln über den Listen (Zahl, Symbol, Wort) im selben Farbton
 * wie die Pille, aber blasser – sie sind Schaltflächen, keine Status.
 * `{ flaeche, symbol, zahl, wort, punkt }`.
 */
const KACHEL = {
  grau: { flaeche: 'bg-gray-100', symbol: 'text-gray-600', zahl: 'text-gray-700', wort: 'text-gray-600', punkt: 'bg-gray-500' },
  grau_voll: { flaeche: 'bg-gray-200', symbol: 'text-gray-700', zahl: 'text-gray-800', wort: 'text-gray-700', punkt: 'bg-gray-600' },
  gelb: { flaeche: 'bg-yellow-50', symbol: 'text-yellow-600', zahl: 'text-yellow-800', wort: 'text-yellow-700', punkt: 'bg-yellow-400' },
  gelb_mittel: { flaeche: 'bg-yellow-200', symbol: 'text-yellow-700', zahl: 'text-yellow-900', wort: 'text-yellow-800', punkt: 'bg-yellow-600' },
  gruen: { flaeche: 'bg-green-50', symbol: 'text-green-600', zahl: 'text-green-700', wort: 'text-green-600', punkt: 'bg-green-500' },
  blau: { flaeche: 'bg-blue-50', symbol: 'text-blue-600', zahl: 'text-blue-700', wort: 'text-blue-600', punkt: 'bg-blue-500' },
  lila: { flaeche: 'bg-purple-50', symbol: 'text-purple-600', zahl: 'text-purple-700', wort: 'text-purple-600', punkt: 'bg-purple-500' },
  lila_voll: { flaeche: 'bg-purple-100', symbol: 'text-purple-700', zahl: 'text-purple-800', wort: 'text-purple-700', punkt: 'bg-purple-600' },
};

/** Farben der Filterkachel eines Status; unbekannt = grau. */
export const logistikKachel = (satz, status) => KACHEL[satz[status]?.[1]] ?? KACHEL.grau;
