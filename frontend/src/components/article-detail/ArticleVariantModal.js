import React from 'react';
import { Button } from '../ui/button';
import { Input } from '../ui/input';

const ArticleVariantModal = ({ article, variantForm, setVariantForm, productSettings, onSave, onClose }) => (
  <div className="modal-overlay" onClick={onClose}>
    <div className="modal max-w-4xl" onClick={(e) => e.stopPropagation()}>
      <div className="modal-header">
        <h3 className="modal-title">Neuen Artikel erstellen</h3>
      </div>
      <div className="modal-body space-y-6 max-h-[70vh] overflow-y-auto">
        {/* Grunddaten */}
        <div className="space-y-4">
          <h4 className="font-semibold text-gray-900">Grunddaten</h4>
          <p className="text-sm text-gray-500">Eine eindeutige 7-stellige Artikelnummer wird automatisch vergeben.</p>
        </div>

        {/* Maße & Gewicht */}
        <div className="border-t pt-4">
          <h4 className="font-semibold text-gray-900 mb-4">Maße & Gewicht</h4>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="form-label">Breite (mm)</label>
              <Input type="number" step="0.1" value={variantForm.width} onChange={(e) => setVariantForm({ ...variantForm, width: e.target.value })} />
            </div>
            <div>
              <label className="form-label">Länge (mm)</label>
              <Input type="number" step="0.1" value={variantForm.length} onChange={(e) => setVariantForm({ ...variantForm, length: e.target.value })} />
            </div>
            <div>
              <label className="form-label">Gewicht/1000 (kg)</label>
              <Input type="number" step="0.01" value={variantForm.weight_per_1000} onChange={(e) => setVariantForm({ ...variantForm, weight_per_1000: e.target.value })} />
            </div>
          </div>

          {/* Zusätzliche Maße */}
          {(article.has_bottom_width || article.has_bottom_fold || article.has_header || article.has_side_pocket || article.has_folds || article.has_flap) && (
            <div className="mt-4">
              <h5 className="text-sm font-medium text-gray-700 mb-3">Zusätzliche Maße</h5>
              <div className="grid grid-cols-3 gap-4">
                {article.has_bottom_width && (
                  <div><label className="form-label">Breite unten (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.bottom_width} onChange={(e) => setVariantForm({ ...variantForm, bottom_width: e.target.value })} /></div>
                )}
                {article.has_bottom_fold && (
                  <div><label className="form-label">Bodenfalte (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.bottom_fold} onChange={(e) => setVariantForm({ ...variantForm, bottom_fold: e.target.value })} /></div>
                )}
                {article.has_header && (
                  <div><label className="form-label">Header (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.header_size} onChange={(e) => setVariantForm({ ...variantForm, header_size: e.target.value })} /></div>
                )}
                {article.has_side_pocket && (
                  <div><label className="form-label">Seitentasche (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.side_pocket} onChange={(e) => setVariantForm({ ...variantForm, side_pocket: e.target.value })} /></div>
                )}
                {article.has_folds && (
                  <div><label className="form-label">Falten (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.folds} onChange={(e) => setVariantForm({ ...variantForm, folds: e.target.value })} /></div>
                )}
                {article.has_flap && (
                  <div><label className="form-label">Klappe (mm)</label>
                    <Input type="number" step="0.1" value={variantForm.flap} onChange={(e) => setVariantForm({ ...variantForm, flap: e.target.value })} /></div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Material */}
        {article.has_material && (
          <div className="border-t pt-4">
            <h4 className="font-semibold text-gray-900 mb-4">Material</h4>
            <div className="grid grid-cols-3 gap-4">
              <div>
                <label className="form-label">Material</label>
                <select className="form-input" value={variantForm.material} onChange={(e) => setVariantForm({ ...variantForm, material: e.target.value })}>
                  <option value="">Nicht angegeben</option>
                  {productSettings?.material_types?.filter(m => m.is_active).map(m => <option key={m.value} value={m.value}>{m.label}</option>)}
                </select>
              </div>
              <div>
                <label className="form-label">Materialstärke (µ)</label>
                <Input type="number" step="0.1" value={variantForm.material_thickness} onChange={(e) => setVariantForm({ ...variantForm, material_thickness: e.target.value })} />
              </div>
            </div>
          </div>
        )}

        {/* Druck */}
        {article.has_printing && (
          <div className="border-t pt-4">
            <h4 className="font-semibold text-gray-900 mb-4">Druck</h4>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">Druckseiten</label>
                <select className="form-input" value={variantForm.print_sides} onChange={(e) => setVariantForm({ ...variantForm, print_sides: e.target.value })}>
                  <option value="none">Kein Druck</option>
                  {productSettings?.print_sides_options?.filter(p => p.is_active).map(p => <option key={p.value} value={p.value}>{p.label}</option>)}
                </select>
              </div>
              <div>
                <label className="form-label">Farbanzahl</label>
                <select className="form-input" value={variantForm.color_count} onChange={(e) => setVariantForm({ ...variantForm, color_count: e.target.value })}>
                  <option value="0">0</option>
                  {productSettings?.color_count_options?.filter(c => c.is_active).map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
                </select>
              </div>
            </div>
          </div>
        )}
      </div>
      <div className="modal-footer">
        <Button variant="ghost" onClick={onClose}>Abbrechen</Button>
        <Button onClick={onSave}>Artikel erstellen</Button>
      </div>
    </div>
  </div>
);

export default ArticleVariantModal;
