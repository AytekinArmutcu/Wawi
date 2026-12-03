import React from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { ChevronDown, Save } from 'lucide-react';
import { KL, PL, CK, pp } from './transportConstants';

const TransportResultCard = ({
  kombi, ki, combinations, parcelRules, customerCountry,
  standalone, standaloneCountry,
  transportSelectedAddons, transportExpandedCombos,
  setTransportExpandedCombos, updateComboAddon, saveTransportCosts,
  MK, ft, minThreshold, isDe, mxPW, alleFrei = false
}) => {
  const provData = kombi.daten?.[0] || {};
  const lc = combinations.find(c => c.label === kombi.titel);
  const cw = lc?.gewicht_kg || 0;
  const cv = lc?.wert_eur || 0;
  // `alleFrei`: der ganze Auftrag geht frei Haus (CLAUDE.md §5.6b).
  const isFree = alleFrei || cv >= ft;
  const isExp = transportExpandedCombos[ki];
  const ad = transportSelectedAddons[ki] || {};
  const isValueInvalid = (v) => minThreshold > 0 && !isNaN(v) && v > 0 && v < minThreshold;

  // Target prices for customer country
  const targetPrices = [];
  Object.entries(provData).forEach(([p, d]) => {
    if (typeof d !== 'object' || !d) return;
    MK.forEach(k => {
      const n = pp(d[k]);
      if (!isNaN(n) && n > 0) targetPrices.push({ provider: p, key: k, price: n, invalid: isValueInvalid(n) });
    });
  });
  targetPrices.sort((a, b) => a.price - b.price);
  const cheap = targetPrices.find(tp => !tp.invalid) || null;

  // Spediteur / simple entries
  const sped = [];
  const simp = [];
  Object.entries(provData).forEach(([k, v]) =>
    typeof v === 'object' && v !== null ? sped.push([k, v]) : simp.push([k, v])
  );
  const aCK = [];
  const sCK = new Set();
  sped.forEach(([, d]) => Object.keys(d).forEach(k => { if (CK.has(k) && !sCK.has(k)) { sCK.add(k); aCK.push(k); } }));

  // Parcel options
  const showPcl = parcelRules?.enabled !== false && cw > 0 && cw <= mxPW;
  const parcelOptions = showPcl ? (parcelRules?.providers || []).map(pr => {
    const unitStr = provData[pr.key];
    const unit = pp(unitStr);
    if (isNaN(unit) || unit <= 0) return null;
    const numP = Math.ceil(cw / (pr.max_per_parcel || 25));
    return { name: pr.name, key: pr.key, numP, unit, total: numP * unit };
  }).filter(Boolean) : [];
  const hasParcelOptions = parcelOptions.length > 0;
  const cheapParcel = hasParcelOptions ? parcelOptions.reduce((a, b) => a.total < b.total ? a : b) : null;

  const bp = ad.basePrice || (hasParcelOptions && cheapParcel ? cheapParcel.total : cheap?.price) || 0;
  const hasPalette = (ad.palette || 0) > 0;
  const effectiveBase = hasPalette ? ad.palette : bp;
  const fpVal = ad.finalOverride != null ? parseFloat(ad.finalOverride) : (effectiveBase + (ad.express || 0));
  const allTargetInvalid = targetPrices.length > 0 && targetPrices.every(tp => tp.invalid);

  return (
    <div className="border rounded-lg overflow-hidden" data-testid={`transport-combo-${ki}`}>
      {/* Header */}
      <div className={`px-4 py-2.5 flex justify-between items-center max-md:flex-wrap max-md:gap-x-3 max-md:gap-y-1 cursor-pointer select-none ${isFree ? 'bg-green-100 hover:bg-green-200' : allTargetInvalid ? 'bg-red-50' : 'bg-blue-50 hover:bg-blue-100'}`}
        onClick={() => setTransportExpandedCombos(prev => ({ ...prev, [ki]: !prev[ki] }))}
      >
        <div className="flex items-center gap-3 max-md:flex-wrap max-md:gap-y-1 max-md:min-w-0">
          <ChevronDown className={`h-4 w-4 transition-transform ${isExp ? 'rotate-180' : ''}`} />
          <span className="font-semibold text-sm">{kombi.titel}</span>
          <span className="text-xs font-mono text-gray-500">{cw.toLocaleString('de-DE')} kg</span>
          <span className="text-xs text-gray-400">({cv > 0 ? `${cv.toLocaleString('de-DE', { minimumFractionDigits: 2 })} €` : '–'})</span>
          {isFree && <span className="text-xs px-2 py-0.5 rounded-full bg-green-200 text-green-800 font-medium">Frei Haus</span>}
        </div>
        {allTargetInvalid && !hasParcelOptions ? (
          <span className="text-xs px-2 py-0.5 rounded-full bg-red-100 text-red-700 font-medium" data-testid={`transport-invalid-badge-${ki}`}>Nicht lieferbar</span>
        ) : (() => {
          const cheapestPrice = cheapParcel && (!cheap || cheapParcel.total < cheap.price) ? cheapParcel.total : cheap?.price;
          return cheapestPrice ? <span className="text-xs text-green-700 font-medium">ab {cheapestPrice.toFixed(2).replace('.', ',')} €</span> : null;
        })()}
      </div>

      {/* Quick prices (always visible) */}
      <div className="px-4 py-2 border-t bg-white">
        {hasParcelOptions && (
          <div className="mb-2">
            <p className="text-xs font-medium text-gray-500 mb-1.5">Paketdienste</p>
            <div className="flex flex-wrap gap-2">
              {parcelOptions.map(po => {
                const poLabel = `${po.name} (${po.numP}x)`;
                const poSel = ad.baseName === poLabel;
                return (
                  <button key={po.key} data-testid={`parcel-price-${ki}-${po.key}`}
                    className={`px-3 py-1.5 rounded border text-xs font-medium transition-colors ${poSel ? 'bg-sky-100 border-sky-400 text-sky-800 ring-1 ring-sky-400' : 'bg-white border-gray-200 hover:bg-sky-50 hover:border-sky-300 cursor-pointer'}`}
                    onClick={() => {
                      updateComboAddon(ki, { basePrice: po.total, baseName: poLabel, baseProvider: po.key, finalOverride: null, palette: 0, paletteKey: null, palType: null, euroCount: '2', express: 0, expressKey: null, ndActive: false, ndSlot: null });
                      setTransportExpandedCombos(prev => ({ ...prev, [ki]: true }));
                    }}
                  >
                    <span>{po.name}</span>
                    <span className="ml-1">{po.numP}x {po.unit.toFixed(2).replace('.', ',')} &euro;</span>
                    <span className="ml-1">=</span>
                    <span className="ml-1 font-bold">{po.total.toFixed(2).replace('.', ',')} &euro;</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
        {targetPrices.length > 0 && (!hasParcelOptions || isExp) && (
          <div>
            <p className="text-xs font-medium text-gray-500 mb-1.5">Preise {KL[MK[0]] || MK[0]?.toUpperCase()}</p>
            <div className="flex flex-wrap gap-2">
              {targetPrices.map((tp, tpi) => {
                const label = `${PL[tp.provider] || tp.provider} ${KL[tp.key] || tp.key}`;
                const isSel = ad.baseName === label;
                return (
                  <button key={tpi} disabled={tp.invalid} data-testid={`target-price-${ki}-${tpi}`}
                    className={`px-3 py-1.5 rounded border text-xs font-medium transition-colors ${tp.invalid ? 'bg-red-50 border-red-200 text-red-400 line-through cursor-not-allowed opacity-60' : isSel ? 'bg-blue-100 border-blue-400 text-blue-800 ring-1 ring-blue-400' : 'bg-white border-gray-200 hover:bg-blue-50 hover:border-blue-300 cursor-pointer'}`}
                    onClick={() => {
                      if (!tp.invalid) {
                        const clearPal = !['pm_logitics', 'paul_weidlich'].includes(tp.provider) ? { palette: 0, paletteKey: null, palType: null, euroCount: '2' } : {};
                        updateComboAddon(ki, { basePrice: tp.price, baseName: label, baseProvider: tp.provider, finalOverride: null, ...clearPal, express: 0, expressKey: null, ndActive: false, ndSlot: null });
                        setTransportExpandedCombos(prev => ({ ...prev, [ki]: true }));
                      }
                    }}
                    title={tp.invalid ? `Unter Mindestbetrag (${minThreshold} €) – nicht lieferbar` : `${tp.price.toFixed(2).replace('.', ',')} €`}
                  >
                    <span>{PL[tp.provider] || tp.provider}</span>
                    <span className="ml-1.5 font-bold">{tp.price.toFixed(2).replace('.', ',')} &euro;</span>
                    {tp.invalid && <span className="ml-1 text-red-500 font-normal">(ung&uuml;ltig)</span>}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Expanded detail */}
      {isExp && (
        <div className="p-4 space-y-3 border-t">
          {/* Full price table */}
          <div className="overflow-x-auto -mx-2">
            <table className="w-full text-xs border-collapse min-w-[600px]">
              <thead>
                <tr className="bg-gray-50">
                  <th className="text-left px-2 py-1.5 font-medium text-gray-600 border-b">Anbieter</th>
                  {aCK.map(k => (
                    <th key={k} className={`px-1.5 py-1.5 font-medium text-center border-b ${MK.includes(k) ? 'text-blue-700 bg-blue-50 font-bold' : 'text-gray-500'}`}>
                      {KL[k] || k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sped.map(([p, d]) => (
                  <tr key={p} className="border-b hover:bg-gray-50">
                    <td className="px-2 py-1.5 font-medium text-gray-800 whitespace-nowrap">{PL[p] || p}</td>
                    {aCK.map(k => {
                      const v = d[k]; const n = pp(v); const isTarget = MK.includes(k);
                      const invalid = isTarget && isValueInvalid(n);
                      const ic = cheap?.provider === p && cheap?.key === k;
                      const isSel = ad.baseName === `${PL[p] || p} ${KL[k] || k}`;
                      return (
                        <td key={k}
                          className={`px-1.5 py-1.5 text-center ${invalid ? 'bg-red-50 text-red-400 line-through cursor-not-allowed' : isTarget && !isNaN(n) && n > 0 ? 'cursor-pointer hover:bg-blue-100' : ''} ${ic ? 'bg-green-100 font-bold text-green-700' : isSel ? 'bg-blue-100 font-bold text-blue-700' : ''}`}
                          onClick={() => {
                            if (!invalid) {
                              const pv = pp(v);
                              if (!isNaN(pv) && pv > 0) {
                                const clearPal = !['pm_logitics', 'paul_weidlich'].includes(p) ? { palette: 0, paletteKey: null, palType: null, euroCount: '2' } : {};
                                updateComboAddon(ki, { basePrice: pv, baseName: `${PL[p] || p} ${KL[k] || k}`, baseProvider: p, finalOverride: null, ...clearPal, express: 0, expressKey: null, ndActive: false, ndSlot: null });
                              }
                            }
                          }}
                          title={invalid ? `Unter Mindestbetrag (${minThreshold}€)` : ''}
                        >
                          {v != null ? v : '-'}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Differenzabzug */}
          {simp.filter(([k]) => k !== 'dpd_1paket' && k !== 'ups_1paket').map(([key, val]) => (
            <span key={key} className="inline-block text-xs px-2 py-1 bg-gray-100 rounded border mr-2">
              {PL[key] || key}: <strong>{val || '-'}</strong>
            </span>
          ))}

          {/* Palette options (DE only, PM Logistics or Paul Weidlich) */}
          {isDe && (() => {
            const isPalletProvider = ['pm_logitics', 'paul_weidlich'].includes(ad.baseProvider);
            if (!isPalletProvider) return null;
            const palMap = {};
            sped.filter(([pr]) => pr === ad.baseProvider).forEach(([pr, d]) => {
              ['2xeuropalette', '3xeuropalette', '4xeuropalette'].forEach(k => {
                if (d[k]) {
                  const num = pp(d[k]);
                  if (!isNaN(num) && num > 0) {
                    if (!palMap[k]) palMap[k] = [];
                    palMap[k].push({ pr, val: d[k], num });
                  }
                }
              });
            });
            if (!Object.keys(palMap).length) return null;
            const palType = ad.palType || null;
            const euroCount = ad.euroCount || '2';
            return (
              <div className="border rounded p-3 space-y-2">
                <p className="text-xs font-medium text-gray-700">Europaletten-Aufschlag (ersetzt Transportpreis)</p>
                <div className="flex gap-4 items-center">
                  <label className="flex items-center gap-1.5 text-xs cursor-pointer">
                    <input type="checkbox" checked={palType === 'euro'} onChange={() => {
                      const newType = palType === 'euro' ? null : 'euro';
                      const ek = `${euroCount}xeuropalette`;
                      const best = newType && palMap[ek] ? palMap[ek].reduce((a, b) => (!isNaN(b.num) && b.num > 0 && (isNaN(a.num) || b.num < a.num)) ? b : a, palMap[ek][0]) : null;
                      updateComboAddon(ki, { palType: newType, palette: best && !isNaN(best.num) ? best.num : 0, paletteKey: best ? `${best.pr}-${ek}` : null, finalOverride: null });
                    }} className="h-3.5 w-3.5 rounded" />
                    <span className="font-medium">Europalette</span>
                  </label>
                  {palType === 'euro' && (
                    <select className="text-xs border rounded px-2 py-1" value={euroCount} onChange={(e) => {
                      const cnt = e.target.value;
                      const ek = `${cnt}xeuropalette`;
                      const best = palMap[ek] ? palMap[ek].reduce((a, b) => (!isNaN(b.num) && b.num > 0 && (isNaN(a.num) || b.num < a.num)) ? b : a, palMap[ek][0]) : null;
                      updateComboAddon(ki, { euroCount: cnt, palette: best && !isNaN(best.num) ? best.num : 0, paletteKey: best ? `${best.pr}-${ek}` : null, finalOverride: null });
                    }}>
                      {['2', '3', '4'].filter(n => palMap[`${n}xeuropalette`]).map(n => <option key={n} value={n}>{n}x Europalette</option>)}
                    </select>
                  )}
                </div>
                {palType === 'euro' && (() => {
                  const items = palMap[`${euroCount}xeuropalette`] || [];
                  return items.length > 0 ? (
                    <div className="flex flex-wrap gap-2 mt-1">
                      {items.map((x, i) => (
                        <label key={i} className={`flex items-center gap-1.5 text-xs px-2 py-1 rounded cursor-pointer border ${ad.paletteKey === `${x.pr}-${euroCount}xeuropalette` ? 'bg-amber-100 border-amber-400' : 'hover:bg-amber-50 border-gray-200'}`}>
                          <input type="radio" name={`pal${ki}`} checked={ad.paletteKey === `${x.pr}-${euroCount}xeuropalette`}
                            onChange={() => updateComboAddon(ki, { palette: !isNaN(x.num) ? x.num : 0, paletteKey: `${x.pr}-${euroCount}xeuropalette`, finalOverride: null })} className="h-3 w-3" />
                          <span>{PL[x.pr] || x.pr}</span><strong>{x.val}</strong>
                        </label>
                      ))}
                    </div>
                  ) : null;
                })()}
              </div>
            );
          })()}

          {/* Next Day Express (DE only, Spediteur only, same provider) */}
          {isDe && ad.baseProvider && !['dpd_1paket', 'ups_1paket'].includes(ad.baseProvider) && (() => {
            const ndMap = {};
            sped.filter(([pr]) => pr === ad.baseProvider).forEach(([pr, d]) => {
              ['next_day_10', 'next_day_12', 'next_day_18'].forEach(k => {
                if (d[k]) {
                  const num = pp(d[k]);
                  if (!ndMap[k]) ndMap[k] = [];
                  ndMap[k].push({ pr, val: d[k], num });
                }
              });
            });
            if (!Object.keys(ndMap).length) return null;
            const ndActive = ad.ndActive || false;
            const ndSlot = ad.ndSlot || Object.keys(ndMap)[0] || 'next_day_18';
            const ndLabels = { next_day_10: 'bis 10:00', next_day_12: 'bis 12:00', next_day_18: 'bis 18:00' };
            return (
              <div className="border rounded p-3 space-y-2">
                <div className="flex items-center gap-3">
                  <label className="flex items-center gap-1.5 text-xs cursor-pointer">
                    <input type="checkbox" checked={ndActive} onChange={() => {
                      const newActive = !ndActive;
                      if (!newActive) { updateComboAddon(ki, { ndActive: false, express: 0, expressKey: null, finalOverride: null }); return; }
                      const items = ndMap[ndSlot] || [];
                      const best = items.length > 0 ? items[0] : null;
                      updateComboAddon(ki, { ndActive: true, ndSlot, express: best && !isNaN(best.num) ? best.num : 0, expressKey: best ? `${best.pr}-${ndSlot}` : null, finalOverride: null });
                    }} className="h-3.5 w-3.5 rounded" />
                    <span className="font-medium text-gray-700">Next Day Express ({PL[ad.baseProvider] || ad.baseProvider})</span>
                  </label>
                  {ndActive && Object.keys(ndMap).length > 1 && (
                    <select className="text-xs border rounded px-2 py-1" value={ndSlot} onChange={(e) => {
                      const slot = e.target.value;
                      const items = ndMap[slot] || [];
                      const best = items.length > 0 ? items[0] : null;
                      updateComboAddon(ki, { ndSlot: slot, express: best && !isNaN(best.num) ? best.num : 0, expressKey: best ? `${best.pr}-${slot}` : null, finalOverride: null });
                    }}>
                      {Object.keys(ndMap).map(k => <option key={k} value={k}>{ndLabels[k] || k}</option>)}
                    </select>
                  )}
                  {ndActive && Object.keys(ndMap).length === 1 && (
                    <span className="text-xs text-gray-500">{ndLabels[ndSlot] || ndSlot}</span>
                  )}
                </div>
                {ndActive && (() => {
                  const items = ndMap[ndSlot] || [];
                  return items.length > 0 ? (
                    <div className="flex flex-wrap gap-2 mt-1">
                      {items.map((x, i) => (
                        <span key={i} className="text-xs px-2 py-1 rounded bg-purple-100 border border-purple-400 font-medium">
                          <span>{PL[x.pr] || x.pr}</span> <strong>{x.val}</strong>
                        </span>
                      ))}
                    </div>
                  ) : null;
                })()}
              </div>
            );
          })()}

          {/* Total price + save */}
          <div className="flex items-center gap-2 p-2 bg-green-50 border border-green-200 rounded text-xs flex-wrap">
            <span className="text-gray-600 truncate max-w-[250px]">
              {ad.baseName || (cheap ? `${PL[cheap.provider] || cheap.provider} ${KL[cheap.key] || cheap.key}` : 'Preis wählen')}
            </span>
            {(ad.palette || 0) > 0 && <span className="text-amber-700 font-semibold">&rarr; {ad.euroCount || 2}x Europalette {ad.palette.toFixed(2).replace('.', ',')} &euro;</span>}
            {(ad.express || 0) > 0 && <span className="text-purple-600">+Express {ad.express.toFixed(2).replace('.', ',')} &euro;</span>}
            <span>=</span>
            <Input type="number" step="0.01" className="w-24 h-7 text-sm font-bold"
              value={ad.finalOverride != null ? ad.finalOverride : (fpVal > 0 ? fpVal.toFixed(2) : '')}
              onChange={(e) => updateComboAddon(ki, { finalOverride: e.target.value })} />
            <span>&euro;</span>
            <Button size="sm" className="h-7 text-xs ml-auto"
              onClick={() => { if (fpVal > 0) { saveTransportCosts(fpVal, ad.baseName || 'Manuell'); } }}>
              <Save className="h-3 w-3 mr-1" />Übernehmen
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};

export default TransportResultCard;
