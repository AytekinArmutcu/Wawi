import React, { useState, useEffect } from 'react';
import { Button } from '../../ui/button';
import { CheckCircle } from 'lucide-react';
import { taxFactorFromDocument } from '../../../utils/taxRate';
import { angeboteneSpezifikation } from '../../../utils/preiszeilen';
import PreiszeilenTabelle from '../../shared/PreiszeilenTabelle';
import { frachtbetrag, recalcTotals } from './quoteTotals';
import { ohneMenge, ohneVerkaufspreis } from './verkaufspreis';
import { freigabePosition, vorbelegteZeile, waehlbar, zellenwahl } from './freigabeAuswahl';

/**
 * Freigabe eines Angebots (CLAUDE.md §5.1).
 *
 * Je Position wird gewählt, was der Kunde bestätigt hat. Ausgangspunkt ist
 * immer das **Angebotene** (`angeboteneSpezifikation`: `offered_spec`, sonst
 * die Hauptfelder) – auch bei einer erneuten Freigabe; die bisherige Wahl ist
 * vorbelegt.
 *
 * - **Position mit Preiszeilen voller Identität** (`freigabeAuswahl.zellenwahl`):
 *   die Wahl geschieht in der Maske (`shared/PreiszeilenTabelle` im
 *   Auswahl-Modus) – eine Zelle Material × Druck × Menge unter den angebotenen
 *   Zeilen mit VK.
 * - **Sonst** (keine Zeilen, Altbestand): Staffelmenge und Material-/Druck-
 *   Alternative über Auswahllisten, wie bisher.
 *
 * Was gespeichert wird, baut `freigabeAuswahl.freigabePosition`; danach
 * `PUT /sales-quotes/{id}` (Server hält `offered_spec` fest) und
 * `POST /sales-quotes/{id}/approve` (prüft VK, Menge und dass die gewählte
 * Kombination angeboten ist).
 */
const ApprovalModal = ({ show, onClose, quote, quoteId, apiClient, toast, resolveProperty,
                        onDataRefresh, productSettings, freiHausSchwelle, onApproved }) => {
  const [approvalSelections, setApprovalSelections] = useState([]);
  const [templateSchemas, setTemplateSchemas] = useState({});
  // Map: { [itemIndex]: { [fieldKey]: chosenValue } }
  const [resolvedTemplateValues, setResolvedTemplateValues] = useState({});
  // Map: { [itemIndex]: { material: -1|0|1.., print: -1|0|1.. } } (-1 = Original/primary)
  const [resolvedFixedAlts, setResolvedFixedAlts] = useState({});
  // Map: { [itemIndex]: Stelle der gewählten Preiszeile } (Zellenwahl)
  const [gewaehlteZellen, setGewaehlteZellen] = useState({});
  const readOnly = !!quote?.approved;
  const safeResolve = resolveProperty || ((v) => v);

  useEffect(() => {
    if (show && quote) {
      const selections = (quote.items || []).map((item, i) => {
        // Collect available quantities: base + staffed + variants
        const qtys = new Set();
        if (item.quantity) qtys.add(item.quantity);
        (item.staffed_prices || []).forEach(sp => { if (sp.quantity) qtys.add(sp.quantity); });
        (item.variants || []).forEach(v => { if (v.quantity) qtys.add(v.quantity); });
        const availableQuantities = [...qtys].sort((a, b) => a - b);

        return {
          selected: true,
          position_number: item.position_number || (i + 1),
          article_name: item.article_name,
          selected_quantity: item.selected_quantity || item.quantity,
          available_quantities: availableQuantities,
        };
      });
      setApprovalSelections(selections);

      // Initialise resolved template values with `primary` as default
      const resolved = {};
      (quote.items || []).forEach((item, i) => {
        const tv = item.template_values || {};
        const fieldResolved = {};
        Object.entries(tv).forEach(([key, val]) => {
          if (val && typeof val === 'object' && !Array.isArray(val) && 'primary' in val) {
            fieldResolved[key] = val.primary;
          }
        });
        if (Object.keys(fieldResolved).length > 0) {
          resolved[i] = fieldResolved;
        }
      });
      setResolvedTemplateValues(resolved);

      // Initialise fixed-alternative selections (Material / Druck) with -1 = Original
      const fixed = {};
      const zellen = {};
      (quote.items || []).forEach((item, i) => {
        if (zellenwahl(item)) {
          // Vorbelegt: bisher gewählte Zelle, sonst die Basiszeile des Angebots.
          zellen[i] = vorbelegteZeile(item);
          return;
        }
        const matAlts = item.material_alternatives || [];
        const printAlts = item.print_alternatives || [];
        if (matAlts.length > 0 || printAlts.length > 0) {
          // Pre-select if there is already a stored selection (re-open of approved quote)
          const matIdx = (item.selected_material_alt !== undefined && item.selected_material_alt !== null) ? item.selected_material_alt : -1;
          const printIdx = (item.selected_print_alt !== undefined && item.selected_print_alt !== null) ? item.selected_print_alt : -1;
          fixed[i] = { material: matIdx, print: printIdx };
        }
      });
      setResolvedFixedAlts(fixed);
      setGewaehlteZellen(zellen);
    }
  }, [show]);

  // Load schema(s) for templates used in quote items (for field labels)
  useEffect(() => {
    if (!show || !quote || !apiClient) return;
    const combos = new Set();
    (quote.items || []).forEach((item) => {
      if (item.template_id) {
        combos.add(`${item.template_id}:${item.template_version || 'latest'}`);
      }
    });
    combos.forEach(async (key) => {
      if (templateSchemas[key]) return;
      const [tid, ver] = key.split(':');
      try {
        const url = ver === 'latest'
          ? `/product-templates/${tid}`
          : `/product-templates/${tid}/versions/${ver}`;
        const res = await apiClient.get(url);
        setTemplateSchemas((prev) => ({ ...prev, [key]: res.data }));
      } catch {
        // Template was deleted – falls back to key as label
      }
    });
  }, [show, quote]);

  const schemaForItem = (item) => {
    if (!item.template_id) return null;
    const key = `${item.template_id}:${item.template_version || 'latest'}`;
    return templateSchemas[key] || null;
  };

  const fieldByKey = (item, key) => {
    const schema = schemaForItem(item);
    return (schema?.fields || []).find((f) => f.key === key) || null;
  };

  const optionLabel = (field, value) => {
    if (!field) return String(value);
    if (field.type === 'select') {
      const opt = (field.options || []).find((o) => String(o.value) === String(value));
      return opt?.label || String(value);
    }
    return String(value);
  };

  /* Die Positionen, wie sie mit der aktuellen Wahl gespeichert würden – eine
     Stelle (`freigabeAuswahl.freigabePosition`) für Sperren, Summen und das
     Speichern. Mit Zellenwahl zählen Zeile und Menge der gewählten Zelle. */
  const items = quote?.items || [];
  const auswahlFuer = (i) => {
    const sel = approvalSelections[i] || {};
    const fixed = resolvedFixedAlts[i] || {};
    return {
      freigeben: sel.selected !== false,
      zeilenIndex: zellenwahl(items[i]) ? (gewaehlteZellen[i] ?? null) : null,
      materialAlt: fixed.material ?? -1,
      druckAlt: fixed.print ?? -1,
      menge: sel.selected_quantity,
      templateWerte: resolvedTemplateValues[i] || {},
    };
  };
  const vorschau = approvalSelections.length === items.length
    ? items.map((item, i) => freigabePosition(item, auswahlFuer(i)))
    : [];

  /* Positionen, die so ohne Verkaufspreis freigegeben würden – mit der hier
     gewählten Staffel bzw. Zelle (seit 2026-11-26). Der Server lehnt die
     Freigabe dann ab (`sales.assert_verkaufspreise`); der Dialog sagt es vorher. */
  const ohneVk = vorschau
    .map((pos, i) => ({ pos, sel: approvalSelections[i] }))
    .filter(({ pos, sel }) => sel.selected && ohneVerkaufspreis(pos))
    .map(({ sel }) => sel.position_number);
  /* Positionen ohne Menge (seit 2026-11-27): der Server lehnt die Freigabe
     ab (`sales.assert_mengen`), der Dialog sagt es vorher. */
  const ohneMengeListe = vorschau
    .map((pos, i) => ({ pos, sel: approvalSelections[i] }))
    .filter(({ pos, sel }) => sel.selected && ohneMenge(pos))
    .map(({ sel }) => sel.position_number);
  const gesperrt = ohneVk.length > 0 || ohneMengeListe.length > 0;

  const saveApproval = async () => {
    const selectedCount = approvalSelections.filter(s => s.selected).length;
    if (selectedCount === 0) {
      toast({ title: "Fehler", description: "Bitte mindestens eine Position auswählen", variant: "destructive" });
      return;
    }
    try {
      // Die gewählte Spezifikation geht in die Hauptfelder (Folgebelege lesen
      // sie dort), die angebotene einmalig nach `offered_spec`.
      const updatedItems = vorschau;

      // Summen über `quoteTotals` — dieselbe Stelle wie Detailseite und
      // Formular. Hier stand eine eigene Fassung, die **alle** Varianten
      // aufsummierte statt der freigegebenen; der Server rechnet in `approve`
      // nach, und genau das sollte nicht auseinanderlaufen. Die Fracht gehört
      // seit 2026-09-18 in die Summe (CLAUDE.md §5.6b).
      const { subtotal, tax_amount, total_amount } = recalcTotals(
        updatedItems, 'approved',
        productSettings?.color_count_options,
        taxFactorFromDocument(quote),
        // Frei Haus nach den freigegebenen Mengen (CLAUDE.md §5.6b).
        frachtbetrag({ ...quote, items: updatedItems }, freiHausSchwelle),
      );

      await apiClient.put(`/sales-quotes/${quoteId}`, { items: updatedItems, subtotal, tax_amount, total_amount });
      await apiClient.post(`/sales-quotes/${quoteId}/approve`);

      toast({ title: "Erfolg", description: `Angebot freigegeben (${selectedCount} Position${selectedCount > 1 ? 'en' : ''})` });
      // Nach „Kopie für neue Bestellung" bestellt die Detailseite gleich weiter.
      if (onApproved) await onApproved();
      onClose();
      onDataRefresh();
    } catch (error) {
      // Der Server sagt, warum (z. B. Position ohne Verkaufspreis, 409).
      toast({ title: "Fehler", description: error.response?.data?.detail || "Freigabe fehlgeschlagen", variant: "destructive" });
    }
  };

  const formatMaterialPrimary = (item) => {
    const parts = [];
    const matLabel = safeResolve(item.material, 'material') || '';
    const thick = item.material_thickness ? ` ${item.material_thickness} µ` : '';
    if (matLabel || thick) parts.push(`${matLabel}${thick}`.trim());
    if (item.material_look) parts.push(`Optik: ${safeResolve(item.material_look, 'material_look')}`);
    if (Array.isArray(item.compound_materials) && item.compound_materials.length > 0) {
      parts.push(`Verbund: ${item.compound_materials.map((cm) => `${safeResolve(cm.material, 'material') || ''} ${cm.thickness || ''} µ`).join(' + ')}`);
    }
    return parts.filter(Boolean).join(' | ') || 'Original';
  };

  const formatMaterialAltLine = (alt) => {
    const parts = [];
    const matLabel = safeResolve(alt.material, 'material') || '';
    const thick = alt.material_thickness ? ` ${alt.material_thickness} µ` : '';
    if (matLabel || thick) parts.push(`${matLabel}${thick}`.trim());
    if (alt.material_look) parts.push(`Optik: ${safeResolve(alt.material_look, 'material_look')}`);
    if (Array.isArray(alt.compound_materials) && alt.compound_materials.length > 0) {
      parts.push(`Verbund: ${alt.compound_materials.map((cm) => `${safeResolve(cm.material, 'material') || ''} ${cm.thickness || ''} µ`).join(' + ')}`);
    }
    return parts.filter(Boolean).join(' | ') || '–';
  };

  const formatPrintPrimary = (item) => {
    const parts = [];
    if (item.print_sides) parts.push(safeResolve(item.print_sides, 'print_sides'));
    if (item.color_count) parts.push(`${safeResolve(item.color_count, 'color_count')} Farben`);
    if (item.print_motif) parts.push(`Motiv: ${safeResolve(item.print_motif, 'print_motif')}`);
    return parts.filter(Boolean).join(' / ') || 'Original';
  };

  const formatPrintAltLine = (alt) => {
    const parts = [];
    if (alt.print_sides) parts.push(safeResolve(alt.print_sides, 'print_sides'));
    if (alt.color_count) parts.push(`${safeResolve(alt.color_count, 'color_count')} Farben`);
    if (alt.print_motif) parts.push(`Motiv: ${safeResolve(alt.print_motif, 'print_motif')}`);
    return parts.filter(Boolean).join(' / ') || '–';
  };

  const renderFixedAlternatives = (item, idx) => {
    const matAlts = item.material_alternatives || [];
    const printAlts = item.print_alternatives || [];
    if (!matAlts.length && !printAlts.length) return null;

    const sel = resolvedFixedAlts[idx] || { material: -1, print: -1 };
    // „Original“ ist die angebotene Hauptauswahl (`offered_spec`), auch bei
    // einer erneuten Freigabe.
    const original = angeboteneSpezifikation(item);

    return (
      <div>
        <div className="text-xs font-semibold text-gray-500 uppercase mb-1">Material- / Druck-Alternativen</div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {matAlts.length > 0 && (
            <div className="bg-gray-50 rounded p-2">
              <div className="text-[11px] font-medium text-gray-700 mb-1">Material-Auswahl</div>
              <select
                className="form-input w-full text-xs"
                disabled={readOnly}
                value={String(sel.material)}
                onChange={(e) => {
                  if (readOnly) return;
                  const v = parseInt(e.target.value, 10);
                  setResolvedFixedAlts((prev) => ({
                    ...prev,
                    [idx]: { ...(prev[idx] || { material: -1, print: -1 }), material: Number.isNaN(v) ? -1 : v },
                  }));
                }}
                data-testid={`approval-material-alt-${idx}`}
              >
                <option value={-1}>{formatMaterialPrimary(original)} — Original</option>
                {matAlts.map((alt, ai) => (
                  <option key={ai} value={ai}>{formatMaterialAltLine(alt)} — Alt. {ai + 1}</option>
                ))}
              </select>
            </div>
          )}
          {printAlts.length > 0 && (
            <div className="bg-gray-50 rounded p-2">
              <div className="text-[11px] font-medium text-gray-700 mb-1">Druck-Auswahl</div>
              <select
                className="form-input w-full text-xs"
                disabled={readOnly}
                value={String(sel.print)}
                onChange={(e) => {
                  if (readOnly) return;
                  const v = parseInt(e.target.value, 10);
                  setResolvedFixedAlts((prev) => ({
                    ...prev,
                    [idx]: { ...(prev[idx] || { material: -1, print: -1 }), print: Number.isNaN(v) ? -1 : v },
                  }));
                }}
                data-testid={`approval-print-alt-${idx}`}
              >
                <option value={-1}>{formatPrintPrimary(original)} — Original</option>
                {printAlts.map((alt, ai) => (
                  <option key={ai} value={ai}>{formatPrintAltLine(alt)} — Alt. {ai + 1}</option>
                ))}
              </select>
            </div>
          )}
        </div>
      </div>
    );
  };

  /* Zellenwahl: die Maske des Angebots, jede angebotene Zelle mit VK ist
     wählbar (eine je Position). Ohne EK, Lieferant und Lieferzeit – die zeigt
     der Dialog auch sonst nicht. */
  const renderZellenwahl = (item, idx) => (
    <div data-testid={`approval-zellenwahl-${idx}`}>
      <PreiszeilenTabelle
        position={item}
        zeilen={item.variants}
        resolveProperty={safeResolve}
        testIdPrefix={idx}
        preisFeld="selected_vk_per_1000"
        preisBeschriftung="VK"
        auswahl={{
          gewaehlt: gewaehlteZellen[idx] ?? null,
          waehlbar: (zi) => waehlbar(item, zi),
          gesperrt: readOnly,
          onWaehlen: (zi) => {
            if (readOnly) return;
            setGewaehlteZellen((prev) => ({ ...prev, [idx]: zi }));
          },
        }}
      />
    </div>
  );

  const renderTemplateAlternatives = (item, idx) => {
    const tv = item.template_values || {};
    const fieldsWithAlt = Object.entries(tv).filter(
      ([, v]) => v && typeof v === 'object' && !Array.isArray(v) && 'primary' in v && Array.isArray(v.alternatives) && v.alternatives.length > 0
    );
    if (fieldsWithAlt.length === 0) return null;

    return (
      <div>
        <div className="text-xs font-semibold text-gray-500 uppercase mb-1">Produkt-Template (Alternativen)</div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {fieldsWithAlt.map(([key, val]) => {
            const field = fieldByKey(item, key);
            const label = field?.label || key;
            const currentResolved = resolvedTemplateValues[idx]?.[key] ?? val.primary;
            const options = [val.primary, ...val.alternatives];
            return (
              <div key={key} className="bg-gray-50 rounded p-2">
                <div className="text-[11px] font-medium text-gray-700 mb-1">{label}</div>
                <select
                  className="form-input w-full text-xs"
                  disabled={readOnly}
                  value={String(currentResolved)}
                  onChange={(e) => {
                    if (readOnly) return;
                    // Preserve original type when possible
                    const raw = e.target.value;
                    const match = options.find((o) => String(o) === raw);
                    const chosen = match !== undefined ? match : raw;
                    setResolvedTemplateValues((prev) => ({
                      ...prev,
                      [idx]: { ...(prev[idx] || {}), [key]: chosen },
                    }));
                  }}
                  data-testid={`approval-template-${idx}-${key}`}
                >
                  {options.map((opt, oi) => (
                    <option key={oi} value={String(opt)}>
                      {optionLabel(field, opt)}
                      {oi === 0 ? ' — Original' : ` — Alt. ${oi}`}
                    </option>
                  ))}
                </select>
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  if (!show) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" onClick={onClose}>
      <div className="bg-white rounded-lg shadow-xl" style={{width:'95vw',maxWidth:'900px',maxHeight:'90vh',display:'flex',flexDirection:'column'}} onClick={(e) => e.stopPropagation()}>
        <div className="px-6 py-4 border-b flex justify-between items-center flex-shrink-0">
          <h3 className="text-lg font-bold flex items-center gap-2"><CheckCircle className="h-5 w-5 text-green-600" /> {readOnly ? 'Freigabe-Details' : 'Angebot freigeben'}</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 text-xl">&times;</button>
        </div>
        <div className="p-6 overflow-y-auto flex-1 space-y-4">
          <p className="text-sm text-gray-600">{readOnly ? 'Die folgenden Positionen und Alternativen wurden freigegeben.' : 'Wählen Sie die Positionen aus, die der Kunde bestätigt hat, und legen Sie die finalen Template-Werte fest. Nach der Freigabe werden die Alternativen aufgelöst.'}</p>

          {(quote.items || []).map((item, idx) => {
            const sel = approvalSelections[idx];
            if (!sel) return null;
            const mitZellen = zellenwahl(item);

            return (
              <div key={idx} className={`border rounded-lg overflow-hidden ${sel.selected ? 'border-green-300' : 'border-gray-200 opacity-60'}`}>
                <div className={`px-4 py-3 flex items-center gap-3 ${readOnly ? '' : 'cursor-pointer'} ${sel.selected ? 'bg-green-50' : 'bg-gray-50'}`}
                  onClick={() => {
                    if (readOnly) return;
                    const updated = [...approvalSelections];
                    updated[idx] = { ...updated[idx], selected: !updated[idx].selected };
                    setApprovalSelections(updated);
                  }}>
                  <input type="checkbox" checked={sel.selected} readOnly className="h-4 w-4 rounded" disabled={readOnly} data-testid={`approval-pos-${idx}`} />
                  <span className="font-semibold text-sm">Position {sel.position_number}</span>
                  <span className="text-sm text-gray-600">– {item.article_name}</span>
                  <span className="text-xs text-gray-400 ml-auto">{(item.quantity || 0).toLocaleString('de-DE')} Stk.</span>
                </div>

                {sel.selected && (
                  <div className="px-4 py-3 border-t space-y-3">
                    {/* Preiszeilen voller Identität: Wahl in der Maske */}
                    {mitZellen && renderZellenwahl(item, idx)}

                    {/* Staffelmenge Auswahl */}
                    {!mitZellen && sel.available_quantities.length > 1 && (
                      <div>
                        <div className="text-xs font-semibold text-gray-500 uppercase mb-1">Staffelmenge</div>
                        <div className="flex flex-wrap gap-2">
                          {sel.available_quantities.map((qty) => (
                            <label key={qty} className={`flex items-center gap-1.5 px-3 py-1.5 rounded border text-sm ${readOnly ? '' : 'cursor-pointer'} transition-colors ${sel.selected_quantity === qty ? 'bg-green-100 border-green-400 font-semibold' : 'bg-white border-gray-200 hover:bg-blue-50'}`}>
                              <input
                                type="radio"
                                name={`appr-qty-${idx}`}
                                checked={sel.selected_quantity === qty}
                                disabled={readOnly}
                                onChange={() => {
                                  if (readOnly) return;
                                  const updated = [...approvalSelections];
                                  updated[idx] = { ...updated[idx], selected_quantity: qty };
                                  setApprovalSelections(updated);
                                }}
                                className="w-3 h-3"
                                data-testid={`approval-qty-${idx}-${qty}`}
                              />
                              <span>{qty.toLocaleString('de-DE')} Stk</span>
                            </label>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Fixe Alternativen (Material + Druck) */}
                    {!mitZellen && renderFixedAlternatives(item, idx)}

                    {/* Template-Alternativen */}
                    {renderTemplateAlternatives(item, idx)}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        <div className="px-6 py-3 border-t flex justify-between items-center flex-shrink-0">
          <div>
            <span className="text-sm text-gray-500">{approvalSelections.filter(s => s.selected).length} von {approvalSelections.length} Position(en) {readOnly ? 'freigegeben' : 'ausgewählt'}</span>
            {!readOnly && ohneVk.length > 0 && (
              <p className="text-sm font-medium text-red-600" data-testid="approval-ohne-vk">
                Freigabe gesperrt: Position {ohneVk.join(', ')} ohne Verkaufspreis für die gewählte Menge.
              </p>
            )}
            {!readOnly && ohneMengeListe.length > 0 && (
              <p className="text-sm font-medium text-red-600" data-testid="approval-ohne-menge">
                Freigabe gesperrt: Position {ohneMengeListe.join(', ')} ohne Menge.
              </p>
            )}
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>{readOnly ? 'Schließen' : 'Abbrechen'}</Button>
            {!readOnly && (
              <Button onClick={saveApproval} disabled={gesperrt} className="bg-green-600 hover:bg-green-700" data-testid="confirm-approval-btn">
                <CheckCircle className="h-4 w-4 mr-2" />Freigeben
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default ApprovalModal;
