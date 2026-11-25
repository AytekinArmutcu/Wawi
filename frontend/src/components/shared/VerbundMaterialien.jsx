/**
 * Verbundmaterialien einer Position: bis zu drei weitere Schichten zum
 * Hauptmaterial, je Material und Stärke (`compound_materials`,
 * `[{ material, thickness }]`).
 *
 * Herausgezogen aus `sales/salesinquiry/PositionSpecifications` (seit
 * 2026-11-25), damit die Direktanlage der Einkaufsanfrage
 * (`purchase-inquiries/InquiryPositionCard`) dieselbe Eingabe hat – vorher
 * kam ein Verbund dort nur über die Verkaufsanfrage oder einen übernommenen
 * Artikel herein. Markup und Verhalten wie zuvor in der Verkaufsanfrage.
 *
 * @param {Array}    value          - `compound_materials` der Position
 * @param {Array}    materialTypes  - aktive Optionen aus `product_settings.material_types`
 * @param {Function} onChange       - bekommt die neue Liste
 * @param {string}   [testIdPrefix] - Präfix der `data-testid`s
 */
import React from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';

/** Höchstens so viele Verbundschichten (wie bisher in der Verkaufsanfrage). */
export const MAX_VERBUND = 3;

const VerbundMaterialien = ({ value, materialTypes = [], onChange, testIdPrefix = 'verbund' }) => {
  const liste = value || [];
  const aendern = (idx, feld, wert) => {
    const neu = [...liste];
    neu[idx] = { ...liste[idx], [feld]: wert };
    onChange(neu);
  };
  return (
    <div className="mb-4">
      <div className="flex justify-between items-center mb-2">
        <h5 className="text-sm font-medium text-gray-700">Verbundmaterialien</h5>
        {liste.length < MAX_VERBUND && (
          <Button type="button" size="sm" variant="outline" data-testid={`${testIdPrefix}-add`}
            onClick={() => onChange([...liste, { material: '', thickness: '' }])}>
            <Plus className="h-3 w-3 mr-1" />Verbund hinzufügen
          </Button>
        )}
      </div>
      {liste.length > 0 ? (
        <div className="space-y-2">
          {liste.map((cm, cmIdx) => (
            <div key={cmIdx} className="grid grid-cols-3 gap-3 items-end bg-gray-50 rounded p-2">
              <div>
                <label className="form-label text-xs">Material {cmIdx + 2}</label>
                <select className="form-input text-sm" value={cm.material || ''}
                  onChange={(e) => aendern(cmIdx, 'material', e.target.value)}
                  data-testid={`${testIdPrefix}-material-${cmIdx}`}>
                  <option value="">Bitte wählen</option>
                  {materialTypes.map((m) => (<option key={m.value} value={m.value}>{m.label}</option>))}
                </select>
              </div>
              <div>
                <label className="form-label text-xs">Stärke (µ)</label>
                <Input type="number" step="0.1" className="text-sm" value={cm.thickness || ''}
                  onChange={(e) => aendern(cmIdx, 'thickness', e.target.value)}
                  data-testid={`${testIdPrefix}-thickness-${cmIdx}`} />
              </div>
              <Button type="button" size="sm" variant="ghost" data-testid={`${testIdPrefix}-remove-${cmIdx}`}
                onClick={() => onChange(liste.filter((_, i) => i !== cmIdx))}>
                <Trash2 className="h-3 w-3 text-red-500" />
              </Button>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-xs text-gray-400">Kein Verbundmaterial – nur Hauptmaterial</p>
      )}
    </div>
  );
};

export default VerbundMaterialien;
