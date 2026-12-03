import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useToast } from '../../../hooks/use-toast';
import { useConfirm } from '../../../hooks/useConfirm';
import { ladefehler } from '../../../utils/ladefehler';

/**
 * Zustand der Seite „E-Mail-Signaturen“ (CLAUDE.md §5.9c, „Mail-Signaturen“).
 *
 * Drei Firmensignaturen (einkauf, verkauf, buchhaltung). Je gewählter
 * Signatur ein Formularstand; Speichern über `PUT /mail-signatures/{key}`,
 * die Vorschau über `POST /mail-signatures/{key}/preview` mit dem
 * **ungespeicherten** Stand.
 *
 * Das Logo geht nur mit, wenn es geändert wurde (neues Bild oder `null` zum
 * Entfernen) – sonst gingen bei jedem Speichern bis zu 500 KB hoch.
 */

export const SPRACHEN = ['de', 'en', 'tr'];
export const TEXTFELDER = ['firma', 'telefon', 'email', 'website', 'anschrift', 'zusatz'];

/** Längengrenzen wie im Server (`models/mail_signatur.py`). */
export const GRENZEN = {
  bezeichnung: 120,
  firma: 200,
  telefon: 60,
  email: 320,
  website: 200,
  anschrift: 300,
  zusatz: 1000,
};

export const LOGO_TYPEN = ['image/png', 'image/jpeg', 'image/gif'];
export const MAX_LOGO_BYTES = 500 * 1024;
export const VORSCHAU_VERZOEGERUNG = 400;

/** Formularstand aus einem Listeneintrag. */
export const formAus = (eintrag) => ({
  aktiv: !!eintrag?.aktiv,
  mit_person: !!eintrag?.mit_person,
  bezeichnung: {
    de: eintrag?.bezeichnung?.de || '',
    en: eintrag?.bezeichnung?.en || '',
    tr: eintrag?.bezeichnung?.tr || '',
  },
  firma: eintrag?.firma || '',
  telefon: eintrag?.telefon || '',
  email: eintrag?.email || '',
  website: eintrag?.website || '',
  anschrift: eintrag?.anschrift || '',
  zusatz: eintrag?.zusatz || '',
  logo_data: eintrag?.logo_data || null,
  // Eigenes HTML (CLAUDE.md §5.9c, „Eigenes HTML“): Modus und gespeichertes,
  // bereinigtes HTML. Die Felder oben bleiben auch im Modus `html` erhalten –
  // sie liefern die Werte der Platzhalter.
  modus: eintrag?.modus === 'html' ? 'html' : 'felder',
  html: eintrag?.html || '',
});

/** Rumpf für PUT und Vorschau; `logo_data` nur bei geändertem Logo. */
export const rumpfAus = (form, logoGeaendert) => {
  const rumpf = {
    aktiv: form.aktiv,
    mit_person: form.mit_person,
    bezeichnung: { ...form.bezeichnung },
    modus: form.modus,
    html: form.html,
  };
  TEXTFELDER.forEach((feld) => { rumpf[feld] = form[feld]; });
  if (logoGeaendert) rumpf.logo_data = form.logo_data || null;
  return rumpf;
};

const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/** Datei als Data-URL lesen. */
const alsDataUrl = (datei) => new Promise((resolve, reject) => {
  const leser = new FileReader();
  leser.onload = () => resolve(leser.result);
  leser.onerror = () => reject(leser.error);
  leser.readAsDataURL(datei);
});

export function useMailSignaturen({ apiClient, istAdmin }) {
  const { toast } = useToast();
  const confirm = useConfirm();

  const [liste, setListe] = useState([]);
  const [laden, setLaden] = useState(true);
  const [gewaehlt, setGewaehlt] = useState(null);
  const [form, setForm] = useState(null);
  const [logoGeaendert, setLogoGeaendert] = useState(false);
  const [speichern, setSpeichern] = useState(false);
  const [sprache, setSprache] = useState('de');
  const [vorschauHtml, setVorschauHtml] = useState('');
  const [vorschauFehler, setVorschauFehler] = useState('');
  const [vorschauLaedt, setVorschauLaedt] = useState(false);
  // Was die Bereinigung entfernt hat – aus der letzten Vorschau bzw. dem
  // letzten Speichern. Die Meldung des Speicherns bleibt stehen, bis der
  // Nutzer wieder etwas ändert (die Vorschau danach meldet für das schon
  // bereinigte HTML nichts mehr).
  const [entferntVorschau, setEntferntVorschau] = useState([]);
  const [entferntGespeichert, setEntferntGespeichert] = useState([]);
  const vorschauZaehler = useRef(0);

  const eintrag = useMemo(
    () => liste.find((s) => s.key === gewaehlt) || null,
    [liste, gewaehlt],
  );

  useEffect(() => {
    let abgebrochen = false;
    apiClient.get('/mail-signatures')
      .then((res) => {
        if (abgebrochen) return;
        const daten = Array.isArray(res.data) ? res.data : [];
        setListe(daten);
        if (daten.length) {
          setGewaehlt(daten[0].key);
          setForm(formAus(daten[0]));
          setLogoGeaendert(false);
        }
      })
      .catch(ladefehler(toast, 'E-Mail-Signaturen'))
      .finally(() => { if (!abgebrochen) setLaden(false); });
    return () => { abgebrochen = true; };
  }, [apiClient, toast]);

  const geaendert = useMemo(() => {
    if (!form || !eintrag) return false;
    if (logoGeaendert) return true;
    const { logo_data: _a, ...ohneLogo } = form;
    const { logo_data: _b, ...gespeichert } = formAus(eintrag);
    return !gleich(ohneLogo, gespeichert);
  }, [form, eintrag, logoGeaendert]);

  const waehlen = useCallback(async (key) => {
    if (key === gewaehlt) return;
    if (geaendert) {
      const ok = await confirm({
        title: 'Signatur wechseln',
        description: 'Ungespeicherte Änderungen verwerfen?',
        confirmText: 'Verwerfen',
        destructive: true,
      });
      if (!ok) return;
    }
    const neu = liste.find((s) => s.key === key);
    if (!neu) return;
    setGewaehlt(key);
    setForm(formAus(neu));
    setLogoGeaendert(false);
    setEntferntVorschau([]);
    setEntferntGespeichert([]);
  }, [gewaehlt, geaendert, confirm, liste]);

  const setFeld = useCallback((feld, wert) => {
    setForm((f) => (f ? { ...f, [feld]: wert } : f));
    setEntferntGespeichert([]);
  }, []);

  const setBezeichnung = useCallback((code, wert) => {
    setForm((f) => (f ? { ...f, bezeichnung: { ...f.bezeichnung, [code]: wert } } : f));
    setEntferntGespeichert([]);
  }, []);

  const logoWaehlen = useCallback(async (datei) => {
    if (!datei) return false;
    if (!LOGO_TYPEN.includes(datei.type) || datei.size > MAX_LOGO_BYTES) {
      toast({ title: 'Logo abgelehnt', description: 'Nur PNG, JPEG oder GIF bis 500 KB.', variant: 'destructive' });
      return false;
    }
    try {
      const url = await alsDataUrl(datei);
      setForm((f) => (f ? { ...f, logo_data: url } : f));
      setLogoGeaendert(true);
      return true;
    } catch (err) {
      console.error('Logo konnte nicht gelesen werden:', err);
      toast({ title: 'Logo abgelehnt', description: 'Die Datei konnte nicht gelesen werden.', variant: 'destructive' });
      return false;
    }
  }, [toast]);

  const logoEntfernen = useCallback(() => {
    setForm((f) => (f ? { ...f, logo_data: null } : f));
    setLogoGeaendert(true);
  }, []);

  const speichernAusfuehren = useCallback(async () => {
    if (!istAdmin || !form || !gewaehlt || !geaendert) return;
    setSpeichern(true);
    try {
      const res = await apiClient.put(`/mail-signatures/${gewaehlt}`, rumpfAus(form, logoGeaendert));
      const { html_entfernt: htmlEntfernt, ...neu } = res.data || {};
      setListe((l) => l.map((s) => (s.key === neu.key ? neu : s)));
      // Die Textarea zeigt danach das gespeicherte, bereinigte HTML.
      setForm(formAus(neu));
      setLogoGeaendert(false);
      setEntferntGespeichert(Array.isArray(htmlEntfernt) ? htmlEntfernt : []);
      toast({ title: 'Signatur gespeichert' });
    } catch (err) {
      const detail = err?.response?.data?.detail;
      toast({
        title: 'Speichern fehlgeschlagen',
        description: typeof detail === 'string' ? detail : 'Die Signatur konnte nicht gespeichert werden.',
        variant: 'destructive',
      });
    } finally {
      setSpeichern(false);
    }
  }, [apiClient, istAdmin, form, gewaehlt, geaendert, logoGeaendert, toast]);

  // Vorschau: entprellt nach jeder Änderung und beim Wechsel von Signatur
  // oder Sprache; eine veraltete Antwort wird über den Zähler verworfen.
  useEffect(() => {
    if (!form || !gewaehlt) return undefined;
    const nummer = ++vorschauZaehler.current;
    const zeitgeber = setTimeout(async () => {
      setVorschauLaedt(true);
      try {
        const res = await apiClient.post(`/mail-signatures/${gewaehlt}/preview`, {
          ...rumpfAus(form, logoGeaendert),
          language: sprache,
        });
        if (nummer !== vorschauZaehler.current) return;
        setVorschauHtml(res.data?.html || '');
        setEntferntVorschau(Array.isArray(res.data?.entfernt) ? res.data.entfernt : []);
        setVorschauFehler('');
      } catch (err) {
        if (nummer !== vorschauZaehler.current) return;
        const detail = err?.response?.data?.detail;
        setVorschauFehler(typeof detail === 'string' ? detail : 'Vorschau konnte nicht geladen werden.');
      } finally {
        if (nummer === vorschauZaehler.current) setVorschauLaedt(false);
      }
    }, VORSCHAU_VERZOEGERUNG);
    return () => clearTimeout(zeitgeber);
  }, [apiClient, form, gewaehlt, logoGeaendert, sprache]);

  const entfernt = entferntGespeichert.length ? entferntGespeichert : entferntVorschau;

  return {
    liste,
    entfernt,
    laden,
    gewaehlt,
    eintrag,
    form,
    geaendert,
    logoGeaendert,
    speichern,
    sprache,
    vorschauHtml,
    vorschauFehler,
    vorschauLaedt,
    waehlen,
    setFeld,
    setBezeichnung,
    setSprache,
    logoWaehlen,
    logoEntfernen,
    speichernAusfuehren,
  };
}

export default useMailSignaturen;
