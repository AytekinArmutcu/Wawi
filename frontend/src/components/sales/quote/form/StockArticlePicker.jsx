import React, { useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../../ui/dialog';
import { Button } from '../../../ui/button';
import { Warehouse } from 'lucide-react';
import SearchField from '../../../shared/SearchField';

const formatPrice = (v) => (v === null || v === undefined || v === ''
  ? 'kein Festpreis'
  : `${Number(v).toLocaleString('de-DE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} € / 1.000`);

/**
 * Auswahl einer Lagerware für eine Angebotsposition.
 *
 * Zeigt den freien Bestand mit an — er entscheidet nicht über die Auswahl
 * (angeboten werden darf auch mehr, die Differenz wird nachbestellt), aber man
 * soll sehen, worauf man sich einlässt.
 *
 * Gefiltert wird hier, nicht in `SearchField` — die Trefferregeln unterscheiden
 * sich je Liste (hier zählen Produktname und Artikelnummer).
 */
const StockArticlePicker = ({ open, onClose, onSelect, stockArticles, availableStock }) => {
  const [search, setSearch] = useState('');

  const list = stockArticles || [];
  const filtered = search.trim()
    ? list.filter((sa) => {
        const q = search.toLowerCase();
        return (sa.article_name || '').toLowerCase().includes(q)
          || (sa.variant_number || '').toLowerCase().includes(q);
      })
    : list;

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-lg" data-testid="stock-article-picker">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Warehouse className="h-5 w-5 text-[#86154B]" /> Lagerware auswählen
          </DialogTitle>
          <DialogDescription>
            Ware, die wir dauerhaft vorhalten. Der Festpreis wird übernommen und
            bleibt in der Position änderbar.
          </DialogDescription>
        </DialogHeader>

        <SearchField
          value={search}
          onChange={setSearch}
          placeholder="Produkt oder Artikel suchen..."
          resultCount={filtered.length}
          totalCount={list.length}
          entityLabel="Lagerwaren"
          testId="stock-picker-search"
        />

        <div className="max-h-[45vh] overflow-y-auto border rounded divide-y">
          {filtered.length === 0 && (
            <p className="text-sm text-gray-400 italic p-4 text-center" data-testid="stock-picker-empty">
              {list.length === 0
                ? 'Es ist noch keine Lagerware angelegt (Logistik → Lagerbestand).'
                : 'Keine Lagerware gefunden.'}
            </p>
          )}
          {filtered.map((sa) => {
            const free = availableStock(sa.article_id, sa.variant_id);
            return (
              <button
                key={sa.id}
                type="button"
                className="w-full text-left px-3 py-2.5 hover:bg-gray-50 flex items-center justify-between gap-3"
                onClick={() => onSelect(sa)}
                data-testid={`stock-picker-option-${sa.id}`}
              >
                <span className="min-w-0">
                  <span className="block text-sm font-medium text-gray-900 truncate">{sa.article_name}</span>
                  <span className="block text-xs text-gray-500 truncate">
                    {sa.variant_number || 'ohne Artikel'} · {formatPrice(sa.price_per_1000)}
                  </span>
                </span>
                <span
                  className={`text-xs font-semibold tabular-nums flex-shrink-0 ${free > 0 ? 'text-emerald-700' : 'text-red-600'}`}
                >
                  {free.toLocaleString('de-DE')} Stk.
                </span>
              </button>
            );
          })}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} data-testid="stock-picker-cancel">
            Abbrechen
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockArticlePicker;
