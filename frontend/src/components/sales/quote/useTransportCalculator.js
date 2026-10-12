import { useState, useEffect } from 'react';
import { DEFAULT_PARCEL_RULES, COUNTRY_MAP } from './transportConstants';
import { gewichtAusArtikel, kombinationen } from './transportKombinationen';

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

    // Gewicht aus dem Produktstamm, wenn die Position keines trägt – als Kopie,
    // die Positionen des Belegs bleiben unberührt. Die Kombinationen selbst
    // bildet `transportKombinationen` (dieselbe Regel rechnet das Backend).
    const articleCache = {};
    const mitGewicht = [];
    for (const item of items) {
      if (!item.weight_per_1000 && item.article_id && !(item.article_id in articleCache)) {
        try {
          const artRes = await apiClient.get(`/articles/${item.article_id}`);
          articleCache[item.article_id] = artRes.data;
        } catch { /* ohne Produkt bleibt das Gewicht leer */ }
      }
      mitGewicht.push({ ...item, weight_per_1000: gewichtAusArtikel(item, articleCache[item.article_id]) });
    }
    const combos = kombinationen(mitGewicht);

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
