import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '../../ui/dialog';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Loader2, Warehouse } from 'lucide-react';
import apiClient from '../../../utils/apiClient';
import { sucheProdukte } from '../../shared/articleSearch';
import { useArtikelSuche } from '../../shared/useArtikelSuche';
import { useProduktAuswahl } from '../../shared/useProduktAuswahl';
import { waehlbareProdukte } from '../../../utils/produktAuswahl';
import { useToast } from '../../../hooks/use-toast';

/**
 * Lagerware anlegen oder bearbeiten.
 *
 * Der Stammsatz trägt bewusst **keine Menge** — er hält nur, was sich aus dem
 * Bestand nicht ableiten lässt: Festpreis, EK, Mindestbestand, Lieferant. Die
 * optionale Anfangsmenge beim Anlegen läuft über dieselbe Zugangsbuchung wie
 * der Button „Zugang buchen".
 *
 * Produkt und Artikel sind nach dem Anlegen **fest**: an ihnen hängt der
 * bereits gebuchte Bestand. Zum Wechseln entfernt man die Lagerware und legt
 * eine neue an.
 *
 * Props:
 *  - open, onClose, submitting
 *  - onConfirm(payload, existingId)
 *  - existing: vorhandener Stammsatz (Bearbeiten) oder null (Anlegen)
 *  - presetGroup: Bestandszeile, aus der heraus angelegt wird (Produkt/Artikel vorbelegt)
 */
const StockArticleModal = ({ open, onClose, onConfirm, existing, presetGroup, submitting = false }) => {
  const { toast } = useToast();
  // Schlanke Produktauswahl, geladen beim Öffnen (seit 2026-11-24, §5.10).
  // Die Artikel des gewählten Produkts kommen über `mitArtikeln`, die Suche
  // nach Artikelnummern läuft am Server (`useArtikelSuche`).
  const { produkte: articles, mitArtikeln, laedtArtikel } = useProduktAuswahl(apiClient, toast, { aktiv: open });
  const [suppliers, setSuppliers] = useState([]);
  const [articleSearch, setArticleSearch] = useState('');
  const [articleId, setArticleId] = useState('');
  const [variantId, setVariantId] = useState('');
  // Ein über die Nummernsuche gewählter Artikel (Kurzangaben vom Server), bis
  // die Artikel des Produkts geladen sind.
  const [treffer, setTreffer] = useState(null);
  const [priceVk, setPriceVk] = useState('');
  const [priceEk, setPriceEk] = useState('');
  const [minStock, setMinStock] = useState('');
  const [supplierId, setSupplierId] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [notes, setNotes] = useState('');
  const [initialQuantity, setInitialQuantity] = useState('');
  const [showArticleDropdown, setShowArticleDropdown] = useState(false);
  const articleBoxRef = useRef(null);
  const [error, setError] = useState('');
  const [lastOpen, setLastOpen] = useState(open);

  const isEdit = Boolean(existing);

  if (open && !lastOpen) {
    setArticleSearch('');
    setArticleId(existing?.article_id || presetGroup?.article_id || '');
    setVariantId(existing?.variant_id || presetGroup?.variant_id || '');
    setTreffer(null);
    setPriceVk(existing?.price_per_1000 ?? '');
    setPriceEk(existing?.purchase_price_per_1000 ?? '');
    setMinStock(existing?.min_stock ?? '');
    setSupplierId(existing?.supplier_id || '');
    setIsActive(existing ? existing.is_active !== false : true);
    setNotes(existing?.notes || '');
    setInitialQuantity('');
    setShowArticleDropdown(false);
    setError('');
    setLastOpen(true);
  } else if (!open && lastOpen) {
    setLastOpen(false);
  }

  useEffect(() => {
    if (!open) return;
    (async () => {
      try {
        const supRes = await apiClient.get('/suppliers');
        setSuppliers(supRes.data || []);
      } catch {
        setSuppliers([]);
      }
    })();
  }, [open]);

  // Klick außerhalb schließt die Vorschlagsliste. Der globale Handler der
  // Formularseiten greift hier nicht — das Modal hängt in einem Portal.
  useEffect(() => {
    if (!showArticleDropdown) return undefined;
    const close = (e) => {
      if (articleBoxRef.current && !articleBoxRef.current.contains(e.target)) {
        setShowArticleDropdown(false);
      }
    };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [showArticleDropdown]);

  // Stillgelegte Produkte stehen nicht zur Wahl, das gewählte bleibt (CLAUDE.md §5.1a).
  // Namen aus der Produktauswahl, Artikelnummern vom Server (ab 2 Zeichen).
  const artikelSuche = useArtikelSuche(apiClient, showArticleDropdown ? articleSearch : '', { toast });
  const matches = useMemo(
    () => sucheProdukte(waehlbareProdukte(articles, articleId), articleSearch, artikelSuche.treffer),
    [articles, articleId, articleSearch, artikelSuche.treffer]);

  const selectedArticle = articles.find((a) => a.id === articleId);
  const variants = selectedArticle?.variants || [];
  const artikelLaden = laedtArtikel(articleId) && !Array.isArray(selectedArticle?.variants);
  const artikelZahl = selectedArticle?.variants?.length ?? selectedArticle?.variant_count ?? 0;

  /** Produkt übernehmen — optional gleich mit der gesuchten Variante. Die
   *  Artikel des Produkts (zweites Feld) laden im Hintergrund nach. */
  const chooseArticle = (article, variant = null) => {
    setArticleId(article.id);
    setVariantId(variant?.id || '');
    setTreffer(variant);
    setArticleSearch(article.name || '');
    setShowArticleDropdown(false);
    mitArtikeln(article.id);
  };

  const handleConfirm = async () => {
    // Nur beim Anlegen: Produkt und Artikel liegen beim Bearbeiten fest, sind
    // dort gar nicht bedienbar und wandern auch nicht in die Payload — eine
    // Pflichtprüfung darauf könnte hier nur falsch anschlagen.
    if (!isEdit && !articleId) {
      setError('Bitte ein Produkt auswählen.');
      return;
    }
    const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v));
    const vk = num(priceVk);
    if (vk !== null && (!Number.isFinite(vk) || vk < 0)) {
      setError('Der Festpreis muss eine Zahl ab 0 sein.');
      return;
    }
    const initial = initialQuantity === '' ? null : parseInt(initialQuantity, 10);
    if (initial !== null && (!Number.isFinite(initial) || initial <= 0)) {
      setError('Die Anfangsmenge muss größer als 0 sein — oder leer bleiben.');
      return;
    }
    setError('');

    const supplier = suppliers.find((s) => s.id === supplierId);
    // Die Artikelnummer steht am vollen Produkt; ist es noch nicht geladen
    // (vorbelegte Bestandszeile, eben gewählter Treffer), jetzt laden.
    const vollesProdukt = !isEdit && articleId && !Array.isArray(selectedArticle?.variants)
      ? await mitArtikeln(articleId) : selectedArticle;
    const variant = (vollesProdukt?.variants || []).find((v) => v.id === variantId);
    const payload = {
      price_per_1000: vk,
      purchase_price_per_1000: num(priceEk),
      min_stock: minStock === '' ? 0 : parseInt(minStock, 10) || 0,
      supplier_id: supplierId || null,
      supplier_name: supplier?.name || null,
      is_active: isActive,
      notes: notes.trim() || null,
    };
    if (!isEdit) {
      // Schlüssel und Anfangsmenge gibt es nur beim Anlegen.
      payload.article_id = articleId;
      payload.article_name = selectedArticle?.name || null;
      payload.variant_id = variantId || null;
      payload.variant_number = variant?.article_number_7 || null;
      if (initial) {
        payload.initial_quantity = initial;
        payload.initial_note = 'Anfangsbestand';
      }
    }
    await onConfirm(payload, existing?.id);
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-lg" data-testid="stock-article-modal">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Warehouse className="h-5 w-5 text-[#86154B]" />
            {isEdit ? 'Lagerware bearbeiten' : 'Lagerware hinzufügen'}
          </DialogTitle>
          <DialogDescription>
            Eine Lagerware halten wir dauerhaft vorrätig. Der Bestand kommt aus
            dem Lager — hier stehen Festpreis und Mindestbestand.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 max-h-[60vh] overflow-y-auto pr-1">
          {isEdit || presetGroup ? (
            <div className="text-sm bg-gray-50 border rounded px-3 py-2">
              <span className="font-medium text-gray-900">
                {existing?.article_name || presetGroup?.article_name}
              </span>
              {(existing?.variant_number || presetGroup?.variant_number) && (
                <span className="text-gray-500 ml-2">
                  · {existing?.variant_number || presetGroup?.variant_number}
                </span>
              )}
              <p className="text-[11px] text-gray-500 mt-0.5">
                Produkt und Artikel liegen fest — daran hängt der gebuchte Bestand.
              </p>
            </div>
          ) : (
            <>
              <div className="relative" ref={articleBoxRef}>
                <label className="text-xs font-medium text-gray-600">Produkt *</label>
                <Input
                  type="text"
                  value={articleSearch}
                  onChange={(e) => {
                    setArticleSearch(e.target.value);
                    setShowArticleDropdown(true);
                    // Tippen verwirft die bisherige Wahl — sonst bliebe ein
                    // Produkt gesetzt, das im Feld gar nicht mehr steht.
                    if (articleId) { setArticleId(''); setVariantId(''); }
                  }}
                  onFocus={() => setShowArticleDropdown(true)}
                  placeholder="Produkt oder Artikelnr. suchen..."
                  data-testid="stock-article-product"
                />
                {showArticleDropdown && (
                  <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto">
                    {matches.length === 0 && !artikelSuche.laedt && (
                      <p className="p-3 text-xs text-gray-400 italic" data-testid="stock-article-no-match">
                        Kein Produkt und keine Artikelnr. gefunden.
                      </p>
                    )}
                    {matches.map(({ article, variants: hits }) => (
                      <div key={article.id} className="border-b last:border-b-0">
                        <button
                          type="button"
                          className="w-full text-left px-3 py-2 hover:bg-gray-50"
                          onClick={() => chooseArticle(article)}
                          data-testid={`stock-article-option-${article.id}`}
                        >
                          <span className="block text-sm font-medium text-gray-900">{article.name}</span>
                          <span className="block text-[11px] text-gray-400">
                            {article.variant_count ?? (article.variants || []).length} Artikel
                          </span>
                        </button>
                        {/* Treffer über die Artikelnummer: direkt anwählbar,
                            damit man sie nicht im zweiten Feld erneut sucht. */}
                        {hits.map((v) => (
                          <button
                            key={v.id}
                            type="button"
                            className="w-full text-left pl-7 pr-3 py-1.5 hover:bg-gray-50 border-t border-dashed"
                            onClick={() => chooseArticle(article, v)}
                            data-testid={`stock-article-variant-option-${v.id}`}
                          >
                            <span className="text-xs text-gray-700">
                              <span className="font-medium">{v.article_number_7 || v.name || v.id}</span>
                              {v.material ? <span className="text-gray-400"> · {v.material}</span> : null}
                              {v.material_thickness ? <span className="text-gray-400"> · {v.material_thickness} µm</span> : null}
                            </span>
                          </button>
                        ))}
                      </div>
                    ))}
                    {artikelSuche.laedt && (
                      <p className="p-3 text-xs text-gray-400 italic" data-testid="stock-article-searching">
                        Artikelnummern werden gesucht…
                      </p>
                    )}
                    {!artikelSuche.laedt && artikelSuche.gekappt && (
                      <p className="p-3 text-xs text-gray-400 italic">
                        Weitere Artikel gefunden – bitte die Suche genauer fassen.
                      </p>
                    )}
                  </div>
                )}
              </div>

              <div>
                <label className="text-xs font-medium text-gray-600">Artikel (Variante)</label>
                <select
                  className="form-input w-full text-sm"
                  value={variantId}
                  onChange={(e) => setVariantId(e.target.value)}
                  disabled={!articleId}
                  data-testid="stock-article-variant"
                >
                  <option value="">Ohne Variante</option>
                  {artikelLaden && <option value="" disabled>Artikel werden geladen…</option>}
                  {/* Ein über die Nummernsuche gewählter Artikel steht schon
                      fest, bevor die Artikel des Produkts geladen sind. */}
                  {treffer && treffer.id === variantId && !variants.some((v) => v.id === variantId) && (
                    <option value={treffer.id}>{treffer.article_number_7 || treffer.name || treffer.id}</option>
                  )}
                  {variants.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.article_number_7 || v.name || v.id}
                      {v.material ? ` · ${v.material}` : ''}
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-gray-500 mt-1">
                  {articleId
                    ? `Produkt hat ${artikelZahl} Artikel. „Ohne Variante" führt das Produkt als Ganzes als Lagerware.`
                    : 'Erst ein Produkt wählen — die Suche oben findet auch Artikelnummern.'}
                </p>
              </div>
            </>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-gray-600">Festpreis VK / 1.000 (€)</label>
              <Input
                type="number" step="0.01" min="0" placeholder="0.00"
                value={priceVk}
                onChange={(e) => setPriceVk(e.target.value)}
                data-testid="stock-article-vk"
              />
              <p className="text-[11px] text-gray-500 mt-1">
                Wird im Angebot vorbelegt und ist dort änderbar.
              </p>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">EK / 1.000 (€)</label>
              <Input
                type="number" step="0.01" min="0" placeholder="0.00"
                value={priceEk}
                onChange={(e) => setPriceEk(e.target.value)}
                data-testid="stock-article-ek"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-medium text-gray-600">Mindestbestand (Stk.)</label>
              <Input
                type="number" min="0" placeholder="0"
                value={minStock}
                onChange={(e) => setMinStock(e.target.value)}
                data-testid="stock-article-min"
              />
              <p className="text-[11px] text-gray-500 mt-1">
                Darunter meldet der Bestand „fast leer". 0 = nur bei leerem Lager warnen.
              </p>
            </div>
            <div>
              <label className="text-xs font-medium text-gray-600">Lieferant für Nachbestellungen</label>
              <select
                className="form-input w-full text-sm"
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
                data-testid="stock-article-supplier"
              >
                <option value="">Kein fester Lieferant – Preise per Einkaufsanfrage einholen</option>
                {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
              <p className="text-[11px] text-gray-500 mt-1">
                {supplierId
                  ? 'Nachbestellen legt direkt eine Bestellung bei diesem Lieferanten an.'
                  : 'Nachbestellen führt in eine Einkaufsanfrage, dort werden Preise angefragt. Den Lieferanten danach hier nachtragen.'}
              </p>
            </div>
          </div>

          {!isEdit && (
            <div>
              <label className="text-xs font-medium text-gray-600">Anfangsbestand (Stk., optional)</label>
              <Input
                type="number" min="1" placeholder="leer lassen, wenn noch nichts da ist"
                value={initialQuantity}
                onChange={(e) => setInitialQuantity(e.target.value)}
                data-testid="stock-article-initial-qty"
              />
              <p className="text-[11px] text-gray-500 mt-1">
                Wird als Zugang ins Lager gebucht. Ohne Menge steht die Lagerware
                mit Bestand 0 und roter Warnung in der Liste.
              </p>
            </div>
          )}

          <div>
            <label className="text-xs font-medium text-gray-600">Notiz (optional)</label>
            <Input
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              data-testid="stock-article-notes"
            />
          </div>

          <label className="flex items-center gap-2 text-sm cursor-pointer select-none">
            <input
              type="checkbox"
              className="h-4 w-4 rounded"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
              data-testid="stock-article-active"
            />
            Aktiv — inaktive Lagerware erscheint nicht im Angebotsformular
          </label>

          {error && <p className="text-xs text-red-600" data-testid="stock-article-error">{error}</p>}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={submitting} data-testid="stock-article-cancel">
            Abbrechen
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={submitting}
            className="bg-[#86154B] hover:bg-[#6e1140]"
            data-testid="stock-article-save"
          >
            {submitting ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Warehouse className="h-4 w-4 mr-1" />}
            {isEdit ? 'Speichern' : 'Anlegen'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export default StockArticleModal;
