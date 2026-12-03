import React, { useEffect } from 'react';
import { Plus, Trash2, X, Search } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { PositionSpecifications } from './PositionSpecifications';
import TemplateFieldsSection from '../../shared/TemplateFieldsSection';
import AttachmentUploader from '../../shared/AttachmentUploader';
import StaffelmengenFeld from '../../shared/StaffelmengenFeld';
import { sucheProdukte } from '../../shared/articleSearch';
import { useArtikelSuche } from '../../shared/useArtikelSuche';
import ProductSpecDisplay from '../../shared/ProductSpecDisplay';
import TemplateValuesDisplay from '../../shared/TemplateValuesDisplay';
import { createPropertyResolver } from '../../../utils/propertyResolver';
import { ladeArtikel, waehlbareProdukte } from '../../../utils/produktAuswahl';
import { ladefehler } from '../../../utils/ladefehler';

export const InquiryPositionForm = ({
  position, posIndex, canRemove,
  articles, suppliers, productSettings, weightRules, productTemplates = [],
  // Produktauswahl ohne Artikel (`shared/useProduktAuswahl`, §5.10):
  // `mitArtikeln(id)` lädt die Artikel des gewählten Produkts nach,
  // `laedtArtikel(id)` sagt, ob sie noch unterwegs sind.
  mitArtikeln, laedtArtikel,
  articleSearchTerm, onArticleSearchTermChange,
  showArticleDropdown, onShowArticleDropdown,
  variantSearchTerm, onVariantSearchTermChange,
  showVariantDropdown, onShowVariantDropdown,
  poSearch,
  // Beim Betreten eines Suchfelds (Produkt, Artikel, Bestellimport): schließt
  // alle offenen Suchlisten, danach öffnet das Feld seine eigene. So ist immer
  // höchstens eine Liste offen, auch beim Wechsel per Tab. Optional.
  onSearchFocus,
  customerId, apiClient, toast,
  onUpdate, onRemove,
  onPatchPosition,
  onAddRptInfo, onUpdateRptInfo, onRemoveRptInfo,
  onAttachmentsChange,
  onSaveVariant,
  onDuplicateForDimensions,
  groupPositions,
  // RPT-Infos und der Import aus einer früheren Bestellung gehören zur Anfrage.
  // Das Angebotsformular (quote/form/) blendet den Block aus.
  showOrderImport = true,
  // Lagerware: Produkt, Artikel und Spezifikation stehen fest (§5.5c). Sie sind
  // dann nur noch zu **lesen** — die Ware liegt fertig im Lager, eine hier
  // geänderte Materialstärke gäbe es dort nicht. Menge, Staffeln und Anhänge
  // bleiben bearbeitbar, die gehören zum Kundenauftrag und nicht zum Produkt.
  specsLocked = false,
}) => {
  const selectedArticle = articles.find(a => a.id === position.article_id);
  const resolveProperty = createPropertyResolver(productSettings);

  // Die Artikel des gewählten Produkts nachladen – beim Wählen, beim Öffnen
  // eines bestehenden Belegs, nach Duplizieren und Import. `mitArtikeln` lädt
  // je Produkt höchstens einmal.
  useEffect(() => {
    if (position.article_id && mitArtikeln && !specsLocked) mitArtikeln(position.article_id);
  }, [position.article_id, mitArtikeln, specsLocked]);
  const artikelLaden = Boolean(laedtArtikel?.(position.article_id)) && !Array.isArray(selectedArticle?.variants);
  const artikelZahl = selectedArticle?.variants?.length ?? selectedArticle?.variant_count ?? 0;

  // Sucht über Produktname (aus der Produktauswahl) **und** Artikelnummer (am
  // Server, ab 2 Zeichen, nur solange die Liste offen ist). Treffer über die
  // Nummer kommen als eigene Zeilen unter dem Produkt zurück und setzen beim
  // Klick Produkt und Artikel in einem Schritt. Stillgelegte Produkte stehen
  // nicht zur Wahl, das gewählte bleibt (`waehlbareProdukte`).
  const artikelSuche = useArtikelSuche(apiClient, showArticleDropdown ? articleSearchTerm : '', { toast });
  const articleMatches = sucheProdukte(
    waehlbareProdukte(articles, position.article_id), articleSearchTerm, artikelSuche.treffer);

  const getFilteredVariants = () => {
    if (!selectedArticle?.variants) return [];
    if (!variantSearchTerm) return selectedArticle.variants;
    const term = variantSearchTerm.toLowerCase();
    return selectedArticle.variants.filter(v =>
      v.name?.toLowerCase().includes(term) ||
      v.article_number_7?.toLowerCase().includes(term)
    );
  };

  const applyPatch = (patch) => {
    if (onPatchPosition) {
      onPatchPosition(patch);
    } else {
      Object.entries(patch).forEach(([k, v]) => onUpdate(k, v));
    }
  };

  // Produkt-Patch: setzt Produkt und **setzt die Template-Werte zurück**, weil
  // ein anderes Produkt ein anderes Formular bedeutet.
  const articlePatch = (article) => {
    const tpl = productTemplates.find((t) => t.is_active && t.article_id === article.id);
    const defaults = {};
    (tpl?.fields || []).forEach((f) => {
      if (f.default_value !== null && f.default_value !== undefined) {
        defaults[f.key] = f.default_value;
      }
    });
    return {
      article_id: article.id,
      article_name: article.name,
      template_id: tpl?.id || null,
      template_version: tpl?.version || null,
      template_values: defaults,
    };
  };

  // Varianten-Patch: übernimmt die Spezifikation der gewählten Variante, damit
  // material_look, print_motif, template_values usw. im Formular stehen.
  const VARIANT_KEYS = [
    'material', 'material_thickness', 'material_look',
    'width', 'length', 'bottom_width', 'bottom_fold',
    'header_size', 'side_pocket', 'folds', 'flap',
    'print_sides', 'color_count', 'print_motif',
    'compound_materials',
    'template_id', 'template_version', 'template_values',
  ];
  const variantPatch = (variant) => {
    const patch = { variant_id: variant.id, variant_number: variant.article_number_7 || variant.name || '' };
    VARIANT_KEYS.forEach((k) => {
      if (variant[k] !== undefined && variant[k] !== null) {
        patch[k] = variant[k];
      }
    });
    return patch;
  };

  const handleSelectArticle = (article) => {
    applyPatch(articlePatch(article));
    onArticleSearchTermChange(article.name);
    onShowArticleDropdown(false);
  };

  const handleSelectVariant = (variant) => {
    applyPatch(variantPatch(variant));
    onVariantSearchTermChange(variant.article_number_7 || variant.name || '');
    onShowVariantDropdown(false);
  };

  /** Treffer über die Artikelnummer: Produkt und Artikel in **einem** Patch.
   *  Zwei getrennte Aufrufe wären zwar auch korrekt, aber der Produkt-Patch
   *  setzt `template_values` zurück — in einem Patch kann die Variante ihre
   *  Werte darüberlegen, ohne auf die Reihenfolge angewiesen zu sein.
   *
   *  Die Artikelsuche liefert nur Kurzangaben; die Spezifikation samt
   *  `template_values` kommt über `ladeArtikel` (ein Artikel, nicht das ganze
   *  Produkt). */
  const handleSelectArticleVariant = async (article, treffer) => {
    onShowArticleDropdown(false);
    let geladen;
    try {
      geladen = await ladeArtikel(apiClient, treffer.id);
    } catch (fehler) {
      ladefehler(toast, 'Artikel')(fehler);
      return;
    }
    if (!geladen) {
      toast({ title: 'Artikel nicht gefunden', description: 'Der Artikel wurde inzwischen gelöscht.', variant: 'destructive' });
      return;
    }
    const variant = geladen.variant;
    applyPatch({ ...articlePatch(article), ...variantPatch(variant) });
    onArticleSearchTermChange(article.name);
    onVariantSearchTermChange(variant.article_number_7 || variant.name || '');
  };

  return (
    <div className="card" data-testid={`position-card-${posIndex}`}>
      <div className="card-header flex justify-between items-center">
        <h3 className="card-title">Position {position.position_number}</h3>
        <div className="flex items-center gap-2">
          {canRemove && (
            <Button type="button" size="sm" variant="ghost" onClick={onRemove}>
              <Trash2 className="h-4 w-4 text-red-500" />
            </Button>
          )}
        </div>
      </div>
      <div className="card-body space-y-6">
        {/* RPT-Info Section */}
        {showOrderImport && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <label className="form-label mb-0 font-semibold">RPT-Info</label>
            <div className="flex gap-2">
              <Button type="button" size="sm" variant="outline" onClick={onAddRptInfo}>
                <Plus className="h-4 w-4 mr-1" />
                RPT-Info hinzuf&uuml;gen
              </Button>
            </div>
          </div>

          {/* Purchase Order Search */}
          <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg">
            <label className="form-label text-xs text-blue-700 mb-1">
              <Search className="h-3 w-3 inline mr-1" />
              Aus vorheriger Bestellung importieren
            </label>
            <div className="relative">
              <Input
                value={poSearch.term}
                onChange={(e) => poSearch.onSearch(e.target.value)}
                onFocus={() => {
                  onSearchFocus?.();
                  if (poSearch.results.length > 0) poSearch.onShowDropdown(true);
                }}
                placeholder="Bestellnummer suchen (z.B. BEST-...)"
                className="text-sm pr-8"
              />
              {poSearch.loading && (
                <div className="absolute right-2 top-1/2 -translate-y-1/2">
                  <div className="animate-spin h-4 w-4 border-2 border-[#86154B] border-t-transparent rounded-full"></div>
                </div>
              )}
              {poSearch.showDropdown && poSearch.results.length > 0 && (
                <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-auto">
                  {poSearch.results.map((po) => (
                    <button
                      key={po.id}
                      type="button"
                      onClick={() => poSearch.onSelect(po)}
                      className="w-full px-3 py-2 text-left hover:bg-blue-50 border-b last:border-b-0"
                    >
                      <div className="font-medium text-sm">{po.order_number}</div>
                      <div className="text-xs text-gray-500">
                        {po.customer_name} &bull; {po.items_count} Position(en)
                        {po.created_at && ` • ${new Date(po.created_at).toLocaleDateString('de-DE')}`}
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <p className="text-xs text-[#86154B] mt-1">
              Suchen Sie nach einer Bestellnummer, um Positionen mit allen Eigenschaften zu importieren.
            </p>
          </div>

          {/* RPT Info Rows */}
          {position.rpt_infos && position.rpt_infos.length > 0 && (
            position.rpt_infos.map((rptInfo, rptIndex) => (
              <div key={rptInfo.id || rptIndex} className="flex gap-3 p-3 bg-gray-50 rounded-lg border">
                <div className="flex-1">
                  <label className="form-label text-xs">Bestellnummer</label>
                  <Input
                    value={rptInfo.order_number || ''}
                    onChange={(e) => onUpdateRptInfo(rptIndex, 'order_number', e.target.value)}
                    placeholder="Optional"
                    className="text-sm"
                  />
                </div>
                <div className="flex-1">
                  <label className="form-label text-xs">Datum</label>
                  <Input
                    type="date"
                    value={rptInfo.date || ''}
                    onChange={(e) => onUpdateRptInfo(rptIndex, 'date', e.target.value)}
                    className="text-sm"
                  />
                </div>
                <div className="flex-1">
                  <label className="form-label text-xs">Menge</label>
                  <Input
                    type="number"
                    value={rptInfo.quantity || ''}
                    onChange={(e) => onUpdateRptInfo(rptIndex, 'quantity', e.target.value)}
                    placeholder="Stück"
                    className="text-sm"
                  />
                </div>
                <div className="flex-1">
                  <label className="form-label text-xs">Letzter Einkaufspreis/1000 (&euro;)</label>
                  <Input
                    type="number"
                    step="0.01"
                    value={rptInfo.price_per_1000 || ''}
                    onChange={(e) => onUpdateRptInfo(rptIndex, 'price_per_1000', e.target.value)}
                    className="text-sm"
                  />
                  {/* Ein Einkaufspreis, kein VK (seit 2026-11-25, CLAUDE.md §5.5g). */}
                  <p className="text-xs text-gray-500 mt-1">Geht an den Lieferanten, nicht ins Angebot.</p>
                </div>
                <div className="flex-1">
                  <label className="form-label text-xs">Lieferant</label>
                  <select
                    className="form-input w-full text-sm"
                    value={rptInfo.supplier_id || ''}
                    onChange={(e) => {
                      const supplier = suppliers.find(s => s.id === e.target.value);
                      onUpdateRptInfo(rptIndex, 'supplier_id', e.target.value);
                      onUpdateRptInfo(rptIndex, 'supplier_name', supplier?.name || '');
                    }}
                  >
                    <option value="">-- W&auml;hlen --</option>
                    {suppliers.map(supplier => (
                      <option key={supplier.id} value={supplier.id}>{supplier.name}</option>
                    ))}
                  </select>
                </div>
                <div className="flex items-end pb-1">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => onRemoveRptInfo(rptIndex)}
                    className="text-red-500 hover:text-red-700"
                  >
                    <X className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            ))
          )}
        </div>
        )}

        {/* Produktauswahl */}
        {specsLocked ? (
          <div className="grid grid-cols-2 gap-4" data-testid={`position-locked-article-${posIndex}`}>
            <div>
              <label className="form-label">Produkt</label>
              <p className="font-medium text-gray-900">{position.article_name || '—'}</p>
            </div>
            <div>
              <label className="form-label">Artikel</label>
              <p className="font-medium text-gray-900">{position.variant_number || '—'}</p>
            </div>
          </div>
        ) : (
        <div className={`grid gap-4 ${position.rpt_infos?.length > 0 ? 'grid-cols-2' : 'grid-cols-3'}`}>
          <div className="relative">
            <label className="form-label">Produkt *</label>
            <Input
              type="text"
              className="form-input"
              value={articleSearchTerm}
              onChange={(e) => {
                onArticleSearchTermChange(e.target.value);
                onShowArticleDropdown(true);
                if (!e.target.value) {
                  onUpdate('article_id', '');
                  onUpdate('article_name', '');
                }
              }}
              onFocus={(e) => {
                e.stopPropagation();
                onSearchFocus?.();
                onShowArticleDropdown(true);
              }}
              onClick={(e) => e.stopPropagation()}
              placeholder="Produkt oder Artikelnr. suchen..."
              required
              data-testid={`article-search-${posIndex}`}
            />
            {showArticleDropdown && (articleMatches.length > 0 || artikelSuche.laedt) && (
              <div
                className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto"
                onClick={(e) => e.stopPropagation()}
              >
                {articleMatches.map(({ article, variants: hits }) => (
                  <div key={article.id} className="border-b last:border-b-0">
                    <div
                      className="p-3 hover:bg-gray-50 cursor-pointer"
                      onClick={() => handleSelectArticle(article)}
                      data-testid={`article-option-${posIndex}-${article.id}`}
                    >
                      <p className="font-medium text-sm">{article.name}</p>
                    </div>
                    {/* Treffer über die Artikelnummer: direkt anwählbar, sonst
                        müsste man dieselbe Nummer im Artikel-Feld erneut suchen. */}
                    {hits.map(v => (
                      <div
                        key={v.id}
                        className="pl-7 pr-3 py-1.5 hover:bg-gray-50 cursor-pointer border-t border-dashed"
                        onClick={() => handleSelectArticleVariant(article, v)}
                        data-testid={`article-variant-option-${posIndex}-${v.id}`}
                      >
                        <span className="text-xs text-gray-700">
                          <span className="font-medium">{v.article_number_7 || v.name || v.id}</span>
                          {v.material ? <span className="text-gray-400"> · {v.material}</span> : null}
                          {v.material_thickness ? <span className="text-gray-400"> · {v.material_thickness} µm</span> : null}
                        </span>
                      </div>
                    ))}
                  </div>
                ))}
                {artikelSuche.laedt && (
                  <div className="p-2 text-xs text-gray-500" data-testid={`article-search-loading-${posIndex}`}>
                    Artikelnummern werden gesucht…
                  </div>
                )}
                {!artikelSuche.laedt && artikelSuche.gekappt && (
                  <div className="p-2 text-xs text-gray-500">
                    Weitere Artikel gefunden – bitte die Suche genauer fassen.
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="relative">
            <label className="form-label">Artikel (optional)</label>
            {selectedArticle && (
              <p className="text-xs text-gray-500 mb-1">
                Produkt hat {artikelZahl} Artikel
              </p>
            )}
            <Input
              type="text"
              className="form-input"
              value={variantSearchTerm}
              onChange={(e) => {
                onVariantSearchTermChange(e.target.value);
                onShowVariantDropdown(true);
                if (!e.target.value) {
                  onUpdate('variant_id', '');
                  onUpdate('variant_number', '');
                }
              }}
              onFocus={(e) => {
                e.stopPropagation();
                onSearchFocus?.();
                if (selectedArticle?.variants?.length > 0) {
                  onShowVariantDropdown(true);
                }
              }}
              onClick={(e) => e.stopPropagation()}
              placeholder={artikelLaden
                ? "Artikel werden geladen…"
                : selectedArticle?.variants?.length > 0
                  ? "Artikel suchen (Nr)..."
                  : "Keine Artikel verfügbar"}
              disabled={!selectedArticle?.variants || selectedArticle.variants.length === 0}
              data-testid={`variant-search-${posIndex}`}
            />
            {selectedArticle?.variants?.length > 0 && showVariantDropdown && (
              <div
                className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto"
                onClick={(e) => e.stopPropagation()}
              >
                <div
                  className="p-3 hover:bg-gray-50 cursor-pointer border-b"
                  onClick={() => {
                    onUpdate('variant_id', '');
                    onUpdate('variant_number', '');
                    onVariantSearchTermChange('');
                    onShowVariantDropdown(false);
                  }}
                >
                  <p className="font-medium text-sm">Kein Artikel / Basis</p>
                </div>
                {getFilteredVariants().map(variant => (
                  <div
                    key={variant.id}
                    className="p-3 hover:bg-gray-50 cursor-pointer border-b last:border-b-0"
                    onClick={() => handleSelectVariant(variant)}
                  >
                    <p className="font-medium text-sm">{variant.article_number_7 || variant.name}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        )}

        {/* Produkteigenschaften */}
        {specsLocked ? (
          <div className="border-t pt-4" data-testid={`position-locked-specs-${posIndex}`}>
            <h4 className="font-semibold text-gray-900 mb-2">Produkteigenschaften</h4>
            <p className="text-xs text-gray-500 mb-3">
              Lagerware liegt fertig im Lager — die Spezifikation ist Teil des
              Artikels und lässt sich hier nicht ändern. Sie wird unter
              Logistik &rarr; Lagerbestand gepflegt.
            </p>
            <div className="bg-gray-50 rounded-lg p-3">
              <ProductSpecDisplay item={position} resolveProperty={resolveProperty} />
            </div>
            <TemplateValuesDisplay
              templateId={position.template_id}
              templateVersion={position.template_version}
              templateValues={position.template_values}
              apiClient={apiClient}
            />
          </div>
        ) : (
          <>
            <PositionSpecifications
              article={selectedArticle}
              position={position}
              productSettings={productSettings}
              weightRules={weightRules}
              onUpdate={onUpdate}
              onDuplicateForDimensions={onDuplicateForDimensions}
              groupPositions={groupPositions}
            />

            {/* Dynamic Product Template */}
            <TemplateFieldsSection
              template={(productTemplates || []).find((t) => t.is_active && t.article_id === position.article_id) || null}
              templateValues={position.template_values || {}}
              onChange={(vals) => {
                if (onPatchPosition) {
                  onPatchPosition({ template_values: vals });
                } else {
                  onUpdate('template_values', vals);
                }
              }}
            />
          </>
        )}

        {/* Staffelmengen (verschoben hinter das Template) */}
        <StaffelmengenFeld
          staffedPrices={position.staffed_prices}
          onChange={(liste) => onUpdate('staffed_prices', liste)}
          testId={`staffed-prices-section-${posIndex}`}
        />

        {/* Anh&auml;nge pro Position — Dateien werden beim gew&auml;hlten Kunden hinterlegt */}
        <AttachmentUploader
          className="mt-4"
          customerId={customerId}
          attachments={position.attachments}
          onChange={onAttachmentsChange}
          apiClient={apiClient}
          toast={toast}
          testIdPrefix={`position-${posIndex}-attachment`}
        />
      </div>
    </div>
  );
};
