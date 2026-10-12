import { useEffect, useMemo, useState } from 'react';
import apiClient from '../../utils/apiClient';

/** So viele Projekte nimmt der Server je Aufruf (`dashboard.MAX_PROJEKTE`). */
const JE_AUFRUF = 500;

/**
 * Vorgangsstand je Projektnummer - `{ [projekt]: stufe }`.
 *
 * Für eine ganze Übersicht **ein** Aufruf (bzw. einer je 500 Projekte), nicht
 * einer je Zeile. Fehlt das Recht (403) oder schlägt der Aufruf fehl, bleibt
 * die Karte leer: der Vorgangsstand ist eine Zusatzangabe, ohne ihn ist jede
 * Seite vollständig benutzbar.
 *
 * `neuLaden` (beliebiger Wert) lädt erneut, etwa nach einem Statuswechsel.
 */
export function useVorgaenge(projekte, neuLaden) {
  const schluessel = useMemo(
    () => [...new Set((projekte || []).filter(Boolean))].sort().join(','),
    [projekte],
  );
  const [staende, setStaende] = useState({});

  useEffect(() => {
    if (!schluessel) { setStaende({}); return undefined; }
    let aktiv = true;
    const liste = schluessel.split(',');
    const teile = [];
    for (let i = 0; i < liste.length; i += JE_AUFRUF) teile.push(liste.slice(i, i + JE_AUFRUF));
    Promise.all(teile.map((teil) => apiClient
      .get('/vorgaenge', { params: { projekte: teil.join(',') } })
      .then((r) => r.data?.vorgaenge || {})))
      .then((antworten) => { if (aktiv) setStaende(Object.assign({}, ...antworten)); })
      .catch((e) => {
        // 403 ohne Verkaufs- und Einkaufsrecht ist kein Fehler, nur kein Stand.
        if (e?.response?.status !== 403) console.error('Vorgangsstand nicht geladen', e);
        if (aktiv) setStaende({});
      });
    return () => { aktiv = false; };
  }, [schluessel, neuLaden]);

  return staende;
}

export default useVorgaenge;
