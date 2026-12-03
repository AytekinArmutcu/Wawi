import { matchesCreatorFilter } from '../../shared/CreatorFilter';
import { anzeigeWort } from '../../shared/belegStatus';

/**
 * Filter der Verkaufsanfragen, getrennt in Suche und übrige Filter.
 *
 * Die Ordner-Chips zählen über die Liste nach allen Filtern **außer** der
 * Suche (`useOrdner` → `zaehlBelege`, gebildet in `useSalesInquiries`); die
 * Tabelle (`InquiryListView`) wendet beides an. Eine Stelle, damit beide
 * nicht auseinanderlaufen.
 */

/** Status (Wort der Pille, `belegStatus.belegAnzeige`) und Ersteller. */
export function anfrageImFilter(inquiry, { statusFilter = 'all', creatorFilters = [], vorgaenge = {} } = {}) {
  const statusMatch = statusFilter === 'all'
    || anzeigeWort(vorgaenge, inquiry, 'Anfrage') === statusFilter;
  const creatorMatch = matchesCreatorFilter(creatorFilters, inquiry.created_by);
  return statusMatch && creatorMatch;
}

/** Suche über Anfragenummer und Kundenname; leer trifft alles. */
export function anfrageTrifftSuche(inquiry, searchTerm) {
  if (!searchTerm) return true;
  const term = searchTerm.toLowerCase();
  return Boolean(
    inquiry.inquiry_number?.toLowerCase().includes(term)
    || inquiry.customer_name?.toLowerCase().includes(term),
  );
}
