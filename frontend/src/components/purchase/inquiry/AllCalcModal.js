import React, { useState } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Calculator, X, ChevronDown, ChevronUp } from 'lucide-react';
import { useToast } from '../../../hooks/use-toast';
import { priceCalcOptions, buildCalcPayload, PRICE_CALC_ENDPOINT, loadCalcMappings, zeilenEingaben, zeilenEingabenVollstaendig, zeilenPayload, kalkulierteZeile, zeilenDruck } from './calcUtils';
import { basiszeile, istAngeboten, materialSchluessel } from '../../../utils/preiszeilen';

/** Die Kalkulationseingaben aller Zeilen aller Positionen, je Position ein
 *  Array in der Reihenfolge von `form._variants` (CLAUDE.md §5.4). */
const startEingaben = (forms, materialMappings) => forms.map((form) => {
  const zeilen = form._variants || [];
  const basis = basiszeile(zeilen);
  const basisSchluessel = basis ? materialSchluessel(basis) : null;
  return zeilen.map((v) => zeilenEingaben(v, form, materialMappings,
    basisSchluessel !== null && materialSchluessel(v) === basisSchluessel));
});

/** „LDPE 50 µ – 10.000 Stk“ aus der Zeile, wenn sie kein `label` trägt. */
const zeilenText = (v) => v.label || [
  v.material, v.material_thickness ? `${v.material_thickness} µ` : '',
  v.quantity ? `${Number(v.quantity).toLocaleString('de-DE')} Stk` : '',
].filter(Boolean).join(' ');

/** Je Position die Zeilen, die gerechnet werden: nicht angebotene Zeilen
 *  (`is_offered: false`) erscheinen nicht, werden nicht gerechnet und sperren
 *  den Knopf nicht - gespeichert werden sie trotzdem mit (unverändert). */
const angeboteneStellen = (form) => (form._variants || [])
  .map((v, vi) => (istAngeboten(v) ? vi : null)).filter((vi) => vi !== null);

const AllCalcModal = ({
  apiClient, inquiryId, initialForms, materialMappings = [], druckMappings = [], printCosts = [],
  positionen = [], onClose, onSaved,
}) => {
  const { toast } = useToast();
  const [forms, setForms] = useState(initialForms);
  // Druck je Zeile (Preis je Kombination): eigener Kalkulationsdruck für
  // Zeilen mit anderem Druck als die Position, sonst `null` = der der Position.
  const druckDerZeile = (idx, v) => zeilenDruck(v, positionen[idx] || {}, druckMappings, printCosts);
  // Die Kalkulationswerte je Zeile stehen getrennt von der Zeile: der Dialog
  // ändert Material, Stärke, Verbund und Menge der Preiszeile nie.
  const [eingaben, setEingaben] = useState(() => startEingaben(initialForms, materialMappings));
  const [phase, setPhase] = useState('review');
  const [results, setResults] = useState(null);
  const [extraBeutelThresholds, setExtraBeutelThresholds] = useState([]);

  // Load extra beutel rules on mount
  React.useEffect(() => {
    (async () => {
      try {
        const { extraBeutelThresholds: ebt } = await loadCalcMappings(apiClient);
        setExtraBeutelThresholds(ebt);
      } catch { /* defaults remain empty */ }
    })();
  }, [apiClient]);

  const updateForm = (idx, field, value) => {
    const updated = [...forms];
    updated[idx] = { ...updated[idx], [field]: value };
    setForms(updated);
  };

  const setzeEingabe = (idx, vi, aenderung) => {
    setEingaben((alt) => alt.map((pos, i) => (i !== idx ? pos : pos.map((e, j) => (
      j !== vi ? e : { ...e, ...(typeof aenderung === 'function' ? aenderung(e) : aenderung) })))));
  };

  const parseWebhookResponse = (rawResult) => {
    if (Array.isArray(rawResult) && rawResult[0]?.body) return rawResult[0].body;
    return rawResult;
  };

  const parseSingleResponse = (rawResult) => {
    if (Array.isArray(rawResult) && rawResult[0]?.body) return rawResult[0].body[0] || rawResult[0].body;
    if (rawResult?.body) return Array.isArray(rawResult.body) ? rawResult.body[0] : rawResult.body;
    return Array.isArray(rawResult) ? rawResult[0] : rawResult;
  };

  const calculateAll = async () => {
    setPhase('loading');
    setResults(null);

    // Check if any position has variants
    const hasAnyVariants = forms.some(f => f._variants && f._variants.length > 0);

    try {
      if (!hasAnyVariants) {
        // Original behavior: send all positions in one batch
        const payloads = forms.map(form => buildCalcPayload(form, form, extraBeutelThresholds));
        // Ueber das Backend statt direkt zu Make.com (AUDIT.md #2). axios wirft
        // bei !2xx von selbst, die explizite ok-Pruefung entfaellt damit.
        const response = await apiClient.post(PRICE_CALC_ENDPOINT, { positions: payloads });
        const result = parseWebhookResponse(response.data);
        setResults({ mode: 'simple', result, payloads });

        // Auto-save all
        for (let i = 0; i < forms.length; i++) {
          const calcData = { ...forms[i], result: Array.isArray(result) ? result[i] : result };
          delete calcData._variants;
          delete calcData._itemIndex;
          await apiClient.put(`/purchase-inquiries/${inquiryId}/items/${i}/price-calculation`, calcData);
        }
      } else {
        // Variant-aware: for each position, either calculate variants or single
        const positionResults = [];
        for (let idx = 0; idx < forms.length; idx++) {
          const form = forms[idx];
          const variants = form._variants || [];
          const itemIndex = form._itemIndex ?? idx;

          if (variants.length > 0) {
            // Calculate each variant separately
            const variantResults = [];
            const zeilenWerte = eingaben[idx] || [];
            for (const [vi, v] of variants.entries()) {
              // Nicht angeboten: nicht rechnen, Zeile unverändert lassen.
              if (!istAngeboten(v)) {
                variantResults.push({ variant: v, result: null, uebersprungen: true });
                continue;
              }
              const payload = zeilenPayload(form, zeilenWerte[vi] || {}, extraBeutelThresholds, druckDerZeile(idx, v));
              try {
                const resp = await apiClient.post(PRICE_CALC_ENDPOINT, { positions: [payload] });
                variantResults.push({ variant: v, result: parseSingleResponse(resp.data) });
              } catch (err) {
                variantResults.push({ variant: v, result: { error: err.message } });
              }
            }
            positionResults.push({ form, itemIndex, hasVariants: true, variantResults: variantResults.filter((r) => !r.uebersprungen) });

            // Gespeichert wird je Zeile nur, was dazugehört: EK aus der
            // Quotation, Kalkulationswerte und Ergebnis - nie `form._variants`
            // (das verschachtelte sich bis 2026-11-27 mit jedem Lauf) und nie
            // die Kalkulationswerte in Material, Stärke, Verbund oder Menge.
            const updatedVariants = variants.map((v, vi) => (
              variantResults[vi]?.uebersprungen ? v
                : kalkulierteZeile(v, form, zeilenWerte[vi] || {}, variantResults[vi]?.result, druckDerZeile(idx, v))
            ));
            await apiClient.put(`/purchase-inquiries/${inquiryId}/items/${itemIndex}/variants`, updatedVariants);
          } else {
            // Single position calculation
            const payload = buildCalcPayload(form, form, extraBeutelThresholds);
            try {
              const resp = await apiClient.post(PRICE_CALC_ENDPOINT, { positions: [payload] });
              const parsed = parseSingleResponse(resp.data);
              positionResults.push({ form, itemIndex, hasVariants: false, result: parsed });

              const calcData = { ...form, result: parsed };
              delete calcData._variants;
              delete calcData._itemIndex;
              await apiClient.put(`/purchase-inquiries/${inquiryId}/items/${itemIndex}/price-calculation`, calcData);
            } catch (err) {
              positionResults.push({ form, itemIndex, hasVariants: false, result: { error: err.message } });
            }
          }
        }
        setResults({ mode: 'variants', positionResults });
      }

      setPhase('results');
      if (onSaved) onSaved();
      toast({ title: "Erfolg", description: `Kalkulation gespeichert` });
      // Modal nach kurzer Verzögerung automatisch schließen
      setTimeout(() => { if (onClose) onClose(); }, 1200);
    } catch (error) {
      toast({ title: "Fehler", description: `Kalkulation fehlgeschlagen: ${error.message}`, variant: "destructive" });
      setPhase('review');
    }
  };

  const renderResultBlock = (r) => (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-2 text-sm">
        {[['Program', r.program], ['Diff. Pr./Quot', r.diff_pr_quot], ['Program Kg Preise', r.program_kg_preise], ['Quotation Kg Preise', r.quotation_kg_preise], ['Gesamt KG', r.gesamt_kg], ['KG/1.000', r.kg_per_1000]].map(([label, val]) => (
          <div key={label} className="bg-gray-50 rounded p-2"><span className="text-xs text-gray-500">{label}</span><p className="font-semibold">{val || '-'}</p></div>
        ))}
      </div>
      {r.preise?.some(p => p?.v || p?.vk_3_rabatt || p?.vk_5_rabatt) && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-2">
          <p className="text-xs font-semibold text-blue-700 mb-1.5">Verkaufspreise (Info)</p>
          <div className="grid grid-cols-3 gap-2">
            {r.preise.filter(p => p?.v || p?.vk_3_rabatt || p?.vk_5_rabatt).map((p, pi) => (
              <div key={pi} className="bg-white rounded p-1.5 border border-blue-100 text-sm">
                {p.v && <div className="flex justify-between"><span className="text-gray-600">VK:</span><span className="font-semibold">{p.v}</span></div>}
                {p.vk_3_rabatt && <div className="flex justify-between"><span className="text-gray-600">VK -3%:</span><span className="font-medium">{p.vk_3_rabatt}</span></div>}
                {p.vk_5_rabatt && <div className="flex justify-between"><span className="text-gray-600">VK -5%:</span><span className="font-medium">{p.vk_5_rabatt}</span></div>}
              </div>
            ))}
          </div>
        </div>
      )}
      {r.rpt?.some(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt) && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-2">
          <p className="text-xs font-semibold text-amber-700 mb-1.5">RPT-Preise (Info)</p>
          <div className="grid grid-cols-3 gap-2">
            {r.rpt.filter(rr => rr?.vk || rr?.vk_3_rabatt || rr?.vk_5_rabatt).map((rr, ri) => (
              <div key={ri} className="bg-white rounded p-1.5 border border-amber-100 text-sm">
                {rr.art && <div className="text-xs font-semibold text-amber-800 mb-0.5">{rr.art}</div>}
                {rr.vk && <div className="flex justify-between"><span className="text-gray-600">VK:</span><span className="font-semibold">{rr.vk}</span></div>}
                {rr.vk_3_rabatt && <div className="flex justify-between"><span className="text-gray-600">VK -3%:</span><span className="font-medium">{rr.vk_3_rabatt}</span></div>}
                {rr.vk_5_rabatt && <div className="flex justify-between"><span className="text-gray-600">VK -5%:</span><span className="font-medium">{rr.vk_5_rabatt}</span></div>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" onClick={() => phase !== 'loading' && onClose()}>
      <div className="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="sticky top-0 bg-white border-b px-6 py-4 flex justify-between items-center z-10">
          <h3 className="text-xl font-bold flex items-center gap-2"><Calculator className="h-5 w-5" />Kalkulation - Alle Positionen</h3>
          <button onClick={() => phase !== 'loading' && onClose()} className="text-gray-400 hover:text-gray-600 text-xl">&times;</button>
        </div>
        <div className="p-6">
          {/* REVIEW PHASE */}
          {phase === 'review' && (
            <div className="space-y-4">
              {forms.map((form, idx) => {
                const hasVariants = form._variants && form._variants.length > 0;
                const stellen = angeboteneStellen(form);
                return (
                  <div key={idx} className="border rounded-lg overflow-hidden">
                    <div className="bg-blue-50 px-4 py-2 font-semibold text-sm text-blue-800 flex items-center justify-between">
                      <span>Position {form.position_number} – {form.article_name}</span>
                      {hasVariants && <span className="text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded">{stellen.length} Artikel</span>}
                    </div>
                    <div className="p-4 space-y-3">
                      {/* Quotation & Menge – nur ohne Artikel */}
                      {!hasVariants && (
                        <div className="grid grid-cols-2 gap-3 bg-blue-50 border border-blue-200 rounded p-2">
                          <div><label className="text-xs text-gray-600 font-semibold">QUOTATION *</label><Input type="number" step="0.01" className="text-sm" value={form.quotation} onChange={e => updateForm(idx, 'quotation', e.target.value)} /></div>
                          <div><label className="text-xs text-gray-600 font-semibold">Menge (T.) *</label>
                            <div className="relative"><Input type="number" step="0.001" className="text-sm pr-8" value={form.menge ? (parseFloat(form.menge) / 1000) : ''} onChange={e => { const t = parseFloat(e.target.value); updateForm(idx, 'menge', t ? Math.round(t * 1000) : ''); }} /><span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-400 pointer-events-none">T.</span></div>
                          </div>
                        </div>
                      )}

                      {/* Editable Variant info */}
                      {hasVariants && (
                        <div className="bg-purple-50 border border-purple-200 rounded p-2">
                          <p className="text-xs text-purple-700 font-medium mb-2">{stellen.length} Artikel – einzeln kalkuliert. Die Kalkulationswerte gelten nur für die Kalkulation und ändern die angefragte Zeile nicht; die Quotation wird als EK der Zeile übernommen.{stellen.length < form._variants.length ? ` Nicht angebotene Artikel (${form._variants.length - stellen.length}) werden nicht kalkuliert.` : ''}</p>
                          <div className="space-y-2">
                            {stellen.map((vi) => {
                              const v = form._variants[vi];
                              const e = eingaben[idx]?.[vi] || {};
                              const zd = druckDerZeile(idx, v);
                              const verbund = e.verbund_materialien || [];
                              const tid = `all-calc-zeile-${idx}-${vi}`;
                              const setzeVerbund = (neuerVerbund) => setzeEingabe(idx, vi, { verbund_materialien: neuerVerbund });
                              return (
                              <div key={v.id || vi} className="bg-white border border-purple-100 rounded p-2" data-testid={tid}>
                                <div className="flex items-center gap-2 mb-1.5">
                                  {v.is_base && <span className="bg-blue-100 text-blue-700 px-1 py-0.5 rounded text-[10px]">Basis</span>}
                                  <span className="text-xs text-gray-500">Angefragte Zeile:</span>
                                  <span className="text-xs font-medium text-purple-700" data-testid={`${tid}-angefragt`}>{zeilenText(v)}</span>
                                  <span className="text-xs text-gray-500" data-testid={`${tid}-druck`}>· Druck (Kalkulation): {zd ? zd.druck : (form.druck || '–')}{zd ? ' (Druck der Zeile)' : ''}</span>
                                </div>
                                <div className="grid grid-cols-4 gap-3">
                                  <div>
                                    <label className="text-xs text-gray-500">Kalkulation: Material *</label>
                                    <select className="form-input text-sm w-full" data-testid={`${tid}-material`} value={e.material || ''} onChange={ev => setzeEingabe(idx, vi, { material: ev.target.value })}>
                                      <option value="">--</option>{priceCalcOptions.material.map(o => <option key={o} value={o}>{o}</option>)}
                                    </select>
                                  </div>
                                  <div>
                                    <label className="text-xs text-gray-500">Kalkulation: Stärke (µ)</label>
                                    <Input type="number" className="text-sm" data-testid={`${tid}-staerke`} value={e.material_staerke ?? ''} onChange={ev => setzeEingabe(idx, vi, { material_staerke: ev.target.value })} />
                                  </div>
                                  <div>
                                    <label className="text-xs text-gray-500">Kalkulation: Menge *</label>
                                    <Input type="number" className="text-sm" data-testid={`${tid}-menge`} value={e.menge ?? ''} onChange={ev => setzeEingabe(idx, vi, { menge: ev.target.value })} />
                                  </div>
                                  <div>
                                    <label className="text-xs text-gray-500">Quotation (= EK der Zeile) *</label>
                                    <Input type="number" step="0.01" className="text-sm" data-testid={`${tid}-quotation`} value={e.quotation ?? ''} onChange={ev => setzeEingabe(idx, vi, { quotation: ev.target.value })} />
                                  </div>
                                </div>
                                {/* Verbundmaterialien der Kalkulation */}
                                <div className="mt-2 bg-gray-50 rounded p-2">
                                  <div className="flex justify-between items-center">
                                    <span className="text-xs text-gray-500 font-medium">Kalkulation: Verbundmaterialien</span>
                                    {verbund.length < 3 && (
                                      <button type="button" className="text-xs text-primary hover:underline" data-testid={`${tid}-verbund-neu`} onClick={() => setzeVerbund([...verbund, { material: '', staerke: '' }])}>+ Hinzufügen</button>
                                    )}
                                  </div>
                                  {verbund.length === 0 ? <p className="text-xs text-gray-400 italic">Keine</p> : (
                                    <div className="space-y-1.5 mt-1">{verbund.map((vm, ci) => (
                                      <div key={ci} className="flex gap-2 items-center">
                                        <select className="form-input text-sm flex-1" data-testid={`${tid}-verbund-${ci}-material`} value={vm.material || ''} onChange={ev => setzeVerbund(verbund.map((x, i) => (i === ci ? { ...x, material: ev.target.value } : x)))}>
                                          <option value="">Material</option>{priceCalcOptions.material.map(o => <option key={o} value={o}>{o}</option>)}
                                        </select>
                                        <Input type="number" className="w-24 text-sm" placeholder="µ" data-testid={`${tid}-verbund-${ci}-staerke`} value={vm.staerke ?? ''} onChange={ev => setzeVerbund(verbund.map((x, i) => (i === ci ? { ...x, staerke: ev.target.value } : x)))} />
                                        <button type="button" className="text-red-400 hover:text-red-600" onClick={() => setzeVerbund(verbund.filter((_, i) => i !== ci))}><X className="h-3.5 w-3.5" /></button>
                                      </div>
                                    ))}</div>
                                  )}
                                </div>
                              </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* Folientyp immer, Material & Stärke nur ohne Artikel */}
                      <div className={`grid ${hasVariants ? 'grid-cols-1' : 'grid-cols-3'} gap-3 text-sm`}>
                        <div><label className="text-xs text-gray-500">Folientyp *</label><select className="form-input text-sm w-full" value={form.folientyp} onChange={e => updateForm(idx, 'folientyp', e.target.value)}><option value="">Auswählen</option>{priceCalcOptions.folientyp.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                        {!hasVariants && (
                          <div><label className="text-xs text-gray-500">Material *</label><select className="form-input text-sm w-full" value={form.material} onChange={e => updateForm(idx, 'material', e.target.value)}><option value="">Auswählen</option>{priceCalcOptions.material.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                        )}
                        {!hasVariants && (
                          <div><label className="text-xs text-gray-500">Stärke (µ)</label><Input type="number" className="text-sm" value={form.material_staerke} onChange={e => updateForm(idx, 'material_staerke', e.target.value)} /></div>
                        )}
                      </div>

                      {/* Verbundmaterialien – nur ohne Artikel */}
                      {!hasVariants && (
                        <div className="bg-gray-50 border rounded p-2">
                          <div className="flex justify-between items-center mb-1">
                            <span className="text-xs text-gray-500 font-medium">Verbundmaterialien</span>
                            {(form.verbund_materialien || []).length < 3 && (
                              <button type="button" className="text-xs text-primary hover:underline" onClick={() => { const u = [...forms]; u[idx] = { ...form, verbund_materialien: [...(form.verbund_materialien || []), { material: '', staerke: '' }] }; setForms(u); }}>+ Hinzufügen</button>
                            )}
                          </div>
                          {(form.verbund_materialien || []).length === 0 ? <p className="text-xs text-gray-400 italic">Keine</p> : (
                            <div className="space-y-1">{form.verbund_materialien.map((vm, vi) => (
                              <div key={vi} className="flex gap-2 items-center">
                                <select className="form-input text-xs flex-1" value={vm.material} onChange={e => { const u = [...forms]; const vms = [...form.verbund_materialien]; vms[vi] = { ...vm, material: e.target.value }; u[idx] = { ...form, verbund_materialien: vms }; setForms(u); }}><option value="">Material</option>{priceCalcOptions.material.map(o => <option key={o} value={o}>{o}</option>)}</select>
                                <Input type="number" className="w-20 text-xs h-7" placeholder="µ" value={vm.staerke} onChange={e => { const u = [...forms]; const vms = [...form.verbund_materialien]; vms[vi] = { ...vm, staerke: e.target.value }; u[idx] = { ...form, verbund_materialien: vms }; setForms(u); }} />
                                <button type="button" className="text-red-400 hover:text-red-600" onClick={() => { const u = [...forms]; u[idx] = { ...form, verbund_materialien: form.verbund_materialien.filter((_, i) => i !== vi) }; setForms(u); }}><X className="h-3.5 w-3.5" /></button>
                              </div>
                            ))}</div>
                          )}
                        </div>
                      )}

                      <div className="grid grid-cols-4 gap-3 text-sm">
                        <div><label className="text-xs text-gray-500">Klebverschl.</label><select className="form-input text-sm w-full" value={form.klebverschluss} onChange={e => updateForm(idx, 'klebverschluss', e.target.value)}><option value="">Auswählen</option>{priceCalcOptions.klebverschluss.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                        <div><label className="text-xs text-gray-500">Stanzung</label><select className="form-input text-sm w-full" value={form.stanzung} onChange={e => updateForm(idx, 'stanzung', e.target.value)}>{priceCalcOptions.stanzung.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                        <div><label className="text-xs text-gray-500">Druck</label><select className="form-input text-sm w-full" value={form.druck} onChange={e => updateForm(idx, 'druck', e.target.value)}>{priceCalcOptions.druck.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                        <div><label className="text-xs text-gray-500">Inlay</label><select className="form-input text-sm w-full" value={form.inlay} onChange={e => updateForm(idx, 'inlay', e.target.value)}>{priceCalcOptions.inlay.map(o => <option key={o} value={o}>{o}</option>)}</select></div>
                      </div>
                      <div className="grid grid-cols-4 gap-3 text-sm">
                        <div><label className="text-xs text-gray-500">Breite (mm)</label><Input type="number" className="text-sm" value={form.masse_breite} onChange={e => updateForm(idx, 'masse_breite', e.target.value)} /></div>
                        <div><label className="text-xs text-gray-500">Länge (mm)</label><Input type="number" className="text-sm" value={form.masse_laenge} onChange={e => updateForm(idx, 'masse_laenge', e.target.value)} /></div>
                        <div><label className="text-xs text-gray-500">Druckkosten</label><Input type="number" className="text-sm" value={form.druckkosten} onChange={e => updateForm(idx, 'druckkosten', e.target.value)} /></div>
                      </div>
                      <div className="flex flex-wrap gap-4 text-sm">
                        {[
                          { key: 'fob_zu_dap', label: 'FOB→DAP' },
                          { key: 'verschnitt', label: 'Verschnitt', wert: 'verschnitt_wert' },
                          { key: 'extra_beutel', label: 'Extra Beutel', wert: 'extra_beutel_wert' },
                          { key: 'seitentasche', label: 'Seitentasche', wert: 'seitentasche_wert' },
                          { key: 'bodenfalte', label: 'Bodenfalte', wert: 'bodenfalte_wert' },
                          { key: 'falten', label: 'Falten', wert: 'falten_wert' },
                          { key: 'header', label: 'Header', wert: 'header_wert' },
                          { key: 'breite_unten', label: 'Breite Unten', wert: 'breite_unten_wert' },
                        ].map(({ key, label, wert }) => (
                          <label key={key} className="flex items-center gap-1 text-xs">
                            <input type="checkbox" checked={form[key]} onChange={e => updateForm(idx, key, e.target.checked)} />{label}
                            {wert && form[key] && <Input type="number" className="w-16 text-xs h-6" value={form[wert]} onChange={e => updateForm(idx, wert, e.target.value)} />}
                          </label>
                        ))}
                      </div>
                      {/* RPT Info */}
                      {form.rpt_infos?.length > 0 && (
                        <div className="bg-amber-50 border border-amber-200 rounded p-2">
                          <span className="text-xs text-gray-600 font-semibold block mb-2">RPT-Info</span>
                          <div className="grid grid-cols-3 gap-3 text-sm">
                            <div><label className="text-xs text-gray-500">EK Preis</label><Input type="number" step="0.01" className="text-sm" value={form.rpt_ek_preis} onChange={e => updateForm(idx, 'rpt_ek_preis', e.target.value)} /></div>
                            <div><label className="text-xs text-gray-500">RPT-Menge</label><Input type="number" className="text-sm" value={form.rpt_menge_val} onChange={e => updateForm(idx, 'rpt_menge_val', e.target.value)} /></div>
                            <div><label className="text-xs text-gray-500">Material</label><Input type="text" className="text-sm" value={form.rpt_material} onChange={e => updateForm(idx, 'rpt_material', e.target.value)} /></div>
                            <div><label className="text-xs text-gray-500">Klebverschluss</label><select className="form-input text-sm w-full" value={form.rpt_klebverschluss} onChange={e => updateForm(idx, 'rpt_klebverschluss', e.target.value)}><option value="Ja">Ja</option><option value="Nein">Nein</option></select></div>
                            <div><label className="text-xs text-gray-500">Druck</label><select className="form-input text-sm w-full" value={form.rpt_druck} onChange={e => updateForm(idx, 'rpt_druck', e.target.value)}><option value="Ja">Ja</option><option value="Nein">Nein</option></select></div>
                            <div><label className="text-xs text-gray-500">Verbundmaterial</label><select className="form-input text-sm w-full" value={form.rpt_verbundmaterial} onChange={e => updateForm(idx, 'rpt_verbundmaterial', e.target.value)}><option value="Ja">Ja</option><option value="Nein">Nein</option></select></div>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
              <div className="flex justify-center pt-2">
                <Button onClick={calculateAll} disabled={forms.some((f, fi) => {
                  const hasVariants = f._variants && f._variants.length > 0;
                  if (hasVariants) {
                    // Mit Zeilen: Folientyp der Position, je Zeile Kalkulationsmaterial,
                    // Menge und Quotation. Das Material der Position wird dann nicht
                    // geschickt (jede Zeile hat ihr eigenes) und steht nicht im Dialog.
                    const zeilenWerte = eingaben[fi] || [];
                    return !f.folientyp || !angeboteneStellen(f).every((vi) => zeilenEingabenVollstaendig(zeilenWerte[vi]));
                  }
                  return !f.folientyp || !f.material || !f.menge || !f.quotation;
                })} className="px-8 bg-green-600 hover:bg-green-700" data-testid="all-calc-submit-btn">
                  <Calculator className="h-4 w-4 mr-2" />Alle berechnen
                </Button>
              </div>
            </div>
          )}

          {/* LOADING PHASE */}
          {phase === 'loading' && (
            <div className="flex flex-col items-center justify-center py-12">
              <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-green-600 mb-4"></div>
              <p className="text-gray-600">Kalkulation wird berechnet...</p>
            </div>
          )}

          {/* RESULTS PHASE */}
          {phase === 'results' && results && (
            <div className="space-y-4">
              <div className="flex justify-between items-center">
                <p className="text-sm text-gray-500">Ergebnisse der Kalkulation</p>
                <Button variant="outline" size="sm" onClick={() => setPhase('review')}>Zurück zur Bearbeitung</Button>
              </div>

              {results.mode === 'simple' && Array.isArray(results.result) && (
                results.result.map((r, i) => (
                  <div key={i} className="border rounded-lg overflow-hidden">
                    <div className="bg-blue-50 px-4 py-2 font-semibold text-sm text-blue-800">Position {results.payloads[i]?.position_number || i + 1} – {results.payloads[i]?.article_name || ''}</div>
                    <div className="p-4">{renderResultBlock(r)}</div>
                  </div>
                ))
              )}

              {results.mode === 'variants' && results.positionResults?.map((pos, pi) => (
                <PositionResultCard key={pi} pos={pos} renderResultBlock={renderResultBlock} />
              ))}

              <div className="flex justify-between pt-4 border-t">
                <Button variant="outline" onClick={() => setPhase('review')}><Calculator className="h-4 w-4 mr-2" />Neu kalkulieren</Button>
                <Button variant="ghost" onClick={onClose}>Schließen</Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

/** Collapsible result card for a single position, supporting variant results */
const PositionResultCard = ({ pos, renderResultBlock }) => {
  const [expandedVariant, setExpandedVariant] = useState(null);

  return (
    <div className="border rounded-lg overflow-hidden">
      <div className="bg-blue-50 px-4 py-2 font-semibold text-sm text-blue-800 flex items-center justify-between">
        <span>Position {pos.form.position_number} – {pos.form.article_name}</span>
        {pos.hasVariants && <span className="text-xs bg-purple-100 text-purple-700 px-2 py-0.5 rounded">{pos.variantResults.length} Artikel</span>}
      </div>
      <div className="p-4">
        {pos.hasVariants ? (
          <div className="space-y-2">
            {pos.variantResults.map((vr, vi) => {
              const isExpanded = expandedVariant === vi;
              return (
                <div key={vi} className="border rounded-lg overflow-hidden" data-testid={`all-calc-variant-result-${vi}`}>
                  <button onClick={() => setExpandedVariant(isExpanded ? null : vi)}
                    className={`w-full flex items-center justify-between px-4 py-2 text-left text-sm font-medium ${vr.variant.is_base ? 'bg-blue-50' : 'bg-gray-50'} hover:bg-gray-100`}>
                    <div className="flex items-center gap-2">
                      {vr.variant.is_base && <span className="text-[10px] bg-blue-100 text-blue-700 px-1.5 py-0.5 rounded font-medium">Basis</span>}
                      <span>{vr.variant.label}</span>
                      {vr.result.error ? <span className="text-xs text-red-500 ml-2">Fehler</span> :
                       vr.result.program && <span className="text-xs text-green-600 ml-2">Program: {vr.result.program}</span>}
                    </div>
                    {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  </button>
                  {isExpanded && !vr.result.error && (
                    <div className="p-4 bg-white">{renderResultBlock(vr.result)}</div>
                  )}
                  {isExpanded && vr.result.error && (
                    <div className="p-4 bg-red-50 text-sm text-red-600">Kalkulation fehlgeschlagen: {vr.result.error}</div>
                  )}
                </div>
              );
            })}
          </div>
        ) : (
          pos.result?.error ? (
            <div className="bg-red-50 rounded p-3 text-sm text-red-600">Kalkulation fehlgeschlagen: {pos.result.error}</div>
          ) : (
            renderResultBlock(pos.result)
          )
        )}
      </div>
    </div>
  );
};

export default AllCalcModal;
