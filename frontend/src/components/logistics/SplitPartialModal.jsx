import React, { useEffect, useState } from 'react';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../ui/dialog';
import { Button } from '../ui/button';
import { Checkbox } from '../ui/checkbox';
import { Input } from '../ui/input';
import { Loader2, Split, PackageCheck, FlaskConical } from 'lucide-react';

const REASONS = ['Lagerware', 'Muster', 'Teilbestellung'];

// Optionale Stammdaten-Felder. Keys passen zu `_INHERIT_FIELD_GROUPS` im Backend.
// Maße werden serverseitig immer übernommen und tauchen deshalb hier nicht auf.
const INHERIT_OPTIONS = [
  { key: 'order_number', label: 'Bestellnummer', default: true },
  { key: 'delivery_week', label: 'Liefer-KW + Jahr', default: false },
  { key: 'freight_group', label: 'Frachtgruppe / Paletten-Info', default: false },
  { key: 'urgent_flag', label: 'Eilig-Flag', default: false },
  { key: 'internal_notes', label: 'Interne Notizen', default: false },
  { key: 'references', label: 'Bezüge (AB / Laufzettel / Angebot / Bestellung)', default: true },
];

const defaultInheritState = () =>
  Object.fromEntries(INHERIT_OPTIONS.map((o) => [o.key, o.default]));

/**
 * Modal zur Konfiguration des automatischen Restposten-Splits beim
 * "An Verpackung senden". Wird nur geöffnet, wenn min. eine ausgewählte
 * Position eine Differenz (`quantity_packed < quantity_production`) hat.
 *
 * Props:
 *  - open (bool)
 *  - onClose ()
 *  - onConfirm(splitPayload | null)  -> null bedeutet "ohne Split senden"
 *  - partialItems (array): Positionen mit Differenz (für die Übersicht im Modal)
 *  - totalItemCount (int): Gesamtzahl der zu sendenden Positionen
 *  - submitting (bool)
 */
const SplitPartialModal = ({
  open,
  onClose,
  onConfirm,
  partialItems = [],
  totalItemCount = 0,
  submitting = false,
  defaultReason = 'Teilbestellung',
}) => {
  const [reason, setReason] = useState(defaultReason);
  const [inheritState, setInheritState] = useState(defaultInheritState);
  const [sampleLocation, setSampleLocation] = useState('');
  const [sampleNote, setSampleNote] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  // Reset on transition closed -> open (ohne Side-Effect im useEffect).
  if (open && !lastOpen) {
    setReason(defaultReason);
    setInheritState(defaultInheritState());
    setSampleLocation('');
    setSampleNote('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  // Bei "Muster" wird kein Restposten angelegt – die Differenz geht ins
  // Musterlager. Die Vererbungs-Optionen haben dann keinen Adressaten.
  const isSample = reason === 'Muster';
  const totalRest = partialItems.reduce(
    (sum, it) => sum + Math.max(0, (it.quantity_production || 0) - (it.quantity_packed || 0)),
    0,
  );

  const toggle = (key) =>
    setInheritState((prev) => ({ ...prev, [key]: !prev[key] }));

  const handleSplit = async () => {
    if (isSample) {
      await onConfirm({
        reason,
        inherit_fields: [],
        sample_location: sampleLocation.trim() || null,
        sample_note: sampleNote.trim() || null,
      });
      return;
    }
    const inherit_fields = Object.entries(inheritState)
      .filter(([, v]) => v)
      .map(([k]) => k);
    await onConfirm({ reason, inherit_fields });
  };

  const handleSendWithoutSplit = async () => {
    await onConfirm(null);
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-lg" data-testid="split-partial-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            {isSample
              ? <FlaskConical className="h-5 w-5 text-[#86154B]" />
              : <Split className="h-5 w-5 text-[#86154B]" />}
            {isSample ? 'Differenz als Muster buchen?' : 'Restposten anlegen?'}
          </DialogTitle>
          <DialogDescription>
            <strong>{partialItems.length}</strong> der <strong>{totalItemCount}</strong> Positionen
            {partialItems.length === 1 ? ' wird' : ' werden'} nur teilweise verpackt.
            {isSample
              ? ' Die Differenz wird ins Musterlager gebucht.'
              : partialItems.length === 1
                ? ' Die Differenz kann automatisch als neuer Restposten in der Packliste angelegt werden.'
                : ' Die Differenzen können automatisch als neue Restposten in der Packliste angelegt werden.'}
          </DialogDescription>
        </DialogHeader>

        {/* Übersicht der Diffs */}
        <div className="max-h-32 overflow-y-auto border rounded text-xs bg-gray-50 p-2 space-y-1">
          {partialItems.map((it) => (
            <div key={it.id} className="flex justify-between gap-3" data-testid={`split-row-${it.id}`}>
              <span className="font-medium truncate">
                {it.order_number || '—'} · {it.article_name || '—'}
              </span>
              <span className="tabular-nums text-gray-600 whitespace-nowrap">
                {it.quantity_packed}/{it.quantity_production} → Rest <strong>{it.quantity_production - it.quantity_packed}</strong>
              </span>
            </div>
          ))}
        </div>

        {/* Grund */}
        <div className="space-y-2 pt-2">
          <label className="text-xs font-medium text-gray-600">Grund für den Restposten</label>
          <div className="flex gap-4">
            {REASONS.map((r) => (
              <label key={r} className="flex items-center gap-2 text-sm cursor-pointer">
                <input
                  type="radio"
                  name="split-reason"
                  value={r}
                  checked={reason === r}
                  onChange={() => setReason(r)}
                  data-testid={`split-reason-${r}`}
                />
                {r}
              </label>
            ))}
          </div>
        </div>

        {/* Muster: Buchung ins Musterlager statt Restposten */}
        {isSample ? (
          <div className="space-y-3 pt-2" data-testid="split-sample-block">
            <div className="rounded-md border border-[#86154B]/30 bg-[#86154B]/5 p-3 text-xs text-gray-700">
              <div className="flex items-start gap-2">
                <FlaskConical className="h-4 w-4 text-[#86154B] flex-shrink-0 mt-0.5" />
                <div>
                  <strong>{totalRest.toLocaleString('de-DE')} Stk.</strong> werden ins
                  Musterlager gebucht (Stammdaten → Muster). Es entsteht{' '}
                  <strong>kein Restposten</strong> in der Packliste — die Ware geht nicht
                  an den Kunden, genau wie beim Zurückbehalten im Wareneingang.
                </div>
              </div>
            </div>

            <div>
              <label className="text-xs font-medium text-gray-600">Lagerplatz (optional)</label>
              <Input
                value={sampleLocation}
                onChange={(e) => setSampleLocation(e.target.value)}
                placeholder="z. B. Regal B / Fach 3"
                data-testid="split-sample-location"
              />
              <p className="text-[11px] text-gray-500 mt-1">
                Wird nur gesetzt, wenn das Muster noch keinen Lagerplatz hat.
              </p>
            </div>

            <div>
              <label className="text-xs font-medium text-gray-600">Notiz (optional)</label>
              <Input
                value={sampleNote}
                onChange={(e) => setSampleNote(e.target.value)}
                placeholder="z. B. Muster für Messe"
                data-testid="split-sample-note"
              />
            </div>
          </div>
        ) : (
          /* Inheritance Checkboxes */
          <div className="space-y-2 pt-2">
            <label className="text-xs font-medium text-gray-600">Welche Stammdaten sollen übernommen werden?</label>
            <div className="grid grid-cols-1 gap-1.5">
              {INHERIT_OPTIONS.map((opt) => {
                const id = `split-inherit-${opt.key}`;
                return (
                  <div key={opt.key} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      id={id}
                      checked={inheritState[opt.key]}
                      onCheckedChange={() => toggle(opt.key)}
                      data-testid={`split-inherit-${opt.key}`}
                      className="h-4 w-4 border-2 border-gray-400 bg-white data-[state=checked]:bg-[#86154B] data-[state=checked]:border-[#86154B] data-[state=checked]:text-white"
                    />
                    <label htmlFor={id} className="cursor-pointer select-none">
                      {opt.label}
                    </label>
                  </div>
                );
              })}
            </div>
            <p className="text-[11px] text-gray-500 italic">
              Kunde, Artikel und Maße werden immer übernommen.
            </p>
          </div>
        )}

        <DialogFooter className="gap-2 flex-wrap">
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="split-cancel">
            Abbrechen
          </Button>
          <Button
            variant="outline"
            onClick={handleSendWithoutSplit}
            disabled={submitting}
            data-testid="split-send-without"
          >
            <PackageCheck className="h-4 w-4 mr-1" /> Senden ohne Split
          </Button>
          <Button
            onClick={handleSplit}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="split-confirm"
          >
            {submitting
              ? <Loader2 className="h-4 w-4 mr-1 animate-spin" />
              : isSample
                ? <FlaskConical className="h-4 w-4 mr-1" />
                : <Split className="h-4 w-4 mr-1" />}
            {isSample ? 'Senden & ins Musterlager' : 'Senden & Restposten anlegen'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default SplitPartialModal;
