import React, { useEffect, useState } from 'react';
import { Lock } from 'lucide-react';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '../../ui/dialog';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Switch } from '../../ui/switch';
import { VORGANG_EINTRAEGE } from './ordnerArten';

const STANDARDFARBE = '#3B82F6';

const ARTEN = [
  { wert: null, label: 'Kein' },
  { wert: 'status', label: 'Belegstatus' },
  { wert: 'vorgang', label: 'Vorgangsstand' },
];

/** Formularzustand aus einem Ordner (oder leer für „Neuer Ordner"). */
export function formularAus(ordner) {
  const art = ordner?.regel_art === 'status' || ordner?.regel_art === 'vorgang'
    ? ordner.regel_art : null;
  const werte = Array.isArray(ordner?.regel_werte) ? ordner.regel_werte : [];
  return {
    name: ordner?.name || '',
    color: ordner?.color || STANDARDFARBE,
    is_public: Boolean(ordner?.is_public),
    regel_art: art,
    // Je Art eigene Werte: wer zwischen Status und Vorgang hin- und
    // herschaltet, verliert seine Häkchen nicht.
    werte: { status: art === 'status' ? werte : [], vorgang: art === 'vorgang' ? werte : [] },
    ausblenden: Boolean(ordner?.ausblenden),
  };
}

/**
 * Der Rumpf für `POST`/`PUT /<pfad>`. `regel_art`, `regel_werte` und
 * `ausblenden` gehen **immer** mit; eine Regel ohne Werte griffe nie und geht
 * als „keine Regel" (`null`) hinaus.
 */
export function rumpfAus(form) {
  const werte = form.regel_art ? (form.werte[form.regel_art] || []) : [];
  const mitRegel = Boolean(form.regel_art) && werte.length > 0;
  return {
    name: form.name.trim(),
    color: form.color,
    is_public: form.is_public,
    regel_art: mitRegel ? form.regel_art : null,
    regel_werte: mitRegel ? werte : [],
    ausblenden: form.ausblenden,
  };
}

/**
 * Ordner anlegen oder bearbeiten (seit 2026-12-02): Name, Farbe, „Für alle
 * sichtbar", die Regel „Automatisch einsortieren" und „In „Alle" ausblenden".
 * Löschen steht nur beim Bearbeiten und fragt über `useConfirm` nach.
 *
 * Die Stufen Berechnet, Überfällig und Bezahlt sind nur mit „Buchhaltung
 * ansehen" wählbar - ohne das Recht liefert der Server sie nie
 * (`vorgang.NUR_BUCHHALTUNG`). Schon gesetzte bleiben angehakt und gehen
 * unverändert mit.
 */
export function OrdnerDialog({ ordner }) {
  const { dialog, dialogSchliessen, speichern, loeschen, art, mitBuchhaltung } = ordner;
  const offen = Boolean(dialog);
  const bestehend = dialog?.ordner || null;
  const [form, setForm] = useState(() => formularAus(bestehend));
  const [speichert, setSpeichert] = useState(false);

  useEffect(() => {
    if (offen) setForm(formularAus(bestehend));
  }, [offen, bestehend]);

  const setze = (feld, wert) => setForm((f) => ({ ...f, [feld]: wert }));

  const umschalten = (eintrag) => {
    const regelArt = form.regel_art;
    setForm((f) => {
      const jetzt = f.werte[regelArt] || [];
      const an = eintrag.werte.every((w) => jetzt.includes(w));
      const neu = an
        ? jetzt.filter((w) => !eintrag.werte.includes(w))
        : [...jetzt, ...eintrag.werte.filter((w) => !jetzt.includes(w))];
      return { ...f, werte: { ...f.werte, [regelArt]: neu } };
    });
  };

  const absenden = async () => {
    if (!form.name.trim()) return;
    setSpeichert(true);
    try {
      await speichern(rumpfAus(form));
    } finally {
      setSpeichert(false);
    }
  };

  const eintraege = form.regel_art === 'status' ? art.status
    : form.regel_art === 'vorgang' ? VORGANG_EINTRAEGE : [];
  const gesetzt = form.regel_art ? (form.werte[form.regel_art] || []) : [];
  const gesperrteDabei = form.regel_art === 'vorgang' && !mitBuchhaltung;

  return (
    <Dialog open={offen} onOpenChange={(o) => { if (!o) dialogSchliessen(); }}>
      <DialogContent className="max-w-xl" data-testid="folder-modal">
        <DialogHeader>
          <DialogTitle>{bestehend ? 'Ordner bearbeiten' : 'Neuer Ordner'}</DialogTitle>
          <DialogDescription className="sr-only">
            Name, Farbe, Sichtbarkeit und automatische Einsortierung des Ordners
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <label className="form-label" htmlFor="ordner-name">Ordner-Name</label>
            <Input
              id="ordner-name"
              value={form.name}
              onChange={(e) => setze('name', e.target.value)}
              placeholder="z.B. Wichtig, Großkunden, Q1 2026"
              data-testid="folder-name-input"
            />
          </div>
          <div>
            <label className="form-label" htmlFor="ordner-farbe">Farbe</label>
            <input
              id="ordner-farbe"
              type="color"
              value={form.color}
              onChange={(e) => setze('color', e.target.value)}
              className="h-10 w-full rounded border cursor-pointer"
              data-testid="folder-color-input"
            />
          </div>
          <label className="flex items-center gap-2 cursor-pointer select-none text-sm">
            <input
              type="checkbox"
              checked={form.is_public}
              onChange={(e) => setze('is_public', e.target.checked)}
              className="h-4 w-4 accent-[#86154B]"
              data-testid="folder-is-public-input"
            />
            <span>Für alle sichtbar</span>
          </label>

          <div className="border-t pt-4 space-y-3" data-testid="ordner-regel">
            <p className="text-sm font-semibold text-gray-800">Automatisch einsortieren</p>
            <div className="inline-flex rounded-lg border overflow-hidden" role="radiogroup" aria-label="Regel">
              {ARTEN.map(({ wert, label }) => {
                const aktiv = form.regel_art === wert;
                return (
                  <button
                    key={label}
                    type="button"
                    role="radio"
                    aria-checked={aktiv}
                    onClick={() => setze('regel_art', wert)}
                    className={`px-3 py-1.5 text-sm ${aktiv ? 'bg-[#86154B] text-white' : 'bg-white text-gray-700 hover:bg-gray-50'}`}
                    data-testid={`ordner-regel-art-${wert || 'kein'}`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            {form.regel_art && (
              <>
                <div className="grid grid-cols-3 gap-2" data-testid="ordner-regel-werte">
                  {eintraege.map((e) => {
                    const an = e.werte.every((w) => gesetzt.includes(w));
                    const gesperrt = Boolean(e.nurBuchhaltung) && !mitBuchhaltung;
                    return (
                      <label
                        key={e.werte.join('+')}
                        className={`flex items-center gap-2 text-sm select-none ${gesperrt ? 'text-gray-400 cursor-not-allowed' : 'cursor-pointer'}`}
                      >
                        <input
                          type="checkbox"
                          checked={an}
                          disabled={gesperrt}
                          onChange={() => umschalten(e)}
                          className="h-4 w-4 accent-[#86154B]"
                          data-testid={`ordner-regel-wert-${e.werte[0]}`}
                        />
                        <span>{e.label}</span>
                        {gesperrt && <Lock className="h-3 w-3" aria-label="gesperrt" />}
                      </label>
                    );
                  })}
                </div>
                {gesperrteDabei && (
                  <p className="text-xs text-gray-500 flex items-center gap-1" data-testid="ordner-buchhaltung-hinweis">
                    <Lock className="h-3 w-3" />
                    Diese Stufen setzen das Recht „Buchhaltung ansehen“ voraus.
                  </p>
                )}
                <p className="text-xs text-gray-500">
                  {form.regel_art === 'status'
                    ? `${art.belege} ohne eigenen Ordner mit diesem Status erscheinen hier.`
                    : `${art.belege} ohne eigenen Ordner, deren Vorgang so weit ist, erscheinen hier.`}
                </p>
              </>
            )}
          </div>

          <div className="border-t pt-4 flex items-start justify-between gap-4">
            <div>
              <label htmlFor="ordner-ausblenden" className="text-sm font-medium text-gray-800 cursor-pointer">
                In „Alle“ ausblenden
              </label>
              <p className="text-xs text-gray-500">
                Die Belege bleiben über diesen Ordner und die Suche erreichbar.
              </p>
            </div>
            <Switch
              id="ordner-ausblenden"
              checked={form.ausblenden}
              onCheckedChange={(v) => setze('ausblenden', Boolean(v))}
              className="data-[state=checked]:bg-[#86154B]"
              data-testid="ordner-ausblenden-schalter"
            />
          </div>
        </div>

        <DialogFooter className="flex flex-row items-center sm:justify-between gap-2">
          <div>
            {bestehend && (
              <Button
                type="button"
                variant="ghost"
                className="text-red-600 hover:text-red-700"
                onClick={() => loeschen(bestehend)}
                data-testid={`folder-delete-${bestehend.id}`}
              >
                Ordner löschen
              </Button>
            )}
          </div>
          <div className="flex gap-2">
            <Button type="button" variant="outline" onClick={dialogSchliessen}>Abbrechen</Button>
            <Button
              type="button"
              onClick={absenden}
              disabled={speichert || !form.name.trim()}
              data-testid="folder-create-btn"
            >
              Speichern
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default OrdnerDialog;
