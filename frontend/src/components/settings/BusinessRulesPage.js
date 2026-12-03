import React, { useState, useEffect } from 'react';
import { ArrowLeft, Plus, Trash2, Save, Settings, Printer, Scissors, ChevronDown, Truck, Layers, Droplets, Palette, Package, X } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from '../ui/collapsible';
import { useToast } from '../../hooks/use-toast';

const CALC_STANZUNG_OPTIONS = [
  'OHNE', 'mit Euroloch', 'mit Abgesch.Klappe', 'mit Luftloch',
  'Daumenloch.', 'mit Rillung', 'mit griffsloch'
];
const CALC_FOLIENTYP_OPTIONS = [
  '2 KLAPPENBEUTEL', 'FLACHBEUTEL', 'HEADERBEUTEL', 'BODENFALTENBEUTEL',
  'DRUCKVERSCHLUSSBEUTEL', 'FLACHBAHN', 'HAKENBEUTEL', 'HALBSCHLAUCH',
  'POSTBAG', 'SEITENFALTENBEUTEL', 'SEITENTASCHENBEUTEL', 'SPITZBEUTEL',
  'TRICHTERBEUTEL', 'ZUSCHNITTE'
];
const CALC_MATERIAL_OPTIONS = ['COEX', 'OPP', 'CPP', 'LDPE', 'PE Reg.', 'MDPE', 'Kraft Pap.', 'HDPE'];
const CALC_DRUCK_OPTIONS = ['OHNE', 'GP-05PP', '1 FARBIG BARCODE-LOGO', 'AB 2 FARBE'];

const BusinessRulesPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [activeTab, setActiveTab] = useState('preiskalkulation');
  const [productMaterialTypes, setProductMaterialTypes] = useState([]);
  const [productColorCounts, setProductColorCounts] = useState([]);
  const [articleNames, setArticleNames] = useState([]);
  const [openSections, setOpenSections] = useState({ cliche: true, print: false, diecut: false, folientyp: false, material: false, druck: false, parcel: true, extra_beutel: false });
  const [numberSequences, setNumberSequences] = useState({});
  const [numberDefaults, setNumberDefaults] = useState({});

  const [rules, setRules] = useState({
    cliche_cost_rounding: {
      enabled: true, apply_on_conversion: true,
      ranges: [{ from: 0, to: 99, round_to: 100 }]
    },
    print_cost_defaults: { enabled: true, costs: [] },
    die_cut_mapping: { enabled: true, mappings: CALC_STANZUNG_OPTIONS.map(opt => ({ calc_type: opt, product_types: [] })) },
    folientyp_mapping: { enabled: true, mappings: CALC_FOLIENTYP_OPTIONS.map(opt => ({ calc_type: opt, product_types: [] })) },
    material_mapping: { enabled: true, mappings: CALC_MATERIAL_OPTIONS.map(opt => ({ calc_type: opt, product_types: [] })) },
    druck_mapping: { enabled: true, mappings: CALC_DRUCK_OPTIONS.map(opt => ({ calc_type: opt, product_types: [] })) },
    parcel_shipping: { enabled: true, max_total_weight: 100, free_shipping_threshold: 900, transport_min_threshold: 0, providers: [{ name: 'DPD', key: 'dpd_1paket', max_per_parcel: 25 }, { name: 'UPS', key: 'ups_1paket', max_per_parcel: 25 }] },
    extra_beutel_rules: { enabled: true, thresholds: [] },
    // Spiegel der Vorbelegung in backend/routes/helpers/datev.py – dort steht
    // die Wahrheit, hier nur, was das Formular ohne gespeicherte Werte zeigt.
    datev: {
      consultant_number: '', client_number: '', fiscal_year_start: '0101',
      account_length: 4, chart_of_accounts: 'SKR03',
      debitor_start: 10000, creditor_start: 70000, fixate: false,
      revenue_accounts: { domestic_19: '8400', domestic_7: '8300', intra_community: '8125', export: '8120', exempt: '8200' },
      expense_accounts: { domestic_19: '3400', domestic_7: '3300', intra_community: '3425', export: '3550', exempt: '3200' },
    },
    unit_settings: {
      weight_storage_unit: 'g',
      weight_display_unit: 'kg',
      dimension_unit: 'mm'
    },
    weight_calculation: {
      enabled: true,
      material_densities: [
        { material: 'cpp', density: 0.91, label: 'CPP' },
        { material: 'opp', density: 0.91, label: 'OPP' },
        { material: 'opp_coex', density: 0.91, label: 'OPP COEX' },
        { material: 'ldpe', density: 0.923, label: 'LDPE' },
        { material: 'pe_recycled', density: 0.923, label: 'Recyceltes PE' },
        { material: 'mdpe', density: 0.95, label: 'MDPE' },
        { material: 'hdpe', density: 0.94, label: 'HDPE' },
        { material: 'paper', density: 1.0, label: 'Kraftpapier' },
        { material: 'pet', density: 1.4, label: 'PET' },
        { material: 'alu', density: 2.71, label: 'ALU' },
        { material: 'pa', density: 1.14, label: 'PA' },
        { material: 'pp', density: 0.91, label: 'PP' },
        { material: 'pe', density: 0.923, label: 'PE' },
        { material: 'bio_pla', density: 1.24, label: 'Bio PLA' }
      ],
      formulas: [
        { id: 'beutel', name: 'Beutel (Standard)', formula: '(Breite + Seitentasche + Falten) x ((Länge + Header + Bodenfalte) x 2 + Klappe)', unit: 'kg/1000 Stk', product_types: [] },
        { id: 'pro_1000m', name: 'Pro 1.000 Meter', formula: 'Breite x 1.000', unit: 'kg/1000 m', product_types: [] },
        { id: 'pro_1000m_x2', name: 'Pro 1.000 Meter (x2)', formula: 'Breite x 1.000 x 2', unit: 'kg/1000 m', product_types: [] },
        { id: 'flach', name: 'Flach (Breite x Länge)', formula: 'Breite x Länge', unit: 'kg/1000 Stk', product_types: [] },
        { id: 'trapez', name: 'Trapez/Spitz', formula: '(((Breite + Breite unten) / 2) x 2) x (Länge + Klappe)', unit: 'kg/1000 Stk', product_types: [] }
      ],
      length_adjustments: [
        { id: 'opp_header', name: 'Längenzuschlag OPP/CPP', add_mm: 3, materials: ['opp', 'opp_coex', 'cpp'], product_types: ['headerbeutel'] }
      ]
    }
  });

  useEffect(() => { loadData(); }, []);

  const loadData = async () => {
    try {
      const [rulesRes, psRes, articlesRes, seqDefaultsRes] = await Promise.all([
        apiClient.get('/settings/business-rules').catch(() => ({ data: null })),
        apiClient.get('/product-settings').catch(() => ({ data: null })),
        // Schlanke Produktauswahl: nur Name und `is_active` werden gebraucht (§5.10).
        apiClient.get('/articles/lookup').catch(() => ({ data: [] })),
        apiClient.get('/settings/number-sequences/defaults').catch(() => ({ data: {} }))
      ]);
      if (seqDefaultsRes.data) setNumberDefaults(seqDefaultsRes.data);
      if (rulesRes.data) {
        // Helper: backfill a stable `_uid` on rows loaded from backend so React
        // keys remain stable even if the same object is re-ordered.
        const withUids = (arr) => (Array.isArray(arr) ? arr : []).map((row) =>
          row && row._uid ? row : { ...(row || {}), _uid: (typeof crypto !== 'undefined' && crypto.randomUUID) ? crypto.randomUUID() : `uid-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}` }
        );
        setRules(prev => {
          const loaded = { ...prev };
          if (rulesRes.data.cliche_cost_rounding) {
            loaded.cliche_cost_rounding = {
              ...rulesRes.data.cliche_cost_rounding,
              ranges: withUids(rulesRes.data.cliche_cost_rounding.ranges),
            };
          }
          if (rulesRes.data.print_cost_defaults) {
            loaded.print_cost_defaults = {
              ...rulesRes.data.print_cost_defaults,
              costs: withUids(rulesRes.data.print_cost_defaults.costs),
            };
          }
          if (rulesRes.data.die_cut_mapping) loaded.die_cut_mapping = rulesRes.data.die_cut_mapping;
          if (rulesRes.data.folientyp_mapping) loaded.folientyp_mapping = rulesRes.data.folientyp_mapping;
          if (rulesRes.data.material_mapping) loaded.material_mapping = rulesRes.data.material_mapping;
          if (rulesRes.data.druck_mapping) loaded.druck_mapping = rulesRes.data.druck_mapping;
          if (rulesRes.data.parcel_shipping) {
            loaded.parcel_shipping = {
              ...rulesRes.data.parcel_shipping,
              providers: withUids(rulesRes.data.parcel_shipping.providers),
            };
          }
          if (rulesRes.data.extra_beutel_rules) loaded.extra_beutel_rules = rulesRes.data.extra_beutel_rules;
          if (rulesRes.data.unit_settings) loaded.unit_settings = { ...loaded.unit_settings, ...rulesRes.data.unit_settings };
          if (rulesRes.data.datev) loaded.datev = {
            ...loaded.datev, ...rulesRes.data.datev,
            revenue_accounts: { ...loaded.datev.revenue_accounts, ...(rulesRes.data.datev.revenue_accounts || {}) },
            expense_accounts: { ...loaded.datev.expense_accounts, ...(rulesRes.data.datev.expense_accounts || {}) },
          };
          if (rulesRes.data.weight_calculation) loaded.weight_calculation = { ...loaded.weight_calculation, ...rulesRes.data.weight_calculation };
          return loaded;
        });
        if (rulesRes.data.number_sequences) setNumberSequences(rulesRes.data.number_sequences);
      }
      if (psRes.data?.material_types) {
        setProductMaterialTypes(psRes.data.material_types.filter(d => d.is_active !== false));
      }
      if (psRes.data?.color_count_options) {
        setProductColorCounts(psRes.data.color_count_options.filter(d => d.is_active !== false));
      }
      // Article names for Folientyp mapping
      if (articlesRes.data) {
        setArticleNames((Array.isArray(articlesRes.data) ? articlesRes.data : []).filter(a => a.is_active !== false).map(a => ({ value: a.name?.toLowerCase(), label: a.name })));
      }
    } catch (error) { console.log('Error loading data', error); }
    finally { setLoading(false); }
  };

  const saveRules = async () => {
    setSaving(true);
    try {
      const payload = { ...rules, number_sequences: numberSequences };
      await apiClient.put('/settings/business-rules', payload);
      toast({ title: "Erfolg", description: "Regeln wurden gespeichert" });
    } catch { toast({ title: "Fehler", description: "Fehler beim Speichern der Regeln", variant: "destructive" }); }
    finally { setSaving(false); }
  };

  const toggleSection = (key) => setOpenSections(prev => ({ ...prev, [key]: !prev[key] }));

  // --- DATEV ---
  const datev = rules.datev || {};
  const setDatev = (key, value) => setRules(prev => ({ ...prev, datev: { ...prev.datev, [key]: value } }));
  const setDatevAccount = (group, key, value) =>
    setRules(prev => ({ ...prev, datev: { ...prev.datev, [group]: { ...prev.datev[group], [key]: value } } }));
  // Kontenrahmen wechseln belegt die Konten neu vor – gepflegte Abweichungen
  // gehen dabei bewusst verloren, sonst mischten sich SKR03- und SKR04-Nummern.
  const applyChartOfAccounts = (value) => {
    const presets = value === 'SKR04'
      ? { revenue: { domestic_19: '4400', domestic_7: '4300', intra_community: '4125', export: '4120', exempt: '4200' },
          expense: { domestic_19: '5400', domestic_7: '5300', intra_community: '5425', export: '5550', exempt: '5200' } }
      : { revenue: { domestic_19: '8400', domestic_7: '8300', intra_community: '8125', export: '8120', exempt: '8200' },
          expense: { domestic_19: '3400', domestic_7: '3300', intra_community: '3425', export: '3550', exempt: '3200' } };
    setRules(prev => ({
      ...prev,
      datev: { ...prev.datev, chart_of_accounts: value,
        revenue_accounts: presets.revenue, expense_accounts: presets.expense },
    }));
  };

  // Generate a stable unique id for list rows that have no natural key.
  // Uses crypto.randomUUID() with a non-crypto fallback for older runtimes.
  const genUid = () => (
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `uid-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
  );

  // Cliche helpers
  const addClicheRange = () => {
    const ranges = [...rules.cliche_cost_rounding.ranges];
    const last = ranges[ranges.length - 1];
    const f = last ? last.to + 1 : 0;
    ranges.push({ _uid: genUid(), from: f, to: f + 49, round_to: f + 50 });
    setRules({ ...rules, cliche_cost_rounding: { ...rules.cliche_cost_rounding, ranges } });
  };
  const removeClicheRange = (i) => {
    const ranges = rules.cliche_cost_rounding.ranges.filter((_, idx) => idx !== i);
    setRules({ ...rules, cliche_cost_rounding: { ...rules.cliche_cost_rounding, ranges } });
  };
  const updateClicheRange = (i, field, value) => {
    const ranges = [...rules.cliche_cost_rounding.ranges];
    ranges[i] = { ...ranges[i], [field]: parseInt(value) || 0 };
    setRules({ ...rules, cliche_cost_rounding: { ...rules.cliche_cost_rounding, ranges } });
  };

  // Print helpers
  const updatePrintCost = (i, v) => { const c = [...rules.print_cost_defaults.costs]; c[i] = { ...c[i], cost: parseFloat(v) || 0 }; setRules({ ...rules, print_cost_defaults: { ...rules.print_cost_defaults, costs: c } }); };
  const addPrintCostEntry = () => { setRules({ ...rules, print_cost_defaults: { ...rules.print_cost_defaults, costs: [...rules.print_cost_defaults.costs, { _uid: genUid(), print_type: '', cost: 0 }] } }); };
  const removePrintCostEntry = (i) => { setRules({ ...rules, print_cost_defaults: { ...rules.print_cost_defaults, costs: rules.print_cost_defaults.costs.filter((_, idx) => idx !== i) } }); };
  const updatePrintType = (i, v) => { const c = [...rules.print_cost_defaults.costs]; c[i] = { ...c[i], print_type: v }; setRules({ ...rules, print_cost_defaults: { ...rules.print_cost_defaults, costs: c } }); };

  // Generic mapping toggle (works for all mapping types)
  const toggleMapping = (mappingKey, mIdx, pVal) => {
    const mapping = { ...rules[mappingKey] };
    const mappings = [...mapping.mappings];
    const cur = mappings[mIdx].product_types || [];
    if (cur.includes(pVal)) {
      mappings[mIdx] = { ...mappings[mIdx], product_types: cur.filter(v => v !== pVal) };
    } else {
      // Remove from other rows first (exclusive assignment)
      mappings.forEach((m, i) => { if (i !== mIdx && m.product_types?.includes(pVal)) mappings[i] = { ...m, product_types: m.product_types.filter(v => v !== pVal) }; });
      mappings[mIdx] = { ...mappings[mIdx], product_types: [...cur, pVal] };
    }
    setRules({ ...rules, [mappingKey]: { ...mapping, mappings } });
  };

  const toggleMappingEnabled = (mappingKey, enabled) => {
    setRules({ ...rules, [mappingKey]: { ...rules[mappingKey], enabled } });
  };

  // Extra Beutel helpers
  const addExtraBeutelThreshold = () => {
    const thresholds = [...(rules.extra_beutel_rules?.thresholds || [])];
    thresholds.push({ schwellenwert: 0, wert: 0 });
    setRules({ ...rules, extra_beutel_rules: { ...rules.extra_beutel_rules, thresholds } });
  };
  const removeExtraBeutelThreshold = (i) => {
    const thresholds = (rules.extra_beutel_rules?.thresholds || []).filter((_, idx) => idx !== i);
    setRules({ ...rules, extra_beutel_rules: { ...rules.extra_beutel_rules, thresholds } });
  };
  const updateExtraBeutelThreshold = (i, field, value) => {
    const thresholds = [...(rules.extra_beutel_rules?.thresholds || [])];
    thresholds[i] = { ...thresholds[i], [field]: parseFloat(value) || 0 };
    setRules({ ...rules, extra_beutel_rules: { ...rules.extra_beutel_rules, thresholds } });
  };

  if (loading) return <div className="p-6"><div className="animate-pulse space-y-4"><div className="h-8 bg-gray-200 rounded w-1/4"></div><div className="h-64 bg-gray-200 rounded"></div></div></div>;

  const SectionHeader = ({ icon: Icon, title, sectionKey, children }) => (
    <div className="card-header flex items-center justify-between cursor-pointer select-none hover:bg-gray-50 transition-colors rounded-t-lg" onClick={() => toggleSection(sectionKey)} data-testid={`section-header-${sectionKey}`}>
      <div className="flex items-center gap-2">
        <Icon className="h-5 w-5 text-gray-500" />
        <h3 className="card-title">{title}</h3>
      </div>
      <div className="flex items-center gap-4" onClick={(e) => e.stopPropagation()}>
        {children}
        <ChevronDown className={`h-5 w-5 text-gray-400 transition-transform duration-200 ${openSections[sectionKey] ? 'rotate-180' : ''}`} onClick={() => toggleSection(sectionKey)} />
      </div>
    </div>
  );

  // Reusable mapping table component
  const MappingTable = ({ mappingKey, icon, title, sectionKey, productTypes, emptyText }) => (
    <Collapsible open={openSections[sectionKey]} onOpenChange={() => toggleSection(sectionKey)}>
      <div className="card" data-testid={`${sectionKey}-mapping-section`}>
        <SectionHeader icon={icon} title={title} sectionKey={sectionKey}>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={rules[mappingKey]?.enabled !== false} onChange={(e) => toggleMappingEnabled(mappingKey, e.target.checked)} className="rounded" />
            Aktiviert
          </label>
        </SectionHeader>
        <CollapsibleContent>
          <div className="card-body">
            <p className="text-sm text-gray-600 mb-4">Produkteigenschaften den Preiskalkulator-Optionen zuordnen. Automatische Vorauswahl im Modal.</p>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead><tr className="border-b">
                  <th className="text-left py-2 px-3 text-sm font-medium text-gray-600 w-56">Preiskalkulator</th>
                  <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Zugeordnete Produkteigenschaften</th>
                </tr></thead>
                <tbody>{(rules[mappingKey]?.mappings || []).map((mapping, mIdx) => (
                  <tr key={mapping.calc_type || `m-${mIdx}`} className="border-b hover:bg-gray-50">
                    <td className="py-3 px-3"><span className="font-medium text-sm">{mapping.calc_type}</span></td>
                    <td className="py-3 px-3">
                      <div className="flex flex-wrap gap-2">
                        {productTypes.length === 0
                          ? <span className="text-gray-400 text-sm italic">{emptyText}</span>
                          : productTypes.map(pType => {
                              const sel = (mapping.product_types || []).includes(pType.value);
                              return (
                                <button key={pType.value} type="button" onClick={() => toggleMapping(mappingKey, mIdx, pType.value)}
                                  className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${sel ? 'bg-blue-100 border-blue-400 text-blue-800' : 'bg-gray-50 border-gray-200 text-gray-500 hover:bg-gray-100'}`}>
                                  {pType.label}
                                </button>
                              );
                            })
                        }
                      </div>
                    </td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </div>
        </CollapsibleContent>
      </div>
    </Collapsible>
  );

  const tabs = [
    { key: 'preiskalkulation', label: 'Preiskalkulation' },
    { key: 'gewicht', label: 'Gewichtsberechnung' },
    { key: 'einkauf', label: 'Einkauf' },
    { key: 'transport', label: 'Transport' },
    { key: 'einheiten', label: 'Einheiten' },
    { key: 'nummernkreise', label: 'Nummernkreise' },
    { key: 'datev', label: 'DATEV' }
  ];

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="seitenkopf">
        <div className="flex items-center gap-4">
          <Button variant="ghost" onClick={() => navigate('/settings')}><ArrowLeft className="h-4 w-4" /></Button>
          <div>
            <h1 className="text-2xl font-bold" data-testid="business-rules-title">Geschäftsregeln</h1>
            <p className="text-gray-600">Automatische Regeln für Berechnungen und Konvertierungen</p>
          </div>
        </div>
        <Button onClick={saveRules} disabled={saving} data-testid="save-rules-btn">
          <Save className="h-4 w-4 mr-2" />{saving ? 'Speichern...' : 'Regeln speichern'}
        </Button>
      </div>

      {/* Tabs */}
      <div className="reiterleiste border-b">
        {tabs.map(tab => (
          <button key={tab.key} onClick={() => setActiveTab(tab.key)}
            className={`px-5 py-2.5 text-sm font-medium border-b-2 transition-colors ${activeTab === tab.key ? 'border-primary text-primary' : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'}`}
            data-testid={`tab-${tab.key}`}>{tab.label}</button>
        ))}
      </div>

      {/* Preiskalkulation Tab */}
      {activeTab === 'preiskalkulation' && (
        <div className="space-y-4">
          {/* Druckkosten Vorbelegung */}
          <Collapsible open={openSections.print} onOpenChange={() => toggleSection('print')}>
            <div className="card">
              <SectionHeader icon={Printer} title="Druckkosten Vorbelegung" sectionKey="print">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={rules.print_cost_defaults.enabled}
                    onChange={(e) => setRules({ ...rules, print_cost_defaults: { ...rules.print_cost_defaults, enabled: e.target.checked } })} className="rounded" />
                  Aktiviert
                </label>
              </SectionHeader>
              <CollapsibleContent>
                <div className="card-body">
                  <p className="text-sm text-gray-600 mb-4">Standard-Druckkosten pro Drucktyp. Automatisch im Preiskalkulationsmodal eingetragen.</p>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead><tr className="border-b">
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Drucktyp</th>
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Druckkosten (€)</th>
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Vorschau</th>
                        <th className="w-16"></th>
                      </tr></thead>
                      <tbody>{rules.print_cost_defaults.costs.map((entry, i) => (
                        <tr key={entry._uid || `print-${i}`} className="border-b hover:bg-gray-50">
                          <td className="py-2 px-3"><Input type="text" value={entry.print_type} onChange={(e) => updatePrintType(i, e.target.value)} className="w-56" placeholder="Drucktyp" /></td>
                          <td className="py-2 px-3"><Input type="number" min="0" step="0.01" value={entry.cost} onChange={(e) => updatePrintCost(i, e.target.value)} className="w-32" /></td>
                          <td className="py-2 px-3 text-sm text-gray-600">{entry.print_type ? <>{entry.print_type} → <span className="font-semibold text-green-600">{entry.cost.toFixed(2)}€</span></> : <span className="text-gray-400 italic">—</span>}</td>
                          <td className="py-2 px-3"><Button variant="ghost" size="sm" onClick={() => removePrintCostEntry(i)} className="text-red-500 hover:text-red-700"><Trash2 className="h-4 w-4" /></Button></td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                  <div className="mt-4"><Button variant="outline" onClick={addPrintCostEntry}><Plus className="h-4 w-4 mr-2" />Drucktyp hinzufügen</Button></div>
                </div>
              </CollapsibleContent>
            </div>
          </Collapsible>

          {/* Folientyp-Zuordnung */}
          <MappingTable mappingKey="folientyp_mapping" icon={Layers} title="Folientyp-Zuordnung" sectionKey="folientyp"
            productTypes={articleNames} emptyText="Keine Produkte vorhanden" />

          {/* Material-Zuordnung */}
          <MappingTable mappingKey="material_mapping" icon={Droplets} title="Material-Zuordnung" sectionKey="material"
            productTypes={productMaterialTypes} emptyText="Keine Materialtypen in Produkteinstellungen" />

          {/* Druck-Zuordnung */}
          <MappingTable mappingKey="druck_mapping" icon={Palette} title="Druck-Zuordnung" sectionKey="druck"
            productTypes={productColorCounts} emptyText="Keine Farbanzahl-Optionen in Produkteinstellungen" />
        </div>
      )}

      {/* Einkauf Tab */}
      {activeTab === 'einkauf' && (
        <div className="space-y-4">
          <Collapsible open={openSections.cliche} onOpenChange={() => toggleSection('cliche')}>
            <div className="card">
              <SectionHeader icon={Settings} title="Aufrundung Klischeekosten pro Farbe" sectionKey="cliche">
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={rules.cliche_cost_rounding.enabled}
                    onChange={(e) => setRules({ ...rules, cliche_cost_rounding: { ...rules.cliche_cost_rounding, enabled: e.target.checked } })} className="rounded" />
                  Aktiviert
                </label>
              </SectionHeader>
              <CollapsibleContent>
                <div className="card-body">
                  <p className="text-sm text-gray-600 mb-4">Klischeekosten pro Farbe beim Konvertieren einer Einkaufsanfrage in ein Angebot aufrunden.</p>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead><tr className="border-b">
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Von (€)</th>
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Bis (€)</th>
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Aufrunden auf (€)</th>
                        <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Vorschau</th>
                        <th className="w-16"></th>
                      </tr></thead>
                      <tbody>{rules.cliche_cost_rounding.ranges.map((range, i) => (
                        <tr key={range._uid || `cliche-${i}`} className="border-b hover:bg-gray-50">
                          <td className="py-2 px-3"><Input type="number" min="0" value={range.from} onChange={(e) => updateClicheRange(i, 'from', e.target.value)} className="w-24" /></td>
                          <td className="py-2 px-3"><Input type="number" min="0" value={range.to} onChange={(e) => updateClicheRange(i, 'to', e.target.value)} className="w-24" /></td>
                          <td className="py-2 px-3"><Input type="number" min="0" value={range.round_to} onChange={(e) => updateClicheRange(i, 'round_to', e.target.value)} className="w-24" /></td>
                          <td className="py-2 px-3 text-sm text-gray-600">{range.from}€ - {range.to}€ → <span className="font-semibold text-green-600">{range.round_to}€</span></td>
                          <td className="py-2 px-3"><Button variant="ghost" size="sm" onClick={() => removeClicheRange(i)} className="text-red-500 hover:text-red-700"><Trash2 className="h-4 w-4" /></Button></td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                  <div className="mt-4"><Button variant="outline" onClick={addClicheRange}><Plus className="h-4 w-4 mr-2" />Bereich hinzufügen</Button></div>
                </div>
              </CollapsibleContent>
            </div>
          </Collapsible>
        </div>
      )}

      {/* Extra Beutel Rules - unter Preiskalkulation */}
      {activeTab === 'preiskalkulation' && (
        <div className="mt-4">
          <Collapsible open={openSections.extra_beutel} onOpenChange={() => toggleSection('extra_beutel')}>
            <div className="card" data-testid="extra-beutel-rules-section">
              <CollapsibleTrigger asChild>
                <div className="card-header cursor-pointer flex justify-between items-center">
                  <h3 className="card-title flex items-center gap-2"><Package className="h-5 w-5" /> Extra Beutel Schwellenwerte</h3>
                  <div className="flex items-center gap-4">
                    <label className="flex items-center gap-2 text-sm" onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" checked={rules.extra_beutel_rules?.enabled !== false} onChange={(e) => setRules({...rules, extra_beutel_rules: {...rules.extra_beutel_rules, enabled: e.target.checked}})} className="rounded" />
                      Aktiviert
                    </label>
                    <ChevronDown className={`h-4 w-4 transition-transform ${openSections.extra_beutel ? 'rotate-180' : ''}`} />
                  </div>
                </div>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="card-body space-y-3">
                  <p className="text-sm text-gray-600">Wenn der Extra-Beutel-Wert einen Schwellenwert überschreitet, wird der zugehörige Webhook-Wert im Komma-Format mitgesendet. Der erste Treffer (absteigend sortiert) gewinnt.</p>
                  <div className="overflow-x-auto">
                    <table className="w-full">
                      <thead>
                        <tr className="border-b">
                          <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Schwellenwert (&gt;)</th>
                          <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Webhook-Wert</th>
                          <th className="w-10"></th>
                        </tr>
                      </thead>
                      <tbody>
                        {(rules.extra_beutel_rules?.thresholds || [])
                          .map((t, origIdx) => ({ ...t, origIdx }))
                          .sort((a, b) => b.schwellenwert - a.schwellenwert)
                          .map(({ schwellenwert, wert, origIdx }) => (
                          <tr key={origIdx} className="border-b">
                            <td className="py-1.5 px-3">
                              <Input type="number" step="0.01" className="w-40 h-8" value={schwellenwert} onChange={(e) => updateExtraBeutelThreshold(origIdx, 'schwellenwert', e.target.value)} data-testid={`extra-beutel-threshold-${origIdx}`} />
                            </td>
                            <td className="py-1.5 px-3">
                              <Input type="number" step="0.01" className="w-40 h-8" value={wert} onChange={(e) => updateExtraBeutelThreshold(origIdx, 'wert', e.target.value)} data-testid={`extra-beutel-value-${origIdx}`} />
                            </td>
                            <td className="py-1.5 px-3">
                              <button onClick={() => removeExtraBeutelThreshold(origIdx)} className="text-red-500 hover:text-red-700" data-testid={`extra-beutel-remove-${origIdx}`}><X className="h-4 w-4" /></button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {(rules.extra_beutel_rules?.thresholds || []).length === 0 && (
                    <p className="text-sm text-gray-400 text-center py-2">Keine Schwellenwerte konfiguriert – Originalwert wird gesendet</p>
                  )}
                  <Button variant="outline" size="sm" onClick={addExtraBeutelThreshold} data-testid="add-extra-beutel-threshold"><Plus className="h-4 w-4 mr-1" /> Schwellenwert hinzufügen</Button>
                </div>
              </CollapsibleContent>
            </div>
          </Collapsible>
        </div>
      )}

      {/* Gewichtsberechnung Tab */}
      {activeTab === 'gewicht' && (
        <div className="space-y-4">
          {/* Materialdichte - Verweis auf Produkteinstellungen */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title flex items-center gap-2"><Layers className="h-5 w-5" /> Materialdichte</h3>
            </div>
            <div className="card-body">
              <p className="text-sm text-gray-600 mb-3">
                Die Materialdichte wird direkt am Material-Typ in den <button className="text-primary underline font-medium" onClick={() => navigate('/settings/product')}>Produkteinstellungen</button> gepflegt.
              </p>
              <div className="grid grid-cols-4 gap-2">
                {(productMaterialTypes || []).map((m, i) => (
                  <div key={m.value || m.label || `mat-${i}`} className="flex items-center justify-between bg-gray-50 rounded px-3 py-1.5 text-sm">
                    <span className="font-medium">{m.label}</span>
                    <span className="text-gray-500">{m.density || '–'} g/cm³</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Formeln & Produkt-Zuordnung */}
          <div className="card">
            <div className="card-header">
              <h3 className="card-title flex items-center gap-2"><Settings className="h-5 w-5" /> Formeln & Produkt-Zuordnung</h3>
            </div>
            <div className="card-body space-y-4">
              <p className="text-xs text-gray-500 mb-2">
                <strong>Schritt 1:</strong> Flächengewicht berechnen (produktabhängig) → <strong>Schritt 2:</strong> Flächengewicht × µ-Stärke × Materialdichte ÷ 1.000.000
              </p>
              {(() => {
                // Alle bereits zugeordneten Produkte sammeln
                const allAssigned = (rules.weight_calculation?.formulas || []).flatMap(f => f.product_types || []);
                return (rules.weight_calculation?.formulas || []).map((formula, fIdx) => (
                  <div key={formula.id} className="border rounded-lg p-4">
                    <div className="mb-3">
                      <h4 className="font-medium text-sm">{formula.name}</h4>
                      <p className="text-xs text-gray-500 font-mono mt-1">Schritt 1: {formula.formula}</p>
                      <p className="text-xs text-gray-400">Ergebnis: {formula.unit}</p>
                    </div>
                    <div>
                      <label className="text-xs text-gray-600 mb-1 block">Zugeordnete Produkte</label>
                      <div className="flex flex-wrap gap-1 mb-2">
                        {(formula.product_types || []).map((pt, ptIdx) => (
                          <span key={`${formula.id}-pt-${pt}`} className="inline-flex items-center gap-1 bg-primary/10 text-primary text-xs px-2 py-1 rounded-full">
                            {articleNames.find(a => a.value === pt)?.label || pt}
                            <button onClick={() => {
                              const formulas = [...rules.weight_calculation.formulas];
                              formulas[fIdx] = { ...formula, product_types: formula.product_types.filter((_, i) => i !== ptIdx) };
                              setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, formulas } });
                            }} className="hover:text-red-600">×</button>
                          </span>
                        ))}
                      </div>
                      {articleNames.filter(a => !allAssigned.includes(a.value)).length > 0 ? (
                        <select className="form-input text-sm h-9 w-72" value="" onChange={(e) => {
                          if (!e.target.value) return;
                          const formulas = [...rules.weight_calculation.formulas];
                          formulas[fIdx] = { ...formula, product_types: [...(formula.product_types || []), e.target.value] };
                          setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, formulas } });
                          e.target.value = '';
                        }}>
                          <option value="">+ Produkt zuordnen...</option>
                          {articleNames.filter(a => !allAssigned.includes(a.value)).map(a => (
                            <option key={a.value} value={a.value}>{a.label}</option>
                          ))}
                        </select>
                      ) : (
                        <p className="text-xs text-gray-400">Alle Produkte sind zugeordnet</p>
                      )}
                    </div>
                  </div>
                ));
              })()}
            </div>
          </div>

          {/* Längenzuschläge */}
          <div className="card">
            <div className="card-header flex justify-between items-center">
              <h3 className="card-title flex items-center gap-2"><Scissors className="h-5 w-5" /> Längenzuschläge</h3>
              <Button size="sm" variant="outline" onClick={() => {
                const adjs = [...(rules.weight_calculation?.length_adjustments || [])];
                adjs.push({ id: `adj_${Date.now()}`, name: '', add_mm: 0, materials: [], product_types: [] });
                setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
              }}>
                <Plus className="h-3 w-3 mr-1" />Neue Regel
              </Button>
            </div>
            <div className="card-body space-y-3">
              <p className="text-xs text-gray-500">Zuschlag auf die Länge bei bestimmten Produkt-Material-Kombinationen (wird vor der Gewichtsberechnung angewendet)</p>
              {(rules.weight_calculation?.length_adjustments || []).map((adj, aIdx) => (
                <div key={adj.id} className="border rounded-lg p-4 space-y-3">
                  <div className="flex gap-4 items-end">
                    <div className="flex-1">
                      <label className="text-xs text-gray-600">Bezeichnung</label>
                      <Input className="h-8 text-sm" value={adj.name} onChange={(e) => {
                        const adjs = [...rules.weight_calculation.length_adjustments];
                        adjs[aIdx] = { ...adj, name: e.target.value };
                        setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                      }} placeholder="z.B. Längenzuschlag OPP/CPP" />
                    </div>
                    <div className="w-32">
                      <label className="text-xs text-gray-600">Zuschlag (mm)</label>
                      <Input type="number" step="0.1" className="h-8 text-sm" value={adj.add_mm} onChange={(e) => {
                        const adjs = [...rules.weight_calculation.length_adjustments];
                        adjs[aIdx] = { ...adj, add_mm: parseFloat(e.target.value) || 0 };
                        setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                      }} />
                    </div>
                    <Button size="sm" variant="ghost" onClick={() => {
                      const adjs = rules.weight_calculation.length_adjustments.filter((_, i) => i !== aIdx);
                      setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                    }}>
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="text-xs text-gray-600 mb-1 block">Betroffene Produkte</label>
                      <div className="flex flex-wrap gap-1 mb-1">
                        {(adj.product_types || []).map((pt, ptIdx) => (
                          <span key={`${adj.id || aIdx}-pt-${pt}`} className="inline-flex items-center gap-1 bg-primary/10 text-primary text-xs px-2 py-0.5 rounded-full">
                            {articleNames.find(a => a.value === pt)?.label || pt}
                            <button onClick={() => {
                              const adjs = [...rules.weight_calculation.length_adjustments];
                              adjs[aIdx] = { ...adj, product_types: adj.product_types.filter((_, i) => i !== ptIdx) };
                              setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                            }} className="hover:text-red-600">×</button>
                          </span>
                        ))}
                      </div>
                      <select className="form-input text-sm h-8" value="" onChange={(e) => {
                        if (!e.target.value) return;
                        const adjs = [...rules.weight_calculation.length_adjustments];
                        adjs[aIdx] = { ...adj, product_types: [...(adj.product_types || []), e.target.value] };
                        setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                      }}>
                        <option value="">+ Produkt...</option>
                        {articleNames.filter(a => !(adj.product_types || []).includes(a.value)).map(a => (
                          <option key={a.value} value={a.value}>{a.label}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-xs text-gray-600 mb-1 block">Betroffene Materialien</label>
                      <div className="flex flex-wrap gap-1 mb-1">
                        {(adj.materials || []).map((mat, mIdx) => (
                          <span key={`${adj.id || aIdx}-mat-${mat}`} className="inline-flex items-center gap-1 bg-blue-100 text-blue-700 text-xs px-2 py-0.5 rounded-full">
                            {productMaterialTypes.find(m => m.value === mat)?.label || mat}
                            <button onClick={() => {
                              const adjs = [...rules.weight_calculation.length_adjustments];
                              adjs[aIdx] = { ...adj, materials: adj.materials.filter((_, i) => i !== mIdx) };
                              setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                            }} className="hover:text-red-600">×</button>
                          </span>
                        ))}
                      </div>
                      <select className="form-input text-sm h-8" value="" onChange={(e) => {
                        if (!e.target.value) return;
                        const adjs = [...rules.weight_calculation.length_adjustments];
                        adjs[aIdx] = { ...adj, materials: [...(adj.materials || []), e.target.value] };
                        setRules({ ...rules, weight_calculation: { ...rules.weight_calculation, length_adjustments: adjs } });
                      }}>
                        <option value="">+ Material...</option>
                        {productMaterialTypes.filter(m => !(adj.materials || []).includes(m.value)).map(m => (
                          <option key={m.value} value={m.value}>{m.label}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                </div>
              ))}
              {(rules.weight_calculation?.length_adjustments || []).length === 0 && (
                <p className="text-sm text-gray-400 text-center py-2">Keine Längenzuschläge konfiguriert</p>
              )}
            </div>
          </div>
        </div>
      )}
      {activeTab === 'transport' && (
        <div className="space-y-4">
          <Collapsible open={openSections.parcel} onOpenChange={() => toggleSection('parcel')}>
            <div className="card">
              <CollapsibleTrigger asChild>
                <div className="card-header cursor-pointer flex justify-between items-center">
                  <h3 className="card-title flex items-center gap-2"><Truck className="h-5 w-5" /> Paketdienst-Einstellungen</h3>
                  <ChevronDown className={`h-4 w-4 transition-transform ${openSections.parcel ? 'rotate-180' : ''}`} />
                </div>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="card-body space-y-4">
                  <div className="flex items-center gap-3">
                    <input type="checkbox" checked={rules.parcel_shipping?.enabled} onChange={(e) => setRules({...rules, parcel_shipping: {...rules.parcel_shipping, enabled: e.target.checked}})} className="rounded" />
                    <span className="text-sm">Paketversand-Vorschlag aktivieren</span>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="form-label text-sm">Max. Gesamtgewicht für Paketversand (kg)</label>
                      <Input type="number" className="w-40" value={rules.parcel_shipping?.max_total_weight || ''} onChange={(e) => setRules({...rules, parcel_shipping: {...rules.parcel_shipping, max_total_weight: parseFloat(e.target.value) || 0}})} />
                      <p className="text-xs text-gray-500 mt-1">Bis zu diesem Gewicht wird Paketversand vorgeschlagen</p>
                    </div>
                    <div>
                      <label className="form-label text-sm">Frei-Haus ab Positionswert (€)</label>
                      <Input type="number" className="w-40" value={rules.parcel_shipping?.free_shipping_threshold || ''} onChange={(e) => setRules({...rules, parcel_shipping: {...rules.parcel_shipping, free_shipping_threshold: parseFloat(e.target.value) || 0}})} />
                      <p className="text-xs text-gray-500 mt-1">Ab diesem Gesamtpreis pro Position ist Versand kostenlos</p>
                    </div>
                  </div>
                  <div>
                    <label className="form-label text-sm">Mindestbetrag Transportkosten (€)</label>
                    <Input type="number" step="0.01" className="w-40" data-testid="transport-min-threshold-input" value={rules.parcel_shipping?.transport_min_threshold || ''} onChange={(e) => setRules({...rules, parcel_shipping: {...rules.parcel_shipping, transport_min_threshold: parseFloat(e.target.value) || 0}})} />
                    <p className="text-xs text-gray-500 mt-1">Transportkosten unter diesem Wert gelten als "ungültig" – Land/Anbieter wird als nicht lieferbar markiert</p>
                  </div>
                  <div>
                    <label className="form-label text-sm">Anbieter</label>
                    <div className="space-y-2">
                      {(rules.parcel_shipping?.providers || []).map((p, i) => (
                        <div key={p.key || p._uid || `provider-${i}`} className="grid grid-cols-2 gap-3 items-end">
                          <div>
                            <label className="text-xs text-gray-500">Name</label>
                            <Input value={p.name} onChange={(e) => { const providers = [...rules.parcel_shipping.providers]; providers[i] = {...p, name: e.target.value}; setRules({...rules, parcel_shipping: {...rules.parcel_shipping, providers}}); }} />
                          </div>
                          <div>
                            <label className="text-xs text-gray-500">Max. kg/Paket</label>
                            <Input type="number" value={p.max_per_parcel} onChange={(e) => { const providers = [...rules.parcel_shipping.providers]; providers[i] = {...p, max_per_parcel: parseFloat(e.target.value) || 0}; setRules({...rules, parcel_shipping: {...rules.parcel_shipping, providers}}); }} />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </CollapsibleContent>
            </div>
          </Collapsible>
        </div>
      )}

      {/* Einheiten Tab */}
      {activeTab === 'einheiten' && (
        <div className="space-y-4">
          <div className="card" data-testid="unit-settings-section">
            <div className="card-header">
              <h3 className="card-title flex items-center gap-2"><Settings className="h-5 w-5" /> Einheiten-Standards</h3>
            </div>
            <div className="card-body space-y-6">
              <p className="text-sm text-gray-600">Definieren Sie die Standard-Einheiten, die im System verwendet werden. Diese Einstellungen wirken sich auf die Anzeige und Berechnung in allen Modulen aus.</p>
              
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {/* Gewicht Speicherung */}
                <div className="border rounded-lg p-4 space-y-3">
                  <label className="text-sm font-medium">Gewicht (Speicherung)</label>
                  <p className="text-xs text-gray-500">Einheit, in der <code className="bg-gray-100 px-1 rounded">weight_per_1000</code> auf Artikeln gespeichert wird</p>
                  <select className="form-input text-sm h-9 w-full" data-testid="weight-storage-unit"
                    value={rules.unit_settings?.weight_storage_unit || 'g'}
                    onChange={(e) => setRules({...rules, unit_settings: {...rules.unit_settings, weight_storage_unit: e.target.value}})}>
                    <option value="g">Gramm (g)</option>
                    <option value="kg">Kilogramm (kg)</option>
                  </select>
                  <div className="bg-amber-50 border border-amber-200 rounded p-2 text-xs text-amber-700">
                    Aktuell: Artikel speichern in <strong>{rules.unit_settings?.weight_storage_unit === 'kg' ? 'kg' : 'g'}</strong>, Geschäftsregeln berechnen in <strong>kg</strong>
                  </div>
                </div>

                {/* Gewicht Anzeige */}
                <div className="border rounded-lg p-4 space-y-3">
                  <label className="text-sm font-medium">Gewicht (Anzeige)</label>
                  <p className="text-xs text-gray-500">Einheit, in der Gewichte im Frontend angezeigt werden</p>
                  <select className="form-input text-sm h-9 w-full" data-testid="weight-display-unit"
                    value={rules.unit_settings?.weight_display_unit || 'kg'}
                    onChange={(e) => setRules({...rules, unit_settings: {...rules.unit_settings, weight_display_unit: e.target.value}})}>
                    <option value="g">Gramm (g)</option>
                    <option value="kg">Kilogramm (kg)</option>
                  </select>
                </div>

                {/* Maßeinheit */}
                <div className="border rounded-lg p-4 space-y-3">
                  <label className="text-sm font-medium">Abmessungen</label>
                  <p className="text-xs text-gray-500">Einheit für Breite, Länge, Höhe etc.</p>
                  <select className="form-input text-sm h-9 w-full" data-testid="dimension-unit"
                    value={rules.unit_settings?.dimension_unit || 'mm'}
                    onChange={(e) => setRules({...rules, unit_settings: {...rules.unit_settings, dimension_unit: e.target.value}})}>
                    <option value="mm">Millimeter (mm)</option>
                    <option value="cm">Zentimeter (cm)</option>
                  </select>
                </div>
              </div>

              {/* Validierungs-Info */}
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 text-sm text-blue-800">
                <strong>Hinweis:</strong> Wenn Sie die Speichereinheit ändern, stellen Sie sicher, dass alle bestehenden Werte konvertiert werden. 
                Die Geschäftsregeln-Berechnung (<code className="bg-blue-100 px-1 rounded">calculate_weight_per_1000</code>) gibt immer <strong>kg</strong> zurück. 
                Bei Artikel-Eingabe in Gramm erfolgt die Umrechnung automatisch.
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Nummernkreise Tab */}
      {activeTab === 'nummernkreise' && (
        <div className="space-y-4">
          <div className="card" data-testid="number-sequences-section">
            <div className="card-header">
              <h3 className="card-title flex items-center gap-2"><Settings className="h-5 w-5" /> Nummernkreise</h3>
            </div>
            <div className="card-body">
              <p className="text-sm text-gray-600 mb-4">Konfigurieren Sie die Präfixe und Formate aller Dokumenten-Nummernkreise. Änderungen gelten nur für neue Dokumente.</p>
              <div className="overflow-x-auto">
                <table className="w-full" data-testid="number-sequences-table">
                  <thead>
                    <tr className="border-b">
                      <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Dokumenttyp</th>
                      <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Präfix</th>
                      <th className="text-center py-2 px-3 text-sm font-medium text-gray-600">Jahr</th>
                      <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Stellen</th>
                      <th className="text-left py-2 px-3 text-sm font-medium text-gray-600">Vorschau</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(numberDefaults).map(([key, def]) => {
                      const custom = numberSequences[key] || {};
                      const prefix = custom.prefix ?? def.prefix;
                      const includeYear = custom.include_year ?? def.include_year;
                      const digits = custom.digits ?? def.digits;
                      const year = new Date().getFullYear();
                      const preview = includeYear 
                        ? `${prefix}-${year}-${'0'.repeat(Math.max(0, digits - 1))}1`
                        : `${prefix}-${'0'.repeat(Math.max(0, digits - 1))}1`;
                      const isModified = custom.prefix !== undefined || custom.include_year !== undefined || custom.digits !== undefined;
                      return (
                        <tr key={key} className={`border-b hover:bg-gray-50 ${isModified ? 'bg-amber-50/50' : ''}`}>
                          <td className="py-2 px-3">
                            <span className="text-sm font-medium">{def.label}</span>
                            <span className="text-xs text-gray-400 ml-2">({key})</span>
                          </td>
                          <td className="py-2 px-3">
                            <Input className="h-8 text-sm w-24" value={prefix}
                              data-testid={`seq-prefix-${key}`}
                              onChange={(e) => {
                                const val = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '');
                                setNumberSequences(prev => ({...prev, [key]: {...(prev[key] || {}), prefix: val}}));
                              }} />
                          </td>
                          <td className="py-2 px-3 text-center">
                            <input type="checkbox" className="rounded" checked={includeYear}
                              data-testid={`seq-year-${key}`}
                              onChange={(e) => setNumberSequences(prev => ({...prev, [key]: {...(prev[key] || {}), include_year: e.target.checked}}))} />
                          </td>
                          <td className="py-2 px-3">
                            <Input type="number" min="1" max="10" className="h-8 text-sm w-16" value={digits}
                              data-testid={`seq-digits-${key}`}
                              onChange={(e) => setNumberSequences(prev => ({...prev, [key]: {...(prev[key] || {}), digits: parseInt(e.target.value) || 5}}))} />
                          </td>
                          <td className="py-2 px-3">
                            <code className="text-xs bg-gray-100 px-2 py-1 rounded font-mono">{preview}</code>
                            {isModified && (
                              <button className="ml-2 text-xs text-gray-400 hover:text-red-500" title="Zurücksetzen"
                                onClick={() => setNumberSequences(prev => { const n = {...prev}; delete n[key]; return n; })}>
                                <X className="h-3 w-3 inline" />
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 bg-blue-50 border border-blue-200 rounded-lg p-3 text-xs text-blue-800">
                <strong>Hinweis:</strong> Geänderte Zeilen sind gelb markiert. Klicken Sie auf <X className="h-3 w-3 inline text-gray-400" /> um einzelne Werte zurückzusetzen. 
                Änderungen werden erst nach dem Speichern wirksam und gelten nur für <strong>neue</strong> Dokumente.
              </div>
            </div>
          </div>
        </div>
      )}

      {/* DATEV Tab */}
      {activeTab === 'datev' && (
        <div className="space-y-4" data-testid="datev-settings">
          <div className="card">
            <div className="card-header"><h3 className="card-title">Kanzlei &amp; Mandant</h3></div>
            <div className="card-body grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                ['consultant_number', 'Beraternummer', 'vom Steuerberater'],
                ['client_number', 'Mandantennummer', 'vom Steuerberater'],
                ['fiscal_year_start', 'Wirtschaftsjahr ab (TTMM)', '0101'],
                ['account_length', 'Sachkontenlänge', '4'],
              ].map(([key, label, hint]) => (
                <div key={key}>
                  <label className="form-label">{label}</label>
                  <input className="form-input" value={datev[key] ?? ''} placeholder={hint}
                    onChange={(e) => setDatev(key, key === 'account_length' ? parseInt(e.target.value, 10) || 4 : e.target.value)}
                    data-testid={`datev-${key}`} />
                </div>
              ))}
              <div>
                <label className="form-label">Kontenrahmen</label>
                <select className="form-input" value={datev.chart_of_accounts || 'SKR03'}
                  onChange={(e) => applyChartOfAccounts(e.target.value)} data-testid="datev-skr">
                  <option value="SKR03">SKR03</option>
                  <option value="SKR04">SKR04</option>
                </select>
              </div>
              <div>
                <label className="form-label">Debitoren ab</label>
                <input className="form-input" type="number" value={datev.debitor_start ?? 10000}
                  onChange={(e) => setDatev('debitor_start', parseInt(e.target.value, 10) || 10000)} />
              </div>
              <div>
                <label className="form-label">Kreditoren ab</label>
                <input className="form-input" type="number" value={datev.creditor_start ?? 70000}
                  onChange={(e) => setDatev('creditor_start', parseInt(e.target.value, 10) || 70000)} />
              </div>
              <div className="flex items-end">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={!!datev.fixate}
                    onChange={(e) => setDatev('fixate', e.target.checked)} />
                  Festschreibung
                </label>
              </div>
            </div>
          </div>

          {[
            ['revenue_accounts', 'Erlöskonten (Ausgangsrechnungen)'],
            ['expense_accounts', 'Wareneingangskonten (Eingangsrechnungen)'],
          ].map(([group, title]) => (
            <div className="card" key={group}>
              <div className="card-header"><h3 className="card-title">{title}</h3></div>
              <div className="card-body grid grid-cols-2 md:grid-cols-5 gap-4">
                {[
                  ['domestic_19', 'Inland 19 %'],
                  ['domestic_7', 'Inland 7 %'],
                  ['intra_community', 'Innergem. Lieferung (EU)'],
                  ['export', 'Ausfuhr (Drittland)'],
                  ['exempt', 'Steuerfrei (sonstige)'],
                ].map(([key, label]) => (
                  <div key={key}>
                    <label className="form-label">{label}</label>
                    <input className="form-input" value={datev[group]?.[key] ?? ''}
                      onChange={(e) => setDatevAccount(group, key, e.target.value)}
                      data-testid={`datev-${group}-${key}`} />
                  </div>
                ))}
              </div>
            </div>
          ))}

          <div className="bg-blue-50 border border-blue-200 rounded-lg p-3 text-xs text-blue-800">
            <strong>Hinweis:</strong> Die Konten sind mit den üblichen Werten des gewählten Kontenrahmens
            vorbelegt. Welche in deiner Buchhaltung gelten, sagt der Steuerberater — der erste Import
            sollte ein Testimport sein.
          </div>
        </div>
      )}
    </div>
  );
};

export default BusinessRulesPage;
