import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, ClipboardCheck } from 'lucide-react';

/**
 * Menge einer eingelagerten Position korrigieren (Inventur / Fehlbuchung).
 *
 * Absolute Menge, keine Differenz — bei einer Inventur zählt man den Ist-Bestand.
 * Zum vollständigen Ausbuchen gibt es „Löschen" an der Position.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, note })
 *  - position: { id, quantity_production, order_number }
 *  - articleName
 */
const StockCorrectModal = ({ open, onClose, onConfirm, position, articleName, submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  if (open && !lastOpen) {
    setQuantity(String(position?.quantity_production ?? ''));
    setNote('');
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const before = position?.quantity_production || 0;

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (!Number.isFinite(qty) || qty <= 0) {
      setError('Bitte eine Menge größer als 0 eingeben. Zum Ausbuchen die Position löschen.');
      return;
    }
    setError('');
    await onConfirm({ quantity: qty, note: note.trim() || null });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="stock-correct-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-[#86154B]" /> Bestand korrigieren
          </DialogTitle>
          <DialogDescription>
            <strong>{articleName}</strong>
            {position?.order_number ? ` · Best-Nr ${position.order_number}` : ''}
            <br />
            Aktuell eingelagert: {before.toLocaleString('de-DE')} Stk.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-600">Neue Menge (Stk.) *</label>
            <Input
              type="number"
              min="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              data-testid="stock-correct-qty"
            />
            <p className="text-[11px] text-gray-500 mt-1">
              Neuer Ist-Bestand dieser Position, nicht die Abweichung.
            </p>
          </div>

          <div>
            <label className="text-xs font-medium text-gray-600">Grund / Notiz (optional)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="z. B. Inventur 08/2026"
              data-testid="stock-correct-note"
            />
          </div>

          {error && <p className="text-xs text-red-600" data-testid="stock-correct-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="stock-correct-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="stock-correct-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <ClipboardCheck className="h-4 w-4 mr-1" />}
            Korrigieren
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockCorrectModal;
