import React, { useState } from 'react';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Clock, Loader2 } from 'lucide-react';

/** Liefert ISO-Local-String für `datetime-local` Input (ohne Sekunden, ohne TZ). */
const toLocalInputValue = (date) => {
  const pad = (n) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
};

/** Default-Wert: morgen 08:00 Uhr lokal. */
const getDefaultScheduled = () => {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(8, 0, 0, 0);
  return toLocalInputValue(d);
};

/**
 * Modal zum geplanten Senden von Packlisten-Positionen an die Verpackung.
 * Sammelt Datum + Uhrzeit und übergibt einen ISO-String an `onConfirm`.
 *
 * Wird über `open` gesteuert; bei jedem Öffnen wird das Modal frisch gemountet
 * (via `key={open}` in der Eltern-Komponente nicht nötig, da der State über
 * den lazy-Initializer immer ein frisches Default ableitet).
 */
const ScheduledSendModal = ({ open, onClose, onConfirm, count = 0, submitting = false }) => {
  const [value, setValue] = useState(() => getDefaultScheduled());
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset value/error when modal transitions closed -> open (without side-effect in useEffect).
  if (open && !lastOpen) {
    setValue(getDefaultScheduled());
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  const handleConfirm = async () => {
    if (!value) {
      setError('Bitte Datum und Uhrzeit wählen.');
      return;
    }
    const dt = new Date(value);
    if (Number.isNaN(dt.getTime())) {
      setError('Ungültiges Datum.');
      return;
    }
    if (dt.getTime() <= Date.now()) {
      setError('Zeitpunkt muss in der Zukunft liegen.');
      return;
    }
    setError('');
    await onConfirm(dt.toISOString());
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="scheduled-send-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Clock className="h-5 w-5 text-[#86154B]" /> Geplant an Kommissionierung senden
          </DialogTitle>
          <DialogDescription>
            {count > 0
              ? `${count} Position${count === 1 ? '' : 'en'} werden zum gewählten Zeitpunkt automatisch an die Kommissionierung übergeben.`
              : 'Position wird zum gewählten Zeitpunkt automatisch an die Kommissionierung übergeben.'}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-2 py-2">
          <label className="text-xs font-medium text-gray-600">Datum & Uhrzeit</label>
          <Input
            type="datetime-local"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            data-testid="scheduled-send-datetime"
          />
          {error && <p className="text-xs text-red-600" data-testid="scheduled-send-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="scheduled-send-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="scheduled-send-confirm"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Clock className="h-4 w-4 mr-1" />}
            Planen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default ScheduledSendModal;
