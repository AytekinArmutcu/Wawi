import React from 'react';
import { ShieldAlert, Building2, Upload, FileText, FileUp, X } from 'lucide-react';
import { Input } from '../../ui/input';
import { Button } from '../../ui/button';

export const FreightFormModal = ({
  show, onClose, onSave,
  form, setForm, editingId, prefillItemIds,
  companySettings, customerDeliveryAddresses,
  uploadDeliveryNote, setUploadDeliveryNote,
  deliveryNoteFile, setDeliveryNoteFile,
}) => {
  if (!show) return null;

  const set = (patch) => setForm({ ...form, ...patch });

  const handlePackTypeChange = (newType) => {
    const paketCarriers = ['DPD', 'UPS'];
    const paletteCarriers = ['Raben', 'Hellmann', 'PM Logistics', 'Paul Weidlich'];
    const validCarriers = newType === 'paket' ? paketCarriers : paletteCarriers;
    const carrier = validCarriers.includes(form.carrier) ? form.carrier : '';
    set({ pack_type: newType, carrier });
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg w-full max-w-2xl max-h-[85vh] overflow-y-auto">
        <div className="p-4 border-b flex justify-between items-center sticky top-0 bg-white z-10">
          <h3 className="font-semibold">{editingId ? 'Fracht bearbeiten' : 'Fracht anmelden'}</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">x</button>
        </div>
        <div className="p-4 space-y-4">
          {prefillItemIds.length > 0 && (
            <div className="bg-[#86154B]/5 border border-[#86154B]/20 rounded-lg px-3 py-2 text-xs text-[#86154B]">
              <strong>{prefillItemIds.length} Position(en)</strong> aus der Kommissionierung übernommen. Daten sind vorausgefüllt.
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500">Spediteur</label>
              <select className="h-8 w-full border rounded px-2 text-sm" value={form.carrier} onChange={(e) => set({ carrier: e.target.value })} data-testid="freight-carrier">
                <option value="">Bitte wählen...</option>
                {form.pack_type === 'paket' ? (
                  <>
                    <option value="DPD">DPD</option>
                    <option value="UPS">UPS</option>
                  </>
                ) : (
                  <>
                    <option value="Raben">Raben</option>
                    <option value="Hellmann">Hellmann</option>
                    <option value="PM Logistics">PM Logistics</option>
                    <option value="Paul Weidlich">Paul Weidlich</option>
                  </>
                )}
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-500">Abholdatum</label>
              <Input className="h-8 text-sm" type="date" value={form.pickup_date} onChange={(e) => set({ pickup_date: e.target.value })} data-testid="freight-pickup-date" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500">Kunde</label>
              <Input className="h-8 text-sm" value={form.customer_name} onChange={(e) => set({ customer_name: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Bestellnr.</label>
              <Input className="h-8 text-sm" value={form.order_number} onChange={(e) => set({ order_number: e.target.value })} />
            </div>
          </div>
          <div>
            <label className="text-xs text-gray-500">Lieferadresse (Kunde)</label>
            {customerDeliveryAddresses.length > 1 && (
              <select
                className="h-8 w-full border rounded px-2 text-sm mb-1"
                data-testid="delivery-address-select"
                onChange={(e) => {
                  const idx = parseInt(e.target.value, 10);
                  if (idx >= 0 && customerDeliveryAddresses[idx]) {
                    const a = customerDeliveryAddresses[idx];
                    set({ delivery_address: a.street || '', delivery_zip: a.postal_code || '', delivery_city: a.city || '', delivery_country: a.country || 'Deutschland' });
                  }
                }}
              >
                {customerDeliveryAddresses.map((a, i) => (
                  <option key={`${a.postal_code || ''}-${a.city || ''}-${i}`} value={i}>{a.street}, {a.postal_code} {a.city}{a.is_default ? ' (Standard)' : ''}</option>
                ))}
              </select>
            )}
            <Input className="h-8 text-sm" value={form.delivery_address} onChange={(e) => set({ delivery_address: e.target.value })} placeholder="Straße..." />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-xs text-gray-500">PLZ</label>
              <Input className="h-8 text-sm" value={form.delivery_zip} onChange={(e) => set({ delivery_zip: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Ort</label>
              <Input className="h-8 text-sm" value={form.delivery_city} onChange={(e) => set({ delivery_city: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Land</label>
              <Input className="h-8 text-sm" value={form.delivery_country} onChange={(e) => set({ delivery_country: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-500">Packart</label>
              <select className="h-8 w-full border rounded px-2 text-sm" value={form.pack_type} onChange={(e) => handlePackTypeChange(e.target.value)}>
                <option value="palette">Palette</option>
                <option value="paket">Paket</option>
              </select>
            </div>
            <div>
              <label className="text-xs text-gray-500">Gewicht (kg)</label>
              <Input className="h-8 text-sm" type="number" value={form.weight_kg} onChange={(e) => set({ weight_kg: e.target.value })} />
            </div>
          </div>
          {form.pack_type === 'palette' && (
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-xs text-gray-500">Breite (cm)</label>
                <Input className="h-8 text-sm" type="number" value={form.palette_width} onChange={(e) => set({ palette_width: e.target.value })} />
              </div>
              <div>
                <label className="text-xs text-gray-500">Länge (cm)</label>
                <Input className="h-8 text-sm" type="number" value={form.palette_length} onChange={(e) => set({ palette_length: e.target.value })} />
              </div>
              <div>
                <label className="text-xs text-gray-500">Höhe (cm)</label>
                <Input className="h-8 text-sm" type="number" value={form.palette_height} onChange={(e) => set({ palette_height: e.target.value })} />
              </div>
            </div>
          )}
          <div>
            <label className="text-xs text-gray-500">Beschreibung</label>
            <Input className="h-8 text-sm" value={form.content_description} onChange={(e) => set({ content_description: e.target.value })} placeholder="Was wird verschickt..." />
          </div>

          <div className={`border rounded-lg p-3 space-y-2 ${form.anonymize_delivery_note ? 'border-red-300 bg-red-50/50' : 'border-gray-200'}`}>
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={form.anonymize_delivery_note}
                onChange={(e) => set({ anonymize_delivery_note: e.target.checked })}
                className="h-4 w-4 rounded"
                data-testid="freight-anonymize-checkbox"
              />
              <p className="text-xs font-semibold text-gray-600 flex items-center gap-1">
                <ShieldAlert className="h-3.5 w-3.5" /> Lieferschein anonymisieren
              </p>
              {form.anonymize_delivery_note && <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full font-bold">ANONYMISIERT</span>}
            </div>
            {form.anonymize_delivery_note ? (
              <>
                <p className="text-xs text-red-600">Absenderdaten auf dem Lieferschein werden durch folgende Alternativdaten ersetzt:</p>
                <div className="grid grid-cols-2 gap-2">
                  <Input className="h-8 text-sm border-red-200" placeholder="Alternativer Absender" value={form.anonymous_sender_name} onChange={(e) => set({ anonymous_sender_name: e.target.value })} data-testid="freight-anon-sender-name" />
                  <Input className="h-8 text-sm border-red-200" placeholder="Alternative Adresse" value={form.anonymous_sender_address} onChange={(e) => set({ anonymous_sender_address: e.target.value })} data-testid="freight-anon-sender-address" />
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <Input className="h-8 text-sm border-red-200" placeholder="PLZ" value={form.anonymous_sender_zip} onChange={(e) => set({ anonymous_sender_zip: e.target.value })} />
                  <Input className="h-8 text-sm border-red-200" placeholder="Ort" value={form.anonymous_sender_city} onChange={(e) => set({ anonymous_sender_city: e.target.value })} />
                  <Input className="h-8 text-sm border-red-200" placeholder="Land" value={form.anonymous_sender_country} onChange={(e) => set({ anonymous_sender_country: e.target.value })} />
                </div>
              </>
            ) : (
              companySettings && (
                <div className="flex items-center gap-2 text-xs text-gray-500 bg-gray-50 rounded px-3 py-2">
                  <Building2 className="h-4 w-4 text-gray-400 shrink-0" />
                  <span>Absender: <strong className="text-gray-700">{companySettings.company_name}</strong>, {companySettings.street}, {companySettings.postal_code} {companySettings.city}</span>
                </div>
              )
            )}
          </div>

          <div className="border rounded-lg p-3 space-y-2 border-gray-200">
            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={uploadDeliveryNote}
                onChange={(e) => { setUploadDeliveryNote(e.target.checked); if (!e.target.checked) setDeliveryNoteFile(null); }}
                className="h-4 w-4 rounded"
                data-testid="upload-delivery-note-checkbox"
              />
              <p className="text-xs font-semibold text-gray-600 flex items-center gap-1">
                <Upload className="h-3.5 w-3.5" /> Kunden-Lieferschein hochladen
              </p>
            </div>
            {uploadDeliveryNote && (
              <div className="mt-1">
                {deliveryNoteFile ? (
                  <div className="flex items-center gap-2 bg-green-50 border border-green-200 rounded px-3 py-2">
                    <FileText className="h-4 w-4 text-green-600" />
                    <span className="text-xs text-green-800 font-medium flex-1 truncate">{deliveryNoteFile.name}</span>
                    <button onClick={() => setDeliveryNoteFile(null)} className="text-gray-400 hover:text-red-500"><X className="h-3.5 w-3.5" /></button>
                  </div>
                ) : (
                  <label className="flex flex-col items-center justify-center border-2 border-dashed border-gray-300 rounded-lg p-4 cursor-pointer hover:border-blue-400 hover:bg-blue-50/50 transition" data-testid="delivery-note-drop-area">
                    <FileUp className="h-6 w-6 text-gray-400 mb-1" />
                    <span className="text-xs text-gray-500">PDF auswählen oder hierher ziehen</span>
                    <input type="file" accept=".pdf" className="hidden" onChange={(e) => { if (e.target.files[0]) setDeliveryNoteFile(e.target.files[0]); }} />
                  </label>
                )}
                <p className="text-xs text-gray-400 mt-1">Kein automatischer Lieferschein — der hochgeladene wird verwendet.</p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-xs text-gray-500">Frachtnummer</label>
              <Input className="h-8 text-sm font-mono" value={form.freight_number} onChange={(e) => set({ freight_number: e.target.value })} placeholder="Nach Anmeldung" data-testid="freight-number" />
            </div>
            <div>
              <label className="text-xs text-gray-500">Transportkosten (€)</label>
              <Input className="h-8 text-sm" type="number" step="0.01" value={form.transport_costs} onChange={(e) => set({ transport_costs: e.target.value })} />
            </div>
            <div>
              <label className="text-xs text-gray-500">Status</label>
              <select className="h-8 w-full border rounded px-2 text-sm" value={form.status} onChange={(e) => set({ status: e.target.value })}>
                <option value="angemeldet">Angemeldet</option>
                <option value="abgeholt">Abgeholt</option>
                <option value="zugestellt">Zugestellt</option>
              </select>
            </div>
          </div>
        </div>
        <div className="p-4 border-t flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
          <Button onClick={onSave} className="bg-[#86154B] hover:bg-[#6e1140]" data-testid="save-freight-btn">
            {editingId ? 'Speichern' : 'Fracht anmelden'}
          </Button>
        </div>
      </div>
    </div>
  );
};
