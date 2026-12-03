import React from 'react';
import { EyeOff, Folder, Settings, Zap } from 'lucide-react';

const AKTIV = 'bg-[#86154B] text-white';
const INAKTIV = 'bg-gray-100 text-gray-700 hover:bg-gray-200';

/**
 * Ordnerleiste einer Belegübersicht: „Alle", „Ohne Ordner" und je Ordner ein
 * Chip mit Anzahl (nach dem wirksamen Ordner, `ordnerRegel`). Am Chip ein
 * Blitz bei einer Regel, ein durchgestrichenes Auge bei „ausblenden" und -
 * nur wer den Ordner verwalten darf - ein Zahnrad, das den Ordner-Dialog
 * öffnet (dort auch Löschen).
 *
 * Darunter, nur unter „Alle" ohne Suche: „N in ausgeblendeten Ordnern ·
 * anzeigen" bzw. „· ausblenden".
 *
 * `ordner` ist das Ergebnis von `useOrdner`, `ausgeblendet` die Zahl aus
 * `ordner.filtern(...)`.
 */
export function OrdnerLeiste({ ordner, ausgeblendet = 0 }) {
  const {
    ordner: liste, filter, setFilter, zaehler, darfVerwalten, dialogOeffnen,
    ausgeblendeteZeigen, setAusgeblendeteZeigen,
  } = ordner;

  return (
    <div className="space-y-1" data-testid="ordner-leiste">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setFilter('all')}
          className={`px-4 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${filter === 'all' ? AKTIV : INAKTIV}`}
          data-testid="folder-filter-all"
        >
          Alle ({zaehler.all})
        </button>
        <button
          type="button"
          onClick={() => setFilter('none')}
          className={`px-4 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${filter === 'none' ? AKTIV : INAKTIV}`}
          data-testid="folder-filter-none"
        >
          Ohne Ordner ({zaehler.none})
        </button>
        {liste.map((o) => {
          const aktiv = filter === o.id;
          const hatRegel = Boolean(o.regel_art) && (o.regel_werte || []).length > 0;
          return (
            <div
              key={o.id}
              className={`inline-flex items-stretch rounded-lg overflow-hidden text-sm font-medium transition-colors ${aktiv ? AKTIV : INAKTIV}`}
              style={aktiv ? {} : { borderLeft: `4px solid ${o.color || '#3B82F6'}` }}
            >
              <button
                type="button"
                onClick={() => setFilter(o.id)}
                className="px-4 py-2 flex items-center gap-2 whitespace-nowrap"
                data-testid={`folder-filter-${o.id}`}
              >
                <Folder className="h-4 w-4" />
                {o.name}
                {o.is_public && <span className="text-[10px] uppercase tracking-wide opacity-70">öffentlich</span>}
                {hatRegel && (
                  <Zap className="h-3.5 w-3.5" aria-label="Automatisch einsortieren" data-testid={`folder-regel-${o.id}`} />
                )}
                {o.ausblenden && (
                  <EyeOff className="h-3.5 w-3.5" aria-label="In „Alle“ ausgeblendet" data-testid={`folder-ausblenden-${o.id}`} />
                )}
                <span>({zaehler.je[o.id] || 0})</span>
              </button>
              {darfVerwalten(o) && (
                <button
                  type="button"
                  onClick={() => dialogOeffnen(o)}
                  className="pr-3 pl-1 flex items-center opacity-70 hover:opacity-100"
                  title="Ordner bearbeiten"
                  aria-label={`Ordner „${o.name}“ bearbeiten`}
                  data-testid={`folder-settings-${o.id}`}
                >
                  <Settings className="h-4 w-4" />
                </button>
              )}
            </div>
          );
        })}
      </div>
      {ausgeblendet > 0 && filter === 'all' && (
        <p className="text-xs text-gray-500" data-testid="ordner-ausgeblendet-hinweis">
          {ausgeblendet} in ausgeblendeten Ordnern ·{' '}
          <button
            type="button"
            onClick={() => setAusgeblendeteZeigen(!ausgeblendeteZeigen)}
            className="text-[#86154B] underline-offset-2 hover:underline"
            data-testid="ordner-ausgeblendet-umschalten"
          >
            {ausgeblendeteZeigen ? 'ausblenden' : 'anzeigen'}
          </button>
        </p>
      )}
    </div>
  );
}

export default OrdnerLeiste;
