import React from 'react';

import { zahl } from './produktAnzeige';

const KOPF = 'px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider';
const ZELLE = 'px-6 py-4 text-sm';

/**
 * Eine Seite der Produktliste als Tabelle (seit 2026-11-25). Ein Klick auf
 * die Zeile öffnet das Produkt, im Löschmodus wählt er es aus.
 */
const ProduktTabelle = ({
  produkte, laedt, loeschModus, auswahl, alleAufSeite,
  onZeile, onAuswahl, onSeiteAuswaehlen,
}) => (
  <div className="card">
    <div className="overflow-x-auto">
      <table
        className={`min-w-full divide-y divide-gray-200 transition-opacity ${laedt ? 'opacity-50' : ''}`}
        aria-busy={laedt ? 'true' : 'false'}
        data-testid="produkte-tabelle"
      >
        <thead className="bg-gray-50">
          <tr>
            {loeschModus && (
              <th className="px-6 py-3 text-left w-12">
                <input
                  type="checkbox"
                  aria-label="Alle Produkte auf dieser Seite auswählen"
                  checked={alleAufSeite}
                  onChange={onSeiteAuswaehlen}
                  className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                  data-testid="produkte-seite-auswaehlen"
                />
              </th>
            )}
            <th className={KOPF}>Produkt</th>
            <th className={`${KOPF} text-right`}>Artikel</th>
            <th className={KOPF}>Status</th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {produkte.map((produkt) => {
            const gewaehlt = auswahl.includes(produkt.id);
            const aktiv = produkt.is_active !== false;
            return (
              <tr
                key={produkt.id}
                onClick={() => (loeschModus ? onAuswahl(produkt.id) : onZeile(produkt.id))}
                className={`cursor-pointer hover:bg-gray-50 transition-colors ${gewaehlt ? 'bg-blue-50' : ''}`}
                data-testid={`produkt-zeile-${produkt.id}`}
              >
                {loeschModus && (
                  <td className="px-6 py-4 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={`${produkt.name || 'Produkt'} auswählen`}
                      checked={gewaehlt}
                      onChange={() => onAuswahl(produkt.id)}
                      className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                      data-testid={`produkt-auswahl-${produkt.id}`}
                    />
                  </td>
                )}
                <td className={`${ZELLE} max-w-0 w-full`}>
                  <div className="font-semibold text-gray-900 truncate">{produkt.name || '–'}</div>
                  {produkt.description && (
                    <div className="text-xs text-gray-500 truncate" title={produkt.description}>
                      {produkt.description}
                    </div>
                  )}
                </td>
                <td className={`${ZELLE} whitespace-nowrap text-right text-gray-900 tabular-nums`}>
                  {zahl(produkt.variant_count)}
                </td>
                <td className={`${ZELLE} whitespace-nowrap`}>
                  {aktiv ? (
                    <span className="badge badge-success">Aktiv</span>
                  ) : (
                    <span className="badge badge-error" data-testid={`produkt-inaktiv-${produkt.id}`}>
                      Stillgelegt
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
          {produkte.length === 0 && (
            <tr>
              <td colSpan={loeschModus ? 4 : 3} className="px-6 py-8 text-center text-sm text-gray-500">
                Keine Produkte gefunden.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  </div>
);

export default ProduktTabelle;
