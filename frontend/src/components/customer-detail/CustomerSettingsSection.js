import React, { useState, useEffect } from 'react';
import { useToast } from '../../hooks/use-toast';
import { ladefehler } from '../../utils/ladefehler';
import { Input } from '../ui/input';

const PAYMENT_TERMS = [
  { value: 'immediate', label: 'Sofort' },
  { value: 'net_7', label: '7 Tage' },
  { value: 'net_14', label: '14 Tage' },
  { value: 'net_30', label: '30 Tage' },
  { value: 'net_60', label: '60 Tage' },
  { value: 'prepayment', label: 'Vorkasse' }
];

const PAYMENT_METHODS = [
  { value: 'bank_transfer', label: 'Überweisung' },
  { value: 'direct_debit', label: 'Lastschrift' },
  { value: 'credit_card', label: 'Kreditkarte' },
  { value: 'cash', label: 'Bar' },
  { value: 'paypal', label: 'PayPal' },
  { value: 'check', label: 'Scheck' }
];

const LANGUAGES = [
  { value: 'de', label: 'Deutsch' },
  { value: 'en', label: 'Englisch' },
  { value: 'tr', label: 'Türkisch' }
];

const PALLET_TYPES = [
  { value: 'euro_pallet', label: 'Europalette' },
  { value: 'disposable_pallet', label: 'Einwegpalette' },
  { value: 'both', label: 'Beide' }
];

const lookupLabel = (options, value) => options.find(o => o.value === value)?.label || '-';

const CheckboxField = ({ editing, checked, onChange, label, customer, field }) => (
  <div className="flex items-center space-x-2">
    {editing ? (
      <input type="checkbox" checked={checked || false} onChange={onChange} className="h-4 w-4 rounded border-gray-300" />
    ) : (
      <div className={`h-4 w-4 rounded border ${customer[field] ? 'bg-[#86154B] border-[#86154B]' : 'border-gray-300'}`}>
        {customer[field] && (
          <svg className="h-4 w-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
          </svg>
        )}
      </div>
    )}
    <label className="text-sm font-medium text-gray-700">{label}</label>
  </div>
);

const CustomerSettingsSection = ({ editing, editForm, setEditForm, customer, apiClient }) => {
  const [partners, setPartners] = useState([]);
  const { toast } = useToast();

  useEffect(() => {
    if (apiClient) {
      apiClient.get('/commission-partners').then(res => setPartners(res.data || []))
        .catch(ladefehler(toast, 'Handelsvertreter'));
    }
  }, [apiClient, toast]);

  // Gespeichert wird die ID des Handelsvertreters, angezeigt sein Name
  // (AUDIT.md #85, #48). Steht am Kunden etwas, das nicht in der Liste ist -
  // ein geloeschter Vertreter oder ein nicht zugeordneter Altname -, bleibt es
  // als eigener Eintrag waehlbar, statt beim Speichern still zu verschwinden.
  const vertreter = editForm.sales_representative || '';
  const vertreterFremd = vertreter && vertreter !== 'ICH' && !partners.some(p => p.id === vertreter);
  const vertreterName = (vertreter === customer?.sales_representative && customer?.sales_representative_name)
    || vertreter;

  return (
  <div className="mt-8">
    <h3 className="text-lg font-medium mb-4">Erweiterte Informationen</h3>
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      {/* Left Column */}
      <div className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Zahlungsbedingungen</label>
          {editing ? (
            <select value={editForm.payment_terms || 'net_30'} onChange={(e) => setEditForm({ ...editForm, payment_terms: e.target.value })}
              className="w-full border border-gray-300 rounded-md px-3 py-2">
              {PAYMENT_TERMS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <p className="text-gray-900">{lookupLabel(PAYMENT_TERMS, customer.payment_terms)}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Zahlungsart</label>
          {editing ? (
            <select value={editForm.payment_method || 'bank_transfer'} onChange={(e) => setEditForm({ ...editForm, payment_method: e.target.value })}
              className="w-full border border-gray-300 rounded-md px-3 py-2">
              {PAYMENT_METHODS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <p className="text-gray-900">{lookupLabel(PAYMENT_METHODS, customer.payment_method)}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">UmsatzSt.-ID</label>
          {editing ? (
            <Input value={editForm.vat_id || ''} onChange={(e) => setEditForm({ ...editForm, vat_id: e.target.value })} placeholder="DE123456789" />
          ) : (
            <p className="text-gray-900">{customer.vat_id || '-'}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">DATEV-Debitorenkonto</label>
          {editing ? (
            <Input value={editForm.datev_debitor_account || ''}
              onChange={(e) => setEditForm({ ...editForm, datev_debitor_account: e.target.value })}
              placeholder="z. B. 10001" data-testid="datev-debitor-input" />
          ) : (
            <p className="text-gray-900">{customer.datev_debitor_account || '-'}</p>
          )}
          <p className="text-xs text-gray-400 mt-1">Leer lassen — beim DATEV-Export wird eine Nummer vergeben.</p>
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Sprache</label>
          {editing ? (
            <select value={editForm.language || 'de'} onChange={(e) => setEditForm({ ...editForm, language: e.target.value })}
              className="w-full border border-gray-300 rounded-md px-3 py-2">
              {LANGUAGES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <p className="text-gray-900">{lookupLabel(LANGUAGES, customer.language)}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Vertreter</label>
          {editing ? (
            <select
              className="w-full h-10 rounded-md border border-gray-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#86154B] focus:border-transparent"
              value={vertreter}
              onChange={(e) => setEditForm({ ...editForm, sales_representative: e.target.value })}
              data-testid="sales-representative-select"
            >
              <option value="">-- Bitte wählen --</option>
              <option value="ICH">ICH</option>
              {partners.map(p => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
              {vertreterFremd && <option value={vertreter}>{vertreterName}</option>}
            </select>
          ) : (
            <p className="text-gray-900">{customer.sales_representative_name || customer.sales_representative || '-'}</p>
          )}
        </div>

        <CheckboxField editing={editing} checked={editForm.is_vat_free} onChange={(e) => setEditForm({ ...editForm, is_vat_free: e.target.checked })} label="MwSt. Frei" customer={customer} field="is_vat_free" />
      </div>

      {/* Right Column */}
      <div className="space-y-4">
        <h4 className="font-medium text-gray-900">Lieferpräferenzen</h4>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Anlieferzeiten</label>
          {editing ? (
            <Input value={editForm.delivery_times || ''} onChange={(e) => setEditForm({ ...editForm, delivery_times: e.target.value })} placeholder="z.B. Mo-Fr 8:00-16:00" />
          ) : (
            <p className="text-gray-900">{customer.delivery_times || '-'}</p>
          )}
        </div>

        <CheckboxField editing={editing} checked={editForm.has_loading_dock} onChange={(e) => setEditForm({ ...editForm, has_loading_dock: e.target.checked })} label="Mit Hebebühne" customer={customer} field="has_loading_dock" />

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Max. Palettenhöhe (cm)</label>
          {editing ? (
            <Input type="number" value={editForm.max_pallet_height || ''} onChange={(e) => setEditForm({ ...editForm, max_pallet_height: parseFloat(e.target.value) || null })} placeholder="z.B. 180" />
          ) : (
            <p className="text-gray-900">{customer.max_pallet_height ? `${customer.max_pallet_height} cm` : '-'}</p>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">Palettentyp</label>
          {editing ? (
            <select value={editForm.pallet_type || 'euro_pallet'} onChange={(e) => setEditForm({ ...editForm, pallet_type: e.target.value })}
              className="w-full border border-gray-300 rounded-md px-3 py-2">
              {PALLET_TYPES.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          ) : (
            <p className="text-gray-900">{lookupLabel(PALLET_TYPES, customer.pallet_type)}</p>
          )}
        </div>

        <CheckboxField editing={editing} checked={editForm.neutral_labels} onChange={(e) => setEditForm({ ...editForm, neutral_labels: e.target.checked })} label="Neutrale Etiketten" customer={customer} field="neutral_labels" />
      </div>
    </div>

    {/* Notizen */}
    <div className="mt-8">
      <h3 className="text-lg font-medium mb-4">Notizen</h3>
      {editing ? (
        <textarea value={editForm.notes || ''} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
          rows={4} className="w-full border border-gray-300 rounded-md px-3 py-2" placeholder="Interne Notizen zum Kunden..." />
      ) : (
        <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
          <p className="text-gray-900 whitespace-pre-wrap">{customer.notes || 'Keine Notizen'}</p>
        </div>
      )}
    </div>
  </div>
  );
};

export default CustomerSettingsSection;
