import React, { useState } from 'react';
import { Button } from '../../ui/button';
import { Input } from '../../ui/input';
import { Plus, X } from 'lucide-react';
import { taxFactorFromDocument } from '../../../utils/taxRate';

const INITIAL_FORM = {
  quantity: '', total_price: '',
  material: '', material_thickness: '',
  width: '', length: '', bottom_width: '', bottom_fold: '', header_size: '', side_pocket: '', folds: '', flap: '',
  weight_per_1000: '',
  print_sides: 'none', color_count: '0',
};

const AddPositionModal = ({ show, onClose, quote, quoteId, apiClient, toast, articles, productSettings, editForm, onDataRefresh }) => {
  const [articleSearch, setArticleSearch] = useState('');
  const [selectedArticle, setSelectedArticle] = useState(null);
  const [selectedVariant, setSelectedVariant] = useState(null);
  const [form, setForm] = useState({ ...INITIAL_FORM });

  const resetAndClose = () => {
    setArticleSearch('');
    setSelectedArticle(null);
    setSelectedVariant(null);
    setForm({ ...INITIAL_FORM });
    onClose();
  };

  const selectArticle = (article) => {
    setSelectedArticle(article);
    setArticleSearch(article.name);
    setSelectedVariant(null);
  };

  const selectVariant = (variant) => {
    setSelectedVariant(variant);
    setForm(prev => ({
      ...prev,
      material: variant.material || prev.material,
      material_thickness: variant.material_thickness || prev.material_thickness,
      width: variant.width || prev.width,
      length: variant.length || prev.length,
      bottom_width: variant.bottom_width || prev.bottom_width,
      bottom_fold: variant.bottom_fold || prev.bottom_fold,
      header_size: variant.header_size || prev.header_size,
      side_pocket: variant.side_pocket || prev.side_pocket,
      folds: variant.folds || prev.folds,
      flap: variant.flap || prev.flap,
      weight_per_1000: variant.weight_per_1000 || prev.weight_per_1000,
      print_sides: variant.print_sides || prev.print_sides || 'none',
      color_count: variant.color_count || prev.color_count || '0',
    }));
  };

  const addPosition = async () => {
    if (!selectedArticle) {
      toast({ title: "Fehler", description: "Bitte wählen Sie einen Artikel aus.", variant: "destructive" });
      return;
    }
    const qty = parseFloat(form.quantity) || 0;
    const pricePer1000 = parseFloat(form.total_price) || 0;
    const unitPrice = pricePer1000 / 1000;
    const totalPrice = qty * unitPrice;
    const parseNum = (v) => { const n = parseFloat(v); return isNaN(n) ? null : n; };

    const existingItems = editForm.items || quote.items || [];
    const newItem = {
      id: Date.now().toString() + Math.random().toString(36).substr(2, 9),
      position_number: existingItems.length + 1,
      article_id: selectedArticle.id,
      article_name: selectedArticle.name,
      variant_id: selectedVariant?.id || null,
      variant_number: selectedVariant?.name || null,
      quantity: qty,
      price_per_1000: pricePer1000,
      unit_price: unitPrice,
      total_price: totalPrice,
      width: parseNum(form.width), length: parseNum(form.length),
      weight_per_1000: parseNum(form.weight_per_1000),
      bottom_width: parseNum(form.bottom_width), bottom_fold: parseNum(form.bottom_fold),
      header_size: parseNum(form.header_size), side_pocket: parseNum(form.side_pocket),
      folds: parseNum(form.folds), flap: parseNum(form.flap),
      material: form.material || null,
      material_thickness: parseNum(form.material_thickness),
      print_sides: form.print_sides || 'none',
      color_count: form.color_count || '0',
      material_alternatives: [],
      compound_materials: [], staffed_prices: [], attachments: []
    };

    const updatedItems = [...existingItems, newItem];
    const subtotal = updatedItems.reduce((sum, it) => sum + (parseFloat(it.total_price) || 0), 0);
    // Steuersatz aus dem Angebot, nicht pauschal 19 % (AUDIT.md #17).
    const tax_amount = subtotal * taxFactorFromDocument(quote);
    const total_amount = subtotal + tax_amount;

    try {
      await apiClient.put(`/sales-quotes/${quoteId}`, {
        ...quote, items: updatedItems, subtotal, tax_amount, total_amount
      });
      toast({ title: "Erfolg", description: `Position ${newItem.position_number} (${selectedArticle.name}) hinzugefügt.` });
      resetAndClose();
      onDataRefresh();
    } catch (error) {
      toast({ title: "Fehler", description: "Position konnte nicht hinzugefügt werden.", variant: "destructive" });
    }
  };

  if (!show) return null;

  return (
    <div className="fixed inset-0 bg-black/50 flex items-start justify-center z-50 pt-10 overflow-y-auto">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-3xl my-6 mx-4">
        <div className="flex items-center justify-between p-4 border-b">
          <h2 className="text-lg font-semibold">Neue Position hinzufügen</h2>
          <Button variant="ghost" size="sm" onClick={resetAndClose}><X className="h-4 w-4" /></Button>
        </div>
        <div className="p-4 space-y-4 max-h-[70vh] overflow-y-auto" style={{ overflow: !selectedArticle && articleSearch ? 'visible' : undefined }}>
          {/* Article + Variant Search */}
          <div>
            <label className="text-sm font-medium text-gray-700 block mb-1">Produkt / Artikel suchen</label>
            <div className="relative">
              <Input
                placeholder="Produkt oder Artikel suchen..."
                value={articleSearch}
                onChange={(e) => { setArticleSearch(e.target.value); setSelectedArticle(null); setSelectedVariant(null); }}
                data-testid="add-pos-article-search"
              />
              {articleSearch && !selectedArticle && (() => {
                const term = articleSearch.toLowerCase();
                const results = [];
                articles.forEach(article => {
                  const articleMatch = article.name?.toLowerCase().includes(term);
                  (article.variants || []).forEach(variant => {
                    const variantMatch = variant.name?.toLowerCase().includes(term);
                    if (articleMatch || variantMatch) {
                      results.push({ article, variant });
                    }
                  });
                  if (articleMatch && (!article.variants || article.variants.length === 0)) {
                    results.push({ article, variant: null });
                  }
                });
                return results.length > 0 ? (
                  <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg max-h-60 overflow-y-auto">
                    {results.map((r, idx) => (
                      <button key={`${r.article.id}-${r.variant?.id || 'no-variant'}-${idx}`} onClick={() => {
                        selectArticle(r.article);
                        if (r.variant) selectVariant(r.variant);
                      }} className="w-full text-left px-3 py-2 hover:bg-gray-100 text-sm border-b last:border-0">
                        <span className="font-medium">{r.article.name}</span>
                        {r.variant && <span className="text-gray-600 ml-1">- {r.variant.name}</span>}
                        {r.variant?.width && r.variant?.length && (
                          <span className="text-gray-400 ml-2 text-xs">{r.variant.width}x{r.variant.length}mm</span>
                        )}
                      </button>
                    ))}
                  </div>
                ) : (
                  <div className="absolute z-50 w-full mt-1 bg-white border rounded-lg shadow-lg">
                    <div className="px-3 py-2 text-sm text-gray-500">Kein Ergebnis gefunden</div>
                  </div>
                );
              })()}
            </div>
            {selectedArticle && (
              <div className="mt-2 flex items-center gap-2 text-sm bg-gray-50 rounded px-3 py-2">
                <span className="font-medium">{selectedArticle.name}</span>
                {selectedVariant && <span className="text-gray-600">- {selectedVariant.name}</span>}
                <button onClick={() => { setSelectedArticle(null); setSelectedVariant(null); setArticleSearch(''); }} className="ml-auto text-gray-400 hover:text-red-500"><X className="h-3.5 w-3.5" /></button>
              </div>
            )}
          </div>

          {/* Variant Selection */}
          {selectedArticle && !selectedVariant && selectedArticle.variants?.length > 0 && (
            <div>
              <label className="text-sm font-medium text-gray-700 block mb-1">Artikel wählen</label>
              <div className="space-y-1">
                {(selectedArticle.variants || []).map(variant => (
                  <button key={variant.id} onClick={() => selectVariant(variant)} className="w-full text-left px-3 py-2 hover:bg-gray-100 text-sm border rounded">
                    <span className="font-medium">{variant.name}</span>
                    {variant.width && variant.length && <span className="text-gray-500 ml-2">{variant.width} x {variant.length} mm</span>}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Quantity & Price + Properties */}
          {selectedArticle && (
            <>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-sm font-medium text-gray-700 block mb-1">Menge (Stück)</label>
                  <Input type="number" value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} data-testid="add-pos-quantity" placeholder="z.B. 10000" />
                </div>
                <div>
                  <label className="text-sm font-medium text-gray-700 block mb-1">Preis pro 1.000 Stk. (€)</label>
                  <Input type="number" step="0.01" value={form.total_price} onChange={(e) => setForm({ ...form, total_price: e.target.value })} data-testid="add-pos-total-price" placeholder="z.B. 50.00" />
                </div>
              </div>

              {/* Dimensions */}
              <div>
                <h4 className="text-sm font-semibold text-gray-800 mb-2">Maße</h4>
                <div className="grid grid-cols-4 gap-3">
                  {[
                    ['Breite (mm)', 'width'], ['Länge (mm)', 'length'], ['Gewicht/1000', 'weight_per_1000'], ['Breite unten', 'bottom_width'],
                    ['Bodenfalte', 'bottom_fold'], ['Header', 'header_size'], ['Seitentasche', 'side_pocket'], ['Klappe', 'flap']
                  ].map(([label, key]) => (
                    <div key={key}>
                      <label className="text-xs text-gray-500">{label}</label>
                      <Input type="number" step={key === 'weight_per_1000' ? '0.01' : undefined} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
                    </div>
                  ))}
                </div>
              </div>

              {/* Material */}
              <div>
                <h4 className="text-sm font-semibold text-gray-800 mb-2">Material</h4>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Material</label>
                    <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.material} onChange={(e) => setForm({ ...form, material: e.target.value })}>
                      <option value="">-- Auswählen --</option>
                      {productSettings?.material_types?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-gray-500">Stärke (µ)</label>
                    <Input type="number" value={form.material_thickness} onChange={(e) => setForm({ ...form, material_thickness: e.target.value })} />
                  </div>
                </div>
              </div>

              {/* Print */}
              <div>
                <h4 className="text-sm font-semibold text-gray-800 mb-2">Druck</h4>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-gray-500">Druckseiten</label>
                    <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.print_sides} onChange={(e) => setForm({ ...form, print_sides: e.target.value })}>
                      <option value="none">Kein Druck</option>
                      {productSettings?.print_sides_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-gray-500">Farben</label>
                    <select className="w-full border rounded-md px-3 py-2 text-sm" value={form.color_count} onChange={(e) => setForm({ ...form, color_count: e.target.value })}>
                      <option value="0">0</option>
                      {productSettings?.color_count_options?.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
        <div className="flex justify-end gap-2 p-4 border-t">
          <Button variant="ghost" onClick={resetAndClose}>Abbrechen</Button>
          <Button onClick={addPosition} disabled={!selectedArticle} data-testid="add-pos-confirm-btn">
            <Plus className="h-4 w-4 mr-2" />Hinzufügen
          </Button>
        </div>
      </div>
    </div>
  );
};

export default AddPositionModal;
