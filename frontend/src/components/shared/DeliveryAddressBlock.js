import React, { useState, useEffect } from 'react';
import { MapPin, Plus, X, Save, ChevronDown, User, FileText } from 'lucide-react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';

const EMPTY_ADDRESS = {
  name: '', company: '', street: '', postal_code: '', city: '', country: 'Deutschland', additional_info: ''
};

const PAYMENT_TERMS_LABELS = {
  immediate: 'Sofort',
  net_7: '7 Tage netto',
  net_14: '14 Tage netto',
  net_30: '30 Tage netto',
  net_60: '60 Tage netto',
  prepayment: 'Vorkasse',
};

const DeliveryAddressBlock = ({
  customerId, customerName, selectedAddress, onAddressChange,
  paymentTerms, deliveryTerms, onPaymentTermsChange, onDeliveryTermsChange,
  apiClient, toast, editing
}) => {
  const [addresses, setAddresses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showNew, setShowNew] = useState(false);
  const [newAddr, setNewAddr] = useState({ ...EMPTY_ADDRESS });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!customerId) return;
    setLoading(true);
    apiClient.get(`/customers/${customerId}`)
      .then(res => setAddresses(res.data?.delivery_addresses || []))
      .catch(() => setAddresses([]))
      .finally(() => setLoading(false));
  }, [customerId, apiClient]);

  const selectAddress = (addrId) => {
    if (addrId === '') { onAddressChange(null); return; }
    const addr = addresses.find(a => a.id === addrId);
    if (addr) onAddressChange(addr);
  };

  const saveNewAddress = async () => {
    if (!newAddr.street || !newAddr.city || !newAddr.postal_code) {
      toast({ title: "Pflichtfelder", description: "Straße, PLZ und Ort sind erforderlich", variant: "destructive" });
      return;
    }
    setSaving(true);
    try {
      const res = await apiClient.post(`/customers/${customerId}/delivery-addresses`, newAddr);
      const saved = res.data;
      setAddresses(prev => [...prev, saved]);
      onAddressChange(saved);
      setShowNew(false);
      setNewAddr({ ...EMPTY_ADDRESS });
      toast({ title: "Adresse gespeichert", description: `Neue Lieferadresse für ${saved.city} hinzugefügt` });
    } catch {
      toast({ title: "Fehler", description: "Adresse konnte nicht gespeichert werden", variant: "destructive" });
    } finally { setSaving(false); }
  };

  const formatAddress = (addr) => {
    if (!addr) return null;
    const parts = [];
    if (addr.company) parts.push(addr.company);
    if (addr.name) parts.push(addr.name);
    parts.push(addr.street);
    parts.push(`${addr.postal_code} ${addr.city}`);
    if (addr.country && addr.country !== 'Deutschland') parts.push(addr.country);
    if (addr.additional_info) parts.push(addr.additional_info);
    return parts;
  };

  if (loading) return null;

  return (
    <div className="card" data-testid="customer-info-block">
      <div className="card-header">
        <div className="flex items-center gap-2">
          <User className="h-4 w-4 text-gray-500" />
          <h3 className="card-title">Kundeninfos</h3>
        </div>
      </div>
      <div className="card-body space-y-4">
        {/* Kunde + Lieferadresse (2-spaltig) */}
        <div className="grid grid-cols-2 gap-6">
          <div>
            <p className="text-sm text-gray-500">Kunde</p>
            <p className="font-medium text-gray-900">{customerName || '–'}</p>
          </div>
          <div>
            <div className="flex items-center gap-1.5 mb-1">
              <MapPin className="h-3.5 w-3.5 text-gray-400" />
              <p className="text-sm text-gray-500">Lieferadresse</p>
            </div>
            {editing ? (
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <div className="flex-1 relative">
                    <select
                      className="w-full h-9 rounded-md border border-gray-200 bg-white px-3 text-sm pr-8 appearance-none"
                      value={selectedAddress?.id || ''}
                      onChange={e => selectAddress(e.target.value)}
                      data-testid="delivery-address-select"
                    >
                      <option value="">Keine Lieferadresse</option>
                      {addresses.map(a => (
                        <option key={a.id} value={a.id}>
                          {[a.company, a.name, a.street, `${a.postal_code} ${a.city}`].filter(Boolean).join(' – ')}
                        </option>
                      ))}
                    </select>
                    <ChevronDown className="absolute right-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-gray-400 pointer-events-none" />
                  </div>
                  <Button variant="outline" size="sm" className="h-9 text-xs shrink-0" onClick={() => setShowNew(!showNew)} data-testid="new-address-btn">
                    {showNew ? <X className="h-3.5 w-3.5 mr-1" /> : <Plus className="h-3.5 w-3.5 mr-1" />}
                    {showNew ? 'Abbrechen' : 'Neu'}
                  </Button>
                </div>
                {selectedAddress && !showNew && (
                  <div className="bg-blue-50/60 border border-blue-200 rounded-lg px-3 py-2 text-sm" data-testid="selected-address-preview">
                    {formatAddress(selectedAddress)?.map((line, i) => (
                      <p key={i} className={i === 0 ? 'font-medium' : 'text-gray-600'}>{line}</p>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              selectedAddress ? (
                <div className="text-sm" data-testid="delivery-address-display">
                  {formatAddress(selectedAddress)?.map((line, i) => (
                    <p key={i} className={i === 0 ? 'font-medium' : 'text-gray-600'}>{line}</p>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-gray-400">Keine Lieferadresse ausgewählt</p>
              )
            )}
          </div>
        </div>

        {/* Neue Adresse Formular (volle Breite) */}
        {editing && showNew && (
          <div className="border rounded-lg p-4 bg-gray-50/50 space-y-3" data-testid="new-address-form">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-gray-500">Firma</label>
                <Input className="h-8 text-sm" value={newAddr.company}
                  onChange={e => setNewAddr(p => ({ ...p, company: e.target.value }))} placeholder="Firma GmbH" data-testid="new-addr-company" />
              </div>
              <div>
                <label className="text-xs text-gray-500">Name</label>
                <Input className="h-8 text-sm" value={newAddr.name}
                  onChange={e => setNewAddr(p => ({ ...p, name: e.target.value }))} placeholder="Max Mustermann" data-testid="new-addr-name" />
              </div>
            </div>
            <div>
              <label className="text-xs text-gray-500">Straße *</label>
              <Input className="h-8 text-sm" value={newAddr.street}
                onChange={e => setNewAddr(p => ({ ...p, street: e.target.value }))} placeholder="Musterstraße 123" data-testid="new-addr-street" />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-xs text-gray-500">PLZ *</label>
                <Input className="h-8 text-sm" value={newAddr.postal_code}
                  onChange={e => setNewAddr(p => ({ ...p, postal_code: e.target.value }))} placeholder="12345" data-testid="new-addr-plz" />
              </div>
              <div>
                <label className="text-xs text-gray-500">Ort *</label>
                <Input className="h-8 text-sm" value={newAddr.city}
                  onChange={e => setNewAddr(p => ({ ...p, city: e.target.value }))} placeholder="Musterstadt" data-testid="new-addr-city" />
              </div>
              <div>
                <label className="text-xs text-gray-500">Land</label>
                <Input className="h-8 text-sm" value={newAddr.country}
                  onChange={e => setNewAddr(p => ({ ...p, country: e.target.value }))} data-testid="new-addr-country" />
              </div>
            </div>
            <div>
              <label className="text-xs text-gray-500">Zusatzinfo</label>
              <Input className="h-8 text-sm" value={newAddr.additional_info}
                onChange={e => setNewAddr(p => ({ ...p, additional_info: e.target.value }))} placeholder="z.B. Hintereingang, Rampe 3" data-testid="new-addr-info" />
            </div>
            <div className="flex justify-end">
              <Button size="sm" onClick={saveNewAddress} disabled={saving} data-testid="save-new-addr-btn" className="bg-[#86154B] hover:bg-[#6e1140]">
                <Save className="h-3.5 w-3.5 mr-1" />
                {saving ? 'Speichern...' : 'Adresse speichern & verwenden'}
              </Button>
            </div>
          </div>
        )}

        {/* Zahlungs- und Lieferbedingungen (2-spaltig) */}
        <div className="grid grid-cols-2 gap-6 pt-3 border-t">
          <div>
            <p className="text-sm text-gray-500">Zahlungsbedingungen</p>
            {editing ? (
              <select
                className="form-input mt-1 h-9 w-full rounded-md border border-gray-200 bg-white px-3 text-sm"
                value={paymentTerms || ''}
                onChange={e => onPaymentTermsChange(e.target.value || null)}
                data-testid="payment-terms-select"
              >
                <option value="">– Keine –</option>
                {Object.entries(PAYMENT_TERMS_LABELS).map(([val, label]) => (
                  <option key={val} value={val}>{label}</option>
                ))}
              </select>
            ) : (
              <p className="font-medium mt-1">{PAYMENT_TERMS_LABELS[paymentTerms] || paymentTerms || '–'}</p>
            )}
          </div>
          <div>
            <p className="text-sm text-gray-500">Lieferbedingungen</p>
            {editing ? (
              <Input
                className="mt-1 h-9 text-sm"
                value={deliveryTerms || ''}
                onChange={e => onDeliveryTermsChange(e.target.value || null)}
                placeholder="z.B. Europalette, frei Haus, ab Werk..."
                data-testid="delivery-terms-input"
              />
            ) : (
              <p className="font-medium mt-1">{deliveryTerms || '–'}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default DeliveryAddressBlock;
