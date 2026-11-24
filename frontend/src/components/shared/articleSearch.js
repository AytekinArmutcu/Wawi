/**
 * Produktsuche über Name **und** Artikelnummer.
 *
 * Ein Produkt (`articles`) hat mehrere Artikel (`variants`), und im Alltag
 * greift man oft direkt nach der 7-stelligen Artikelnummer. Eine Suche, die nur
 * den Produktnamen kennt, findet sie nicht — genau das war in
 * `InquiryPositionForm` der Fall, obwohl der Platzhalter „Name, Nummer"
 * versprach.
 *
 * Rückgabe ist eine Liste `{ article, variants }`. `variants` enthält **nur die
 * Treffer**, nicht alle Varianten des Produkts: Wer eine Nummer eintippt, meint
 * genau diesen Artikel, und die Oberfläche kann ihn als eigene Zeile anbieten,
 * die Produkt und Variante in einem Schritt setzt. Bei einem reinen
 * Namenstreffer bleibt `variants` leer — dort wählt man den Artikel wie gehabt
 * im zweiten Feld.
 *
 * Ohne Suchbegriff kommen alle Produkte ohne Varianten-Zeilen zurück.
 */
export const matchArticles = (articles, term) => {
  const q = (term || '').trim().toLowerCase();
  if (!q) return (articles || []).map((article) => ({ article, variants: [] }));
  return (articles || [])
    .map((article) => {
      const nameHit = (article.name || '').toLowerCase().includes(q);
      const variants = (article.variants || []).filter((v) =>
        (v.article_number_7 || '').toLowerCase().includes(q)
        || (v.name || '').toLowerCase().includes(q));
      if (!nameHit && variants.length === 0) return null;
      return { article, variants };
    })
    .filter(Boolean);
};

/**
 * Produktsuche ohne die Artikel aller Produkte (seit 2026-11-24, CLAUDE.md
 * §5.10) – dieselbe Form `[{ article, variants }]` wie `matchArticles`.
 *
 * - `produkte`: die schlanke Produktauswahl (`shared/useProduktAuswahl`),
 *   vorher durch `waehlbareProdukte` gefiltert. Ein Treffer im **Namen**
 *   kommt von hier.
 * - `artikelTreffer`: die Antwort der Artikelsuche am Server
 *   (`shared/useArtikelSuche`). Ihr Produkt wird über die ID in `produkte`
 *   nachgeschlagen; steht es dort nicht (stillgelegt und nicht gewählt),
 *   erscheint der Treffer nicht.
 *
 * Gezeigt werden nur Artikel, die zum **aktuellen** Begriff passen. Die
 * Serverantwort kann zu einem kürzeren Begriff gehören (entprellt), dann
 * fallen nicht mehr passende Zeilen hier heraus. Die Artikel eines schon
 * geladenen Produkts durchsucht die Funktion nicht – die Nummernsuche ist
 * Sache des Servers. Ohne Begriff kommen alle Produkte ohne Artikelzeilen
 * zurück. Reihenfolge wie `produkte` (nach Name).
 *
 * `matchArticles` bleibt daneben für die Produktliste, die noch alle Artikel
 * lädt (`ArticlesPage`).
 */
export const sucheProdukte = (produkte, begriff, artikelTreffer = []) => {
  const q = (begriff || '').trim().toLowerCase();
  const liste = produkte || [];
  if (!q) return liste.map((article) => ({ article, variants: [] }));
  const bekannt = new Set(liste.map((p) => p.id));
  const passt = (v) => (v?.article_number_7 || '').toLowerCase().includes(q)
    || (v?.name || '').toLowerCase().includes(q);
  const artikelJeProdukt = new Map();
  (artikelTreffer || []).forEach((t) => {
    const id = t?.article?.id;
    if (!bekannt.has(id)) return;
    const variants = (t.variants || []).filter(passt);
    if (variants.length) artikelJeProdukt.set(id, [...(artikelJeProdukt.get(id) || []), ...variants]);
  });
  return liste
    .filter((p) => (p.name || '').toLowerCase().includes(q) || artikelJeProdukt.has(p.id))
    .map((article) => ({ article, variants: artikelJeProdukt.get(article.id) || [] }));
};

export default matchArticles;
