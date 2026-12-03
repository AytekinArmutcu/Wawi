import React, { useState, useEffect } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Loader2 } from 'lucide-react';
import { gewaehlteZeile } from '../../../utils/preiszeilen';

/**
 * Die Anschrift, an die geliefert wird.
 *
 * **Die Lieferadresse des Kunden hat Vorrang** vor der Rechnungsanschrift: wer
 * eine eigene gepflegt hat, will genau dorthin beliefert werden. Vorher stand
 * im Laufzettel immer die Rechnungsanschrift — bei jedem Kunden, dessen Ware
 * woandershin geht, also die falsche.
 *
 * Genommen wird die erste; dieselbe Regel benutzt schon die Rechnung
 * (`routes/invoices.py`). Ohne eigene Lieferadresse bleibt es bei der
 * Rechnungsanschrift.
 */
const ersteLieferadresse = (kunde) => (kunde?.delivery_addresses || [])[0] || null;

const lieferanschrift = (kunde) => {
  const a = ersteLieferadresse(kunde) || kunde?.billing_address;
  if (!a) return '';
  return `${a.street || ''}, ${a.postal_code || ''} ${a.city || ''}`.trim();
};

const lieferland = (kunde) =>
  (ersteLieferadresse(kunde) || kunde?.billing_address)?.country || 'Deutschland';

/**
 * Versandhinweis aus dem Kundenstamm.
 *
 * Heute nur die Hebebühne („Mit Hebebühne" im Kundenformular). Das Lager muss
 * das wissen, **bevor** der LKW vor Ort steht.
 *
 * Nur eine **Vorbelegung** des Freitextfelds: wer dort schon etwas stehen hat,
 * behält es. Im Fracht-Badge steht die Hebebühne zusätzlich als eigene Zeile,
 * die direkt aus dem Kunden kommt — dort erscheint sie also zweimal.
 */
const versandhinweis = (kunde) => (kunde?.has_loading_dock ? 'Mit Hebebühne' : '');

const RunningSheetModal = ({ show, onClose, quote, quoteId, apiClient, toast, resolveProperty, onDataRefresh }) => {
  const [runningSheetForm, setRunningSheetForm] = useState({
    customer_name: '', country: 'Deutschland', contact_person: '',
    customer_number: '', customer_reference: '', articles: [],
    print_approval: '', delivery_address: '', delivery_country: 'Deutschland',
    neutral_labels: false, labels: '', shipping_conditions: '', sample_enol: '',
    delivery_terms: '', price: '', delivery_time: '',
    calendar_week_request: '', order_confirmation_email: '',
    invoice_email: '', payment_terms: '', max_pallet_height: '', miscellaneous: ''
  });
  const [existingSheetId, setExistingSheetId] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (show && quote) {
      loadOrPrefill();
    } else {
      setExistingSheetId(null);
    }
  }, [show]);

  const formatTemplateValuesForInfo = (item, schemas) => {
    const tv = item.template_values || {};
    if (!item.template_id || Object.keys(tv).length === 0) return '';
    const schema = schemas[`${item.template_id}:${item.template_version || 'latest'}`];
    const fields = (schema?.fields || []).slice().sort((a, b) => (a.order || 0) - (b.order || 0));
    const resolveVal = (field, val) => {
      if (val === null || val === undefined || val === '') return null;
      if (val && typeof val === 'object' && 'primary' in val) return resolveVal(field, val.primary);
      if (field?.type === 'toggle') return val ? 'Ja' : 'Nein';
      if (field?.type === 'select') {
        const opt = (field.options || []).find(o => String(o.value) === String(val));
        return opt?.label || String(val);
      }
      if (field?.type === 'multiselect' && Array.isArray(val)) {
        const opts = field.options || [];
        return val.map(v => {
          const m = opts.find(o => String(o.value) === String(v));
          return m?.label || String(v);
        }).join(', ');
      }
      return String(val);
    };
    const lines = [];
    if (fields.length > 0) {
      fields.forEach(f => {
        if (!(f.key in tv)) return;
        const rendered = resolveVal(f, tv[f.key]);
        if (rendered) lines.push(`${f.label || f.key}: ${rendered}`);
      });
    } else {
      Object.entries(tv).forEach(([k, v]) => {
        const rendered = resolveVal(null, v);
        if (rendered) lines.push(`${k}: ${rendered}`);
      });
    }
    return lines.join('\n');
  };

  const formatItemMaterial = (item) => {
    const parts = [];
    const mat = item.selected_material || item.material;
    if (mat) parts.push(resolveProperty(mat, "material"));
    const thick = item.selected_material_thickness || item.material_thickness;
    if (thick) parts.push(`${thick}µ`);
    if (item.compound_materials?.length > 0) {
      const cmParts = item.compound_materials
        .filter(cm => cm.material && cm.thickness)
        .map(cm => `${resolveProperty(cm.material, "material")} ${cm.thickness}µ`);
      if (cmParts.length > 0) parts.push(`+ ${cmParts.join(', ')}`);
    }
    return parts.join(' ');
  };

  const formatArticleWithDimensions = (item) => {
    let name = item.article_name || '';
    const w = item.width;
    const l = item.length;
    if (w && l) {
      name += ` (${w} x ${l} mm`;
      if (item.flap) name += ` | Header: ${item.flap}`;
      name += ')';
    }
    return name;
  };

  const getApprovedQuantity = (item) => {
    return item.selected_quantity || item.quantity || 0;
  };

  const getApprovedPrice = (item) => {
    const qty = getApprovedQuantity(item);
    // 1. Der VK der gewählten Preiszeile – dieselbe Zeile wie AB und Rechnung
    //    (`utils/preiszeilen.gewaehlteZeile`, seit 2026-11-27). Ohne VK kein
    //    Preis aus der Zeile: bis dahin stand hier ersatzweise der **EK**.
    if (item.variants?.length > 0) {
      const zeile = gewaehlteZeile(item);
      if (zeile?.selected_vk_per_1000 != null) return parseFloat(zeile.selected_vk_per_1000);
    }
    // 2. Check staffed_prices
    if (item.staffed_prices?.length > 0) {
      const match = item.staffed_prices.find(sp => sp.quantity === qty);
      if (match?.price_per_1000 != null) return match.price_per_1000;
    }
    // 3. Fallback to item-level price
    return item.price_per_1000 || 0;
  };

  const loadOrPrefill = async () => {
    setLoading(true);
    try {
      // Try to load existing running sheet
      const res = await apiClient.get(`/running-sheets/by-quote/${quoteId}`);
      const sheet = res.data;
      setExistingSheetId(sheet.id);

      // Fetch customer data to fill empty fields
      let customerData = null;
      try {
        const cRes = await apiClient.get(`/customers/${quote.customer_id}`);
        customerData = cRes.data;
      } catch (e) { console.error('Kundendaten fuer den Laufzettel nicht geladen:', e); }

      const paymentTermsMap = {'net_30':'30 Tage netto','net_60':'60 Tage netto','net_14':'14 Tage netto','net_7':'7 Tage netto','immediate':'Sofort','prepayment':'Vorkasse','prepaid':'Vorkasse','cod':'Nachnahme'};

      // Pre-load product-template schemas so that template_values can be rendered in `info`
      const approvedItems = (quote.items || []).filter(item => item.approved !== false);
      const schemas = {};
      const wanted = new Set();
      approvedItems.forEach(it => {
        if (it.template_id) wanted.add(`${it.template_id}:${it.template_version || 'latest'}`);
      });
      await Promise.all(Array.from(wanted).map(async (key) => {
        const [tid, ver] = key.split(':');
        try {
          const url = ver === 'latest'
            ? `/product-templates/${tid}`
            : `/product-templates/${tid}/versions/${ver}`;
          const r = await apiClient.get(url);
          schemas[key] = r.data;
        } catch { /* template deleted – render raw keys */ }
      }));

      const sheetArticles = (sheet.articles || []).length > 0
        ? sheet.articles.map(a => ({
            article_name: a.article_name || '', material: a.material || '',
            info: a.info || '', quantity: a.quantity || 0, price: a.price || 0
          }))
        : approvedItems.map(item => ({
            article_name: formatArticleWithDimensions(item),
            material: formatItemMaterial(item),
            info: formatTemplateValuesForInfo(item, schemas),
            quantity: getApprovedQuantity(item),
            price: getApprovedPrice(item)
          }));

      const custAddr = lieferanschrift(customerData);
      const custCountry = lieferland(customerData);
      const custContact = customerData?.contacts?.[0] ? `${customerData.contacts[0].first_name} ${customerData.contacts[0].last_name}` : '';
      // 'neutrale Etiketten' gehört jetzt ins Kennzeichen, nicht mehr in den
      // Freitext — sonst stünde dieselbe Aussage zweimal im Laufzettel und
      // zweimal auf dem Ausdruck (CLAUDE.md §5.13).
      const custLabelParts = [];
      if (customerData?.frei_haus) custLabelParts.push('Frei Haus');
      const custLabels = custLabelParts.join(', ');

      const palletTypeMap = { euro_pallet: 'Europalette', disposable_pallet: 'Einwegpalette' };
      const custPalletLabel = palletTypeMap[customerData?.pallet_type] || '';

      setRunningSheetForm({
        customer_name: sheet.customer_name || quote.customer_name || '',
        country: sheet.country || custCountry,
        contact_person: sheet.contact_person || custContact,
        customer_number: sheet.customer_number || customerData?.customer_number || '',
        // Vorbelegung aus dem Angebot, nur in ein leeres Feld (CLAUDE.md §5.13).
        customer_reference: sheet.customer_reference || quote.customer_reference || '',
        articles: sheetArticles,
        print_approval: sheet.print_approval || '',
        delivery_address: sheet.delivery_address || custAddr,
        delivery_country: sheet.delivery_country || custCountry,
        // `??` und nicht `||`: ein am Laufzettel bewusst **abgewähltes**
        // Kennzeichen (`false`) darf der Kunde nicht wieder anhaken.
        neutral_labels: sheet.neutral_labels ?? !!customerData?.neutral_labels,
        labels: sheet.labels || custLabels,
        // Hebebühne aus dem Kundenstamm — das Lager muss wissen, ob der
        // Kunde eine hat, bevor der LKW dort steht.
        shipping_conditions: sheet.shipping_conditions || versandhinweis(customerData),
        sample_enol: sheet.sample_enol || '',
        delivery_terms: sheet.delivery_terms || custPalletLabel,
        price: sheet.price || quote.total_amount || '',
        // Anlieferzeiten des Kunden ("Mo-Fr 8:00-16:00") — das Lager
        // braucht sie beim Verschicken (CLAUDE.md §5.13).
        delivery_time: sheet.delivery_time || customerData?.delivery_times || '',
        calendar_week_request: sheet.calendar_week_request || '',
        order_confirmation_email: sheet.order_confirmation_email || customerData?.email_order_confirmation || '',
        invoice_email: sheet.invoice_email || customerData?.email_invoices || '',
        payment_terms: sheet.payment_terms || (paymentTermsMap[customerData?.payment_terms] || customerData?.payment_terms || ''),
        max_pallet_height: sheet.max_pallet_height || customerData?.max_pallet_height || '',
        miscellaneous: sheet.miscellaneous || ''
      });
    } catch {
      // No existing sheet — prefill from quote
      setExistingSheetId(null);
      await prefillFromQuote();
    }
    setLoading(false);
  };

  const prefillFromQuote = async () => {
    const approvedItems = (quote.items || []).filter(item => item.approved !== false);
    try {
      const customer = await apiClient.get(`/customers/${quote.customer_id}`);
      const customerData = customer.data;
      const labelParts = [];
      if (customerData.frei_haus) labelParts.push('Frei Haus');

      const palletTypeMap = { euro_pallet: 'Europalette', disposable_pallet: 'Einwegpalette' };
      const palletLabel = palletTypeMap[customerData.pallet_type] || '';

      setRunningSheetForm({
        customer_name: quote.customer_name,
        country: customerData.billing_address?.country || 'Deutschland',
        contact_person: customerData.contacts?.[0] ? `${customerData.contacts[0].first_name} ${customerData.contacts[0].last_name}` : '',
        customer_number: customerData.customer_number || '',
        customer_reference: quote.customer_reference || '',
        articles: approvedItems.map(item => ({
          article_name: formatArticleWithDimensions(item),
          material: formatItemMaterial(item),
          info: '',
          quantity: getApprovedQuantity(item),
          price: getApprovedPrice(item)
        })),
        print_approval: '',
        delivery_address: lieferanschrift(customerData),
        delivery_country: lieferland(customerData),
        neutral_labels: !!customerData.neutral_labels,
        labels: labelParts.join(', '),
        shipping_conditions: versandhinweis(customerData),
        sample_enol: '',
        delivery_terms: palletLabel,
        price: quote.total_amount,
        delivery_time: customerData.delivery_times || '',
        calendar_week_request: '',
        order_confirmation_email: customerData.email_order_confirmation || '',
        invoice_email: customerData.email_invoices || '',
        payment_terms: ({'net_30':'30 Tage netto','net_60':'60 Tage netto','net_14':'14 Tage netto','net_7':'7 Tage netto','immediate':'Sofort','prepayment':'Vorkasse','prepaid':'Vorkasse','cod':'Nachnahme'}[customerData.payment_terms] || customerData.payment_terms || ''),
        max_pallet_height: customerData.max_pallet_height || '',
        miscellaneous: ''
      });
    } catch {
      setRunningSheetForm(prev => ({
        ...prev,
        customer_name: quote.customer_name,
        articles: approvedItems.map(item => ({
          article_name: formatArticleWithDimensions(item),
          material: formatItemMaterial(item),
          info: '',
          quantity: getApprovedQuantity(item),
          price: getApprovedPrice(item)
        })),
        price: quote.total_amount
      }));
    }
  };

  const saveRunningSheet = async () => {
    try {
      const formData = {
        quote_id: quoteId,
        ...runningSheetForm,
        price: runningSheetForm.price ? parseFloat(runningSheetForm.price) : null,
        calendar_week_request: runningSheetForm.calendar_week_request ? parseInt(runningSheetForm.calendar_week_request) : null,
        max_pallet_height: runningSheetForm.max_pallet_height ? parseFloat(runningSheetForm.max_pallet_height) : null,
        articles: runningSheetForm.articles.map(a => ({
          ...a,
          quantity: parseInt(a.quantity) || 0,
          price: parseFloat(a.price) || 0
        }))
      };
      if (existingSheetId) {
        await apiClient.put(`/running-sheets/${existingSheetId}`, formData);
        toast({ title: "Erfolg", description: "Laufzettel aktualisiert" });
      } else {
        await apiClient.post('/running-sheets', formData);
        toast({ title: "Erfolg", description: "Laufzettel erstellt" });
      }
      onClose();
      onDataRefresh();
    } catch (error) {
      toast({ title: "Fehler", description: error.response?.data?.detail || "Laufzettel konnte nicht gespeichert werden", variant: "destructive" });
    }
  };

  if (!show) return null;

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal" style={{maxWidth: '98vw', width: '1600px'}} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header border-b py-3">
          <h3 className="modal-title text-xl font-bold">
            Laufzettel - {quote.quote_number}
            {existingSheetId && <span className="ml-2 text-sm font-normal text-green-600 bg-green-50 px-2 py-0.5 rounded-full">Gespeichert</span>}
          </h3>
        </div>
        {loading ? (
          <div className="flex items-center justify-center py-20">
            <Loader2 className="h-6 w-6 animate-spin text-gray-400 mr-2" />
            <span className="text-gray-500">Laufzettel wird geladen...</span>
          </div>
        ) : (
        <div className="modal-body p-5" style={{maxHeight: 'calc(100vh - 160px)', overflowY: 'auto'}}>
          <div className="grid grid-cols-3 max-md:grid-cols-1 gap-4 text-sm">
            {/* Spalte 1: Kunde */}
            <div className="border rounded-lg p-4 bg-gray-50">
              <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Kunde</h4>
              <div className="space-y-2">
                {[
                  ['Kundenname', 'customer_name'],
                  ['Land', 'country'],
                  ['Kontakt', 'contact_person'],
                  ['Kunden-Nr.', 'customer_number'],
                  ['Referenz', 'customer_reference']
                ].map(([label, key]) => (
                  <div key={key} className="flex items-center gap-3">
                    <label className="w-28 text-sm text-gray-600 font-medium">{label}:</label>
                    <Input className="h-9 text-sm flex-1" value={runningSheetForm[key]} onChange={(e) => setRunningSheetForm({...runningSheetForm, [key]: e.target.value})} />
                  </div>
                ))}
              </div>
            </div>

            {/* Spalte 2: Versand & Lager */}
            <div className="border rounded-lg p-4 bg-gray-50">
              <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Versand & Lager</h4>
              <div className="space-y-2">
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Lieferadresse:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.delivery_address} onChange={(e) => setRunningSheetForm({...runningSheetForm, delivery_address: e.target.value})} />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Land:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.delivery_country} onChange={(e) => setRunningSheetForm({...runningSheetForm, delivery_country: e.target.value})} />
                </div>
                {/* Neutrale Etiketten als **Kennzeichen**, nicht als Text:
                    nur so lässt sich daraus ein Hinweis in der Sprache des
                    Lieferanten erzeugen (CLAUDE.md §5.13). Das Textfeld
                    darunter bleibt für alles, was kein Kennzeichen ist. */}
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Etiketten:</label>
                  <label className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                    <input
                      type="checkbox"
                      className="h-4 w-4"
                      checked={!!runningSheetForm.neutral_labels}
                      onChange={(e) => setRunningSheetForm({ ...runningSheetForm, neutral_labels: e.target.checked })}
                      data-testid="running-sheet-neutral-labels"
                    />
                    neutrale Etiketten
                  </label>
                  <span className="text-xs text-gray-500">
                    steht damit auf der Bestellung in der Sprache des Lieferanten
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Sonstiges:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.labels} onChange={(e) => setRunningSheetForm({...runningSheetForm, labels: e.target.value})} placeholder="z.B. Frei Haus" data-testid="running-sheet-labels" />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Versand:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.shipping_conditions} onChange={(e) => setRunningSheetForm({...runningSheetForm, shipping_conditions: e.target.value})} />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Lieferbed.:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.delivery_terms} onChange={(e) => setRunningSheetForm({...runningSheetForm, delivery_terms: e.target.value})} placeholder="z.B. Europalette, Frei Haus" data-testid="running-sheet-delivery-terms" />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Anlieferzeiten:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.delivery_time} onChange={(e) => setRunningSheetForm({...runningSheetForm, delivery_time: e.target.value})} />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">KW-Wunsch:</label>
                  <Input type="number" min="1" max="53" className="h-9 text-sm flex-1" value={runningSheetForm.calendar_week_request} onChange={(e) => setRunningSheetForm({...runningSheetForm, calendar_week_request: e.target.value ? parseInt(e.target.value) || '' : ''})} placeholder="z.B. 12" />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Muster ENOL:</label>
                  <Input className="h-9 text-sm flex-1" value={runningSheetForm.sample_enol} onChange={(e) => setRunningSheetForm({...runningSheetForm, sample_enol: e.target.value})} />
                </div>
                <div className="flex items-center gap-3">
                  <label className="w-28 text-sm text-gray-600 font-medium">Max. Pal.-Höhe:</label>
                  <div className="flex items-center gap-1 flex-1">
                    <Input className="h-9 text-sm" type="number" step="0.1" value={runningSheetForm.max_pallet_height} onChange={(e) => setRunningSheetForm({...runningSheetForm, max_pallet_height: e.target.value})} placeholder="z.B. 120" data-testid="running-sheet-max-pallet-height" />
                    <span className="text-xs text-gray-400 whitespace-nowrap">cm</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Spalte 3: Druckfreigabe, Faktura, Zahlung */}
            <div className="space-y-3">
              <div className="border rounded-lg p-4 bg-orange-50">
                <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Druck</h4>
                <div className="space-y-2">
                  <div className="flex items-center gap-3">
                    <label className="w-28 text-sm text-gray-600 font-medium">Druckfreigabe:</label>
                    <Input className="h-9 text-sm flex-1" value={runningSheetForm.print_approval} onChange={(e) => setRunningSheetForm({...runningSheetForm, print_approval: e.target.value})} />
                  </div>
                </div>
              </div>
              <div className="border rounded-lg p-4 bg-blue-50">
                <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Faktura</h4>
                <div className="space-y-2">
                  <div className="flex items-center gap-3">
                    <label className="w-28 text-sm text-gray-600 font-medium">AB per Mail:</label>
                    <Input className="h-9 text-sm flex-1" value={runningSheetForm.order_confirmation_email} onChange={(e) => setRunningSheetForm({...runningSheetForm, order_confirmation_email: e.target.value})} />
                  </div>
                  <div className="flex items-center gap-3">
                    <label className="w-28 text-sm text-gray-600 font-medium">RG per Mail:</label>
                    <Input className="h-9 text-sm flex-1" value={runningSheetForm.invoice_email} onChange={(e) => setRunningSheetForm({...runningSheetForm, invoice_email: e.target.value})} />
                  </div>
                </div>
              </div>
              <div className="border rounded-lg p-4 bg-green-50">
                <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Zahlungsbedingungen</h4>
                <textarea className="form-input w-full text-sm h-16" value={runningSheetForm.payment_terms} onChange={(e) => setRunningSheetForm({...runningSheetForm, payment_terms: e.target.value})} placeholder="Zahlungsbedingungen..." />
              </div>
            </div>
          </div>

          {/* Produkt Tabelle */}
          <div className="border rounded-lg p-4 mt-4">
            <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Produkte</h4>
            <div className="overflow-x-auto">
              <table className="w-full text-sm max-md:min-w-[44rem]">
                <thead>
                  <tr className="text-gray-600 border-b-2">
                    <th className="text-left py-2 px-2 font-semibold">Produktname / Format</th>
                    <th className="text-left py-2 px-2 font-semibold">Material</th>
                    <th className="text-left py-2 px-2 font-semibold">Info</th>
                    <th className="text-right py-2 px-2 font-semibold w-32">Menge</th>
                    <th className="text-right py-2 px-2 font-semibold w-32">Preis/1000 €</th>
                  </tr>
                </thead>
                <tbody>
                  {runningSheetForm.articles.map((article, i) => (
                    <tr key={i} className="border-b">
                      <td className="py-2 px-2">
                        <Input className="h-9 text-sm" value={article.article_name} onChange={(e) => {
                          const articles = [...runningSheetForm.articles];
                          articles[i] = {...articles[i], article_name: e.target.value};
                          setRunningSheetForm({...runningSheetForm, articles});
                        }} />
                      </td>
                      <td className="py-2 px-2">
                        <Input className="h-9 text-sm" value={article.material} onChange={(e) => {
                          const articles = [...runningSheetForm.articles];
                          articles[i] = {...articles[i], material: e.target.value};
                          setRunningSheetForm({...runningSheetForm, articles});
                        }} />
                      </td>
                      <td className="py-2 px-2">
                        <Input className="h-9 text-sm" value={article.info} onChange={(e) => {
                          const articles = [...runningSheetForm.articles];
                          articles[i] = {...articles[i], info: e.target.value};
                          setRunningSheetForm({...runningSheetForm, articles});
                        }} placeholder="Info eingeben..." />
                      </td>
                      <td className="py-2 px-2">
                        <Input className="h-9 text-sm text-right" type="number" value={article.quantity} onChange={(e) => {
                          const articles = [...runningSheetForm.articles];
                          articles[i] = {...articles[i], quantity: parseInt(e.target.value) || 0};
                          setRunningSheetForm({...runningSheetForm, articles});
                        }} />
                      </td>
                      <td className="py-2 px-2">
                        <Input className="h-9 text-sm text-right" type="number" step="0.01" value={article.price} onChange={(e) => {
                          const articles = [...runningSheetForm.articles];
                          articles[i] = {...articles[i], price: parseFloat(e.target.value) || 0};
                          setRunningSheetForm({...runningSheetForm, articles});
                        }} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Sonstiges */}
          <div className="border rounded-lg p-4 mt-4 bg-yellow-50">
            <h4 className="font-bold text-sm text-gray-700 uppercase mb-3 border-b pb-2">Sonstiges</h4>
            <textarea className="form-input w-full text-sm h-16" value={runningSheetForm.miscellaneous} onChange={(e) => setRunningSheetForm({...runningSheetForm, miscellaneous: e.target.value})} placeholder="Weitere Anmerkungen..." />
          </div>
        </div>
        )}
        <div className="modal-footer border-t py-3">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={saveRunningSheet} data-testid="save-running-sheet-btn">
            {existingSheetId ? 'Laufzettel aktualisieren' : 'Laufzettel erstellen'}
          </Button>
        </div>
      </div>
    </div>
  );
};

export default RunningSheetModal;
