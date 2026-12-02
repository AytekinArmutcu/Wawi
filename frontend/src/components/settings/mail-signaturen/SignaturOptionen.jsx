import React, { useEffect, useState } from 'react';
import { useToast } from '../../../hooks/use-toast';
import { ladefehler } from '../../../utils/ladefehler';

/**
 * Schalter „Mitarbeiter dürfen im Profil eine eigene HTML-Signatur
 * verwenden“ (CLAUDE.md §5.9c, „Eigenes HTML“). Lädt über
 * `GET /mail-signature-options` und speichert **sofort** beim Umschalten
 * über `PUT` (nur Admins, der Server prüft das); scheitert das, springt der
 * Schalter zurück.
 */
const SignaturOptionen = ({ apiClient, istAdmin }) => {
  const { toast } = useToast();
  const [mitarbeiterHtml, setMitarbeiterHtml] = useState(false);
  const [geladen, setGeladen] = useState(false);
  const [speichern, setSpeichern] = useState(false);

  useEffect(() => {
    let abgebrochen = false;
    apiClient.get('/mail-signature-options')
      .then((res) => {
        if (abgebrochen) return;
        setMitarbeiterHtml(res.data?.mitarbeiter_html === true);
        setGeladen(true);
      })
      .catch(ladefehler(toast, 'Signatur-Optionen'));
    return () => { abgebrochen = true; };
  }, [apiClient, toast]);

  const umschalten = async (wert) => {
    if (!istAdmin) return;
    const vorher = mitarbeiterHtml;
    setMitarbeiterHtml(wert);
    setSpeichern(true);
    try {
      const res = await apiClient.put('/mail-signature-options', { mitarbeiter_html: wert });
      setMitarbeiterHtml(res.data?.mitarbeiter_html === true);
      toast({ title: 'Gespeichert' });
    } catch (err) {
      setMitarbeiterHtml(vorher);
      const detail = err?.response?.data?.detail;
      toast({
        title: 'Speichern fehlgeschlagen',
        description: typeof detail === 'string' ? detail : 'Die Einstellung konnte nicht gespeichert werden.',
        variant: 'destructive',
      });
    } finally {
      setSpeichern(false);
    }
  };

  return (
    <div className="card">
      <div className="card-body">
        <label htmlFor="signatur-option-mitarbeiter-html" className="flex items-center gap-2 text-sm font-medium text-gray-900">
          <input
            id="signatur-option-mitarbeiter-html"
            type="checkbox"
            checked={mitarbeiterHtml}
            onChange={(e) => umschalten(e.target.checked)}
            disabled={!istAdmin || !geladen || speichern}
            className="h-4 w-4 accent-[#86154B]"
            data-testid="signatur-option-mitarbeiter-html"
          />
          Mitarbeiter dürfen im Profil eine eigene HTML-Signatur verwenden
        </label>
        <p className="text-xs text-gray-500 mt-1 ml-6">
          Ihr HTML wird genauso streng bereinigt wie das der Abteilungen.
        </p>
      </div>
    </div>
  );
};

export default SignaturOptionen;
