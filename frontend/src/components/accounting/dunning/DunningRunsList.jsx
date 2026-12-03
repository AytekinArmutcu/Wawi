import React from 'react';
import { Download } from 'lucide-react';
import { LEVEL_COLORS, LEVEL_LABELS, datumText, laeufeNachKunde } from './mahnlauf';

/**
 * Die Mahnläufe, je Kunde (CLAUDE.md §5.6c): Datum, Stufe (die höchste im
 * Lauf), Rechnungen und der Brief als PDF. Unabhängig von der Arbeitsliste –
 * ein Kunde, der inzwischen bezahlt hat, behält hier seine Briefe.
 */
const DunningRunsList = ({ laeufe, onPdf }) => {
  const gruppen = laeufeNachKunde(laeufe);
  return (
    <div className="card" data-testid="dunning-runs">
      <div className="card-header">
        <h3 className="card-title">Mahnläufe</h3>
      </div>
      <div className="card-body p-0 overflow-x-auto">
        {gruppen.length === 0 ? (
          <div className="text-sm text-gray-500 px-4 py-6" data-testid="no-dunning-runs">Noch keine Mahnläufe.</div>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Datum</th>
                <th>Stufe</th>
                <th>Rechnungen</th>
                <th>Brief</th>
              </tr>
            </thead>
            <tbody>
              {gruppen.map((g) => (
                <React.Fragment key={g.schluessel}>
                  <tr className="bg-gray-50" data-testid={`dunning-runs-customer-${g.schluessel}`}>
                    <td colSpan={4} className="text-sm font-semibold">{g.customer_name || 'Unbekannter Kunde'}</td>
                  </tr>
                  {g.laeufe.map((lauf) => (
                    <tr key={lauf.id} data-testid={`dunning-run-${lauf.id}`}>
                      <td className="text-sm">{datumText(lauf.run_date)}</td>
                      <td>
                        <span className={`inline-flex text-xs px-2 py-0.5 rounded-full font-medium ${LEVEL_COLORS[lauf.level] || 'bg-gray-100'}`}>
                          {LEVEL_LABELS[lauf.level] || lauf.level}
                        </span>
                      </td>
                      <td className="text-sm font-mono">{(lauf.invoice_numbers || []).join(', ') || '-'}</td>
                      <td>
                        <button type="button" onClick={() => onPdf?.(lauf)} className="btn btn-sm btn-secondary"
                          title="Mahnbrief PDF" data-testid={`dunning-run-pdf-${lauf.id}`}>
                          <Download className="h-3 w-3" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </React.Fragment>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};

export default DunningRunsList;
