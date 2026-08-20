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

export default matchArticles;
