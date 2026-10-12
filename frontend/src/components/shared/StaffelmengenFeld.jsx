import React from 'react';
import { Plus, X } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';

/**
 * Staffelmengen einer Position (Verkaufsanfrage und Einkaufsanfrage).
 *
 * Eingegeben wird in **Tausend**, gespeichert in **Stück**
 * (`staffed_prices: [{ quantity }]`). Die erste Zeile ist mit „Menge:"
 * beschriftet: die erste Staffel *ist* die Menge der Position (CLAUDE.md
 * §5.1b), ein eigenes Mengenfeld gibt es daneben nicht.
 *
 * Bis 2026-10-13 stand der Block nur im Formular der Verkaufsanfrage. Eine
 * Einkaufsanfrage ohne Verkaufsanfrage (Nachbestellung, Direktanlage) hatte
 * damit nur ein einzelnes Mengenfeld und keine Staffeln.
 */
const StaffelmengenFeld = ({ staffedPrices, onChange, testId }) => {
  const liste = staffedPrices || [];

  return (
    <div className="border-t pt-4 mt-4" data-testid={testId}>
      <div className="flex items-center gap-3 mb-2">
        <h5 className="text-sm font-medium text-gray-700">Staffelmengen</h5>
        <Button type="button" size="sm" variant="outline" className="h-6 text-xs" onClick={() => {
          onChange([...liste, { quantity: '' }]);
        }}>
          <Plus className="h-3 w-3 mr-1" />Staffel
        </Button>
      </div>
      {liste.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {liste.map((staff, staffIndex) => (
            <div key={staff._uid || `staff-${staffIndex}`} className="flex items-center gap-1.5 bg-gray-50 border rounded px-2 py-1">
              <span className="text-xs text-gray-500 whitespace-nowrap">{staffIndex === 0 ? 'Menge:' : `${staffIndex + 1}.`}</span>
              <div className="relative">
                <Input
                  type="number" step="0.001" placeholder="z.B. 10"
                  value={staff.quantity ? (parseFloat(staff.quantity) / 1000) : ''}
                  onChange={(e) => {
                    const tsd = parseFloat(e.target.value);
                    const updated = [...liste];
                    updated[staffIndex] = { ...updated[staffIndex], quantity: tsd ? Math.round(tsd * 1000) : '' };
                    onChange(updated);
                  }}
                  className="w-28 h-7 text-sm pr-7"
                />
                <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-400 pointer-events-none">T.</span>
              </div>
              <button type="button" aria-label={`Staffel ${staffIndex + 1} entfernen`} onClick={() => {
                onChange(liste.filter((_, i) => i !== staffIndex));
              }} className="text-red-400 hover:text-red-600">
                <X className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-xs text-gray-400">Keine Staffelmengen</p>
      )}
    </div>
  );
};

export default StaffelmengenFeld;
