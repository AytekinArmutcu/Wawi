import { useEffect, useRef, useState } from 'react';
import { ladefehler } from '../../utils/ladefehler';

/** Ab so vielen Zeichen fragt die Artikelsuche den Server. Ein einzelnes
 *  Zeichen trifft fast jeden Artikel und kostet am Server eine halbe Sekunde. */
export const ARTIKELSUCHE_AB = 2;

/** So lange wartet die Suche nach dem letzten Tastendruck. */
export const ARTIKELSUCHE_PAUSE_MS = 275;

/**
 * Artikelsuche am Server (seit 2026-11-24, CLAUDE.md §5.10):
 * `GET /articles/variant-search?q=` über die Artikel **aller** Produkte.
 *
 * Vorher suchte `matchArticles` im Browser über alle geladenen Artikel – dafür
 * musste jede Seite `GET /articles` samt aller Artikel laden. Hier:
 *
 * - **entprellt** (`ARTIKELSUCHE_PAUSE_MS`), erst **ab `ARTIKELSUCHE_AB`
 *   Zeichen**; darunter und beim Leeren des Felds sofort leer,
 * - eine **veraltete Antwort** (zu einem früheren Begriff) wird verworfen,
 * - ein Ladefehler wird gemeldet (`utils/ladefehler`), die Liste bleibt leer,
 * - eine Kappung (mehr als `limit` Treffer) steht in `gekappt`; das Suchfeld
 *   sagt es selbst, der Hinweis „Liste unvollständig“ von `apiClient` bleibt
 *   aus (`seitenweise: true`).
 *
 * Die Antwort hat die Form `[{ article, variants }]`, je Produkt nur die treffenden
 * Artikel und nur deren Kurzangaben (`id`, `article_number_7`, `name`,
 * `material`, `material_thickness`, `width`, `length`). Wer einen Treffer
 * übernimmt, lädt den vollen Artikel über `utils/produktAuswahl.ladeArtikel`.
 * Die Treffer im **Produktnamen** fügt `shared/articleSearch.sucheProdukte`
 * aus der Produktauswahl hinzu.
 *
 * @returns {{ treffer: Array<{article: object, variants: object[]}>,
 *   laedt: boolean, gesamt: number, gekappt: boolean }}
 */
export function useArtikelSuche(apiClient, begriff, { toast, limit } = {}) {
  const [stand, setStand] = useState({ begriff: '', treffer: [], gesamt: 0, gekappt: false });
  const [laedt, setLaedt] = useState(false);
  const toastRef = useRef(toast);
  toastRef.current = toast;
  const zaehler = useRef(0);

  const q = String(begriff || '').trim();
  const fragen = q.length >= ARTIKELSUCHE_AB;

  useEffect(() => {
    const nummer = ++zaehler.current;
    if (!fragen) {
      setLaedt(false);
      setStand({ begriff: '', treffer: [], gesamt: 0, gekappt: false });
      return undefined;
    }
    setLaedt(true);
    const timer = setTimeout(async () => {
      const params = limit ? { q, limit } : { q };
      let antwort = null;
      try {
        // `seitenweise`: die Kappung meldet das Suchfeld selbst („Weitere
        // Artikel gefunden“); der allgemeine Hinweis von `apiClient` („Liste
        // unvollständig“) wäre hier falsch – eine Suche ist eine Auswahl.
        antwort = await apiClient.get('/articles/variant-search', { params, seitenweise: true });
      } catch (fehler) {
        if (nummer !== zaehler.current) return;
        ladefehler((...args) => toastRef.current?.(...args), 'Artikelsuche')(fehler);
      }
      // Inzwischen wurde weitergetippt oder geleert: Antwort verwerfen.
      if (nummer !== zaehler.current) return;
      const kopf = antwort?.headers || {};
      setStand({
        begriff: q,
        treffer: Array.isArray(antwort?.data) ? antwort.data : [],
        gesamt: Number(kopf['x-total-count'] ?? kopf['X-Total-Count']) || 0,
        gekappt: String(kopf['x-truncated'] ?? kopf['X-Truncated'] ?? '') === 'true',
      });
      setLaedt(false);
    }, ARTIKELSUCHE_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [apiClient, q, fragen, limit]);

  // Unter der Mindestlänge sofort leer – nicht erst nach dem Effekt.
  if (!fragen) return { treffer: [], laedt: false, gesamt: 0, gekappt: false };
  return { treffer: stand.treffer, laedt, gesamt: stand.gesamt, gekappt: stand.gekappt };
}

export default useArtikelSuche;
