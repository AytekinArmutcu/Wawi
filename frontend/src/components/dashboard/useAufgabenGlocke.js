import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { AUFGABEN_NEU, startNurMeine } from './speicher';

/**
 * Die dringenden Aufgaben für die Glocke im Kopf (`GET /dashboard/glocke`).
 *
 * Wann geladen wird:
 * - beim Start und bei jedem Seitenwechsel, aber höchstens alle
 *   {@link MINDESTABSTAND_MS} – ein Klick durch die Navigation soll den
 *   Server nicht bei jeder Seite fragen;
 * - alle {@link INTERVALL_MS};
 * - sofort beim Ereignis {@link AUFGABEN_NEU} (das Dashboard schaltet
 *   „Nur meine | Alle" um) und über `erneut()`;
 * - **nie, solange der Tab verborgen ist.** Wird er wieder sichtbar und ist
 *   der letzte Stand älter als das Intervall, wird nachgeholt.
 *
 * Der Verkauf zählt nach der Wahl „Nur meine | Alle", die das Dashboard
 * merkt (`speicher.startNurMeine`), bei jedem Laden frisch gelesen.
 *
 * Ein Ladefehler setzt nur `fehler` – **kein Toast**: die Abfrage läuft im
 * Hintergrund auf jeder Seite, eine Meldung je Seitenwechsel wäre lästig.
 * Ein schon geladener Stand bleibt dabei erhalten.
 */
export const MINDESTABSTAND_MS = 30 * 1000;
export const INTERVALL_MS = 5 * 60 * 1000;

const verborgen = () => typeof document !== 'undefined' && document.visibilityState === 'hidden';

const useAufgabenGlocke = ({ apiClient }) => {
  const { pathname } = useLocation();
  const [daten, setDaten] = useState(null);
  const [fehler, setFehler] = useState(false);
  const [laedt, setLaedt] = useState(false);

  // Zeitpunkt der letzten Anfrage (`null` = noch keine) und laufende Nummer,
  // damit eine überholte Antwort nichts mehr überschreibt.
  const zuletzt = useRef(null);
  const anfrageNr = useRef(0);

  const laden = useCallback(async () => {
    if (verborgen()) return;
    zuletzt.current = Date.now();
    const nr = anfrageNr.current + 1;
    anfrageNr.current = nr;
    setLaedt(true);
    try {
      const antwort = await apiClient.get('/dashboard/glocke', {
        params: { nur_meine: startNurMeine() },
      });
      if (anfrageNr.current !== nr) return;
      setDaten(antwort?.data || {});
      setFehler(false);
    } catch {
      if (anfrageNr.current !== nr) return;
      setFehler(true); // bewusst ohne Toast, siehe oben
    } finally {
      if (anfrageNr.current === nr) setLaedt(false);
    }
  }, [apiClient]);

  const ladenWennAelter = useCallback((ms) => {
    if (zuletzt.current === null || Date.now() - zuletzt.current >= ms) laden();
  }, [laden]);

  // Start und Seitenwechsel, mit Mindestabstand.
  useEffect(() => {
    ladenWennAelter(MINDESTABSTAND_MS);
  }, [pathname, ladenWennAelter]);

  // Alle fünf Minuten; `laden` selbst übergeht einen verborgenen Tab.
  useEffect(() => {
    const zeitgeber = window.setInterval(laden, INTERVALL_MS);
    return () => window.clearInterval(zeitgeber);
  }, [laden]);

  // Wieder sichtbar: verpasste Runde nachholen.
  useEffect(() => {
    const sichtbar = () => {
      if (!verborgen()) ladenWennAelter(INTERVALL_MS);
    };
    document.addEventListener('visibilitychange', sichtbar);
    return () => document.removeEventListener('visibilitychange', sichtbar);
  }, [ladenWennAelter]);

  // Das Dashboard meldet eine neue Wahl „Nur meine | Alle".
  useEffect(() => {
    window.addEventListener(AUFGABEN_NEU, laden);
    return () => window.removeEventListener(AUFGABEN_NEU, laden);
  }, [laden]);

  return { daten, fehler, laedt, erneut: laden };
};

export default useAufgabenGlocke;
