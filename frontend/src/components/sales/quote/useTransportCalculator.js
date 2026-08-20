import { useState, useEffect } from 'react';
import { DEFAULT_PARCEL_RULES, COUNTRY_MAP } from './transportConstants';

// Cartesian product of arrays
const cartesianProduct = (arrays) =>
  arrays.reduce((acc, curr) => {
    const result = [];
    acc.forEach(a => curr.forEach(b => result.push([...a, b])));
    return result;
  }, [[]]);

export default function useTransportCalculator({
  show, quote, quoteId, apiClient, toast, editing, editForm,
  onDataRefresh, standalone, prefillData, saveEndpoint, onSelectTransport
}) {
  const isConfirmation = !!saveEndpoint && saveEndpoint !== `/sales-quotes/${quoteId}`;

  const [transportLoading, setTransportLoading] = useState(false);
  const [transportForm, setTransportForm] = useState({ plz: '' });
  const [transportCombinations, setTransportCombinations] = useState([]);
  const [transportResults, setTransportResults] = useState(null);
  const [customerCountry, setCustomerCountry] = useState('');
  const [transportSelectedAddons, setTransportSelectedAddons] = useState({});
  const [transportExpandedCombos, setTransportExpandedCombos] = useState({});
  const [parcelRules, setParcelRules] = useState(null);
  const [selectedForQuote, setSelectedForQuote] = useState(new Set());
  const [standalonePositions, setStandalonePositions] = useState([{ name: 'Position 1', weight: '', value: '' }]);
  const [standaloneCountry, setStandaloneCountry] = useState('de');

  // Radio behavior: only one combo can have a carrier selected
  const updateComboAddon = (ki, updates) => {
    setTransportSelectedAddons({ [ki]: { ...(transportSelectedAddons[ki] || {}), ...updates } });
  };

  // ── Standalone init ──
  const initStandaloneCalc = async () => {
    setTransportSelectedAddons({});
    setTransportExpandedCombos({});
    setTransportResults(null);
    const pCountry = prefillData?.country || standaloneCountry;
    setCustomerCountry(pCountry);
    try {
      const rulesRes = await apiClient.get('/settings/business-rules');
      setParcelRules(rulesRes.data?.parcel_shipping || DEFAULT_PARCEL_RULES);
    } catch {
      setParcelRules(DEFAULT_PARCEL_RULES);
    }
    buildStandaloneCombinations(prefillData?.positions, pCountry);
  };

  const buildStandaloneCombinations = (positionsOverride, countryOverride) => {
    const positions = positionsOverride || standalonePositions;
    const country = countryOverride || standaloneCountry;
    const validPos = positions.filter(p => parseFloat(p.weight) > 0);
    if (validPos.length === 0) { setTransportCombinations([]); return []; }
    setCustomerCountry(country);
    const combos = [];
    validPos.forEach((p, i) => {
      combos.push({
        label: p.name || `Position ${i + 1}`,
        positionen: [i + 1],
        gewicht_kg: Math.round((parseFloat(p.weight) || 0) * 100) / 100,
        wert_eur: Math.round((parseFloat(p.value) || 0) * 100) / 100,
        isAll: validPos.length === 1,
        isSingle: true
      });
    });
    if (validPos.length > 1) {
      const totalW = validPos.reduce((s, p) => s + (parseFloat(p.weight) || 0), 0);
      const totalV = validPos.reduce((s, p) => s + (parseFloat(p.value) || 0), 0);
      combos.unshift({
        label: `Alle: ${validPos.map((p, i) => p.name || `Pos. ${i + 1}`).join(' + ')}`,
        positionen: validPos.map((_, i) => i + 1),
        gewicht_kg: Math.round(totalW * 100) / 100,
        wert_eur: Math.round(totalV * 100) / 100,
        isAll: true
      });
    }
    setTransportCombinations(combos);
    setSelectedForQuote(new Set(combos.map((_, i) => i)));
    return combos;
  };

  // ── Quote/AB init ──
  const initTransportCalc = async () => {
    setTransportSelectedAddons({});
    setTransportExpandedCombos({});
    let plz = '';
    let country = '';

    try {
      const rulesRes = await apiClient.get('/settings/business-rules');
      setParcelRules(rulesRes.data?.parcel_shipping || DEFAULT_PARCEL_RULES);
    } catch {
      setParcelRules(DEFAULT_PARCEL_RULES);
    }

    try {
      const custRes = await apiClient.get(`/customers/${quote.customer_id}`);
      const cust = custRes.data;
      const ba = cust.billing_address || {};
      plz = (ba.postal_code || cust.postal_code || '').substring(0, 2);
      const countryRaw = (ba.country || cust.country || '').toLowerCase();
      country = COUNTRY_MAP[countryRaw] || countryRaw.substring(0, 2);
    } catch { /* ignore */ }
    setCustomerCountry(country);
    setTransportResults(null);

    const items = editing ? editForm.items : (quote.items || []);

    // Enrich items with weight_per_1000 from article variants if missing
    const articleCache = {};
    for (const item of items) {
      if (!item.weight_per_1000 && item.article_id) {
        try {
          if (!articleCache[item.article_id]) {
            const artRes = await apiClient.get(`/articles/${item.article_id}`);
            articleCache[item.article_id] = artRes.data;
          }
          const article = articleCache[item.article_id];
          const variants = article?.variants || [];
          if (item.variant_id) {
            const matchedVariant = variants.find(v => v.id === item.variant_id);
            if (matchedVariant?.weight_per_1000) {
              item.weight_per_1000 = matchedVariant.weight_per_1000;
            }
          }
          // Fallback: use first variant with weight or article-level weight
          if (!item.weight_per_1000) {
            const vWithWeight = variants.find(v => v.weight_per_1000);
            if (vWithWeight) item.weight_per_1000 = vWithWeight.weight_per_1000;
            else if (article?.weight_per_1000) item.weight_per_1000 = article.weight_per_1000;
          }
        } catch { /* ignore lookup failures */ }
      }
    }

    const virtualPositions = [];
    items.forEach((item, i) => {
      const posNum = item.position_number || i + 1;
      const name = item.article_name || `Pos. ${posNum}`;
      const wPer1000 = parseFloat(item.weight_per_1000) || 0;

      if (item.variants && item.variants.length > 0) {
        const quantityMap = new Map();
        item.variants.forEach(v => {
          const qty = parseFloat(v.quantity) || 0;
          if (qty > 0 && !quantityMap.has(qty)) {
            const vk = parseFloat(v.selected_vk_per_1000) || 0;
            quantityMap.set(qty, {
              qty,
              weight: Math.round((qty / 1000) * wPer1000 * 100) / 100,
              value: vk > 0 ? Math.round((qty * vk / 1000) * 100) / 100 : 0
            });
          }
        });
        for (const [qty, data] of quantityMap) {
          virtualPositions.push({ posIndex: i, position: posNum, name, qtyLabel: qty.toLocaleString('de-DE'), weight: data.weight, value: data.value, isVariant: true });
        }
      } else {
        // Ohne Varianten kommen die Mengen aus den **Staffelmengen**: auch eine
        // variantenlose Position wird in mehreren Mengen angeboten, und der
        // Transport unterscheidet sich je Menge erheblich. Vorher entstand hier
        // nur eine einzige virtuelle Position — bei zwei Positionen mit je zwei
        // Staffelmengen also 3 statt 8 Kombinationen.
        const vk = parseFloat(item.price_per_1000) || 0;
        const mengen = [];
        [item.quantity, ...(item.staffed_prices || []).map(sp => sp.quantity)].forEach(raw => {
          const qty = parseFloat(raw) || 0;
          if (qty > 0 && !mengen.includes(qty)) mengen.push(qty);
        });
        if (mengen.length === 0) {
          const totalPrice = parseFloat(item.total_price) || 0;
          virtualPositions.push({ posIndex: i, position: posNum, name, qtyLabel: null, weight: 0, value: Math.round(totalPrice * 100) / 100, isVariant: false });
        } else {
          mengen.forEach(qty => {
            // Wert je Menge aus dem VK/1.000; nur bei einer einzigen Menge auf
            // den gespeicherten Positionswert zurückfallen (dort kann ein von
            // Hand gesetzter Betrag stehen).
            const value = vk > 0
              ? Math.round((qty * vk / 1000) * 100) / 100
              : (mengen.length === 1 ? Math.round((parseFloat(item.total_price) || 0) * 100) / 100 : 0);
            virtualPositions.push({
              posIndex: i, position: posNum, name,
              qtyLabel: qty.toLocaleString('de-DE'),
              weight: Math.round((qty / 1000) * wPer1000 * 100) / 100,
              value, isVariant: false,
            });
          });
        }
      }
    });

    const validPositions = virtualPositions.filter(p => p.weight > 0 || p.value > 0);
    const positionGroups = new Map();
    validPositions.forEach(vp => {
      if (!positionGroups.has(vp.posIndex)) positionGroups.set(vp.posIndex, []);
      positionGroups.get(vp.posIndex).push(vp);
    });
    const groups = [...positionGroups.values()];
    const combos = [];

    validPositions.forEach(vp => {
      const label = vp.qtyLabel ? `Pos. ${vp.position} – ${vp.name} (${vp.qtyLabel} Stk)` : `Pos. ${vp.position} – ${vp.name}`;
      combos.push({ label, positionen: [vp.position], gewicht_kg: vp.weight, wert_eur: vp.value, isAll: false, isSingle: true });
    });

    if (groups.length > 1) {
      for (let mask = 3; mask < (1 << groups.length); mask++) {
        const selectedGroupIndices = [];
        for (let j = 0; j < groups.length; j++) {
          if (mask & (1 << j)) selectedGroupIndices.push(j);
        }
        if (selectedGroupIndices.length < 2) continue;
        const selectedGroups = selectedGroupIndices.map(gi => groups[gi]);
        const products = cartesianProduct(selectedGroups);
        const isAll = selectedGroupIndices.length === groups.length;
        for (const combo of products) {
          const totalW = combo.reduce((s, vp) => s + vp.weight, 0);
          const totalV = combo.reduce((s, vp) => s + vp.value, 0);
          const parts = combo.map(vp => vp.qtyLabel ? `Pos. ${vp.position} (${vp.qtyLabel})` : `Pos. ${vp.position}`);
          const label = isAll && groups.length > 1 ? `Alle: ${parts.join(' + ')}` : parts.join(' + ');
          combos.push({ label, positionen: combo.map(vp => vp.position), gewicht_kg: Math.round(totalW * 100) / 100, wert_eur: Math.round(totalV * 100) / 100, isAll });
        }
      }
    }

    combos.sort((a, b) => {
      if (a.isAll && !b.isAll) return -1;
      if (!a.isAll && b.isAll) return 1;
      if (a.isSingle && !b.isSingle) return 1;
      if (!a.isSingle && b.isSingle) return -1;
      return a.positionen.length - b.positionen.length || a.gewicht_kg - b.gewicht_kg;
    });

    setTransportCombinations(combos);
    const saved = quote.transport_calculation_data;
    setTransportForm({ plz: saved?.plz || plz });

    if (saved && saved.results) {
      setTransportResults(saved.results);
      if (saved.combo_selections && saved.results) {
        const restored = {};
        let lastKi = null;
        saved.results.forEach((r, ki) => {
          const sel = saved.combo_selections[r.titel];
          if (sel) { restored[ki] = { ...sel }; lastKi = ki; }
        });
        setTransportSelectedAddons(lastKi !== null ? { [lastKi]: restored[lastKi] } : {});
      } else {
        setTransportSelectedAddons({});
      }
      setSelectedForQuote(saved.selected_for_quote ? new Set(saved.selected_for_quote) : new Set(combos.map((_, i) => i)));
    } else {
      setSelectedForQuote(new Set(combos.map((_, i) => i)));
    }
  };

  // ── Calculate ──
  const calculateTransport = async () => {
    let combos = transportCombinations;
    if (standalone) {
      combos = buildStandaloneCombinations();
      setCustomerCountry(standaloneCountry);
    }
    if (!transportForm.plz) {
      toast({ title: 'Fehler', description: 'Bitte PLZ eingeben', variant: 'destructive' });
      return;
    }
    if (combos.length === 0) {
      toast({ title: 'Fehler', description: 'Bitte mindestens ein Gewicht eingeben', variant: 'destructive' });
      return;
    }
    setTransportLoading(true);
    setTransportResults(null);
    try {
      const formatComma = (num) => num.toFixed(2).replace('.', ',');
      const response = await apiClient.post('/transport-calculations/webhook', {
        plz: transportForm.plz,
        gewicht_kombinationen: combos.map(c => ({
          label: c.label, positionen: c.positionen,
          gewicht_kg: formatComma(c.gewicht_kg), warenwert_eur: formatComma(c.wert_eur)
        }))
      });
      setTransportResults(response.data);
      setSelectedForQuote(new Set(transportCombinations.map((_, i) => i)));
      if (!standalone) {
        try {
          await apiClient.put(saveEndpoint, {
            transport_calculation_data: { plz: transportForm.plz, combinations: transportCombinations, results: response.data, calculated_at: new Date().toISOString() }
          });
          await onDataRefresh();
        } catch (err) {
          // Zwischenspeichern ist nicht kritisch – das Ergebnis steht schon auf dem
          // Bildschirm. Trotzdem protokollieren statt still zu verschlucken.
          console.error('Transportberechnung konnte nicht gespeichert werden:', err);
        }
      }
      toast({ title: 'Erfolg', description: 'Transportkosten berechnet' });
    } catch (err) {
      console.error('Transportberechnung fehlgeschlagen:', err);
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Transportkosten konnten nicht berechnet werden',
        variant: 'destructive',
      });
    } finally {
      setTransportLoading(false);
    }
  };

  // If onSelectTransport callback exists, use it (standalone without backend save)
  const saveTransportCosts = async (cost, provider) => {
    if (onSelectTransport) {
      onSelectTransport(cost, provider);
      toast({ title: 'Übernommen', description: `${cost.toFixed(2).replace('.', ',')} € (${provider}) ausgewählt` });
      return;
    }
    try {
      const comboSelections = buildComboSelections();
      const updatedTransportData = {
        ...(quote.transport_calculation_data || {}),
        plz: transportForm.plz, combinations: transportCombinations,
        results: transportResults || [], combo_selections: comboSelections,
        selected_for_quote: [...selectedForQuote], last_saved_at: new Date().toISOString()
      };
      await apiClient.put(saveEndpoint, {
        ...quote, transport_costs: cost, transport_provider: provider,
        transport_calculation_data: updatedTransportData
      });
      await onDataRefresh();
      toast({ title: 'Gespeichert', description: `Transportkosten ${cost.toFixed(2).replace('.', ',')} € (${provider}) gespeichert` });
    } catch {
      toast({ title: 'Fehler', description: 'Transportkosten konnten nicht gespeichert werden', variant: 'destructive' });
    }
  };

  // ── Save selection to quote ──
  const saveSelectionToQuote = async () => {
    try {
      const comboSelections = buildComboSelections();
      let finalCost = null;
      let finalProvider = null;
      Object.entries(comboSelections).forEach(([, sel]) => {
        if (sel.finalPrice > 0) { finalCost = sel.finalPrice; finalProvider = sel.baseName || 'Manuell'; }
      });
      const updatedTransportData = {
        ...(quote.transport_calculation_data || {}),
        plz: transportForm.plz, combinations: transportCombinations,
        results: transportResults || [], combo_selections: comboSelections,
        selected_for_quote: [...selectedForQuote], last_saved_at: new Date().toISOString()
      };
      const updatePayload = { transport_calculation_data: updatedTransportData };
      if (finalCost != null) { updatePayload.transport_costs = finalCost; updatePayload.transport_provider = finalProvider; }
      await apiClient.put(saveEndpoint, updatePayload);
      await onDataRefresh();
      toast({ title: 'Gespeichert', description: `${selectedForQuote.size} von ${transportCombinations.length} Kombinationen für Angebot ausgewählt` });
    } catch {
      toast({ title: 'Fehler', description: 'Auswahl konnte nicht gespeichert werden', variant: 'destructive' });
    }
  };

  // ── Shared helper: build combo selections from addons ──
  const buildComboSelections = () => {
    const comboSelections = {};
    Object.entries(transportSelectedAddons).forEach(([ki, ad]) => {
      if (ad && (ad.basePrice || ad.express || ad.palette || ad.finalOverride != null)) {
        const combo = transportResults?.[parseInt(ki)];
        const label = combo?.titel || `Combo ${ki}`;
        const hasPal = (ad.palette || 0) > 0;
        const effBase = hasPal ? ad.palette : (ad.basePrice || 0);
        const fp = ad.finalOverride != null ? parseFloat(ad.finalOverride) : (effBase + (ad.express || 0));
        comboSelections[label] = {
          basePrice: ad.basePrice || 0, baseName: ad.baseName || '',
          baseProvider: ad.baseProvider || null,
          express: ad.express || 0, expressKey: ad.expressKey || null,
          ndSlot: ad.ndSlot || null,
          palette: ad.palette || 0, paletteKey: ad.paletteKey || null,
          palType: ad.palType || null, finalPrice: fp
        };
      }
    });
    return comboSelections;
  };

  // ── Init on show ──
  useEffect(() => {
    if (show && standalone) {
      if (prefillData) {
        if (prefillData.plz) setTransportForm({ plz: prefillData.plz });
        if (prefillData.positions) setStandalonePositions(prefillData.positions);
        if (prefillData.country) setStandaloneCountry(prefillData.country);
      }
      initStandaloneCalc();
    } else if (show && quote) {
      initTransportCalc();
    }
  }, [show]);

  return {
    // State
    transportLoading, transportForm, setTransportForm,
    transportCombinations, transportResults, setTransportResults,
    customerCountry, transportSelectedAddons, setTransportSelectedAddons,
    transportExpandedCombos, setTransportExpandedCombos,
    parcelRules, selectedForQuote, setSelectedForQuote,
    standalonePositions, setStandalonePositions,
    standaloneCountry, setStandaloneCountry,
    isConfirmation,
    // Actions
    updateComboAddon, buildStandaloneCombinations,
    calculateTransport, saveTransportCosts, saveSelectionToQuote
  };
}
