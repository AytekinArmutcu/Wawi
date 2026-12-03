import React from 'react';
import { Button } from '../../ui/button';

const CombinationsTable = ({
  combinations, selectedForQuote, setSelectedForQuote,
  transportResults, transportSelectedAddons, standalone, ft, hideValue, alleFrei = false
}) => {
  if (combinations.length === 0) return null;

  return (
    <div className="border rounded-lg overflow-hidden">
      <div className="flex items-center justify-between px-3 py-1.5 bg-gray-50 border-b">
        <span className="text-xs font-medium text-gray-500">
          {standalone ? 'Kombinationen' : 'Im Angebot / PDF'}
        </span>
        <label className="flex items-center gap-1.5 text-xs text-gray-500 cursor-pointer select-none">
          <input type="checkbox" className="h-3.5 w-3.5 rounded"
            checked={selectedForQuote.size === combinations.length}
            onChange={(e) => {
              if (e.target.checked) setSelectedForQuote(new Set(combinations.map((_, i) => i)));
              else setSelectedForQuote(new Set());
            }}
            data-testid="transport-select-all-checkbox"
          />
          Alle
        </label>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm max-md:min-w-[36rem]">
          <thead>
            <tr className="bg-gray-50 border-b">
              <th className="w-8 py-2 px-2"></th>
              <th className="text-left py-2 px-3 text-xs font-medium text-gray-500">Kombination</th>
              <th className="text-right py-2 px-3 text-xs font-medium text-gray-500">Gewicht</th>
              {!hideValue && <th className="text-right py-2 px-3 text-xs font-medium text-gray-500">Warenwert</th>}
              <th className="text-right py-2 px-3 text-xs font-medium text-gray-500">Transportkosten</th>
              <th className="text-center py-2 px-3 text-xs font-medium text-gray-500">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {combinations.map((c, i) => {
              const isSelected = selectedForQuote.has(i);
              // `alleFrei`: der ganze Auftrag geht frei Haus (CLAUDE.md §5.6b).
              const isFree = alleFrei || c.wert_eur >= ft;
              const ri = transportResults?.findIndex(r => r.titel === c.label);
              const ad = ri >= 0 ? (transportSelectedAddons[ri] || {}) : {};
              const hasPal = (ad.palette || 0) > 0;
              const effBase = hasPal ? ad.palette : (ad.basePrice || 0);
              const selPrice = ad.finalOverride != null ? parseFloat(ad.finalOverride) : (effBase + (ad.express || 0));
              return (
                <tr key={i} className={`${!isSelected ? 'opacity-40' : ''} ${c.isAll ? 'bg-blue-50/50 font-medium' : c.isSingle ? '' : 'bg-gray-50/50'}`}>
                  <td className="py-1.5 px-2 text-center">
                    <input type="checkbox" className="h-3.5 w-3.5 rounded cursor-pointer"
                      checked={isSelected}
                      onChange={() => setSelectedForQuote(prev => {
                        const next = new Set(prev);
                        if (next.has(i)) next.delete(i); else next.add(i);
                        return next;
                      })}
                      data-testid={`transport-combo-check-${i}`}
                    />
                  </td>
                  <td className="py-1.5 px-3 text-gray-800">{c.label}</td>
                  <td className="py-1.5 px-3 text-right font-mono text-gray-600">{c.gewicht_kg.toLocaleString('de-DE')} kg</td>
                  {!hideValue && (
                    <td className="py-1.5 px-3 text-right font-mono text-gray-600">
                      {c.wert_eur > 0
                        ? `${c.wert_eur.toLocaleString('de-DE', { minimumFractionDigits: 2 })} €`
                        : <span className="text-gray-300">&ndash;</span>}
                    </td>
                  )}
                  <td className="py-1.5 px-3 text-right font-mono">
                    {isFree && selPrice > 0 ? (
                      <span className="text-green-700 font-bold">{selPrice.toFixed(2).replace('.', ',')} &euro;</span>
                    ) : isFree ? (
                      <span className="text-green-600 font-medium">&ndash;</span>
                    ) : selPrice > 0 ? (
                      <span className="text-blue-700 font-bold">{selPrice.toFixed(2).replace('.', ',')} &euro;</span>
                    ) : (
                      <span className="text-gray-300">&ndash;</span>
                    )}
                  </td>
                  <td className="py-1.5 px-3 text-center">
                    {isFree ? (
                      <div className="flex items-center justify-center gap-1">
                        <span className="text-xs px-2 py-0.5 rounded-full bg-green-100 text-green-700 font-medium">Frei Haus</span>
                        {selPrice > 0 && <span className="text-xs px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 font-medium">Gew&auml;hlt</span>}
                      </div>
                    ) : selPrice > 0
                      ? <span className="text-xs px-2 py-0.5 rounded-full bg-blue-100 text-blue-700 font-medium">Gew&auml;hlt</span>
                      : <span className="text-xs text-gray-400">&ndash;</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default CombinationsTable;
