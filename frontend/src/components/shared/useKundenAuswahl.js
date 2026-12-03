import { useCallback, useEffect, useRef, useState } from 'react';
import { ladefehler } from '../../utils/ladefehler';
import { kundenName } from '../../utils/kundenAuswahl';

/**
 * Die Kundenauswahl für Auswahlfelder (seit 2026-11-24, CLAUDE.md §5.10).
 *
 * Lädt `GET /customers/lookup` einmal beim Einbinden: **alle** Kunden, je
 * Kunde nur Nummer, Name, Ort/PLZ, Kennzeichen und `has_email` – nie
 * Adressen oder Ansprechpartner. Vorher lud jede Auswahl `GET /customers`,
 * höchstens 2.000 volle Sätze, und ab dem 2.001. Kunden fehlten die ältesten.
 * Den vollen Satz des gewählten Kunden lädt `utils/kundenAuswahl.ladeKunde`.
 *
 * Gesperrte (inaktive) Kunden sind in `kunden` enthalten; ausgeblendet werden
 * sie mit `waehlbareKunden`. Ein Ladefehler wird gemeldet, nie verschluckt.
 *
 * Ein Dialog, der gemountet bleibt, übergibt `{ aktiv: show }`: dann lädt der
 * Hook erst beim Öffnen und bei jedem weiteren Öffnen neu – wie vorher der
 * Dialog selbst.
 *
 * @returns {{ kunden: object[], laedt: boolean, neuLaden: () => Promise<void>,
 *   hinzufuegen: (kunde: object) => void }}
 *   `hinzufuegen` nimmt den eben angelegten Kunden („Als Interessent anlegen“)
 *   in die Liste, ohne neu zu laden.
 */
export function useKundenAuswahl(apiClient, toast, { aktiv = true } = {}) {
  const [kunden, setKunden] = useState([]);
  const [laedt, setLaedt] = useState(true);
  const eingebunden = useRef(true);
  // `toast` kann je Rendern ein neues Objekt sein; über die Referenz lädt die
  // Liste trotzdem nur einmal beim Einbinden.
  const toastRef = useRef(toast);
  toastRef.current = toast;

  const neuLaden = useCallback(async () => {
    setLaedt(true);
    const antwort = await apiClient.get('/customers/lookup')
      .catch(ladefehler((...args) => toastRef.current?.(...args), 'Kunden', { data: [] }));
    if (!eingebunden.current) return;
    setKunden(Array.isArray(antwort?.data) ? antwort.data : []);
    setLaedt(false);
  }, [apiClient]);

  useEffect(() => {
    eingebunden.current = true;
    return () => { eingebunden.current = false; };
  }, []);

  useEffect(() => {
    if (aktiv) neuLaden();
  }, [aktiv, neuLaden]);

  const hinzufuegen = useCallback((kunde) => {
    if (!kunde?.id) return;
    const zeile = { ...kunde, name: kundenName(kunde) };
    setKunden((vorher) => [zeile, ...vorher.filter((k) => k.id !== kunde.id)]);
  }, []);

  return { kunden, laedt, neuLaden, hinzufuegen };
}

export default useKundenAuswahl;
