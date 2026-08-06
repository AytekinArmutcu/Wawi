import React from 'react';
import { Input } from '../ui/input';
import { Check, Minus } from 'lucide-react';

const PropertyCheckbox = ({ editing, checked, onChange, label }) => (
  <div className="flex items-center space-x-2">
    {editing ? (
      <input type="checkbox" checked={checked || false} onChange={onChange} className="h-4 w-4" />
    ) : (
      checked ? <Check className="h-5 w-5 text-green-600" /> : <Minus className="h-5 w-5 text-gray-300" />
    )}
    <span className="text-sm">{label}</span>
  </div>
);

const EXTRA_DIMENSIONS = [
  { key: 'has_bottom_width', label: 'Breite unten' },
  { key: 'has_bottom_fold', label: 'Bodenfalte' },
  { key: 'has_header', label: 'Header' },
  { key: 'has_side_pocket', label: 'Seitentasche' },
  { key: 'has_folds', label: 'Falten' },
  { key: 'has_flap', label: 'Klappe' }
];

const ArticleDetailsTab = ({ editing, editForm, setEditForm, article, businessRules }) => {
  const displayData = editing ? editForm : article;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      {/* Left Column */}
      <div className="lg:col-span-2 space-y-6">
        {/* Basic Info */}
        <div className="card">
          <div className="card-header"><h3 className="card-title">Grundinformationen</h3></div>
          <div className="card-body space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">Produktname *</label>
                {editing ? (
                  <Input value={editForm.name || ''} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} />
                ) : (
                  <p className="text-gray-900">{displayData.name}</p>
                )}
              </div>
            </div>
            {/* Translations */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">Produktname (Englisch)</label>
                {editing ? (
                  <Input
                    value={editForm.translations?.en?.name || ''}
                    onChange={(e) => setEditForm({
                      ...editForm,
                      translations: {
                        ...(editForm.translations || {}),
                        en: { ...((editForm.translations || {}).en || {}), name: e.target.value },
                      },
                    })}
                    placeholder="English article name"
                    data-testid="article-translation-en-name"
                  />
                ) : (
                  <p className="text-gray-900">{displayData.translations?.en?.name || '-'}</p>
                )}
              </div>
              <div>
                <label className="form-label">Produktname (Türkisch)</label>
                {editing ? (
                  <Input
                    value={editForm.translations?.tr?.name || ''}
                    onChange={(e) => setEditForm({
                      ...editForm,
                      translations: {
                        ...(editForm.translations || {}),
                        tr: { ...((editForm.translations || {}).tr || {}), name: e.target.value },
                      },
                    })}
                    placeholder="Türkçe ürün adı"
                    data-testid="article-translation-tr-name"
                  />
                ) : (
                  <p className="text-gray-900">{displayData.translations?.tr?.name || '-'}</p>
                )}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="form-label">Warengruppe</label>
                {editing ? (
                  <Input value={editForm.product_group || ''} onChange={(e) => setEditForm({ ...editForm, product_group: e.target.value })} />
                ) : (
                  <p className="text-gray-900">{displayData.product_group || '-'}</p>
                )}
              </div>
            </div>

            {/* Zusätzliche Maße (Material und Druck sind global immer aktiv) */}
            <div className="border-t pt-4 mt-4">
              <h4 className="text-sm font-semibold text-gray-700 mb-3">Zusätzliche Maße</h4>
              <div className="grid grid-cols-2 gap-4">
                {EXTRA_DIMENSIONS.map(d => (
                  <PropertyCheckbox key={d.key} editing={editing} checked={displayData[d.key]} label={d.label}
                    onChange={(e) => setEditForm({ ...editForm, [d.key]: e.target.checked })} />
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Right Column */}
      <div className="space-y-6">
        {/* Formeln & Zuordnung */}
        <div className="card">
          <div className="card-header"><h3 className="card-title">Formeln & Zuordnung</h3></div>
          <div className="card-body space-y-3">
            {(() => {
              const productName = (displayData.name || '').toLowerCase();
              const assignments = [];
              if (businessRules && productName) {
                (businessRules.weight_calculation?.formulas || []).forEach(f => {
                  if ((f.product_types || []).some(pt => pt.toLowerCase() === productName))
                    assignments.push({ category: 'Gewichtsformel', value: f.name, detail: f.formula });
                });
                (businessRules.weight_calculation?.length_surcharges || []).forEach(s => {
                  if ((s.product_types || []).some(pt => pt.toLowerCase() === productName))
                    assignments.push({ category: 'Längenzuschlag', value: `${s.name} (+${s.add_mm}mm)` });
                });
                (businessRules.folientyp_mapping?.mappings || []).forEach(m => {
                  if ((m.product_types || []).some(pt => pt.toLowerCase() === productName))
                    assignments.push({ category: 'Folientyp', value: m.calc_type });
                });
              }
              if (assignments.length === 0) return <p className="text-sm text-gray-400">Keine Zuordnungen konfiguriert</p>;
              return assignments.map((a, i) => (
                <div key={i} className="flex items-start justify-between text-sm border-b last:border-0 pb-2 last:pb-0">
                  <span className="text-gray-500">{a.category}</span>
                  <div className="text-right">
                    <span className="font-medium text-gray-800">{a.value}</span>
                    {a.detail && <p className="text-xs text-gray-400 mt-0.5">{a.detail}</p>}
                  </div>
                </div>
              ));
            })()}
          </div>
        </div>

        {/* Status */}
        <div className="card">
          <div className="card-header"><h3 className="card-title">Status</h3></div>
          <div className="card-body space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Aktiv</span>
              <span className={`px-2 py-1 rounded-full text-xs font-medium ${displayData.is_active ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>
                {displayData.is_active ? 'Ja' : 'Nein'}
              </span>
            </div>
            {displayData.created_at && (
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Erstellt am</span>
                <span className="text-sm text-gray-900">{new Date(displayData.created_at).toLocaleDateString('de-DE')}</span>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default ArticleDetailsTab;
