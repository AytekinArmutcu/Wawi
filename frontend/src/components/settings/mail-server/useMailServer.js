import { useEffect, useState } from 'react';
import { useToast } from '../../../hooks/use-toast';
import { ladefehler } from '../../../utils/ladefehler';

/** Werte aus der Server-Antwort in den Formularzustand. */
export const ausServer = (daten) => ({
  smtp_host: daten?.smtp_host || '',
  smtp_port: Number(daten?.smtp_port) || 587,
});

/**
 * Rumpf für `PUT /company-settings/mail-server`: Host getrimmt (leer = aus),
 * Port als Zahl. Ohne Host verwirft der Server den Port ohnehin.
 */
export const mailServerRumpf = (form) => ({
  smtp_host: (form.smtp_host || '').trim(),
  smtp_port: Number(form.smtp_port) || 587,
});

/**
 * Mailserver für das eigene Postfach (CLAUDE.md §5.9a) – eigenständig
 * gespeichert, getrennt von den Firmendaten. Gelesen wird über
 * `GET /company-settings`, genutzt werden nur `smtp_host` und `smtp_port`.
 */
export function useMailServer({ apiClient, istAdmin }) {
  const { toast } = useToast();
  const [laden, setLaden] = useState(true);
  const [speichern, setSpeichern] = useState(false);
  const [gespeichert, setGespeichert] = useState(ausServer(null));
  const [form, setForm] = useState(ausServer(null));

  useEffect(() => {
    let abgebrochen = false;
    apiClient.get('/company-settings')
      .then((res) => {
        if (abgebrochen) return;
        const werte = ausServer(res.data);
        setGespeichert(werte);
        setForm(werte);
      })
      .catch(ladefehler(toast, 'Mailserver-Einstellungen'))
      .finally(() => { if (!abgebrochen) setLaden(false); });
    return () => { abgebrochen = true; };
  }, [apiClient, toast]);

  const setFeld = (feld, wert) => setForm((vorher) => ({ ...vorher, [feld]: wert }));

  const rumpf = mailServerRumpf(form);
  const vorher = mailServerRumpf(gespeichert);
  const geaendert = rumpf.smtp_host !== vorher.smtp_host
    || (!!rumpf.smtp_host && rumpf.smtp_port !== vorher.smtp_port);

  const speichernAusfuehren = async () => {
    if (!istAdmin || !geaendert || speichern) return;
    setSpeichern(true);
    try {
      const res = await apiClient.put('/company-settings/mail-server', rumpf);
      const werte = ausServer(res.data);
      setGespeichert(werte);
      setForm(werte);
      toast({ title: 'Erfolg', description: 'Mailserver gespeichert' });
    } catch (err) {
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Mailserver konnte nicht gespeichert werden',
        variant: 'destructive',
      });
    } finally {
      setSpeichern(false);
    }
  };

  return { laden, speichern, form, setFeld, geaendert, speichernAusfuehren };
}
