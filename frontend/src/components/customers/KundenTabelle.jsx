import React from 'react';

import { nameZeilen, kundenOrt } from './kundenAnzeige';

const KOPF = 'px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider';
const ZELLE = 'px-6 py-4 text-sm';

const Art = ({ kunde }) => {
  if (kunde.is_internal_warehouse) {
    return (
      <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-[#86154B] text-white font-medium whitespace-nowrap"
        title="Systemdatensatz für das eigene Lager – auswählbar wie ein Kunde, damit Ware direkt eingelagert werden kann">
        Eigenes Lager
      </span>
    );
  }
  if (kunde.customer_type === 'interessent') {
    return <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-100 text-amber-700 font-medium">Interessent</span>;
  }
  return <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-green-100 text-green-700 font-medium">Kunde</span>;
};

/**
 * Eine Seite der Kundenliste als Tabelle (seit 2026-11-24, vorher Karten).
 * Ein Klick auf die Zeile öffnet den Kunden, im Löschmodus wählt er ihn aus.
 */
const KundenTabelle = ({
  kunden, laedt, loeschModus, auswahl, alleAufSeite,
  onZeile, onAuswahl, onSeiteAuswaehlen,
}) => (
  <div className="card">
    <div className="overflow-x-auto">
      <table
        className={`min-w-full divide-y divide-gray-200 transition-opacity ${laedt ? 'opacity-50' : ''}`}
        aria-busy={laedt ? 'true' : 'false'}
        data-testid="customers-table"
      >
        <thead className="bg-gray-50">
          <tr>
            {loeschModus && (
              <th className="px-6 py-3 text-left w-12">
                <input
                  type="checkbox"
                  aria-label="Alle Kunden auf dieser Seite auswählen"
                  checked={alleAufSeite}
                  onChange={onSeiteAuswaehlen}
                  className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                  data-testid="customers-select-page"
                />
              </th>
            )}
            <th className={KOPF}>Nummer</th>
            <th className={KOPF}>Kunde</th>
            <th className={KOPF}>Ort</th>
            <th className={KOPF}>Art</th>
            <th className={KOPF}>Status</th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-200">
          {kunden.map((kunde) => {
            const { haupt, neben } = nameZeilen(kunde);
            const gewaehlt = auswahl.includes(kunde.id);
            return (
              <tr
                key={kunde.id}
                onClick={() => (loeschModus ? onAuswahl(kunde.id) : onZeile(kunde.id))}
                className={`cursor-pointer hover:bg-gray-50 transition-colors ${gewaehlt ? 'bg-blue-50' : ''}`}
                data-testid={`customer-row-${kunde.id}`}
              >
                {loeschModus && (
                  <td className="px-6 py-4 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      aria-label={`${haupt || kunde.customer_number} auswählen`}
                      checked={gewaehlt}
                      onChange={() => onAuswahl(kunde.id)}
                      className="h-4 w-4 rounded border-gray-300 cursor-pointer"
                      data-testid={`customer-select-${kunde.id}`}
                    />
                  </td>
                )}
                <td className={`${ZELLE} whitespace-nowrap text-gray-900`}>{kunde.customer_number}</td>
                <td className={ZELLE}>
                  <div className="font-semibold text-gray-900">{haupt || '–'}</div>
                  {neben && <div className="text-xs text-gray-500">{neben}</div>}
                </td>
                <td className={`${ZELLE} text-gray-700`}>{kundenOrt(kunde)}</td>
                <td className={`${ZELLE} whitespace-nowrap`}><Art kunde={kunde} /></td>
                <td className={`${ZELLE} whitespace-nowrap`}>
                  <span className={`badge ${kunde.is_active ? 'badge-success' : 'badge-error'}`}>
                    {kunde.is_active ? 'Aktiv' : 'Inaktiv'}
                  </span>
                </td>
              </tr>
            );
          })}
          {kunden.length === 0 && (
            <tr>
              <td colSpan={loeschModus ? 6 : 5} className="px-6 py-8 text-center text-sm text-gray-500">
                Keine Kunden gefunden.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  </div>
);

export default KundenTabelle;
