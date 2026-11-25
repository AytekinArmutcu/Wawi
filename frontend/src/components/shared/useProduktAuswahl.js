import { useCallback, useEffect, useRef, useState } from 'react';
import { ladefehler } from '../../utils/ladefehler';
import { ladeProdukt } from '../../utils/produktAuswahl';

/** Ein Eintrag der Auswahl mit dem vollen Produkt darübergelegt. Die
 *  Kennzeichen der Auswahl bleiben erhalten, `variant_count` folgt den
 *  tatsächlich geladenen Artikeln. */
const mitVollemProdukt = (zeile, voll) => ({
  ...(zeile || {}),
  ...voll,
  variant_count: Array.isArray(voll.variants) ? voll.variants.length : zeile?.variant_count,
});

/** Die schlanke Liste mit allen schon geladenen vollen Produkten. Ein volles
 *  Produkt, das (noch) nicht in der Liste steht, kommt hinten dazu – sonst
 *  fände eine Position ihr gewähltes Produkt nicht, solange die Auswahl lädt. */
const einsetzen = (liste, volle) => {
  const offen = new Map(volle);
  const zeilen = liste.map((zeile) => {
    const voll = offen.get(zeile.id);
    if (!voll) return zeile;
    offen.delete(zeile.id);
    return mitVollemProdukt(zeile, voll);
  });
  offen.forEach((voll) => zeilen.push(mitVollemProdukt(null, voll)));
  return zeilen;
};

/**
 * Die Produktauswahl für Positionsformulare (seit 2026-11-24, CLAUDE.md §5.10).
 *
 * Lädt `GET /articles/lookup` einmal beim Einbinden: **alle** Produkte,
 * inaktive eingeschlossen, je Produkt nur `id`, `name`, `is_active`,
 * `variant_count` und die Kennzeichen der Formulare (`has_material` …) – nie
 * die Artikel (`variants`). Vorher lud jede Seite `GET /articles`, bei 1.000
 * Produkten mit 100.000 Artikeln 68 MB.
 *
 * Die Artikel eines **gewählten** Produkts lädt `mitArtikeln(id)` (einmal je
 * Produkt, auch bei gleichzeitigen Aufrufen) und legt das volle Produkt an
 * seine Stelle in `produkte`. Wer `produkte.find((a) => a.id === id).variants`
 * liest, findet für jedes gewählte Produkt also weiter seine Artikel; für ein
 * ungewähltes steht nur `variant_count` da. `ladeFuer(ids)` tut das für die
 * Produkte eines geöffneten Belegs. Ein 404 (Produkt gelöscht) ist kein
 * Fehler: der Eintrag bleibt schlank, es gibt keinen Hinweis je Position.
 *
 * Ein Dialog, der gemountet bleibt, übergibt `{ aktiv: show }`: dann lädt der
 * Hook erst beim Öffnen und bei jedem weiteren Öffnen neu.
 *
 * @returns {{ produkte: object[], laedt: boolean, neuLaden: () => Promise<void>,
 *   mitArtikeln: (id: string) => Promise<object|null>,
 *   ladeFuer: (ids: string[]) => Promise<Array<object|null>>,
 *   laedtArtikel: (id: string) => boolean }}
 *   `neuLaden` holt die Auswahl und die schon geladenen vollen Produkte neu
 *   (nach dem Anlegen einer Position kann ein Produkt einen Artikel mehr
 *   haben). `laedtArtikel(id)` ist wahr, solange die Artikel eines Produkts
 *   unterwegs sind – das Artikel-Feld zeigt dann „wird geladen“ statt „keine
 *   Artikel“.
 */
export function useProduktAuswahl(apiClient, toast, { aktiv = true } = {}) {
  const [produkte, setProdukte] = useState([]);
  const [laedt, setLaedt] = useState(true);
  const [ladend, setLadend] = useState({});
  const eingebunden = useRef(true);
  // `toast` kann je Rendern ein neues Objekt sein; über die Referenz bleiben
  // die Funktionen stabil (Abhängigkeit von Effekten der Verbraucher).
  const toastRef = useRef(toast);
  toastRef.current = toast;
  const melde = useCallback((...args) => toastRef.current?.(...args), []);

  /** id -> volles Produkt (alles, was je geladen wurde). */
  const volle = useRef(new Map());
  /** id -> laufender oder erledigter Abruf, damit je Produkt einer läuft. */
  const abrufe = useRef(new Map());

  const mitArtikeln = useCallback((id) => {
    if (!id) return Promise.resolve(null);
    const laufend = abrufe.current.get(id);
    if (laufend) return laufend;
    setLadend((vorher) => ({ ...vorher, [id]: true }));
    const abruf = ladeProdukt(apiClient, id)
      .then((voll) => {
        if (!voll) return null; // gelöscht: Eintrag bleibt schlank, kein Hinweis
        volle.current.set(id, voll);
        if (eingebunden.current) setProdukte((vorher) => einsetzen(vorher, new Map([[id, voll]])));
        return voll;
      })
      .catch((fehler) => {
        // Ein späterer Aufruf darf es erneut versuchen.
        abrufe.current.delete(id);
        ladefehler(melde, 'Artikel des Produkts')(fehler);
        return null;
      })
      .finally(() => {
        if (!eingebunden.current) return;
        setLadend((vorher) => {
          const rest = { ...vorher };
          delete rest[id];
          return rest;
        });
      });
    abrufe.current.set(id, abruf);
    return abruf;
  }, [apiClient, melde]);

  const ladeFuer = useCallback((ids) => {
    const eindeutig = [...new Set((ids || []).filter(Boolean))];
    return Promise.all(eindeutig.map((id) => mitArtikeln(id)));
  }, [mitArtikeln]);

  const neuLaden = useCallback(async () => {
    setLaedt(true);
    const antwort = await apiClient.get('/articles/lookup')
      .catch(ladefehler(melde, 'Produkte', { data: [] }));
    if (!eingebunden.current) return;
    const zeilen = Array.isArray(antwort?.data) ? antwort.data : [];
    setProdukte(einsetzen(zeilen, volle.current));
    setLaedt(false);
    // Schon geladene Produkte auffrischen: bis dahin bleibt die alte Fassung
    // stehen, es flackert nichts.
    const geladen = [...volle.current.keys()];
    geladen.forEach((id) => abrufe.current.delete(id));
    geladen.forEach((id) => { mitArtikeln(id); });
  }, [apiClient, melde, mitArtikeln]);

  useEffect(() => {
    eingebunden.current = true;
    return () => { eingebunden.current = false; };
  }, []);

  useEffect(() => {
    if (aktiv) neuLaden();
  }, [aktiv, neuLaden]);

  const laedtArtikel = useCallback((id) => Boolean(id && ladend[id]), [ladend]);

  return { produkte, laedt, neuLaden, mitArtikeln, ladeFuer, laedtArtikel };
}

export default useProduktAuswahl;
