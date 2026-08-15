import React, { useEffect, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, Truck, Search } from 'lucide-react';
import apiClient from '../../utils/apiClient';

const PAKET_CARRIERS = ['DPD', 'UPS'];
const PALETTE_CARRIERS = ['Raben', 'Hellmann', 'PM Logistics', 'Paul Weidlich'];

/** Aktuelle ISO-Kalenderwoche + zugehöriges ISO-Jahr (gleiche Rechnung wie in PacklistTab). */
const getCurrentIsoWeek = () => {
  const now = new Date();
  const tmp = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  tmp.setDate(tmp.getDate() + 3 - ((tmp.getDay() + 6) % 7));
  const week1 = new Date(tmp.getFullYear(), 0, 4);
  const week = 1 + Math.round(((tmp - week1) / 86400000 - 3 + ((week1.getDay() + 6) % 7)) / 7);
  return { week, year: tmp.getFullYear() };
};

/** Montag 08:00 (lokal) der angegebenen ISO-Kalenderwoche. */
const mondayOfIsoWeek = (week, year) => {
  // 4. Januar liegt per Definition immer in KW 1.
  const jan4 = new Date(year, 0, 4);
  const mondayOfWeek1 = new Date(jan4);
  mondayOfWeek1.setDate(jan4.getDate() - ((jan4.getDay() + 6) % 7));
  const target = new Date(mondayOfWeek1);
  target.setDate(mondayOfWeek1.getDate() + (week - 1) * 7);
  target.setHours(8, 0, 0, 0);
  return target;
};

/**
 * Modal zum Auslagern (Lager-Pick) einer bestimmten Stückzahl aus dem Bestand
 * an einen echten Kunden mit optionalem Spediteur. Wird vom Lagerbestand-Tab aus geöffnet.
 *
 * Props:
 *  - open
 *  - onClose
 *  - onConfirm({ quantity, customer_id, transport_provider })
 *  - groupInfo: { article_id, article_name, variant_id, variant_number, available_qty }
 *  - submitting
 */
const LagerPickModal = ({ open, onClose, onConfirm, groupInfo, submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [customerSearch, setCustomerSearch] = useState('');
  const [customers, setCustomers] = useState([]);
  const [transportProvider, setTransportProvider] = useState('');
  const [packType, setPackType] = useState('palette');
  const [timing, setTiming] = useState('sofort');
  const [week, setWeek] = useState('');
  const [weekYear, setWeekYear] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset on open transition (ohne useEffect-Side-Effect)
  if (open && !lastOpen) {
    const current = getCurrentIsoWeek();
    setQuantity(String(groupInfo?.available_qty || ''));
    setCustomerId('');
    setCustomerSearch('');
    setTransportProvider('');
    setPackType('palette');
    setTiming('sofort');
    setWeek(String(current.week + 1));
    setWeekYear(String(current.year));
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  useEffect(() => {
    if (!open) return;
    (async () => {
      try {
        const res = await apiClient.get('/customers');
        // Lager-Kunde rausfiltern (kann sich nicht selbst auslagern)
        setCustomers((res.data || []).filter((c) => !c.is_internal_warehouse));
      } catch {
        setCustomers([]);
      }
    })();
  }, [open]);

  const filteredCustomers = customerSearch.trim()
    ? customers.filter((c) => {
        const q = customerSearch.toLowerCase();
        return (c.company || '').toLowerCase().includes(q)
          || (c.last_name || '').toLowerCase().includes(q)
          || (c.first_name || '').toLowerCase().includes(q)
          || (c.customer_number || '').toLowerCase().includes(q);
      })
    : customers;

  const selectedCustomer = customers.find((c) => c.id === customerId);
  const carriers = packType === 'paket' ? PAKET_CARRIERS : PALETTE_CARRIERS;

  const handleConfirm = async () => {
    const qty = parseInt(quantity);
    if (!qty || qty <= 0) {
      setError('Bitte gültige Menge eingeben.');
      return;
    }
    if (groupInfo?.available_qty && qty > groupInfo.available_qty) {
      setError(`Nur ${groupInfo.available_qty} Stk. im Bestand verfügbar.`);
      return;
    }
    if (!customerId) {
      setError('Bitte einen Empfänger-Kunden auswählen.');
      return;
    }

    let scheduledAt = null;
    if (timing === 'geplant') {
      const kw = parseInt(week, 10);
      const jahr = parseInt(weekYear, 10);
      if (!kw || kw < 1 || kw > 53) {
        setError('Bitte eine Kalenderwoche zwischen 1 und 53 angeben.');
        return;
      }
      if (!jahr || jahr < 2020 || jahr > 2100) {
        setError('Bitte ein gültiges Jahr angeben.');
        return;
      }
      const target = mondayOfIsoWeek(kw, jahr);
      if (target.getTime() <= Date.now()) {
        setError('Die gewählte Kalenderwoche liegt in der Vergangenheit.');
        return;
      }
      scheduledAt = target.toISOString();
    }

    setError('');
    await onConfirm({
      quantity: qty,
      customer_id: customerId,
      transport_provider: transportProvider || null,
      scheduled_at: scheduledAt,
    });
  };

  const plannedDate = timing === 'geplant' && parseInt(week, 10) && parseInt(weekYear, 10)
    ? mondayOfIsoWeek(parseInt(week, 10), parseInt(weekYear, 10))
    : null;

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-lg" data-testid="lager-pick-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Truck className="h-5 w-5 text-[#86154B]" /> Lager-Pick: an Kunde versenden
          </DialogTitle>
          <DialogDescription>
            <strong>{groupInfo?.article_name}</strong>
            {groupInfo?.variant_number ? ` · ${groupInfo.variant_number}` : ''}
            {groupInfo?.available_qty ? ` · ${groupInfo.available_qty.toLocaleString('de-DE')} Stk. im Lager` : ''}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          {/* Menge */}
          <div>
            <label className="text-xs font-medium text-gray-600">Menge (Stk.) *</label>
            <Input
              type="number"
              min="1"
              max={groupInfo?.available_qty || undefined}
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              data-testid="lager-pick-quantity"
            />
          </div>

          {/* Kunde */}
          <div>
            <label className="text-xs font-medium text-gray-600">Empfänger-Kunde *</label>
            <div className="relative mb-1">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-gray-400" />
              <Input
                className="pl-8 h-8 text-sm"
                placeholder="Kunde suchen..."
                value={customerSearch}
                onChange={(e) => setCustomerSearch(e.target.value)}
                data-testid="lager-pick-customer-search"
              />
            </div>
            <select
              className="w-full h-9 border rounded px-2 text-sm bg-white"
              value={customerId}
              onChange={(e) => setCustomerId(e.target.value)}
              data-testid="lager-pick-customer-select"
              size={filteredCustomers.length > 0 && filteredCustomers.length < 6 ? filteredCustomers.length + 1 : 6}
            >
              <option value="">Bitte wählen...</option>
              {filteredCustomers.map((c) => {
                const label = c.company || `${c.first_name || ''} ${c.last_name || ''}`.trim();
                return (
                  <option key={c.id} value={c.id} data-testid={`lager-pick-customer-${c.id}`}>
                    {c.customer_number} · {label}
                  </option>
                );
              })}
            </select>
            {selectedCustomer && (
              <p className="text-[11px] text-gray-500 mt-1">
                Gewählt: {selectedCustomer.customer_number} · {selectedCustomer.company || `${selectedCustomer.first_name || ''} ${selectedCustomer.last_name || ''}`.trim()}
              </p>
            )}
          </div>

          {/* Pack-Typ + Spediteur */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-gray-600">Verpackungstyp</label>
              <select
                className="w-full h-9 border rounded px-2 text-sm bg-white"
                value={packType}
                onChange={(e) => { setPackType(e.target.value); setTransportProvider(''); }}
                data-testid="lager-pick-pack-type"
              >
                <option value="palette">Palette</option>
                <option value="paket">Paket</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">Spediteur (optional)</label>
              <select
                className="w-full h-9 border rounded px-2 text-sm bg-white"
                value={transportProvider}
                onChange={(e) => setTransportProvider(e.target.value)}
                data-testid="lager-pick-carrier"
              >
                <option value="">— Kein Spediteur —</option>
                {carriers.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>

          {/* Versand: sofort oder geplant zur KW */}
          <div className="space-y-2 pt-1">
            <label className="text-xs font-medium text-gray-600">Versand</label>
            <div className="flex gap-4">
              {[
                { key: 'sofort', label: 'Sofort' },
                { key: 'geplant', label: 'Geplant zur KW' },
              ].map((o) => (
                <label key={o.key} className="flex items-center gap-2 text-sm cursor-pointer">
                  <input
                    type="radio"
                    name="lager-pick-timing"
                    value={o.key}
                    checked={timing === o.key}
                    onChange={() => setTiming(o.key)}
                    data-testid={`lager-pick-timing-${o.key}`}
                  />
                  {o.label}
                </label>
              ))}
            </div>

            {timing === 'geplant' && (
              <div className="flex gap-2 items-end">
                <div>
                  <label className="text-[11px] text-gray-500">KW</label>
                  <Input
                    type="number" min="1" max="53"
                    className="w-20"
                    value={week}
                    onChange={(e) => setWeek(e.target.value)}
                    data-testid="lager-pick-week"
                  />
                </div>
                <div>
                  <label className="text-[11px] text-gray-500">Jahr</label>
                  <Input
                    type="number" min="2020" max="2100"
                    className="w-24"
                    value={weekYear}
                    onChange={(e) => setWeekYear(e.target.value)}
                    data-testid="lager-pick-week-year"
                  />
                </div>
              </div>
            )}

            <p className="text-[11px] text-gray-500">
              {timing === 'sofort'
                ? 'Die Position geht direkt in die Kommissionierung.'
                : plannedDate
                  ? `Wird am Montag, ${plannedDate.toLocaleDateString('de-DE')} um 08:00 automatisch an die Kommissionierung übergeben. Die Menge ist ab sofort aus dem Bestand reserviert.`
                  : 'Die Menge wird ab sofort aus dem Bestand reserviert und zum Wochenbeginn der KW an die Kommissionierung übergeben.'}
            </p>
          </div>

          {error && <p className="text-xs text-red-600" data-testid="lager-pick-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="lager-pick-cancel">Abbrechen</Button>
          <Button onClick={handleConfirm} disabled={submitting} className="bg-[#86154B] hover:bg-[#6e1140]" data-testid="lager-pick-confirm">
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Truck className="h-4 w-4 mr-1" />}
            {timing === 'geplant' ? 'Reservieren & planen' : 'Auslagern'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default LagerPickModal;
