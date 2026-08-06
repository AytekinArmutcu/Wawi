import React from 'react';
import { Plus, Trash2, X, Search, Upload, Paperclip } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { PositionSpecifications } from './PositionSpecifications';
import TemplateFieldsSection from '../../shared/TemplateFieldsSection';

export const InquiryPositionForm = ({
  position, posIndex, canRemove,
  articles, suppliers, productSettings, weightRules, productTemplates = [],
  articleSearchTerm, onArticleSearchTermChange,
  showArticleDropdown, onShowArticleDropdown,
  variantSearchTerm, onVariantSearchTermChange,
  showVariantDropdown, onShowVariantDropdown,
  poSearch,
  uploadingFile,
  onUpdate, onRemove,
  onPatchPosition,
  onAddRptInfo, onUpdateRptInfo, onRemoveRptInfo,
  onFileUpload, onRemoveAttachment,
  onSaveVariant,
  onDuplicateForDimensions,
  groupPositions,
}) => {
  const selectedArticle = articles.find(a => a.id === position.article_id);

  const getFilteredArticles = () => {
    if (!articleSearchTerm) return articles;
    const term = articleSearchTerm.toLowerCase();
    return articles.filter(article =>
      article.name?.toLowerCase().includes(term)
    );
  };

  const getFilteredVariants = () => {
    if (!selectedArticle?.variants) return [];
    if (!variantSearchTerm) return selectedArticle.variants;
    const term = variantSearchTerm.toLowerCase();
    return selectedArticle.variants.filter(v =>
      v.name?.toLowerCase().includes(term) ||
      v.article_number_7?.toLowerCase().includes(term)
    );
  };

  const handleSelectArticle = (article) => {
    // Atomic patch: article + reset template values when article changes
    const tpl = productTemplates.find((t) => t.is_active && t.article_id === article.id);
    const defaults = {};
    (tpl?.fields || []).forEach((f) => {
      if (f.default_value !== null && f.default_value !== undefined) {
        defaults[f.key] = f.default_value;
      }
    });
    if (onPatchPosition) {
      onPatchPosition({
        article_id: article.id,
        article_name: article.name,
        template_id: tpl?.id || null,
        template_version: tpl?.version || null,
        template_values: defaults,
      });
    } else {
      onUpdate('article_id', article.id);
    }
    onArticleSearchTermChange(article.name);
    onShowArticleDropdown(false);
  };

  const handleSelectVariant = (variant) => {
    // Copy variant properties into the position (so material_look, print_motif,
    // template_values etc. populate the form when an existing variant is picked).
    const VARIANT_KEYS = [
      'material', 'material_thickness', 'material_look',
      'width', 'length', 'bottom_width', 'bottom_fold',
      'header_size', 'side_pocket', 'folds', 'flap',
      'print_sides', 'color_count', 'print_motif',
      'compound_materials',
      'template_id', 'template_version', 'template_values',
    ];
    const patch = { variant_id: variant.id, variant_number: variant.article_number_7 || variant.name || '' };
    VARIANT_KEYS.forEach((k) => {
      if (variant[k] !== undefined && variant[k] !== null) {
        patch[k] = variant[k];
      }
    });
    if (onPatchPosition) {
      onPatchPosition(patch);
    } else {
      Object.entries(patch).forEach(([k, v]) => onUpdate(k, v));
    }
    onVariantSearchTermChange(variant.article_number_7 || variant.name || '');
    onShowVariantDropdown(false);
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
                onFocus={() => poSearch.results.length > 0 && poSearch.onShowDropdown(true)}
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
                  <label className="form-label text-xs">Preis/1000 (&euro;)</label>
                  <Input
                    type="number"
                    step="0.01"
                    value={rptInfo.price_per_1000 || ''}
                    onChange={(e) => onUpdateRptInfo(rptIndex, 'price_per_1000', e.target.value)}
                    className="text-sm"
                  />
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

        {/* Produktauswahl */}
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
                onShowArticleDropdown(true);
              }}
              onClick={(e) => e.stopPropagation()}
              placeholder="Produkt suchen (Name, Nummer)..."
              required
              data-testid={`article-search-${posIndex}`}
            />
            {showArticleDropdown && getFilteredArticles().length > 0 && (
              <div
                className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto"
                onClick={(e) => e.stopPropagation()}
              >
                {getFilteredArticles().map(article => (
                  <div
                    key={article.id}
                    className="p-3 hover:bg-gray-50 cursor-pointer border-b last:border-b-0"
                    onClick={() => handleSelectArticle(article)}
                  >
                    <p className="font-medium text-sm">{article.name}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="relative">
            <label className="form-label">Artikel (optional)</label>
            {selectedArticle && (
              <p className="text-xs text-gray-500 mb-1">
                Produkt hat {selectedArticle.variants?.length || 0} Artikel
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
                if (selectedArticle?.variants?.length > 0) {
                  onShowVariantDropdown(true);
                }
              }}
              onClick={(e) => e.stopPropagation()}
              placeholder={selectedArticle?.variants?.length > 0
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

        {/* Produkteigenschaften */}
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

        {/* Staffelmengen (verschoben hinter das Template) */}
        <div className="border-t pt-4 mt-4" data-testid={`staffed-prices-section-${posIndex}`}>
          <div className="flex items-center gap-3 mb-2">
            <h5 className="text-sm font-medium text-gray-700">Staffelmengen</h5>
            <Button type="button" size="sm" variant="outline" className="h-6 text-xs" onClick={() => {
              onUpdate('staffed_prices', [...(position.staffed_prices || []), { quantity: '' }]);
            }}>
              <Plus className="h-3 w-3 mr-1" />Staffel
            </Button>
          </div>
          {(position.staffed_prices || []).length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {position.staffed_prices.map((staff, staffIndex) => (
                <div key={staff._uid || `staff-${staffIndex}`} className="flex items-center gap-1.5 bg-gray-50 border rounded px-2 py-1">
                  <span className="text-xs text-gray-500 whitespace-nowrap">{staffIndex === 0 ? 'Menge:' : `${staffIndex + 1}.`}</span>
                  <div className="relative">
                    <Input
                      type="number" step="0.001" placeholder="z.B. 10"
                      value={staff.quantity ? (parseFloat(staff.quantity) / 1000) : ''}
                      onChange={(e) => {
                        const tsd = parseFloat(e.target.value);
                        const updated = [...position.staffed_prices];
                        updated[staffIndex] = { ...updated[staffIndex], quantity: tsd ? Math.round(tsd * 1000) : '' };
                        onUpdate('staffed_prices', updated);
                      }}
                      className="w-28 h-7 text-sm pr-7"
                    />
                    <span className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-gray-400 pointer-events-none">T.</span>
                  </div>
                  <button type="button" onClick={() => {
                    onUpdate('staffed_prices', position.staffed_prices.filter((_, i) => i !== staffIndex));
                  }} className="text-red-400 hover:text-red-600">
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-gray-400">Keine Staffelmengen</p>
          )}
        </div>

        {/* Anh&auml;nge pro Position */}
        <div className="border-t pt-4 mt-4">
          <div className="flex justify-between items-center mb-3">
            <h5 className="text-sm font-medium text-gray-700">Anh&auml;nge</h5>
            <div>
              <input
                type="file"
                onChange={onFileUpload}
                className="hidden"
                id={`file-upload-${posIndex}`}
                accept=".pdf,.doc,.docx,.xls,.xlsx,.png,.jpg,.jpeg"
              />
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => document.getElementById(`file-upload-${posIndex}`).click()}
                disabled={uploadingFile}
              >
                <Upload className="h-3 w-3 mr-1" />
                Datei hinzuf&uuml;gen
              </Button>
            </div>
          </div>
          {position.attachments && position.attachments.length > 0 ? (
            <div className="space-y-2">
              {position.attachments.map((attachment) => (
                <div key={attachment.id} className="flex items-center justify-between p-2 border rounded bg-white">
                  <div className="flex items-center gap-2">
                    <Paperclip className="h-4 w-4 text-gray-400" />
                    <div>
                      <p className="text-xs font-medium">{attachment.filename}</p>
                      <p className="text-xs text-gray-500">
                        {(attachment.file_size / 1024).toFixed(2)} KB
                      </p>
                    </div>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => onRemoveAttachment(attachment.id)}
                  >
                    <Trash2 className="h-3 w-3 text-red-500" />
                  </Button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-gray-400 text-center py-2">Keine Anh&auml;nge</p>
          )}
        </div>
      </div>
    </div>
  );
};
