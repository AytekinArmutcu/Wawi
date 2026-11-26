import React, { useEffect, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2 } from 'lucide-react';

/**
 * Schnellanlage eines Interessenten aus der Kundensuche von Verkaufsanfrage
 * und „Neues Angebot“ (seit 2026-11-26, CLAUDE.md §5.1b).
 *
 * Pflicht ist nur der Firmenname. Die Rechnungsanschrift ist optional; wer
 * eines ihrer Felder füllt, muss Straße, PLZ und Ort angeben – der Server
 * prüft dasselbe über `DeliveryAddressCreate` (422) und speichert sie als
 * `billing_address`. Ohne Anschrift geht der Aufruf wie bisher nur mit dem
 * Namen raus.
 */

const LEER = { street: '', postal_code: '', city: '', country: 'Deutschland' };

export function schnellanlageRumpf(firma, anschrift) {
  const company = (firma || '').trim();
  if (!company) return { fehler: 'Firmenname erforderlich' };
  const a = Object.fromEntries(Object.entries({ ...LEER, ...anschrift }).map(([k, v]) => [k, (v || '').trim()]));
  const angegeben = a.street || a.postal_code || a.city;
  if (!angegeben) return { rumpf: { company } };
  if (!a.street || !a.postal_code || !a.city) {
    return { fehler: 'Für die Anschrift bitte Straße, PLZ und Ort angeben – oder alle drei leer lassen.' };
  }
  return { rumpf: { company, billing_address: { ...a, country: a.country || 'Deutschland' } } };
}

export default function InteressentSchnellanlage({ open, firma, apiClient, toast, onClose, onCreated }) {
  const [name, setName] = useState(firma || '');
  const [anschrift, setAnschrift] = useState(LEER);
  const [fehler, setFehler] = useState('');
  const [speichert, setSpeichert] = useState(false);

  useEffect(() => {
    if (open) { setName(firma || ''); setAnschrift(LEER); setFehler(''); }
  }, [open, firma]);

  const feld = (key) => (e) => setAnschrift(prev => ({ ...prev, [key]: e.target.value }));

  const anlegen = async () => {
    const { rumpf, fehler: f } = schnellanlageRumpf(name, anschrift);
    if (f) { setFehler(f); return; }
    setSpeichert(true);
    try {
      const res = await apiClient.post('/customers/quick-create', rumpf);
      toast({ title: `Interessent "${res.data.company}" angelegt`, description: res.data.customer_number });
      onCreated(res.data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setFehler(typeof detail === 'string' ? detail : err.message);
    } finally {
      setSpeichert(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-md" data-testid="interessent-schnellanlage">
        <DialogHeader>
          <DialogTitle>Interessent anlegen</DialogTitle>
          <DialogDescription>
            Nur der Firmenname ist Pflicht. Mit Anschrift steht sie gleich auf dem Angebot.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div>
            <label className="form-label">Firma *</label>
            <Input className="form-input w-full" value={name} onChange={(e) => setName(e.target.value)}
              data-testid="schnellanlage-firma" />
          </div>
          <div>
            <label className="form-label">Straße</label>
            <Input className="form-input w-full" value={anschrift.street} onChange={feld('street')}
              data-testid="schnellanlage-strasse" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="form-label">PLZ</label>
              <Input className="form-input w-full" value={anschrift.postal_code} onChange={feld('postal_code')}
                data-testid="schnellanlage-plz" />
            </div>
            <div className="col-span-2">
              <label className="form-label">Ort</label>
              <Input className="form-input w-full" value={anschrift.city} onChange={feld('city')}
                data-testid="schnellanlage-ort" />
            </div>
          </div>
          <div>
            <label className="form-label">Land</label>
            <Input className="form-input w-full" value={anschrift.country} onChange={feld('country')}
              data-testid="schnellanlage-land" />
          </div>
          {fehler && <p className="text-sm text-red-600" data-testid="schnellanlage-fehler">{fehler}</p>}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>Abbrechen</Button>
          <Button type="button" onClick={anlegen} disabled={speichert} data-testid="schnellanlage-anlegen">
            {speichert && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}Anlegen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
