import React, { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, Search } from 'lucide-react';
import { druckText, filterArtikel, masseText, materialText, merkmaleKurz } from './artikelSuche';

/**
 * Durchsuchbare Auswahl eines Artikels (Reiter „Historie“, seit 2026-10-12).
 *
 * Vorher ein `<select>` mit den nackten Nummern; bei vielen Artikeln war der
 * gesuchte nur über Scrollen zu finden, und gleich große Artikel waren nicht
 * zu unterscheiden. Die Suche ist dieselbe wie im Reiter „Artikel“
 * (`filterArtikel`): Nummer, Maße, Material, Druck und Template-Werte im
 * Klartext, jedes Wort muss vorkommen. Jede Option zeigt Nummer, Maße und
 * darunter Material, Druck und Merkmale.
 *
 * Tastatur: Pfeile wählen vor, Enter übernimmt, Escape schließt. Ohne
 * Suchbegriff steht „Alle Artikel“ oben; mit Suchbegriff übernimmt Enter den
 * ersten Treffer.
 */
const ArtikelAuswahl = ({
  variants, value, onChange, schemaFuer = () => null, resolveProperty = (v) => v,
  testId = 'artikel-auswahl',
}) => {
  const [offen, setOffen] = useState(false);
  const [suche, setSuche] = useState('');
  const [markiert, setMarkiert] = useState(0);
  const rahmen = useRef(null);
  const listeId = useId();

  const treffer = filterArtikel(variants, suche, { schemaFuer, resolveProperty });
  const eintraege = suche.trim() ? treffer : [{ alle: true }, ...treffer];
  const gewaehlt = (variants || []).find((v) => v.id === value);

  useEffect(() => {
    if (!offen) return undefined;
    const draussen = (e) => { if (rahmen.current && !rahmen.current.contains(e.target)) setOffen(false); };
    document.addEventListener('mousedown', draussen);
    return () => document.removeEventListener('mousedown', draussen);
  }, [offen]);

  const schliessen = () => { setOffen(false); setSuche(''); setMarkiert(0); };
  const waehlen = (eintrag) => {
    if (!eintrag) return;
    onChange(eintrag.alle ? '' : eintrag.variant.id);
    schliessen();
  };
  const taste = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setMarkiert((m) => Math.min(m + 1, eintraege.length - 1)); }
    if (e.key === 'ArrowUp') { e.preventDefault(); setMarkiert((m) => Math.max(m - 1, 0)); }
    if (e.key === 'Enter') { e.preventDefault(); waehlen(eintraege[markiert]); }
    if (e.key === 'Escape') { e.preventDefault(); schliessen(); }
  };
  const optionId = (i) => `${listeId}-option-${i}`;

  return (
    <div className="relative" ref={rahmen}>
      <button type="button" onClick={() => (offen ? schliessen() : setOffen(true))}
        aria-haspopup="listbox" aria-expanded={offen} data-testid={testId}
        className="flex min-w-[16rem] items-center justify-between gap-3 rounded-md border bg-white px-3 py-2 text-left text-sm text-gray-900">
        <span className="truncate">
          {gewaehlt
            ? [gewaehlt.article_number_7 || gewaehlt.name || gewaehlt.id, masseText(gewaehlt)].filter(Boolean).join(' · ')
            : 'Alle Artikel'}
        </span>
        <ChevronDown className="h-4 w-4 shrink-0 text-gray-500" />
      </button>

      {offen && (
        <div className="absolute left-0 z-20 mt-1 w-[30rem] max-w-[90vw] rounded-md border bg-white shadow-lg">
          <div className="border-b p-2">
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input autoFocus value={suche} onKeyDown={taste}
                onChange={(e) => { setSuche(e.target.value); setMarkiert(0); }}
                placeholder="Nummer, Maß, Material oder Merkmal …"
                role="combobox" aria-expanded aria-controls={listeId} aria-autocomplete="list"
                aria-activedescendant={eintraege.length ? optionId(markiert) : undefined}
                className="w-full rounded-md border py-1.5 pl-8 pr-2 text-sm" data-testid={`${testId}-suche`} />
            </div>
            {suche.trim() && (
              <p className="mt-1 px-1 text-xs text-gray-500" data-testid={`${testId}-anzahl`}>
                {treffer.length ? `${treffer.length} von ${(variants || []).length} Artikeln` : 'Kein Artikel passt zu dieser Suche'}
              </p>
            )}
          </div>
          <ul id={listeId} role="listbox" className="max-h-72 overflow-y-auto py-1">
            {eintraege.map((eintrag, i) => {
              const ausgewaehlt = eintrag.alle ? !value : eintrag.variant.id === value;
              const v = eintrag.variant;
              const zeile2 = v && [materialText(v, resolveProperty), druckText(v, resolveProperty),
                merkmaleKurz(v, schemaFuer(v))].filter(Boolean).join(' · ');
              return (
                <li key={eintrag.alle ? 'alle' : v.id} id={optionId(i)} role="option" aria-selected={ausgewaehlt}
                  onMouseDown={(e) => e.preventDefault()} onClick={() => waehlen(eintrag)}
                  onMouseEnter={() => setMarkiert(i)}
                  data-testid={eintrag.alle ? `${testId}-alle` : `${testId}-option-${v.id}`}
                  className={`flex cursor-pointer gap-2 px-3 py-2 text-sm ${i === markiert ? 'bg-[#86154B]/10' : ''}`}>
                  <Check className={`mt-0.5 h-4 w-4 shrink-0 ${ausgewaehlt ? 'text-[#86154B]' : 'invisible'}`} />
                  {eintrag.alle ? (
                    <span className="text-gray-700">Alle Artikel</span>
                  ) : (
                    <span className="min-w-0 flex-1">
                      <span className="flex justify-between gap-3">
                        <span className="font-medium text-gray-900">{v.article_number_7 || v.name || v.id}</span>
                        <span className="tabular-nums text-gray-500">{masseText(v)}</span>
                      </span>
                      {zeile2 && <span className="block truncate text-xs text-gray-500" title={zeile2}>{zeile2}</span>}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
};

export default ArtikelAuswahl;
