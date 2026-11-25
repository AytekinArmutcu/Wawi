import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useToast } from '../../hooks/use-toast';
import { ladefehler } from '../../utils/ladefehler';

/** Wartezeit nach der letzten Eingabe, bevor die Suche den Server fragt. */
export const SUCHVERZOEGERUNG_MS = 300;

/** Einträge je Seite, wenn der Aufrufer nichts anderes sagt. */
export const SEITENGROESSE = 50;

/** Ganze Zahl mit Tausenderpunkt: 2214 → „2.214“. */
export const zahl = (wert) => Number(wert || 0).toLocaleString('de-DE');

/** Die Seite aus der URL: eine ganze Zahl ab 1, sonst 1. */
export const seiteAusUrl = (wert) => {
  const seite = Number.parseInt(wert, 10);
  return Number.isFinite(seite) && seite > 0 ? seite : 1;
};

/** Nur gesetzte Werte - ein `undefined` ginge sonst als Schlüssel mit. */
const ohneLeere = (objekt) => Object.fromEntries(
  Object.entries(objekt || {}).filter(([, wert]) => wert !== undefined && wert !== null));

/**
 * Eine Übersicht seitenweise vom Server (seit 2026-11-25, CLAUDE.md §5.10) -
 * gemeinsam für Kundenliste (`customers/useKundenliste`) und Produktliste
 * (`articles/useProduktliste`).
 *
 * - **Seite und Suchbegriff stehen in der URL** (`?seite=3&q=…`, per
 *   `replace`), damit „Zurück“ aus der Detailseite an dieselbe Stelle führt.
 *   Ein Begriff, der von außen in die URL kommt (Navigation, Vor/Zurück),
 *   geht ins Suchfeld.
 * - **Suche entprellt** (`SUCHVERZOEGERUNG_MS`), danach zurück auf Seite 1.
 * - **Veraltete Antworten fallen weg**: nur die zuletzt gestellte Anfrage
 *   darf die Tabelle füllen.
 * - **Eine Seite hinter dem Ende** fällt auf die letzte vorhandene zurück.
 * - **Die Auswahl gilt nur für die sichtbare Seite** und leert sich beim
 *   Blättern, bei einer neuen Suche und wenn sich `params` ändern.
 * - Ladefehler über `utils/ladefehler`; `seitenweise: true` hält den Hinweis
 *   „Liste unvollständig“ von `apiClient` fern - eine Seite ist keine gekappte
 *   Liste.
 *
 * @param {object} apiClient
 * @param {object} optionen
 * @param {string} optionen.pfad    z. B. `/customers`
 * @param {object} [optionen.params] weitere Abfragewerte, `undefined` fällt weg
 * @param {string} optionen.bezeichnung für die Ladefehlermeldung („Kunden“)
 * @param {number} [optionen.seitengroesse]
 */
export const useSeitenListe = (apiClient, {
  pfad, params = {}, bezeichnung, seitengroesse = SEITENGROESSE,
}) => {
  const { toast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const q = (searchParams.get('q') || '').trim();
  const seite = seiteAusUrl(searchParams.get('seite'));
  // Als Text, damit ein je Rendern neues Objekt keinen neuen Abruf auslöst.
  const weitere = JSON.stringify(ohneLeere(params));

  const [suchtext, setSuchtext] = useState(q);
  const [eintraege, setEintraege] = useState([]);
  const [gesamt, setGesamt] = useState(null);
  const [ersteLadung, setErsteLadung] = useState(true);
  const [laedt, setLaedt] = useState(false);
  const [neuLadenZaehler, setNeuLadenZaehler] = useState(0);
  const [loeschModus, setLoeschModus] = useState(false);
  const [auswahl, setAuswahl] = useState([]);
  const anfrage = useRef(0);
  // Der Suchbegriff, den das Feld zuletzt in die URL geschrieben hat. Ein
  // anderer Wert in der URL kam von außen und gehört ins Feld - sonst
  // schriebe die Entprellung den alten Begriff nach 300 ms wieder zurück.
  const gesetzteQ = useRef(q);

  const setzeUrl = useCallback((neu) => {
    setSearchParams((alt) => {
      const params_ = new URLSearchParams(alt);
      Object.entries(neu).forEach(([schluessel, wert]) => {
        if (wert === null || wert === undefined || wert === '' || (schluessel === 'seite' && wert <= 1)) {
          params_.delete(schluessel);
        } else {
          params_.set(schluessel, String(wert));
        }
      });
      return params_;
    }, { replace: true });
  }, [setSearchParams]);

  const geheZuSeite = useCallback((neu) => setzeUrl({ seite: neu }), [setzeUrl]);

  // Suche entprellt: erst nach der letzten Eingabe, dann zurück auf Seite 1.
  useEffect(() => {
    const begriff = suchtext.trim();
    if (begriff === q) return undefined;
    const zeit = setTimeout(() => {
      gesetzteQ.current = begriff;
      setzeUrl({ q: begriff, seite: 1 });
    }, SUCHVERZOEGERUNG_MS);
    return () => clearTimeout(zeit);
  }, [suchtext, q, setzeUrl]);

  useEffect(() => {
    if (q === gesetzteQ.current) return;
    gesetzteQ.current = q;
    setSuchtext(q);
  }, [q]);

  // Blättern, neue Suche und andere Filter leeren die Auswahl.
  useEffect(() => { setAuswahl([]); }, [q, seite, weitere]);

  useEffect(() => {
    const nr = ++anfrage.current;
    setLaedt(true);
    (async () => {
      // Beim Rückfall auf die letzte Seite folgt gleich der nächste Abruf;
      // bis dahin bleibt die Seite im Ladezustand statt kurz leer zu stehen.
      let rueckfall = false;
      try {
        const antwort = await apiClient.get(pfad, {
          params: { q, skip: (seite - 1) * seitengroesse, limit: seitengroesse, ...JSON.parse(weitere) },
          // Eine Seite ist keine gekappte Liste: kein Hinweis „Liste gekappt“
          // (apiClient.meldeKappung).
          seitenweise: true,
        });
        if (nr !== anfrage.current) return;
        const daten = Array.isArray(antwort.data) ? antwort.data : [];
        const anzahl = Number(antwort.headers?.['x-total-count']);
        const summe = Number.isFinite(anzahl) ? anzahl : daten.length;
        // Eine Seite jenseits des Endes (nach Löschen oder Suche) fällt auf
        // die letzte vorhandene zurück.
        if (daten.length === 0 && seite > 1) {
          rueckfall = true;
          geheZuSeite(Math.min(seite - 1, Math.max(1, Math.ceil(summe / seitengroesse))));
          return;
        }
        setEintraege(daten);
        setGesamt(summe);
      } catch (fehler) {
        if (nr === anfrage.current) ladefehler(toast, bezeichnung)(fehler);
      } finally {
        if (nr === anfrage.current && !rueckfall) {
          setLaedt(false);
          setErsteLadung(false);
        }
      }
    })();
  }, [apiClient, pfad, q, seite, seitengroesse, weitere, neuLadenZaehler, geheZuSeite, toast, bezeichnung]);

  const seiten = Math.max(1, Math.ceil((gesamt || 0) / seitengroesse));

  const neuLaden = useCallback(() => setNeuLadenZaehler((n) => n + 1), []);

  const auswahlUmschalten = (id) => {
    setAuswahl((alt) => (alt.includes(id) ? alt.filter((x) => x !== id) : [...alt, id]));
  };

  const alleAufSeite = eintraege.length > 0 && eintraege.every((e) => auswahl.includes(e.id));
  const seiteUmschalten = () => {
    setAuswahl(alleAufSeite ? [] : eintraege.map((e) => e.id));
  };

  const loeschModusBeenden = () => {
    setLoeschModus(false);
    setAuswahl([]);
  };

  return {
    eintraege, gesamt, q, seite, seiten, suchtext, setSuchtext, geheZuSeite, setzeUrl,
    ersteLadung, laedt, neuLaden,
    loeschModus, setLoeschModus, loeschModusBeenden,
    auswahl, setAuswahl, auswahlUmschalten, alleAufSeite, seiteUmschalten,
  };
};

export default useSeitenListe;
