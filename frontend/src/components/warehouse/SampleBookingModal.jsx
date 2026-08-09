import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, FlaskConical } from 'lucide-react';

/**
 * Menge einer Wareneingangs-Position ins Musterlager buchen
 * (Stammdaten → Muster).
 *
 * Die Ist-Menge im Wareneingang bleibt unverändert – die Mustermenge wird erst
 * beim Versand an die Logistik abgezogen.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, location, note })
 *  - item: die Wareneingangs-Zeile
 */
const SampleBookingModal = ({ open, onClose, onConfirm, item, submitting = false }) => {
  const [quantity, setQuantity] = useState('');
  const [location, setLocation] = useState('');
  const [note, setNote] = useState('');
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset beim Öffnen (ohne useEffect-Side-Effect, wie im LagerPickModal)
  if (open && !lastOpen) {
    setQuantity('');
    setLocation('');
    setNote('');
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const received = item?.delivered_quantity || 0;
  const alreadyBooked = item?.sample_quantity || 0;
  const available = Math.max(0, received - alreadyBooked);

  const handleConfirm = async () => {
    const qty = parseInt(quantity, 10);
    if (!qty || qty <= 0) {
      setError('Bitte gültige Menge eingeben.');
      return;
    }
    if (qty > available) {
      setError(`Nur noch ${available.toLocaleString('de-DE')} Stk. für Muster verfügbar.`);
      return;
    }
    setError('');
    await onConfirm({
      quantity: qty,
      location: location.trim() || null,
      note: note.trim() || null,
    });
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="sample-booking-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-[#86154B]" /> Als Muster zurückbehalten
          </DialogTitle>
          <DialogDescription>
            <strong>{item?.article_name}</strong>
            {item?.variant_number ? ` · ${item.variant_number}` : ''}
            <br />
            Ist-Menge: {received.toLocaleString('de-DE')} Stk.
            {alreadyBooked > 0 && ` · bereits als Muster gebucht: ${alreadyBooked.toLocaleString('de-DE')} Stk.`}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-medium text-gray-600">Mustermenge (Stk.) *</label>
            <Input
              type="number"
              min="1"
              max={available || undefined}
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder={`max. ${available.toLocaleString('de-DE')}`}
              data-testid="sample-booking-qty"
            />
            <p className="text-[11px] text-gray-500 mt-1">
              Wird beim Versand an die Logistik von der Liefermenge abgezogen.
            </p>
          </div>

          <div>
            <label className="text-xs font-medium text-gray-600">Lagerplatz (optional)</label>
            <Input
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="z. B. Regal B / Fach 3"
              data-testid="sample-booking-location"
            />
          </div>

          <div>
            <label className="text-xs font-medium text-gray-600">Notiz (optional)</label>
            <Input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="z. B. Muster für Messe"
              data-testid="sample-booking-note"
            />
          </div>

          {error && <p className="text-xs text-red-600" data-testid="sample-booking-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="sample-booking-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting || available <= 0}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="sample-booking-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <FlaskConical className="h-4 w-4 mr-1" />}
            Ins Musterlager
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default SampleBookingModal;
