import React from 'react';

import { kurzangaben } from './produktAnzeige';

/**
 * Treffer der Artikelsuche über der Produkttabelle (seit 2026-11-25).
 *
 * Die Server-Antwort kommt je Produkt gruppiert (`[{ article, variants }]`,
 * `GET /articles/variant-search`); je Produkt steht eine Gruppe mit
 * `data-testid="produkt-artikeltreffer-<Produkt-ID>"` (wie die Trefferzeile
 * der alten Liste), darin je treffendem Artikel eine Zeile. Ein Klick öffnet
 * das Produkt im Reiter „Artikel“ mit der Nummer im Suchfeld.
 */
const ArtikelTreffer = ({ treffer, gekappt, gesperrt, onArtikel }) => {
  if (!treffer.length) return null;
  return (
    <div className="card" data-testid="artikel-treffer">
      <div className="card-body">
        <h2 className="text-sm font-semibold text-gray-700 mb-2">Artikel-Treffer</h2>
        <div className="divide-y divide-gray-100">
          {treffer.map(({ article, variants }) => (
            <div key={article.id} data-testid={`produkt-artikeltreffer-${article.id}`}>
              {(variants || []).map((artikel) => {
                const kurz = kurzangaben(artikel);
                return (
                  <button
                    key={artikel.id}
                    type="button"
                    disabled={gesperrt}
                    onClick={() => onArtikel(article, artikel)}
                    className="w-full text-left flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-2 py-1.5 rounded hover:bg-[#86154B]/5 disabled:opacity-50 disabled:cursor-not-allowed"
                    data-testid={`artikeltreffer-${artikel.id}`}
                  >
                    <span className="font-mono text-sm font-medium text-gray-900">
                      {artikel.article_number_7 || artikel.name || artikel.id}
                    </span>
                    <span className="text-sm text-gray-700">{article.name}</span>
                    {kurz && <span className="text-xs text-gray-500">{kurz}</span>}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
        {gekappt && (
          <p className="mt-2 text-xs text-gray-500" data-testid="artikel-treffer-gekappt">
            Weitere Artikel gefunden – bitte die Suche genauer fassen.
          </p>
        )}
      </div>
    </div>
  );
};

export default ArtikelTreffer;
