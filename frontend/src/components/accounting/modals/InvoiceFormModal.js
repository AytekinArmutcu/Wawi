import React from 'react';
import { Plus, Trash2, FileText } from 'lucide-react';
import { kundenName, ladeKunde, waehlbareKunden } from '../../../utils/kundenAuswahl';
import { ladefehler } from '../../../utils/ladefehler';

const EMPTY_ITEM = {
  article_id: '', article_name: '', article_number: '', description: '',
  quantity: 0, price_per_1000: 0, total_price: 0, tax_rate: 19.0,
  cliche_costs: 0,
};

const paymentTermsOptions = [
  { value: 'immediate', label: 'Sofort fällig' },
  { value: 'net_7', label: 'Netto 7 Tage' },
  { value: 'net_14', label: 'Netto 14 Tage' },
  { value: 'net_30', label: 'Netto 30 Tage' },
  { value: 'net_60', label: 'Netto 60 Tage' },
  // Vorkasse: fällig mit dem Rechnungsdatum, kein Skonto (Server, CLAUDE.md 5.6b)
  { value: 'prepayment', label: 'Vorkasse' },
];

const calculateItemTotal = (item) => {
  const qty = parseFloat(item.quantity) || 0;
  const p1000 = parseFloat(item.price_per_1000) || 0;
  const netAmount = item.total_price || ((qty / 1000) * p1000);
  const taxAmount = netAmount * ((item.tax_rate || 19) / 100);
  return { netAmount, taxAmount, grossAmount: netAmount + taxAmount };
};

const calculateInvoiceTotal = (items) => {
  let netTotal = 0, taxTotal = 0;
  items.forEach(item => {
    const { netAmount, taxAmount } = calculateItemTotal(item);
    netTotal += netAmount;
    taxTotal += taxAmount;
  });
  return { netTotal, taxTotal, grossTotal: netTotal + taxTotal };
};

// `customers` ist die schlanke Kundenauswahl (`GET /customers/lookup`, seit
// 2026-11-24). USt-ID und Steuernummer stehen dort nicht; sie kommen aus dem
// vollen Satz des gewählten Kunden (`ladeKunde`).
const InvoiceFormModal = ({ formData, setFormData, editingInvoice, onSubmit, onClose, customers, apiClient, toast }) => {
  const kundeGewaehlt = async (customerId) => {
    setFormData((vorher) => ({ ...vorher, customer_id: customerId }));
    const kunde = await ladeKunde(apiClient, customerId)
      .catch(ladefehler(toast, 'Kunde', null));
    if (!kunde) return;
    // Nur, solange der Kunde noch gewählt ist – ein schneller zweiter Wechsel
    // soll nicht die USt-ID des ersten bekommen.
    setFormData((vorher) => (vorher.customer_id !== customerId ? vorher
      : { ...vorher, customer_vat_id: kunde.vat_id || kunde.tax_number || '' }));
  };

  const addItem = () => setFormData({ ...formData, items: [...formData.items, { ...EMPTY_ITEM }] });
  const removeItem = (idx) => { if (formData.items.length > 1) setFormData({ ...formData, items: formData.items.filter((_, i) => i !== idx) }); };
  const updateItem = (index, field, value) => {
    const newItems = [...formData.items];
    newItems[index] = { ...newItems[index], [field]: value };
    if (field === 'quantity' || field === 'price_per_1000') {
      const qty = parseFloat(newItems[index].quantity) || 0;
      const p1000 = parseFloat(newItems[index].price_per_1000) || 0;
      newItems[index].total_price = parseFloat(((qty / 1000) * p1000).toFixed(2));
    }
    // Der Hinweis des Servers gilt nur, solange der Preis fehlt.
    if (field === 'price_per_1000' || field === 'total_price') {
      newItems[index].price_missing = !(parseFloat(newItems[index].price_per_1000) || 0)
        && !(parseFloat(newItems[index].total_price) || 0);
    }
    setFormData({ ...formData, items: newItems });
  };

  return (
    <div className="modal-overlay" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="modal" style={{ maxWidth: '1000px', maxHeight: '90vh', overflow: 'auto' }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">{editingInvoice ? 'Rechnung bearbeiten' : 'Neue Rechnung'}</h3>
        </div>
        <form onSubmit={onSubmit}>
          <div className="modal-body space-y-4">
            {/* Kunde + Zahlungsbedingungen */}
            <div className="grid grid-cols-2 max-md:grid-cols-1 gap-4">
              <div className="form-group">
                <label className="form-label">Kunde *</label>
                <select className="form-input" value={formData.customer_id} required
                  onChange={(e) => kundeGewaehlt(e.target.value)}>
                  <option value="">Auswählen...</option>
                  {waehlbareKunden(customers, formData.customer_id).map(c => <option key={c.id} value={c.id}>{kundenName(c)}</option>)}
                </select>
              </div>
              <div className="form-group">
                <label className="form-label">Zahlungsbedingungen</label>
                <select className="form-input" value={formData.payment_terms} onChange={(e) => setFormData({ ...formData, payment_terms: e.target.value })}>
                  {paymentTermsOptions.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </div>
            </div>

            {/* Metadaten */}
            <div className="grid grid-cols-3 max-md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <div className="form-group"><label className="form-label text-xs">Lieferschein-Nr.</label><input type="text" className="form-input" value={formData.delivery_note_number} onChange={(e) => setFormData({ ...formData, delivery_note_number: e.target.value })} /></div>
                <div className="form-group"><label className="form-label text-xs">Referenz</label><input type="text" className="form-input" value={formData.internal_reference} onChange={(e) => setFormData({ ...formData, internal_reference: e.target.value })} /></div>
              </div>
              <div className="space-y-2">
                <div className="form-group"><label className="form-label text-xs">Bestellt von</label><input type="text" className="form-input" value={formData.ordered_by} onChange={(e) => setFormData({ ...formData, ordered_by: e.target.value })} /></div>
                <div className="form-group"><label className="form-label text-xs">Bestellt am</label><input type="date" className="form-input" value={formData.ordered_date} onChange={(e) => setFormData({ ...formData, ordered_date: e.target.value })} /></div>
              </div>
              <div className="space-y-2">
                <div className="form-group"><label className="form-label text-xs">Kunden USt-Nr.</label><input type="text" className="form-input" value={formData.customer_vat_id} onChange={(e) => setFormData({ ...formData, customer_vat_id: e.target.value })} /></div>
                <div className="form-group"><label className="form-label text-xs">Foliengewicht</label><input type="text" className="form-input" placeholder="z.B. 156,037 kg" value={formData.foil_weight} onChange={(e) => setFormData({ ...formData, foil_weight: e.target.value })} /></div>
              </div>
            </div>

            {/* Lieferung + Zahlungsart */}
            <div className="grid grid-cols-2 gap-4">
              <div className="form-group"><label className="form-label text-xs">Lieferung</label><input type="text" className="form-input" placeholder="z.B. Frei Haus" value={formData.delivery_terms} onChange={(e) => setFormData({ ...formData, delivery_terms: e.target.value })} /></div>
              <div className="form-group"><label className="form-label text-xs">Zahlungsart (Freitext)</label><input type="text" className="form-input" placeholder="z.B. 14 Tage 2,0% Skonto, 30 Tage netto" value={formData.payment_method_text} onChange={(e) => setFormData({ ...formData, payment_method_text: e.target.value })} /></div>
            </div>

            {/* Lieferadresse */}
            <div className="grid grid-cols-4 max-md:grid-cols-2 gap-3">
              <div className="form-group"><label className="form-label text-xs">Lieferung an (Name)</label><input type="text" className="form-input" value={formData.delivery_address_name} onChange={(e) => setFormData({ ...formData, delivery_address_name: e.target.value })} /></div>
              <div className="form-group"><label className="form-label text-xs">Straße</label><input type="text" className="form-input" value={formData.delivery_address_street} onChange={(e) => setFormData({ ...formData, delivery_address_street: e.target.value })} /></div>
              <div className="form-group"><label className="form-label text-xs">PLZ / Ort</label><input type="text" className="form-input" value={formData.delivery_address_city} onChange={(e) => setFormData({ ...formData, delivery_address_city: e.target.value })} /></div>
              <div className="form-group"><label className="form-label text-xs">Land</label><input type="text" className="form-input" value={formData.delivery_address_country} onChange={(e) => setFormData({ ...formData, delivery_address_country: e.target.value })} /></div>
            </div>

            {/* Invoice Items */}
            <div className="form-group">
              <div className="flex justify-between items-center mb-3">
                <label className="form-label font-semibold">Rechnungspositionen</label>
                <button type="button" onClick={addItem} className="btn btn-sm btn-secondary"><Plus className="h-3 w-3" /> Position</button>
              </div>
              <div className="space-y-3">
                {formData.items.map((item, index) => {
                  const totals = calculateItemTotal(item);
                  return (
                    <div key={index} className="border border-gray-200 rounded-md p-3" style={{ borderLeft: '3px solid #86154B' }}>
                      <div className="flex justify-between items-center mb-2">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold" style={{ color: '#86154B' }}>Pos. {index + 1}</span>
                          {/* Der Vorgang gab zu dieser Position keinen Preis her.
                              Sichtbar, weil eine gebuchte Rechnung nicht mehr
                              änderbar ist (CLAUDE.md §5.6a). */}
                          {item.price_missing && (
                            <span className="text-xs px-1.5 py-0.5 rounded bg-red-100 text-red-700" data-testid={`item-price-missing-${index}`}>
                              Preis fehlt
                            </span>
                          )}
                          {/* Klischeekosten sind Teil des Nettobetrags und stehen
                              auf dem Beleg als eigene Zeile. Hier nur zur Ansicht:
                              der Faktor der Farbanzahl kommt vom Server. */}
                          {!!item.cliche_costs && (
                            <span className="text-xs text-gray-500">
                              zzgl. Klischee {parseFloat(item.cliche_costs).toFixed(2)} EUR pro Farbe
                            </span>
                          )}
                        </div>
                        {formData.items.length > 1 && <button type="button" onClick={() => removeItem(index)} className="text-red-500 hover:text-red-700"><Trash2 className="h-3 w-3" /></button>}
                      </div>
                      <div className="grid grid-cols-3 gap-2 mb-2">
                        <div><label className="text-xs text-gray-500">Art.-Nr.</label><input type="text" className="form-input text-sm" value={item.article_number} onChange={(e) => updateItem(index, 'article_number', e.target.value)} data-testid={`item-article-number-${index}`} /></div>
                        <div className="col-span-2"><label className="text-xs text-gray-500">Artikelbezeichnung</label><input type="text" className="form-input text-sm" value={item.article_name} onChange={(e) => updateItem(index, 'article_name', e.target.value)} required data-testid={`item-article-name-${index}`} /></div>
                      </div>
                      <div className="grid grid-cols-5 max-md:grid-cols-2 gap-2 mb-2">
                        <div><label className="text-xs text-gray-500">Menge (Stk.)</label><input type="number" className="form-input text-sm" step="1" value={item.quantity} onChange={(e) => updateItem(index, 'quantity', parseFloat(e.target.value) || 0)} required /></div>
                        <div><label className="text-xs text-gray-500">Preis/1.000</label><input type="number" className="form-input text-sm" step="0.01" value={item.price_per_1000} onChange={(e) => updateItem(index, 'price_per_1000', parseFloat(e.target.value) || 0)} required /></div>
                        <div><label className="text-xs text-gray-500">Gesamtpreis</label><input type="number" className="form-input text-sm bg-gray-50" step="0.01" value={item.total_price} onChange={(e) => updateItem(index, 'total_price', parseFloat(e.target.value) || 0)} /></div>
                        <div><label className="text-xs text-gray-500">MwSt.</label>
                          <select className="form-input text-sm" value={item.tax_rate} onChange={(e) => updateItem(index, 'tax_rate', parseFloat(e.target.value))}>
                            <option value="0">0%</option><option value="7">7%</option><option value="19">19%</option>
                          </select>
                        </div>
                        <div className="flex items-end justify-end max-md:col-span-2"><span className="text-sm font-bold" style={{ color: '#86154B' }}>Brutto: {totals.grossAmount.toFixed(2)} EUR</span></div>
                      </div>
                      <div className="form-group">
                        <label className="text-xs text-gray-500">Artikelbeschreibung</label>
                        <textarea className="form-input text-sm" rows="4" placeholder="Artikelbeschreibung (wird automatisch befüllt)" value={item.description} onChange={(e) => updateItem(index, 'description', e.target.value)} />
                      </div>
                    </div>
                  );
                })}
              </div>
              {/* Fracht: ein Belegfeld, keine Position. Sie wird berechnet und
                  erscheint auf PDF und ZUGFeRD-XML als eigene Zeile
                  (CLAUDE.md §5.6b). Bei gemischten Steuersätzen teilt der Server
                  sie im Verhältnis der Nettobeträge auf. */}
              <div className="mt-3 grid grid-cols-3 gap-2 items-end">
                <div>
                  <label className="text-xs text-gray-500">Frachtkosten (netto)</label>
                  <input
                    type="number" step="0.01" className="form-input text-sm"
                    value={formData.transport_costs ?? ''}
                    onChange={(e) => setFormData({ ...formData, transport_costs: e.target.value })}
                    data-testid="invoice-transport-costs"
                  />
                </div>
                <div className="col-span-2">
                  <label className="text-xs text-gray-500">Spediteur</label>
                  <input
                    type="text" className="form-input text-sm"
                    value={formData.transport_provider || ''}
                    onChange={(e) => setFormData({ ...formData, transport_provider: e.target.value })}
                  />
                </div>
              </div>
              {/* Fracht nur auf der ersten Rechnung des Auftrags (CLAUDE.md
                  §5.6b): die Vorbelegung schlägt dann 0 vor und nennt die
                  Rechnung, damit niemand sie für vergessen hält. */}
              {formData.fracht_bereits_berechnet && (
                <p className="mt-1 text-xs text-amber-700" data-testid="invoice-fracht-bereits-berechnet">
                  Fracht wurde bereits auf {formData.fracht_bereits_berechnet.invoice_number || 'einer anderen Rechnung'} berechnet
                  {formData.fracht_bereits_berechnet.betrag != null
                    ? ` (${Number(formData.fracht_bereits_berechnet.betrag).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} €)`
                    : ''}.
                </p>
              )}

              <div className="mt-4 p-4 bg-gray-50 rounded-md">
                {(() => { const t = calculateInvoiceTotal(formData.items); return (
                  <div className="text-right">
                    <div className="text-sm text-gray-600">Nettobetrag: {t.netTotal.toFixed(2)} EUR</div>
                    <div className="text-sm text-gray-600">zzgl. MwSt.: {t.taxTotal.toFixed(2)} EUR</div>
                    <div className="text-lg font-bold" style={{ color: '#86154B' }}>Endbetrag: {t.grossTotal.toFixed(2)} EUR</div>
                  </div>
                ); })()}
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">Notizen</label>
              <textarea className="form-input" rows="2" value={formData.notes} onChange={(e) => setFormData({ ...formData, notes: e.target.value })} />
            </div>
          </div>
          <div className="modal-footer">
            <button type="button" onClick={onClose} className="btn btn-secondary">Abbrechen</button>
            <button type="submit" className="btn btn-primary">{editingInvoice ? 'Aktualisieren' : 'Erstellen'}</button>
          </div>
        </form>
      </div>
    </div>
  );
};

export { EMPTY_ITEM, paymentTermsOptions, calculateItemTotal, calculateInvoiceTotal };
export default InvoiceFormModal;
