import { useCallback, useEffect, useRef, useState } from 'react';
import { ladefehler } from '../../utils/ladefehler';

/**
 * Daten des Dashboards: welche Reiter es gibt, welcher gewählt ist und was
 * der Server je Bereich liefert.
 *
 * - **Die Reiter bestimmt der Server** (`GET /dashboard/bereiche`, nur die
 *   erlaubten). Die Oberfläche rät nie aus eigenen Rechten nach (§5.8).
 * - Gewählter Reiter und „Nur meine" werden je Browser gemerkt. Ein kaputter
 *   oder gesperrter Speicher ist kein Fehler: dann gilt die Vorgabe.
 * - Ein 403 auf einen Bereich heißt „Rechte haben sich geändert": die Reiter
 *   werden einmal neu geladen. Bleibt es beim 403, steht der Ladefehler da.
 * - Beim Wechsel wird neu geladen; bereits geladene Daten bleiben bis dahin
 *   sichtbar. Antworten, die von einer neueren Anfrage überholt sind, werden
 *   verworfen.
 */

export const BEREICH_TITEL = {
  ueberblick: 'Überblick',
  verkauf: 'Verkauf',
  einkauf: 'Einkauf',
  buchhaltung: 'Buchhaltung',
  lager: 'Lager & Logistik',
};

export const titelFuer = (bereich) => BEREICH_TITEL[bereich] || bereich;

export const SPEICHER_REITER = 'wawi.dashboard.reiter';
export const SPEICHER_NUR_MEINE = 'wawi.dashboard.nurMeine';

const lesen = (schluessel) => {
  try {
    return window.localStorage.getItem(schluessel);
  } catch {
    return null; // Speicher gesperrt: Vorgabe statt Fehler
  }
};

const merken = (schluessel, wert) => {
  try {
    window.localStorage.setItem(schluessel, wert);
  } catch {
    // Speicher voll oder gesperrt: die Wahl gilt dann bis zum Neuladen
  }
};

/** Gemerkter Reiter, wenn es ihn noch gibt, sonst der erste. */
export const startReiter = (bereiche) => {
  const gemerkt = lesen(SPEICHER_REITER);
  return bereiche.includes(gemerkt) ? gemerkt : (bereiche[0] || null);
};

/** „Nur meine" ist die Vorgabe; nur ein gemerktes `false` schaltet auf „Alle". */
export const startNurMeine = () => lesen(SPEICHER_NUR_MEINE) !== 'false';

/** Nur der Verkauf kennt „Nur meine | Alle". */
export const MIT_NUR_MEINE = ['verkauf'];

const useDashboard = ({ apiClient, toast }) => {
  const [bereiche, setBereiche] = useState(null);
  const [aktiv, setAktiv] = useState(null);
  const [nurMeine, setNurMeine] = useState(startNurMeine);
  // je Bereich: { daten, laedt }
  const [stand, setStand] = useState({});
  const [ladeFehler, setLadeFehler] = useState(false);
  const [bereicheLaden, setBereicheLaden] = useState(true);
  // Zählt jedes erfolgreiche Laden der Reiter. Bleibt der gewählte Reiter
  // danach derselbe (etwa nach einem 403), lädt er trotzdem neu.
  const [reiterStand, setReiterStand] = useState(0);

  const anfrageNr = useRef({});
  // Bereich, für den nach einem 403 schon einmal neu geladen wurde.
  const nach403 = useRef(null);

  const ladeBereiche = useCallback(async () => {
    setBereicheLaden(true);
    try {
      const antwort = await apiClient.get('/dashboard/bereiche');
      const liste = Array.isArray(antwort.data?.bereiche) ? antwort.data.bereiche : [];
      setBereiche(liste);
      setAktiv((bisher) => (liste.includes(bisher) ? bisher : startReiter(liste)));
      setReiterStand((n) => n + 1);
      setLadeFehler(false);
    } catch (error) {
      setLadeFehler(true);
      ladefehler(toast, 'Die Kennzahlen')(error);
    } finally {
      setBereicheLaden(false);
    }
  }, [apiClient, toast]);

  const ladeBereich = useCallback(async (name, nurMeineWert) => {
    if (!name) return;
    const nr = (anfrageNr.current[name] || 0) + 1;
    anfrageNr.current[name] = nr;
    const aktuell = () => anfrageNr.current[name] === nr;

    setStand((s) => ({ ...s, [name]: { ...s[name], laedt: true } }));
    try {
      const params = MIT_NUR_MEINE.includes(name) ? { nur_meine: nurMeineWert } : undefined;
      const antwort = await apiClient.get(
        `/dashboard/bereich/${encodeURIComponent(name)}`,
        params ? { params } : undefined,
      );
      if (!aktuell()) return;
      nach403.current = null;
      setStand((s) => ({ ...s, [name]: { daten: antwort.data || {}, laedt: false } }));
      setLadeFehler(false);
    } catch (error) {
      if (!aktuell()) return;
      setStand((s) => ({ ...s, [name]: { ...s[name], laedt: false } }));
      if (error?.response?.status === 403 && nach403.current !== name) {
        // Rechte geändert: welche Reiter es noch gibt, sagt der Server.
        nach403.current = name;
        ladeBereiche();
        return;
      }
      setLadeFehler(true);
      ladefehler(toast, 'Die Kennzahlen')(error);
    }
  }, [apiClient, toast, ladeBereiche]);

  useEffect(() => { ladeBereiche(); }, [ladeBereiche]);

  // Reiter geladen, gewählter Reiter oder „Nur meine" geändert: neu laden.
  useEffect(() => {
    if (aktiv) ladeBereich(aktiv, nurMeine);
  }, [aktiv, nurMeine, reiterStand, ladeBereich]);

  const waehle = useCallback((name) => {
    setAktiv(name);
    merken(SPEICHER_REITER, name);
  }, []);

  const setzeNurMeine = useCallback((wert) => {
    setNurMeine(wert);
    merken(SPEICHER_NUR_MEINE, wert ? 'true' : 'false');
  }, []);

  /** „Erneut laden": die Reiter, wenn schon die fehlen, sonst den Bereich. */
  const erneutLaden = useCallback(() => {
    if (bereiche === null) ladeBereiche();
    else if (aktiv) ladeBereich(aktiv, nurMeine);
    else ladeBereiche();
  }, [bereiche, aktiv, nurMeine, ladeBereiche, ladeBereich]);

  const aktuellerStand = (aktiv && stand[aktiv]) || {};

  return {
    bereiche,
    bereicheLaden,
    aktiv,
    waehle,
    nurMeine,
    setzeNurMeine,
    daten: aktuellerStand.daten || null,
    laedt: Boolean(aktuellerStand.laedt),
    ladeFehler,
    erneutLaden,
  };
};

export default useDashboard;
