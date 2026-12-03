import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useConfirm } from '../../../hooks/useConfirm';
import { ladefehler } from '../../../utils/ladefehler';
import { angemeldeterNutzer, hatRecht } from '../../../utils/sessionUser';
import { ordnerArt } from './ordnerArten';
import { ordnerFiltern, ordnerZaehler, ordnerZuordnung } from './ordnerRegel';

/** So viele Belege nimmt `PUT /<pfad>/zuordnung` je Aufruf (`OrdnerZuordnung`). */
export const JE_ZUORDNUNG = 500;

/** Serverdetail als Text, sonst der Ersatz (der 422-Text kommt schon aus `apiClient`). */
const detail = (fehler, ersatz) => {
  const d = fehler?.response?.data?.detail;
  return typeof d === 'string' && d ? d : ersatz;
};

/**
 * Ordner einer Belegübersicht - laden, anlegen, ändern, löschen, Belege
 * zuordnen, und der Filter der Ordnerleiste (seit 2026-12-02, einmal für
 * alle fünf Übersichten).
 *
 * - `pfad`: `sales-folders`, `quote-folders`, `confirmation-folders`,
 *   `purchase-folders` oder `order-folders` (`ordnerArten.ORDNERARTEN`).
 * - `belege`: die **ganze** geladene Liste (für die Regeln und die
 *   Zuordnung).
 * - `zaehlBelege`: die Liste, über die die Chips der Leiste zählen - die
 *   Seite filtert sie mit **allen** ihren Filtern außer der Suche (und außer
 *   dem Ordnerfilter selbst), damit die Zahl zur Liste passt. Fehlt sie,
 *   zählt `belege`.
 * - `vorgaenge`: `{ [projekt]: stufe }` aus `shared/useVorgaenge`.
 * - `suchbegriff`: bei nicht leerer Suche sind ausgeblendete immer dabei.
 * - `nachLaden`: lädt die Belege neu - nach Zuordnen und Löschen (das
 *   Löschen nimmt die Belege serverseitig aus dem Ordner).
 */
export function useOrdner({
  pfad, apiClient: apiClientProp, toast: toastProp, belege = [], zaehlBelege, vorgaenge = {},
  suchbegriff = '', nachLaden: nachLadenProp,
}) {
  const confirm = useConfirm();
  // Über Refs: Aufrufer reichen `toast` und `nachLaden` oft als neue Funktion
  // je Rendern herein. Hinge das Laden daran, lüde es nach jedem Rendern neu -
  // und jedes Laden rendert wieder.
  const refs = useRef({});
  refs.current = { apiClient: apiClientProp, toast: toastProp, nachLaden: nachLadenProp };
  const apiClient = useMemo(() => ({
    get: (...a) => refs.current.apiClient.get(...a),
    post: (...a) => refs.current.apiClient.post(...a),
    put: (...a) => refs.current.apiClient.put(...a),
    delete: (...a) => refs.current.apiClient.delete(...a),
  }), []);
  const toast = useCallback((...a) => refs.current.toast?.(...a), []);
  const nachLaden = useCallback(async () => {
    if (refs.current.nachLaden) await refs.current.nachLaden();
  }, []);
  const art = ordnerArt(pfad);
  const [ordner, setOrdner] = useState([]);
  const [filter, setFilter] = useState('all');
  const [ausgeblendeteZeigen, setAusgeblendeteZeigen] = useState(false);
  // `null` = zu; `{ ordner: null }` = neu anlegen; `{ ordner }` = bearbeiten.
  const [dialog, setDialog] = useState(null);
  const [nutzer] = useState(() => angemeldeterNutzer());

  const laden = useCallback(async () => {
    const antwort = await apiClient.get(`/${pfad}`)
      .catch(ladefehler(toast, 'Ordner', { data: [] }));
    setOrdner(Array.isArray(antwort?.data) ? antwort.data : []);
  }, [apiClient, pfad, toast]);

  useEffect(() => { laden(); }, [laden]);

  // Ein gelöschter (oder nicht mehr sichtbarer) Ordner kann nicht gewählt bleiben.
  useEffect(() => {
    if (filter !== 'all' && filter !== 'none' && !ordner.some((o) => o.id === filter)) {
      setFilter('all');
    }
  }, [ordner, filter]);

  const zuordnung = useMemo(
    () => ordnerZuordnung(belege, ordner, vorgaenge), [belege, ordner, vorgaenge],
  );
  const zaehlBasis = zaehlBelege || belege;
  const zaehler = useMemo(
    () => ordnerZaehler(zaehlBasis, zuordnung, ordner, { ausgeblendeteZeigen }),
    [zaehlBasis, zuordnung, ordner, ausgeblendeteZeigen],
  );

  const eintrag = useCallback((beleg) => zuordnung.get(beleg?.id) || null, [zuordnung]);
  /** Name des wirksamen Ordners - danach sortiert die Spalte „Ordner". */
  const ordnerName = useCallback((beleg) => eintrag(beleg)?.ordner?.name, [eintrag]);

  const filtern = useCallback((liste) => ordnerFiltern(
    liste, zuordnung, filter, { ausgeblendeteZeigen, suche: suchbegriff },
  ), [zuordnung, filter, ausgeblendeteZeigen, suchbegriff]);

  const darfVerwalten = useCallback((o) => Boolean(nutzer) && (
    nutzer.role === 'admin' || (Boolean(o?.created_by) && o.created_by === nutzer.id)
  ), [nutzer]);
  const mitBuchhaltung = hatRecht(nutzer, 'can_view_accounting');

  const dialogOeffnen = useCallback((o = null) => setDialog({ ordner: o }), []);
  const dialogSchliessen = useCallback(() => setDialog(null), []);

  /**
   * Anlegen (`POST /<pfad>`) oder ändern (`PUT /<pfad>/<id>`). `daten` trägt
   * immer `regel_art`, `regel_werte` und `ausblenden` - `null` nimmt die
   * Regel weg. Gibt `true` bei Erfolg zurück.
   */
  const speichern = useCallback(async (daten) => {
    const vorhandener = dialog?.ordner;
    try {
      if (vorhandener?.id) await apiClient.put(`/${pfad}/${vorhandener.id}`, daten);
      else await apiClient.post(`/${pfad}`, daten);
      toast({
        title: 'Gespeichert',
        description: vorhandener?.id ? `Ordner „${daten.name}“ geändert` : `Ordner „${daten.name}“ angelegt`,
      });
      setDialog(null);
      await laden();
      return true;
    } catch (e) {
      toast({
        title: 'Fehler',
        description: detail(e, 'Ordner konnte nicht gespeichert werden'),
        variant: 'destructive',
      });
      return false;
    }
  }, [apiClient, dialog, laden, pfad, toast]);

  const loeschen = useCallback(async (o) => {
    if (!o?.id) return false;
    const ja = await confirm({
      title: 'Ordner löschen',
      description: `Ordner „${o.name}“ wirklich löschen? Die Belege darin bleiben erhalten und stehen danach ohne Ordner da.`,
      confirmText: 'Löschen',
      destructive: true,
    });
    if (!ja) return false;
    try {
      await apiClient.delete(`/${pfad}/${o.id}`);
      toast({ title: 'Gelöscht', description: `Ordner „${o.name}“ gelöscht` });
      setDialog(null);
      if (filter === o.id) setFilter('all');
      await laden();
      await nachLaden();
      return true;
    } catch (e) {
      toast({
        title: 'Fehler',
        description: detail(e, 'Ordner konnte nicht gelöscht werden'),
        variant: 'destructive',
      });
      return false;
    }
  }, [apiClient, confirm, filter, laden, nachLaden, pfad, toast]);

  /**
   * Belege in einen Ordner legen (`folderId`) oder herausnehmen (`null`) -
   * `PUT /<pfad>/zuordnung`, in Paketen zu höchstens 500. `still` spart die
   * Erfolgsmeldung (Auswahlfeld einer Zeile). Gibt `true` bei Erfolg zurück.
   */
  const zuordnen = useCallback(async (belegIds, folderId, { still = false } = {}) => {
    const ids = [...new Set((belegIds || []).filter(Boolean))];
    if (!ids.length) return false;
    let verschoben = 0;
    let nichtGefunden = 0;
    try {
      for (let i = 0; i < ids.length; i += JE_ZUORDNUNG) {
        const teil = ids.slice(i, i + JE_ZUORDNUNG);
        const antwort = await apiClient.put(`/${pfad}/zuordnung`, {
          beleg_ids: teil, folder_id: folderId || null,
        });
        verschoben += Number(antwort?.data?.verschoben) || 0;
        nichtGefunden += Array.isArray(antwort?.data?.nicht_gefunden)
          ? antwort.data.nicht_gefunden.length : Number(antwort?.data?.nicht_gefunden) || 0;
      }
    } catch (e) {
      toast({
        title: 'Fehler',
        description: detail(e, 'Ordner konnte nicht zugewiesen werden'),
        variant: 'destructive',
      });
      if (verschoben) await nachLaden();
      return false;
    }
    if (!still) {
      const ziel = folderId ? ordner.find((o) => o.id === folderId)?.name : null;
      const was = ziel ? `in „${ziel}“ verschoben` : 'aus ihrem Ordner genommen';
      toast({
        title: 'Erledigt',
        description: `${verschoben} ${verschoben === 1 ? 'Beleg' : 'Belege'} ${was}`
          + (nichtGefunden ? ` - ${nichtGefunden} nicht gefunden` : ''),
      });
    }
    await nachLaden();
    return true;
  }, [apiClient, nachLaden, ordner, pfad, toast]);

  return {
    pfad, art, ordner, laden,
    filter, setFilter, ausgeblendeteZeigen, setAusgeblendeteZeigen,
    zuordnung, eintrag, ordnerName, zaehler, filtern,
    nutzer, darfVerwalten, mitBuchhaltung,
    dialog, dialogOeffnen, dialogSchliessen, speichern, loeschen,
    zuordnen,
  };
}

export default useOrdner;
