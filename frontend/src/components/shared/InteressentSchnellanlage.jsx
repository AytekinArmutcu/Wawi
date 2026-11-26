import React, { useEffect, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../ui/dialog';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Loader2 } from 'lucide-react';
import { CONTACT_FUNCTIONS } from './contactLabels';

/**
 * Schnellanlage eines Interessenten aus der Kundensuche von Verkaufsanfrage
 * und „Neues Angebot“ (seit 2026-11-26, CLAUDE.md §5.1b).
 *
 * Pflicht ist nur der Firmenname. Die Rechnungsanschrift ist optional; wer
 * eines ihrer Felder füllt, muss Straße, PLZ und Ort angeben – der Server
 * prüft dasselbe über `DeliveryAddressCreate` (422) und speichert sie als
 * `billing_address`. Ohne Anschrift geht der Aufruf wie bisher nur mit dem
 * Namen raus.
 *
 * Optional ein Ansprechpartner (seit 2026-11-26): Vorname, Nachname, E-Mail,
 * Telefon, Funktion (Vorgabe „Einkäufer“ – wer bei einem Interessenten anfragt,
 * kauft meist ein). Er entsteht nur mit mindestens einem Namen; der Server
 * prüft ihn über `ContactPersonCreate` und schreibt den Namen zusätzlich an
 * den Kunden („z.Hd.“ auf dem Angebot).
 */

const LEER = { street: '', postal_code: '', city: '', country: 'Deutschland' };
export const KONTAKT_LEER = { first_name: '', last_name: '', email: '', phone: '', function: 'buyer' };

const getrimmt = (objekt) =>
  Object.fromEntries(Object.entries(objekt).map(([k, v]) => [k, (v || '').trim()]));

export function schnellanlageRumpf(firma, anschrift, kontakt = {}) {
  const company = (firma || '').trim();
  if (!company) return { fehler: 'Firmenname erforderlich' };
  const rumpf = { company };
  const a = getrimmt({ ...LEER, ...anschrift });
  if (a.street || a.postal_code || a.city) {
    if (!a.street || !a.postal_code || !a.city) {
      return { fehler: 'Für die Anschrift bitte Straße, PLZ und Ort angeben – oder alle drei leer lassen.' };
    }
    rumpf.billing_address = { ...a, country: a.country || 'Deutschland' };
  }
  const k = getrimmt({ ...KONTAKT_LEER, ...kontakt });
  if (k.first_name || k.last_name) {
    rumpf.contact = {
      first_name: k.first_name, last_name: k.last_name, function: k.function || 'buyer',
      email: k.email || null, phone: k.phone || null,
    };
  } else if (k.email || k.phone) {
    return { fehler: 'Für den Ansprechpartner bitte einen Namen angeben – oder E-Mail und Telefon leer lassen.' };
  }
  return { rumpf };
}

export default function InteressentSchnellanlage({ open, firma, apiClient, toast, onClose, onCreated }) {
  const [name, setName] = useState(firma || '');
  const [anschrift, setAnschrift] = useState(LEER);
  const [kontakt, setKontakt] = useState(KONTAKT_LEER);
  const [fehler, setFehler] = useState('');
  const [speichert, setSpeichert] = useState(false);

  useEffect(() => {
    if (open) { setName(firma || ''); setAnschrift(LEER); setKontakt(KONTAKT_LEER); setFehler(''); }
  }, [open, firma]);

  const feld = (key) => (e) => setAnschrift(prev => ({ ...prev, [key]: e.target.value }));
  const kontaktFeld = (key) => (e) => setKontakt(prev => ({ ...prev, [key]: e.target.value }));

  const anlegen = async () => {
    const { rumpf, fehler: f } = schnellanlageRumpf(name, anschrift, kontakt);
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
      <DialogContent className="sm:max-w-md max-h-[90vh] overflow-y-auto" data-testid="interessent-schnellanlage">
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
          <p className="text-sm font-medium text-gray-700 pt-1">Ansprechpartner (optional)</p>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="form-label">Vorname</label>
              <Input className="form-input w-full" value={kontakt.first_name} onChange={kontaktFeld('first_name')}
                data-testid="schnellanlage-vorname" />
            </div>
            <div>
              <label className="form-label">Nachname</label>
              <Input className="form-input w-full" value={kontakt.last_name} onChange={kontaktFeld('last_name')}
                data-testid="schnellanlage-nachname" />
            </div>
            <div>
              <label className="form-label">E-Mail</label>
              <Input type="email" className="form-input w-full" value={kontakt.email} onChange={kontaktFeld('email')}
                data-testid="schnellanlage-email" />
            </div>
            <div>
              <label className="form-label">Telefon</label>
              <Input className="form-input w-full" value={kontakt.phone} onChange={kontaktFeld('phone')}
                data-testid="schnellanlage-telefon" />
            </div>
          </div>
          <div>
            <label className="form-label">Funktion</label>
            <select className="form-input w-full" value={kontakt.function} onChange={kontaktFeld('function')}
              data-testid="schnellanlage-funktion">
              {CONTACT_FUNCTIONS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
            </select>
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
