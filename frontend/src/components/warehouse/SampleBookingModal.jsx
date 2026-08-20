import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2, FlaskConical } from 'lucide-react';

/**
 * Menge ins Musterlager buchen (Stammdaten → Muster).
 *
 * Wird aus zwei Kontexten geöffnet und passt sich über die Mengen-Props an:
 *  - **Wareneingang**: Ist-Menge bleibt unverändert, die Mustermenge wird erst
 *    beim Versand an die Logistik abgezogen (`delivered_quantity`).
 *  - **Packliste**: die Ware ist schon in der Logistik, die Mustermenge wird
 *    direkt von der offenen Menge abgezogen (`quantity_production`).
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm({ quantity, location, note })
 *  - item: die Zeile (Wareneingang oder Packlisten-Position)
 *  - quantityLabel: Beschriftung der Bezugsmenge (Default "Ist-Menge")
 *  - hint: Hinweistext unter dem Mengenfeld
 *  - title, confirmLabel: Überschrift und Beschriftung des Bestätigen-Buttons.
 *    Aus der Packliste wird nicht gebucht, sondern beauftragt — die Menge sinkt
 *    erst, wenn Lager/Verpackung die Entnahme bestätigt.
 */
const SampleBookingModal = ({
  open,
  onClose,
  onConfirm,
  item,
  submitting = false,
  quantityLabel = 'Ist-Menge',
  hint = 'Wird beim Versand an die Logistik von der Liefermenge abgezogen.',
  title = 'Als Muster zurückbehalten',
  confirmLabel = 'Als Muster buchen',
}) => {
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

  // Wareneingang liefert `delivered_quantity`, die Packliste `quantity_production`.
  const received = item?.delivered_quantity ?? item?.quantity_production ?? 0;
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
            <FlaskConical className="h-5 w-5 text-[#86154B]" /> {title}
          </DialogTitle>
          <DialogDescription>
            <strong>{item?.article_name}</strong>
            {item?.variant_number ? ` · ${item.variant_number}` : ''}
            <br />
            {quantityLabel}: {received.toLocaleString('de-DE')} Stk.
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
            <p className="text-[11px] text-gray-500 mt-1">{hint}</p>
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
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default SampleBookingModal;
