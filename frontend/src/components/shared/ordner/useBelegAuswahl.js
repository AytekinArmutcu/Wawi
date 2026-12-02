import { useCallback, useEffect, useMemo, useState } from 'react';

/**
 * Häkchen-Auswahl einer Belegübersicht, für „mehrere Belege auf einmal
 * verschieben" (seit 2026-12-02).
 *
 * `sichtbareIds` sind die Zeilen, die gerade ein Häkchen tragen. Das
 * Kopfhäkchen wählt genau diese; fällt eine Zeile aus der Ansicht (Filter,
 * Suche, eingeklappte Gruppe, neu geladen), fällt sie auch aus der Auswahl.
 * Eine leere Liste (etwa im Kombinier-Modus) leert die Auswahl.
 */
export function useBelegAuswahl(sichtbareIds) {
  const ids = useMemo(() => [...new Set((sichtbareIds || []).filter(Boolean))], [sichtbareIds]);
  const schluessel = ids.join('|');
  const [gewaehlt, setGewaehlt] = useState(() => new Set());

  useEffect(() => {
    const sichtbar = new Set(schluessel ? schluessel.split('|') : []);
    setGewaehlt((vorher) => {
      const nachher = new Set([...vorher].filter((id) => sichtbar.has(id)));
      return nachher.size === vorher.size ? vorher : nachher;
    });
  }, [schluessel]);

  const umschalten = useCallback((id) => {
    setGewaehlt((vorher) => {
      const nachher = new Set(vorher);
      if (nachher.has(id)) nachher.delete(id); else nachher.add(id);
      return nachher;
    });
  }, []);

  const anzahlSichtbarGewaehlt = ids.filter((id) => gewaehlt.has(id)).length;
  const alle = ids.length > 0 && anzahlSichtbarGewaehlt === ids.length;
  const teilweise = anzahlSichtbarGewaehlt > 0 && !alle;

  const alleUmschalten = useCallback(() => {
    setGewaehlt(alle ? new Set() : new Set(ids));
  }, [alle, ids]);

  const leeren = useCallback(() => setGewaehlt(new Set()), []);

  return {
    gewaehlt,
    ids: [...gewaehlt],
    anzahl: gewaehlt.size,
    istGewaehlt: (id) => gewaehlt.has(id),
    umschalten,
    alle,
    teilweise,
    alleUmschalten,
    leeren,
  };
}

export default useBelegAuswahl;
