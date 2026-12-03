/**
 * Welche Produkte in einer Auswahl für eine **neue** Position oder einen neuen
 * Stammsatz stehen (seit 2026-11-12, CLAUDE.md §5.1a).
 *
 * Ein **inaktives** (stillgelegtes) Produkt steht in keiner Auswahl mehr,
 * bleibt aber in bestehenden Belegen erhalten. Stilllegen ist der Weg, wenn
 * sich ein Produkt nicht löschen lässt, weil Belege darauf zeigen. Der Server
 * lehnt ein inaktives Produkt nicht ab – bestehende Vorgänge (Umwandlungen,
 * Nachbestellen) laufen weiter. Die Sperre ist allein diese Auswahl.
 *
 * Ein bereits **gewähltes** Produkt bleibt sichtbar, auch wenn es inzwischen
 * inaktiv ist – sonst ließe sich eine bestehende Position nicht mehr
 * bearbeiten. Vorbild: `kundenAuswahl.waehlbareKunden`.
 *
 * `sucheProdukte` (shared/articleSearch) filtert selbst nicht; gefiltert wird
 * vor dem Aufruf.
 */
export const waehlbareProdukte = (articles, gewaehlteId = null) =>
  (articles || []).filter((a) => a?.is_active !== false || (gewaehlteId && a.id === gewaehlteId));

/** Wie viele nicht gelöschte Produkte die Meldung beim Namen nennt. */
const NICHT_GELOESCHT_GENANNT = 3;

/**
 * Text zum Ergebnis von `POST /articles/bulk-delete` (seit 2026-11-12):
 * wie viele gelöscht, welche nicht und warum – bei mehr als drei
 * „und N weitere“. `teilweise`, wenn etwas stehen blieb.
 */
export const mehrfachLoeschenText = (data) => {
  const geloescht = data?.deleted_count ?? 0;
  const nicht = Array.isArray(data?.nicht_geloescht) ? data.nicht_geloescht : [];
  let text = `${geloescht} ${geloescht === 1 ? 'Produkt' : 'Produkte'} gelöscht.`;
  if (nicht.length) {
    const genannt = nicht.slice(0, NICHT_GELOESCHT_GENANNT)
      .map((n) => `${n.name || n.id} (${n.grund})`).join('; ');
    const rest = nicht.length - NICHT_GELOESCHT_GENANNT;
    text += ` Nicht gelöscht: ${genannt}${rest > 0 ? ` und ${rest} weitere` : ''}.`
      + ' Stattdessen lassen sie sich stilllegen.';
  }
  return { text, teilweise: nicht.length > 0 };
};


/**
 * Das **volle** Produkt samt allen seinen Artikeln laden
 * (`GET /articles/{id}`, seit 2026-11-24, CLAUDE.md §5.10).
 *
 * Die Produktauswahl (`GET /articles/lookup`) trägt bewusst keine Artikel;
 * wer die Artikel eines **gewählten** Produkts braucht (zweites Feld,
 * Vorbelegen der Spezifikation), lädt nur dieses eine. Ohne ID und bei 404
 * (gelöschtes Produkt) gibt es `null`; jeder andere Fehler geht an den
 * Aufrufer, der ihn meldet (`utils/ladefehler`).
 */
export const ladeProdukt = async (apiClient, id) => {
  if (!id) return null;
  try {
    const { data } = await apiClient.get(`/articles/${encodeURIComponent(id)}`);
    return data || null;
  } catch (fehler) {
    if (fehler?.response?.status === 404) return null;
    throw fehler;
  }
};

/**
 * Einen Artikel über seine ID laden, ohne die übrigen Artikel seines Produkts
 * (`GET /articles/variants/{id}`): `{ article, variant }` – `article` ist die
 * Zeile der Produktauswahl, `variant` der volle Artikel samt Spezifikation und
 * `template_values`. Ohne ID und bei 404 `null`, andere Fehler gehen an den
 * Aufrufer.
 *
 * Für Stellen, die eine Variante vorher in der global geladenen Produktliste
 * suchten: Bestellimport, Lagerware, Nachbestellen, ein Treffer der
 * Artikelsuche.
 */
export const ladeArtikel = async (apiClient, variantId) => {
  if (!variantId) return null;
  try {
    const { data } = await apiClient.get(`/articles/variants/${encodeURIComponent(variantId)}`);
    return data?.variant ? data : null;
  } catch (fehler) {
    if (fehler?.response?.status === 404) return null;
    throw fehler;
  }
};

export default waehlbareProdukte;
