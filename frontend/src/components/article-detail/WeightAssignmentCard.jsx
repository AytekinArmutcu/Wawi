import React from 'react';
import { Link } from 'react-router-dom';
import { Info } from 'lucide-react';
import { resolveWeightAssignment, resolveFolientyp } from './weightAssignment';

/**
 * Gewichtsformel + Längenzuschläge direkt am Produkt wählen.
 *
 * Gespeichert wird in den Geschäftsregeln (siehe `weightAssignment.js`) – die
 * Auswahl hier ist nur ein bequemerer Weg auf dieselben Daten, damit man für
 * ein neues Produkt nicht erst nach Einstellungen → Geschäftsregeln wechseln muss.
 *
 * Props:
 *  - editing, businessRules, articleName
 *  - assignment: { formula_id, length_adjustment_ids } (Auswahl im Bearbeiten-Modus)
 *  - onChange(next)
 */
const WeightAssignmentCard = ({ editing, businessRules, articleName, assignment, onChange }) => {
  const wc = businessRules?.weight_calculation || {};
  const formulas = wc.formulas || [];
  const adjustments = wc.length_adjustments || [];
  const resolved = resolveWeightAssignment(businessRules, articleName);
  const folientyp = resolveFolientyp(businessRules, articleName);

  const selectedFormulaId = editing ? (assignment?.formula_id || '') : (resolved.formulaId || '');
  const selectedAdjustmentIds = editing
    ? (assignment?.length_adjustment_ids || [])
    : resolved.adjustmentIds;

  const selectedFormula = formulas.find((f) => f.id === selectedFormulaId);

  const toggleAdjustment = (id) => {
    const current = assignment?.length_adjustment_ids || [];
    onChange({
      ...assignment,
      length_adjustment_ids: current.includes(id) ? current.filter((x) => x !== id) : [...current, id],
    });
  };

  return (
    <div className="card">
      <div className="card-header"><h3 className="card-title">Gewichtsberechnung</h3></div>
      <div className="card-body space-y-4" data-testid="weight-assignment-card">
        {!businessRules ? (
          <p className="text-sm text-gray-400">Geschäftsregeln werden geladen…</p>
        ) : formulas.length === 0 ? (
          <p className="text-sm text-gray-400">
            In den Geschäftsregeln ist noch keine Gewichtsberechnung gespeichert.{' '}
            <Link to="/settings/business-rules" className="text-primary underline">
              Einstellungen → Geschäftsregeln
            </Link>{' '}
            einmal speichern, dann stehen die Formeln hier zur Auswahl.
          </p>
        ) : (
          <>
            {/* Formel */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">Gewichtsformel</label>
              {editing ? (
                <select
                  className="form-input text-sm h-9 w-full"
                  value={selectedFormulaId}
                  onChange={(e) => onChange({ ...assignment, formula_id: e.target.value || null })}
                  data-testid="weight-formula-select"
                >
                  <option value="">— keine Zuordnung —</option>
                  {formulas.map((f) => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </select>
              ) : (
                <p className="text-sm font-medium text-gray-800">
                  {selectedFormula?.name || <span className="text-gray-400 font-normal">Keine Zuordnung</span>}
                </p>
              )}
              {selectedFormula && (
                <p className="text-xs text-gray-400 font-mono mt-1">
                  {selectedFormula.formula}
                  {selectedFormula.unit ? ` → ${selectedFormula.unit}` : ''}
                </p>
              )}
              {!selectedFormulaId && resolved.inheritedFormula && (
                <p className="text-xs text-amber-700 flex items-start gap-1 mt-1">
                  <Info className="h-3 w-3 mt-0.5 flex-shrink-0" />
                  Greift bereits über die Regel „{resolved.inheritedFormula.matchedBy}" →{' '}
                  {resolved.inheritedFormula.name}
                </p>
              )}
            </div>

            {/* Längenzuschläge */}
            <div className="border-t pt-3">
              <label className="text-xs text-gray-600 mb-1 block">Längenzuschläge</label>
              {adjustments.length === 0 ? (
                <p className="text-sm text-gray-400">Keine Längenzuschläge konfiguriert</p>
              ) : editing ? (
                <div className="space-y-1.5">
                  {adjustments.map((a) => (
                    <label key={a.id} className="flex items-start gap-2 text-sm cursor-pointer">
                      <input
                        type="checkbox"
                        className="h-4 w-4 mt-0.5"
                        checked={selectedAdjustmentIds.includes(a.id)}
                        onChange={() => toggleAdjustment(a.id)}
                        data-testid={`length-adjustment-${a.id}`}
                      />
                      <span>
                        {a.name || a.id}
                        <span className="text-gray-500"> (+{a.add_mm} mm)</span>
                        {(a.materials || []).length > 0 && (
                          <span className="block text-xs text-gray-400">
                            nur bei: {(a.materials || []).join(', ')}
                          </span>
                        )}
                      </span>
                    </label>
                  ))}
                </div>
              ) : selectedAdjustmentIds.length === 0 ? (
                <p className="text-sm text-gray-400">Keine</p>
              ) : (
                <ul className="space-y-1">
                  {adjustments.filter((a) => selectedAdjustmentIds.includes(a.id)).map((a) => (
                    <li key={a.id} className="text-sm text-gray-800">
                      {a.name || a.id} <span className="text-gray-500">(+{a.add_mm} mm)</span>
                    </li>
                  ))}
                </ul>
              )}
              {resolved.inheritedAdjustments.map((a) => (
                <p key={a.id} className="text-xs text-amber-700 flex items-start gap-1 mt-1">
                  <Info className="h-3 w-3 mt-0.5 flex-shrink-0" />
                  „{a.name}" greift bereits über die Regel „{a.matchedBy}"
                </p>
              ))}
            </div>
          </>
        )}

        {/* Folientyp (nur informativ, Pflege in den Geschäftsregeln) */}
        {folientyp && (
          <div className="border-t pt-3 flex items-start justify-between text-sm">
            <span className="text-gray-500">Folientyp</span>
            <span className="font-medium text-gray-800">{folientyp}</span>
          </div>
        )}

        {editing && (
          <p className="text-xs text-gray-400 border-t pt-3">
            Die Zuordnung wird in den Geschäftsregeln gespeichert und gilt für alle Artikel dieses Produkts.
          </p>
        )}
      </div>
    </div>
  );
};

export default WeightAssignmentCard;
