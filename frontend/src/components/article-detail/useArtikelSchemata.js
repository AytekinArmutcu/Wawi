import { useCallback, useEffect, useState } from 'react';
import { loadTemplateSchema } from '../shared/templateSchema';
import { schemaSchluessel } from './artikelSuche';

/**
 * Die Template-Schemata der Artikel eines Produkts, einmal je Template und
 * Version geladen. Liefert `schemaFuer(variant)` für Klartext in Anzeige und
 * Suche (`artikelSuche.js`); `null`, solange nicht geladen oder ohne Template.
 *
 * Genutzt von den Reitern „Artikel“ und „Historie“. `loadTemplateSchema`
 * cached, `TemplateValuesDisplay` greift auf denselben Cache.
 *
 * Der Effekt hängt an den Schlüsseln als Text, nicht am Array: ein Aufrufer,
 * der bei jedem Rendern eine neue Liste reicht (`variants = []` als
 * Standardwert), ließe ihn sonst ohne Ende neu laden und rendern.
 */
export default function useArtikelSchemata(variants, apiClient) {
  const [schemata, setSchemata] = useState({});
  const schluessel = [...new Set((variants || []).map(schemaSchluessel).filter(Boolean))].sort().join('|');

  useEffect(() => {
    let aktiv = true;
    Promise.all((schluessel ? schluessel.split('|') : []).map(async (k) => {
      const [id, version] = k.split(':');
      return [k, await loadTemplateSchema(apiClient, id, version === 'latest' ? null : version)];
    })).then((paare) => { if (aktiv) setSchemata(Object.fromEntries(paare)); });
    return () => { aktiv = false; };
  }, [schluessel, apiClient]);

  return useCallback((variant) => schemata[schemaSchluessel(variant)] || null, [schemata]);
}
