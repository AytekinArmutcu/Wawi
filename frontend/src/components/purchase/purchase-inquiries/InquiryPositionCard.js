import { masseText } from '../../shared/masse';
import React, { useEffect } from 'react';
import { Trash2 } from 'lucide-react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import TemplateFieldsSection from '../../shared/TemplateFieldsSection';
import AttachmentUploader from '../../shared/AttachmentUploader';
import StaffelmengenFeld from '../../shared/StaffelmengenFeld';
import VerbundMaterialien from '../../shared/VerbundMaterialien';
import { hatMaterial } from '../../shared/articleFields';
import { waehlbareProdukte } from '../../../utils/produktAuswahl';

/** Enthält `wert` den Suchbegriff? Ohne Begriff passt alles; ein fehlender
 *  Name (Altbestand, Artikel ohne `name`) passt nur ohne Begriff – vorher
 *  stürzte der Filter über `undefined.toLowerCase()` ab. */
const enthaelt = (wert, begriff) => !begriff
  || String(wert || '').toLowerCase().includes(String(begriff).toLowerCase());

/** Artikel über Artikelnummer **oder** Namen finden, wie `InquiryPositionForm`. */
export const artikelTrifft = (variant, begriff) => !begriff
  || enthaelt(variant?.article_number_7, begriff) || enthaelt(variant?.name, begriff);

const InquiryPositionCard = ({
  position, index, positionsCount,
  articles, suppliers, productSettings, productTemplates = [],
  // Produktauswahl ohne Artikel (`shared/useProduktAuswahl`, §5.10).
  mitArtikeln, laedtArtikel,
  articleSearchTerms, setArticleSearchTerms,
  variantSearchTerms, setVariantSearchTerms,
  showArticleDropdown, setShowArticleDropdown,
  showVariantDropdown, setShowVariantDropdown,
  updatePosition, updatePositionFields, removePosition,
  selectArticle, selectVariant,
  customerId, apiClient, toast, setAttachments
}) => {
  // Die Artikel des gewählten Produkts nachladen – beim Wählen und beim
  // Öffnen einer bestehenden Anfrage (je Produkt höchstens ein Abruf).
  useEffect(() => {
    if (position.article_id && mitArtikeln) mitArtikeln(position.article_id);
  }, [position.article_id, mitArtikeln]);
  const gewaehlt = articles.find(a => a.id === position.article_id);
  const artikelLaden = Boolean(laedtArtikel?.(position.article_id)) && !Array.isArray(gewaehlt?.variants);

  return (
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
          onChange={(e) => { setArticleSearchTerms({ ...articleSearchTerms, [index]: e.target.value }); setShowArticleDropdown({ [index]: true }); setShowVariantDropdown({}); }}
          onFocus={() => { /* nur die eigene Liste offen, alle anderen zu */ setShowArticleDropdown({ [index]: true }); setShowVariantDropdown({}); }}
          placeholder="Produkt suchen..." />
        {showArticleDropdown[index] && (
          <div className="absolute z-10 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-48 overflow-y-auto">
            {/* Stillgelegte Produkte stehen nicht zur Wahl, das gewählte bleibt (CLAUDE.md §5.1a). */}
            {waehlbareProdukte(articles, position.article_id).filter(a => enthaelt(a.name, articleSearchTerms[index])).slice(0, 10)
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
          onChange={(e) => { setVariantSearchTerms({ ...variantSearchTerms, [index]: e.target.value }); setShowVariantDropdown({ [index]: true }); setShowArticleDropdown({}); }}
          onFocus={() => { setShowVariantDropdown({ [index]: true }); setShowArticleDropdown({}); }}
          placeholder={artikelLaden ? 'Artikel werden geladen…' : 'Artikel suchen...'} disabled={!position.article_id} />
        {showVariantDropdown[index] && position.article_id && (
          <div className="absolute z-10 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-48 overflow-y-auto">
            {artikelLaden && (
              <div className="px-3 py-2 text-sm text-gray-500">Artikel werden geladen…</div>
            )}
            {(() => {
              const art = gewaehlt;
              return (art?.variants || []).filter(v => artikelTrifft(v, variantSearchTerms[index]))
                .map(variant => (
                  <div key={variant.id} className="px-3 py-2 hover:bg-gray-100 cursor-pointer" onClick={() => selectVariant(index, variant, art)}>
                    <div className="font-medium">{variant.name || variant.article_number_7 || variant.id}</div>
                    {/* Maße in mm - bis 2026-11-26 stand hier „cm“ hinter Millimeterwerten. */}
                    <div className="text-xs text-gray-500">{[variant.material, masseText(variant.width, variant.length)].filter(Boolean).join(' | ')}</div>
                  </div>
                ));
            })()}
          </div>
        )}
      </div>
    </div>

    {/* Supplier & Prices — die Menge steht in den Staffelmengen darunter */}
    <div className="grid grid-cols-3 gap-4">
      <div>
        <label className="form-label">Lieferant</label>
        {/* ID und Name gehören zusammen und gehen deshalb als **ein** Patch
            raus (`updatePositionFields`) — zwei Einzelaufrufe waren genau der
            Grund, warum die Auswahl im Dropdown nicht stehen blieb. */}
        <select className="form-input" value={position.supplier_id || ''}
          onChange={(e) => {
            const s = suppliers.find(x => x.id === e.target.value);
            updatePositionFields(index, {
              supplier_id: e.target.value,
              supplier_name: s?.name || '',
            });
          }}
          data-testid={`inquiry-supplier-${index}`}>
          <option value="">Lieferant wählen...</option>
          {suppliers.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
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

    {/* Staffelmengen: die erste ist die Menge (CLAUDE.md §5.1b), wie in der
        Verkaufsanfrage. Ohne sie hatte eine Einkaufsanfrage ohne
        Verkaufsanfrage (Nachbestellung, Direktanlage) nur eine Menge. */}
    <StaffelmengenFeld
      staffedPrices={position.staffed_prices}
      onChange={(liste) => updatePosition(index, 'staffed_prices', liste)}
      testId={`inquiry-staffed-prices-${index}`}
    />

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
        {/* Verbundmaterialien wie in der Verkaufsanfrage (seit 2026-11-25).
            Vorher kam ein Verbund hier nur über die Verkaufsanfrage oder den
            übernommenen Artikel herein und ließ sich nicht ändern. */}
        {hatMaterial(gewaehlt) && (
          <div className="mt-4">
            <VerbundMaterialien
              value={position.compound_materials}
              materialTypes={(productSettings?.material_types || []).filter((m) => m.is_active)}
              onChange={(cm) => updatePosition(index, 'compound_materials', cm)}
              testIdPrefix={`inquiry-verbund-${index}`}
            />
          </div>
        )}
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

    {/* Anh&auml;nge — Dateien werden beim gew&auml;hlten Kunden hinterlegt */}
    <div className="border-t pt-4 mt-4">
      <label className="form-label text-xs">Anhänge</label>
      <AttachmentUploader
        compact
        customerId={customerId}
        attachments={position.attachments}
        onChange={(next) => setAttachments(index, next)}
        apiClient={apiClient}
        toast={toast}
        testIdPrefix={`position-${index}-attachment`}
      />
    </div>
  </div>
  );
};

export default InquiryPositionCard;
