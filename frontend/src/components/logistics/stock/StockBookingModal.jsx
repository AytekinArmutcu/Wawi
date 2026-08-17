import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Loader2, PackagePlus } from 'lucide-react';
import { formatNum } from './stockFormat';

/**
 * Zugang buchen: Menge ohne Bestellung ins Lager.
 *
 * Bewusst eine **Zugangsmenge**, keine absolute Menge — anders als bei der
 * Korrektur. Wer eine Palette findet, weiß wie viel dazukommt, nicht wie viel
 * danach insgesamt dasteht. Der Zugang legt immer eine neue Lagerposition an;
 * eine bestehende aufzufüllen würde die Herkunft verwischen.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, note })
 *  - group: die Bestandszeile (article_name, variant_number, offen)
 */
const StockBookingModal = ({ open, onClose, onConfirm, group, submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  if (open && !lastOpen) {
    setQuantity('');
    setNote('');
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Bitte eine Menge größer als 0 eingeben.');
      return;
    }
    setError('');
    await onConfirm({ quantity: qty, note: note.trim() || null });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="stock-booking-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <PackagePlus className="h-5 w-5 text-[#86154B]" /> Zugang buchen
          </DialogTitle>
          <DialogDescription>
            <strong>{group?.article_name}</strong>
            {group?.variant_number ? ` · ${group.variant_number}` : ''}
            <br />
            Aktuell eingelagert: {formatNum(group?.offen)} Stk.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-600">Zugangsmenge (Stk.) *</label>
            <Input
              type="number"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              data-testid="stock-booking-qty"
            />
            <p className="text-[11px] text-gray-500 mt-1">
              Menge, die dazukommt — nicht der Bestand danach.
            </p>
          </div>

          <div>
            <label className="text-xs font-medium text-gray-600">Grund / Notiz (optional)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="z. B. Restmenge aus Produktion"
              data-testid="stock-booking-note"
            />
          </div>

          {error && <p className="text-xs text-red-600" data-testid="stock-booking-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="stock-booking-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="stock-booking-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <PackagePlus className="h-4 w-4 mr-1" />}
            Buchen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockBookingModal;
