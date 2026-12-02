import { useEffect, useState } from 'react';
import { useToast } from '../../hooks/use-toast';
import { firmenauftrittNeuLaden } from '../shared/firmenauftritt';

const INITIAL_FORM = {
  company_name: '',
  legal_form: '',
  brand_name: '',
  street: '',
  postal_code: '',
  city: '',
  country: 'Deutschland',
  phone: '',
  fax: '',
  email: '',
  invoice_email: '',
  website: '',
  terms_url: '',
  managing_director: '',
  tax_number: '',
  vat_id: '',
  tax_office: '',
  bank_name: '',
  iban: '',
  bic: '',
  commercial_register: '',
  commercial_register_number: '',
  logo_url: '',
  logo_data: '',
};

const MAX_LOGO_SIZE = 2 * 1024 * 1024; // 2MB

/**
 * Rumpf für `PUT /company-settings` – **ohne** Mailserver. Den pflegt
 * Einstellungen → E-Mail → Mailserver über einen eigenen Endpunkt
 * (CLAUDE.md §5.9a). Fehlt `smtp_host` im Rumpf, behält der Server den
 * gespeicherten; ginge er mit, überschriebe das Speichern der Firmendaten
 * einen inzwischen dort geänderten Server mit dem beim Laden gelesenen Stand.
 */
const MAILSERVER_FELDER = ['smtp_host', 'smtp_port'];

export const speicherRumpf = (formData) => Object.fromEntries(
  Object.entries(formData).filter(([feld]) => !MAILSERVER_FELDER.includes(feld)),
);

export function useCompanySettings(apiClient) {
  const { toast } = useToast();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [formData, setFormData] = useState(INITIAL_FORM);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const res = await apiClient.get('/company-settings');
        if (!cancelled) setFormData({ ...INITIAL_FORM, ...(res.data || {}) });
      } catch (err) {
        console.error('Error loading settings:', err);
        toast({
          title: 'Fehler',
          description: 'Einstellungen konnten nicht geladen werden',
          variant: 'destructive',
        });
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [apiClient, toast]);

  const updateField = (field, value) => setFormData((prev) => ({ ...prev, [field]: value }));

  const save = async () => {
    setSaving(true);
    try {
      const res = await apiClient.put('/company-settings', speicherRumpf(formData));
      setFormData({ ...INITIAL_FORM, ...(res.data || {}) });
      // Name und Logo in Seitenleiste & Co. sofort nachziehen.
      firmenauftrittNeuLaden();
      toast({ title: 'Erfolg', description: 'Unternehmenseinstellungen erfolgreich gespeichert' });
    } catch (err) {
      // Die Logo-Prüfung (AUDIT.md #111) antwortet mit 422 und einer Liste;
      // `apiClient` macht daraus bereits lesbaren Text.
      toast({
        title: 'Fehler',
        description: err.response?.data?.detail || 'Einstellungen konnten nicht gespeichert werden',
        variant: 'destructive',
      });
    } finally {
      setSaving(false);
    }
  };

  const uploadLogo = (file) => {
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      toast({ title: 'Fehler', description: 'Bitte wählen Sie eine Bilddatei aus', variant: 'destructive' });
      return;
    }
    if (file.size > MAX_LOGO_SIZE) {
      toast({ title: 'Fehler', description: 'Die Datei ist zu groß. Maximal 2MB erlaubt.', variant: 'destructive' });
      return;
    }
    setUploading(true);
    const reader = new FileReader();
    reader.onload = (e) => {
      setFormData((prev) => ({ ...prev, logo_data: e.target.result, logo_url: '' }));
      setUploading(false);
      toast({ title: 'Erfolg', description: 'Logo hochgeladen. Klicken Sie auf Speichern.' });
    };
    reader.onerror = () => {
      setUploading(false);
      toast({ title: 'Fehler', description: 'Logo konnte nicht gelesen werden', variant: 'destructive' });
    };
    reader.readAsDataURL(file);
  };

  const removeLogo = () => setFormData((prev) => ({ ...prev, logo_data: '', logo_url: '' }));
  const getLogoSrc = () => formData.logo_data || formData.logo_url || null;

  return {
    loading, saving, uploading,
    formData, updateField,
    save, uploadLogo, removeLogo, getLogoSrc,
  };
}
