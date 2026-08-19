import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, Warehouse, PackageCheck } from 'lucide-react';

/**
 * Teilmenge von einer Packlisten-Position abspalten — entweder als Lagerware in
 * den Lagerbestand oder als Teilbestellung an die Verpackung.
 *
 * Aufbau bewusst wie der SampleBookingModal aus dem Wareneingang: Menge + Notiz,
 * begrenzt auf die offene Menge der Position. Das Original behält den Rest.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, note })
 *  - item: die Packlisten-Position
 *  - target: 'lager' | 'teilbestellung'  (steuert nur die Texte)
 */
const TARGETS = {
  lager: {
    icon: Warehouse,
    title: 'Zum Lager schicken',
    hint: 'Wird als Lagerware dem Lager-Kunden zugebucht und erscheint unter Logistik → Lagerbestand.',
    confirmLabel: 'Ins Lager',
    restHint: 'Die Restmenge bleibt unverändert beim Kunden in der Pickliste.',
    // Der Kunde der Position wird durch den Lager-Kunden ersetzt, sonst zählte
    // die Menge nicht zum Bestand. Er bleibt aber als Herkunft erhalten — das
    // muss man hier lesen können, sonst wirkt es wie ein Verlust.
    originHint: true,
  },
  teilbestellung: {
    icon: PackageCheck,
    title: 'Teilbestellung an die Kommissionierung',
    hint: 'Geht als eigene Position sofort in die Kommissionierung, mit denselben Bezügen wie das Original.',
    confirmLabel: 'An Kommissionierung',
    restHint: 'Die Restmenge bleibt offen beim selben Kunden in der Pickliste.',
  },
};

const SplitOffModal = ({ open, onClose, onConfirm, item, target = 'lager', submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset beim Öffnen (ohne useEffect-Side-Effect, wie im SampleBookingModal)
  if (open && !lastOpen) {
    setQuantity('');
    setNote('');
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const cfg = TARGETS[target] || TARGETS.lager;
  const Icon = cfg.icon;
  const available = item?.quantity_production || 0;
  const kundenName = item?.customer_name || 'diesem Kunden';

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (!qty || qty <= 0) {
      setError('Bitte gültige Menge eingeben.');
      return;
    }
    if (qty > available) {
      setError(`Nur noch ${available.toLocaleString('de-DE')} Stk. in dieser Position verfügbar.`);
      return;
    }
    setError('');
    await onConfirm({ quantity: qty, note: note.trim() || null });
  };

  const parsed = parseInt(quantity, 10);
  const rest = Number.isFinite(parsed) && parsed > 0 ? Math.max(0, available - parsed) : null;

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid={`split-off-modal-${target}`}>
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Icon className="h-5 w-5 text-[#86154B]" /> {cfg.title}
          </DialogTitle>
          <DialogDescription>
            <strong>{item?.article_name}</strong>
            {item?.variant_number ? ` · ${item.variant_number}` : ''}
            <br />
            Offene Menge: {available.toLocaleString('de-DE')} Stk.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-600">Menge (Stk.) *</label>
            <Input
              type="number"
              min="1"
              max={available || undefined}
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder={`max. ${available.toLocaleString('de-DE')}`}
              data-testid={`split-off-qty-${target}`}
            />
            <p className="text-[11px] text-gray-500 mt-1">{cfg.hint}</p>
          </div>

          {cfg.originHint && (
            <div className="rounded border border-emerald-200 bg-emerald-50 px-3 py-2 text-[11px] text-emerald-900"
                 data-testid="split-off-origin-hint">
              <strong>{kundenName}</strong> bleibt als Herkunft am Lagerbestand
              stehen. Beim späteren „An Kunde versenden" ist er vorbelegt — ändern
              lässt er sich dort weiterhin.
            </div>
          )}

          <div>
            <label className="text-xs font-medium text-gray-600">Notiz (optional)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="z. B. Rest wartet auf Freigabe"
              data-testid={`split-off-note-${target}`}
            />
          </div>

          <div className="rounded-md border bg-gray-50 p-2.5 text-xs text-gray-700" data-testid={`split-off-preview-${target}`}>
            {rest === null ? (
              cfg.restHint
            ) : (
              <>
                <strong>{parsed.toLocaleString('de-DE')} Stk.</strong> werden abgespalten,{' '}
                <strong>{rest.toLocaleString('de-DE')} Stk.</strong> bleiben in der Pickliste.
                {rest === 0 && ' Die Position hat danach keine offene Menge mehr.'}
              </>
            )}
          </div>

          {error && <p className="text-xs text-red-600" data-testid={`split-off-error-${target}`}>{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid={`split-off-cancel-${target}`}>
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting || available <= 0}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid={`split-off-confirm-${target}`}
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Icon className="h-4 w-4 mr-1" />}
            {cfg.confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default SplitOffModal;
