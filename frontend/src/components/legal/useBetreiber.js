import { useEffect, useState } from 'react';
import apiClient from '../../utils/apiClient';

// Angaben für Impressum, Datenschutzerklärung und die Startseite
// (AUDIT.md #121). Bis 2026-09-25 standen sie fest im Code, mit dem Entwickler
// als Verantwortlichem. Verantwortlich ist aber, wer die Anwendung betreibt -
// deshalb kommen sie aus den Firmendaten (Einstellungen → Unternehmen) über
// den einzigen Endpunkt, der ohne Anmeldung antwortet.
//
// Liefert { laedt, fehler, betreiber, empfaenger, versandprotokollTage }.
// `betreiber` ist null, solange keine Firmendaten hinterlegt sind.
export default function useBetreiber() {
  const [stand, setStand] = useState({
    laedt: true, fehler: false, betreiber: null, empfaenger: [], versandprotokollTage: null,
  });

  useEffect(() => {
    let aktiv = true;
    apiClient.get('/public/imprint')
      .then(({ data }) => {
        if (!aktiv) return;
        setStand({
          laedt: false,
          fehler: false,
          betreiber: data?.betreiber || null,
          empfaenger: Array.isArray(data?.empfaenger) ? data.empfaenger : [],
          versandprotokollTage: data?.versandprotokoll_tage ?? null,
        });
      })
      .catch(() => {
        // Die Seite zeigt dann einen Hinweis statt leerer Angaben.
        if (aktiv) setStand((alt) => ({ ...alt, laedt: false, fehler: true }));
      });
    return () => { aktiv = false; };
  }, []);

  return stand;
}

// Firmenname mit Rechtsform, ohne sie doppelt zu nennen ("Muster GmbH GmbH").
export function firmierung(betreiber) {
  if (!betreiber) return '';
  const name = (betreiber.company_name || '').trim();
  const form = (betreiber.legal_form || '').trim();
  if (!form || name.toLowerCase().endsWith(form.toLowerCase())) return name;
  return `${name} ${form}`;
}
