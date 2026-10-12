/**
 * Fehler beim Laden einer Liste melden statt verschlucken (AUDIT.md #138).
 *
 * Mehrere Seiten luden ihre Auswahllisten (Lieferanten, Produkteinstellungen,
 * Handelsvertreter …) mit `.catch(() => {})`. Scheiterte das, blieb das
 * Dropdown leer oder die Werte roh — ohne jeden Hinweis, und niemand wusste,
 * ob es die Einträge nicht gibt oder ob sie nur nicht geladen wurden.
 *
 *   apiClient.get('/suppliers').then(…).catch(ladefehler(toast, 'Lieferanten'));
 *
 * In einem `Promise.all` braucht ein Nachschlageabruf einen Ersatzwert, sonst
 * reißt ein einzelner Fehler das Laden der ganzen Seite mit (bis 2026-10-12
 * standen so die Verkaufsanfragen leer da, sobald die Produkteinstellungen
 * fehlten). Der dritte Parameter ist dieser Ersatz:
 *
 *   apiClient.get('/product-settings').catch(ladefehler(toast, 'Produkteinstellungen', { data: null }))
 *
 * Bewusst ohne Import, damit `backend/tests/test_ladefehler.py` die Datei
 * direkt in Node laden kann.
 */
export const ladefehler = (toast, was, ersatz) => (fehler) => {
  const status = fehler?.response?.status;
  // 401 meldet `apiClient` bereits ab und leitet auf die Anmeldung um.
  if (status === 401) return ersatz;
  toast({
    title: 'Laden fehlgeschlagen',
    description: status === 403
      ? `${was}: keine Berechtigung zum Anzeigen.`
      : `${was} konnten nicht geladen werden. Bitte die Seite neu laden.`,
    variant: 'destructive',
  });
  return ersatz;
};
