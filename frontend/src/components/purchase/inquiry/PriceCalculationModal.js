import React, { useState } from 'react';
import { Button } from '../../ui/button';
import { Calculator, X, ChevronDown, ChevronUp, Eye } from 'lucide-react';
import { druckText } from '../../shared/preiszeilenErzeugen';
import { volleIdentitaet } from '../../../utils/preiszeilen';

const PriceCalculationModal = ({ selectedItem, initialForm, initialResult, variants, onClose, resolveProperty = (v) => v }) => {
  const form = initialForm;
  const result = initialResult;
  const [expandedVariant, setExpandedVariant] = useState(null);

  const hasVariants = variants && variants.length > 0;
  const hasAnyData = result || form?.folientyp || (hasVariants && variants.some(v => v.price_calculation?.result));

  const renderValue = (val) => val || '-';
  // Material, Stärke und Menge der Zeile sind die angefragte Zeile; was der
  // Dialog „Alle kalkulieren“ geschickt hat, steht seit 2026-11-27 getrennt in
  // `price_calculation.eingaben` (CLAUDE.md §5.4) - beides nicht verwechseln.
  const verbundText = (liste, materialFeld, staerkeFeld) => (liste || [])
    .map((x) => `${x?.[materialFeld] || '?'}${x?.[staerkeFeld] ? ` ${x[staerkeFeld]}µ` : ''}`);

  const renderResultBlock = (r) => (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-3">
        {[['Program', r.program], ['Diff. Pr./Quot', r.diff_pr_quot], ['Program Kg Preise', r.program_kg_preise], ['Quotation Kg Preise', r.quotation_kg_preise], ['Gesamt KG', r.gesamt_kg], ['KG/1.000stk.', r.kg_per_1000]].map(([l, val]) => (
          <div key={l} className="bg-gray-50 rounded-lg p-3"><p className="text-xs text-gray-600">{l}</p><p className="font-semibold text-lg">{val || '-'}</p></div>
        ))}
      </div>
      {r.preise?.some(p => p?.v || p?.vk_3_rabatt || p?.vk_5_rabatt) && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-3">
          <p className="text-xs font-semibold text-blue-700 mb-2">Verkaufspreise (Info)</p>
          <div className="grid grid-cols-3 gap-3">
            {r.preise.filter(p => p?.v || p?.vk_3_rabatt || p?.vk_5_rabatt).map((p, pi) => (
              <div key={pi} className="bg-white rounded p-2 border border-blue-100">
                {p.v && <div className="flex justify-between text-sm"><span className="text-gray-600">VK:</span><span className="font-semibold">{p.v}</span></div>}
                {p.vk_3_rabatt && <div className="flex justify-between text-sm"><span className="text-gray-600">VK -3%:</span><span className="font-medium">{p.vk_3_rabatt}</span></div>}
                {p.vk_5_rabatt && <div className="flex justify-between text-sm"><span className="text-gray-600">VK -5%:</span><span className="font-medium">{p.vk_5_rabatt}</span></div>}
              </div>
            ))}
          </div>
        </div>
      )}
      {r.rpt?.some(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt) && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
          <p className="text-xs font-semibold text-amber-700 mb-2">RPT-Preise (Info)</p>
          <div className="grid grid-cols-3 gap-3">
            {r.rpt.filter(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt).map((rr, ri) => (
              <div key={ri} className="bg-white rounded p-2 border border-amber-100">
                {rr.art && <div className="text-xs font-semibold text-amber-800 mb-1">{rr.art}</div>}
                {rr.vk && <div className="flex justify-between text-sm"><span className="text-gray-600">VK:</span><span className="font-semibold">{rr.vk}</span></div>}
                {rr.vk_3_rabatt && <div className="flex justify-between text-sm"><span className="text-gray-600">VK -3%:</span><span className="font-medium">{rr.vk_3_rabatt}</span></div>}
                {rr.vk_5_rabatt && <div className="flex justify-between text-sm"><span className="text-gray-600">VK -5%:</span><span className="font-medium">{rr.vk_5_rabatt}</span></div>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{maxWidth: '900px', maxHeight: '90vh', overflowY: 'auto'}} onClick={(e) => e.stopPropagation()}>
        {/* Schließen-Knopf rechts oben: `modal-header` allein setzt ihn unter den Titel. */}
        <div className="modal-header flex justify-between items-center">
          <h3 className="modal-title flex items-center"><Eye className="h-5 w-5 mr-2 text-blue-600" />Kalkulation - Position {selectedItem?.position_number}</h3>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Schließen" data-testid="price-calc-close"><X className="h-4 w-4" /></Button>
        </div>
        <div className="modal-body space-y-4">
          {!hasAnyData && (
            <div className="text-center py-8 text-gray-500">
              <Calculator className="h-10 w-10 mx-auto mb-3 text-gray-300" />
              <p className="text-sm">Noch keine Kalkulation vorhanden.</p>
              <p className="text-xs text-gray-400 mt-1">Bitte "Alle kalkulieren" verwenden, um eine Kalkulation durchzuführen.</p>
            </div>
          )}

          {hasAnyData && (
            <>
              {/* Saved parameters overview */}
              {form?.folientyp && (
                <div className="border rounded-lg p-4 bg-gray-50 space-y-3">
                  <h4 className="text-sm font-semibold text-gray-700">Kalkulationsparameter</h4>
                  <div className="grid grid-cols-3 gap-x-6 gap-y-2 text-sm">
                    <div><span className="text-xs text-gray-500">Folientyp</span><p className="font-medium">{renderValue(form.folientyp)}</p></div>
                    {!hasVariants && <div><span className="text-xs text-gray-500">Material</span><p className="font-medium">{renderValue(form.material)}</p></div>}
                    {!hasVariants && <div><span className="text-xs text-gray-500">Stärke (µ)</span><p className="font-medium">{renderValue(form.material_staerke)}</p></div>}
                    {!hasVariants && <div><span className="text-xs text-gray-500">Quotation</span><p className="font-medium">{renderValue(form.quotation)}</p></div>}
                    {!hasVariants && <div><span className="text-xs text-gray-500">Menge</span><p className="font-medium">{renderValue(form.menge)}</p></div>}
                    <div><span className="text-xs text-gray-500">Klebverschluss</span><p className="font-medium">{renderValue(form.klebverschluss)}</p></div>
                    <div><span className="text-xs text-gray-500">Stanzung</span><p className="font-medium">{renderValue(form.stanzung)}</p></div>
                    <div><span className="text-xs text-gray-500">Druck</span><p className="font-medium">{renderValue(form.druck)}</p></div>
                    <div><span className="text-xs text-gray-500">Inlay</span><p className="font-medium">{renderValue(form.inlay)}</p></div>
                    {form.masse_breite && <div><span className="text-xs text-gray-500">Breite (mm)</span><p className="font-medium">{form.masse_breite}</p></div>}
                    {form.masse_laenge && <div><span className="text-xs text-gray-500">Länge (mm)</span><p className="font-medium">{form.masse_laenge}</p></div>}
                    {form.druckkosten && <div><span className="text-xs text-gray-500">Druckkosten</span><p className="font-medium">{form.druckkosten}</p></div>}
                    {form.fob_zu_dap && <div><span className="text-xs text-gray-500">FOB zu DAP</span><p className="font-medium">Ja</p></div>}
                  </div>
                  {/* Verbundmaterialien */}
                  {!hasVariants && form.verbund_materialien?.length > 0 && (
                    <div>
                      <span className="text-xs text-gray-500">Verbundmaterialien</span>
                      <div className="flex gap-2 mt-0.5">{form.verbund_materialien.map((vm, i) => (
                        <span key={i} className="bg-white border rounded px-2 py-0.5 text-sm">{vm.material || '?'} {vm.staerke ? `${vm.staerke}µ` : ''}</span>
                      ))}</div>
                    </div>
                  )}
                  {/* Extra options */}
                  {[form.extra_beutel && `Extra Beutel: ${form.extra_beutel_wert}`, form.verschnitt && `Verschnitt: ${form.verschnitt_wert}`, form.seitentasche && `Seitentasche: ${form.seitentasche_wert}`, form.bodenfalte && `Bodenfalte: ${form.bodenfalte_wert}`, form.falten && `Falten: ${form.falten_wert}`, form.header && `Header: ${form.header_wert}`, form.breite_unten && `Breite Unten: ${form.breite_unten_wert}`].filter(Boolean).length > 0 && (
                    <div>
                      <span className="text-xs text-gray-500">Zusätzliche Optionen</span>
                      <div className="flex flex-wrap gap-1.5 mt-0.5">
                        {[form.extra_beutel && `Extra Beutel: ${form.extra_beutel_wert}`, form.verschnitt && `Verschnitt: ${form.verschnitt_wert}`, form.seitentasche && `Seitentasche: ${form.seitentasche_wert}`, form.bodenfalte && `Bodenfalte: ${form.bodenfalte_wert}`, form.falten && `Falten: ${form.falten_wert}`, form.header && `Header: ${form.header_wert}`, form.breite_unten && `Breite Unten: ${form.breite_unten_wert}`].filter(Boolean).map((opt, i) => (
                          <span key={i} className="bg-blue-50 border border-blue-200 rounded px-2 py-0.5 text-xs">{opt}</span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* Variant parameters + results */}
              {hasVariants && (
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-gray-700">Artikel</h4>
                  {variants.map((v, i) => {
                    const vCalc = v.price_calculation;
                    const vResult = vCalc?.result;
                    const isExpanded = expandedVariant === i;
                    return (
                      <div key={i} className="border rounded-lg overflow-hidden" data-testid={`variant-result-${i}`}>
                        <button onClick={() => setExpandedVariant(isExpanded ? null : i)}
                          className={`w-full flex items-center justify-between px-4 py-3 text-left text-sm font-medium ${v.is_base ? 'bg-blue-50' : 'bg-gray-50'} hover:bg-gray-100`}>
                          <div className="flex items-center gap-2">
                            {v.is_base && <span className="text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded font-medium">Basis</span>}
                            <span>{v.label}</span>
                            {vCalc?.eingaben?.material && <span className="text-xs text-gray-500 ml-1" data-testid={`variant-calc-material-${i}`}>Kalkulation: {vCalc.eingaben.material}</span>}
                            {vResult?.program && <span className="text-xs text-green-600 ml-2">Program: {vResult.program}</span>}
                            {!vResult && <span className="text-xs text-gray-400 ml-2">Keine Kalkulation</span>}
                          </div>
                          {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                        {isExpanded && (
                          <div className="p-4 bg-white space-y-3">
                            {/* Angefragte Zeile */}
                            <div className="text-sm bg-gray-50 rounded p-2.5" data-testid={`variant-angefragt-${i}`}>
                              <p className="text-xs font-semibold text-gray-600 mb-1">Angefragte Zeile</p>
                              <div className="grid grid-cols-4 gap-x-4 gap-y-1">
                                <div><span className="text-xs text-gray-500">Material</span><p className="font-medium">{renderValue(v.material)}</p></div>
                                <div><span className="text-xs text-gray-500">Stärke (µ)</span><p className="font-medium">{renderValue(v.material_thickness)}</p></div>
                                <div><span className="text-xs text-gray-500">Menge</span><p className="font-medium">{v.quantity ? v.quantity : 'ohne Menge'}</p></div>
                                <div><span className="text-xs text-gray-500">EK / 1.000</span><p className="font-medium">{renderValue(v.purchase_price_per_1000)}</p></div>
                              </div>
                              {/* Druck der Zeile (Preis je Kombination); eine Altzeile gilt für jeden Druck. */}
                              <p className="mt-1" data-testid={`variant-druck-${i}`}><span className="text-xs text-gray-500">Druck: </span>{volleIdentitaet(v) ? druckText(v, resolveProperty) : 'wie Position'}</p>
                              {v.compound_materials?.length > 0 && (
                                <p className="mt-1"><span className="text-xs text-gray-500">Verbund: </span>{verbundText(v.compound_materials, 'material', 'thickness').join(', ')}</p>
                              )}
                            </div>
                            {/* Kalkulationswerte (nur für die Kalkulation) */}
                            <div className="text-sm bg-purple-50 rounded p-2.5" data-testid={`variant-kalkulation-${i}`}>
                              <p className="text-xs font-semibold text-purple-700 mb-1">Kalkulationswerte</p>
                              {vCalc?.eingaben ? (
                                <>
                                  <div className="grid grid-cols-4 gap-x-4 gap-y-1">
                                    <div><span className="text-xs text-gray-500">Material</span><p className="font-medium">{renderValue(vCalc.eingaben.material)}</p></div>
                                    <div><span className="text-xs text-gray-500">Stärke (µ)</span><p className="font-medium">{renderValue(vCalc.eingaben.material_staerke)}</p></div>
                                    <div><span className="text-xs text-gray-500">Menge</span><p className="font-medium">{renderValue(vCalc.eingaben.menge)}</p></div>
                                    <div><span className="text-xs text-gray-500">Quotation</span><p className="font-medium">{renderValue(vCalc.eingaben.quotation)}</p></div>
                                  </div>
                                  {vCalc.druck && <p className="mt-1"><span className="text-xs text-gray-500">Druck: </span>{vCalc.druck}</p>}
                                  {vCalc.eingaben.verbund_materialien?.length > 0 && (
                                    <p className="mt-1"><span className="text-xs text-gray-500">Verbund: </span>{verbundText(vCalc.eingaben.verbund_materialien, 'material', 'staerke').join(', ')}</p>
                                  )}
                                </>
                              ) : (
                                <p className="text-xs text-gray-400 italic">Keine Kalkulationswerte gespeichert.</p>
                              )}
                            </div>
                            {/* Variant result */}
                            {vResult && !vResult.error ? renderResultBlock(vResult) : (
                              <p className="text-sm text-gray-400 italic">{vResult?.error ? `Fehler: ${vResult.error}` : 'Noch nicht kalkuliert.'}</p>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Single result (no variants) */}
              {!hasVariants && result && (
                <div>
                  <h4 className="font-semibold text-sm mb-3 text-green-700">Kalkulationsergebnis</h4>
                  {renderResultBlock(result)}
                </div>
              )}

              {/* RPT Info (read-only) */}
              {form?.rpt_infos?.length > 0 && (
                <div className="border rounded-lg p-3 bg-amber-50 border-amber-200">
                  <h4 className="text-sm font-semibold mb-2">RPT-Info</h4>
                  <div className="grid grid-cols-3 gap-x-6 gap-y-1 text-sm">
                    {form.rpt_ek_preis && <div><span className="text-xs text-gray-500">EK Preis</span><p className="font-medium">{form.rpt_ek_preis}</p></div>}
                    {form.rpt_menge_val && <div><span className="text-xs text-gray-500">RPT-Menge</span><p className="font-medium">{form.rpt_menge_val}</p></div>}
                    {form.rpt_material && <div><span className="text-xs text-gray-500">Material</span><p className="font-medium">{form.rpt_material}</p></div>}
                    <div><span className="text-xs text-gray-500">Klebverschluss</span><p className="font-medium">{form.rpt_klebverschluss || '-'}</p></div>
                    <div><span className="text-xs text-gray-500">Druck</span><p className="font-medium">{form.rpt_druck || '-'}</p></div>
                    <div><span className="text-xs text-gray-500">Verbundmaterial</span><p className="font-medium">{form.rpt_verbundmaterial || '-'}</p></div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
        <div className="modal-footer flex justify-end"><Button variant="ghost" onClick={onClose}>Schließen</Button></div>
      </div>
    </div>
  );
};

export default PriceCalculationModal;
