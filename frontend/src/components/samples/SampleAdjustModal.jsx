import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, FlaskConical } from 'lucide-react';

const MODES = [
  { key: 'out', label: 'Entnahme', hint: 'Muster wurde an einen Kunden geschickt oder verbraucht.' },
  { key: 'in', label: 'Zubuchung', hint: 'Zusätzliche Muster ins Musterlager legen.' },
  { key: 'correction', label: 'Korrektur', hint: 'Bestand auf den gezählten Wert setzen (Inventur).' },
];

/**
 * Menge eines Musters entnehmen, zubuchen oder korrigieren.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ movement_type, quantity, customer_id, note })
 *  - sample: der betroffene Muster-Eintrag
 *  - customerOptions: [{ id, label, customer_number }]
 */
const SampleAdjustModal = ({ open, onClose, onConfirm, sample, customerOptions = [], submitting = false }) => {
  const [mode, setMode] = useState('out');
  const [quantity, setQuantity] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset beim Öffnen (ohne useEffect-Side-Effect, wie im LagerPickModal)
  if (open && !lastOpen) {
    setMode('out');
    setQuantity('');
    setCustomerId('');
    setNote('');
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const available = sample?.quantity || 0;
  const activeMode = MODES.find((m) => m.key === mode);

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (Number.isNaN(qty) || qty < 0) {
      setError('Bitte gültige Menge eingeben.');
      return;
    }
    if (mode !== 'correction' && qty <= 0) {
      setError('Bitte gültige Menge eingeben.');
      return;
    }
    if (mode === 'out' && qty > available) {
      setError(`Nur ${available} Stk. im Musterbestand verfügbar.`);
      return;
    }
    setError('');
    await onConfirm({
      movement_type: mode,
      quantity: qty,
      customer_id: mode === 'out' && customerId ? customerId : null,
      note: note.trim() || null,
    });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-lg" data-testid="sample-adjust-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-[#86154B]" /> Musterbestand buchen
          </DialogTitle>
          <DialogDescription>
            <strong>{sample?.article_name}</strong>
            {sample?.variant_number ? ` · ${sample.variant_number}` : ''}
            {` · ${available.toLocaleString('de-DE')} Stk. im Musterlager`}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          {/* Buchungsart */}
          <div>
            <label className="text-xs font-medium text-gray-600">Buchungsart</label>
            <div className="flex gap-2 mt-1">
              {MODES.map((m) => (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => { setMode(m.key); setError(''); }}
                  className={`flex-1 h-9 rounded-md border text-sm transition-colors ${
                    mode === m.key
                      ? 'border-[#86154B] bg-[#86154B]/10 text-[#86154B] font-medium'
                      : 'border-gray-200 text-gray-600 hover:bg-gray-50'
                  }`}
                  data-testid={`sample-adjust-mode-${m.key}`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <p className="text-[11px] text-gray-500 mt-1">{activeMode?.hint}</p>
          </div>

          {/* Menge */}
          <div>
            <label className="text-xs font-medium text-gray-600">
              {mode === 'correction' ? 'Neuer Bestand (Stk.) *' : 'Menge (Stk.) *'}
            </label>
            <Input
              type="number"
              min="0"
              max={mode === 'out' ? available : undefined}
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder={mode === 'correction' ? String(available) : 'z. B. 10'}
              data-testid="sample-adjust-qty"
            />
          </div>

          {/* Kunde nur bei Entnahme */}
          {mode === 'out' && (
            <div>
              <label className="text-xs font-medium text-gray-600">Empfänger-Kunde (optional)</label>
              <select
                className="w-full h-9 border rounded px-2 text-sm bg-white"
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                data-testid="sample-adjust-customer"
              >
                <option value="">— Kein Kunde —</option>
                {customerOptions.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.customer_number ? `${c.customer_number} · ` : ''}{c.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          {/* Notiz */}
          <div>
            <label className="text-xs font-medium text-gray-600">Notiz (optional)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="z. B. Musterversand nach Telefonat"
              data-testid="sample-adjust-note"
            />
          </div>

          {error && <p className="text-xs text-red-600" data-testid="sample-adjust-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="sample-adjust-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="sample-adjust-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <FlaskConical className="h-4 w-4 mr-1" />}
            Buchen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default SampleAdjustModal;
