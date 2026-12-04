/**
 * Kompakte Anzeige der Template-Werte einer Position (read-only).
 * Rendert nichts, wenn kein Template gesetzt ist.
 *
 * Props:
 *  - templateId: string
 *  - templateVersion: int|null
 *  - templateValues: object
 *  - apiClient: axios instance (zum Nachladen der Schema-Info)
 *  - compact: bool (kleinere Darstellung)
 *  - showAlternatives: bool (default true) – "(Alt: …)"-Anzeige an/aus
 *  - decorations: object – Schmückungen der Position ("tpl:<key>" bzw.
 *    "tpl:<key>#<instanz>"), werden lila hinter den Wert gehängt
 */
import React, { useEffect, useState } from 'react';
import { loadTemplateSchema } from './templateSchema';
import { decorationKey } from './decorationFields';
import { feldEinheit } from './templateValueFormat';

const TemplateValuesDisplay = ({
  templateId,
  templateVersion,
  templateValues,
  apiClient,
  compact = false,
  showAlternatives = true,
  decorations = null,
}) => {
  const [schema, setSchema] = useState(null);

  useEffect(() => {
    let active = true;
    if (!templateId) {
      setSchema(null);
      return undefined;
    }
    loadTemplateSchema(apiClient, templateId, templateVersion).then((data) => {
      if (active) setSchema(data);
    });
    return () => { active = false; };
  }, [templateId, templateVersion, apiClient]);

  /** Schmückung als lila Zusatz hinter einen gerenderten Wert hängen. */
  const withDecoration = (rendered, key) => {
    const extra = decorations?.[key];
    if (!extra) return rendered;
    return (
      <>
        {rendered} <span className="text-[#86154B]">{extra}</span>
      </>
    );
  };

  if (!templateId || !templateValues || Object.keys(templateValues).length === 0) {
    return null;
  }

  const renderValue = (field, val) => {
    // Alternativen-Struktur erkennen
    if (val && typeof val === 'object' && !Array.isArray(val) && 'primary' in val) {
      const primary = val.primary;
      const alts = Array.isArray(val.alternatives) ? val.alternatives : [];
      const primaryDisplay = renderValue(field, primary);
      if (alts.length === 0 || !showAlternatives) return primaryDisplay;
      const altsDisplay = alts.map((a) => renderValue(field, a)).join(', ');
      return (
        <>
          {primaryDisplay}{' '}
          <span className="text-xs text-gray-500 italic">(Alt: {altsDisplay})</span>
        </>
      );
    }
    if (val === null || val === undefined || val === '') {
      return <span className="text-gray-400 italic">—</span>;
    }
    if (field?.type === 'toggle') {
      return val ? 'Ja' : 'Nein';
    }
    if (field?.type === 'select') {
      const opt = (field.options || []).find((o) => o.value === val);
      return opt?.label || (typeof val === 'object' ? '' : val);
    }
    if (field?.type === 'multiselect' && Array.isArray(val)) {
      return val
        .map((v) => (field.options || []).find((o) => o.value === v)?.label || v)
        .join(', ');
    }
    if (field?.type === 'date') {
      try {
        return new Date(val).toLocaleDateString('de-DE');
      } catch {
        return val;
      }
    }
    const einheit = feldEinheit(field);
    return einheit ? `${val} ${einheit}` : String(val);
  };

  // Multi-Instance-Block einer Position rendern (Hauptwert + sichtbare Children pro Instanz)
  const renderMultiInstances = (field, instances) => {
    if (!Array.isArray(instances) || instances.length === 0) {
      return <span className="text-gray-400 italic">—</span>;
    }
    const childFields = (schema?.fields || []).filter(
      (cf) => (cf.condition || {}).field_key === field.key,
    );
    const isVisible = (cf, instanceValues) => {
      const cond = cf.condition;
      if (!cond || !cond.field_key) return true;
      const triggers = (cond.values || []).map(String);
      if (triggers.length === 0) return true;
      const pv = instanceValues[cond.field_key];
      if (pv === null || pv === undefined || pv === '') return false;
      if (Array.isArray(pv)) return pv.some((v) => triggers.includes(String(v)));
      if (typeof pv === 'boolean') return triggers.includes(String(pv));
      return triggers.includes(String(pv));
    };
    return (
      <div className="space-y-1">
        {instances.map((inst, idx) => {
          if (!inst || typeof inst !== 'object') return null;
          const main = inst[field.key];
          const children = inst.children || {};
          const ctx = { [field.key]: main, ...children };
          const visibleChildren = childFields.filter((cf) => isVisible(cf, ctx));
          return (
            <div key={`${field.key}-disp-${idx}`} className="border-l-2 border-gray-200 pl-2">
              <div>
                <span className="text-xs text-gray-500">#{idx + 1}: </span>
                <span>{withDecoration(renderValue(field, main), decorationKey(field.key, idx + 1))}</span>
              </div>
              {visibleChildren.length > 0 && (
                <div className="ml-4 text-xs space-y-0.5">
                  {visibleChildren.map((cf) => (
                    children[cf.key] !== undefined && children[cf.key] !== '' && (
                      <div key={cf.key}>
                        <span className="text-gray-500">{cf.label}:</span>{' '}
                        <span>{renderValue(cf, children[cf.key])}</span>
                      </div>
                    )
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  const fieldByKey = {};
  (schema?.fields || []).forEach((f) => {
    fieldByKey[f.key] = f;
  });
  // Keys, die zu einem Multi-Eltern-Feld gehören – werden pro Instanz mitgerendert,
  // nicht zusätzlich auf Top-Level.
  const multiParentKeys = new Set(
    (schema?.fields || []).filter((f) => f.allow_multiple).map((f) => f.key),
  );

  // Sortierte Felder nach schema.order; Werte ohne Feld anzeigen als fallback
  const entries = [];
  if (schema?.fields) {
    const sorted = [...schema.fields].sort((a, b) => (a.order || 0) - (b.order || 0));
    sorted.forEach((f) => {
      if (!(f.key in templateValues)) return;
      // Conditional Children eines Multi-Eltern überspringen
      if (f.condition && multiParentKeys.has(f.condition.field_key)) return;
      entries.push({ key: f.key, label: f.label, field: f, value: templateValues[f.key] });
    });
  }
  // Unbekannte Keys (Template nicht ladbar)
  Object.keys(templateValues).forEach((k) => {
    if (!fieldByKey[k]) {
      entries.push({ key: k, label: k, field: null, value: templateValues[k] });
    }
  });

  if (entries.length === 0) return null;

  return (
    <div
      className={`border-l-4 border-[#86154B] bg-[#86154B]/5 rounded-md ${
        compact ? 'p-2 mt-2' : 'p-3 mt-3'
      }`}
      data-testid="template-values-display"
    >
      <div className="flex items-center gap-2 mb-2">
        {schema && (
          <span className="text-xs text-gray-600 font-medium">
            {schema.name}
            {templateVersion && templateVersion !== schema.version ? (
              <span className="text-gray-400"> (v{templateVersion})</span>
            ) : null}
          </span>
        )}
      </div>
      <div className={`grid ${compact ? 'grid-cols-2' : 'grid-cols-3'} gap-x-4 gap-y-1 text-sm`}>
        {entries.map(({ key, label, field, value }) => {
          const isMulti = !!field?.allow_multiple;
          return (
            <div key={key} className={`flex flex-col ${isMulti ? 'col-span-full' : ''}`}>
              <span className="text-xs text-gray-500">{label}</span>
              <span className="font-medium text-gray-800">
                {isMulti
                  ? renderMultiInstances(field, value)
                  : withDecoration(renderValue(field, value), decorationKey(key))}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default TemplateValuesDisplay;
