/**
 * Rendert dynamisch ein Formular basierend auf einem ProductTemplate.
 *
 * Unterstützt Alternativen: Felder mit `allow_alternatives=true` und Typ
 * text|number|select speichern ihren Wert als
 *   { primary: X, alternatives: [Y, Z] }
 * statt als einfachen Wert. Andere Felder speichern einfache Werte.
 *
 * Props:
 *  - template: { fields: [...] }
 *  - values: object (Key = field.key, value = primitive ODER {primary, alternatives})
 *  - onChange(newValues)
 *  - readOnly (bool)
 */
import React, { useEffect, useId, useMemo } from 'react';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Textarea } from '../ui/textarea';
import { Switch } from '../ui/switch';
import { Checkbox } from '../ui/checkbox';
import { Button } from '../ui/button';
import { Plus, Trash2, X } from 'lucide-react';
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '../ui/select';
import { getPrimary, getAlternatives, evaluateCondition, feldEinheit } from './templateValueFormat';

const supportsAlternatives = (fieldType) =>
  fieldType === 'text' || fieldType === 'number' || fieldType === 'select';

// Lese-Helfer und die bedingte Sichtbarkeit (Spiegel von
// services/template_renderer.is_field_visible) liegen geteilt in
// templateValueFormat.js – sonst gäbe es die Logik hier und in
// TemplateValuesDisplay doppelt.

const DynamicFormRenderer = ({ template, values = {}, onChange, readOnly = false }) => {
  // Eigener ID-Raum je Formular - mehrere Positionen zeigen dasselbe Template.
  const formId = useId();
  // ---------- Hooks (MUST be called before any early return – Rules of Hooks) ----------
  const sortedFields = useMemo(
    () => {
      const fields = (template && template.fields) ? template.fields : [];
      return [...fields].sort((a, b) => (a.order || 0) - (b.order || 0));
    },
    [template],
  );

  // Felder, die "Mehrere Einträge" erlauben – ihre Conditional Children werden
  // pro Instanz gerendert, NICHT auf Top-Level.
  const multiParentKeys = useMemo(
    () => new Set(sortedFields.filter((f) => f.allow_multiple).map((f) => f.key)),
    [sortedFields],
  );

  const visibleFields = useMemo(
    () => sortedFields.filter((f) => {
      if (f.condition && multiParentKeys.has(f.condition.field_key)) return false;
      return evaluateCondition(f, values);
    }),
    [sortedFields, values, multiParentKeys],
  );

  // Auto-clear values for fields that became hidden – keeps fingerprint stable
  // and prevents stale data from sneaking into PDFs/emails.
  useEffect(() => {
    if (readOnly || !onChange) return;
    const visibleKeys = new Set(visibleFields.map((f) => f.key));
    const conditionalKeys = sortedFields
      .filter((f) => f.condition && f.condition.field_key && !multiParentKeys.has(f.condition.field_key))
      .map((f) => f.key);
    const toClear = conditionalKeys.filter(
      (k) => !visibleKeys.has(k) && Object.prototype.hasOwnProperty.call(values, k),
    );
    if (toClear.length === 0) return;
    const next = { ...values };
    toClear.forEach((k) => { delete next[k]; });
    onChange(next);
  }, [visibleFields]);

  // ---------- Early return AFTER all hooks ----------
  if (!template || !template.fields || template.fields.length === 0) {
    return (
      <div className="text-sm text-gray-500 italic">
        Keine Template-Felder definiert.
      </div>
    );
  }

  const setValue = (key, newPrimary, field) => {
    if (readOnly || !onChange) return;
    const current = values[key];
    const hasAlts = field.allow_alternatives && supportsAlternatives(field.type);
    if (hasAlts) {
      const alts = getAlternatives(current);
      const next = alts.length > 0 ? { primary: newPrimary, alternatives: alts } : newPrimary;
      onChange({ ...values, [key]: next });
    } else {
      onChange({ ...values, [key]: newPrimary });
    }
  };

  const setAlternatives = (key, newAlts, field) => {
    if (readOnly || !onChange) return;
    const primary = getPrimary(values[key]);
    if (newAlts.length === 0) {
      // strip to primitive when no alternatives
      onChange({ ...values, [key]: primary ?? null });
      return;
    }
    onChange({ ...values, [key]: { primary, alternatives: newAlts } });
  };

  const addAlternative = (key, field) => {
    const alts = getAlternatives(values[key]);
    setAlternatives(key, [...alts, ''], field);
  };

  const updateAlternative = (key, idx, newVal, field) => {
    const alts = [...getAlternatives(values[key])];
    alts[idx] = newVal;
    setAlternatives(key, alts, field);
  };

  const removeAlternative = (key, idx, field) => {
    const alts = [...getAlternatives(values[key])];
    alts.splice(idx, 1);
    setAlternatives(key, alts, field);
  };

  // ---------- Multi-Instances helpers ----------
  const getInstances = (key) => {
    const v = values[key];
    return Array.isArray(v) ? v : [];
  };

  const setInstances = (key, nextInstances) => {
    if (readOnly || !onChange) return;
    onChange({ ...values, [key]: nextInstances });
  };

  const updateInstance = (key, idx, patch) => {
    const inst = getInstances(key);
    const next = inst.map((it, i) => (i === idx ? { ...it, ...patch } : it));
    setInstances(key, next);
  };

  const updateInstanceChild = (key, idx, childKey, childVal) => {
    const inst = getInstances(key);
    const next = inst.map((it, i) => {
      if (i !== idx) return it;
      const children = { ...(it.children || {}) };
      if (childVal === null || childVal === undefined || childVal === '') {
        delete children[childKey];
      } else {
        children[childKey] = childVal;
      }
      return { ...it, children };
    });
    setInstances(key, next);
  };

  const addInstance = (key) => {
    setInstances(key, [...getInstances(key), { [key]: '', children: {} }]);
  };

  const removeInstance = (key, idx) => {
    setInstances(key, getInstances(key).filter((_, i) => i !== idx));
  };

  // Die Einheit eines Zahlenfelds klein hinter seinem Namen: „Karton (Stück)“.
  const einheitHinweis = (field) => {
    const einheit = feldEinheit(field);
    return einheit
      ? <span className="text-gray-400 font-normal" data-testid={`dyn-field-${field.key}-unit`}>({einheit})</span>
      : null;
  };

  // Renderer für einen einzelnen Wert eines text/number/select-Feldes.
  // Wird sowohl im Standard-Pfad als auch im Instanz-Block der Multi-Felder verwendet.
  const renderSimpleInput = (field, val, onValueChange, testId) => {
    if (field.type === 'number') {
      return (
        <Input
          type="number"
          value={val ?? ''}
          onChange={(e) => onValueChange(e.target.value === '' ? null : Number(e.target.value))}
          disabled={readOnly}
          data-testid={testId}
        />
      );
    }
    if (field.type === 'select') {
      return (
        <div className="flex items-center gap-1">
          <Select
            value={val || ''}
            onValueChange={(v) => onValueChange(v)}
            disabled={readOnly}
          >
            <SelectTrigger data-testid={testId} className="flex-1">
              <SelectValue placeholder="" />
            </SelectTrigger>
            <SelectContent>
              {(field.options || []).map((o) => (
                <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          {!readOnly && val && (
            <button
              type="button"
              onClick={() => onValueChange(null)}
              className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50 transition-colors"
              title="Auswahl entfernen"
              data-testid={`${testId}-clear`}
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      );
    }
    return (
      <Input
        value={val || ''}
        onChange={(e) => onValueChange(e.target.value)}
        disabled={readOnly}
        data-testid={testId}
      />
    );
  };

  const renderAlternativeInput = (field, idx, val) => {
    const common = { disabled: readOnly };
    if (field.type === 'number') {
      return (
        <Input
          type="number"
          value={val ?? ''}
          onChange={(e) =>
            updateAlternative(field.key, idx, e.target.value === '' ? null : Number(e.target.value), field)
          }
          {...common}
          data-testid={`dyn-field-${field.key}-alt-${idx}`}
        />
      );
    }
    if (field.type === 'select') {
      return (
        <div className="flex items-center gap-1">
          <Select
            value={val || ''}
            onValueChange={(v) => updateAlternative(field.key, idx, v, field)}
            disabled={readOnly}
          >
            <SelectTrigger data-testid={`dyn-field-${field.key}-alt-${idx}`} className="flex-1">
              <SelectValue placeholder="Alternative wählen..." />
            </SelectTrigger>
            <SelectContent>
              {(field.options || []).map((o) => (
                <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>
              ))}
            </SelectContent>
          </Select>
          {!readOnly && val && (
            <button
              type="button"
              onClick={() => updateAlternative(field.key, idx, null, field)}
              className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50 transition-colors"
              title="Auswahl entfernen"
              data-testid={`dyn-field-${field.key}-alt-${idx}-clear`}
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      );
    }
    return (
      <Input
        value={val || ''}
        onChange={(e) => updateAlternative(field.key, idx, e.target.value, field)}
        {...common}
        data-testid={`dyn-field-${field.key}-alt-${idx}`}
      />
    );
  };

  // relative: die unsichtbaren Radix-Hilfsfelder (Checkbox, Switch, Select)
  // sind position:absolute. Positioniert haengen sie am Formular statt an der
  // Seite bzw. am Overlay eines Dialogs und verlaengern dort nichts.
  return (
    <div className="relative flex flex-col gap-4" data-testid="dynamic-form-renderer">
      {visibleFields.map((f) => {
        // ----- MULTI-INSTANCE FELD -----
        if (f.allow_multiple) {
          const instances = getInstances(f.key);
          const childFields = sortedFields.filter(
            (cf) => cf.condition && cf.condition.field_key === f.key,
          );
          return (
            <div key={f.id}>
              <Label className="flex items-center gap-1">
                {f.label}
                {einheitHinweis(f)}
                {f.required && <span className="text-red-500">*</span>}
              </Label>
              <div className="space-y-2 mt-1">
                {instances.length === 0 && (
                  <p className="text-xs text-gray-400 italic">
                    Noch keine Einträge.
                  </p>
                )}
                {instances.map((inst, idx) => {
                  const mainVal = inst[f.key];
                  // Pseudo-values-dict für Conditional-Evaluation pro Instanz
                  const instanceValues = { [f.key]: mainVal, ...(inst.children || {}) };
                  const visibleChildren = childFields.filter((cf) => evaluateCondition(cf, instanceValues));
                  return (
                    <div
                      key={`${f.key}-inst-${idx}`}
                      className="border border-gray-200 rounded-md p-3 bg-white space-y-2"
                      data-testid={`dyn-multi-${f.key}-inst-${idx}`}
                    >
                      <div className="flex items-start gap-2">
                        <span className="text-xs text-gray-500 min-w-[60px] mt-2.5">
                          #{idx + 1}
                        </span>
                        <div className="flex-1">
                          {renderSimpleInput(
                            f,
                            mainVal,
                            (v) => updateInstance(f.key, idx, { [f.key]: v }),
                            `dyn-multi-${f.key}-main-${idx}`,
                          )}
                        </div>
                        {!readOnly && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            className="text-red-600"
                            onClick={() => removeInstance(f.key, idx)}
                            data-testid={`dyn-multi-${f.key}-del-${idx}`}
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        )}
                      </div>
                      {visibleChildren.length > 0 && (
                        <div className="ml-[68px] flex flex-col gap-3 pt-1">
                          {visibleChildren.map((cf) => (
                            <div key={cf.id}>
                              <Label className="text-xs flex items-center gap-1">
                                {cf.label}
                                {einheitHinweis(cf)}
                                {cf.required && <span className="text-red-500">*</span>}
                              </Label>
                              {renderSimpleInput(
                                cf,
                                (inst.children || {})[cf.key],
                                (v) => updateInstanceChild(f.key, idx, cf.key, v),
                                `dyn-multi-${f.key}-child-${cf.key}-${idx}`,
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
                {!readOnly && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => addInstance(f.key)}
                    data-testid={`dyn-multi-${f.key}-add`}
                  >
                    <Plus className="h-3 w-3 mr-1" />
                    Weitere{f.label ? ` ${f.label}` : 'n Eintrag'} hinzufügen
                  </Button>
                )}
              </div>
            </div>
          );
        }

        const raw = values[f.key];
        const primary = getPrimary(raw);
        const alts = getAlternatives(raw);
        const hasAltSupport = f.allow_alternatives && supportsAlternatives(f.type);
        const common = {
          'data-testid': `dyn-field-${f.key}`,
          disabled: readOnly,
        };

        return (
          <div key={f.id}>
            <Label className="flex items-center gap-1">
              {f.label}
              {einheitHinweis(f)}
              {f.required && <span className="text-red-500">*</span>}
            </Label>

            {f.type === 'text' && (
              <Input
                value={primary || ''}
                placeholder=""
                onChange={(e) => setValue(f.key, e.target.value, f)}
                {...common}
              />
            )}

            {f.type === 'number' && (
              <Input
                type="number"
                value={primary ?? ''}
                placeholder=""
                onChange={(e) =>
                  setValue(f.key, e.target.value === '' ? null : Number(e.target.value), f)
                }
                {...common}
              />
            )}

            {f.type === 'textarea' && (
              <Textarea
                rows={3}
                value={primary || ''}
                placeholder=""
                onChange={(e) => setValue(f.key, e.target.value, f)}
                {...common}
              />
            )}

            {f.type === 'date' && (
              <Input
                type="date"
                value={primary || ''}
                onChange={(e) => setValue(f.key, e.target.value, f)}
                {...common}
              />
            )}

            {f.type === 'toggle' && (
              <div className="pt-2">
                <Switch
                  checked={!!primary}
                  onCheckedChange={(v) => setValue(f.key, v, f)}
                  disabled={readOnly}
                  data-testid={`dyn-field-${f.key}`}
                  className="data-[state=checked]:bg-[#86154B] data-[state=unchecked]:bg-gray-300"
                />
              </div>
            )}

            {f.type === 'select' && (
              <div className="flex items-center gap-1">
                <Select
                  value={primary || ''}
                  onValueChange={(v) => setValue(f.key, v, f)}
                  disabled={readOnly}
                >
                  <SelectTrigger data-testid={`dyn-field-${f.key}`} className="flex-1">
                    <SelectValue placeholder="" />
                  </SelectTrigger>
                  <SelectContent>
                    {(f.options || []).map((o) => (
                      <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {!readOnly && primary && (
                  <button
                    type="button"
                    onClick={() => setValue(f.key, null, f)}
                    className="p-1.5 text-gray-400 hover:text-red-600 rounded hover:bg-red-50 transition-colors"
                    title="Auswahl entfernen"
                    data-testid={`dyn-field-${f.key}-clear`}
                  >
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>
            )}

            {f.type === 'multiselect' && (
              <div className="border border-gray-200 rounded-md p-2 space-y-1">
                {(f.options || []).map((o) => {
                  const arr = Array.isArray(primary) ? primary : [];
                  const checked = arr.includes(o.value);
                  // Eindeutig je Formular (`formId`): dasselbe Template steht in
                  // jeder Position einer Anfrage. Mit einer festen ID schaltete
                  // ein Klick auf den Text die Option der **ersten** Position
                  // und sprang dorthin (bis 2026-11-26).
                  const id = `${formId}-dyn-field-${f.key}-${o.value}`;
                  return (
                    <div key={o.value} className="flex items-center gap-2 text-sm">
                      <Checkbox
                        id={id}
                        checked={checked}
                        disabled={readOnly}
                        onCheckedChange={(c) => {
                          if (readOnly) return;
                          const next = c ? [...arr, o.value] : arr.filter((x) => x !== o.value);
                          setValue(f.key, next, f);
                        }}
                        data-testid={`dyn-field-${f.key}-${o.value}`}
                        className="h-4 w-4 border-2 border-gray-400 bg-white data-[state=checked]:bg-[#86154B] data-[state=checked]:border-[#86154B] data-[state=checked]:text-white"
                      />
                      <label
                        htmlFor={id}
                        className={`cursor-pointer select-none ${checked ? 'text-[#86154B] font-medium' : 'text-gray-700'}`}
                      >
                        {o.label}
                      </label>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Alternativen-Bereich */}
            {hasAltSupport && (
              <div className="mt-2 pl-3 border-l-2 border-gray-200">
                {alts.length > 0 && (
                  <div className="space-y-2 mb-2">
                    {alts.map((altVal, idx) => (
                      <div key={`${f.key}-alt-${idx}`} className="flex items-center gap-2">
                        <span className="text-xs text-gray-500 min-w-[70px]">Alt. {idx + 1}</span>
                        <div className="flex-1">{renderAlternativeInput(f, idx, altVal)}</div>
                        {!readOnly && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            className="text-red-600"
                            onClick={() => removeAlternative(f.key, idx, f)}
                            data-testid={`dyn-field-${f.key}-alt-del-${idx}`}
                          >
                            <Trash2 className="h-3 w-3" />
                          </Button>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                {!readOnly && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => addAlternative(f.key, f)}
                    data-testid={`dyn-field-${f.key}-add-alt`}
                  >
                    <Plus className="h-3 w-3 mr-1" />
                    Alternative hinzufügen
                  </Button>
                )}
              </div>
            )}

            {/* Help text entfernt (Feature deaktiviert) */}
          </div>
        );
      })}
    </div>
  );
};

export default DynamicFormRenderer;
