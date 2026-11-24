import { useCallback, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useToast } from '../../hooks/use-toast';
import { useConfirm } from '../../hooks/useConfirm';
import { ladefehler } from '../../utils/ladefehler';
import { SEITENGROESSE } from './kundenAnzeige';

/** Wartezeit nach der letzten Eingabe, bevor die Suche den Server fragt. */
export const SUCHVERZOEGERUNG_MS = 300;

const seiteAusUrl = (wert) => {
  const seite = Number.parseInt(wert, 10);
  return Number.isFinite(seite) && seite > 0 ? seite : 1;
};

/**
 * Kundenliste seitenweise (seit 2026-11-24, CLAUDE.md §5.10).
 *
 * Vorher lud die Seite `GET /customers` ganz - hoechstens 2.000, neueste
 * zuerst - und suchte im Browser. Mit ueber 2.200 Kunden aus dem Altsystem
 * fehlten die aeltesten. Jetzt holt sie je Seite 50 Kunden nach Name A-Z, und
 * der Server sucht.
 *
 * - **Seite und Suchbegriff stehen in der URL** (`?seite=3&q=…`, per
 *   `replace`), damit „Zurück“ aus der Detailseite an dieselbe Stelle führt.
 * - **Veraltete Antworten fallen weg**: nur die zuletzt gestellte Anfrage
 *   darf die Tabelle füllen.
 * - **Die Auswahl gilt nur für die sichtbare Seite** und leert sich beim
 *   Blättern und bei einer neuen Suche.
 */
export const useKundenliste = (apiClient) => {
  const { toast } = useToast();
  const confirm = useConfirm();
  const [searchParams, setSearchParams] = useSearchParams();
  const q = (searchParams.get('q') || '').trim();
  const seite = seiteAusUrl(searchParams.get('seite'));

  const [suchtext, setSuchtext] = useState(q);
  const [kunden, setKunden] = useState([]);
  const [gesamt, setGesamt] = useState(null);
  const [ersteLadung, setErsteLadung] = useState(true);
  const [laedt, setLaedt] = useState(false);
  const [neuLaden, setNeuLaden] = useState(0);
  const [loeschModus, setLoeschModus] = useState(false);
  const [auswahl, setAuswahl] = useState([]);
  const anfrage = useRef(0);
  // Der Suchbegriff, den das Feld zuletzt in die URL geschrieben hat. Ein
  // anderer Wert in der URL kam von außen (Klick auf „Kunden“ in der
  // Navigation, Vor/Zurück des Browsers) und gehört ins Feld - sonst schriebe
  // die Entprellung den alten Begriff nach 300 ms wieder zurück.
  const gesetzteQ = useRef(q);

  const setzeUrl = useCallback((neu) => {
    setSearchParams((alt) => {
      const params = new URLSearchParams(alt);
      Object.entries(neu).forEach(([schluessel, wert]) => {
        if (wert === null || wert === undefined || wert === '' || (schluessel === 'seite' && wert <= 1)) {
          params.delete(schluessel);
        } else {
          params.set(schluessel, String(wert));
        }
      });
      return params;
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

  // Blättern und neue Suche leeren die Auswahl.
  useEffect(() => { setAuswahl([]); }, [q, seite]);

  useEffect(() => {
    const nr = ++anfrage.current;
    setLaedt(true);
    (async () => {
      // Beim Rückfall auf die letzte Seite folgt gleich der nächste Abruf;
      // bis dahin bleibt die Seite im Ladezustand statt kurz leer zu stehen.
      let rueckfall = false;
      try {
        const antwort = await apiClient.get('/customers', {
          params: { q, skip: (seite - 1) * SEITENGROESSE, limit: SEITENGROESSE, sortierung: 'name' },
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
          geheZuSeite(Math.min(seite - 1, Math.max(1, Math.ceil(summe / SEITENGROESSE))));
          return;
        }
        setKunden(daten);
        setGesamt(summe);
      } catch (fehler) {
        if (nr === anfrage.current) ladefehler(toast, 'Kunden')(fehler);
      } finally {
        if (nr === anfrage.current && !rueckfall) {
          setLaedt(false);
          setErsteLadung(false);
        }
      }
    })();
  }, [apiClient, q, seite, neuLaden, geheZuSeite, toast]);

  const seiten = Math.max(1, Math.ceil((gesamt || 0) / SEITENGROESSE));

  const auswahlUmschalten = (id) => {
    setAuswahl((alt) => (alt.includes(id) ? alt.filter((x) => x !== id) : [...alt, id]));
  };

  const alleAufSeite = kunden.length > 0 && kunden.every((k) => auswahl.includes(k.id));
  const seiteUmschalten = () => {
    setAuswahl(alleAufSeite ? [] : kunden.map((k) => k.id));
  };

  const loeschModusBeenden = () => {
    setLoeschModus(false);
    setAuswahl([]);
  };

  /* Was tatsächlich passiert, entscheidet der Server (AUDIT.md #18): ohne
     Beleg wird der Kunde gelöscht, sonst gesperrt und von persönlichen
     Angaben befreit. Deshalb steht hier seine Meldung, nicht unsere.
     Ein Kunde geht über `DELETE /customers/{id}`, mehrere über
     `POST /customers/bulk-delete`. */
  const loeschen = async () => {
    if (auswahl.length === 0) {
      toast({ title: 'Keine Auswahl', description: 'Bitte wählen Sie mindestens einen Kunden aus' });
      return;
    }
    const einer = auswahl.length === 1;
    const frage = einer
      ? 'Kunde wirklich löschen? Hängen Belege daran, bleibt der Datensatz gesperrt und ohne persönliche Angaben bestehen — die Belege müssen aufbewahrt werden.'
      : `${auswahl.length} Kunde(n) wirklich löschen? Wo Belege dranhängen, bleibt der Datensatz gesperrt bestehen.`;
    if (!(await confirm(frage))) return;
    try {
      if (einer) {
        const res = await apiClient.delete(`/customers/${auswahl[0]}`);
        toast({ title: res.data?.art === 'geloescht' ? 'Kunde gelöscht' : 'Kunde gesperrt',
                description: res.data?.meldung });
      } else {
        const res = await apiClient.post('/customers/bulk-delete', auswahl);
        toast({ title: 'Erledigt', description: res.data?.message });
      }
      setAuswahl([]);
      setNeuLaden((n) => n + 1);
    } catch (error) {
      toast({ title: 'Fehler beim Löschen',
              description: error.response?.data?.detail || 'Nur Admins können Kunden löschen',
              variant: 'destructive' });
    }
  };

  return {
    kunden, gesamt, q, seite, seiten, suchtext, setSuchtext, geheZuSeite,
    ersteLadung, laedt,
    loeschModus, setLoeschModus, loeschModusBeenden,
    auswahl, auswahlUmschalten, alleAufSeite, seiteUmschalten, loeschen,
  };
};

export default useKundenliste;
