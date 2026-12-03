import React from 'react';
import { Input } from '../ui/input';
import { Check, Minus } from 'lucide-react';
import WeightAssignmentCard from './WeightAssignmentCard';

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

// `vorgabe`: Wert für ein Produkt ohne das Feld (Altbestand). Die Länge ist
// an, bis man sie abschaltet (Meterware, seit 2026-11-26) - wie im Modell.
const EXTRA_DIMENSIONS = [
  { key: 'has_length', label: 'Länge', vorgabe: true },
  { key: 'has_bottom_width', label: 'Breite unten' },
  { key: 'has_bottom_fold', label: 'Bodenfalte' },
  { key: 'has_header', label: 'Header' },
  { key: 'has_side_pocket', label: 'Seitentasche' },
  { key: 'has_folds', label: 'Falten' },
  { key: 'has_flap', label: 'Klappe' }
];

const ArticleDetailsTab = ({
  editing, editForm, setEditForm, article, businessRules,
  weightAssignment, setWeightAssignment,
}) => {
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
              {/* Warennummer (Zolltarif): steht auf Lieferschein, AB, Gutschrift
                  und Storno. Freier Text mit Kürzel („PE 3923 21 00“), höchstens
                  40 Zeichen, ohne Steuerzeichen – geprüft vom Server. */}
              <div>
                <label className="form-label" htmlFor="article-customs-tariff-number">Warennummer (Zolltarif, z. B. PE 3923 21 00)</label>
                {editing ? (
                  <Input
                    id="article-customs-tariff-number"
                    value={editForm.customs_tariff_number || ''}
                    onChange={(e) => setEditForm({ ...editForm, customs_tariff_number: e.target.value })}
                    maxLength={40}
                    placeholder="z. B. 39232990"
                    data-testid="article-customs-tariff-number"
                  />
                ) : (
                  <p className="text-gray-900" data-testid="article-customs-tariff-number-view">
                    {displayData.customs_tariff_number || '-'}
                  </p>
                )}
              </div>
            </div>

            {/* Maße des Produkts: Länge (Vorgabe an) und die Zusatzmaße
                (Material und Druck sind global immer aktiv) */}
            <div className="border-t pt-4 mt-4">
              <h4 className="text-sm font-semibold text-gray-700 mb-3">Maße</h4>
              <div className="grid grid-cols-2 gap-4">
                {EXTRA_DIMENSIONS.map(d => (
                  <PropertyCheckbox key={d.key} editing={editing} label={d.label}
                    checked={displayData[d.key] ?? d.vorgabe ?? false}
                    onChange={(e) => setEditForm({ ...editForm, [d.key]: e.target.checked })} />
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Right Column */}
      <div className="space-y-6">
        {/* Gewichtsformel & Längenzuschläge (Quelle: Geschäftsregeln) */}
        <WeightAssignmentCard
          editing={editing}
          businessRules={businessRules}
          articleName={displayData.name}
          assignment={weightAssignment}
          onChange={setWeightAssignment}
        />

        {/* Status */}
        <div className="card">
          <div className="card-header"><h3 className="card-title">Status</h3></div>
          <div className="card-body space-y-2">
            {/* Stilllegen statt löschen (CLAUDE.md §5.1a): ein inaktives Produkt
                steht in keiner Auswahl für neue Positionen mehr. */}
            {editing ? (
              <div>
                <label className="flex items-center gap-2 text-sm text-gray-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editForm.is_active !== false}
                    onChange={(e) => setEditForm({ ...editForm, is_active: e.target.checked })}
                    className="h-4 w-4 rounded border-gray-300"
                    data-testid="article-active-toggle"
                  />
                  Aktiv
                </label>
                <p className="text-xs text-gray-500 mt-1">
                  Inaktive Produkte stehen in keiner Auswahl mehr, bleiben aber in bestehenden Belegen erhalten.
                </p>
              </div>
            ) : (
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Aktiv</span>
                <span className={`px-2 py-1 rounded-full text-xs font-medium ${displayData.is_active !== false ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>
                  {displayData.is_active !== false ? 'Ja' : 'Nein'}
                </span>
              </div>
            )}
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
