import React, { useState } from 'react';
import { ArrowLeft, AlertTriangle, Trash2 } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { useToast } from '../../hooks/use-toast';

import { useConfirm } from '../../hooks/useConfirm';

/* Was nach dem Zurücksetzen entsteht (`seed_mode`, CLAUDE.md 5.16). Der
   Server nimmt daneben weiter `seed_data` an; beide gehen passend mit. */
export const RESET_MODI = [
  {
    wert: 'none',
    titel: 'Leer lassen',
    text: 'Die Datenbank wird komplett leer zurückgesetzt.',
    knopf: 'Reset ohne Daten',
    rueckfrage: 'Alle Geschäftsdaten werden unwiderruflich gelöscht! Die Datenbank wird komplett leer sein.',
  },
  {
    wert: 'basic',
    titel: 'Stammdaten-Beispiele',
    text: '5 Kunden, 5 Lieferanten und 5 Produkte werden als Beispieldaten erstellt.',
    knopf: 'Reset mit Beispieldaten',
    rueckfrage: 'Alle Geschäftsdaten werden gelöscht und durch Beispieldaten ersetzt!',
  },
  {
    wert: 'demo',
    titel: 'Vollständiger Demobestand',
    text: '12 Kunden, 6 Lieferanten, 8 Produkte und rund 30 Vorgänge durch die ganze Kette: '
      + 'Angebote, Bestellungen, Lager, Rechnungen, Mahnwesen. Vier Demo-Mitarbeiter werden '
      + 'angelegt. Dauert einige Sekunden.',
    knopf: 'Reset mit Demobestand',
    rueckfrage: 'Alle Geschäftsdaten werden gelöscht und durch den Demobestand ersetzt!',
  },
];

export const HINWEIS_ZUGAENGE_DEAKTIVIERT = 'Die Demo-Zugänge sind deaktiviert. Unter Einstellungen → '
  + 'Mitarbeiter ein Passwort setzen und aktivieren.';

const DatabaseSettingsPage = ({ apiClient }) => {
  const navigate = useNavigate();
  const confirm = useConfirm();
  const { toast } = useToast();
  const [confirmText, setConfirmText] = useState('');
  const [resetting, setResetting] = useState(false);
  const [result, setResult] = useState(null);
  const [modus, setModus] = useState('basic');
  const gewaehlt = RESET_MODI.find((m) => m.wert === modus);
  /* Der Server lehnt mit 409 ab, solange gebuchte Belege in der Datenbank
     stehen (AUDIT.md #18). Seine Meldung landet hier und schaltet den zweiten
     Schritt frei — die Aufzählung gehört vor Augen, nicht in einen Toast,
     der nach fünf Sekunden weg ist. */
  const [sperre, setSperre] = useState(null);
  const [sperrText, setSperrText] = useState('');

  const STARK = 'RESET-INCLUDING-INVOICES';

  const senden = async (bestaetigung) => {
    setResetting(true);
    try {
      const res = await apiClient.post('/settings/reset-database', {
        confirm: bestaetigung, seed_mode: modus, seed_data: modus !== 'none',
      });
      setResult(res.data);
      setConfirmText('');
      setSperre(null);
      setSperrText('');
      const hinweis = res.data.demo && res.data.demo.zugaenge_aktiv === false
        ? ` ${HINWEIS_ZUGAENGE_DEAKTIVIERT}` : '';
      toast({ title: "Datenbank zurückgesetzt", description: `${res.data.message}${hinweis}` });
    } catch (error) {
      const detail = error.response?.data?.detail;
      if (error.response?.status === 409 && typeof detail === 'string' && detail.includes(STARK)) {
        setSperre(detail);
        return;
      }
      toast({ title: "Fehler", description: detail || "Reset fehlgeschlagen", variant: "destructive" });
    } finally {
      setResetting(false);
    }
  };

  const handleReset = async () => {
    if (confirmText !== 'RESET') {
      toast({ title: "Fehler", description: "Bitte geben Sie RESET ein um zu bestätigen", variant: "destructive" });
      return;
    }
    if (!(await confirm(gewaehlt.rueckfrage))) return;
    await senden('RESET');
  };

  const handleTrotzdem = async () => {
    if (sperrText !== STARK) return;
    if (!(await confirm('Auch die gebuchten Belege werden gelöscht — einschließlich der bereits an DATEV übergebenen. Das lässt sich nur aus einer Sicherung zurückholen.'))) return;
    await senden(STARK);
  };

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center gap-4">
        <Button variant="ghost" onClick={() => navigate('/settings')}>
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <div>
          <h1 className="text-2xl font-bold">Datenbank</h1>
          <p className="text-gray-600">Datenbank-Verwaltung und Reset</p>
        </div>
      </div>

      <div className="card border-red-200">
        <div className="card-header bg-red-50">
          <h3 className="card-title flex items-center gap-2 text-red-800">
            <AlertTriangle className="h-5 w-5" />
            Datenbank zurücksetzen
          </h3>
        </div>
        <div className="card-body space-y-4">
          <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
            <p className="text-sm text-red-800 font-medium mb-2">Diese Aktion löscht alle Geschäftsdaten:</p>
            <ul className="text-sm text-red-700 space-y-1 ml-4 list-disc">
              <li>Kunden, Lieferanten, Produkte, Lager</li>
              <li>Verkaufsanfragen, Angebote, Einkaufsanfragen, Bestellungen</li>
              <li>Laufzettel, Rechnungen, Gutschriften</li>
              <li>Geschmückte Produkte, Sendungen, Picklisten</li>
              <li>Druckdaten der Kunden, Lagerware-Stammdaten, Versandprotokoll</li>
            </ul>
            <p className="text-sm text-red-800 font-medium mt-3">Folgende Daten bleiben erhalten:</p>
            <ul className="text-sm text-green-700 space-y-1 ml-4 list-disc">
              <li>Benutzer & Zugangsdaten</li>
              <li>Unternehmenseinstellungen</li>
              <li>Produkteinstellungen & Geschäftsregeln</li>
              <li>E-Mail-Vorlagen & Anlagen</li>
            </ul>
          </div>

          <div className="p-4 bg-gray-50 border border-gray-200 rounded-lg" data-testid="seed-data-toggle">
            <p id="reset-mode-titel" className="text-sm font-medium mb-3">Nach dem Zurücksetzen</p>
            <div className="space-y-3" role="radiogroup" aria-labelledby="reset-mode-titel">
              {RESET_MODI.map((m) => (
                <label key={m.wert} className="flex items-start gap-3 cursor-pointer">
                  <input
                    type="radio"
                    name="reset-mode"
                    value={m.wert}
                    checked={modus === m.wert}
                    onChange={() => setModus(m.wert)}
                    disabled={resetting}
                    className="h-4 w-4 mt-0.5 shrink-0 border-gray-300"
                    data-testid={`reset-mode-${m.wert}`}
                  />
                  <div>
                    <span className="text-sm font-medium text-gray-900">{m.titel}</span>
                    <p className="text-xs text-gray-500 mt-0.5">{m.text}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              Geben Sie <strong>RESET</strong> ein um zu bestätigen
            </label>
            <div className="flex gap-3">
              <Input
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                placeholder="RESET"
                className="max-w-xs"
                data-testid="reset-confirm-input"
              />
              <Button
                onClick={handleReset}
                disabled={resetting || confirmText !== 'RESET'}
                className="bg-red-600 hover:bg-red-700 text-white"
                data-testid="reset-confirm-btn"
              >
                <Trash2 className="h-4 w-4 mr-2" />
                {resetting
                  ? (modus === 'demo' ? 'Demobestand wird angelegt...' : 'Wird zurückgesetzt...')
                  : gewaehlt.knopf}
              </Button>
            </div>
          </div>

          {sperre && (
            <div className="p-4 bg-amber-50 border-2 border-amber-400 rounded-lg space-y-3" data-testid="reset-sperre">
              <div className="flex items-start gap-2">
                <AlertTriangle className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm font-semibold text-amber-900 mb-1">Es wurde nichts gelöscht.</p>
                  <p className="text-sm text-amber-800">{sperre}</p>
                </div>
              </div>
              <p className="text-sm text-amber-800">
                Diese Belege sind aufbewahrungspflichtig. Wenn sie trotzdem weg sollen,
                geben Sie <strong>{STARK}</strong> ein — und ziehen Sie vorher eine Sicherung.
              </p>
              <div className="flex gap-3">
                <Input
                  value={sperrText}
                  onChange={(e) => setSperrText(e.target.value)}
                  placeholder={STARK}
                  className="max-w-md"
                  data-testid="reset-sperre-input"
                />
                <Button
                  onClick={handleTrotzdem}
                  disabled={resetting || sperrText !== STARK}
                  className="bg-red-700 hover:bg-red-800 text-white"
                  data-testid="reset-sperre-btn"
                >
                  <Trash2 className="h-4 w-4 mr-2" />
                  Auch die Belege löschen
                </Button>
                <Button variant="ghost" onClick={() => { setSperre(null); setSperrText(''); }}>
                  Abbrechen
                </Button>
              </div>
            </div>
          )}

          {result && (
            <div className="p-4 bg-green-50 border border-green-200 rounded-lg">
              <p className="font-medium text-green-800 mb-2">{result.message}</p>
              {Object.entries(result.details || {}).length > 0 && (
                <div className="grid grid-cols-2 gap-1 text-sm text-green-700">
                  {Object.entries(result.details).map(([col, count]) => (
                    <div key={col}>{col}: {count} gelöscht</div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default DatabaseSettingsPage;
