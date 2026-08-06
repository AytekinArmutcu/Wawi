import React from 'react';
import { Trash2, Upload, Paperclip, X } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import TemplateFieldsSection from '../../shared/TemplateFieldsSection';

const InquiryPositionCard = ({
  position, index, positionsCount,
  articles, suppliers, productSettings, productTemplates = [],
  articleSearchTerms, setArticleSearchTerms,
  variantSearchTerms, setVariantSearchTerms,
  showArticleDropdown, setShowArticleDropdown,
  showVariantDropdown, setShowVariantDropdown,
  updatePosition, updatePositionFields, removePosition,
  selectArticle, selectVariant,
  fileInputRef, uploadingFile, handleFileUpload, removeAttachment
}) => (
  <div className="border rounded-lg p-4 space-y-4 bg-gray-50">
    <div className="flex justify-between items-center">
      <h4 className="font-medium">Position {position.position_number}</h4>
      {positionsCount > 1 && (
        <Button variant="ghost" size="sm" onClick={() => removePosition(index)}>
          <Trash2 className="h-4 w-4 text-red-500" />
        </Button>
      )}
    </div>

    {/* Article Selection */}
    <div className="grid grid-cols-2 gap-4">
      <div className="relative" onClick={(e) => e.stopPropagation()}>
        <label className="form-label">Produkt</label>
        <Input value={articleSearchTerms[index] || position.article_name || ''}
          onChange={(e) => { setArticleSearchTerms({ ...articleSearchTerms, [index]: e.target.value }); setShowArticleDropdown({ ...showArticleDropdown, [index]: true }); }}
          onFocus={() => setShowArticleDropdown({ ...showArticleDropdown, [index]: true })}
          placeholder="Produkt suchen..." />
        {showArticleDropdown[index] && (
          <div className="absolute z-10 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-48 overflow-y-auto">
            {articles.filter(a => !articleSearchTerms[index] || a.name.toLowerCase().includes(articleSearchTerms[index].toLowerCase())).slice(0, 10)
              .map(article => (
                <div key={article.id} className="px-3 py-2 hover:bg-gray-100 cursor-pointer" onClick={() => selectArticle(index, article)}>
                  <div className="font-medium">{article.name}</div>
                </div>
              ))}
          </div>
        )}
      </div>
      <div className="relative" onClick={(e) => e.stopPropagation()}>
        <label className="form-label">Artikel</label>
        <Input value={variantSearchTerms[index] || position.variant_number || ''}
          onChange={(e) => { setVariantSearchTerms({ ...variantSearchTerms, [index]: e.target.value }); setShowVariantDropdown({ ...showVariantDropdown, [index]: true }); }}
          onFocus={() => setShowVariantDropdown({ ...showVariantDropdown, [index]: true })}
          placeholder="Artikel suchen..." disabled={!position.article_id} />
        {showVariantDropdown[index] && position.article_id && (
          <div className="absolute z-10 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-48 overflow-y-auto">
            {(() => {
              const art = articles.find(a => a.id === position.article_id);
              return (art?.variants || []).filter(v => !variantSearchTerms[index] || v.name.toLowerCase().includes(variantSearchTerms[index].toLowerCase()))
                .map(variant => (
                  <div key={variant.id} className="px-3 py-2 hover:bg-gray-100 cursor-pointer" onClick={() => selectVariant(index, variant, art)}>
                    <div className="font-medium">{variant.name}</div>
                    <div className="text-xs text-gray-500">{variant.material} | {variant.width}x{variant.length}cm</div>
                  </div>
                ));
            })()}
          </div>
        )}
      </div>
    </div>

    {/* Supplier & Prices */}
    <div className="grid grid-cols-4 gap-4">
      <div>
        <label className="form-label">Lieferant</label>
        <select className="form-input" value={position.supplier_id}
          onChange={(e) => { const s = suppliers.find(s => s.id === e.target.value); updatePosition(index, 'supplier_id', e.target.value); updatePosition(index, 'supplier_name', s?.name || ''); }}>
          <option value="">Lieferant wählen...</option>
          {suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </div>
      <div>
        <label className="form-label">Menge</label>
        <Input type="number" value={position.quantity} onChange={(e) => updatePosition(index, 'quantity', e.target.value)} placeholder="Stück" />
      </div>
      <div>
        <label className="form-label">VK-Preis/1000</label>
        <Input type="number" step="0.01" value={position.sales_price_per_1000} onChange={(e) => updatePosition(index, 'sales_price_per_1000', e.target.value)} placeholder="€" />
      </div>
      <div>
        <label className="form-label">EK-Preis/1000</label>
        <Input type="number" step="0.01" value={position.purchase_price_per_1000} onChange={(e) => updatePosition(index, 'purchase_price_per_1000', e.target.value)} placeholder="€" />
      </div>
    </div>

    {/* Product Properties */}
    {position.variant_id && (
      <div className="border-t pt-4">
        <h5 className="font-medium mb-3">Produkteigenschaften</h5>
        <div className="grid grid-cols-4 gap-3">
          {position.material && (
            <div><label className="form-label text-xs">Material</label>
              <select className="form-input text-sm" value={position.material} onChange={(e) => updatePosition(index, 'material', e.target.value)}>
                <option value="">Auswählen...</option>
                {productSettings?.material_types?.map(m => <option key={m.value} value={m.value}>{m.label}</option>)}
              </select></div>
          )}
          {position.material_thickness && (
            <div><label className="form-label text-xs">Stärke (µ)</label>
              <Input type="number" value={position.material_thickness} onChange={(e) => updatePosition(index, 'material_thickness', e.target.value)} className="text-sm" /></div>
          )}
          {position.width && <div><label className="form-label text-xs">Breite (mm)</label><Input type="number" value={position.width} onChange={(e) => updatePosition(index, 'width', e.target.value)} className="text-sm" /></div>}
          {position.length && <div><label className="form-label text-xs">Länge (mm)</label><Input type="number" value={position.length} onChange={(e) => updatePosition(index, 'length', e.target.value)} className="text-sm" /></div>}
          {position.bottom_width && <div><label className="form-label text-xs">Breite unten (mm)</label><Input type="number" value={position.bottom_width} onChange={(e) => updatePosition(index, 'bottom_width', e.target.value)} className="text-sm" /></div>}
          {position.bottom_fold && <div><label className="form-label text-xs">Bodenfalte (mm)</label><Input type="number" value={position.bottom_fold} onChange={(e) => updatePosition(index, 'bottom_fold', e.target.value)} className="text-sm" /></div>}
          {position.header_size && <div><label className="form-label text-xs">Header (mm)</label><Input type="number" value={position.header_size} onChange={(e) => updatePosition(index, 'header_size', e.target.value)} className="text-sm" /></div>}
          {position.side_pocket && <div><label className="form-label text-xs">Seitentasche (mm)</label><Input type="number" value={position.side_pocket} onChange={(e) => updatePosition(index, 'side_pocket', e.target.value)} className="text-sm" /></div>}
          {position.folds && <div><label className="form-label text-xs">Falten (mm)</label><Input type="number" value={position.folds} onChange={(e) => updatePosition(index, 'folds', e.target.value)} className="text-sm" /></div>}
          {position.flap && <div><label className="form-label text-xs">Klappe (mm)</label><Input type="number" value={position.flap} onChange={(e) => updatePosition(index, 'flap', e.target.value)} className="text-sm" /></div>}
          {position.weight_per_1000 && <div><label className="form-label text-xs">Gewicht/1000 (kg)</label><Input type="number" value={position.weight_per_1000} onChange={(e) => updatePosition(index, 'weight_per_1000', e.target.value)} className="text-sm" /></div>}
          {position.print_sides && position.print_sides !== 'none' && (
            <div><label className="form-label text-xs">Druckseiten</label>
              <select className="form-input text-sm" value={position.print_sides} onChange={(e) => updatePosition(index, 'print_sides', e.target.value)}>
                <option value="none">Kein Druck</option>
                {productSettings?.print_sides_options?.map(p => <option key={p.value} value={p.value}>{p.label}</option>)}
              </select></div>
          )}
          {position.color_count && parseInt(position.color_count) > 0 && (
            <div><label className="form-label text-xs">Farben</label>
              <select className="form-input text-sm" value={position.color_count} onChange={(e) => updatePosition(index, 'color_count', e.target.value)}>
                <option value="0">0 Farben</option>
                {productSettings?.color_count_options?.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
              </select></div>
          )}
        </div>
      </div>
    )}

    {/* Dynamic Product Template */}
    <TemplateFieldsSection
      template={(productTemplates || []).find((t) => t.is_active && t.article_id === position.article_id) || null}
      templateValues={position.template_values || {}}
      onChange={(vals) => {
        if (updatePositionFields) {
          updatePositionFields(index, { template_values: vals });
        } else {
          updatePosition(index, 'template_values', vals);
        }
      }}
    />

    {/* Attachments */}
    <div className="border-t pt-4 mt-4">
      <label className="form-label text-xs">Anhänge</label>
      <div className="flex items-center gap-2">
        <input type="file" ref={fileInputRef} className="hidden" multiple onChange={(e) => handleFileUpload(e, index)} />
        <Button type="button" variant="outline" size="sm" onClick={() => fileInputRef.current?.click()} disabled={uploadingFile}>
          <Upload className="h-3 w-3 mr-1" />Datei hochladen
        </Button>
        {position.attachments?.length > 0 && <span className="text-xs text-gray-500">{position.attachments.length} Datei(en)</span>}
      </div>
      {position.attachments?.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-2">
          {position.attachments.map((att, attIdx) => (
            <span key={attIdx} className="inline-flex items-center gap-1 px-2 py-1 bg-blue-100 text-blue-800 rounded text-xs">
              <Paperclip className="h-3 w-3" />{att.filename}
              <button onClick={() => removeAttachment(index, attIdx)} className="hover:text-red-600"><X className="h-3 w-3" /></button>
            </span>
          ))}
        </div>
      )}
    </div>
  </div>
);

export default InquiryPositionCard;
